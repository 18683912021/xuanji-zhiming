<script setup lang="ts">
import { beijingStamp, timeZoneLabel } from '../../shared/beijingTime'
import ResultQuestion from '../../features/ai/ResultQuestion.vue'
import InterpretationPanel from '../../features/divination/InterpretationPanel.vue'
import { chartGuide } from '../../features/charts/chartInterpretation'
import { computed, nextTick, onMounted, onScopeDispose, ref, shallowRef, watch } from 'vue'
import DateField from '../../components/DateField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { holdLoginDraft } from '../../features/account/authFlow'
import { clockOccurrences, BEIJING_TIME_ZONE } from '../../features/account/birth'
import { aspectGlyphs, astroGlyphs, degreeText, type NatalBasis, type TransitAspect, type TransitEvent, type TransitResult } from '../../features/charts/astro'
import { aspectReading, planetSubjects } from './astroKnowledge'
import { fetchReading, loadReadingSummaries, performReading, updateReading, type Reading } from '../../features/divination/records'
import { api, apiMessage, identity, live, requestId, requireVisitor, restoreIdentity } from '../../shared/api'
import { destination, go, type Query } from '../../shared/navigation'
import { supportedCalendarDate } from '../../features/calendar/calendar'
import { astronomicalEventDate, dateInZone, fetchCalendarDetail, validZone, zoneOptions, type CalendarDetail } from '../../features/calendar/astronomy'
import { offsetDate } from '../../shared/storage'
import AstroTermNotes from './AstroTermNotes.vue'
import AstroWheel from './AstroWheel.vue'

const props = defineProps<{ query: Query; mode: 'sky' | 'transit'; basis?: NatalBasis; profileName?: string }>()
const emit = defineEmits<{ natal: [] }>()
type Input = { source_transit_id?: string; natal_id?: string; natal_input?: object; sample_natal?: boolean; zodiac?: string;
  instant?: string; local?: string; timezone: string; fold?: number; days: number; orb?: number }
type View = 'active' | 'upcoming' | 'positions'
const isPersonal = props.mode === 'transit'
const natalId = ref(isPersonal ? props.query.natal || '' : '')
const archiveBasis = ref('')
const timezone = ref(validZone(props.query.timezone) ? props.query.timezone : BEIJING_TIME_ZONE)
const availableZones = computed(() => zoneOptions.some(option => option.value === timezone.value)
  ? zoneOptions : [...zoneOptions, { value: timezone.value, label: timezone.value }])
const linkedEvent = props.query.event || props.query.eventId
const requestedDay = (isPersonal ? undefined : astronomicalEventDate(linkedEvent, timezone.value)) || props.query.date
const presetDate = supportedCalendarDate(requestedDay) ? requestedDay : undefined
const date = ref(presetDate || dateInZone(timezone.value))
const time = ref(/^([01]\d|2[0-3]):[0-5]\d$/.test(props.query.time || '') ? props.query.time! : '12:00')
const zodiac = ref('tropical')
const zoom = ref(false)
const natalSource = ref(false)
const fold = ref('')
const requestedOrb = Number(props.query.transitOrb)
const orb = ref(requestedOrb >= 0.25 && requestedOrb <= 6 ? String(requestedOrb) : '3')
const futureDays = ref('3')
const view = ref<View>('active')
const options = ref<{ value: string; label: string }[]>([])
const chart = shallowRef<TransitResult>()
const submitted = shallowRef<Input>()
const saved = shallowRef<Reading>()
const pending = ref(false)
const saving = ref(false)
const error = ref('')
const settings = ref(false)
const chartShown = ref(false)
const activeSelection = ref<TransitAspect | TransitEvent>()
const movingSelection = ref<{ id: string; moving: boolean }>()
const wheelSelection = ref<{ id: string; moving: boolean }>()
const mark = shallowRef<{ first: string; second: string; angle: number; transit: boolean }>()
const calendar = shallowRef<CalendarDetail>()
const calendarError = ref('')
const calendarRetry = ref(0)
let generation = 0
onScopeDispose(() => { generation++ })
let last: { signature: string; key: string } | undefined

