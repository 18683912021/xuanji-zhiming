<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { accountStore, apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { silkTexture } from '../../shared/artwork'
import { confirmAction, destination, go, type Query } from '../../shared/navigation'
import { displayDate } from '../../shared/storage'
import { fetchReading, readings, refreshReadings, type Reading } from '../divination/records'
import { refreshBenefits } from '../commerce/benefits'
import { benefitDestination } from '../commerce/benefitFlow'
import AllowanceNotice from '../commerce/AllowanceNotice.vue'
import ReportChapters from './ReportChapters.vue'
import { concerns } from '../catalog/concerns'
import { reportSourceTarget, reportThemes } from './reportThemes'
import {
  allowsReport, deleteRemoteReport, generateRemoteReport, hydrateReport, loadReportExample, loadReportTemplates,
  polishRemoteReport, refreshReports, type ReportTemplate,
} from './reports'
import { reports, roleForReading, type Report, type ReportSection } from './state'

const props = defineProps<{ view: string; query: Query }>()
const member = computed(() => identity.value && !identity.value.is_guest)
const templates = ref<ReportTemplate[]>([])
const category = ref('全部')
const requestedTopic = props.query.topic || ''
const topic = ref(Object.prototype.hasOwnProperty.call(reportThemes, requestedTopic) ? requestedTopic : '')
const generatedId = ref('')
const expandedExample = ref(false)
const summaryEvidence = ref<ReportSection>()
const activeView = computed(() => generatedId.value ? 'report' : props.view)
const search = ref('')
const loading = ref(true)
const pending = ref(false)
const error = ref('')
const example = ref<Awaited<ReturnType<typeof loadReportExample>>>()
const sourceId = ref(props.query.source || '')
const report = computed(() => reports.state.value.find(item => item.id === (generatedId.value || props.query.id)))
const template = computed(() => templates.value.find(item => item.id === (report.value?.template || props.query.id)))
const canPolish = computed(() => report.value?.online && report.value.source && !report.value.polish?.length && template.value?.ai_available && report.value.sourceMeta?.template_version)
const validReadings = computed(() => readings.state.value.filter(item => template.value && allowsReport(template.value, item)))
const selected = computed(() => validReadings.value.find(item => item.id === sourceId.value))
const sourceOptions = computed(() => [{ value: '', label: '请选择体验记录' }, ...validReadings.value.map(item => ({
  value: item.id, label: item.title + ' · ' + recordDate(item),
}))])
const categories = computed(() => ['全部', ...new Set([...templates.value, ...reports.state.value].map(item => item.category))])
const visibleTemplates = computed(() => templates.value.filter(item => item.base_available && (topic.value
  ? item.topic === topic.value || reportThemes[topic.value]?.includes(item.id)
  : category.value === '全部' || item.category === category.value)))
const visibleReports = computed(() => reports.state.value.filter(item => (category.value === '全部' || item.category === category.value)
  && (item.title + (item.sourceMeta?.title || item.source?.title || '') + item.createdAt).includes(search.value.trim())))
const coverIcons: Record<string, string> = { tarot: 'tarot', liuyao: 'liuyao', bazi: 'bazi', 'match-bazi': 'match', astro: 'chart', review: 'note' }
const topicIcons: Record<string, string> = { love: 'match', career: 'bazi', relationships: 'user', choices: 'liuyao', self: 'chart', daily: 'today' }
const reportRequests = accountStore<{ data: string; key: string }[]>('report-requests', [])
const reportCover = '/static/topic-covers/report-folio.webp'
const exampleIndex = computed(() => example.value?.sections.map(part => part.title).join(' · '))

function recordDate(item: Reading) {
  const created = new Date(item.createdAt)
  if (!Number.isFinite(created.getTime())) return displayDate(item.date)
  const local = (value: number) => String(value).padStart(2, '0')
  return displayDate(item.date) + ' ' + local(created.getHours()) + ':' + local(created.getMinutes())
}

onMounted(load)
async function load() {
  error.value = ''
  loading.value = true
  try {
    await restoreIdentity()
    if (member.value && (props.view === 'preview' || props.view === 'report')) refreshBenefits()
    if (props.view === 'my-reports') await refreshReports()
    const activeId = generatedId.value || (props.view === 'report' ? props.query.id : '')
    if (activeId) await hydrateReport(activeId)
    if (live && props.view !== 'my-reports') {
      try {
        templates.value = await loadReportTemplates()
      } catch (cause) {
        if (props.view !== 'report' || !report.value) throw cause
      }
    }
    if (props.view === 'preview' && template.value) {
      const jobs: Promise<unknown>[] = [
        loadReportExample(template.value.id).then(value => { example.value = value }),
      ]
      if (member.value) jobs.push(refreshReadings())
      await Promise.all(jobs)
      if (member.value && sourceId.value) await verifySource(sourceId.value)
    }
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    loading.value = false
  }
}

async function verifySource(id: string) {
  try {
    const record = await fetchReading(id)
    if (id === sourceId.value && template.value && (!record || !allowsReport(template.value, record))) {
      sourceId.value = ''
      error.value = '原始记录不可用或不适合此模板，请另选一份。'
    }
  } catch {
    if (id === sourceId.value) {
      sourceId.value = ''
      error.value = '无法读取所选记录，请另选一份或重试。'
    }
  }
}

watch(sourceId, (id, previous) => {
  if (!id || id === previous || loading.value) return
  error.value = ''
  void verifySource(id)
})

watch(() => identity.value?.id, (id, before) => { if (before && id !== before) generatedId.value = '' })

async function generate(item?: Reading) {
  const spec = template.value
  if (!item || !spec?.base_available || pending.value) return
  const data = [spec.id, spec.version, item.id, item.version].join(':')
  const previous = reportRequests.state.value
  const request = previous.find(entry => entry.data === data) || { data, key: requestId() }
  if (!previous.includes(request) && !reportRequests.write([request, ...previous].slice(0, 24))) {
    error.value = '无法保存本次请求，请检查设备剩余空间后重试。'
    return
  }
  const owner = identity.value?.id
  pending.value = true
  error.value = ''
  try {
    const outcome = await generateRemoteReport(spec, item.id, request.key)
    if (outcome && identity.value?.id === owner) {
      reportRequests.write(reportRequests.state.value.filter(entry => entry.key !== request.key))
      generatedId.value = outcome.id
      await nextTick()
      uni.pageScrollTo({ selector: '#generated-report-summary', duration: 0 })
    }
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    pending.value = false
    refreshBenefits()
  }
}

function remove(item: Report) {
  confirmAction('删除这份报告？', '报告及已发布的报告分享链接会失效。', async () => {
    try {
      if (item.online) await deleteRemoteReport(item.id)
      else reports.write(reports.state.value.filter(value => value.id !== item.id))
      go(destination('ai', 'my-reports'), 'replace')
    } catch (cause) {
      error.value = apiMessage(cause)
    }
  })
}

async function polish(item: Report) {
  if (pending.value) return
  pending.value = true
  error.value = ''
  try { await polishRemoteReport(item) } catch (cause) { error.value = apiMessage(cause) }
  finally { pending.value = false; refreshBenefits() }
}

function jump(index: number) {
  uni.pageScrollTo({ selector: '#report-chapter-' + index, duration: 220 })
}
function jumpToActions() {
  uni.pageScrollTo({ selector: '#report-actions', duration: 220 })
}
</script>

<template>
  <view class="stack report-center">
    <view v-if="error" class="notice stack" role="alert">
      <text>{{ error }}</text><button class="link" :disabled="loading || pending" @tap="load">刷新资料</button>
    </view>
    <text v-if="loading" class="muted" role="status">正在读取报告资料…</text>
    <template v-if="activeView === 'reports' || activeView === 'my-reports'">
      <view class="section-heading">
        <text class="section-title">{{ view === 'reports' ? '报告目录' : '已保存报告' }}</text>
        <NavLink class="btn" :to="destination('ai', view === 'reports' ? 'my-reports' : 'reports')">{{ view === 'reports' ? '我的报告' : '报告目录' }}</NavLink>
      </view>
      <view v-if="view === 'reports'" class="chips" aria-label="报告主题">
        <button class="chip" :class="{ selected: !topic }" :aria-pressed="!topic" @tap="topic = ''">全部主题</button>
        <button v-for="item in concerns" :key="item.id" class="chip" :class="{ selected: topic === item.id }"
          :aria-pressed="topic === item.id" @tap="topic = item.id">{{ item.title }}</button>
      </view>
      <view v-if="!topic && categories.length > 1" class="chips">
        <button v-for="item in categories" :key="item" class="chip" :class="{ selected: category === item }"
          :aria-pressed="category === item" @tap="category = item">{{ item }}</button>
      </view>
      <view v-if="view === 'reports'" class="cols-3">
        <NavLink v-for="item in visibleTemplates" :key="item.id" class="panel stack report-cover report-tile"
          :class="item.topic ? ['topic-tile', 'topic-' + item.topic] : undefined"
          :to="destination('ai', 'preview', { id: item.id, source: query.source, topic: topic || undefined })">
          <image class="report-paper" :src="silkTexture" mode="aspectFill" />
          <view class="report-tile-media" aria-hidden="true">
            <AppIcon :name="topicIcons[item.topic || ''] || coverIcons[item.id]" />
            <image v-if="!item.topic" src="/static/topic-covers/report-folio-thumb.webp" mode="aspectFill" lazy-load webp />
          </view>
          <text class="panel-head">{{ item.name }}</text><text>{{ item.description }}</text>
          <text v-if="item.sample_summary" class="report-tile-sample">样例 · {{ item.sample_summary }}</text>
          <text class="small muted">所需资料 · {{ item.requires }}</text>
          <text class="gold small">{{ item.base_available ? '可生成 · 查看样例' : '模板暂未开放' }}</text>
        </NavLink>
      </view>
      <text v-if="view === 'reports' && !loading && !visibleTemplates.length && !error" class="notice">报告模板暂不可用。</text>
      <template v-if="view === 'my-reports'">
        <view v-if="member || visibleReports.length" class="panel stack">
          <input v-model="search" class="field" placeholder="按名称、资料或日期筛选" />
          <NavLink v-for="item in visibleReports" :key="item.id" class="row-link" :to="destination('ai', 'report', { id: item.id })">
            <view><text class="block">{{ item.title }}</text><text class="muted small">{{ item.sourceMeta?.title || item.source?.title || item.category }} · {{ item.createdAt }}</text></view>
            <text class="gold small">查看报告</text>
          </NavLink>
          <text v-if="!loading && !visibleReports.length" class="muted">{{ search || category !== '全部' ? '没有匹配的报告。' : '还没有生成过报告。' }}</text>
        </view>
        <NavLink v-else-if="!loading" class="btn primary" :to="destination('login', undefined, { next: 'ai', nextView: 'my-reports' })">登录查看我的报告</NavLink>
      </template>
    </template>

    <template v-else-if="activeView === 'preview'">
      <view v-if="template" class="report-grid report-preview">
        <view class="panel stack report-cover preview-cover">
          <view v-if="template.topic" class="report-motif preview-motif" aria-hidden="true"><AppIcon :name="topicIcons[template.topic]" /></view>
          <image v-else class="report-hero" :src="reportCover" mode="aspectFill" lazy-load webp aria-hidden="true" />
          <text class="panel-head">{{ template.name }}</text>
          <text>{{ template.description }}</text>
          <text class="muted small">所需资料 · {{ template.requires }}</text>
        </view>
        <view v-if="example" class="stack preview-example">
          <view class="panel stack">
            <text class="section-title">公开样例</text>
            <text class="report-excerpt">{{ example.sections[0]?.content || example.source.summary }}</text>
            <view class="actions">
              <button v-if="example.sections[0]?.evidence?.length" class="link" aria-haspopup="dialog"
                @tap="summaryEvidence = example.sections[0]">查看样例依据</button>
              <button class="link" :aria-expanded="expandedExample" @tap="expandedExample = !expandedExample">{{ expandedExample ? '收起样例章节' : '展开样例章节' }}</button>
            </view>
            <text v-if="expandedExample && exampleIndex" class="muted small">章节 · {{ exampleIndex }}</text>
          </view>
          <ReportChapters v-if="expandedExample" :sections="example.sections" :version="example.source.version" />
        </view>
        <view class="panel stack preview-source">
          <text class="panel-head">本次资料与消耗</text>
          <text class="gold small">模板 V{{ template.version }} · {{ template.quota }}</text>
          <template v-if="member">
            <AllowanceNotice kind="report" :to="benefitDestination('preview', template.id, sourceId || undefined)" description="基础报告保存成功后计 1 次报告额度。" />
            <SelectField v-if="validReadings.length" v-model="sourceId" label="选择本次使用的体验记录" :options="sourceOptions" />
            <view v-if="selected" class="source-pin stack">
              <text>{{ selected.title }} · {{ recordDate(selected) }}</text>
              <text v-if="selected.summary" class="small">{{ selected.summary }}</text>
              <text class="small muted">来源规则 {{ selected.version }}</text>
              <NavLink class="link" :to="destination('account', 'result', { id: selected.id })">核对原始体验结果</NavLink>
            </view>
            <button v-if="validReadings.length" class="btn primary" :disabled="!selected || loading || pending || !template.base_available" @tap="generate(selected)">
              {{ pending ? '正在生成…' : '生成基础报告' }}
            </button>
            <text v-if="template.ai_available" class="small muted">生成后可按需补充 AI 阅读提示。</text>
          </template>
          <NavLink v-else-if="!loading" class="btn primary"
            :to="destination('login', undefined, { next: 'ai', nextView: 'preview', id: template.id, source: sourceId || undefined, topic: query.topic })">登录并选择我的记录</NavLink>
          <NavLink v-if="!loading && !validReadings.length" class="link"
            :to="reportSourceTarget(template.section, template.view, template.id)">前往取得所需资料</NavLink>
        </view>
      </view>
      <view v-else-if="!loading && !error" class="panel stack">
        <text>此模板暂未开放生成。已保存的旧报告可在我的报告中查看。</text>
        <NavLink class="btn" :to="destination('ai', 'reports')">打开报告目录</NavLink>
      </view>
    </template>

    <template v-else-if="activeView === 'report'">
      <view v-if="report" class="report-grid generated-report-grid">
        <view id="generated-report-summary" class="panel stack report-summary">
          <text class="section-title">{{ report.title }}</text><text class="report-excerpt" selectable>{{ report.sections[0]?.content }}</text>
          <view class="actions">
            <button v-if="report.sections[0]?.evidence?.length" class="link" aria-haspopup="dialog"
              @tap="summaryEvidence = report.sections[0]">查看结论依据</button>
            <NavLink class="link" :to="destination('ai', 'my-reports')">我的报告</NavLink>
            <NavLink v-if="report.online && report.source && template?.id !== 'review'" class="btn"
              :to="destination('ai', 'new', { role: roleForReading(report.sourceMeta?.kind), report: report.id })">根据原始资料追问</NavLink>
          </view>
        </view>
        <view class="stack report-sidebar">
          <view class="panel stack report-cover">
            <image class="report-paper" :src="silkTexture" mode="aspectFill" />
            <view class="report-motif"><AppIcon :name="coverIcons[report.template] || 'note'" /></view>
            <text class="panel-head">报告资料</text>
            <text class="small gold">{{ report.createdAt }} · {{ report.online ? '模板 V' + (report.sourceMeta?.template_version || '1') : '旧版本机报告' }}</text>
            <text class="muted small" v-if="report.sourceMeta">{{ report.sourceMeta.title }} · 规则 {{ report.sourceMeta.version }}</text>
            <NavLink v-if="report.source" class="btn" :to="report.source.to">返回原始体验结果</NavLink>
            <text v-else-if="report.online" class="muted small">原始记录已删除，此报告保留生成时的内容。</text>
            <button class="link" @tap="jumpToActions">生成、分享与删除</button>
          </view>
          <view class="panel stack chapter-index">
            <text class="section-title">章节目录</text>
            <scroll-view scroll-y class="chapter-index-list">
              <button v-for="(part, index) in report.sections" :key="index" class="link index-link" @tap="jump(index)">{{ part.title }}</button>
            </scroll-view>
          </view>
        </view>
        <view class="stack report-body">
          <ReportChapters :sections="report.sections" :source="report.source" :version="report.sourceMeta?.version" :polish="report.polish" />
          <view v-if="canPolish" class="panel stack">
            <text class="panel-head">AI 阅读提示</text>
            <AllowanceNotice kind="ai" :to="benefitDestination('report', report.id)"
              description="点击生成会将部分报告依据发送给模型，提示生成并保存后计 1 次。" />
            <view class="actions"><button class="btn" :disabled="pending" @tap="polish(report)">{{ pending ? '正在整理依据…' : '生成 AI 阅读提示' }}</button></view>
          </view>
          <view id="report-actions" class="panel actions report-actions">
            <NavLink v-if="report.online && !canPolish" class="link" :to="benefitDestination('report', report.id)">查看体验权益</NavLink>
            <NavLink v-if="template && report.source" class="btn" :to="destination('ai', 'preview', { id: report.template, source: report.source.id })">用原资料重新生成</NavLink>
            <NavLink v-if="template" class="btn" :to="destination('ai', 'preview', { id: report.template })">换资料生成</NavLink>
            <NavLink v-if="report.online && report.source" class="btn" :to="destination('account', 'share-preview', { report: report.id })">分享摘要</NavLink>
            <button class="btn" @tap="remove(report)">删除报告</button>
          </view>
        </view>
      </view>
      <text v-else-if="!loading" class="panel muted">请从我的报告中打开这份报告。</text>
    </template>
    <DetailDialog v-if="summaryEvidence" :title="summaryEvidence.title" category="报告依据" return-label="返回报告"
      @close="summaryEvidence = undefined">
      <view class="stack">
        <text class="muted small">来源规则 {{ (activeView === 'preview' ? example?.source : report?.sourceMeta)?.version }}</text>
        <view v-for="item in summaryEvidence.evidence" :key="item.id" class="stack source-pin">
          <text class="gold">{{ item.label }}</text><text selectable>{{ item.excerpt }}</text>
        </view>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.report-grid { display:grid; gap:18px; align-items:start; }
.report-center .panel { border-color:#856b574f; }
.report-cover { position:relative; isolation:isolate; overflow:hidden; align-content:start; background:radial-gradient(ellipse at 20% 8%,#5b3e69b0,transparent 72%),linear-gradient(145deg,#261932eb,#17101fea); box-shadow:0 12px 28px #0c07116e,inset 0 1px #f1dca740; }
.report-tile-media { display:flex; align-items:center; gap:8px; }
.report-tile-media > image { width:70px; height:46px; border-radius:5px; }
.report-hero { width:100%; height:clamp(110px, 12vw, 190px); border-radius:9px; }
.report-tile-sample { color:#f8dec7; font-size:14px; line-height:1.55; }
.topic-tile { background:radial-gradient(ellipse at 12% 5%,var(--topic-glow,#5b3e69),transparent 76%),linear-gradient(145deg,#241831,#17101f); }
.topic-love { --topic-glow:#64374f; }
.topic-career { --topic-glow:#58432c; }
.topic-relationships { --topic-glow:#344d50; }
.topic-choices { --topic-glow:#3d4872; }
.topic-self { --topic-glow:#554275; }
.topic-daily { --topic-glow:#61493b; }
.report-paper { position:absolute; inset:0; width:100%; height:100%; opacity:.27; z-index:-1; pointer-events:none; }
.report-motif { display:grid; place-items:center; width:52px; height:52px; border-radius:50%; border:1px solid #cda57880; background:#190f2577; box-shadow:inset 0 1px #f4d69480,0 4px 13px #0d0718bf; }
.report-motif :deep(image) { width:32px; height:32px; }
.source-pin { padding:10px 12px; gap:5px; border-left:2px solid #ad8c60; background:#140e1c7a; }
.report-excerpt { white-space:pre-line; line-height:1.72; overflow-wrap:anywhere; }
.chapter-index { display:none; }
.report-actions { flex-wrap:wrap; }
.report-summary { box-shadow:inset 0 1px #d6b66c40; }
@media (max-width: 767px) {
  .report-grid { gap:12px; }
  .preview-cover { padding:12px 15px; gap:5px; }
  .preview-cover .report-hero, .preview-cover .preview-motif { display:none; }
  .report-tile-media > image { display:none; }
  .generated-report-grid { grid-template-areas:"summary" "body" "sidebar"; }
  .report-summary { grid-area:summary; }
  .report-sidebar { grid-area:sidebar; }
  .report-body { grid-area:body; }
}
/* #ifdef H5 */
@media (min-width: 768px) {
  .report-grid { grid-template-columns:minmax(245px, .78fr) minmax(0, 2fr); }
  .report-preview { grid-template-areas:"cover example" "source example"; }
  .preview-cover { grid-area:cover; }
  .preview-example { grid-area:example; }
  .preview-source { grid-area:source; }
  .generated-report-grid { grid-template-areas:"sidebar summary" "sidebar body"; }
  .generated-report-grid .report-sidebar { grid-area:sidebar; }
  .generated-report-grid .report-summary { grid-area:summary; }
  .generated-report-grid .report-body { grid-area:body; }
  .report-sidebar { position:sticky; top:calc(var(--shell-header-height) + 16px); }
  .chapter-index { display:grid; }
  .chapter-index-list { max-height:32vh; }
  .index-link { display:block; text-align:left; width:100%; white-space:normal; }
}
@media (hover:hover) {
  .report-cover:any-link:hover { border-color:#d6b66c99; box-shadow:0 14px 34px #08040c8a,inset 0 1px #f1dca760; }
}
/* #endif */
</style>
