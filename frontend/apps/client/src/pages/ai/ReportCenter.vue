<script setup lang="ts">
import { reportEvidenceRows } from '../../shared/readingText'
import ResultQuestion from '../../features/ai/ResultQuestion.vue'
import InterpretationPanel from '../../features/divination/InterpretationPanel.vue'
import { reportInterpretation } from '../../features/divination/interpretation'
import { computed, nextTick, onMounted, onScopeDispose, ref, shallowRef, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import ArtworkThumbnail from '../../components/ArtworkThumbnail.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { accountStore, ApiError, apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { reportArtwork, reportPlaceholder, silkTexture } from '../../shared/artwork'
import { confirmAction, destination, go, toast, type Query } from '../../shared/navigation'
import { beijingStamp } from '../../shared/beijingTime'
import { displayDate } from '../../shared/storage'
import { fetchReading, loadReadingSummaries, readings, refreshReadings, updateReading, type Reading } from '../../features/divination/records'
import { benefits, quotaStatus, refreshBenefits, reportPolishQuotaBlocked } from '../../features/commerce/benefits'
import { benefitDestination } from '../../features/commerce/benefitFlow'
import AllowanceNotice from '../../features/commerce/AllowanceNotice.vue'
import ReportChapters from './ReportChapters.vue'
import ReportSample from './ReportSample.vue'
import ReportFeedbackPanel from './ReportFeedbackPanel.vue'
import { concerns } from '../../features/catalog/concerns'
import { usePublishedCopy } from '../../features/catalog/contentOps'
import { reportSourceTarget, reportThemes } from '../../features/ai/reportThemes'
import {
  allowsReport, deleteRemoteReport, generateRemoteReport, hydrateReport, loadMatchingReports, loadReportExample, loadReportParticipation,
  loadReportHistory, loadReportTemplates, polishRemoteReport, reportEvidenceTarget, reportPageSize, type ReportParticipation, type ReportTemplate,
} from '../../features/ai/reports'
import { officialRoles, reports, roleForReading, type Report, type ReportSection } from '../../features/ai/state'
import { newRemoteSession, roleKinds } from '../../features/ai/remote'

import { focusAccountLink } from '../../features/account/returnFocus'
import { usePageAnchor } from '../../shared/listViewport'

const props = defineProps<{ view: string; query: Query; activation: number; readScroll?: () => number }>()
const member = computed(() => identity.value && !identity.value.is_guest)
const templates = ref<ReportTemplate[]>([])
const editorialCopy = usePublishedCopy('report', computed(() => templates.value.map(item => item.id)))
const participation = ref<ReportParticipation>()
const category = ref(props.view === 'reports' ? props.query.category || '全部' : '全部')
const showSourceFilters = ref(category.value !== '全部')
const requestedTopic = props.query.topic || ''
const topic = ref(Object.prototype.hasOwnProperty.call(reportThemes, requestedTopic) ? requestedTopic : '')
const chapters = ref<InstanceType<typeof ReportChapters>>()
const chapterMenu = ref(false)
const summaryEvidence = ref<ReportSection>()
const activeView = computed(() => props.view)
const search = ref('')
const loading = ref(true)
const pending = ref(false)
const error = ref('')
const example = ref<Awaited<ReturnType<typeof loadReportExample>>>()
const inlinePreview = ref('')
const inlineError = ref('')
const sourceError = ref('')
const sourceChecking = ref(false)
const sourceId = ref(props.query.source || '')
const report = computed(() => reports.state.value.find(item => item.id === props.query.id))
async function askAboutReport(item: Report) {
  const helper = officialRoles.find(role => role.id === 'report')
  if (!item.online || !helper || pending.value) return
  pending.value = true
  try {
    const chat = await newRemoteSession(helper, undefined, undefined, undefined, item.id)
    await go(destination('ai', 'chat', { id: chat.id, from: 'report', sourceReport: item.id }))
  } catch (cause) {
    toast(apiMessage(cause))
  } finally {
    pending.value = false
  }
}
const followUpRole = computed(() => {
  const kind = report.value?.sourceMeta?.kind
  return kind && roleKinds('report').includes(kind) ? 'report' : roleForReading(kind)
})
const template = computed(() => templates.value.find(item => item.id === (report.value?.template || props.query.id)))
const canPolish = computed(() => report.value?.online && report.value.source && !report.value.polish?.length && template.value?.ai_available && report.value.sourceMeta?.template_version)
const validReadings = computed(() => readings.state.value.filter(item => item.saved && template.value && allowsReport(template.value, item)))
const rawSource = computed(() => readings.state.value.find(item => item.id === sourceId.value))
const unsavedSource = computed(() => rawSource.value && !rawSource.value.saved && template.value && allowsReport(template.value, rawSource.value) ? rawSource.value : undefined)
const matching = shallowRef<Report[]>([])
const sameVersion = computed(() => matching.value.find(item => item.sourceMeta?.template_version === template.value?.version))
const olderVersion = computed(() => matching.value.find(item => (item.sourceMeta?.template_version || '1') !== template.value?.version))
const sourceOffset = ref<number | null>(null)
const sourcePagePending = ref(false)
const savingSource = ref(false)
const preferSource = usePageAnchor()
function jumpToSource() { preferSource('#report-source', 112) }
const sourceReturn = computed(() => template.value ? {
  from: 'report-preview', reportTemplate: template.value.id, reportTopic: props.query.topic, reportCategory: props.query.category,
} : {})
const previewSourceTarget = computed(() => sourceId.value ? destination('account', 'result', { id: sourceId.value, ...sourceReturn.value }) : undefined)
const selected = computed(() => validReadings.value.find(item => item.id === sourceId.value))
const sourceOptions = computed(() => [{ value: '', label: '请选择体验记录' }, ...validReadings.value.map(item => ({
  value: item.id, label: [item.title, sourceObject(item), recordDate(item)].filter(Boolean).join(' · '),
}))])
const categories = computed(() => props.view === 'my-reports' ? ['全部', '八字', '占星', '紫微', '塔罗', '六爻', '通用']
  : ['全部', ...new Set(templates.value.map(item => item.category))])
const visibleTemplates = computed(() => templates.value.filter(item => (!topic.value || item.topic === topic.value || reportThemes[topic.value]?.includes(item.id))
  && (category.value === '全部' || item.category === category.value)))
const inlineTemplate = computed(() => visibleTemplates.value.find(item => item.id === inlinePreview.value))
const historyState = accountStore<{ search: string; category: string; trigger: string; loaded?: number }>('report-history-view', { search: '', category: '全部', trigger: '' })
const historyRows = shallowRef<Report[]>([])
const historyPending = ref(false)
const historyMore = ref(false)
const historyError = ref('')
const trigger = ref('')
const visibleReports = computed(() => {
  const local = reports.state.value.filter(item => !item.online
    && (category.value === '全部' || item.category === category.value)
    && [item.title, item.source?.title, item.createdAt, item.sections[0]?.content].join(' ').includes(search.value.trim()))
  return [...new Map([...local, ...historyRows.value].map(item => [item.id, item])).values()]
    .sort((a, b) => (b.createdTime || b.createdAt).localeCompare(a.createdTime || a.createdAt))
})
const firstSource = computed(() => {
  if (!member.value || search.value || category.value !== '全部') return
  for (const reading of readings.state.value) {
    const match = templates.value.find(item => item.base_available && allowsReport(item, reading))
    if (match) return { reading, template: match }
  }
})
const coverIcons: Record<string, string> = { tarot: 'tarot', liuyao: 'liuyao', bazi: 'bazi', 'match-bazi': 'match', astro: 'chart', review: 'note', ziwei: 'chart' }
const topicIcons: Record<string, string> = { love: 'match', career: 'bazi', relationships: 'user', choices: 'liuyao', self: 'chart', daily: 'today' }
const reportRequests = accountStore<{ data: string; key: string }[]>('report-requests', [])
const confirming = shallowRef<{ template: ReportTemplate; reading: Reading; owner: string }>()
const generationError = ref('')
const recovery = computed(() => {
  if (!template.value || !sourceId.value) return undefined
  return reportRequests.state.value.find(entry => {
    const [id, , source] = entry.data.split(':')
    return id === template.value?.id && source === sourceId.value
  })
})
const reportQuotaStatus = computed(() => quotaStatus(benefits.value, 'report'))
const noQuota = computed(() => reportQuotaStatus.value === 'all_reserved' || reportQuotaStatus.value === 'exhausted')
const polishQuotaBlocked = computed(() => reportPolishQuotaBlocked(benefits.value))
const currentQuotaMessage = computed(() => reportQuotaStatus.value === 'all_reserved'
  ? '剩余报告次数正在暂占。请求完成或释放后可刷新核对。'
  : '今日报告额度已用完。可查看已交付报告和原始记录。')
const benefitPreview = computed(() => benefitDestination('preview', template.value?.id, sourceId.value || undefined, {
  topic: props.query.topic, category: props.query.category, from: props.query.from,
}))
const benefitReport = computed(() => benefitDestination('report', report.value?.id, undefined, {
  chapter: props.query.chapter, anchor: 'report-actions',
}))
let loadRun = 0
let historyRun = 0
let sourceVisit: Set<string> | undefined
let filterTimer: ReturnType<typeof setTimeout> | undefined
let disposed = false
onScopeDispose(() => { disposed = true; clearTimeout(filterTimer) })
const reportAction = computed(() => report.value?.sourceMeta?.next_action
  || report.value?.sections.find(part => ['这件事可以怎么做', '下一步'].includes(part.title))?.content)

function sourceObject(item: Reading) {
  const config = item.snapshot?.configuration
  return item.profileName || config?.profile_name || config?.chart?.name ||
    config?.members?.map(member => member.name).filter(Boolean).join('、')
}

function recordDate(item: Reading) {
  if (item.kind === 'daily') return displayDate(item.date)
  return item.createdAt ? beijingStamp(item.createdAt, true) : displayDate(item.date)
}

function previewTarget(id: string) {
  return destination('ai', 'preview', {
    id, source: props.query.source, topic: topic.value || undefined, from: 'report-catalog',
    category: category.value === '全部' ? undefined : category.value,
  })
}

async function showInline(id: string) {
  inlinePreview.value = id
  inlineError.value = ''
  example.value = undefined
  try {
    const sample = await loadReportExample(id)
    if (inlinePreview.value === id && !disposed) example.value = sample
  } catch (cause) {
    if (inlinePreview.value === id && !disposed) inlineError.value = apiMessage(cause)
  }
}

function clearFilters() {
  topic.value = ''
  category.value = '全部'
  showSourceFilters.value = false
}

function historyLabel(item: Report) {
  const theme = concerns.find(value => value.id === item.sourceMeta?.topic)?.title
  return [theme || item.category, item.sourceMeta?.object || item.sourceMeta?.title || item.source?.title, item.createdAt, item.online ? '已交付' : '本机'].filter(Boolean).join(' · ')
}

function leaveHistory(id: string) {
  trigger.value = id
  historyState.write({ search: search.value, category: category.value, trigger: id, loaded: historyRows.value.length })
}

async function restoreTrigger() {
  const id = trigger.value
  if (!id || !visibleReports.value.some(item => item.id === id)) return
  await nextTick()
  // #ifdef H5
  document.getElementById('report-history-' + id)?.focus({ preventScroll: true })
  // #endif
  uni.pageScrollTo({ selector: '#report-history-' + id, duration: 0 })
}

async function loadHistory(append = false, restore = false) {
  const owner = identity.value?.id
  if (!live || !member.value || (append && (historyPending.value || !historyMore.value))) return
  const run = ++historyRun
  historyPending.value = true
  historyError.value = ''
  const term = search.value.trim()
  const filter = category.value === '全部' ? '' : category.value
  try {
    const offset = append ? historyRows.value.length : 0
    let page = await loadReportHistory(term, filter, offset)
    const rows = [...page]
    const before = restore ? historyState.state.value.loaded || 0 : 0
    while (!disposed && run === historyRun && identity.value?.id === owner && page.length === reportPageSize
      && rows.length < before && !rows.some(item => item.id === trigger.value)) {
      page = await loadReportHistory(term, filter, rows.length)
      rows.push(...page)
    }
    if (disposed || run !== historyRun || identity.value?.id !== owner) return
    historyRows.value = [...new Map([...(append ? historyRows.value : []), ...rows].map(item => [item.id, item])).values()]
    historyMore.value = page.length === reportPageSize
    if (restore) await restoreTrigger()
  } catch (cause) {
    if (run === historyRun) historyError.value = apiMessage(cause)
  } finally {
    if (run === historyRun) historyPending.value = false
  }
}

watch([search, category], () => {
  if (props.view !== 'my-reports' || loading.value) return
  trigger.value = ''
  historyRun++
  historyRows.value = []
  historyMore.value = false
  historyPending.value = true
  clearTimeout(filterTimer)
  filterTimer = setTimeout(() => void loadHistory(), 180)
})
let originalOpened = false
const scrollToOriginal = usePageAnchor()
function returnToOriginalLink() {
  if (!originalOpened) return
  originalOpened = false
  void focusAccountLink('report-original-reading')
}
watch([report, () => props.query.anchor], ([entry, anchor]) => {
  if (entry && anchor === 'report-actions' && !props.query.chapter) void nextTick(() => scrollToOriginal('#report-actions', 112))
  if (entry && anchor === 'original-reading') void nextTick(() => {
    scrollToOriginal('#report-original-reading', 112)
    void focusAccountLink('report-original-reading')
  })
}, { immediate: true })
watch(() => props.activation, () => {
  returnToOriginalLink()
  if (props.view === 'my-reports' && trigger.value && !loading.value) void restoreTrigger()
  if (props.view === 'preview' && sourceVisit && member.value) void refreshSourceAfterVisit()
  if (props.view === 'preview' && member.value) void refreshBenefits()
})

if (live && ['reports', 'preview'].includes(props.view)) {
  watch(() => props.activation, (_value, _before, onCleanup) => {
    let active = true
    onCleanup(() => { active = false })
    void loadReportParticipation().then(value => { if (active) participation.value = value })
      .catch(() => { if (active) participation.value = undefined })
  }, { immediate: true })
}

onMounted(load)
async function load() {
  const run = ++loadRun
  const current = () => run === loadRun && !disposed
  error.value = ''
  sourceError.value = ''
  matching.value = []
  loading.value = true
  try {
    await restoreIdentity()
    if (!current()) return
    if (member.value && (props.view === 'preview' || props.view === 'report')) refreshBenefits()
    if (props.view === 'my-reports') {
      const retained = historyState.state.value
      search.value = retained.search
      category.value = retained.category
      trigger.value = retained.trigger
      await loadHistory(false, true)
      if (current() && live && member.value && !historyRows.value.length && !historyError.value) {
        await Promise.all([
          loadReportTemplates().then(data => { if (current()) templates.value = data }),
          refreshReadings(),
        ])
      }
      return
    }
    if (props.view === 'report' && props.query.id) await hydrateReport(props.query.id)
    if (!current()) return
    if (live && props.view !== 'my-reports') {
      try {
        const data = await loadReportTemplates()
        if (current()) templates.value = data
      } catch (cause) {
        if (props.view !== 'report' || !report.value) throw cause
      }
    }
    if (props.view === 'preview' && template.value) {
      const jobs: Promise<unknown>[] = [
        loadReportExample(template.value.id).then(value => { if (current()) example.value = value }),
      ]
      if (member.value) jobs.push(loadSavedSources())
      await Promise.all(jobs)
      if (current() && member.value) {
        if (!sourceId.value) sourceId.value = reportRequests.state.value.find(entry => entry.data.split(':')[0] === template.value?.id)?.data.split(':')[2] || ''
        if (sourceId.value) await verifySource(sourceId.value)
      }
      if (current() && props.query.anchor === 'report-source') await nextTick(jumpToSource)
    }
  } catch (cause) {
    if (current()) error.value = apiMessage(cause)
  } finally {
    if (current()) loading.value = false
  }
}

function openSource(spec: ReportTemplate) {
  sourceVisit = new Set(validReadings.value.map(item => item.id))
  void go(reportSourceTarget(spec.section, spec.view, spec.id, props.query))
}

async function loadSavedSources(offset = 0) {
  const owner = identity.value?.id
  if (sourcePagePending.value) return
  sourcePagePending.value = true
  try {
    const page = await loadReadingSummaries({ saved: true, limit: 100, offset })
    if (!disposed && identity.value?.id === owner) sourceOffset.value = page.next
  } catch (cause) {
    if (!disposed && identity.value?.id === owner) sourceError.value = apiMessage(cause)
  } finally {
    if (!disposed && identity.value?.id === owner) sourcePagePending.value = false
  }
}

async function refreshSourceAfterVisit() {
  const before = sourceVisit
  sourceVisit = undefined
  const owner = identity.value?.id
  await loadSavedSources()
  if (disposed || identity.value?.id !== owner || sourceId.value) return
  const added = validReadings.value.find(item => !before?.has(item.id))
  if (added) sourceId.value = added.id
}

async function saveSource() {
  const item = unsavedSource.value
  const owner = identity.value?.id
  if (!item || savingSource.value) return
  savingSource.value = true
  sourceError.value = ''
  try {
    await updateReading(item.id, { saved: true })
    if (!disposed && owner === identity.value?.id && item.id === sourceId.value) await verifySource(item.id)
  } catch (cause) {
    if (!disposed && owner === identity.value?.id) sourceError.value = apiMessage(cause)
  } finally {
    if (!disposed && owner === identity.value?.id) savingSource.value = false
  }
}

function participationLabel(item: ReportTemplate) {
  const stats = participation.value
  if (!stats || stats.version !== item.version) return ''
  const feedback = stats.feedback[item.id]
  if (feedback) return `截至目前，本版共有 ${feedback.respondents} 人反馈，其中 ${feedback.helpful} 人觉得有帮助`
  const generated = stats.generated[item.id]
  return generated ? `截至目前，本版已生成并保留 ${generated} 份报告` : ''
}

async function verifySource(id: string) {
  const owner = identity.value?.id
  const current = () => !disposed && owner === identity.value?.id && id === sourceId.value
  sourceChecking.value = true
  try {
    const record = await fetchReading(id)
    const spec = template.value
    if (!current() || !spec) return
    if (!record || !allowsReport(spec, record)) {
      if (!recovery.value) {
        sourceId.value = ''
        sourceError.value = '原始记录不可用或不适合此模板，请另选一份。'
      }
      return
    }
    if (!record.saved) return
    const matches = await loadMatchingReports(spec.id, id).catch(() => [] as Report[])
    if (current() && template.value?.id === spec.id) matching.value = matches
  } catch (cause) {
    if (current() && !recovery.value) {
      if (cause instanceof ApiError && cause.status === 404) sourceId.value = ''
      sourceError.value = '无法读取所选记录，请另选一份或重试。'
    }
  } finally {
    if (current() || !sourceId.value) sourceChecking.value = false
  }
}

watch(sourceId, (id, previous) => {
  generationError.value = ''
  matching.value = []
  if (!id) { sourceChecking.value = false; return }
  if (id === previous || loading.value) return
  sourceError.value = ''
  void verifySource(id)
})

watch(() => identity.value?.id, (id, before) => {
  if (!before || before === id) return
  confirming.value = undefined
  summaryEvidence.value = undefined
  chapterMenu.value = false
  generationError.value = ''
  pending.value = false
  sourcePagePending.value = false
  sourceOffset.value = null
  savingSource.value = false
  historyRun++
  historyRows.value = []
  historyMore.value = false
  historyPending.value = false
  trigger.value = ''; historyError.value = ''; templates.value = []
  if (props.view === 'preview') sourceId.value = props.query.source || ''
  void load()
}, { flush: 'sync' })

function confirmGeneration() {
  const owner = identity.value?.id
  const spec = template.value
  const reading = selected.value
  if (owner && spec?.base_available && reading && !sameVersion.value && !sourceChecking.value && !pending.value && !noQuota.value) {
    generationError.value = ''
    confirming.value = { template: spec, reading, owner }
  }
}

function forgetRequest(key: string) {
  reportRequests.write(reportRequests.state.value.filter(entry => entry.key !== key))
}

async function generate(retry = false) {
  const accepted = confirming.value
  const owner = identity.value?.id
  const oldRequest = retry ? recovery.value : undefined
  if (!owner || !member.value || pending.value || (!oldRequest && (!accepted || accepted.owner !== owner))) return
  const data = oldRequest?.data || [accepted!.template.id, accepted!.template.version, accepted!.reading.id, accepted!.reading.version].join(':')
  const previous = reportRequests.state.value
  const request = oldRequest || previous.find(entry => entry.data === data) || { data, key: requestId() }
  if (!previous.includes(request) && !reportRequests.write([request, ...previous].slice(0, 24))) {
    generationError.value = '无法保存本次请求，请检查设备剩余空间后重试。'
    return
  }
  const [templateId, version, readingId] = data.split(':')
  if (!templateId || !version || !readingId) return
  pending.value = true
  generationError.value = ''
  const current = () => !disposed && identity.value?.id === owner
  try {
    const outcome = await generateRemoteReport(templateId, version, readingId, request.key)
    if (outcome && current()) {
      forgetRequest(request.key)
      confirming.value = undefined
      void go(destination('ai', 'report', { id: outcome.id }), 'replace')
    }
  } catch (cause) {
    if (!current()) return
    confirming.value = undefined
    if (cause instanceof ApiError && ['report_template_changed', 'idempotency_conflict', 'quota_already_delivered'].includes(cause.code)) {
      forgetRequest(request.key)
      await load()
      if (current()) generationError.value = cause.code === 'report_template_changed'
        ? '模板版本已变更。请核对新版资料与额度，再确认生成。' : apiMessage(cause)
    } else if (cause instanceof ApiError && [404, 422, 429].includes(cause.status)) {
      forgetRequest(request.key)
      if (cause.status === 404 || cause.status === 422 && cause.code === 'incompatible_report') { sourceId.value = ''; await nextTick() }
      if (current()) generationError.value = apiMessage(cause)
    } else {
      generationError.value = cause instanceof ApiError && cause.code === 'report_generation_failed'
        ? apiMessage(cause) : '暂时无法确认生成结果。可沿用原请求编号核对或重试。'
    }
  } finally {
    if (current()) { pending.value = false; refreshBenefits() }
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
  if (pending.value || polishQuotaBlocked.value) return
  pending.value = true
  error.value = ''
  try { await polishRemoteReport(item) } catch (cause) { error.value = apiMessage(cause) }
  finally { pending.value = false; refreshBenefits() }
}

function jump(index: number) {
  void chapters.value?.jump(index)
}
async function jumpFromMenu(index: number) {
  chapterMenu.value = false
  await nextTick()
  jump(index)
}

function jumpToActions() {
  uni.pageScrollTo({ selector: '#report-actions', duration: 220 })
}
</script>

<template>
  <view class="stack report-center">
    <view v-if="error && (activeView !== 'report' || report)" class="notice stack" role="alert">
      <text>{{ error }}</text><button class="link" :disabled="loading || pending" @tap="load">刷新资料</button>
    </view>
    <text v-if="loading" class="muted" role="status">正在读取报告资料…</text>
    <template v-if="activeView === 'reports' || activeView === 'my-reports'">
      <view class="section-heading">
        <text class="section-title">{{ view === 'reports' ? '报告目录' : '我的报告' }}</text>
        <NavLink class="btn" :to="destination('ai', view === 'reports' ? 'my-reports' : 'reports', view === 'reports' ? undefined : { catalog: '1' })">{{ view === 'reports' ? '我的报告' : '看一份样章' }}</NavLink>
      </view>
      <template v-if="view === 'reports'">
        <scroll-view scroll-x class="report-topics" :show-scrollbar="false" aria-label="报告主题">
          <view class="report-topic-tabs">
            <button class="chip" :class="{ selected: !topic }" :aria-pressed="!topic" @tap="topic = ''">全部</button>
            <button v-for="item in concerns" :key="item.id" class="chip" :class="{ selected: topic === item.id }"
              :aria-pressed="topic === item.id" @tap="topic = item.id">{{ item.title }}</button>
          </view>
        </scroll-view>
        <view class="filter-actions">
          <button class="link" :aria-expanded="showSourceFilters" @tap="showSourceFilters = !showSourceFilters">
            {{ showSourceFilters ? '收起来源筛选' : '筛选来源' }}{{ category === '全部' ? '' : ' · ' + category }}
          </button>
          <button v-if="category !== '全部' || topic" class="link" @tap="clearFilters">清除筛选</button>
        </view>
        <view v-if="showSourceFilters" class="chips report-source-filters" aria-label="报告来源">
          <button v-for="item in categories" :key="item" class="chip" :class="{ selected: category === item }"
            :aria-pressed="category === item" @tap="category = item">{{ item === '全部' ? '全部来源' : item }}</button>
        </view>
        <view v-if="visibleTemplates.length" class="report-catalog" :class="{ 'with-inline': inlineTemplate }">
          <view class="report-tiles">
            <view v-for="(item, index) in visibleTemplates" :key="item.id" class="panel report-cover report-tile"
              :class="item.topic ? ['topic-tile', 'topic-' + item.topic] : undefined">
              <view class="report-tile-heading">
                <ArtworkThumbnail :src="reportArtwork(item.topic)" :eager="index === 0">
                  <AppIcon :name="topicIcons[item.topic || ''] || coverIcons[item.id]" />
                </ArtworkThumbnail>
                <view class="report-tile-title">
                  <text class="panel-head">{{ editorialCopy[item.id]?.content.title || item.name }}</text>
                  <text class="small muted">{{ item.requires }}</text>
                  <text class="small gold">{{ item.base_available ? '可用记录生成' : '仅开放样章' }}</text>
                </view>
              </view>
              <text v-if="item.sample_summary" class="report-tile-sample">样例 · {{ item.sample_summary }}</text>
              <view class="sample-entry">
                <NavLink class="link sample-route" :to="previewTarget(item.id)">看样例</NavLink>
                <!-- #ifdef H5 -->
                <button class="link sample-inline" :aria-pressed="inlineTemplate?.id === item.id" @tap="showInline(item.id)">看样例</button>
                <!-- #endif -->
                <text v-if="participationLabel(item)" class="muted small">{{ participationLabel(item) }}</text>
              </view>
            </view>
          </view>
          <!-- #ifdef H5 -->
          <view v-if="inlineTemplate" class="catalog-preview stack">
            <view class="panel inline-heading">
              <text class="panel-head">{{ inlineTemplate.name }}</text>
              <NavLink class="link" :to="previewTarget(inlineTemplate.id)">打开模板</NavLink>
            </view>
            <ReportSample v-if="example" :key="inlineTemplate.id" :example="example" :participation="participationLabel(inlineTemplate)" />
            <view v-else-if="inlineError" class="panel stack">
              <text>{{ inlineError }}</text><button class="link" @tap="showInline(inlineTemplate.id)">重试读取样例</button>
            </view>
            <text v-else class="muted" role="status">正在读取样例…</text>
          </view>
          <!-- #endif -->
        </view>
        <view v-else-if="!loading && !error" class="panel stack">
          <text>没有符合筛选条件的报告。</text>
          <button v-if="topic || category !== '全部'" class="link" @tap="clearFilters">查看全部报告</button>
        </view>
      </template>
      <template v-if="view === 'my-reports'">
        <view v-if="member || visibleReports.length" class="panel stack">
          <input v-model="search" class="field" maxlength="120" aria-label="搜索我的报告" placeholder="按主题、资料、摘要或日期搜索" />
          <view class="chips" aria-label="按报告类型筛选">
            <button v-for="item in categories" :key="item" class="chip" :class="{ selected: category === item }"
              :aria-pressed="category === item" @tap="category = item">{{ item }}</button>
          </view>
          <NavLink v-for="item in visibleReports" :id="'report-history-' + item.id" :key="item.id" class="row-link history-row"
            :class="{ 'history-selected': trigger === item.id }" :to="destination('ai', 'report', { id: item.id })"
            @tap="leaveHistory(item.id)" @click="leaveHistory(item.id)">
            <text class="block content-title">{{ item.title }}</text>
            <text v-if="item.sections[0]?.content || item.sourceMeta?.summary" class="report-history-summary">{{ item.sections[0]?.content || item.sourceMeta?.summary }}</text>
            <text class="muted small">{{ historyLabel(item) }}</text>
          </NavLink>
          <view v-if="historyError" class="notice" role="alert"><text>{{ historyError }}</text><button class="link" @tap="loadHistory()">重试</button></view>
          <text v-if="historyPending" role="status" class="muted">正在查找报告…</text>
          <button v-else-if="historyMore" class="btn" @tap="loadHistory(true)">加载较早报告</button>
          <template v-else-if="!loading && !historyError && !visibleReports.length">
            <text class="muted">{{ search || category !== '全部' ? '没有匹配的报告。' : '你还没有报告。' }}</text>
            <button v-if="search || category !== '全部'" class="link" @tap="search = ''; category = '全部'">清除筛选</button>
            <template v-else-if="firstSource">
              <text>{{ firstSource.reading.title }} · {{ recordDate(firstSource.reading) }}</text>
              <NavLink class="btn primary" :to="destination('ai', 'preview', { id: firstSource.template.id, source: firstSource.reading.id })">用这份记录生成{{ firstSource.template.name }}</NavLink>
            </template>
            <template v-else>
              <text>做一次八字测算后，可以用保存的结果生成第一份报告。</text>
              <NavLink class="btn primary" :to="reportSourceTarget('charts', 'bazi', 'bazi', query)">开始八字测算</NavLink>
            </template>
          </template>
        </view>
        <view v-else-if="!loading" class="panel stack">
          <NavLink class="btn primary" :to="destination('login', undefined, { next: 'ai', nextView: 'my-reports' })">登录查看我的报告</NavLink>
        </view>
      </template>
    </template>

    <template v-else-if="activeView === 'preview'">
      <view v-if="template" class="report-grid report-preview">
        <view class="panel stack report-cover preview-cover">
          <view v-if="!template.topic" class="report-hero">
            <ArtworkThumbnail fill fit="contain" :src="reportPlaceholder"><AppIcon name="note" /></ArtworkThumbnail>
          </view>
          <view class="preview-heading">
            <ArtworkThumbnail v-if="template.topic" preview :src="reportArtwork(template.topic, true)">
              <AppIcon :name="topicIcons[template.topic]" />
            </ArtworkThumbnail>
            <text class="panel-head">{{ editorialCopy[template.id]?.content.title || template.name }}</text>
          </view>
          <text>{{ editorialCopy[template.id]?.content.text || template.description }}</text>
        </view>
        <ReportSample v-if="example" class="preview-example" :example="example" :participation="participationLabel(template)" generation-link @conditions="jumpToSource" />
        <view id="report-source" class="panel stack preview-source">
          <text class="panel-head">本次资料与消耗</text>
          <text class="muted small">所需资料 · {{ template.requires }}</text>
          <text v-if="template.base_available && template.quota" class="gold small">{{ template.quota }}</text>
          <text v-if="template.base_available && template.delivery" class="small">{{ template.delivery }}</text>
          <text v-if="template.chapters?.length" class="muted small">样章目录 · {{ template.chapters.join('、') }}</text>
          <template v-if="member && template.base_available">
            <AllowanceNotice kind="report" :to="benefitPreview" description="基础报告保存成功后计 1 次报告额度。" />
            <NavLink class="link" :to="{ ...benefitPreview, view: 'payment' }">支付说明</NavLink>
            <SelectField v-if="validReadings.length && !unsavedSource" v-model="sourceId" label="选择本次使用的已保存记录" :options="sourceOptions" />
            <button v-if="sourceOffset !== null && !unsavedSource" class="link" :disabled="sourcePagePending" @tap="loadSavedSources(sourceOffset)">加载更早保存的记录</button>
            <view v-if="unsavedSource" class="source-pin stack">
              <text>{{ unsavedSource.title }} · {{ recordDate(unsavedSource) }}</text>
              <text class="muted small">保存原记录后可用作报告资料。</text>
              <button class="btn" :disabled="savingSource" @tap="saveSource">{{ savingSource ? '正在保存…' : '保存这份记录' }}</button>
            </view>
            <view v-if="selected" class="source-pin stack">
              <text>{{ selected.title }} · {{ recordDate(selected) }}<text v-if="sourceObject(selected)"> · {{ sourceObject(selected) }}</text></text>
              <text v-if="selected.summary" class="small">{{ selected.summary }}</text>
            </view>
            <NavLink v-if="previewSourceTarget && (selected || unsavedSource)" class="link report-evidence-action" :to="previewSourceTarget">核对原始体验结果</NavLink>
            <NavLink v-if="olderVersion" class="btn" :to="destination('ai', 'report', { id: olderVersion.id })">查看上一次生成的报告</NavLink>
            <NavLink v-if="sameVersion" class="btn primary" :to="destination('ai', 'report', { id: sameVersion.id })">查看已交付报告</NavLink>
            <button v-else-if="recovery" class="btn primary" :disabled="loading || pending" @tap="generate(true)">{{ generationError ? '重试本次生成' : '核对上次生成' }}</button>
            <button v-else-if="validReadings.length && !unsavedSource" class="btn primary" :disabled="!selected || loading || sourceChecking || pending || noQuota || !template.base_available" @tap="confirmGeneration">确认资料并生成</button>
            <text v-if="pending" class="gold small" role="status">正在整理章节。报告保存前会暂占额度。</text>
            <text v-else-if="noQuota && !recovery && !sameVersion" class="muted small">{{ currentQuotaMessage }}</text>
            <text v-if="generationError" class="notice" role="alert">{{ generationError }}</text>
            <view v-if="sourceError" class="notice" role="alert"><text>{{ sourceError }}</text><button class="link" @tap="load">重试读取资料</button></view>
            <text v-if="template.ai_available" class="small muted">生成后可按需补充 AI 阅读提示。</text>
          </template>
          <NavLink v-else-if="!loading && template.base_available" class="btn primary"
            :to="destination('login', undefined, { next: 'ai', nextView: 'preview', id: template.id, source: sourceId || undefined, topic: query.topic, category: query.category, from: query.from })">登录并选择我的记录</NavLink>
          <button v-if="!loading && !selected && !unsavedSource && template.base_available" class="link report-evidence-action" role="button" tabindex="0"
            @tap="openSource(template)" @keydown.enter.prevent="openSource(template)"
            @keydown.space.prevent="openSource(template)">前往取得所需资料</button>
        </view>
      </view>
      <view v-else-if="!loading && !error" class="panel stack">
        <text>此模板暂未开放生成。已保存的旧报告可在我的报告中查看。</text>
        <NavLink class="btn" :to="destination('ai', 'reports', { catalog: '1' })">打开报告目录</NavLink>
      </view>
    </template>

    <template v-else-if="activeView === 'report'">
      <view v-if="report" class="report-grid generated-report-grid">
        <view id="generated-report-summary" class="panel stack report-summary">
          <text class="section-title">{{ report.title }}</text>
          <text class="gold small">本人报告 · {{ historyLabel(report) }}</text>
          <text class="report-excerpt" selectable>{{ report.sections[0]?.content }}</text>
          <InterpretationPanel :document="reportInterpretation(report.id, report.sections, report.sourceMeta?.version || '', reportAction || '')" button-only label="深入读这份报告" />
          <text v-if="reportAction && reportAction !== report.sections[0]?.content" class="report-excerpt"><text class="gold">可以试试</text> {{ reportAction }}</text>
          <view class="actions">
            <button v-if="report.sections[0]?.evidence?.length" class="link report-evidence-action" role="button" tabindex="0" aria-haspopup="dialog"
              @tap="summaryEvidence = report.sections[0]" @keydown.enter.prevent="summaryEvidence = report.sections[0]"
              @keydown.space.prevent="summaryEvidence = report.sections[0]">查看结论依据</button>
            <button class="link mobile-chapter-index" aria-haspopup="dialog" @tap="chapterMenu = true">章节目录</button>
            <NavLink class="link" :to="destination('ai', 'my-reports')">我的报告</NavLink>
            <ResultQuestion v-if="report.online && report.source && template?.id !== 'review'" :reading-id="report.source.id"
              :role-id="followUpRole" :scope="report.source.title + ' · 这份报告引用的原始体验'" />
          </view>
        </view>
        <view class="stack report-sidebar">
          <view class="panel stack report-cover">
            <image class="report-paper" :src="silkTexture" mode="aspectFill" lazy-load aria-hidden="true" />
            <view class="report-motif"><AppIcon :name="coverIcons[report.template] || 'note'" /></view>
            <text class="panel-head">报告资料</text>
            <text class="small gold">{{ report.createdAt }} · {{ report.online ? '报告生成时间' : '保存在本机的报告' }}</text>
            <text class="muted small" v-if="report.sourceMeta">{{ report.sourceMeta.title }}</text>
            <text v-if="report.template === 'review'" class="muted small">本次回顾取自生成时选中的 1 份已保存体验和当时的备注。</text>
            <text v-if="report.sourceMeta?.reading_day" class="muted small">原日签日期 {{ report.sourceMeta.reading_day }}</text>
            <NavLink v-if="report.source" id="report-original-reading" class="btn"
              :to="reportEvidenceTarget(report.source, report.id, undefined, undefined, undefined, 'original-reading')"
              @click="originalOpened = true" @tap="originalOpened = true">查看原始体验结果</NavLink>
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
          <ReportChapters ref="chapters" :initial-chapter="query.chapter" :appearance="activation" :read-scroll="readScroll" :key="report.id" :report-id="report.id" :sections="report.sections" :source="report.source" :version="report.sourceMeta?.version" :polish="report.polish" />
          <ReportFeedbackPanel v-if="report.online && member" :key="identity?.id + ':' + report.id" :report-id="report.id" />
          <view v-if="canPolish" class="panel stack">
            <text class="panel-head">AI 阅读提示</text>
            <AllowanceNotice kind="ai" :to="benefitReport" report-polish
              description="点击生成会将部分报告依据发送给模型，提示生成并保存后计 1 次。" />
            <view class="actions"><button class="btn" :disabled="pending || polishQuotaBlocked" @tap="polish(report)">{{ pending ? '正在整理依据…' : '生成 AI 阅读提示' }}</button></view>
          </view>
          <view id="report-actions" class="panel actions report-actions">
            <button v-if="report.online && member" class="btn" :disabled="pending" @tap="askAboutReport(report)">就这份报告向知微提问</button>
            <NavLink v-if="report.online && !canPolish" class="link" :to="benefitReport">查看体验权益</NavLink>
            <NavLink v-if="report.online" class="link" :to="{ ...benefitReport, view: 'payment' }">支付说明</NavLink>
            <NavLink v-if="template && report.source" class="btn" :to="destination('ai', 'preview', { id: report.template, source: report.source.id })">查看原资料可用版本</NavLink>
            <NavLink v-if="template" class="btn" :to="destination('ai', 'preview', { id: report.template })">换资料生成</NavLink>
            <NavLink v-if="report.online && report.source" class="btn" :to="destination('account', 'share-preview', { report: report.id })">分享摘要</NavLink>
            <button class="btn" @tap="remove(report)">删除报告</button>
          </view>
        </view>
      </view>
      <view v-else-if="!loading" class="panel stack">
        <text>{{ error || '请用生成这份报告的账号从我的报告打开。' }}</text>
        <NavLink class="btn primary" :to="destination('ai', 'my-reports')">打开我的报告</NavLink>
        <NavLink class="link" :to="destination('ai', 'reports', { catalog: '1' })">查看公开样例目录</NavLink>
        <button v-if="member && error" class="link" @tap="load">重试读取</button>
      </view>
    </template>
    <DetailDialog v-if="chapterMenu && report" title="章节目录" return-label="返回报告" start-expanded @close="chapterMenu = false">
      <view class="stack">
        <button v-for="(part, index) in report.sections" :key="part.id" class="btn index-link" @tap="jumpFromMenu(index)">{{ part.title }}</button>
      </view>
    </DetailDialog>
    <DetailDialog v-if="confirming" title="确认生成报告" category="资料与额度" return-label="返回修改" @close="confirming = undefined">
      <view class="stack">
        <text class="gold">{{ confirming.template.name }}</text>
        <text>{{ confirming.reading.title }} · {{ recordDate(confirming.reading) }}</text>
        <text v-if="confirming.reading.summary">{{ confirming.reading.summary }}</text>
        <text v-if="sourceObject(confirming.reading)" class="muted small">资料对象 · {{ sourceObject(confirming.reading) }}</text>
        <text v-if="confirming.template.delivery" class="small">{{ confirming.template.delivery }}</text>
        <AllowanceNotice kind="report" :to="benefitPreview"
          description="报告成功保存后计 1 次报告额度。" />
        <button class="btn primary" :disabled="pending || noQuota" @tap="generate()">{{ pending ? '正在生成…' : '确认生成并保存' }}</button>
        <text v-if="pending" role="status" class="muted">正在整理这次体验的章节与依据…</text>
        <text v-if="generationError" role="alert" class="notice">{{ generationError }}</text>
      </view>
    </DetailDialog>
    <DetailDialog v-if="summaryEvidence" :title="summaryEvidence.title" category="报告依据" return-label="返回报告"
      @close="summaryEvidence = undefined">
      <view class="stack">
        <view v-for="item in reportEvidenceRows(summaryEvidence.evidence)" :key="item.id" class="stack source-pin">
          <text class="gold">{{ item.label }}</text><text selectable>{{ item.excerpt }}</text>
          <NavLink v-if="activeView === 'report' && report?.source && (item.path || item.insight_id)" class="link"
            :to="reportEvidenceTarget(report.source, report.id, item)" @tap="summaryEvidence = undefined" @click="summaryEvidence = undefined">在原记录核对这条依据</NavLink>
        </view>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.report-grid { display:grid; gap:18px; align-items:start; }
.report-evidence-action { display:inline-flex; min-height: var(--control-height); align-items:center; justify-self:start; padding-inline:6px; }
.report-center .panel { border-color:#856b574f; }
.report-topics { width:100%; min-width:0; }
.report-topic-tabs { display:inline-flex; align-items:center; gap:6px; white-space:nowrap; }
.report-topic-tabs .chip { flex-shrink:0; margin:0; }
.filter-actions, .sample-entry, .inline-heading { display:flex; align-items:center; gap:10px; }
.filter-actions { margin-top:-5px; }
.filter-actions .link, .sample-entry .link { margin:0; }
.report-catalog, .report-tiles, .report-tile, .report-tile-title { display:grid; min-width:0; }
.report-catalog, .report-tiles { gap:12px; align-items:start; }
.report-tile { gap:8px; padding:12px 14px; }
.report-tile-heading { display:flex; gap:10px; align-items:center; min-width:0; }
.report-tile-title { gap:3px; }
.report-tile-heading .panel-head { font-size:16px; line-height:1.4; }
.sample-entry { flex-wrap:wrap; }
.sample-entry .link { display:inline-flex; align-items:center; min-height: var(--control-height); }
.sample-entry .sample-inline { display:none; }
.inline-heading { justify-content:space-between; }
.report-cover { position:relative; isolation:isolate; overflow:hidden; align-content:start; background:radial-gradient(ellipse at 20% 8%,#5b3e69b0,transparent 72%),linear-gradient(145deg,#261932eb,#17101fea); box-shadow:0 12px 28px #0c07116e,inset 0 1px #f1dca740; }
.report-hero { width:100%; height:clamp(110px,12vw,190px); overflow:hidden; border-radius:9px; background:var(--reading-contrast); }
.preview-heading { display:grid; gap:10px; }
.report-tile-sample { color:#f8dec7; font-size:14px; line-height:1.55; }
.topic-tile { background:radial-gradient(ellipse at 12% 5%,var(--topic-glow,#5b3e69),transparent 76%),linear-gradient(145deg,#241831,#17101f); }
.topic-love { --topic-glow:#64374f; }
.topic-career { --topic-glow:#58432c; }
.topic-relationships { --topic-glow:#344d50; }
.topic-choices { --topic-glow:#3d4872; }
.topic-self { --topic-glow:#554275; }
.topic-daily { --topic-glow:#61493b; }
.report-paper { position:absolute; inset:0; width:100%; height:100%; opacity:.27; z-index:-1; pointer-events:none; }
.report-motif { display:grid; place-items:center; width:52px; height:52px; border-radius:8px; border:1px solid #cda57880; background:#190f2577; box-shadow:inset 0 1px #f4d69480,0 4px 13px #0d0718bf; }
.report-motif :deep(.app-icon) { width:32px; height:32px; }
.source-pin { padding:10px 12px; gap:5px; border-left:2px solid #ad8c60; background:#140e1c7a; }
.report-excerpt { display:block; max-width:42em; white-space:pre-line; line-height:1.72; overflow-wrap:anywhere; }
.chapter-index { display:none; }
.report-actions { flex-wrap:wrap; }
.report-summary { box-shadow:inset 0 1px #d6b66c40; }
.history-row { display:grid; justify-items:start; gap:4px; padding:12px 8px; scroll-margin-top:calc(var(--shell-header-height) + 22px); }
.history-selected { outline:1px solid var(--gilt-edge); }
.report-history-summary { display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; line-height:1.5; }
@media (max-width: 899px) {
  .report-grid { gap:12px; }
  .preview-cover { padding:12px 15px; gap:5px; }
  .preview-cover .report-hero { display:none; }
  .preview-heading { display:flex; align-items:center; }
  .preview-heading :deep(.artwork-thumbnail.preview) { display:grid; width:42px; height:42px; }
  .generated-report-grid { grid-template-areas:"summary" "body" "sidebar"; }
  .report-summary { grid-area:summary; }
  .report-sidebar { grid-area:sidebar; }
  .report-body { grid-area:body; }
}
/* #ifdef H5 */
@media (min-width: 900px) {
  .report-tiles { grid-template-columns:repeat(2,minmax(0,1fr)); }
  .report-catalog.with-inline { grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:18px; }
  .with-inline .report-tiles { grid-template-columns:minmax(0,1fr); }
  .catalog-preview { position:sticky; top:calc(var(--shell-header-height) + 16px); max-height:calc(100vh - var(--shell-header-height) - 28px); overflow:auto; }
  .sample-entry .sample-inline { display:inline-flex; }
  .sample-entry .sample-route { display:none; }
  .report-grid { grid-template-columns:minmax(245px, .78fr) minmax(0, 2fr); }
  .report-preview { grid-template-areas:"cover example" "cover source"; }
  .preview-cover { grid-area:cover; }
  .preview-example { grid-area:example; }
  .preview-source { grid-area:source; }
  .generated-report-grid { grid-template-areas:"sidebar summary" "sidebar body"; }
  .generated-report-grid .report-sidebar { grid-area:sidebar; }
  .generated-report-grid .report-summary { grid-area:summary; }
  .generated-report-grid .report-body { grid-area:body; }
  .report-sidebar { position:sticky; top:calc(var(--shell-header-height) + 16px); }
  .chapter-index { display:grid; }
  .mobile-chapter-index { display:none; }
.chapter-index-list { max-height:32vh; overscroll-behavior:contain; }
  .index-link { display:block; text-align:left; width:100%; white-space:normal; }
}
@media (hover:hover) {
  .report-cover:any-link:hover { border-color:#d6b66c99; box-shadow:0 14px 34px #08040c8a,inset 0 1px #f1dca760; }
}
/* #endif */
</style>
