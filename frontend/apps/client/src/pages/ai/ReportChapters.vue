<script lang="ts">
import { reportEvidenceRows, reportSectionText } from '../../shared/readingText'
const chapterReturns = new Map<string, { index: number; top: number; opened: number[] }>()
</script>
<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { identity, live } from '../../shared/api'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import { benefitDestination } from '../../features/commerce/benefitFlow'
import { reportEvidenceTarget } from '../../features/ai/reports'
import type { Context, Report, ReportEvidence, ReportSection } from '../../features/ai/state'

const props = defineProps<{
  sections: ReportSection[]
  reportId?: string
  initialChapter?: string
  appearance?: number
  expandAll?: boolean
  readScroll?: () => number
  source?: Context
  version?: string
  polish?: Report['polish']
}>()
const opened = ref(props.expandAll ? props.sections.map((_, index) => index) : [0])
const evidenceView = ref<{ title: string; items: ReportEvidence[]; insight?: string; index?: number; top: number }>()
const memoryKey = computed(() => identity.value?.id + '/' + props.reportId)
function chapterId(index: number) { return props.sections[index]?.id || 'chapter-' + (index + 1) }
async function jump(index: number, top?: number) {
  if (!props.sections[index]) return
  if (!opened.value.includes(index)) opened.value = [...opened.value, index]
  await nextTick()
  if (top !== undefined) uni.pageScrollTo({ scrollTop: top, duration: 0 })
  else uni.pageScrollTo({ selector: '#report-chapter-' + index, duration: 0 })
  // #ifdef H5
  const el = document.getElementById('report-chapter-' + index)
  const trigger = el?.querySelector<HTMLElement>('.chapter-link') || el?.querySelector<HTMLElement>('.chapter-toggle')
  if (top === undefined) el?.scrollIntoView({ block: 'start' })
  else window.scrollTo(0, top)
  trigger?.focus({ preventScroll: true })
  // #endif
}
function restore() {
  const remembered = chapterReturns.get(memoryKey.value)
  if (remembered) {
    chapterReturns.delete(memoryKey.value)
    opened.value = remembered.opened
    void jump(remembered.index, remembered.top)
  } else if (props.initialChapter) void jump(props.sections.findIndex((_, i) => chapterId(i) === props.initialChapter))
}
function leave(item?: ReportEvidence) {
  let index = evidenceView.value?.index ?? -1
  if (index < 0 && item) index = props.sections.findIndex(part => part.evidence?.some(e => e.id === item.id))
  if (index >= 0) rememberChapter(index)
  evidenceView.value = undefined
}
function rememberChapter(index: number) {
  if (props.reportId) chapterReturns.set(memoryKey.value, {
    index, top: evidenceView.value?.top ?? readingTop(), opened: [...opened.value],
  })
}
onMounted(restore)
watch(() => props.appearance, restore)
defineExpose({ jump })
const allEvidence = computed(() => new Map(props.sections.flatMap(part => part.evidence || []).map(item => [item.id, item])))

function toggle(index: number) {
  opened.value = opened.value.includes(index) ? opened.value.filter(item => item !== index) : [...opened.value, index]
}
function readingTop() {
  // #ifdef H5
  return window.scrollY
  // #endif
  // #ifndef H5
  return props.readScroll?.() || 0
  // #endif
}
function showNote(ids: string[]) {
  evidenceView.value = { title: 'AI 阅读提示的依据', items: ids.flatMap(id => allEvidence.value.get(id) || []), top: readingTop() }
}
function showChapter(part: ReportSection) {
  evidenceView.value = { title: part.title, items: part.evidence || [], index: props.sections.indexOf(part),
    insight: part.insight_id || undefined, top: readingTop() }
}
</script>

