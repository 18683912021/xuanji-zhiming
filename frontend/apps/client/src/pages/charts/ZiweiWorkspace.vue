<script setup lang="ts">
import { readingSource } from '../../shared/readingText'
import { timeZoneLabel } from '../../shared/beijingTime'
import InterpretationPanel from '../../features/divination/InterpretationPanel.vue'
import { chartGuide } from '../../features/charts/chartInterpretation'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import ZiweiPalaceDetails from './ZiweiPalaceDetails.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import ScrollRegion from '../../components/ScrollRegion.vue'
import ResultQuestion from '../../features/ai/ResultQuestion.vue'
import { reportReturn } from '../../features/ai/reportThemes'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import ProfileRequired from '../../features/account/ProfileRequired.vue'
import { openChartProfileEditor, syncProfileLocation } from '../../features/account/profileFlow'
import { refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { palaceObservations, ziweiPalaceName, type ZiweiPalace, type ZiweiPeriod, type ZiweiResult } from '../../features/charts/ziwei'
import { fetchReading, performReading, updateReading, type Reading } from '../../features/divination/records'
import { ApiError, api, apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'
// #ifdef H5
import { releaseModalHistory } from '../../shared/modalHistory'
// #endif

const props = defineProps<{ query: Query }>()
const initial = props.query.snapshot
const selected = ref(props.query.id || '')
const profile = computed(() => selected.value ? savedProfiles.value.find(item => item.id === selected.value) : savedProfiles.value[0])
const sample = ref(props.query.sample === 'rat' || props.query.sample === 'ox' ? props.query.sample : '')
const gender = ref('')
const boundary = ref(props.query.ziweiBoundary === 'late_zi' ? 'late_zi' : 'midnight')
const leap = ref(props.query.ziweiLeap === 'same_month' ? 'same_month' : 'split_after_15')
const settingsOpen = ref(false)
const settingsDialog = ref<InstanceType<typeof DetailDialog>>()
let settingsApplied = false
const draft = ref({ boundary: boundary.value, leap: leap.value })
const ruleChange = ref('')
function openSettings() {
  draft.value = { boundary: boundary.value, leap: leap.value }
  settingsApplied = false
  settingsOpen.value = true
}
async function closeSettings() {
  settingsOpen.value = false
  if (!settingsApplied) return
  settingsApplied = false
  await nextTick()
  // #ifdef H5
  await releaseModalHistory()
  // #endif
  updateProfileLocation()
}
async function applySettings() {
  const before = diagram.value
  const oldBoundary = boundary.value, oldLeap = leap.value
  boundary.value = draft.value.boundary
  leap.value = draft.value.leap
  if ((oldBoundary !== boundary.value || oldLeap !== leap.value) && before) {
    ruleChange.value = ''
    const updated = await calculate()
    if (!updated) {
      boundary.value = oldBoundary
      leap.value = oldLeap
      return
    }
    ruleChange.value = '重排后命宫 ' + before.palaces[before.soul_palace]?.branch + ' → ' + updated.palaces[updated.soul_palace]?.branch
      + '，安宫月份 ' + before.palace_month + ' → ' + updated.palace_month + '。'
  }
  settingsApplied = true
  void settingsDialog.value?.dismiss()
}
const busy = ref(false)
const loadingInput = ref(live)
const loadingYear = ref(false)
const saving = ref(false)
const error = ref('')
const loginNeeded = ref(false)
const yearError = ref('')
const editOpen = ref(false)
const details = ref(false)
const showRules = ref(false)
const layout = ref('matrix')
const enlarged = ref(false)
const activeTab = ref<'natal' | 'decadal' | 'yearly'>(props.query.tab === 'decadal' || props.query.tab === 'yearly' ? props.query.tab : 'natal')
const reading = shallowRef<Reading>()
const diagram = shallowRef<ZiweiResult>()
const period = shallowRef<ZiweiPeriod>()
const routePalace = props.query.palace
const selection = ref<number | undefined>(routePalace && /^(?:[0-9]|1[01])$/.test(routePalace) ? Number(routePalace) : undefined)
const reportTarget = computed(() => reading.value ? reportReturn(props.query, reading.value.id) : undefined)
const scrollPalace = ref('')
const openPalace = ref(false)
const chosenYear = ref('')
const validTarget = ref('')
const yearInput = computed(() => Number(chosenYear.value))
const firstYear = computed(() => period.value ? Math.max(1901, period.value.year - period.value.nominal_age + 1) : 1901)
const yearValid = computed(() => /^\d{4}$/.test(chosenYear.value) && yearInput.value >= firstYear.value && yearInput.value <= 2099)
const tabs = [{ id:'natal', label:'本命' }, { id:'decadal', label:'大限' }, { id:'yearly', label:'流年' }] as const
const genderOptions = [{ value:'male', label:'男命' }, { value:'female', label:'女命' }]
const boundaries = [{ value:'midnight', label:'午夜换日' }, { value:'late_zi', label:'23:00 换日' }]
const leapOptions = [{ value:'split_after_15', label:'闰月十六日起按次月安宫' }, { value:'same_month', label:'闰月沿用本月' }]
const sampleOptions = [{ value:'rat', label:'1984-02-02 · 子时 00:30' }, { value:'ox', label:'1984-02-02 · 丑时 01:30' }]
const order = [[4,1],[3,1],[2,1],[1,1],[1,2],[1,3],[1,4],[2,4],[3,4],[4,4],[4,3],[4,2]]
let request: { payload: string; key: string } | undefined
let revision = 0
let loadingRevision = 0

const palace = computed(() => diagram.value?.palaces[selection.value ?? diagram.value.soul_palace])
const layer = computed(() => activeTab.value === 'decadal' ? period.value?.decadal : activeTab.value === 'yearly' ? period.value?.yearly : undefined)
const tabName = computed(() => tabs.find(item => item.id === activeTab.value)!.label)
const transformations = computed(() => (activeTab.value === 'natal' ? diagram.value?.transformations : layer.value?.transformations || []) || [])
const selectedTransformations = computed(() => transformations.value.filter(item => item.palace === palace.value?.index))
const decadePalace = computed(() => period.value?.decadal && diagram.value?.palaces[period.value.decadal.index])
const decades = computed(() => [...(diagram.value?.palaces || [])].sort((a, b) => a.decade[0] - b.decade[0]))
const currentPalaceName = computed(() => palace.value ? displayedPalace(palace.value) : '')
const majorStars = computed(() => palace.value?.major.map(star => star.name).join('、'))
const observation = computed(() => palaceObservations[currentPalaceName.value] || palaceObservations[currentPalaceName.value.replace(/宫$/, '')])
function displayedPalace(item: ZiweiPalace) { return layer.value?.palace_names[item.index] || item.name }
watch(() => palace.value?.index, async index => {
  scrollPalace.value = ''
  if (index === undefined) return
  await nextTick()
  if (palace.value?.index === index) scrollPalace.value = 'ziwei-select-' + index
}, { flush: 'post' })
function decadeYear(item: ZiweiPalace) {
  const current = period.value
  return current ? current.year - current.nominal_age + item.decade[0] : 0
}
function chooseDecade(item: ZiweiPalace) {
  activeTab.value = 'decadal'
  void changeYear(decadeYear(item))
}
const timeLabel = computed(() => {
  const item = diagram.value?.input
  return item ? (item.hour_index === 0 ? '早子时' : item.hour_index === 12 ? '晚子时' : item.hour_branch + '时') : ''
})
const incomplete = computed(() => !sample.value && !initial && profile.value && (!profile.value.time || !!profile.value.approximateTime))
const selectedKey = computed(() => JSON.stringify([profile.value?.id, profile.value?.date, profile.value?.time,
  profile.value?.timezone, profile.value?.approximateTime, profile.value?.occurrence, profile.value?.lunarBirth, gender.value, boundary.value, leap.value]))
const needsCalculate = computed(() => Boolean(!sample.value && !initial && diagram.value && selectedKey.value !== validTarget.value))

watch([() => profile.value?.id, () => profile.value?.gender], () => {
  if (!profile.value || initial) return
  gender.value = { 男:'male', 女:'female' }[profile.value.gender] || ''
}, { immediate:true })

function setDiagram(result: ZiweiResult, record?: Reading) {
  diagram.value = result
  reading.value = record
  period.value = result.period
  chosenYear.value = String(result.period.year)
  selection.value ??= result.soul_palace
  openPalace.value = false
  editOpen.value = false
  yearError.value = ''
}

async function sampleChart(value = 'rat') {
  if (value !== 'rat' && value !== 'ox') return
  const current = ++revision
  loadingRevision++
  sample.value = value
  diagram.value = undefined
  period.value = undefined
  reading.value = undefined
  busy.value = true
  loadingYear.value = false
  selection.value = undefined
  ruleChange.value = ''
  error.value = ''
  try {
    const data = await api<ZiweiResult>('/ziwei/example?example=' + value)
    if (revision === current) setDiagram(data)
  } catch (cause) { if (revision === current) error.value = apiMessage(cause) }
  finally { if (revision === current) busy.value = false }
}

async function useMyProfile(id?: string) {
  if (id !== undefined) selected.value = id
  revision++
  loadingRevision++
  sample.value = ''
  diagram.value = undefined
  period.value = undefined
  reading.value = undefined
  busy.value = false
  loadingYear.value = false
  ruleChange.value = ''
  await loadInput()
}

async function loadInput() {
  const current = ++revision
  loadingInput.value = true
  error.value = ''
  loginNeeded.value = false
  try {
    await restoreIdentity(false, true)
    if (current !== revision) return
    if (initial) {
      if (!identity.value) { loginNeeded.value = true; return }
      const saved = await fetchReading(initial)
      if (current !== revision) return
      if (!saved?.ziwei) error.value = '找不到这份紫微命盘。'
      else setDiagram(saved.ziwei, saved)
    } else await refreshBirthProfiles()
  } catch (cause) {
    if (current !== revision) return
    if (cause instanceof ApiError && cause.status === 401 && initial) loginNeeded.value = true
    else error.value = apiMessage(cause)
  } finally { if (current === revision) loadingInput.value = false }
}

onMounted(async () => {
  if (!live) return
  if (sample.value) { loadingInput.value = false; await sampleChart(sample.value); return }
  await loadInput()
  if (!initial && !selected.value && !savedProfiles.value.length && !error.value) await sampleChart()
  else if (!initial && profile.value?.time && !incomplete.value && gender.value) await calculate()
})
onBeforeUnmount(() => { revision++; loadingRevision++ })

watch(() => identity.value?.id, (_, previous) => {
  if (!previous || sample.value) return
  revision++
  loadingRevision++
  busy.value = false
  loadingYear.value = false
  diagram.value = undefined
  period.value = undefined
  reading.value = undefined
  openPalace.value = false
  showRules.value = false
  selection.value = undefined
  error.value = ''
  void loadInput()
})

function editProfile(id?: string) {
  const fromSample = sample.value
  void openChartProfileEditor(destination('charts', 'ziwei', {
    ...props.query, id: fromSample ? undefined : profile.value?.id, sample: fromSample || undefined,
    tab: activeTab.value, palace: selection.value?.toString(), ziweiBoundary: boundary.value, ziweiLeap: leap.value,
  }), 'first', value => {
    void chooseProfile(value)
  }, id, undefined, { field: id ? 'clock' : undefined, useExisting: Boolean(fromSample) })
}

function updateProfileLocation() {
  if (!profile.value || sample.value || initial) return
  syncProfileLocation(destination('charts', 'ziwei', {
    ...props.query, view: undefined, sample: undefined, id: profile.value.id,
    tab: activeTab.value, palace: selection.value?.toString(), ziweiBoundary: boundary.value, ziweiLeap: leap.value,
  }))
}

async function chooseProfile(id: string) {
  await useMyProfile(id)
  if (!incomplete.value && gender.value) await calculate()
  updateProfileLocation()
}

async function calculate() {
  const entry = profile.value
  if (!entry?.time || incomplete.value || !gender.value || busy.value || loadingInput.value) return
  const payload = { profile_id: entry.id, gender: gender.value, day_boundary: boundary.value, leap_policy: leap.value }
  const target = selectedKey.value
  const year = period.value?.year
  const selectedName = currentPalaceName.value
  const current = ++revision
  loadingRevision++
  loadingYear.value = false
  if (request?.payload !== target) request = { payload: target, key: requestId() }
  busy.value = true
  error.value = ''
  try {
    const record = await performReading('ziwei', payload, request.key)
    if (record.ziwei && revision === current) {
      setDiagram(record.ziwei, record)
      validTarget.value = target
      if (year && year !== record.ziwei.period.year && year >= firstYear.value) await changeYear(year)
      if (current !== revision) return
      if (selectedName) {
        const samePalace = record.ziwei.palaces.find(item => displayedPalace(item) === selectedName)
        if (samePalace) selection.value = samePalace.index
      }
      return record.ziwei
    }
  } catch (cause) { if (revision === current) error.value = apiMessage(cause) }
  finally { if (revision === current) busy.value = false }
}

async function changeYear(year: number) {
  if (!diagram.value || year < firstYear.value || year > 2099) return
  const current = ++loadingRevision
  const owner = identity.value?.id
  const publicSample = sample.value
  yearError.value = ''
  loadingYear.value = true
  try {
    let next: ZiweiPeriod | undefined
    if (publicSample) next = (await api<ZiweiResult>('/ziwei/example?example=' + publicSample + '&year=' + year)).period
    else if (reading.value) next = await api<ZiweiPeriod>('/readings/ziwei/' + reading.value.id + '/periods?year=' + year)
    if (!next || current !== loadingRevision || (!publicSample && owner !== identity.value?.id)) return
    period.value = next
    chosenYear.value = String(next.year)
  } catch (cause) { if (current === loadingRevision) yearError.value = apiMessage(cause) }
  finally { if (current === loadingRevision) loadingYear.value = false }
}

function atInitialYear() {
  if (!diagram.value) return
  loadingRevision++
  loadingYear.value = false
  period.value = diagram.value.period
  chosenYear.value = String(period.value.year)
  yearError.value = ''
}
function tapPalace(palace: ZiweiPalace) {
  selection.value = palace.index
}

async function save() {
  const item = reading.value
  if (!item || item.saved || saving.value) return
  saving.value = true
  error.value = ''
  try {
    if (await updateReading(item.id, { saved: true }) && reading.value?.id === item.id) reading.value = { ...item, saved: true }
  } catch (cause) { error.value = apiMessage(cause) }
  finally { saving.value = false }
}

function position(index: number) {
  if (layout.value === 'list') return {}
  const [row, column] = order[index] || [1,1]
  return { gridRow: String(row), gridColumn: String(column) }
}
const guide = computed(() => {
  const data = diagram.value, p = palace.value, y = period.value
  if (!data || !p || !y) return
  const tab=activeTab.value, prefix='/period/'+tab
  const transformations = tab==='natal'?data.transformations:y[tab]?.transformations || []
  const extras = tab === 'natal' ? [] : [['本层宫名',prefix+'/palace_names/'+p.index], ['运段年龄',prefix+'/age_range']]
  const markRoot = tab === 'natal' ? '/transformations/' : prefix+'/transformations/'
  for (const [index, mark] of transformations.entries()) {
    if (mark.palace === p.index) extras.push(['化' + mark.kind, markRoot + index + '/star'])
  }
  return chartGuide('ziwei',{...data,period:y},{id:reading.value?.id,sample:!!sample.value,scope:y.year+' 年 · '+currentPalaceName.value,
    summary:(tab==='natal'?'本命':tab==='decadal'?'大限':'流年')+'的'+currentPalaceName.value+'落在'+p.branch+'。'+(majorStars.value?'本宫主星为'+majorStars.value+'。':'可结合对宫及三方核对。'),
    action:observation.value,indices:{palace:p.index},extra:extras})
})
</script>

<template>
  <view class="content-width stack ziwei-workspace">
    <view v-if="!live" class="panel ziwei-panel">连接排盘服务后可生成紫微斗数命盘。</view>
    <template v-else>
      <text v-if="loadingInput || busy" class="notice" role="status">{{ loadingInput ? '正在读取排盘资料…' : '正在计算十二宫与星曜…' }}</text>
      <view v-if="loginNeeded" class="panel stack">
        <text>请登录原账号回看这份紫微命盘。</text>
        <NavLink class="btn primary" :to="destination('login', undefined, { nextView: 'result', id: initial })">登录后回看</NavLink>
      </view>
      <view v-if="error" class="notice error stack" role="alert">
        <text>{{ error }}</text>
        <button v-if="sample && !diagram" class="link" @tap="sampleChart(sample)">重新读取例盘</button>
        <button v-else-if="initial && !diagram" class="link" @tap="loadInput">重新读取命盘</button>
        <button v-else-if="!profile && !diagram" class="link" @tap="loadInput">重新读取档案</button>
        <NavLink v-if="initial && !diagram" class="link" :to="destination('account', 'records')">查看体验记录</NavLink>
      </view>

      <template v-if="diagram && period && palace">
        <view class="panel reading-panel stack ziwei-panel ziwei-heading">
          <view class="actions ziwei-origin">
            <text class="muted small">{{ sample ? '公开例盘' : diagram.profile_name || '紫微命盘' }} · {{ diagram.input.date }} · {{ timeLabel }}</text>
            <button v-if="!sample && !initial" class="link" :aria-expanded="editOpen" @tap="editOpen = !editOpen">更换出生档案</button>
            <button v-if="!sample && !initial" class="link" @tap="openSettings">排盘设置</button>
          </view>
          <BirthProfilePicker v-if="editOpen" label="当前档案" :model-value="profile?.id || ''" :items="savedProfiles"
            :show-manage="false" @update:model-value="chooseProfile" />
          <view class="chips ziwei-tabs" aria-label="命盘层级">
            <button v-for="tab in tabs" :key="tab.id" class="chip" :class="{ selected: activeTab === tab.id }"
              :aria-pressed="activeTab === tab.id" role="button" tabindex="0"
              @tap="activeTab = tab.id" @keydown.enter.prevent="activeTab = tab.id">{{ tab.label }}</button>
          </view>
          <view class="stack ziwei-summary" aria-live="polite">
            <text class="panel-head ziwei-selection">{{ tabName }} · {{ ziweiPalaceName(currentPalaceName) }}</text>
            <text class="muted small">{{ palace.stem }}{{ palace.branch }}位<text v-if="layer && palace.name !== currentPalaceName"> · 本命{{ ziweiPalaceName(palace.name) }}</text></text>
            <text class="gold ziwei-major">{{ majorStars ? '本命主星 · ' + majorStars : '本宫无主星' }}</text>
            <text v-if="observation" class="ziwei-observation">{{ observation }}</text>
          </view>
          <scroll-view scroll-x :scroll-into-view="scrollPalace" class="ziwei-track" aria-label="十二宫选择">
            <view class="ziwei-track-items">
              <button v-for="item in diagram.palaces" :id="'ziwei-select-' + item.index" :key="item.index" class="chip ziwei-compact-palace"
                :class="{ selected: palace.index === item.index }" :aria-pressed="palace.index === item.index" role="button" tabindex="0"
                @tap="tapPalace(item)" @keydown.enter.prevent="tapPalace(item)">
                {{ ziweiPalaceName(displayedPalace(item)) }} · {{ item.branch }}
              </button>
            </view>
          </scroll-view>
          <view class="actions ziwei-controls">
            <button class="btn" aria-haspopup="dialog" @tap="openPalace = true">查看本宫依据</button>
            <button class="link" :aria-expanded="details" @tap="details = !details">{{ details ? '收起本宫全文' : '展开本宫全文' }}</button>
          </view>
          <text v-if="ruleChange" class="notice ziwei-rule-change" role="status">{{ ruleChange }}</text>
          <text v-if="needsCalculate" class="notice">资料已调整。当前显示上次计算的命盘。</text>
          <view v-if="activeTab !== 'natal'" class="stack ziwei-period">
            <text v-if="activeTab === 'yearly'" class="gold">{{ period.year }} {{ period.yearly.stem }}{{ period.yearly.branch }}流年 · 虚岁 {{ period.nominal_age }}</text>
            <text v-else-if="period.decadal?.age_range" class="gold">{{ period.decadal.stem }}{{ period.decadal.branch }}大限 · 虚岁 {{ period.decadal.age_range.join(' 至 ') }}</text>
            <text v-else class="muted">所选年份未落入命盘所列大限。首限从虚岁 {{ diagram.decade_start_age }} 起，当前显示这一宫的本命资料。</text>
            <view class="actions ziwei-year-controls">
              <button class="btn" :disabled="loadingYear || period.year <= firstYear" @tap="changeYear(period.year - 1)">上一年</button>
              <view class="ziwei-year"><input v-model="chosenYear" class="field" type="number" maxlength="4" aria-label="农历年份" /><text>农历年</text></view>
              <button class="btn" :disabled="!yearValid || loadingYear" @tap="changeYear(yearInput)">查看</button>
              <button class="btn" :disabled="loadingYear || period.year >= 2099" @tap="changeYear(period.year + 1)">下一年</button>
              <button class="link" @tap="atInitialYear">返回排盘年份</button>
            </view>
            <text v-if="loadingYear" class="muted small" role="status">正在读取该年运限…</text>
            <text v-if="yearError" class="error" role="alert">{{ yearError }}</text>
            <text class="muted small">{{ period.year_start }} 至 {{ period.year_end }} · 年界取农历正月初一</text>
          </view>
          <view class="actions">
            <button v-if="reading" class="link" :disabled="saving || reading.saved" @tap="save">{{ reading.saved ? '已保存' : '保存紫微盘' }}</button>
          </view>
        </view>

        <view class="ziwei-result-layout">
          <view class="panel stack ziwei-panel ziwei-period-rail">
            <text class="gold">大限 · 虚岁</text>
            <ScrollRegion axis="x" class="ziwei-track" label="大限时间条">
              <view class="ziwei-track-items">
                <button v-for="item in decades" :key="item.index" class="chip" :class="{ selected: decadePalace?.index === item.index }"
                  :data-year="decadeYear(item)"
                  :aria-pressed="decadePalace?.index === item.index" :disabled="loadingYear || decadeYear(item) < firstYear || decadeYear(item) > 2099"
                  @tap="chooseDecade(item)">{{ item.decade[0] }}–{{ item.decade[1] }} · {{ ziweiPalaceName(item.name) }}</button>
              </view>
            </ScrollRegion>
            <text class="muted small">可按年份查看至 2099 年。</text>
            <view class="actions">
              <button class="link" @tap="layout = layout === 'matrix' ? 'list' : 'matrix'">{{ layout === 'matrix' ? '按列表查看' : '按宫格查看' }}</button>
              <button v-if="layout === 'matrix'" class="link ziwei-zoom" :aria-pressed="enlarged" @tap="enlarged = !enlarged">{{ enlarged ? '恢复宫格' : '放大宫格' }}</button>
            </view>
          </view>
          <scroll-view :scroll-x="enlarged && layout === 'matrix'" class="ziwei-board-scroll" aria-label="十二宫整盘">
            <view class="ziwei-board" :class="{ 'ziwei-list': layout === 'list', 'ziwei-expanded': enlarged && layout === 'matrix' }">
              <view class="ziwei-center">
                <text class="center-emblem" aria-hidden="true">斗</text>
                <text class="gold center-title content-title">{{ diagram.element }}</text>
                <text class="muted small">{{ diagram.lunar }}</text>
                <text class="muted small">{{ diagram.year_stem }}{{ diagram.year_branch }}年 · {{ timeLabel }}</text>
              </view>
              <button v-for="item in diagram.palaces" :key="item.index" class="ziwei-palace"
                :class="{ 'palace-current': palace.index === item.index, 'palace-key': item.soul || item.body, 'palace-layer': layer?.index === item.index }"
                :style="position(item.index)" :data-palace="item.index" :aria-pressed="palace.index === item.index" role="button" tabindex="0"
                @tap="tapPalace(item)" @keydown.enter.prevent="tapPalace(item)" @keydown.space.prevent="tapPalace(item)">
                <view class="palace-heading"><text>{{ ziweiPalaceName(displayedPalace(item)) }}</text><text class="palace-branch">{{ item.stem }}{{ item.branch }}</text></view>
                <text class="palace-stars">{{ item.major.map(star => star.name).join('、') || '无主星' }}</text>
                <text class="muted small palace-secondary">{{ layer?.stars[item.index]?.join('、') || item.minor.map(star => star.name).join('、') }}</text>
                <view class="palace-badges">
                  <text v-if="item.soul" class="palace-badge">命</text><text v-if="item.body" class="palace-badge">身</text>
                  <text v-for="mark in transformations.filter(star => star.palace === item.index)" :key="mark.key" class="palace-badge palace-transform">{{ mark.kind }}</text>
                </view>
              </button>
            </view>
          </scroll-view>
          <view class="panel reading-panel stack ziwei-panel ziwei-evidence">
            <text class="panel-head">{{ tabName }} · {{ ziweiPalaceName(currentPalaceName) }}解读</text>
            <ZiweiPalaceDetails :palace="palace" :chart="diagram" :period="period" :layer="layer"
              :marks="selectedTransformations" :scope="tabName" :expanded="details" @select="selection = $event" />
            <button class="link" :aria-expanded="details" @tap="details = !details">{{ details ? '收起本宫全文' : '展开本宫全文' }}</button>
            <view class="stack ziwei-facts">
              <text class="panel-head">盘面依据</text>
              <text>命宫 {{ diagram.palaces[diagram.soul_palace]?.branch }} · 身宫 {{ diagram.palaces[diagram.body_palace]?.branch }}</text>
              <text>命主 {{ diagram.soul_star }} · 身主 {{ diagram.body_star }}</text>
              <text>{{ diagram.element }} · 虚岁 {{ diagram.decade_start_age }} 起限 · {{ diagram.direction }}</text>
            </view>
            <text class="gold">{{ tabName }}四化</text>
            <text class="muted small">禄、权、科、忌分别标记化禄、化权、化科、化忌。</text>
            <view class="stack ziwei-facts">
              <text v-if="!transformations.length" class="muted small">当前层暂无四化。</text>
              <button v-for="mark in transformations" :key="mark.kind" class="link transformation-row" :disabled="mark.palace == null"
                @tap="mark.palace != null && tapPalace(diagram.palaces[mark.palace]!)">
                <text class="palace-badge palace-transform">{{ mark.kind }}</text>
                <text>{{ mark.star }}<text v-if="mark.palace != null"> · {{ ziweiPalaceName(displayedPalace(diagram.palaces[mark.palace]!)) }}</text></text>
              </button>
            </view>
            <button class="link" @tap="showRules = true">查看农历、子时与四化口径</button>
            <InterpretationPanel :document="guide" button-only label="核对所选年段与宫位" />
            <view v-if="reading" class="actions ziwei-source-actions">
              <NavLink v-if="reportTarget" class="btn" :to="reportTarget">返回报告预览</NavLink>
              <NavLink v-else class="btn" :to="destination('account', 'result', { id: reading.id })">查看完整紫微记录</NavLink>
              <NavLink v-if="!reportTarget" class="btn" :to="destination('ai', 'preview', { id: 'ziwei', source: reading.id, from: 'reading' })">紫微命盘报告</NavLink>
              <ResultQuestion :reading-id="reading.id" role-id="report" scope="这份紫微记录" />
            </view>
          </view>
        </view>
      </template>

      <view v-if="!sample && !initial && !loadingInput && !diagram" class="panel stack ziwei-panel ziwei-setup">
        <text class="panel-head">出生档案与排盘资料</text>
        <ProfileRequired v-if="!savedProfiles.length" :add="editProfile" />
        <view v-else class="ziwei-fields">
          <BirthProfilePicker :model-value="profile?.id || ''" :items="savedProfiles" @update:model-value="chooseProfile" />
          <SelectField v-if="profile" v-model="gender" label="排盘用男命／女命" :options="genderOptions" placeholder="请选择" />
        </view>
        <text v-if="!profile && savedProfiles.length" class="notice">原档案不可用，请选择当前账号的出生档案。</text>
        <view v-if="incomplete" class="notice stack">
          <text>{{ profile?.approximateTime ? '档案仅记约 ' + profile.approximateTime + '。' : '档案缺出生时刻。' }}补充到分钟或秒后可排十二宫。</text>
          <button class="btn" @tap="editProfile(profile?.id)">补充出生时刻</button>
        </view>
        <text v-if="profile" class="muted small">本次采用 {{ profile.name }} · 档案性别 {{ profile.gender || '未填写' }}。男命或女命用于确定本盘大限走向，档案保留原值。</text>
        <view class="actions">
          <button v-if="profile && !incomplete && gender" class="btn primary" :disabled="busy" @tap="calculate">{{ busy ? '正在排盘…' : diagram ? '按所选资料排盘' : '计算紫微命盘' }}</button>
          <button v-if="profile" class="link" @tap="openSettings">排盘设置</button>
        </view>
        <view v-if="!savedProfiles.length" class="actions ziwei-examples">
          <button v-for="example in sampleOptions" :key="example.value" class="btn" @tap="sampleChart(example.value)">例盘 · {{ example.label }}</button>
        </view>
      </view>
      <view v-else-if="sample" class="panel stack ziwei-panel ziwei-setup">
        <view class="ziwei-fields">
          <SelectField :model-value="sample" label="公开例盘" :options="sampleOptions" @update:model-value="sampleChart($event)" />
          <view class="actions"><button class="btn" @tap="savedProfiles.length ? chooseProfile(profile?.id || '') : editProfile()">使用我的档案</button></view>
        </view>
      </view>
    </template>
  </view>

  <DetailDialog v-if="settingsOpen" ref="settingsDialog" title="紫微排盘设置" return-label="返回所选宫位" start-expanded @close="closeSettings">
    <view class="stack ziwei-settings">
      <text>{{ profile?.name }} · 出生地当地钟表时间</text>
      <SelectField v-model="draft.boundary" label="早晚子时换日" :options="boundaries" />
      <SelectField v-model="draft.leap" label="农历闰月" :options="leapOptions" />
      <text class="muted small">换日决定安星所取日期，闰月决定安命身使用的月份。默认午夜换日，闰月从十六日起按次月安宫。</text>
      <text v-if="error" class="error" role="alert">{{ error }}</text>
      <view class="actions">
        <button class="btn" :disabled="busy" @tap="draft = { boundary: 'midnight', leap: 'split_after_15' }">恢复默认</button>
        <button class="btn" :disabled="busy" @tap="settingsDialog?.dismiss()">取消</button>
        <button class="btn primary" :disabled="busy" @tap="applySettings">应用</button>
      </view>
    </view>
  </DetailDialog>

  <DetailDialog v-if="openPalace && palace && diagram && period" :title="tabName + ' · ' + ziweiPalaceName(currentPalaceName)"
    category="紫微十二宫" return-label="返回所选宫位" @close="openPalace = false">
    <ZiweiPalaceDetails :palace="palace" :chart="diagram" :period="period" :layer="layer" :marks="selectedTransformations"
      :scope="tabName" :expanded="details" @select="selection = $event" />
  </DetailDialog>
  <DetailDialog v-if="showRules && diagram" title="紫微斗数排盘口径" category="规则与出处" return-label="返回紫微盘" @close="showRules = false">
    <view class="stack ziwei-rules">
      <text class="gold">{{ readingSource(diagram.rules.school) }}</text>
      <text>档案记录 · {{ diagram.input.calendar === 'lunar' ? '农历' + (diagram.input.input_leap ? '闰月 ' : ' ') : '公历 ' }}{{ diagram.input.input_date }}</text>
      <text>出生公历 {{ diagram.input.date }}，排盘取 {{ diagram.input.effective_date }}，对应农历{{ diagram.lunar }}<text v-if="diagram.lunar_parts?.isLeap">（闰月）</text>。</text>
      <text class="muted small">当地记录时刻 {{ diagram.input.local_clock.slice(0, 19).replace('T', ' ') }} · {{ timeZoneLabel(diagram.input.timezone) }}</text>
      <text>{{ diagram.input.time_precision === 'second' ? '档案时刻到秒' : diagram.input.time_precision === 'minute' ? '档案时刻到分钟' : '按已记录的当地时刻' }} · 紫微按时辰安星，年界为农历正月初一。</text>
      <text>{{ diagram.rules.day_boundary === 'late_zi' ? '23:00 起按次日早子时安星' : '午夜换日，晚子时仍属原日' }} · 记录为{{ timeLabel }}。</text>
      <text>{{ diagram.rules.leap_policy === 'split_after_15' ? '闰月十六日起按次月安命身宫' : '闰月沿用本月安宫' }}。本盘安命身使用农历 {{ diagram.palace_month }} 月。</text>
      <text>命宫纳音定五行局。按{{ diagram.input.gender === 'male' ? '男命' : '女命' }}{{ diagram.direction }}，以虚岁计大限，首限始于 {{ diagram.decade_start_age }} 岁。流年以{{ diagram.rules.year_start }}为界。</text>
      <text>生年四化取{{ diagram.year_stem }}干。大限和流年四化取各自天干，落宫用命盘上的对应星曜位置。</text>
      <text class="muted">命宫和身宫的排法可参看《紫微斗数全书》卷二〈安身命例〉。</text>
    </view>
  </DetailDialog>
</template>

<style scoped>
.ziwei-panel { border-color:#b6946b70; background:radial-gradient(ellipse at 12% 0,#5c3a537d,transparent 72%),#21162dda; box-shadow:inset 0 1px #e7bd8133,0 14px 36px #10091785; }
.ziwei-fields { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:13px; }
.ziwei-heading { padding:16px 20px; gap:9px; }
.ziwei-heading .panel-head { font:700 clamp(22px,3vw,32px)/1.2 var(--serif); }
.ziwei-summary { gap:5px; padding:9px 0; }
.ziwei-observation { line-height:1.5; }
.ziwei-period { border-top:1px solid #ad875c72; padding-top:9px; }
.ziwei-examples .btn { min-height: var(--control-height); }
.ziwei-track, .ziwei-board-scroll { width:100%; min-width:0; }
.ziwei-track-items { display:inline-flex; gap:6px; white-space:nowrap; padding:2px; }
.ziwei-track-items .chip { min-height: var(--control-height); margin:0; }
.ziwei-tabs .chip,.ziwei-track-items .ziwei-compact-palace { min-height: var(--control-height); }
.ziwei-board.ziwei-expanded { min-width:560px; }
.ziwei-zoom { display:none; }
.ziwei-result-layout { display:grid; grid-template-columns:minmax(0,1.75fr) minmax(238px,.7fr); grid-template-areas:"board rail" "board evidence"; grid-template-rows:auto 1fr; gap:14px; align-items:start; }
.ziwei-board-scroll { grid-area:board; min-width:0; }
.ziwei-period-rail { grid-area:rail; min-width:0; padding:13px; }
.ziwei-evidence { grid-area:evidence; }
@media (min-width: 1000px) { .ziwei-evidence { position:sticky; top:var(--shell-header-height, 0px); } }
.ziwei-board { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); grid-template-rows:repeat(4,minmax(88px,auto)); gap:6px; padding:8px; border-radius:13px; border:1px solid #c9a1647d; background:#1b1026a5; box-shadow:0 16px 38px #0e0818a3,inset 0 0 0 2px #e4ba7830; }
.ziwei-center { display:grid; justify-items:center; align-content:center; grid-row:2 / 4; grid-column:2 / 4; gap:3px; padding:8px; text-align:center; color:#e5c891; border:1px solid #98765561; border-radius:7px; background:radial-gradient(circle,#4c335d8c,#21152fbd); }
.center-emblem { display:grid; place-items:center; width:40px; height:40px; margin-bottom:4px; border:1px solid #caab727e; border-radius:50%; font:700 22px/1 var(--serif); }
.center-title { font:700 20px/1.2 var(--serif); }
.ziwei-palace { display:grid; align-content:start; row-gap:4px; width:100%; min-height:82px; margin:0; padding:7px; min-width:0; text-align:left; color:#f2e8f3; border:1px solid #9c7b606d; border-radius:6px; background:linear-gradient(142deg,#452c47e0,#261831e8); font-size:13px; line-height:1.35; }
.ziwei-palace.palace-key { border-color:#d4a878b7; }.ziwei-palace.palace-current { background:linear-gradient(140deg,#664559,#392637); border-color:#f4cf89; }.ziwei-palace.palace-layer { box-shadow:inset 0 0 0 1px #daabe5; }
.palace-heading { display:flex; justify-content:space-between; flex-wrap:wrap; gap:3px; font-weight:700; }.palace-branch { color:#e0b97d; font-size:11px; }
.palace-stars,.palace-secondary { overflow-wrap:anywhere; }.palace-badges { display:flex; flex-wrap:wrap; gap:3px; }
.palace-badge { display:inline-grid; place-items:center; min-width:19px; height:18px; padding:0 3px; font-size:10px; line-height:1; color:#ffe3a8; background:#522f3f; border:1px solid #cda47285; border-radius:3px; }
.palace-transform { color:#fff0bb; background:#79543c75; }
.ziwei-facts { gap:7px; font-size:14px; }.transformation-row { margin:0; display:flex; gap:7px; align-items:center; justify-content:start; min-height: var(--control-height); color:#f5dbab; }
.ziwei-list { grid-template-columns:repeat(2,minmax(0,1fr)); grid-template-rows:none; }
.ziwei-list .ziwei-center { grid-row:auto; grid-column:1 / -1; min-height:110px; }
.ziwei-year { display:flex; align-items:center; gap:5px; color:#cdbed6; font-size:12px; }.ziwei-year .field { width:70px; padding:7px; }
@media (max-width: 999px) {
  .ziwei-zoom { display:inline-flex; }
}
@media (min-width: 768px) and (max-width: 899px) {
  .ziwei-result-layout { grid-template-columns:minmax(0,1fr); grid-template-areas:"rail" "board" "evidence"; grid-template-rows:auto; }
}
@media (max-width: 767px) {
  .ziwei-heading { padding:12px; }
  .ziwei-result-layout { grid-template-columns:minmax(0,1fr); grid-template-areas:"rail" "board" "evidence"; grid-template-rows:auto; }
  .ziwei-fields { gap:10px; }
  .ziwei-board { gap:4px; padding:5px; grid-template-rows:repeat(4,minmax(73px,auto)); }
  .ziwei-palace { padding:5px 4px; min-height:72px; font-size:11px; }
  .palace-branch,.palace-secondary { font-size:10px; }.center-title { font-size:16px; }
  .ziwei-list { grid-template-rows:none; }
}
</style>