const phaseLabels = { applying: '入相', exact: '精确', separating: '出相', stationary: '接近停滞' }
const active = computed(() => chart.value?.active || [])
const selectedDay = computed(() => chart.value?.local.slice(0, 10))
const skyZone = computed(() => chart.value && !chart.value.natal ? chart.value.timezone : undefined)
const skyLead = computed(() => {
  const events = calendar.value?.events || []
  return events.find(item => item.id === linkedEvent)
    || events.find(item => item.kind === 'term' || item.kind === 'phase') || events[0]
})
const transitLead = computed(() => active.value.find(item => chart.value?.utc && props.query.instant
  && Date.parse(chart.value.utc) === Date.parse(props.query.instant)
  && item.first === props.query.transitFirst && item.second === props.query.transitSecond
  && item.angle === Number(props.query.transitAngle)) || active.value[0])
const incoming = computed(() => chart.value?.upcoming || [])
const samplePlanets = computed(() => chart.value?.natal?.planets || chart.value?.moving || [])
const names = computed(() => Object.fromEntries((chart.value?.moving || []).map(item => [item.id, item.name])))
const baseNames = computed(() => Object.fromEntries((chart.value?.natal?.planets || []).map(item => [item.id, item.name])))
watch([selectedDay, skyZone, calendarRetry], ([day, zone], _previous, onCleanup) => {
  calendar.value = undefined
  calendarError.value = ''
  if (!day || !zone || !live) return
  let current = true
  onCleanup(() => { current = false })
  void fetchCalendarDetail(day, zone).then(data => { if (current) calendar.value = data })
    .catch(cause => { if (current) calendarError.value = apiMessage(cause) })
}, { immediate: true })
const selectedPlanet = computed(() => {
  const choice = movingSelection.value
  if (!choice) return
  return (choice.moving || !chart.value?.natal ? chart.value?.moving : chart.value.natal.planets)?.find(item => item.id === choice.id)
})
const usableBasis = computed(() => props.basis?.chart.mode !== 'date' && !!props.basis?.chart.utc)
const canCalculate = computed(() => !isPersonal || !!natalId.value || !!archiveBasis.value || usableBasis.value)
const natalChoices = computed(() => [{
  value: '', label: props.basis?.label ? '当前本命 · ' + props.basis.label : '使用当前工作区本命盘',
}, ...options.value])
const sourceKey = computed(() => isPersonal ? natalId.value || archiveBasis.value || JSON.stringify([
  props.basis?.input, props.basis?.sample, props.basis?.input ? undefined : props.basis?.id,
]) : '')
const lastSource = ref('')
const chartSourceLabel = ref('')
const appliedFold = ref('')
const zodiacOptions = [{ value: 'tropical', label: '回归黄道' }, { value: 'sidereal', label: '恒星黄道 · 拉希里岁差' }]
const nextOptions = [{ value: '1', label: '接下来 24 小时' }, { value: '3', label: '接下来 3 天' }, { value: '7', label: '接下来 7 天' }]
const settingsChanged = computed(() => {
  const item = chart.value
  return !!item && (
    date.value !== item.local.slice(0, 10) || time.value !== item.local.slice(11, 16)
    || timezone.value.trim() !== item.timezone || sourceKey.value !== lastSource.value || Number(orb.value) !== item.orb
    || fold.value !== appliedFold.value || (!isPersonal && item.zodiac !== zodiac.value)
  )
})

function setMoment(result: TransitResult) {
  date.value = result.local.slice(0, 10)
  time.value = result.local.slice(11, 16)
  timezone.value = result.timezone
  orb.value = String(result.orb)
  zodiac.value = result.zodiac
}

