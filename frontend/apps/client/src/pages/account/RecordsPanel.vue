<script setup lang="ts">
import { readableFact, readableFacts } from '../../shared/readingText'
import ActionDock from '../../components/ActionDock.vue'
import ResultQuestion from '../../features/ai/ResultQuestion.vue'
import InterpretationPanel from '../../features/divination/InterpretationPanel.vue'
import { cachedInterpretation, forgetInterpretation, starRecord } from '../../features/divination/interpretation'
import PersonalityResult from '../../features/divination/PersonalityResult.vue'
import DreamReview from '../../features/divination/DreamReview.vue'
import { restorePageViewport, useListViewport } from '../../shared/listViewport'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import NavLink from '../../components/NavLink.vue'
import BaziBoard from '../../features/charts/BaziBoard.vue'
import BaziPairBoard from '../../features/charts/BaziPairBoard.vue'
import DateField from '../../components/DateField.vue'
import SelectField from '../../components/SelectField.vue'
import SectionHeading from '../../components/SectionHeading.vue'
import { account, profiles, refreshBirthProfiles } from '../../features/account/state'
import { sessions, reports, roleForReading } from '../../features/ai/state'
import { roleKinds } from '../../features/ai/remote'
import { refreshConversations } from '../../features/ai/remote'
import { reportNames, reportPreviewContext, reportReturn } from '../../features/ai/reportThemes'
import { getChapterFact, refreshReports, templateForReading, type ChapterFact } from '../../features/ai/reports'
import { accountStore, ApiError, api, apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { fetchReading, loadReadingSummaries, readings, removeReading, updateReading, type Reading } from '../../features/divination/records'
import { readingAttempts, setAttempt } from '../../features/divination/readingAttempts'
import { continuableDrafts, freshLiuyaoDraft, liuyaoCast, readLiuyaoDraft } from '../../features/divination/draft'
import ReadingEvidence from '../../features/divination/ReadingEvidence.vue'
import DailyAspectEvidence from '../../features/charts/DailyAspectEvidence.vue'
import TarotReading from '../../features/divination/TarotReading.vue'
import { holdLoginDraft, takeLoginDraft } from '../../features/account/authFlow'
import CastReading from '../../features/divination/CastReading.vue'
import { basicLiuyao } from '../../features/divination/liuyao'
import { back, confirmAction, decodeRouteValue, destination, go, toast, type Query } from '../../shared/navigation'
import { displayDate } from '../../shared/storage'
import { favoriteCategory, favorites, isFavorited, refreshFavorites, toggleFavorite } from '../../features/account/favorites'
import { focusAccountLink } from '../../features/account/returnFocus'
import { BEIJING_TIME_ZONE } from '../../features/account/birth'
import { rememberRecordReturn, takeRecordReturn } from '../../features/account/recordReturn'
import { benefitResultDestination } from '../../features/commerce/benefitFlow'
import ReadingSummaryCard from '../../features/divination/ReadingSummaryCard.vue'
import ResultLinks from '../../features/divination/ResultLinks.vue'
import { natalSummary, resultExample, lightResultContext, lightToolView, resultOrigin, resultReturn, savedResultSummary, tarotSummary } from '../../features/divination/resultSummary'
import type { NatalResult } from '../../features/charts/astro'

const props = defineProps<{ view: string; query: Query; scrollTop?: number; appearance?: number }>()
const { listViewport, rememberViewport, restoreViewport, viewportTop } = useListViewport()
const search = ref('')
const relationHistory = props.query.kind === 'bazi-study' && props.query.chapter === 'relations'
const selectedKind = ref(props.query.kind || '')
const castHistory = computed(() => props.query.from === 'cast-tool' ? {
  kind: props.query.kind, historyFrom: 'cast-tool', origin: props.query.origin,
  topic: props.query.topic, oracleTopic: props.query.oracleTopic,
} : {})
const tarotHistory = computed(() => props.query.from === 'tarot-table' || props.query.from === 'tarot-daily' ? {
  kind: props.query.kind, historyFrom: props.query.from, tableFrom: props.query.tableFrom, spread: props.query.spread, topic: props.query.topic,
} : {})
const lightHistory = computed(() => props.query.from === 'light-tool' ? {
  historyFrom: 'light-tool', origin: props.query.origin, topic: props.query.topic, mode: props.query.mode,
} : {})
const recordMode = ref<'recent' | 'saved' | 'drafts'>(props.query.mode === 'saved' || (!relationHistory && props.query.mode === 'drafts') ? props.query.mode : 'recent')
const recordDate = ref('')
const recordProfile = ref('')
const showFilters = ref(false)
const selectedRecord = ref('')
const listReady = ref(!live)
const listLoading = ref(false)
const listError = ref('')
const example = computed(() => resultExample(props.query))
const exampleChart = shallowRef<NatalResult>()
const evidencePage = computed(() => props.query.evidence === '1')
let miniResult = false
// #ifdef MP-WEIXIN
miniResult = true
// #endif
const detailLoading = ref(live && props.view === 'result' && example.value !== 'tarot')
const detailError = ref('')
const detailState = ref<'missing' | 'login' | 'offline' | 'ready'>()
let detailRequest = 0
let mounted = false
const offset = ref<number | null>(null)
const remoteItems = ref<Reading[] | null>(null)
let listRequest = 0
let restoringList = false
const cachedRecord = computed(() => readings.state.value.find((item) => item.id === props.query.id && !item.summaryOnly))
const offlineDoc = computed(() => detailState.value === 'offline' && identity.value && props.query.id ? cachedInterpretation(props.query.id) : undefined)
const record = computed(() => !live || detailState.value === 'ready' || detailState.value === 'offline' ? cachedRecord.value : undefined)
const reportOrigin = computed(() => reportPreviewContext(props.query))
const reportTarget = computed(() => {
  const reading = record.value
  if (reading?.online && (reportOrigin.value?.reportTemplate !== 'review' || reading.saved)) {
    return reportReturn(props.query, reading.id)
  }
})
const citedFact = ref<ChapterFact>()
const factError = ref('')
const reportFact = computed(() => {
  const reading = record.value
  const cited = citedFact.value
  if (cited && cited.reading_id === reading?.id)
    return readableFact({ path: cited.path || '', label: cited.label, value: cited.original || cited.excerpt })
  const path = decodeRouteValue(props.query.fact)
  if (!path || !reading) return
  const evidence = readableFacts(reading.snapshot?.evidence || [])
  const saved = evidence.find(row => row.path === path) || evidence.find(row => row.path.startsWith(path + '/'))
  if (saved) return saved
  if (path === '/elements' && reading.bazi?.elements) {
    return { label: '五行明字', value: Object.entries(reading.bazi.elements).map(([element, count]) => element + ' ' + count).join('、') }
  }
  if (path === '/day_boundary' && reading.bazi) {
    return { label: '换日口径', value: reading.bazi.lateZi ? '子初换日' : reading.bazi.splitZi ? '早晚子时' : '子正换日' }
  }
  if (path === '/midheaven' && reading.natal?.midheaven != null) return { label: '天顶', value: reading.natal.midheaven + '°' }
  const aspect = /^\/aspects\/(\d+)$/.exec(path)
  if (aspect && reading.natal) {
    const item = reading.natal.aspects[Number(aspect[1])]
    if (!item) return
    const name = (id: string) => reading.natal?.planets.find(planet => planet.id === id)?.name || id
    return { label: name(item.first) + ' · ' + item.name + ' · ' + name(item.second), value: '偏差 ' + item.orb.toFixed(2) + '°' }
  }
})
const summary = computed(() => {
  const current = record.value
  if (current?.natal) return natalSummary(current.natal, current)
  if (current?.cards) return tarotSummary(current)
  if (example.value === 'tarot') return tarotSummary()
  if (exampleChart.value) return natalSummary(exampleChart.value)
  if (current) return savedResultSummary(current)
})
const castReading = computed(() => !!record.value && ['liuyao', 'dice', 'book', 'oracle'].includes(record.value.kind))
const liuyao = computed(() => record.value?.liuyao || (record.value?.lines ? basicLiuyao(record.value.lines) : undefined))
const note = ref(record.value?.note || '')
const noteStatus = ref('')
const editingNote = ref(false)
const actionPending = ref(false)
watch(() => record.value?.id, () => {
  note.value = record.value?.note || ''
  editingNote.value = false
  noteStatus.value = ''
})
const favoriteTarget = computed(() => destination('account', 'result', { id: record.value?.id }))
const isFavorite = computed(() => isFavorited(favoriteTarget.value))
const labels: Record<string, string> = {
  tarot: '塔罗',
  daily: '日签',
  bazi: '八字',
  'match-bazi': '八字合盘',
  'bazi-study': '八字解读',
  liuyao: '六爻',
  oracle: '问签',
  dream: '梦境',
  mbti: '四维性格测验',
  dice: '星骰',
  book: '答案之书',
  astro: '星盘',
  'astro-transit': '星盘行运',
  'astro-period': '西洋个人行运',
  'astro-daily': '个人每日行运相位',
  ziwei: '紫微斗数',
  'match-astro': '西洋比较盘',
  'advanced-astro': '进阶星盘',
}
const icons: Record<string, string> = { daily: 'tarot', 'match-bazi': 'bazi', 'bazi-study': 'bazi', astro: 'chart', 'match-astro': 'chart' }
const recordOptions = computed(() => [...new Set(['', ...Object.keys(labels), ...readings.state.value.map(item => item.kind)])])
const serverKinds = new Set(Object.keys(labels))
const indexed = computed(() => new Map(readings.state.value.map(item => [item.id, item])))
const matching = computed(() => {
  const localMatches = readings.state.value.filter(item =>
    (!remoteItems.value || !item.online) &&
    (recordMode.value !== 'saved' || item.saved) &&
    (!selectedKind.value || item.kind === selectedKind.value) &&
    (!relationHistory || item.studyChapter === 'relations') &&
    (!recordDate.value || item.date === recordDate.value) &&
    (!recordProfile.value || item.snapshot?.configuration.profile_id === recordProfile.value) &&
    (item.title + item.topic + item.summary).includes(search.value.trim()),
  )
  const remoteMatches = (remoteItems.value || []).flatMap(item => {
    const current = indexed.value.get(item.id)
    return current && (!relationHistory || item.studyChapter === 'relations') && (recordMode.value !== 'saved' || current.saved)
      ? [{ ...item, saved: current.saved }] : []
  })
  return [...localMatches, ...remoteMatches].sort((a, b) => b.createdAt.localeCompare(a.createdAt))
})
const draftLinks = computed(() => continuableDrafts())
const favoriteFilter = accountStore('favorite-filter', 'all')
const favoriteType = computed({ get: () => favoriteFilter.state.value, set: (value: string) => favoriteFilter.write(value) })
const favoriteTypes = [
  { value: 'all', label: '全部' }, { value: 'catalog', label: '图鉴' }, { value: 'fortune', label: '运势' },
  { value: 'calendar', label: '日历' }, { value: 'reading', label: '结果' },
]
const favoriteItem = ref(props.query.entry || '')
function rememberFavorite(id: string) { favoriteItem.value = id }
function focusLastFavorite() {
  if (favoriteItem.value) void focusAccountLink('favorite-row-' + favoriteItem.value)
}
watch(() => props.appearance, () => {
  if (props.view === 'favorites') focusLastFavorite()
  if (props.view === 'records' && selectedRecord.value) void focusAccountLink('record-row-' + selectedRecord.value)
})
const favoriteItems = computed(() => favorites.state.value.filter(item => favoriteType.value === 'all' || favoriteCategory(item.to) === favoriteType.value))
function favoriteSource(to: Parameters<typeof favoriteCategory>[0]) {
  const category = favoriteCategory(to)
  const reading = category === 'reading' ? indexed.value.get(to.query?.id || '') : undefined
  return [favoriteTypes.find(item => item.value === category)?.label, reading?.summary || to.query?.date, reading ? displayDate(reading.date) : ''].filter(Boolean).join(' · ')
}
const favoriteError = ref('')
const dreamReview = ref<InstanceType<typeof DreamReview>>()
watch(dreamReview, detail => {
  if (!detail || props.query.resume !== 'dream-review') return
  const draft = takeLoginDraft(props.query.draft)
  detail.preview(draft?.kind === 'ai-first' ? draft.text : '', props.query.role)
})
const reopen = computed(() => {
  const current = record.value
  if (!current) return
  if (lightToolView(current.kind)) return destination('divination', current.kind, { from: 'records' })
  if (current.kind === 'mbti') return destination('divination', 'mbti', { restart: '1' })
  if (current.study) return destination('charts', 'bazi', {
    restart: '1', members: current.study.members.map(member => member.id).join('~'),
    chapter: current.study.chapter, year: current.study.year?.toString(), scene: current.study.scene,
    cycle: current.study.period?.start,
  })
  if (current.source) {
    return { ...current.source, query: { ...current.source.query, snapshot: undefined, restart: '1' } }
  }
  if (current.kind === 'ziwei') return destination('charts', 'ziwei')
  if (current.kind === 'bazi' || current.kind === 'bazi-study') return destination('charts', 'bazi', { restart: '1' })
  if (current.kind === 'match-bazi' || current.kind === 'match-astro') return destination('charts', current.kind)
  if (current.kind === 'astro') return destination('charts', 'astro')
})

function openNewLiuyao() {
  const draft = readLiuyaoDraft()
  const existing = readingAttempts.state.value.liuyao
  const open = () => {
    if ((!live || setAttempt('liuyao', undefined)) && liuyaoCast.write(freshLiuyaoDraft())) {
      void go(destination('divination', 'liuyao'), 'replace')
    }
  }
  if (!existing?.readingId && !draft.resultId && (existing || draft.rounds.length || draft.question.trim())) {
    confirmAction('重起一卦？', '将清空当前起卦草稿，已生成的卦象仍可回看。', open)
  } else open()
}

async function loadRecords(more = false) {
  if (!live || !listReady.value || recordMode.value === 'drafts') return
  const request = ++listRequest
  if (!more) {
    remoteItems.value = null
    offset.value = null
  }
  listError.value = ''
  if (!identity.value || (selectedKind.value && !serverKinds.has(selectedKind.value))) {
    listLoading.value = false
    return
  }
  listLoading.value = true
  try {
    const rows = await loadReadingSummaries({
      kind: selectedKind.value || undefined, search: search.value.trim(), day: recordDate.value || undefined,
      profile_id: recordProfile.value || undefined,
      study_chapter: relationHistory ? 'relations' : undefined,
      timezone: BEIJING_TIME_ZONE, saved: recordMode.value === 'saved' ? true : undefined, offset: offset.value ?? 0,
    })
    if (request !== listRequest) return
    remoteItems.value = more ? [...new Map([...(remoteItems.value || []), ...rows.items].map(item => [item.id, item])).values()] : rows.items
    offset.value = rows.next
  } catch (cause) {
    if (request === listRequest) listError.value = apiMessage(cause)
  } finally {
    if (request === listRequest) listLoading.value = false
  }
}

if (props.view === 'records') {
  watch([search, selectedKind, recordDate, recordProfile, recordMode, () => identity.value?.id], (_, __, clean) => {
    if (restoringList) return
    listRequest++
    if (!listReady.value) return
    listLoading.value = live && !!identity.value?.id && recordMode.value !== 'drafts'
    const timer = setTimeout(() => void loadRecords(), 220)
    clean(() => clearTimeout(timer))
  })
}
const associated = computed(() =>
  sessions.state.value.filter((item) => item.context?.id === record.value?.id),
)
const recordReports = computed(() =>
  reports.state.value.filter((item) => item.source?.id === record.value?.id),
)
async function loadDetail() {
  const id = props.query.id
  const request = ++detailRequest
  citedFact.value = undefined
  factError.value = ''
  detailLoading.value = true
  detailError.value = ''
  detailState.value = undefined
  try {
    if (example.value === 'astro') {
      const chart = await api<NatalResult>('/astro/example')
      if (request === detailRequest) exampleChart.value = chart
    } else if (example.value !== 'tarot') {
      if (!id) detailState.value = 'missing'
      else if (!identity.value) detailState.value = 'login'
      else {
        const item = await fetchReading(id)
        if (request === detailRequest) detailState.value = item ? 'ready' : 'missing'
        const { report, reportChapter, citation } = props.query
        if (item && report && reportChapter && citation && request === detailRequest) {
          try {
            const fact = await getChapterFact(report, reportChapter, citation)
            if (request === detailRequest && fact.reading_id === id) citedFact.value = fact
          } catch { if (request === detailRequest) factError.value = '这一章的引用暂不可用，可回报告查看保存的摘录。' }
        }
      }
    }
  } catch (cause) {
    if (request !== detailRequest) return
    if (cause instanceof ApiError && cause.status === 404) {
      if (id) forgetInterpretation(id)
      detailState.value = 'missing'
    }
    else if (cause instanceof ApiError && cause.status === 401) detailState.value = 'login'
    else {
      detailError.value = apiMessage(cause)
      if ((cachedRecord.value || (id && cachedInterpretation(id))) && (!(cause instanceof ApiError) || cause.status === 0 || cause.status >= 500)) detailState.value = 'offline'
    }
  } finally {
    if (request === detailRequest) detailLoading.value = false
  }
}

watch(() => identity.value?.id, () => {
  if (mounted && props.view === 'result' && !example.value) void loadDetail()
}, { flush: 'sync' })
onBeforeUnmount(() => { detailRequest++; listRequest++; mounted = false })

function closeEvidence() {
  const target = destination('account', 'result', { ...props.query, evidence: undefined })
  // #ifdef H5
  void go(target, 'replace')
  // #endif
  // #ifdef MP-WEIXIN
  void back(target)
  // #endif
}

function openEvidence() {
  void go(destination('account', 'result', { ...props.query, evidence: '1' }))
}

async function loadFavorites() {
  favoriteError.value = ''
  try { await refreshFavorites(); focusLastFavorite() }
  catch (cause) { favoriteError.value = apiMessage(cause) }
}

onMounted(async () => {
  if (live) await restoreIdentity()
  mounted = true
  if (props.view === 'records') {
    if (live && account.state.value) void refreshBirthProfiles().catch(() => undefined)
    const previous = takeRecordReturn(identity.value?.id || '', props.query.kind, props.query.mode, props.query.chapter)
    if (previous) {
      restoringList = true
      search.value = previous.search
      selectedKind.value = previous.kind
      recordDate.value = previous.day
      recordProfile.value = previous.profile
      recordMode.value = previous.mode
      showFilters.value = previous.filtersOpen
      selectedRecord.value = previous.item || ''
      remoteItems.value = previous.itemIds?.flatMap(id => indexed.value.get(id) || []) ?? null
      offset.value = previous.offset
      listReady.value = true
      await nextTick()
      restoreViewport(previous.listTop)
      await restorePageViewport(previous.pageTop)
      if (previous.item) void focusAccountLink('record-row-' + previous.item)
      restoringList = false
      return
    }
    listReady.value = true
    void loadRecords()
    return
  }
  if (!live) return
  if (props.view === 'result') {
    await loadDetail()
    if (props.view === 'result' && record.value?.online && account.state.value)
      void Promise.allSettled([refreshConversations(), refreshReports()])
    if (props.view === 'result' && record.value && account.state.value) {
      const draft = takeLoginDraft(props.query.resume)
      if (draft?.kind === 'save-reading') await saveReading()
      if (draft?.kind === 'dream-review' && record.value.kind === 'dream') {
        await nextTick()
        dreamReview.value?.restoreClues(draft.clues)
      }
      if (draft?.kind === 'note') {
        note.value = draft.text
        noteStatus.value = '已恢复笔记草稿，可以继续编辑或保存。'
      }
    }
  } else if (props.view === 'favorites') {
    void loadFavorites()
  }
})

function options(values: string[]) {
  return values.map((value) => ({ value, label: value }))
}

function promptLogin(view: string, resume?: string) {
  const query = props.query
  const from = resultOrigin(query.from)
  const quizOrigin = from === 'mbti' ? { origin: query.origin, topic: query.topic } : {}
  void go(destination('login', undefined, {
    ...reportPreviewContext(query), ...quizOrigin, ...lightResultContext(query),
    journalDay: from === 'journal' ? query.journalDay : undefined, journalView: from === 'journal' ? query.journalView : undefined,
    favorite: from === 'favorites' ? query.favorite : undefined, nextView: view, id: query.id, source: query.source, date: query.date, resume, from,
  }), 'replace')
}
async function saveReading() {
  if (!record.value || actionPending.value) return
  if (record.value.online && !account.state.value) return promptLogin('result', holdLoginDraft({ kind: 'save-reading' }))
  actionPending.value = true
  try {
    await updateReading(record.value.id, { saved: true })
    toast('结果已保存。')
  } catch (cause) {
    toast(apiMessage(cause))
  } finally {
    actionPending.value = false
  }
}
async function saveNote() {
  if (!record.value || actionPending.value) return
  if (record.value.online && !account.state.value) return promptLogin('result', holdLoginDraft({ kind: 'note', text: note.value }))
  actionPending.value = true
  try {
    await updateReading(record.value.id, { note: note.value.trim(), saved: true })
    noteStatus.value = '笔记已保存。'
    editingNote.value = false
  } catch (cause) {
    noteStatus.value = apiMessage(cause)
  } finally {
    actionPending.value = false
  }
}
function favoriteReading() {
  if (record.value)
    void toggleFavorite({
      id: 'reading-' + record.value.id,
      title: record.value.title,
      to: favoriteTarget.value,
    })
}

function rememberRecords(item?: string) {
  selectedRecord.value = item || ''
  rememberViewport()
  let pageTop = props.scrollTop || 0
  // #ifdef H5
  pageTop = window.scrollY
  // #endif
  rememberRecordReturn({
    owner: identity.value?.id || '', routeKind: props.query.kind, routeMode: props.query.mode,
    routeChapter: props.query.chapter,
    search: search.value, kind: selectedKind.value, day: recordDate.value, profile: recordProfile.value, mode: recordMode.value,
    filtersOpen: showFilters.value, itemIds: remoteItems.value?.map(item => item.id) ?? null, offset: offset.value,
    listTop: viewportTop(), pageTop, item,
  })
}
function deleteReading() {
  const id = record.value?.id
  if (!id) return
  const dream = record.value?.kind === 'dream'
  confirmAction(dream ? '删除梦境记录' : '删除体验', dream
    ? '删除梦境原文、基础整理和私人笔记。关联的公开分享会失效。已保存的解梦对话可在对话历史里单独管理。'
    : '删除结果和私人笔记。由本次体验生成的公开分享也会失效。', async () => {
    try {
      if (await removeReading(id)) {
        void loadFavorites()
        const parent = props.query.from === 'favorites' ? 'favorites' : 'records'
        if (props.query.from) void back(destination('account', parent, parent === 'records' && props.query.chapter === 'relations' ? { kind: 'bazi-study', chapter: 'relations' } : undefined))
        else void go(destination('account', parent), 'replace')
      }
    } catch (cause) {
      toast(apiMessage(cause))
    }
  })
}
</script>

<template>
  <view class="content-width stack">
    <template v-if="view === 'records'">
      <view class="chips">
        <button class="chip" :class="{ selected: recordMode === 'recent' }" @tap="recordMode = 'recent'">最近体验</button>
        <button class="chip" :class="{ selected: recordMode === 'saved' }" @tap="recordMode = 'saved'">已保存</button>
        <button v-if="!relationHistory" class="chip" :class="{ selected: recordMode === 'drafts' }" @tap="recordMode = 'drafts'">继续未完成</button>
      </view>
      <view v-if="recordMode === 'drafts'" class="panel">
        <NavLink v-for="item in draftLinks" :key="item.kind" :to="item.to" class="row-link record-row">
          <AppIcon :name="icons[item.kind] || item.kind" />
          <view class="record-copy"><text class="content-title">{{ item.title }}</text><text class="muted small">{{ item.status }}</text></view>
        </NavLink>
        <text v-if="!draftLinks.length" class="muted">当前设备没有可继续的体验。</text>
        <ResultLinks v-if="!draftLinks.length && !relationHistory" from="records" @leaving="rememberRecords()" />
      </view>
      <view v-else class="records-layout">
        <view class="panel stack record-filters">
          <text class="muted small">{{ live ? identity?.is_guest ? '当前游客会话的体验记录' : identity ? '当前账号的体验记录' : '游客可以先体验工具，再回来查看记录' : '本机体验记录' }}</text>
          <input v-model="search" class="field" maxlength="120" placeholder="搜索问题、名称或结论" aria-label="搜索体验记录" />
          <button class="btn filter-toggle" :aria-expanded="showFilters" @tap="showFilters = !showFilters">
            {{ showFilters ? '收起筛选' : relationHistory ? '按日期筛选' : '按类型和日期筛选' }}
          </button>
          <view class="stack filter-fields" :class="{ expanded: showFilters }">
            <SelectField v-if="!relationHistory" v-model="selectedKind" label="体验类型" :options="recordOptions.map(value => ({ value, label: labels[value] || value || '全部类型' }))" />
            <DateField v-model="recordDate" label="体验日期" />
            <SelectField v-if="!relationHistory && profiles.state.value.length" v-model="recordProfile" label="出生档案"
              :options="[{ value: '', label: '全部档案或无需档案' }, ...profiles.state.value.map(item => ({ value: item.id, label: item.name }))]" />
            <button v-if="(!relationHistory && selectedKind) || recordDate" class="link"
              @tap="selectedKind = relationHistory ? 'bazi-study' : ''; recordDate = ''; recordProfile = ''">清除筛选</button>
          </view>
        </view>
        <view class="panel desktop-list-scroll" ref="listViewport" tabindex="0" aria-label="体验记录列表">
          <view v-if="listError" class="notice error">
            <text>{{ listError }} 当前显示已缓存的记录。</text>
            <button class="link" @tap="loadRecords()">重新加载</button>
          </view>
          <NavLink v-for="item in matching" :key="item.id" :id="'record-row-' + item.id" class="row-link record-row"
            :class="{ 'record-picked': selectedRecord === item.id }"
            :to="destination('account', 'result', { ...reportPreviewContext(query), ...tarotHistory, ...castHistory, ...lightHistory, id: item.id, kind: tarotHistory.kind || castHistory.kind || lightToolView(query.kind), from: 'records', chapter: relationHistory ? 'relations' : undefined })"
            @click="rememberRecords(item.id)" @tap="rememberRecords(item.id)">
            <view class="record-copy">
              <text class="content-title">{{ item.topic || item.summary || item.title }}</text>
              <text class="muted small">{{ displayDate(item.date) }} · {{ item.title }}{{ item.saved ? ' · 已保存' : '' }}</text>
              <text class="muted small">{{ [item.profileName || item.snapshot?.configuration.profile_name, item.inputSource || item.snapshot?.input_source].filter(Boolean).join(' · ') }}</text>
            </view>
            <AppIcon :name="icons[item.kind] || (labels[item.kind] ? item.kind : 'note')" />
          </NavLink>
          <text v-if="listLoading || !listReady" class="muted" aria-live="polite">正在读取体验记录…</text>
          <button v-else-if="offset !== null" class="btn more-records" @tap="loadRecords(true)">加载更多</button>
          <text v-else-if="!matching.length && !listError" class="muted">
            {{ search || (!relationHistory && selectedKind) || recordDate || recordProfile ? '没有符合筛选条件的记录。' : recordMode === 'saved' ? '还没有已保存的体验。' : relationHistory ? '还没有合盘记录。' : '还没有体验记录。' }}
          </text>
          <ResultLinks v-if="!listLoading && listReady && !matching.length && !relationHistory" from="records" @leaving="rememberRecords()" />
        </view>
      </view>
    </template>
    <template v-else-if="view === 'result'">
      <view v-if="detailState === 'offline'" class="notice" role="status">
        <text>连接暂不可用，正在显示本次会话已读的结果。{{ detailError }}</text>
        <button class="link" @tap="loadDetail">重新读取</button>
      </view>
      <InterpretationPanel v-if="offlineDoc && !record" :document="offlineDoc" label="继续读已保存的解读" />
      <view v-if="reportFact && record" class="panel stack report-source-fact">
        <text class="gold small">{{ citedFact && !citedFact.original ? '生成报告时保存的摘录' : '引用的原始依据' }}</text>
        <text v-if="citedFact" class="muted small">{{ citedFact.title }}</text>
        <text class="panel-head">{{ reportFact.label }}</text><text selectable>{{ reportFact.value }}</text>
      </view>
      <text v-if="factError" class="notice">{{ factError }}</text>
      <button v-if="query.report && query.reportChapter" class="link" @tap="back(resultReturn(query))">返回报告原章</button>
      <ReadingSummaryCard v-if="summary" :result="summary" :compact="miniResult" :evidence-page="evidencePage"
        @open="openEvidence" @close="closeEvidence">
        <InterpretationPanel v-if="example === 'tarot' || record?.cards" :reading="record || starRecord" :example="example === 'tarot'" button-only :label="record?.cards && record.cards.length > 1 ? '看这组牌合起来怎么说' : '看这张牌和问题的关系'" />
        <NavLink v-if="example === 'tarot'" class="btn primary" :to="destination('divination', 'tarot', { spread: 'single' })">抽自己的牌</NavLink>
        <NavLink v-else-if="example === 'astro'" class="btn primary" :to="destination('charts', 'astro')">用出生档案排盘</NavLink>
        <NavLink v-else-if="record?.synastry" class="btn primary" :to="destination('charts', 'match-astro', { snapshot: record.id, from: 'pair-records' })">打开西洋比较盘快照</NavLink>
        <NavLink v-else-if="record?.natal" class="btn primary" :to="destination('charts', 'astro', { snapshot: record.id })">打开本命盘快照</NavLink>
        <button v-else-if="record?.cards" class="btn primary" :disabled="record.saved || actionPending" @tap="saveReading">{{ record.saved ? '已保存' : '保存结果' }}</button>
      </ReadingSummaryCard>
      <view v-if="record && !evidencePage" class="split" :class="{ 'tarot-result': record.cards }">
        <view class="panel stack">
          <CastReading v-if="castReading" :key="record.id" :reading="record" />
          <InterpretationPanel v-if="!castReading && !record.cards && !['mbti','dream'].includes(record.kind)" :reading="record" />
          <template v-if="!summary && !castReading">
            <text class="panel-head">{{ record.title }}</text>
            <text class="muted small">{{ displayDate(record.date) }}{{ record.online ? '' : ' · 本机记录' }}</text>
          </template>
          <text v-if="!summary && !castReading" class="gold">{{ record.summary }}</text>
          <view v-if="record.topic && !summary && !castReading" class="notice stack"><text class="muted small">{{ record.synastry ? '关系议题' : record.kind === 'dream' ? '本次梦境' : '原问题' }}</text><text :class="{ 'dream-original-copy': record.kind === 'dream' }">{{ record.topic }}</text></view>
          <TarotReading v-if="record.cards" has-deep-reading :situation="record.situation" :drawn="record.cards" :spread="record.source?.query?.spread" :version="record.version" :meanings="record.sections.map(s=>s.content)"
            :spread-reading="record.spreadReading" :daily-text="record.dailyText" :choices="record.tarotChoices"
            :criterion="record.tarotCriterion" :action="record.tarotAction" />
          <NavLink v-if="record.kind==='bazi-study' && record.source" class="btn primary" :to="record.source">打开这份八字解读与依据</NavLink>
          <NavLink v-if="record.synastry && record.source" class="btn primary" :to="record.source">打开这份比较盘与依据</NavLink>
          <NavLink v-if="record.advanced && record.source" class="btn primary" :to="record.source">打开进阶盘快照</NavLink>
          <NavLink v-if="record.personalPeriod && record.source" class="btn primary" :to="record.source">打开个人行运快照</NavLink>
          <NavLink v-if="record.transit" class="btn primary" :to="destination('charts', 'transit', { snapshot: record.id })">打开行运快照</NavLink>
          <DailyAspectEvidence v-if="record.dailyEvent" :event="record.dailyEvent.event" :scope="record.dailyEvent" :subject="record.dailyEvent.name" />
          <NavLink v-if="record.ziwei" class="btn primary" :to="destination('charts', 'ziwei', { snapshot: record.id })">打开紫微命盘</NavLink>
          <text v-if="record.online && !record.snapshot" class="muted small">这条历史记录保留了当时的结果，部分输入和规则依据未随旧版本保存。</text>
          <text v-if="record.kind === 'ziwei' && !record.ziwei" class="muted small">历史示例 · 可重新用出生档案排盘。</text>
          <BaziBoard v-if="record.bazi" :key="record.id" :reading="record.bazi" />
          <BaziPairBoard v-if="record.baziPair" :key="record.id" :pair="record.baziPair" />
          <view v-for="part in record.cards || castReading ? [] : record.sections" :key="part.title" class="stack"
            ><text class="panel-head">{{ part.title }}</text
            ><text>{{ part.content }}</text></view
          >
          <DreamReview v-if="record.kind === 'dream'" :key="record.id" ref="dreamReview" :reading="record" />
          <PersonalityResult v-if="record.personality" :key="record.id" :value="record.personality" :reading-id="record.id" :online="record.online" />
          <text v-else-if="record.kind === 'mbti'" class="muted small">历史答卷保留当时的类型与四维分数。</text>
          <ReadingEvidence v-if="!record.personality && !castReading" :reading="record" />
          <view class="actions">
            <button v-if="!record.cards || !summary" class="btn primary" :disabled="record.saved || actionPending" @tap="saveReading">
              {{ record.saved ? '已保存' : '保存结果' }}
            </button>
            <NavLink v-if="record.kind !== 'dream'" class="btn" :to="destination('account', 'journal-edit', { source: record.id })">写日记</NavLink>
            <ResultQuestion v-if="record.online && !castReading && record.kind !== 'dream' && roleKinds(roleForReading(record.kind)).includes(record.kind)"
              :reading-id="record.id" :role-id="roleForReading(record.kind)" :scope="record.title + ' · 本次体验快照'" />
            <button v-if="liuyao" class="btn" @tap="openNewLiuyao">重起一卦</button>
            <button v-else-if="record.kind === 'tarot' && reopen" class="btn" @tap="go({ ...reopen, query: { ...reopen.query, round: requestId() } })">再次占卜</button>
            <NavLink v-else-if="reopen" class="btn" :to="reopen">{{ record.kind === 'daily' ? '查看今日日签' : record.kind === 'dice' ? '返回星骰' : record.kind === 'book' ? '返回答案之书' : record.kind === 'dream' ? '返回梦境工作台' : record.kind === 'mbti' ? '重新测验' : reopen.section === 'charts' ? '按当前资料重做' : '开始新体验' }}</NavLink>
            <button class="btn" @tap="favoriteReading">{{ isFavorite ? '取消收藏' : '收藏结果' }}</button>
            <NavLink v-if="reportTarget" class="btn" :to="reportTarget" mode="redirect">用这份记录看报告</NavLink>
            <text v-else-if="reportOrigin?.reportTemplate === 'review' && !record.saved" class="muted small">保存结果后可用于近期自我观察报告。</text>
            <NavLink v-else-if="record.online && record.kind !== 'dream'" class="btn"
              :to="destination('ai', 'preview', { id: templateForReading(record), source: record.id, from: 'reading' })"
            >{{ reportNames[templateForReading(record)] }}</NavLink>
            <NavLink v-if="record.online" class="link" :to="benefitResultDestination(record.id, query)">查看体验权益</NavLink>
            <NavLink v-if="record.bazi" class="btn" :to="destination('charts', 'cycles', { source: record.id })">查看流盘</NavLink>
            <NavLink class="btn" :to="destination('account', 'share-preview', { id: record.id })"
              >分享预览</NavLink
            >
          </view>
        </view>
        <view class="panel stack">
          <view class="stack note-editor">
            <text class="panel-head">私人笔记</text>
            <textarea v-model="note" class="field area" aria-label="私人笔记" maxlength="1000" :cursor-spacing="90"
              placeholder="回看时想记住什么？" @focus="editingNote = true" />
            <text v-if="noteStatus" class="gold small" role="status">{{ noteStatus }}</text>
            <ActionDock label="笔记操作" form :pinned="editingNote">
              <button class="btn" :disabled="actionPending" :aria-disabled="actionPending" @tap="saveNote">{{ actionPending && editingNote ? '正在保存…' : '保存笔记' }}</button>
            </ActionDock>
          </view>
          <SectionHeading title="关联会话与报告" />
          <NavLink
            v-for="item in associated"
            :key="item.id"
            class="row-link"
            :to="destination('ai', 'chat', { id: item.id })"
            ><text class="content-title">{{ item.title }}</text
            ><text class="gold">对话</text></NavLink
          >
          <NavLink
            v-for="item in recordReports"
            :key="item.id"
            class="row-link"
            :to="destination('ai', 'report', { id: item.id })"
            ><text class="content-title">{{ item.title }}</text
            ><text class="gold">报告</text></NavLink
          >
          <text v-if="!associated.length && !recordReports.length" class="muted small"
            >本次体验还没有报告或会话。</text
          >
          <button class="link" @tap="deleteReading">{{ record.kind === 'dream' ? '删除梦境记录' : '删除本次体验' }}</button>
        </view>
      </view>
      <view v-else-if="!summary && !offlineDoc" class="panel stack task-notice" role="status">
        <text v-if="detailLoading" class="muted">{{ example ? '正在读取示例…' : '正在读取体验详情…' }}</text>
        <template v-else-if="detailState === 'login'">
          <text class="notice">登录原账号或恢复原游客会话后，可以继续查看这份体验。</text>
          <button class="btn primary" @tap="promptLogin('result')">登录并继续</button>
        </template>
        <template v-else-if="detailError">
          <text class="notice error">{{ detailError }}</text><button class="btn" @tap="loadDetail">重新读取</button>
        </template>
        <text v-else class="muted">{{ example ? '连接星历服务后可以查看这份示例。' : query.id ? '这份体验已删除或当前账号无权查看。' : '链接缺少有效的体验记录，请从原入口重新打开。' }}</text>
        <button class="link" @tap="evidencePage ? closeEvidence() : back(resultReturn(query))">返回{{ evidencePage ? '结果' : '原入口' }}</button>
      </view>
    </template>
    <template v-else-if="view === 'favorites'">
      <view class="chips">
        <button v-for="type in favoriteTypes" :key="type.value" class="chip" :class="{ selected: favoriteType === type.value }"
          @tap="favoriteType = type.value">{{ type.label }}</button>
      </view>
      <view class="panel stack">
        <text v-if="live && (!identity || identity.is_guest)" class="muted small">访客收藏保存在当前设备。</text>
        <view v-if="favoriteError" class="notice error"><text>{{ favoriteError }}</text><button class="link" @tap="loadFavorites">重试同步</button></view>
        <text v-if="!favoriteItems.length" class="muted">这个分类还没有收藏。</text>
        <view v-for="item in favoriteItems" :key="item.id" class="row">
          <view v-if="item.available === false" class="stack"><text class="content-title">{{ item.title }}</text><text class="muted small">{{ favoriteSource(item.to) }} · 原内容已失效</text></view>
          <NavLink v-else :id="'favorite-row-' + item.id" class="stack" :class="{ 'record-picked': favoriteItem === item.id }"
            :to="item.to.view === 'result' ? { ...item.to, query: { ...item.to.query, from: 'favorites', favorite: item.id } } : item.to"
            @click="rememberFavorite(item.id)" @tap="rememberFavorite(item.id)">
            <text class="content-title">{{ item.title }}</text><text class="muted small">{{ favoriteSource(item.to) }}</text>
          </NavLink>
          <button class="link" @tap="toggleFavorite(item)">取消收藏</button>
        </view>
      </view>
    </template>

  </view>
</template>
<style scoped>
.record-picked { outline:1px solid #bd986b; }
.dream-original-copy { white-space: pre-wrap; overflow-wrap: anywhere; }
.records-layout { display: grid; grid-template-columns: minmax(215px, .65fr) minmax(0, 1.7fr); gap: 16px; align-items: start; }
.record-filters { min-width: 0; }
.filter-toggle { display: none; }
.record-row { display: flex; align-items: center; justify-content: flex-start; gap: 14px; min-height: 64px; }
.record-row .app-icon { flex: 0 0 32px; width: 32px; height: 32px; }
.record-copy { display: grid; gap: 4px; min-width: 0; overflow-wrap: anywhere; }
.more-records { margin: 12px 0 0; }
@media (max-width: 767px) {
  .records-layout { grid-template-columns: minmax(0, 1fr); }
  .filter-toggle { display: inline-flex; justify-self: start; }
  .filter-fields:not(.expanded) { display: none; }
}
.tarot-results { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.tarot-results.is-single { grid-template-columns: minmax(0, 170px); }
.result-card {
  display: grid;
  align-content: start;
  gap: 7px;
  border: 1px solid #8d7154;
  border-radius: 8px;
  text-align: center;
  background: linear-gradient(160deg, #392747, #1c1429);
  padding: 8px;
}
</style>

<style scoped>
.tarot-result .panel { background: linear-gradient(135deg, #301d387a, #170f24a8); border-color: #c99b606a; box-shadow: inset 0 1px #fbe4a945, 0 12px 26px #0c071c65; }
</style>