<template>
  <view class="stack">
    <view v-if="polish?.length" class="panel stack chapter">
      <text class="section-title">AI 阅读提示</text>
      <view v-for="(note, index) in polish" :key="index" class="ai-note stack">
        <text>{{ note.text }}</text>
        <button class="link chapter-link" role="button" tabindex="0" aria-haspopup="dialog" @tap="showNote(note.evidence_ids)"
          @keydown.enter.prevent="showNote(note.evidence_ids)" @keydown.space.prevent="showNote(note.evidence_ids)">查看这条提示的依据</button>
      </view>
    </view>
    <view v-for="(part, index) in sections" :id="'report-chapter-' + index" :key="chapterId(index)" class="panel chapter">
      <text class="panel-head chapter-desktop">{{ part.title }}</text>
      <button class="chapter-toggle" role="button" tabindex="0" :aria-expanded="opened.includes(index)" @tap="toggle(index)"
        @keydown.enter.prevent="toggle(index)" @keydown.space.prevent="toggle(index)">
        <text class="panel-head">{{ part.title }}</text><text class="gold small">{{ opened.includes(index) ? '收起' : '展开' }}</text>
      </button>
      <view class="chapter-body" :class="{ 'chapter-open': opened.includes(index) }">
        <text class="chapter-copy" selectable>{{ reportSectionText(part) }}</text>
        <text v-if="!part.evidence?.length && !part.insight_id" class="muted small">这一版保留了章节原文，可核对的逐项引用尚未收录。</text>
        <button v-if="part.evidence?.length || part.insight_id" class="link chapter-link" role="button" tabindex="0" aria-haspopup="dialog"
          @tap="showChapter(part)" @keydown.enter.prevent="showChapter(part)" @keydown.space.prevent="showChapter(part)">查看依据</button>
        <NavLink v-if="live && reportId" class="link chapter-link" :to="benefitDestination('report', reportId, undefined, { chapter: chapterId(index) })"
          @tap="rememberChapter(index)" @click="rememberChapter(index)">查看体验权益</NavLink>
      </view>
    </view>
    <DetailDialog v-if="evidenceView" :title="evidenceView.title" category="报告依据" return-label="返回报告" @close="evidenceView = undefined">
      <view class="stack">
        <view v-for="item in reportEvidenceRows(evidenceView.items)" :key="item.id" class="stack evidence-item">
          <text class="gold">{{ item.label }}</text><text class="chapter-copy" selectable>{{ item.excerpt }}</text>
          <NavLink v-if="source && (item.path || item.insight_id)" class="link chapter-link"
            :to="reportEvidenceTarget(source, reportId, item)" @tap="leave(item)" @click="leave(item)">在原记录核对这条依据</NavLink>
        </view>
        <NavLink v-if="source" class="btn" :to="reportEvidenceTarget(source, reportId, undefined, evidenceView.insight, evidenceView.index == null ? undefined : chapterId(evidenceView.index))"
          @tap="leave()" @click="leave()">{{ evidenceView.insight ? '打开原盘中的详细依据' : '打开原始体验结果' }}</NavLink>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.chapter { background:linear-gradient(160deg,#281a35e8,#171020ee); border-color:#846b575c; scroll-margin-top:calc(var(--shell-header-height) + 22px); box-shadow:0 10px 25px #09060e42,inset 0 1px #edca8f14; }
.chapter-desktop,.chapter-body { display:none; }
.chapter-toggle { display:flex; align-items:center; justify-content:space-between; gap:12px; text-align:left; width:100%; margin:0; padding:4px 0; background:transparent; border:0; color:inherit; box-shadow:none; line-height:1.4; }
.chapter-toggle::after { border:0; }
.chapter-toggle .small { flex-shrink:0; }
.chapter-body.chapter-open { display:grid; gap:10px; margin-top:12px; }
.chapter-copy { display:block; line-height:1.75; white-space:pre-line; overflow-wrap:anywhere; }
.chapter-link { justify-self:start; text-align:left; }
.evidence-item,.ai-note { padding-top:12px; border-top:1px solid #bc9a6550; }
/* #ifdef H5 */
@media (min-width: 768px) {
  .chapter-desktop { display:block; }
  .chapter-toggle { display:none; }
  .chapter-body { display:grid; gap:10px; margin-top:12px; }
}
/* #endif */
</style>