function displayedTime(value: string) {
  try {
    const parts = new Intl.DateTimeFormat('en-CA', { timeZone: chart.value?.timezone, hourCycle: 'h23',
      year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' }).formatToParts(new Date(value))
    const get = (name: string) => parts.find(item => item.type === name)?.value
    return [get('year'), get('month'), get('day')].join('-') + ' ' + [get('hour'), get('minute'), get('second')].join(':')
  } catch { return value.slice(0, 19).replace('T', ' ') + ' UTC' }
}

function windowLabel(item: TransitAspect) {
  const window = item.window
  if (!window) return '此快照保留观测时刻的角距。'
  return (window.start ? displayedTime(window.start) : '至少自 ' + displayedTime(window.checked_from)) + ' 至 '
    + (window.end ? displayedTime(window.end) : displayedTime(window.checked_until) + ' 仍在容许度内')
}

function selectPlanet(id: string, moving: boolean) {
  wheelSelection.value = { id, moving }
  movingSelection.value = wheelSelection.value
}

function accept(result: TransitResult, input?: Input) {
  chart.value = result
  submitted.value = input
  saved.value = undefined
  setMoment(result)
}

async function calculate(instant?: string, days = 0, keepMark = false) {
  if (!live || !canCalculate.value) return
  const limit = Number(orb.value)
  if (isPersonal && (!orb.value.trim() || !Number.isFinite(limit) || limit < 0.25 || limit > 6)) {
    error.value = '相位容许度须在 0.25° 至 6° 之间。'
    return
  }
  const revision = ++generation
  pending.value = true
  error.value = ''
  if (!keepMark) mark.value = undefined
  wheelSelection.value = undefined
  const basis = isPersonal && !natalId.value && !archiveBasis.value ? props.basis : undefined
  const id = natalId.value || basis?.id
  const source = sourceKey.value
  const selectedLabel = id && !basis ? options.value.find(item => item.value === id)?.label : basis?.label
  const submittedFold = fold.value
  const value: Input = {
    source_transit_id: archiveBasis.value || undefined,
    natal_id: id || undefined,
    natal_input: id || basis?.sample ? undefined : basis?.input,
    sample_natal: !id && basis?.sample ? true : undefined,
    zodiac: !isPersonal && zodiac.value !== 'tropical' ? zodiac.value : undefined,
    instant: instant || undefined,
    local: instant ? undefined : date.value + 'T' + time.value + ':00',
    timezone: timezone.value.trim(),
    fold: fold.value === '' || instant ? undefined : Number(fold.value),
    days, orb: limit,
  }
  try {
    const owner = await requireVisitor()
    if (revision !== generation) return
    const result = await api<TransitResult>('/readings/astro-transit/preview', { method: 'POST', body: value })
    if (revision !== generation || identity.value?.id !== owner.id || sourceKey.value !== source) return
    accept(result, value)
    lastSource.value = source
    chartSourceLabel.value = selectedLabel || result.natal?.place || result.natal?.local_date || '本命盘快照'
    appliedFold.value = instant ? '' : submittedFold
    fold.value = appliedFold.value
  } catch (cause) { if (revision === generation) error.value = apiMessage(cause) }
  finally { if (revision === generation) pending.value = false }
}

async function optionsLoad() {
  await restoreIdentity()
  if (!identity.value) return
  const owner = identity.value.id
  const items = await loadReadingSummaries({ kind: 'astro', limit: 12 })
  const details = await Promise.allSettled(items.items.map(item => fetchReading(item.id)))
  if (identity.value?.id !== owner) return
  const valid = details.flatMap(item => item.status === 'fulfilled' && item.value?.natal?.utc ? [item.value] : [])
  options.value = valid.map(item => ({ value: item.id, label: [
    item.natal?.place || '本命盘', item.natal?.local_date || item.date,
  ].join(' · ') }))

}

watch(() => identity.value?.id, (next, before) => {
  if (!before || next === before) return
  generation++
  pending.value = false
  natalId.value = ''
  archiveBasis.value = ''
  options.value = []
  chart.value = undefined
  submitted.value = undefined
  saved.value = undefined
  mark.value = undefined
  activeSelection.value = undefined
  movingSelection.value = undefined
  wheelSelection.value = undefined
  if (isPersonal) void optionsLoad().catch(cause => { error.value = apiMessage(cause) })
})
let initialized = false
function initialCalculate() {
  if (initialized || !canCalculate.value) return
  initialized = true
  void calculate(props.query.instant || (presetDate ? undefined : new Date().toISOString()))
}

onMounted(async () => {
  if (!live) return
  if (isPersonal) await optionsLoad().catch(cause => { error.value = apiMessage(cause) })
  if (isPersonal && props.query.view === 'transit' && props.query.snapshot) {
    initialized = true
    try {
      const item = await fetchReading(props.query.snapshot)
      if (!item?.transit) { error.value = '找不到这份行运快照。'; return }
      natalId.value = item.transit.natal_id || ''
      archiveBasis.value = !natalId.value && item.transit.natal ? item.id : ''
      accept(item.transit)
      lastSource.value = sourceKey.value
      chartSourceLabel.value = item.transit.natal?.place || item.transit.natal?.local_date || '本命盘快照'
      saved.value = item
    } catch (cause) { error.value = apiMessage(cause) }
    return
  }
  initialCalculate()
})
watch(usableBasis, () => {
  if (!(props.query.view === 'transit' && props.query.snapshot)) initialCalculate()
})

function selectNatal(value: string) {
  archiveBasis.value = ''
  natalId.value = value
  view.value = value ? 'active' : 'positions'
  const instant = chart.value?.utc || (presetDate ? undefined : new Date().toISOString())
  void calculate(instant)
}

function step(days: number) {
  const next = offsetDate(chart.value?.local.slice(0, 10) || date.value, days)
  if (!supportedCalendarDate(next)) { error.value = '行运查询范围为 1901 至 2099 年。'; return }
  date.value = next
  fold.value = ''
  void calculate(undefined, view.value === 'upcoming' ? Number(futureDays.value) : 0)
}

function selectView(next: View) {
  view.value = next
  if (next === 'upcoming' && !settingsChanged.value && chart.value?.days !== Number(futureDays.value))
    void calculate(chart.value?.utc, Number(futureDays.value))
}

function inspect(item: TransitAspect | TransitEvent) {
  activeSelection.value = item
  mark.value = { first: item.first, second: item.second, angle: item.angle, transit: true }
}

async function focusChart() {
  activeSelection.value = undefined
  chartShown.value = true
  await nextTick()
  uni.pageScrollTo({ selector: '#transit-wheel', duration: 0 })
}

function atEvent() {
  const item = activeSelection.value
  if (!item || !('exact_at' in item) || settingsChanged.value) return
  void focusChart()
  void calculate(item.exact_at, 0, true)
  view.value = 'active'
}

async function save() {
  if (saving.value || pending.value || (!submitted.value && !saved.value) || saved.value?.saved) return
  saving.value = true
  error.value = ''
  try {
    let item = saved.value
    if (!item && submitted.value) {
      const signature = JSON.stringify(submitted.value)
      if (last?.signature !== signature) last = { signature, key: requestId() }
      item = await performReading('astro-transit', submitted.value, last.key)
      saved.value = item
    }
    if (!item) return
    if (identity.value?.is_guest) {
      const resume = holdLoginDraft({ kind: 'save-reading' })
      return void go(destination('login', undefined, { nextView: 'result', id: item.id, resume }))
    }
    if (await updateReading(item.id, { saved: true })) saved.value = { ...item, saved: true }
  } catch (cause) { error.value = apiMessage(cause) }
  finally { saving.value = false }
}
const guide = computed(() => {
  const c = chart.value
  if (!c) return
  const upcoming = view.value === 'upcoming' && c.upcoming.length > 0
  const list = upcoming ? c.upcoming : c.active
  const event = Math.max(0,list.findIndex(item=>item===activeSelection.value))
  return chartGuide(upcoming ? 'transit-upcoming' : c.active.length ? 'transit-active' : c.natal ? 'transit-empty' : 'transit-sky', c,
    { id:saved.value?.id, scope:c.local.slice(0,16)+' · '+c.timezone,indices:{event} })
})
</script>

<template>
  <view class="stack">
    <view v-if="!live" class="panel transit-panel">连接星历服务后即可查看实时天象和行运。</view>
    <template v-else>
      <view class="panel transit-panel transit-clock">
        <view class="stack">
          <text class="panel-head">{{ chart ? chart.natal ? '本命盘行运' : '实时天象' : isPersonal ? '本命盘行运' : '实时天象' }}</text>
          <text v-if="chart?.natal" class="muted">对照本命 · {{ chartSourceLabel }} · {{ chart.natal.local_date }} {{ timeZoneLabel(chart.natal.timezone) }}</text>
          <text v-if="chart" class="gold">{{ isPersonal ? '目标时刻' : '观测时间' }} {{ chart.local.slice(0, 16).replace('T', ' ') }} · {{ timeZoneLabel(chart.timezone) }}</text>
        </view>
        <view class="actions">
          <button class="btn" :disabled="pending || !chart" @tap="step(-1)">上一日</button>
          <button class="btn" :disabled="pending || !chart" @tap="step(1)">下一日</button>
          <button class="btn" :disabled="pending || !canCalculate" @tap="calculate(new Date().toISOString())">回到现在</button>
          <button class="link" @tap="settings = !settings">{{ settings ? '收起时间与参数' : '选择时间与参数' }}</button>
        </view>
      </view>
      <view v-if="chart && !chart.natal" class="panel stack transit-panel transit-lead">
        <template v-if="skyLead">
          <text class="panel-head">{{ skyLead.name }}</text>
          <text class="gold">{{ skyLead.local.slice(0, 19).replace('T', ' ') }} · {{ timeZoneLabel(chart.timezone) }}</text>
          <NavLink class="link" :to="destination('today', 'star', { date: selectedDay, timezone: chart.timezone, event: skyLead.id })">查看当天事件与星历来源</NavLink>
        </template>
        <template v-else-if="calendar">
          <text class="panel-head">{{ calendar.moon_phase.name }}</text>
          <text class="muted">{{ selectedDay }} 当地正午取样 · 当天未查到精确天象事件。</text>
          <NavLink class="link" :to="destination('today', 'star', { date: selectedDay, timezone: chart.timezone })">查看当天月相</NavLink>
        </template>
        <view v-else-if="calendarError" class="actions"><text role="alert">{{ calendarError }}</text><button class="link" @tap="calendarRetry++">重试当天事件</button></view>
        <text v-else class="muted" role="status">正在查找所选日期的天象…</text>
      </view>
      <view v-else-if="chart?.natal" class="panel stack transit-panel transit-lead">
        <template v-if="transitLead">
          <text class="panel-head">行运{{ names[transitLead.first] }} — 本命{{ baseNames[transitLead.second] }}</text>
          <text class="gold">{{ transitLead.name }} · 实测角距 {{ transitLead.separation?.toFixed(4) }}° · {{ phaseLabels[transitLead.phase] }}</text>
          <text>{{ aspectReading(transitLead.angle) }}</text>
          <text class="muted small">{{ windowLabel(transitLead) }}<text v-if="transitLead.window"> · {{ timeZoneLabel(chart.timezone) }}</text></text>
          <button class="link" @tap="inspect(transitLead)">展开这条行运的依据</button>
        </template>
        <text v-else class="muted">所选时刻在 {{ chart.orb }}° 容许度内没有主要行运相位。</text>
      </view>
      <view v-if="settings || (!chart && !pending)" class="panel stack transit-panel">
        <SelectField v-if="isPersonal && natalChoices.length > 1" :model-value="natalId" label="对照本命盘" :options="natalChoices" @update:model-value="selectNatal" />
        <text v-if="isPersonal && !canCalculate" class="muted">{{ basis?.chart.mode === 'date' ? '当前本命为日期盘。补齐出生时刻后可计算精确行运。' : profileName ? profileName + '的本命盘尚未就绪。' : '请选择档案或使用公开例盘，再查看本命行运。' }}</text>
        <button v-if="isPersonal && !canCalculate" class="link" @tap="emit('natal')">打开本命</button>
        <SelectField v-if="!isPersonal" v-model="zodiac" label="黄道制" :options="zodiacOptions" />
        <view class="cols-2">
          <DateField :model-value="date" label="当地日期" start="1901-01-01" end="2099-12-31" @update:model-value="date = $event; fold = ''" />
          <DateField :model-value="time" label="当地时间" mode="time" @update:model-value="time = $event; fold = ''" />
        </view>
        <view class="cols-2">
          <SelectField :model-value="timezone" label="观测时区" :options="availableZones" @update:model-value="timezone = $event; fold = ''" />
          <SelectField v-if="timezone !== BEIJING_TIME_ZONE && timezone !== 'UTC'" v-model="fold" label="当地时刻出现两次时" :options="clockOccurrences" />
          <view v-if="isPersonal"><text class="field-label">相位容许度（°）</text><input v-model="orb" aria-label="相位容许度" class="field" type="digit" /></view>
        </view>
        <view class="actions">
          <button class="btn primary" :disabled="pending || !canCalculate" @tap="calculate()">按当地时刻计算</button>
          <button v-if="chart && timezone.trim() !== chart.timezone" class="btn" :disabled="pending" @tap="calculate(chart.utc, chart.days)">按新时区显示同一瞬间</button>
        </view>
      </view>
      <text v-if="error" role="alert" class="notice error">{{ error }}</text>
      <text v-if="pending" role="status" class="notice">正在计算星体位置与相位…</text>
      <template v-if="chart">
        <InterpretationPanel :document="guide" label="与这段时间有什么关系" />
        <text v-if="settingsChanged" class="notice">待重算 · 当前展示上一次计算结果。</text>
        <view class="transit-layout" :class="{ 'wheel-first': chartShown }">
          <view id="transit-wheel" class="panel stack transit-panel transit-visual">
            <text class="panel-head">{{ chart.natal ? '本命与行运双盘' : '地心黄道天象图' }}</text>
            <text v-if="chart.natal" class="muted small">暖金 · 本命星体　浅紫 · 行运星体</text>
            <AstroWheel :planets="samplePlanets" :ascendant="chart.natal?.ascendant" :cusps="chart.natal?.cusps"
              :transit="chart.natal ? chart.moving : undefined" :midheaven="chart.natal?.midheaven" :highlight="mark" :selection="wheelSelection" @planet="selectPlanet" />
            <view class="actions">
              <button v-if="submitted || saved" class="btn" :disabled="saving || pending || saved?.saved" @tap="save">{{ saved?.saved ? '已保存' : '保存快照' }}</button>
              <ResultQuestion v-if="saved" :reading-id="saved.id" role-id="astrologer" scope="本次保存的个人行运" />
              <button v-if="chart.natal && !chart.natal_id && basis && lastSource === sourceKey" class="link" @tap="emit('natal')">查看源本命盘</button>
              <NavLink v-else-if="chart.natal_id" class="link" :to="destination('charts', 'astro', { snapshot: chart.natal_id })">查看源本命盘</NavLink>
              <button v-else-if="chart.natal" class="link" @tap="natalSource = true">查看源本命盘</button>
              <button class="link" @tap="zoom = true">放大盘面</button>
              <NavLink class="link" :to="destination('today', 'calendar', { date: chart.local.slice(0, 10), timezone: chart.timezone })">在星象日历查看这一天</NavLink>
            </view>
          </view>
          <view class="panel stack transit-panel">
            <view class="chips">
              <button v-if="chart.natal" class="chip" :class="{ selected: view === 'active' }" @tap="selectView('active')">当前有效</button>
              <button v-if="chart.natal" class="chip" :class="{ selected: view === 'upcoming' }" @tap="selectView('upcoming')">查看接下来</button>
              <button class="chip" :class="{ selected: view === 'positions' || !chart.natal }" @tap="selectView('positions')">星体位置</button>
              <button class="chip" @tap="focusChart">定位盘面</button>
            </view>
            <view v-if="view === 'positions' || !chart.natal" class="stack transit-list" aria-label="实时星体位置">
              <button v-for="body in chart.moving" :key="body.id" class="row-link transit-row" :class="{ selected: wheelSelection?.id === body.id && (wheelSelection.moving || !chart.natal) }"
                @tap="selectPlanet(body.id, !!chart.natal)">
                <text>{{ astroGlyphs[body.id] }} {{ body.name }}</text><text class="gold small">{{ degreeText(body.longitude ?? 0, 3) }} · {{ body.retrograde ? '逆行' : '顺行' }}</text>
              </button>
            </view>
            <view v-else-if="view === 'active'" class="stack transit-list" aria-label="当前行运相位">
              <text v-if="!active.length" class="muted">这个时刻的容许度 {{ chart.orb }}° 内没有主要行运相位，可选择其他时刻或查看接下来。</text>
              <button v-for="item in active" :key="item.id" class="row-link transit-row" @tap="inspect(item)">
                <text>{{ names[item.first] }} {{ aspectGlyphs[item.angle] }} {{ baseNames[item.second] }}</text>
                <text class="gold small">{{ phaseLabels[item.phase] }} · {{ item.orb.toFixed(2) }}°</text>
              </button>
            </view>
            <view v-else class="stack transit-list" aria-label="接下来精确相位">
              <SelectField v-model="futureDays" label="搜索时段" :options="nextOptions" @update:model-value="calculate(chart.utc, Number($event))" />
              <text v-if="chart.days" class="muted small">搜索至 {{ chart.window_end.slice(0, 16).replace('T', ' ') }} · {{ timeZoneLabel(chart.timezone) }}</text>
              <text v-if="!pending && !incoming.length" class="muted">所选时段内没有找到精确相位。</text>
              <button v-for="item in incoming" :key="[item.first,item.second,item.angle,item.exact_at].join(':')" class="row-link transit-row" @tap="inspect(item)">
                <view class="stack transit-timeline"><text>{{ item.transit_name }} {{ aspectGlyphs[item.angle] }} {{ item.natal_name }}</text><text class="gold small">{{ displayedTime(item.exact_at) }}</text></view>
              </button>
            </view>
          </view>
        </view>
      </template>
    </template>
  </view>

  <DetailDialog v-if="zoom && chart" title="放大盘面" :category="isPersonal ? '行运' : '实时天象'" return-label="返回盘面" @close="zoom = false">
    <AstroWheel :planets="samplePlanets" :ascendant="chart.natal?.ascendant" :cusps="chart.natal?.cusps"
      :transit="chart.natal ? chart.moving : undefined" :midheaven="chart.natal?.midheaven" :highlight="mark" :selection="wheelSelection"
      @planet="(id, moving) => { zoom = false; selectPlanet(id, moving) }" />
  </DetailDialog>

  <DetailDialog v-if="natalSource && chart?.natal" title="源本命盘" category="行运所用的本命快照" return-label="返回行运"
    @close="natalSource = false">
    <view class="stack">
      <text class="gold">{{ chartSourceLabel }} · {{ chart.natal.local_date }} · {{ timeZoneLabel(chart.natal.timezone) }}</text>
      <text class="muted small">出生时刻（北京时间） · {{ beijingStamp(chart.natal.utc, true, true) }}</text>
      <view v-for="body in chart.natal.planets" :key="body.id" class="row">
        <text>{{ body.name }}</text><text v-if="body.longitude != null">{{ degreeText(body.longitude, 6) }}<text v-if="body.house"> · 第 {{ body.house }} 宫</text></text>
      </view>
    </view>
  </DetailDialog>

  <DetailDialog v-if="activeSelection && chart" :title="names[activeSelection.first] + '与本命' + baseNames[activeSelection.second] + ' · ' + activeSelection.name"
    category="行运相位证据" return-label="返回相位列表" @close="activeSelection = undefined">
    <view class="stack">
      <text class="gold">标准 {{ activeSelection.angle }}° · 实测 {{ activeSelection.separation?.toFixed(4) }}°</text>
      <text>偏差 {{ activeSelection.orb.toFixed(6) }}° · 容许度 {{ chart.orb }}°</text>
      <text v-if="'phase' in activeSelection">{{ phaseLabels[activeSelection.phase] }}</text>
      <text v-else>精确时刻 {{ displayedTime(activeSelection.exact_at) }} · {{ timeZoneLabel(chart.timezone) }}<text v-if="activeSelection.retrograde"> · 行运体逆行</text></text>
      <text v-if="'phase' in activeSelection">{{ windowLabel(activeSelection) }}<text v-if="activeSelection.window"> · {{ timeZoneLabel(chart.timezone) }}</text></text>
      <text class="muted small">依据为两颗星体的黄经最短角距。相位状态比较该时刻前后的角度偏差。</text>
      <text>{{ aspectReading(activeSelection.angle) }}</text>
      <AstroTermNotes :terms="[activeSelection.first, activeSelection.first === activeSelection.second ? undefined : activeSelection.second, 'aspect:' + activeSelection.angle]" />
      <button v-if="'exact_at' in activeSelection" class="btn primary" :disabled="settingsChanged" @tap="atEvent">查看这一刻的盘面</button>
      <button v-else class="btn" @tap="focusChart">定位盘面</button>
      <NavLink class="link" :to="destination('today', 'calendar', { date: 'exact_at' in activeSelection ? displayedTime(activeSelection.exact_at).slice(0, 10) : chart.local.slice(0, 10), timezone: chart.timezone })">查看对应日期的历法</NavLink>
    </view>
  </DetailDialog>

  <DetailDialog v-if="selectedPlanet" :title="selectedPlanet.name + '的位置'" category="星历证据" return-label="返回盘面" @close="movingSelection = undefined">
    <view class="stack">
      <text class="gold">地心黄经 {{ selectedPlanet.longitude != null ? degreeText(selectedPlanet.longitude, 4) : '—' }}</text>
      <text>{{ selectedPlanet.retrograde ? '逆行' : '顺行' }}<text v-if="selectedPlanet.speed != null"> · {{ selectedPlanet.speed.toFixed(6) }}° / 日</text></text>
      <text v-if="planetSubjects[selectedPlanet.id]">可观察{{ planetSubjects[selectedPlanet.id] }}。</text>
      <AstroTermNotes :terms="[selectedPlanet.id, chart?.zodiac]" />
    </view>
  </DetailDialog>
</template>

<style scoped>
.transit-clock { display:flex; justify-content:space-between; align-items:center; gap:14px; flex-wrap:wrap; }
.transit-panel { border-color:#c8a36e71; background:radial-gradient(ellipse at 15% 0%, #57395186, transparent 65%), #22162de3; box-shadow:inset 0 1px #f5d8a425, 0 16px 40px #12091c82; }
.transit-layout { display:grid; grid-template-columns:minmax(0,1.35fr) minmax(0,1fr); align-items:start; gap:16px; }
.transit-list { display:flex; flex-direction:column; min-width:0; max-height:63vh; overflow:auto; gap:7px; }
.transit-row { display:flex; flex:0 0 auto; align-items:center; justify-content:space-between; width:100%; min-height:44px; padding:9px 11px; margin:0; text-align:left; gap:10px; line-height:1.5; font-size:14px; color:#f0eaf6; background:#271a33; border:1px solid #9b748438; border-radius:8px; }
.transit-row:hover, .transit-row.selected { background:#3c2946; border-color:#c7a16983; }
.transit-lead .link { justify-self:start; }
.transit-row .gold { white-space:nowrap; }
.transit-timeline { gap:5px; }
@media (max-width: 899px) {
  .transit-layout { grid-template-columns:minmax(0,1fr); }
  .transit-visual { order:1; }
  .wheel-first .transit-visual { order:-1; }
  .transit-list { max-height:none; }
}
@media (max-width: 899px), (max-height: 580px) { .transit-list { max-height:none; overflow:visible; } }
</style>
