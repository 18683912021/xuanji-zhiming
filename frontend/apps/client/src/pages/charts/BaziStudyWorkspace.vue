<script setup lang="ts">
import ResultQuestion from '../../features/ai/ResultQuestion.vue'
import { computed, nextTick, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import BaziBoard from '../../features/charts/BaziBoard.vue'
import { displayDate } from '../../shared/storage'
import AppIcon from '../../components/AppIcon.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import { defaultProfile, profileGender, refreshBirthProfiles, saveChartBirth, savedProfiles, type BirthProfile } from '../../features/account/state'
import SelectField from '../../components/SelectField.vue'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import { reportPreviewContext, reportReturn } from '../../features/ai/reportThemes'
import ChartPlaceField from '../../features/charts/ChartPlaceField.vue'
import { chartBirth, chartSite, type ChartSite } from '../../features/charts/chartBirth'
import { api, ApiError, apiMessage, identity, requireVisitor, restoreIdentity } from '../../shared/api'
import { destination, go, toast, type Query } from '../../shared/navigation'
import { fetchReading, performReading, readings, updateReading } from '../../features/divination/records'
import { prepareAttempt, readingAttempts, submitAttempt } from '../../features/divination/readingAttempts'
import ReadingEvidence from '../../features/divination/ReadingEvidence.vue'
import { baziBoundaryChoices, baziGender, projectBazi } from '../../features/charts/bazi'
import StudyLayerPicker from './StudyLayerPicker.vue'
import StudyPersonal from './StudyPersonal.vue'
import StudyRelations from './StudyRelations.vue'
import StudyEvidence from './StudyEvidence.vue'
import {
  personalTabs, flowLayers, changesToStudy,
  type PersonalTab, type FlowLayer, type RelationPanel, type RelationPosition,
  sampleProfiles,
  maxRelationMembers,
  relationPairStudy,
  scenes,
  studyQuery,
  topics,
  type Chapter,
  type Insight,
  type Pair,
  type Study,
} from '../../features/charts/study'

const props = defineProps<{
  query: Query
  boundaryDefault: string
  solarDefault: boolean
  defaultLayers: FlowLayer[]
  currentScroll: () => number
}>()
const q = studyQuery(props.query)
const relation = q.view === 'match-bazi' || q.chapter === 'relations'
const chapter = ref<Chapter>(
  relation
    ? 'relations'
    : q.chapter === 'decade'
      ? 'decade'
      : q.chapter === 'annual' || q.view === 'cycles'
        ? 'annual'
        : 'natal',
)
const flowChapter = ref<'annual' | 'decade'>(chapter.value === 'decade' ? 'decade' : 'annual')
const personalTab = ref<PersonalTab>(['annual', 'decade'].includes(chapter.value) || q.tab === 'flow' ? 'flow' : q.tab === 'chart' ? 'chart' : 'birth')
const selectedPillar = ref(2)
const tabOffsets: Partial<Record<PersonalTab, number>> = {}
const layers = ref<FlowLayer[]>([...props.defaultLayers])
const draftLayers = ref<FlowLayer[]>([])
const ruleChanges = ref<string[]>([])
const topic = ref(topics.some((t) => t.key === q.topic) ? q.topic || '' : '')
const scene = ref(scenes.includes(q.scene || '') ? q.scene! : scenes[0]!)
const demo = ref(q.sample === '1')
let restart = q.restart === '1'
const profiles = computed(() => (demo.value ? sampleProfiles : savedProfiles.value))
const members = ref<string[]>([])
const selectedYear = ref<number>()
const selectedCycle = ref('')
const mobileRailOpen = ref(false)
const relationSetupOpen = ref(false)
const detail = ref(false)
const rulesOpen = ref(false)
const boundary = ref(props.boundaryDefault)
const solar = ref(props.solarDefault)
const rulesDraft = ref({ boundary: boundary.value, solar: solar.value })
const calculationGenders = ref<Record<string, string>>({})
const draftGenders = ref<Record<string, string>>({})
function openRules() {
  rulesDraft.value = { boundary: boundary.value, solar: solar.value }
  draftGenders.value = { ...calculationGenders.value }
  draftLayers.value = [...layers.value]
  rulesOpen.value = true
}
const placeDrafts = ref<Record<string, ChartSite>>({})
const savingPlace = ref('')
const placeError = ref('')
const loading = ref(true)
const error = ref('')
const study = shallowRef<Study>()
const reportId = ref('')
const reportTarget = computed(() => reportId.value ? reportReturn(props.query, reportId.value) : undefined)
const snapshot = ref('')
const inspect = ref<Insight>()
const pairPreview = shallowRef<Pair>()
const filter = ref('')
let personalSelection = ''
let relationSelection: string[] = []
const relationPositions = new Map<string, RelationPosition>()
function panelPosition(result: Study) {
  const key = JSON.stringify([identity.value?.id, demo.value, snapshot.value, result.scene, result.members.map(m => m.id)])
  let position = relationPositions.get(key)
  if (!position) {
    position = { panel: 'compare', tops: {} }
    relationPositions.set(key, position)
  }
  return position
}
function rememberPanel(result: Study, panel: RelationPanel, top?: number) {
  const position = panelPosition(result)
  position.panel = panel
  if (top !== undefined) position.tops[panel] = top
}
function rememberRootPanel(panel: RelationPanel, top?: number) {
  if (study.value) rememberPanel(study.value, panel, top)
}
function rememberPairPanel(panel: RelationPanel, top?: number) {
  if (selectedPair.value) rememberPanel(selectedPair.value, panel, top)
}
const pairDirection = ref('')
const rootDirection = ref('')
const pairAnchor = ref('')
const memberPreview = ref('')
let pairTop = 0
let generation = 0
const relationMode = computed(() => chapter.value === 'relations')
const isLocked = computed(() => Boolean(snapshot.value))
const selectedPair = computed(() => study.value && pairPreview.value ? relationPairStudy(study.value, pairPreview.value) : undefined)
const member = computed(() => (selectedPair.value || study.value)?.members.find(item => item.id === memberPreview.value))
const memberBoard = computed(() => member.value ? projectBazi(member.value.chart) : undefined)
const selectedIds = computed(() => members.value.filter(Boolean))
const activeProfiles = computed(() =>
  selectedIds.value.map((id) => profiles.value.find((p) => p.id === id)).filter((p) => !!p),
)
const readyCount = computed(() => Boolean(members.value[0] && (!relationMode.value || members.value[1])))
const pairSlots = [{ index: 0, label: '甲方' }, { index: 1, label: '乙方' }] as const
const savedRecord = computed(() => readings.state.value.find((r) => r.id === reportId.value))
const saved = computed(() => savedRecord.value?.saved)
const draftSummary = computed(() => {
  const edits: string[] = []
  if (boundary.value !== rulesDraft.value.boundary) edits.push('换日改为' + ruleLabel.value + '，将重新核对日柱、时柱及十神。')
  if (solar.value !== rulesDraft.value.solar) edits.push(rulesDraft.value.solar ? '按出生地经度校正日时。' : '日时改按出生地民用钟表。')
  if (Object.keys({...calculationGenders.value, ...draftGenders.value}).some(id => calculationGenders.value[id] !== draftGenders.value[id])) edits.push('将按所选起运口径核对大运顺逆和区间。')
  if (flowLayers.some(l => layers.value.includes(l.key) !== draftLayers.value.includes(l.key))) edits.push('显示列改为' + (flowLayers.filter(l => draftLayers.value.includes(l.key)).map(l => l.label).join('、') || '全部收起') + '。')
  return edits
})
const ruleLabel = computed(() => baziBoundaryChoices.find((o) => o.value === rulesDraft.value.boundary)?.label || '')
const relationStatus = computed(() => demo.value ? '公开示例' : snapshot.value ? '历史快照' : '当前解读')
const pageTitle = computed(() => (study.value ? study.value.members.map((m) => m.name).join('、') : ''))
const missingLongitude = computed(() => activeProfiles.value.some(p => p.longitude === undefined))
const pendingLongitude = computed(() => !isLocked.value && solar.value && missingLongitude.value)
const queryYear = Number(q.year || (q.date && q.date.slice(0, 4)))

function slotOptions(index: number) {
  return profiles.value.filter(p => p.id === members.value[index] || !selectedIds.value.includes(p.id))
}

function selectSlot(index: number, id: string, reread = true) {
  if (id && !slotOptions(index).some(p => p.id === id)) return
  if ((members.value[index] || '') === id) return
  const refresh = relationMode.value && Boolean(study.value || loading.value)
  resetResult()
  filter.value = ''
  members.value = [members.value[0] || '', members.value[1] || '', ...members.value.slice(2)]
  members.value[index] = id
  if (reread && refresh && readyCount.value) void read()
}

async function confirmPlace(profile: BirthProfile) {
  const site = placeDrafts.value[profile.id]
  if (!site || !chartSite(site) || savingPlace.value) return
  savingPlace.value = profile.id
  placeError.value = ''
  try {
    await saveChartBirth(profile, { ...chartBirth(profile), site }, true)
    delete placeDrafts.value[profile.id]
    if (readyCount.value && !pendingLongitude.value) {
      restart = true
      void read()
    }
  } catch (cause) {
    placeError.value = apiMessage(cause)
  } finally {
    savingPlace.value = ''
  }
}
function resetResult() {
  generation++
  loading.value = false
  study.value = undefined
  reportId.value = ''
  inspect.value = undefined
  pairPreview.value = undefined
  memberPreview.value = ''
  pairAnchor.value = ''
  rootDirection.value = ''
  error.value = ''
}
function useStudy(value: Study, id = '') {
  study.value = value
  reportId.value = id
  members.value = value.members.map((m) => m.id)
  chapter.value = value.chapter
  scene.value = value.scene
  if (value.chapter === 'relations') relationSetupOpen.value = false
  if (value.chapter === 'annual' || value.chapter === 'decade') {
    flowChapter.value = value.chapter
    personalTab.value = 'flow'
  }
  if (value.chapter === 'annual') selectedYear.value = value.year
  if (value.chapter === 'decade') selectedCycle.value = value.period?.start || ''
}
async function read() {
  resetResult()
  if (!readyCount.value || pendingLongitude.value) return
  const turn = generation
  loading.value = true
  const opts = {
    members: [...selectedIds.value],
    calculation_genders: demo.value || snapshot.value ? undefined : Object.fromEntries(
      activeProfiles.value.filter(p => !baziGender(p.gender) && calculationGenders.value[p.id])
        .map(p => [p.id, calculationGenders.value[p.id]])),
    chapter: chapter.value,
    scene: scene.value,
    boundary: boundary.value,
    year: chapter.value === 'annual' ? selectedYear.value : undefined,
    cycle: chapter.value === 'decade' ? selectedCycle.value || undefined : undefined,
    source_id: !demo.value && snapshot.value ? snapshot.value : undefined,
    longitudes:
      solar.value && (demo.value || !snapshot.value)
        ? Object.fromEntries(activeProfiles.value.map((profile) => [profile.id, profile.longitude]))
        : {},
  }
  try {
    if (demo.value) {
      const value = await api<Study>('/bazi/example', { method: 'POST', body: opts })
      if (turn === generation) useStudy(value)
    } else {
      const account = await requireVisitor()
      if (turn !== generation) return
      const record = opts.chapter === 'relations'
        ? await readRelationship(opts, account.id)
        : await performReading('bazi-study', opts, undefined, undefined, undefined, account.id)
      if (!record.study) throw new Error('study')
      if (turn === generation && identity.value?.id === account.id) useStudy(record.study, record.id)
    }
  } catch (cause) {
    if (turn !== generation) return
    if (
      opts.year &&
      cause instanceof ApiError &&
      ['year_before_birth', 'year_out_of_range'].includes(cause.code)
    ) {
      selectedYear.value = undefined
      await read()
      toast(cause.code === 'year_before_birth' ? '所选流年早于出生，已定位到可读流年。' : '原选年份超出此档案范围，已定位到可读流年。')
    } else if (opts.cycle && cause instanceof ApiError && cause.code === 'unknown_period') {
      selectedCycle.value = ''
      await read()
      toast('原运段已改变，已定位到这份盘的大运。')
    } else error.value = apiMessage(cause)
  } finally {
    if (turn === generation) loading.value = false
  }
}
function readRelationship(opts: object, accountId: string) {
  const prior = readingAttempts.state.value['bazi-study']
  const attempt = !restart && prior && JSON.stringify(prior.payload) === JSON.stringify(opts)
    ? prior : prepareAttempt('bazi-study', opts)
  restart = false
  return submitAttempt('bazi-study', attempt, accountId)
}
async function init(useSample = demo.value, fromLink = true, retain?: string[]) {
  resetResult()
  const turn = generation
  loading.value = true
  if (demo.value !== useSample) {
    personalSelection = ''
    relationSelection = []
  }
  demo.value = useSample
  calculationGenders.value = {}
  filter.value = ''
  placeDrafts.value = {}
  placeError.value = ''
  snapshot.value = ''
  solar.value = demo.value ? false : props.solarDefault
  boundary.value = props.boundaryDefault
  rulesDraft.value = { boundary: boundary.value, solar: solar.value }
  try {
    if (!demo.value) {
      await restoreIdentity()
      await refreshBirthProfiles()
      if (generation !== turn) return
      if (fromLink && q.resume === '1') {
        const attempt = readingAttempts.state.value['bazi-study']
        if (attempt && identity.value) {
          const saved = await submitAttempt('bazi-study', attempt, identity.value.id)
          if (turn === generation && saved.study) {
            snapshot.value = saved.id
            useStudy(saved.study, saved.id)
          }
          return
        }
      }
      if (fromLink && q.snapshot) {
        await fetchReading(q.snapshot)
        if (generation !== turn) return
        const archive = readings.state.value.find((r) => r.id === q.snapshot)
        if (!archive?.study) {
          error.value = '这份历史解读不可用。'
          return
        }
        snapshot.value = archive.id
        useStudy(archive.study, archive.id)
        const pair = archive.study.pairs.find((p) => 'pair:' + p.ids.join(',') === q.insight)
        if (pair) {
          if (archive.study.members.length > 2) openPair(pair)
          inspect.value = selectedPair.value?.cards[0] || pair.overview?.[0] || archive.study.cards[0]
        } else if (q.insight)
          inspect.value = [
            ...archive.study.cards,
            ...archive.study.segments.flatMap((s) => s.cards),
            ...archive.study.groups.map((g) => g.insight),
          ].find((c) => c?.id === q.insight)
        return
      }
    }
    if (turn !== generation) return
    if (fromLink && !demo.value && !savedProfiles.value.length && !q.id && !q.second && !q.members && !q.resume) {
      return init(true, false, relationMode.value ? sampleProfiles.slice(0, 2).map(person => person.id) : undefined)
    }
    const requested = fromLink
      ? q.members !== undefined
        ? q.members.split(/[,~]/)
        : relationMode.value ? [q.id || '', q.second || ''] : [q.id || '']
      : retain || []
    const nonempty = requested.filter(Boolean)
    const duplicate = new Set(nonempty).size !== nonempty.length
    const tooMany = relationMode.value && nonempty.length > maxRelationMembers
    const seen = new Set<string>()
    const chosen = requested.map(id => {
      if (!id || seen.has(id) || !profiles.value.some(p => p.id === id)) return ''
      seen.add(id)
      return id
    })
    const preferred = (demo.value ? profiles.value[0]?.id : defaultProfile.value?.id) || ''
    members.value = relationMode.value
      ? [chosen[0] || (requested.some(Boolean) ? '' : preferred), chosen[1] || '', ...chosen.slice(2).filter(Boolean)].slice(0, maxRelationMembers)
      : [chosen[0] || (requested.some(Boolean) ? '' : preferred)].filter(Boolean)
    selectedYear.value =
      fromLink && Number.isInteger(queryYear) && queryYear >= 1900 && queryYear <= 2199
        ? queryYear
        : undefined
    selectedCycle.value = fromLink ? q.cycle || '' : ''
    if (tooMany) {
      error.value = '最多选择 6 名参与者。请核对成员后再查看。'
    } else if (duplicate) {
      error.value = '参与者档案重复，请为每个位置选择不同的人。'
    } else if (requested.some((id, index) => id && !chosen[index])) {
      error.value = '一份或多份档案不可用，请重新选择对应位置。'
    } else if (readyCount.value) await read()
  } catch (cause) {
    if (turn === generation) error.value = apiMessage(cause)
  } finally {
    if (turn === generation) loading.value = false
  }
}
onMounted(() => init())
watch(() => identity.value?.id, (current, previous) => {
  if (previous && current !== previous && !demo.value) {
    personalSelection = ''
    relationSelection = []
    members.value = []
    void init(false, false)
  }
})
onUnmounted(() => {
  generation++
})
function setMode(value: 'natal' | 'relations') {
  if ((value === 'relations') === relationMode.value && !isLocked.value) return
  if (relationMode.value) relationSelection = [...members.value]
  else personalSelection = members.value[0] || personalSelection
  const valid = (id: string) => id && profiles.value.some(profile => profile.id === id)
  const start = members.value.find(valid) || profiles.value.find(profile => profile.isDefault)?.id || ''
  resetResult()
  snapshot.value = ''
  filter.value = ''
  chapter.value = value === 'natal' && personalTab.value === 'flow' ? flowChapter.value : value
  topic.value = ''
  mobileRailOpen.value = false
  ruleChanges.value = []
  members.value = value === 'relations'
    ? (relationSelection.length ? relationSelection.map(id => valid(id) ? id : '') : [start])
    : [valid(personalSelection) ? personalSelection : start]
  if (readyCount.value) void read()
}
async function selectTab(tab: PersonalTab) {
  if (personalTab.value === tab) return
  tabOffsets[personalTab.value] = props.currentScroll()
  personalTab.value = tab
  const next = tab === 'flow' ? flowChapter.value : 'natal'
  if (chapter.value !== next) {
    chapter.value = next
    await read()
  }
  if (personalTab.value !== tab || chapter.value !== next) return
  await nextTick()
  uni.pageScrollTo({ scrollTop: tabOffsets[tab] || 0, duration: 0 })
}
function changeChapter(next: 'annual' | 'decade', year?: number) {
  if (chapter.value === next && (year === undefined || selectedYear.value === year)) return
  flowChapter.value = next
  personalTab.value = 'flow'
  chapter.value = next
  if (year !== undefined) selectedYear.value = year
  void read()
}
function openCycle(start: string) {
  selectedCycle.value = start
  void read()
}
function chooseProfile(id: string) {
  members.value = [id]
  selectedPillar.value = 2
  ruleChanges.value = []
  selectedCycle.value = ''
  void read()
}
function toggleMember(id: string) {
  if (members.value.slice(0, 2).includes(id) || (!selectedIds.value.includes(id) && selectedIds.value.length >= maxRelationMembers)) return
  const refresh = Boolean(study.value || loading.value)
  resetResult()
  filter.value = ''
  members.value = members.value.includes(id) ? members.value.filter((k) => k !== id) : [...members.value, id]
  if (refresh && readyCount.value) void read()
}
function changeScene(s: string) {
  if (scene.value === s) return
  scene.value = s
  if (readyCount.value && (study.value || loading.value)) void read()
}
function openPair(pair: Pair) {
  pairTop = props.currentScroll()
  pairDirection.value = ''
  pairAnchor.value = ''
  pairPreview.value = pair
}
function closePair() {
  pairPreview.value = undefined
  void nextTick(() => uni.pageScrollTo({ scrollTop: pairTop, duration: 0 }))
}
function openPairEvidence(insight: Insight) {
  pairAnchor.value = insight.id.startsWith('from-') ? 'pair-relation-direction' : 'pair-relation-' + insight.id
  inspect.value = insight
}
function openMember(id: string) {
  pairAnchor.value = 'pair-relation-members'
  memberPreview.value = id
}
function edit(id?: string, slot?: number, field?: 'clock') {
  const fromSample = demo.value
  if (fromSample && id) return
  if (id && !profiles.value.some((p) => p.id === id)) return toast('原档案已删除，这份历史解读仍可查看。')
  const target = destination('charts', q.view === 'match-bazi' ? 'match-bazi' : q.view === 'cycles' ? 'cycles' : 'bazi', {
    ...reportPreviewContext(props.query),
    chapter: chapter.value,
    tab: personalTab.value,
    year: selectedYear.value ? String(selectedYear.value) : undefined,
    cycle: selectedCycle.value || undefined,
    date: q.date,
    timezone: q.timezone,
    from: q.from,
    firstSign: q.firstSign,
    secondSign: q.secondSign,
    topic: q.from === 'concern' ? q.topic : topic.value,
    scene: scene.value,
    sample: fromSample ? '1' : undefined,
    id: fromSample ? undefined : members.value[0],
    second: fromSample ? undefined : members.value[1],
    members: fromSample ? '' : members.value.join('~'),
  })
  const position = relationMode.value ? slot ?? (!fromSample && members.value[0] ? 1 : 0) : undefined
  void openChartProfileEditor(target, position === 1 ? 'second' : 'first', (savedId) => {
    if (fromSample) { void init(false, false, [savedId]); return }
    // A new profile revision must produce a new reading even when the IDs are unchanged.
    restart = true
    if (position !== undefined) {
      if (slot !== undefined || !members.value[position]) selectSlot(position, savedId, false)
    }
    else members.value = [savedId]
    if (readyCount.value) void read()
    else resetResult()
  }, id, position, { useExisting: fromSample, field })
}
async function bookmark() {
  if (!reportId.value) return
  try {
    await updateReading(reportId.value, { saved: !saved.value })
    toast(saved.value ? '已收藏这份解读' : '已取消收藏')
  } catch (cause) {
    toast(apiMessage(cause))
  }
}
function goToSelection() {
  relationSetupOpen.value = true
  void nextTick(() => uni.pageScrollTo({ selector: '#study-selection', duration: 0 }))
}
function resetDraft() {
  rulesDraft.value = { boundary: 'midnight', solar: false }
  draftGenders.value = {}
  draftLayers.value = ['month']
}
async function applyRules() {
  const before = study.value
  const recalculate = boundary.value !== rulesDraft.value.boundary || solar.value !== rulesDraft.value.solar ||
    JSON.stringify(calculationGenders.value) !== JSON.stringify(draftGenders.value)
  layers.value = [...draftLayers.value]
  calculationGenders.value = { ...draftGenders.value }
  boundary.value = rulesDraft.value.boundary
  solar.value = rulesDraft.value.solar
  rulesOpen.value = false
  mobileRailOpen.value = false
  ruleChanges.value = []
  if (readyCount.value && (recalculate || !before)) {
    await read()
    if (before && study.value && before.members.map(m => m.id).join() === study.value.members.map(m => m.id).join()) {
      ruleChanges.value = changesToStudy(before, study.value)
    }
  }
}
function resetForMode() {
  detail.value = false
  if (demo.value && !savedProfiles.value.length) return edit()
  const publicPair = !demo.value && relationMode.value ? sampleProfiles.slice(0, 2).map(profile => profile.id) : undefined
  void init(!demo.value, false, publicPair)
}
</script>
<template>
  <view class="study-space content-width" :class="{ 'has-personal-result': study && !relationMode, 'relation-mode': relationMode }">
    <view class="study-mast"
      ><view class="mast-mark"><AppIcon :name="relationMode ? 'match' : 'bazi'" /></view
      ><view
        ><text class="mast-title content-title">{{ relationMode ? '八字合盘' : '八字运势' }}</text
        ><text v-if="!relationMode" class="mast-sub">读自己的命盘，也看彼此怎样相处。</text></view
      ></view
    >
    <view v-if="study && study.chapter !== 'relations'" class="study-mobile-actions">
      <button class="rail-btn action-button" :aria-expanded="mobileRailOpen" @tap="mobileRailOpen = !mobileRailOpen">
        {{ mobileRailOpen ? '收起档案与设置' : isLocked ? '档案快照 · ' + pageTitle : (demo ? '公开示例 · ' : '当前档案 · ') + pageTitle }}
      </button>
      <button v-if="!isLocked" class="rail-btn action-button" @tap="setMode('relations')">看关系</button>
    </view>
    <view class="study-layout" :class="{ 'relations-ready': relationMode && study && !loading }">
      <view id="study-selection" class="study-rail"
        :class="{ 'mobile-rail-collapsed': study && study.chapter !== 'relations' && !mobileRailOpen }">
        <DetailDialog :key="String(mobileRailOpen)" :inline="!mobileRailOpen" title="档案与设置" @close="mobileRailOpen = false">
        <view v-if="relationMode && study && !relationSetupOpen && !isLocked" class="relation-selection">
          <text class="snapshot-names content-title">{{ pageTitle }}</text>
          <text class="rail-caption">{{ scene }}</text>
          <button class="rail-btn return-solo action-button" @tap="setMode('natal')">返回个人盘</button>
          <button class="rail-btn action-button" role="button" tabindex="0" @tap="goToSelection" @keydown.enter.prevent="goToSelection">调整参与者与场景</button>
        </view>
        <template v-else>
        <view class="rail-head"
          ><text class="rail-caption">{{ demo ? '公开示例' : relationMode ? '选两个人开始' : '出生档案' }}</text
          ><button v-if="demo || profiles.length" class="link-action action-button" @tap="resetForMode">
            {{ demo ? '使用个人档案' : '看示例' }}
          </button></view
        >
        <view v-if="!isLocked" class="mode-switch"
          ><button class="mode-solo action-button" :class="{ chosen: !relationMode }" @tap="setMode('natal')">看个人</button
          ><button class="mode-rel action-button" :class="{ chosen: relationMode }" @tap="setMode('relations')">
            看关系
          </button></view
        >
        <template v-if="isLocked">
          <text class="snapshot-names content-title">{{ pageTitle || '档案快照' }}</text>
          <button class="rail-btn action-button" @tap="init(false, false, [...members])">用当前档案重新查看</button>
        </template>
        <template v-else-if="profiles.length">
          <BirthProfilePicker
            v-if="!relationMode"
            label="当前档案" compact
            :show-manage="!demo"
            :model-value="members[0] || ''"
            :items="profiles"
            @update:model-value="chooseProfile"
          />
          <view v-else class="member-selection">
            <view class="pair-slots">
            <view v-for="slot in pairSlots" :key="slot.index" class="stack pair-slot">
              <BirthProfilePicker compact paired clearable :empty-label="slotOptions(slot.index).length ? '选择' + slot.label : '添加' + slot.label + '档案'"
                :label="slot.label" :items="slotOptions(slot.index)" :model-value="members[slot.index] || ''"
                :show-manage="false" :disabled="demo && !slotOptions(slot.index).length"
                @empty="edit(undefined, slot.index)" @update:model-value="selectSlot(slot.index, $event)" />
              <button v-if="!demo" class="link-action action-button" @tap="edit(members[slot.index] || undefined, slot.index)">
                {{ members[slot.index] ? '编辑' + slot.label + '档案' : '为' + slot.label + '添加出生档案' }}
              </button>
            </view>
            </view>
            <template v-if="readyCount && profiles.length > 2">
              <text class="rail-caption">其他参与者 · 已选 {{ selectedIds.length }} / {{ maxRelationMembers }} 人</text>
              <button v-for="p in profiles.filter(item => !members.slice(0, 2).includes(item.id))" :key="p.id"
                class="member-choice" :class="{ chosen: members.includes(p.id) }" :aria-pressed="members.includes(p.id)"
                :disabled="selectedIds.length >= maxRelationMembers && !members.includes(p.id)" @tap="toggleMember(p.id)">
                <text>{{ p.name }} · {{ p.date }}</text><text>{{ members.includes(p.id) ? '已选' : '选择' }}</text>
              </button>
            </template>
            <button v-if="readyCount && !demo && selectedIds.length < maxRelationMembers" class="link-action"
              @tap="edit(undefined, members.length)">添加其他参与者档案</button>
          </view>
          <button v-if="!demo && !relationMode" class="link-action add-profile action-button" @tap="edit()">添加出生档案</button>
          <template v-if="relationMode">
            <text class="rail-caption">相处场景</text
            ><view class="scene-row"
              ><button
                v-for="s in scenes"
                :key="s"
                class="scene action-button"
                :class="{ chosen: s === scene }"
                @tap="changeScene(s)"
              >
                {{ s }}
              </button></view
            >
            <button
              class="btn primary calculate-rel"
              :disabled="!readyCount || loading || pendingLongitude"
              @tap="read"
            >
              {{ selectedIds.length > 2 ? '查看整组关系' : '查看双人对照' }}
            </button>
          </template>
          <text v-if="!demo && !relationMode && activeProfiles[0]" class="rail-caption">本次采用 {{ activeProfiles[0].name }} · 档案性别 {{ profileGender(activeProfiles[0]) }}{{ activeProfiles[0].approximateTime ? ' · 约时按日期排盘' : '' }}</text>
          <button class="link-action action-button" @tap="openRules">计算口径</button>
          <text v-if="pendingLongitude && !rulesOpen" class="notice">请在计算口径中补充出生地或改用民用时间。</text>
          <DetailDialog v-if="rulesOpen" title="计算口径" @close="rulesOpen = false">
            <view class="rules-box"><text class="panel-head">影响计算</text><text class="rail-caption">子时和真太阳时影响日柱、时柱。年月柱依交节时刻。</text>
            <view v-for="p in activeProfiles.filter(item => !baziGender(item.gender))" :key="p.id" class="stack">
              <SelectField :label="p.name + ' · 本次起运口径'" :model-value="draftGenders[p.id] || ''"
                :options="[{ value: '', label: '跳过，只看可定的柱' }, { value: 'female', label: '女命' }, { value: 'male', label: '男命' }]"
                @update:model-value="draftGenders[p.id] = $event" />
              <text class="muted small">用于确定大运顺逆，仅随这一份盘保存。档案性别为{{ profileGender(p) }}。</text>
            </view>
            <SelectField hide-label
              label="子时规则"
              :model-value="rulesDraft.boundary"
              :options="baziBoundaryChoices"
              @update:model-value="rulesDraft.boundary = $event"
            />
            <button v-if="!demo" class="rail-btn action-button" @tap="rulesDraft.solar = !rulesDraft.solar">
              {{ rulesDraft.solar ? '真太阳时（近似）' : '出生地民用时间' }} · 切换
            </button>
            <view v-if="rulesDraft.solar && !demo">
              <view v-for="p in activeProfiles" :key="p.id" class="stack">
                <ChartPlaceField :label="p.name + '的出生地'" :model-value="placeDrafts[p.id] || chartBirth(p).site"
                  :disabled="Boolean(savingPlace)" @update:model-value="placeDrafts[p.id] = $event" />
                <button v-if="placeDrafts[p.id]" class="btn" :disabled="Boolean(savingPlace) || !chartSite(placeDrafts[p.id]!)"
                  @tap="confirmPlace(p)">{{ savingPlace === p.id ? '正在保存…' : '确认出生地并更新档案' }}</button>
              </view>
              <text v-if="placeError" class="error" role="alert">{{ placeError }}</text>
            </view>
            <StudyLayerPicker v-model="draftLayers" />
            <text class="rail-caption">默认采用午夜换日、出生地民用时间，显示流月。显示列只控制流盘中的对照表。</text>
            <view v-if="draftSummary.length" class="rules-result"><text v-for="line in draftSummary" :key="line">{{ line }}</text></view>
            <view class="scene-row"><button class="rail-btn action-button" @tap="resetDraft">恢复默认</button>
              <button class="rail-btn action-button" @tap="rulesOpen = false">取消</button>
              <button class="btn primary apply-rules" :disabled="rulesDraft.solar && missingLongitude" @tap="applyRules">应用</button></view>
            </view>
          </DetailDialog>
        </template>
        </template>
        </DetailDialog>
      </view>
      <view class="study-paper">
        <view v-if="!relationMode && (profiles.length || isLocked)" id="study-tabs" class="chapter-tabs" aria-label="八字页签">
          <button
            v-for="tab in personalTabs"
            :key="tab.key"
            class="study-tab action-button"
            :class="{ chosen: personalTab === tab.key }" :aria-pressed="personalTab === tab.key"
            @tap="selectTab(tab.key)"
          >
            <text>{{ tab.label }}</text>
          </button>
        </view>
        <view v-if="ruleChanges.length" class="rules-result" role="status">
          <text class="panel-head">本次重排</text><text v-for="line in ruleChanges" :key="line">{{ line }}</text>
        </view>
        <view v-if="loading" class="state-box" role="status"><text>正在排盘…</text></view>
        <view v-else-if="error" class="state-box"
          ><text class="error">{{ error }}</text
          ><button class="rail-btn action-button" @tap="readyCount ? read() : init()">重试</button></view
        >
        <view v-else-if="!profiles.length && !isLocked" class="state-box"
          ><text class="state-title content-title">用谁的档案来看？</text
          ><text>只需先填姓名和出生日期，时辰可稍后补充。</text
          ><button class="btn primary" @tap="edit()">
            {{ identity && !identity.is_guest ? '添加出生档案' : '登录并添加档案' }}</button
          ><button class="rail-btn see-demo action-button" @tap="resetForMode">先看示例</button></view
        >
        <view v-else-if="!study" class="state-box"
          ><text class="state-title content-title">{{ pendingLongitude ? '补充计算口径' : '想看谁和谁的相处？' }}</text
          ><text>{{
            pendingLongitude
              ? '在计算口径里确认出生城市，或切换为民用时间。'
              : '选两人看双向对照，选三人及以上看整组关系。'
          }}</text></view
        >
        <template v-else>
          <StudyPersonal :reading-id="reportId"
            v-if="study.chapter !== 'relations'"
            :key="[study.members[0]?.id, study.chapter, study.year].join(':')"
            :result="study"
            :sample="demo"
            :detailed="detail" :tab="personalTab" :flow-year="selectedYear" :pillar="selectedPillar" :layers="layers"
            @select="selectedPillar = $event" @board="selectTab('chart')" @decade="changeChapter('decade')"
            :editable="!demo && !isLocked"
            :topic="topic"
            @inspect="inspect = $event"
            @toggle-detail="detail = !detail"
            @topic="topic = $event"
            @year="changeChapter('annual', $event)"
            @cycle="openCycle"
            @edit="edit(members[0], undefined, 'clock')"
          />
          <text v-if="study.chapter === 'relations'" class="relation-version">{{ relationStatus }}<text v-if="savedRecord"> · {{ displayDate(savedRecord.date) }}</text></text>
          <StudyRelations :reading-id="reportId" :sample="demo"
            v-if="study.chapter === 'relations'"
            :key="members.join(',')"
            :result="study" :position="panelPosition(study)" @position="rememberRootPanel"
            :filter="filter"
            :detailed="detail"
            :direction="rootDirection"
            @inspect="inspect = $event"
            @pair="openPair"
            @member="openMember"
            @filter="filter = $event"
            @direction="rootDirection = $event"
          />
          <view v-if="relationMode" class="relation-tools">
            <button v-if="!isLocked" class="rail-btn mobile-rel-action action-button" role="button" tabindex="0"
              @tap="goToSelection" @keydown.enter.prevent="goToSelection">调整参与者与场景</button>
            <button v-if="study.members.length === 2" class="link-action toggle-details action-button" role="button" tabindex="0"
              :aria-expanded="detail" @tap="detail = !detail" @keydown.enter.prevent="detail = !detail">{{ detail ? '收起详版' : '查看详版' }}</button>
            <NavLink v-if="identity && !identity.is_guest" class="link" :to="destination('account', 'records', { kind: 'bazi-study', chapter: 'relations' })">
              合盘记录
            </NavLink>
          </view>
          <view v-if="reportId" class="record-actions"
            ><button class="rail-btn action-button" @tap="bookmark">{{ saved ? '已收藏' : '收藏这份解读' }}</button
            ><ResultQuestion v-if="members.length <= 2" :reading-id="reportId" role-id="report" scope="本次保存的八字解读" />
            <ReadingEvidence v-if="savedRecord" :reading="savedRecord" />
          </view
          >
          <view v-if="reportId || demo" class="report-access">
            <NavLink class="btn" :to="reportTarget || destination('ai', 'preview', { id: relationMode ? 'match-bazi' : 'bazi', source: reportId || undefined })" :mode="reportTarget ? 'redirect' : 'navigate'">{{ reportId ? '用这份记录看报告' : '查看报告示例' }}</NavLink>
          </view>
        </template>
      </view>
    </view>
    <DetailDialog v-if="selectedPair" :title="selectedPair.members.map(item => item.name).join(' × ')"
      category="组内双人对照" return-label="返回整组" start-expanded :scroll-target="pairAnchor" @close="closePair">
      <StudyRelations :reading-id="reportId" :sample="demo" :original="study" :result="selectedPair" :position="panelPosition(selectedPair)" @position="rememberPairPanel" :direction="pairDirection" filter="" :detailed="false" in-pair
        @inspect="openPairEvidence" @member="openMember" @direction="pairDirection = $event" />
    </DetailDialog>
    <DetailDialog v-if="member && memberBoard" :title="member.name + '的原盘'" category="本次对照所用四柱" start-expanded
      :return-label="selectedPair || study?.members.length === 2 ? '返回双人对照' : '返回整组'" @close="memberPreview = ''">
      <BaziBoard :key="member.id" :reading="memberBoard" />
    </DetailDialog>
    <StudyEvidence
      v-if="inspect && study"
      :key="inspect.id"
      :insight="inspect"
      :members="selectedPair?.members || study.members"
      :version="study.version"
      :sample="demo"
      @close="inspect = undefined"
    />
  </view>
</template>
<style scoped>
.rules-result { display:grid; gap:5px; padding:12px; background:var(--reading-contrast); border:1px solid var(--gilt-edge); border-radius:9px; }
.mobile-rel-action { display: none; }
.report-access { min-height: 60px; }
.report-access :deep(.btn) {
  position: fixed;
  z-index: 12;
  right: max(var(--content-gutter), calc((100vw - 1260px) / 2));
  bottom: calc(var(--shell-bottom-inset, 0px) + 8px);
  min-height: var(--control-height);
  background: var(--curtain);
  border: 1px solid var(--gilt-edge);
}
.relation-selection { display: grid; gap: 8px; }
.relation-tools { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
.relation-version { display: block; color: #d0bcae; font-size: 12px; margin-bottom: 10px; }
.study-space {
  padding-top: 10px;
  padding-bottom: 56px;
  color: #f0eaf6;
}
.study-mast {
  display: flex;
  align-items: center;
  gap: 17px;
  margin: 15px 0 27px;
}
.mast-mark {
  width: 60px;
  height: 60px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px solid #aa8b554f;
  border-radius: 50%;
  box-shadow:
    inset 0 0 17px #9e794924,
    0 5px 20px #0c071a70;
}
.mast-mark :deep(.app-icon) {
  width: 46px;
  height: 46px;
}
.mast-title,
.mast-sub,
.rail-caption,
.snapshot-names {
  display: block;
}
.mast-title {
  font-size: clamp(34px, 4.2vw, 57px);
  color: #f7e6cf;
  font-family: var(--serif);
  letter-spacing: 0.08em;
  line-height: 1.22;

}
.mast-sub {
  font-size: 15px;
  color: #decfe0;
  margin-top: 6px;
  text-shadow: 0 2px 6px #0c0614;
}
.study-layout {
  display: grid;
  grid-template-columns: minmax(220px, 280px) minmax(0, 1fr);
  gap: 24px;
  align-items: start;
}
.study-rail,
.study-paper {
  border: 1px solid #98785962;
  border-radius: 15px;
  background: linear-gradient(135deg, rgba(47, 31, 55, 0.83), rgba(24, 15, 34, 0.68));
  box-shadow:
    inset 0 1px 0 #f1dbaa19,
    0 10px 30px #10081552;
  min-width: 0;
}
.study-rail {
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  position: sticky;
  top: 90px;
}
.study-paper {
  padding: clamp(16px, 2.4vw, 32px);
}
.rail-head,
.member-choice,
.record-actions,
.scene-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.rail-head,
.member-choice {
  justify-content: space-between;
}
.rail-caption,
.link-action,
.scene,
.rail-btn {
  font-size: 13px;
  line-height: 1.55;
}
.rail-caption {
  color: #cbbba5;
}
.link-action,
.rail-btn,
.scene,
.member-choice,
.mode-switch button,
.study-tab {
  background: transparent;
  color: #d9c6d9;
  margin: 0;
  line-height: 1.5;
}
.link-action {
  color: #e4c891;
  padding: 4px 0;
  align-self: flex-start;
}
.mode-switch,
.chapter-tabs {
  display: flex;
  border: 1px solid #a78a5a50;
  background: #160e2280;
  border-radius: 10px;
  padding: 3px;
}
.mode-switch button,
.study-tab {
  flex: 1;
  min-width: 0;
  padding: 8px 3px;
  border-radius: 7px;
  font-size: 15px;
}
.chosen,
.mode-switch .chosen,
.chapter-tabs .chosen {
  color: #ffe5a8;
  border-color: #bb975b94;
  background: linear-gradient(140deg, #8c6d453a, #5e466237);
  box-shadow: inset 0 1px 0 #e6c08e3a;
}
.chapter-tabs {
  margin-bottom: 14px;
}
.study-tab text {
  display: block;
}
.study-tab text:first-child {
  font-size: 17px;
}
.study-tab text + text {
  font-size: 11px;
  opacity: 0.85;
}
.member-selection,
.rules-box,
.state-box {
  display: flex;
  flex-direction: column;
  gap: 9px;
}
.member-choice,
.scene,
.rail-btn {
  padding: 7px 11px;
  border: 1px solid #a590634d;
  border-radius: 7px;
}
.member-choice {
  width: 100%;
  font-size: 15px;
}
.member-choice text:last-child {
  color: #d6bd85;
  font-size: 12px;
}
.scene-row,
.record-actions {
  flex-wrap: wrap;
}
.scene {
  padding: 5px 8px;
}
.state-box {
  align-items: flex-start;
  justify-content: center;
  min-height: 170px;
  color: #c6b6cc;
}
.state-title,
.snapshot-names {
  font-size: 21px;
  color: #f4dfb2;
}
.record-actions {
  border-top: 1px solid #c2a46a43;
  padding-top: 15px;
  margin-top: 18px;
}
.study-mobile-actions { display: none; }
@media (max-width: 899px) {
  .study-mobile-actions { display: flex; gap: 8px; margin-bottom: 8px; }
  .study-mobile-actions .rail-btn { min-height: var(--control-height); }
  .study-rail.mobile-rail-collapsed { display: none; }
  .has-personal-result .study-mast { display: none; }
  .study-mast {
    margin: 3px 0 14px;
    gap: 10px;
  }
  .mast-mark {
    width: 42px;
    height: 42px;
  }
  .mast-mark :deep(.app-icon) {
    width: 33px;
    height: 33px;
  }
  .mast-sub {
    font-size: 13px;
  }
  .relation-mode .study-mast { margin: 4px 0 12px; gap: 9px; }
  .relation-mode .mast-mark { width: 38px; height: 38px; }
  .relation-mode .mast-mark :deep(.app-icon) { width: 30px; height: 30px; }
  .relation-mode .mast-title { font-size: 24px; }
  .relation-mode .mast-sub { display: none; }
  .study-layout {
    display: flex;
    flex-direction: column;
    gap: 12px;
    align-items: stretch;
  }
  .study-rail {
    position: static;
    padding: 14px;
    gap: 9px;
  }
  .relations-ready .study-paper { order: -1; }
  .relations-ready .mobile-rel-action { display: inline-flex; align-self: flex-start; margin-bottom: 9px; }
  .study-paper {
    padding: 15px;
  }
  .member-selection {
    display: flex;
    flex-direction: row;
    flex-wrap: wrap;
    align-items: center;
  }
  .member-selection > .rail-caption {
    width: 100%;
  }
  .member-choice {
    width: auto;
    gap: 5px;
  }
  .study-space {
    padding-bottom: 28px;
  }
  .state-box {
    min-height: 125px;
  }
}
 .pair-slots { display:grid; grid-template-columns:minmax(0,1fr); gap:8px; width:100%; }
.pair-slot { min-width:0; display:grid; grid-template-rows:1fr auto; align-self:stretch; justify-items:stretch; }
.member-selection { align-items:stretch; }
.pair-slot .link-action { min-height: var(--control-height); text-align:left; }
@media (min-width:376px) and (max-width:767px) { .pair-slots { grid-template-columns:repeat(2,minmax(0,1fr)); } }
</style>
