<script setup lang="ts">
import { timeZoneLabel } from '../../shared/beijingTime'
import { computed, ref, watch } from 'vue'
import { onLoad, onPageScroll, onShow } from '@dcloudio/uni-app'
import AppShell from '../../components/AppShell.vue'
import AppSwitch from '../../components/AppSwitch.vue'
import NavLink from '../../components/NavLink.vue'
import DateField from '../../components/DateField.vue'
import SelectField from '../../components/SelectField.vue'
import DataTable from '../../components/DataTable.vue'
import SectionHeading from '../../components/SectionHeading.vue'
import ChartWheel from './ChartWheel.vue'
import SceneImage from '../../components/SceneImage.vue'
import WesternWorkspace from './WesternWorkspace.vue'
import MansionWorkspace from './MansionWorkspace.vue'
import AdvancedWorkspace from './AdvancedWorkspace.vue'
import ZiweiWorkspace from './ZiweiWorkspace.vue'
import SynastryWorkspace from './SynastryWorkspace.vue'
import AstroTermNotes from './AstroTermNotes.vue'
import { natalAtlas } from './astroKnowledge'
import { apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { birthInput } from '../../features/account/birth'
import { astroDisplay, baziProfileLongitude, birthCities, parseLongitude } from '../../features/charts/astro'
import { refreshBirthProfiles, savedProfiles, type BirthProfile } from '../../features/account/state'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import ProfileRequired from '../../features/account/ProfileRequired.vue'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import { collectionDestination } from '../../features/catalog/tools'
import { concernReturn, findConcern } from '../../features/catalog/concerns'
import { natalDestination } from '../../features/charts/natal'
import { recordHomeStage } from '../../features/catalog/contentOps'
import { reportReturn } from '../../features/ai/reportThemes'
import { baziBoundaryChoices, baziClockConvention, baziGender, baziStemRelation, calculateBazi, pillarKeys } from '../../features/charts/bazi'
import { advancedRouteQuery } from '../../features/charts/advancedAstro'
import BaziBackdrop from './BaziBackdrop.vue'
import StudyLayerPicker from './StudyLayerPicker.vue'
import { flowLayers, type FlowLayer } from '../../features/charts/study'
import BaziStudyWorkspace from './BaziStudyWorkspace.vue'
import BaziWorkspace from './BaziWorkspace.vue'
import BaziPairWorkspace from './BaziPairWorkspace.vue'
import {
  astroTypes,
  baseSettings,
  chartFixture,
  cycleTypes,
  fixtureSeed,
} from '../../features/charts/fixtures'
import { createReading, fetchReading, loadReadingSummaries, performReading, readings, removeReading, type Reading, type ReadingSection } from '../../features/divination/records'
import { back, chartTabTarget, chartTypes, confirmAction, decodeRouteValue, destination, fourTabs, go, toast, type Query } from '../../shared/navigation'
import { dateKey, localStore, offsetDate, parseDate, readStorage } from '../../shared/storage'

const titles: Record<string, string> = {
  bazi: '八字命盘',
  cycles: '八字流盘',
  ziwei: '紫微斗数',
  mansion: '星宿分析',
  'match-bazi': '八字合盘',
  astro: '西洋星盘',
  advanced: '进阶星盘',
  transit: '行运与实时天象',
  'match-astro': '西洋比较盘',
  match: '缘分合盘',
  history: '缘分合盘历史',
  knowledge: '星盘知识',
  settings: '排盘设置',
}
const query = ref<Query>({})
const primaryChart = computed(() => fourTabs && query.value.from === 'chart-tab')
const view = computed(() => (query.value.view && Object.prototype.hasOwnProperty.call(titles, query.value.view) ? query.value.view : 'bazi'))
const advancedQuery = computed(() => advancedRouteQuery(query.value))
const routeLoaded = ref(false)
let pageScroll = 0
const currentScroll = () => pageScroll
const western = ref<InstanceType<typeof WesternWorkspace>>()
onPageScroll(({scrollTop}) => { pageScroll = scrollTop; western.value?.updateScroll(scrollTop) })
const studyRoute = computed(() => ['bazi','match-bazi'].includes(view.value) || (view.value==='cycles' && !query.value.source))
const pairRoute = computed(() => ['match', 'match-astro'].includes(view.value))
const legacyRecord = computed(() => view.value === 'match' ? readings.state.value.find(item =>
  item.kind.startsWith('match') && item.id === (query.value.snapshot || query.value.record || query.value.id)) : undefined)
const legacySample = computed(() => routeLoaded.value && !savedProfiles.value.length && view.value === 'match' && !legacyRecord.value && !query.value.snapshot && !query.value.record && !query.value.share
  && (query.value.sample === '1' || query.value.example === '1' || (!query.value.id && !query.value.second)))
const pairQuery = computed(() => view.value === 'match' && query.value.record ? { ...query.value, snapshot: query.value.record } : query.value)
const settings = localStore<typeof baseSettings & { baziLayers?: FlowLayer[] }>('chart-settings', { ...baseSettings })
const defaultLayers = computed<FlowLayer[]>(() => Array.isArray(settings.state.value.baziLayers)
  ? flowLayers.map(l => l.key).filter(key => settings.state.value.baziLayers!.includes(key)) : ['month'])
const draftLayers = ref<FlowLayer[]>([...defaultLayers.value])
const edits = ref({ ...settings.state.value })
const advancedSettings = ref(false)
onShow(() => {
  if (!['astro', 'transit'].includes(view.value)) return
  const latest = readStorage('xuanji:client:chart-settings', { ...baseSettings })
  if (JSON.stringify(latest) !== JSON.stringify(settings.state.value)) settings.state.value = latest
})
const baziSettings = computed(() => view.value === 'settings' && query.value.scope === 'bazi')
const sourceConcern = computed(() => concernReturn(query.value))
const previousReport = computed(() => reportReturn(query.value))
const sourceZodiacPair = computed(() => query.value.from === 'zodiac-pair' ? destination('explore', 'compatibility', {
  first: query.value.firstSign, second: query.value.secondSign,
  mode: query.value.pairMode, group: query.value.pairGroup, candidateSign: query.value.candidateSign,
}) : undefined)
const natalPairSource = computed(() => pairRoute.value && query.value.from === 'natal-pair' && query.value.originFirst
  ? natalDestination(query.value.originNatal ? { kind: 'snapshot', id: query.value.originNatal } : { kind: 'profile', id: query.value.originFirst },
    { planet: query.value.planet, pane: query.value.pane, table: query.value.table, labels: query.value.labels }) : undefined)
const pairHistorySource = computed(() => pairRoute.value && ['pair-history', 'pair-records'].includes(query.value.from || '')
  ? query.value.from === 'pair-records' ? destination('account', 'records', { kind: 'match-astro' }) : destination('charts', 'history')
  : undefined)
const westernSettingsSource = computed(() => view.value === 'settings' && query.value.from === 'western'
  ? destination('charts', 'astro', { ...query.value, from: undefined, view: undefined }) : undefined)
const skySource = computed(() => query.value.from === 'today-sky'
  ? destination('today', ['calendar', 'perpetual'].includes(query.value.calendarView || '') ? query.value.calendarView : 'star', {
    date: query.value.date, timezone: query.value.timezone, event: query.value.event,
  }) : undefined)
const mansionCalendar = computed(() => view.value === 'mansion' && query.value.from === 'calendar-mansion'
  ? destination('today', ['perpetual', 'almanac'].includes(query.value.calendarView || '') ? query.value.calendarView : 'calendar', { date: query.value.date, timezone: query.value.timezone })
  : undefined)
const advancedOrigin = computed(() => {
  if (view.value !== 'advanced') return
  const { basis, from, originFirst, planet, pane, table, labels, method } = query.value
  if (from === 'advanced-pair' && basis) return { label: '返回双人比较', target: destination('charts', 'match-astro', { snapshot: basis, from: 'pair-history' }) }
  if (from === 'advanced-record' && basis) return { label: '返回进阶盘快照', target: destination('charts', 'advanced', { snapshot: basis, method }) }
  if (from === 'advanced-natal' && (basis || originFirst)) return {
    label: '返回西洋本命盘',
    target: natalDestination(basis ? { kind: 'snapshot', id: basis } : { kind: 'profile', id: originFirst! }, { planet, pane, table, labels }),
  }
})
const chartCollection = computed(() => view.value === 'astro' && query.value.from === 'home' ? destination('home') : primaryChart.value ? destination('chartTab') : sourceConcern.value || sourceZodiacPair.value || natalPairSource.value || pairHistorySource.value || advancedOrigin.value?.target || (view.value === 'advanced' && advancedQuery.value.snapshot ? destination('account', 'records')
  : query.value.daily === '1' && ['astro', 'transit'].includes(view.value)
  ? destination('today', 'personal', { date: query.value.date, timezone: query.value.timezone, id: query.value.id,
    period: query.value.period, event: query.value.event, sample: query.value.sample }) : westernSettingsSource.value || skySource.value || mansionCalendar.value || (studyRoute.value ? destination('explore') : collectionDestination(
  ['bazi', 'cycles', 'match-bazi'].includes(view.value) || baziSettings.value ? 'bazi'
    : ['ziwei', 'mansion'].includes(view.value) ? 'eastern' : 'astrology',
))))
const settingsBoundary = computed(() => edits.value.lateZi ? 'late' : edits.value.splitZi ? 'split' : 'midnight')
const firstOverride = ref('')
const secondOverride = ref('')
const firstProfile = computed(() => savedProfiles.value.find((item) => item.id === firstOverride.value) || savedProfiles.value[0])
const otherProfiles = computed(() => savedProfiles.value.filter((item) => item.id !== firstProfile.value?.id))
const secondProfile = computed(() => otherProfiles.value.find((item) => item.id === secondOverride.value)
  || (otherProfiles.value.length === 1 ? otherProfiles.value[0] : undefined))
const first = computed({
  get: () => firstProfile.value?.id || '',
  set: (id: string) => { firstOverride.value = id },
})
const second = computed({
  get: () => secondProfile.value?.id || '',
  set: (id: string) => { secondOverride.value = id },
})
const astro = computed(() => view.value === 'astro')
const sampleNatal = computed(() => view.value === 'astro' && query.value.sample === '1')
const chartType = ref(astroTypes[0]!)
const timePoint = ref(dateKey())
const schedule = ref('流年')
const known = ref('')
const atlasSearch = ref('')
const atlasMatches = computed(() => {
  const search = atlasSearch.value.trim().toLowerCase().replace(/\s+/g, '')
  return natalAtlas.filter(group => search || group.id === known.value).map(group => ({ ...group,
    rows: search ? group.rows.filter(row => [group.title, row.id, row.title, row.body].join(' ').toLowerCase().replace(/\s+/g, '').includes(search)) : group.rows,
  })).filter(group => group.rows.length)
})
const dual = ref(false)
const error = ref('')
const pending = ref(false)
const onlineNatal = ref<Reading>()
const realNatal = computed(() => live && view.value === 'astro' && !sampleNatal.value && chartType.value === '本命盘')
const longitude = ref('')
const latitude = ref('')
const cycleLongitude = ref('')
const cycleNeedsLongitude = computed(() => view.value === 'cycles' && !query.value.source
  && settings.state.value.solar && Boolean(firstProfile.value) && baziProfileLongitude(firstProfile.value) === undefined)
watch(() => firstProfile.value?.id, () => { cycleLongitude.value = '' }, { flush: 'sync' })
let previous: { data: string; key: string } | undefined

async function runNatal(payload: object) {
  if (pending.value) return
  const data = JSON.stringify(payload)
  if (previous?.data !== data) previous = { data, key: requestId() }
  pending.value = true
  error.value = ''
  try {
    return await performReading('astro', payload, previous.key)
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}
const place = ref('')
const needsFirst = computed(() => !sampleNatal.value && !(view.value === 'cycles' && query.value.source))
const needsSecond = computed(() => (astro.value && !sampleNatal.value && !realNatal.value && dual.value))
const firstOptions = computed(() => needsSecond.value && second.value
  ? savedProfiles.value.filter(item => item.id !== second.value) : savedProfiles.value)
const cycleClock = ref('12:00')
const cycleLoading = ref(false)
const periodNames = cycleTypes.slice(1)

onLoad(async (value) => {
  query.value = { ...value, timezone: decodeRouteValue(value?.timezone), instant: decodeRouteValue(value?.instant),
    time: decodeRouteValue(value?.time), period: decodeRouteValue(value?.period) }
  if (query.value.sample || query.value.example === '1' || view.value === 'match') {
    if (live) {
      await restoreIdentity()
      await refreshBirthProfiles().catch(() => undefined)
    }
    if (savedProfiles.value.length && (query.value.sample || query.value.example === '1')) {
      const { sample: _sample, example: _example, id, second, members, ...options } = query.value
      const realId = (value?: string) => value?.startsWith('sample-') ? undefined : value
      query.value = { ...options, id: realId(id), second: realId(second),
        members: members?.split(/[,~]/).filter(value => realId(value)).join('~') || undefined }
    }
  }
  routeLoaded.value = true
  if (studyRoute.value) {
    const name = view.value === 'match-bazi' || query.value.chapter === 'relations' ? '八字合盘' : '八字运势'
    uni.setNavigationBarTitle({ title: name + ' · 命盘说-万象有解' })
    return
  }
  if (pairRoute.value || ['astro', 'transit', 'mansion', 'advanced', 'ziwei'].includes(view.value)) return
  if (view.value === 'history') { await loadMatchHistory(); return }
  if (view.value === 'cycles' && query.value.date && /^\d{4}-\d{2}-\d{2}$/.test(query.value.date)
    && Number.isFinite(parseDate(query.value.date).getTime()) && parseDate(query.value.date).toISOString().slice(0, 10) === query.value.date) timePoint.value = query.value.date
  if (view.value === 'cycles' && query.value.period && cycleTypes.includes(query.value.period))
    schedule.value = query.value.period
  if (view.value === 'cycles' && query.value.time && /^(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?$/.test(query.value.time))
    cycleClock.value = query.value.time.slice(0, 5)
  if (live && (query.value.id || ['bazi', 'match-bazi', 'cycles', 'astro', 'match', 'match-astro', 'ziwei'].includes(view.value))) {
    await restoreIdentity()
    await refreshBirthProfiles().catch(() => undefined)
  }
  if (query.value.id) first.value = query.value.id
  if (query.value.second && query.value.second !== first.value) second.value = query.value.second
  if (live && view.value === 'cycles' && query.value.source) {
    cycleLoading.value = true
    try {
      await restoreIdentity()
      await fetchReading(query.value.source)
    } catch (cause) {
      error.value = apiMessage(cause)
    } finally {
      cycleLoading.value = false
    }
  }
  if (view.value === 'knowledge') known.value = natalAtlas.find(group => group.id === query.value.topic)?.id || 'planet'
})

function editChartProfile(id?: string) {
  if (view.value === 'astro' && query.value.from === 'home') recordHomeStage('natal', 'profile_exit')
  const slot = needsSecond.value && first.value && !id ? 'second' : 'first'
  const target = destination('charts', view.value, { id: first.value || undefined, second: second.value || undefined })
  void openChartProfileEditor(target, slot, (savedId) => {
    if (slot === 'second') second.value = savedId
    else first.value = savedId
    onlineNatal.value = undefined
  }, id)
}

function showSampleNatal() {
  void go(destination('charts', 'astro', { sample: '1' }))
}

function calculateSource(item: BirthProfile) {
  const selected = settings.state.value
  const normalizedZone = birthInput(item.date, item.time, item.timezone).timezone
  const longitude = baziProfileLongitude(item) ?? parseLongitude(cycleLongitude.value)
  if (selected.solar && longitude === undefined) return
  const result = calculateBazi({
    calendar: item.lunarBirth ? 'lunar' : 'solar',
    date: item.lunarBirth?.date || item.date,
    time: item.time,
    leapMonth: Boolean(item.lunarBirth?.leap),
    timeUnknown: !item.time,
    lateZi: selected.lateZi,
    splitZi: selected.splitZi,
    timezone: normalizedZone,
    occurrence: item.occurrence,
    gender: baziGender(item.gender),
    longitude: selected.solar ? longitude : undefined,
  })
  return result.ok ? result.reading : undefined
}
function sendReading(
  kind: string,
  title: string,
  topic: string,
  summary: string,
  sections: ReadingSection[],
) {
  const created = createReading(
    {
      kind,
      title,
      topic,
      summary,
      sections,
      source: destination('charts', view.value, { id: first.value }),
    },
    true,
  )
  if (created) go(destination('account', 'result', { id: created.id }))
}

const seed = computed(() =>
  fixtureSeed(
    [
      firstProfile.value?.date,
      firstProfile.value?.time,
      chartType.value,
      timePoint.value,
      place.value,
      settings.state.value.house,
      settings.state.value.zodiac,
    ].join('|'),
  ),
)
const natal = computed(() => realNatal.value ? onlineNatal.value?.natal : undefined)
const astroData = computed(() => natal.value
  ? astroDisplay(natal.value) : chartFixture(seed.value, settings.state.value.extras))

watch([() => firstProfile.value?.id, realNatal], () => {
  onlineNatal.value = undefined
  if (!realNatal.value) return
  const profile = firstProfile.value
  const knownCity = profile && birthCities[profile.city.replace(/市$/, '').trim()]
  longitude.value = (profile?.longitude ?? knownCity?.[0])?.toString() || ''
  latitude.value = knownCity ? String(knownCity[1]) : ''
}, { immediate: true })

async function calculateNatal() {
  const person = firstProfile.value
  if (!person?.time) { error.value = '本命盘需要准确的出生时刻，请先补充档案。'; return }
  if (!longitude.value.trim() || !latitude.value.trim()
    || !Number.isFinite(Number(longitude.value)) || !Number.isFinite(Number(latitude.value))) {
    error.value = '请输入出生地经纬度。'
    return
  }
  const orb = Number(settings.state.value.orb)
  if (orb < 1 || orb > 10 || !Number.isFinite(orb)) {
    error.value = '请在排盘设置中把相位容许度调整为 1–10°。'
    return
  }
  const house = { 普拉西德: 'placidus', 整宫制: 'whole_sign', 等宫制: 'equal' }[settings.state.value.house] || 'placidus'
  const original = person.lunarBirth
  const input = {
    birth: birthInput(original?.date || person.date, person.time, person.timezone,
      original ? 'lunar' : 'solar', original?.leap, person.occurrence),
    time_precision: person.time.length > 5 ? 'second' : 'minute',
    longitude: Number(longitude.value), latitude: Number(latitude.value), house_system: house,
    zodiac: settings.state.value.zodiac === '恒星黄道' ? 'sidereal' : 'tropical',
    extras: settings.state.value.extras, orb,
  }
  const item = await runNatal(input)
  if (item && realNatal.value && first.value === person.id) onlineNatal.value = item
}
const secondData = computed(() =>
  secondProfile.value && chartFixture(fixtureSeed(secondProfile.value.date + chartType.value), settings.state.value.extras),
)
const firstBazi = computed(() => firstProfile.value && calculateSource(firstProfile.value))
const cycleRecord = computed(() => readings.state.value.find((item) => item.id === query.value.source))
const cycleOrigin = computed(() => query.value.source ? cycleRecord.value?.bazi : firstBazi.value)
const currentCycleProfile = computed(() => {
  const id = query.value.id || cycleRecord.value?.source?.query?.id
  return savedProfiles.value.find(item => item.id === id)?.id
})
const cycleIndex = computed(() => periodNames.indexOf(schedule.value))
const majorCycles = computed(() => cycleOrigin.value?.majorCycles)
const majorAt = computed(() => timePoint.value + ' ' + cycleClock.value + ':00')
const cycleCalculation = computed(() => {
  if (view.value !== 'cycles' || !cycleOrigin.value || cycleIndex.value < 0) return
  const origin = cycleOrigin.value
  return calculateBazi({
    calendar: 'solar', leapMonth: false, date: timePoint.value,
    time: cycleClock.value, timeUnknown: cycleIndex.value !== 3,
    timezone: origin.timezone, lateZi: origin.lateZi, splitZi: origin.splitZi, longitude: origin.longitude,
  })
})
const cycleChart = computed(() => cycleCalculation.value?.ok ? cycleCalculation.value.reading : undefined)
const selectedCycle = computed(() => cycleChart.value?.pillars[cycleIndex.value])
const cycleTenGod = computed(() => cycleOrigin.value?.dayMaster && selectedCycle.value?.sound
  ? baziStemRelation(cycleOrigin.value.dayMaster, selectedCycle.value.text)
  : undefined)
const matchHistory = computed(() => readings.state.value.filter(item => !item.online && item.kind.startsWith('match')))
const pairHistory = ref<Reading[]>([])
const historyKind = ref<'match-astro' | 'match-bazi' | 'local'>('match-astro')
const historyMethods = [{ id: 'match-astro', label: '西洋比较盘' }, { id: 'match-bazi', label: '八字合盘' }, { id: 'local', label: '本机历史' }] as const
const historyOffset = ref<number | null>(null)
const historyPending = ref(false)
const historyError = ref('')
let historyLoad = 0
const useText = computed(() => settings.state.value.text)
const settingsHouse = computed(() => ({ 普拉西德: 'placidus', 等宫制: 'equal', 整宫制: 'whole_sign' }[edits.value.house]))

async function loadMatchHistory(append = false) {
  const kind = historyKind.value
  if (kind === 'local' || (append && (historyPending.value || historyOffset.value === null))) return
  const run = ++historyLoad
  historyPending.value = true
  historyError.value = ''
  try {
    await restoreIdentity()
    const page = await loadReadingSummaries({ kind, saved: true, limit: 30, offset: append ? historyOffset.value! : 0 })
    if (run !== historyLoad) return
    pairHistory.value = append ? [...pairHistory.value, ...page.items] : page.items
    historyOffset.value = page.next
  } catch (cause) { if (run === historyLoad) historyError.value = apiMessage(cause) }
  finally { if (run === historyLoad) historyPending.value = false }
}

function selectHistory(kind: typeof historyKind.value) {
  historyLoad++
  historyKind.value = kind
  pairHistory.value = []
  historyPending.value = false
  historyOffset.value = null
  historyError.value = ''
  void loadMatchHistory()
}

watch(() => identity.value?.id, (next, previous) => {
  if (view.value === 'history' && previous && next !== previous) selectHistory(historyKind.value)
})

function deleteMatch(item: Reading) {
  const message = item.online ? '删除个人记录，并使基于这条记录的公开链接失效。' : '删除这条本机合盘记录。'
  confirmAction('删除个人记录', message, async () => {
    try {
      if (await removeReading(item.id) && item.online) {
        pairHistory.value = pairHistory.value.filter(row => row.id !== item.id)
        await loadMatchHistory()
      }
    } catch (cause) { toast(apiMessage(cause)) }
  })
}

function advance(amount: number) {
  if (view.value === 'cycles') {
    if (['大运', '流年', '流月'].includes(schedule.value)) {
      const [year, month, day] = timePoint.value.split('-').map(Number)
      const targetMonth = month! - 1 + amount * (schedule.value === '大运' ? 120 : schedule.value === '流年' ? 12 : 1)
      const lastDay = new Date(Date.UTC(year!, targetMonth + 1, 0)).getUTCDate()
      timePoint.value = new Date(Date.UTC(year!, targetMonth, Math.min(day!, lastDay))).toISOString().slice(0, 10)
    } else if (schedule.value === '流时') {
      const [currentHour, minute] = cycleClock.value.split(':').map(Number)
      const next = currentHour! + amount
      if (next < 0 || next > 23) timePoint.value = offsetDate(timePoint.value, amount)
      cycleClock.value = String((next + 24) % 24).padStart(2, '0') + ':' + String(minute).padStart(2, '0')
    } else timePoint.value = offsetDate(timePoint.value, amount)
    return
  }
  timePoint.value = offsetDate(timePoint.value, amount)
}
function saveChart() {
  const left = firstProfile.value
  if (!left) return
  if (realNatal.value) {
    if (onlineNatal.value) go(destination('account', 'result', { id: onlineNatal.value.id }))
    return
  }
  const topic = left.name
  if (astro.value) {
    return sendReading(
      view.value,
      titles[view.value]!,
      topic,
      chartType.value + ' · ' + timePoint.value,
      astroData.value.slice(0, 5).map((item) => ({
        title: item.planet,
        content: item.sign.name + ' ' + (item.degree % 30) + '° · 第' + item.house + '宫 · ' + item.aspect,
      })),
    )
  }
}
function saveSettings() {
  if (baziSettings.value) {
    if (settings.write({ ...settings.state.value, lateZi: edits.value.lateZi, splitZi: edits.value.splitZi, solar: edits.value.solar, baziLayers: [...draftLayers.value] })) {
      toast('生辰设置已保存。')
    }
    return
  }
  const orb = Number(edits.value.orb)
  const [min, max] = live ? [1, 10] : [0, 20]
  if (!edits.value.orb.trim() || !Number.isFinite(orb) || orb < min || orb > max) {
    return toast('容许度请填 ' + min + '–' + max + '°。')
  }
  const { preset, zodiac, house, extras, text, orb: westernOrb } = edits.value
  if (settings.write({ ...settings.state.value, preset, zodiac, house, extras, text, orb: westernOrb })) {
    toast('排盘设置已保存。')
    if (westernSettingsSource.value) void back(westernSettingsSource.value)
  }
}

function selectBoundary(value: string) {
  edits.value.lateZi = value === 'late'
  edits.value.splitZi = value === 'split'
}

function jumpToToday() {
  timePoint.value = dateKey()
  cycleClock.value = '12:00'
}
</script>

<template>
  <AppShell section="charts" :primary-chart="primaryChart" :class="{ 'natal-route': view === 'astro' }" :title="studyRoute ? undefined : baziSettings ? '八字生辰设置' : titles[view]"
    :back-to="query.report && query.reportChapter ? destination('ai', 'report', { id: query.report, chapter: query.reportChapter }) : previousReport || chartCollection" :back-label="query.reportChapter ? '返回报告原章' : previousReport ? '返回报告预览' : sourceConcern ? '返回' + findConcern(query.topic)?.title
      : sourceZodiacPair ? '返回星座配对' : natalPairSource ? '返回西洋本命盘' : pairHistorySource ? (query.from === 'pair-records' ? '返回体验结果' : '返回合盘历史') : advancedOrigin ? advancedOrigin.label : view === 'advanced' && advancedQuery.snapshot ? '返回体验记录'
        : view === 'astro' && query.from === 'home' ? '返回首页' : westernSettingsSource ? '返回西洋星盘' : skySource ? '返回当日星象' : mansionCalendar ? '返回原日历' : query.daily === '1' ? '返回个人每日' : primaryChart ? '返回命盘' : undefined" detail>
    <view v-if="primaryChart" class="content-width chips chart-type-nav" aria-label="切换盘型">
      <template v-for="chart in chartTypes" :key="chart.view">
        <text v-if="view === chart.view" class="chip compact-chip selected" aria-current="page">{{ chart.title }}</text>
        <NavLink v-else class="chip compact-chip" :to="chartTabTarget(chart, query.id)" mode="redirect">{{ chart.title }}</NavLink>
      </template>
      <NavLink class="chip compact-chip" :to="destination('explore', 'collection', { id: 'astrology' })">更多盘型</NavLink>
    </view>
    <template v-if="['bazi', 'match-bazi', 'cycles', 'astro', 'advanced', 'knowledge', 'transit', 'mansion', 'ziwei'].includes(view) || baziSettings || pairRoute" #backdrop>
      <view v-if="['astro', 'advanced', 'knowledge', 'transit'].includes(view) || pairRoute" class="natal-backdrop"><SceneImage scene="natal" /></view>
      <view v-else-if="view === 'ziwei'" class="natal-backdrop"><SceneImage scene="ziwei" /></view>
      <view v-else-if="view === 'mansion'" class="natal-backdrop"><SceneImage scene="mansion" /></view>
      <BaziBackdrop v-else />
    </template>
    <template v-if="studyRoute">
      <BaziStudyWorkspace v-if="live && routeLoaded" :query="query" :current-scroll="currentScroll" :default-layers="defaultLayers" :boundary-default="settings.state.value.lateZi ? 'late' : settings.state.value.splitZi ? 'split' : 'midnight'" :solar-default="settings.state.value.solar" />
      <BaziPairWorkspace v-else-if="!live && routeLoaded && view === 'match-bazi'" :profile-id="query.id" :second-id="query.second"
        :late-zi="settings.state.value.lateZi" :split-zi="settings.state.value.splitZi" :solar="settings.state.value.solar" />
      <BaziWorkspace v-else-if="!live && routeLoaded" :profile-id="query.id" :initial-sample="query.sample === '1'" :late-zi-default="settings.state.value.lateZi"
        :split-zi-default="settings.state.value.splitZi" :solar-default="settings.state.value.solar" />
    </template>
    <template v-else-if="view === 'astro' || view === 'transit'">
      <WesternWorkspace v-if="routeLoaded" ref="western" :query="query" :defaults="settings.state.value" />
    </template>
    <template v-else-if="view === 'advanced'">
      <AdvancedWorkspace v-if="routeLoaded" :key="JSON.stringify(advancedQuery)" :query="advancedQuery" />
    </template>
    <template v-else-if="view === 'mansion'">
      <MansionWorkspace v-if="routeLoaded" :query="query" :current-scroll="currentScroll" />
    </template>
    <template v-else-if="view === 'ziwei'">
      <ZiweiWorkspace v-if="routeLoaded" :key="query.snapshot || query.id || query.sample || 'natal'" :query="query" />
    </template>
    <template v-else-if="pairRoute">
      <view v-if="legacySample" class="content-width panel stack">
        <text class="gold small">公开示例 · 旧版缘分合盘</text>
        <text class="panel-head">小岑 × 阿禾</text>
        <text>以两份示例档案体验关系对照。可以先谈一件最近需要配合的事，再打开双方盘面核对依据。</text>
        <view class="actions">
          <NavLink class="btn primary" :to="destination('charts', 'bazi', { chapter: 'relations', sample: '1', members: 'sample-a~sample-b' })">看这对示例的八字关系</NavLink>
          <NavLink class="btn" :to="destination('charts', 'match-astro')">用自己的档案做西洋比较</NavLink>
          <NavLink class="link" :to="destination('charts', 'history')">合盘历史</NavLink>
        </view>
      </view>
      <view v-else-if="view === 'match' && (query.share || (legacyRecord && legacyRecord.kind !== 'match-astro') || (legacyRecord && !legacyRecord.online))" class="content-width panel stack">
        <text class="gold small">{{ query.share ? '公开分享 · 旧版缘分合盘' : '历史记录 · 旧版缘分合盘' }}</text>
        <text class="panel-head">{{ legacyRecord?.topic || legacyRecord?.summary || legacyRecord?.title || '缘分合盘分享' }}</text>
        <text v-if="legacyRecord" class="muted">{{ legacyRecord.date }} · {{ legacyRecord.title }}</text>
        <NavLink class="btn primary" :to="query.share ? destination('account', 'share', { id: query.share }) : destination('account', 'result', { id: legacyRecord?.id })">打开原记录</NavLink>
        <NavLink class="link" :to="destination('charts', 'match-astro')">新建西洋比较盘</NavLink>
      </view>
      <SynastryWorkspace v-else-if="routeLoaded" :key="pairQuery.snapshot || [view, query.id, query.second, query.resume].join(':')"
        class="content-width" :query="legacyRecord?.online ? { ...pairQuery, snapshot: legacyRecord.id } : pairQuery" :settings="settings.state.value" />
    </template>
    <view v-else class="content-width stack">
      <view v-if="baziSettings" class="panel stack">
        <text class="panel-head">影响计算</text>
        <text class="field-label">默认子时口径</text>
        <SelectField hide-label label="默认子时口径"
          :options="baziBoundaryChoices" :model-value="settingsBoundary" @update:model-value="selectBoundary" />
        <view class="switch-row">
          <text>默认采用真太阳时（近似）</text>
          <AppSwitch label="默认采用真太阳时" :checked="edits.solar" @change="edits.solar = $event" />
        </view>
        <StudyLayerPicker v-model="draftLayers" />
        <text class="muted small">恢复默认采用午夜换日、民用时间，流盘显示流月。</text>
        <text class="notice">子时口径和真太阳时会影响日柱与时柱，年月柱按交节时刻。经度取自档案中确认的出生城市或手动录入。保存后，用于新算的八字，历史盘沿用保存时的口径。</text>
        <view class="actions">
          <button class="btn primary" @tap="saveSettings">保存设置</button>
          <button class="btn" @tap="selectBoundary('midnight'); edits.solar = false; draftLayers = ['month']">恢复默认</button>
        </view>
      </view>
      <template v-else-if="view === 'settings'">
        <view class="panel stack western-settings">
          <text class="panel-head">星盘显示与排盘口径</text>
          <text class="muted">黄道制影响星座位置，宫位制影响宫头和落宫，容许度决定哪些角距计入相位。用于新算的本命和比较盘，已保存的快照按原口径读取。</text>
          <SelectField v-model="edits.house" label="宫位制" :options="['普拉西德', '整宫制', '等宫制'].map(value => ({ value, label: value }))" />
          <button class="link" :aria-expanded="advancedSettings" @tap="advancedSettings = !advancedSettings">{{ advancedSettings ? '收起专业设置' : '展开专业设置' }}</button>
          <view v-if="advancedSettings" class="stack">
            <SelectField v-model="edits.zodiac" label="黄道制" :options="['回归黄道', '恒星黄道'].map(value => ({ value, label: value }))" />
            <view><text class="field-label">相位容许度（°）</text><input v-model="edits.orb" class="field" type="digit" /></view>
            <view class="switch-row"><text>显示小行星与虚点</text><AppSwitch label="显示小行星与虚点" :checked="edits.extras" @change="edits.extras = $event" /></view>
            <AstroTermNotes :terms="[edits.zodiac === '恒星黄道' ? 'sidereal' : 'tropical', settingsHouse, 'aspect:90']" />
          </view>
          <view class="switch-row"><text>图面显示相位文字</text><AppSwitch label="显示相位文字" :checked="edits.text" @change="edits.text = $event" /></view>
          <view class="actions"
            ><button class="btn primary" @tap="saveSettings">保存设置</button
            ><button class="btn" @tap="edits = { ...baseSettings }">恢复默认</button><button v-if="westernSettingsSource" class="link" @tap="back(westernSettingsSource)">取消</button></view
          >
        </view>
      </template>
      <template v-else-if="view === 'knowledge'">
        <view class="panel stack">
          <input v-model="atlasSearch" class="field" type="text" maxlength="64" aria-label="搜索星盘术语" placeholder="搜索星盘术语" />
          <view class="chips">
            <button v-for="item in natalAtlas" :key="item.id" class="chip" :class="{ selected: !atlasSearch && known === item.id }"
              @tap="known = item.id; atlasSearch = ''">{{ item.title }}</button>
          </view>
        </view>
        <view v-for="item in atlasMatches" :key="item.id" class="panel stack">
          <text class="panel-head">{{ item.title }}</text>
          <view v-for="row in item.rows" :key="row.id" class="stack atlas-entry"><text class="gold content-title">{{ row.title }}</text><text>{{ row.body }}</text></view>
        </view>
        <text v-if="!atlasMatches.length" class="notice" role="status">未找到相关术语。</text>
        <view class="actions"><NavLink class="btn" :to="destination('charts', 'astro')">打开本命盘</NavLink><NavLink class="link" :to="destination('ai', 'new', { role: 'astrologer' })">问观澜（AI 星盘）</NavLink></view>
      </template>
      <template v-else-if="view === 'history'">
        <view class="panel stack">
          <SectionHeading title="已保存的合盘" :to="destination('charts', 'match-astro')" action="新建比较盘" />
          <view class="chips">
            <button v-for="method in historyMethods" :key="method.id" class="chip" :class="{ selected: historyKind === method.id }" @tap="selectHistory(method.id)">{{ method.label }}</button>
          </view>
          <view v-for="item in historyKind === 'local' ? matchHistory : pairHistory" :key="item.id" class="row pair-history">
            <NavLink class="stack" :to="item.online && item.kind === 'match-astro' ? destination('charts', 'match-astro', { snapshot: item.id, from: 'pair-history' }) : destination('account', 'result', { id: item.id })">
              <text>{{ item.summary || item.topic || item.title }}</text>
              <text class="muted small">{{ item.title }} · {{ item.date }}<text v-if="item.online && item.topic"> · {{ item.topic }}</text></text>
            </NavLink>
            <button class="link" @tap="deleteMatch(item)">删除个人记录</button>
          </view>
          <view v-if="historyError" class="notice error"><text>{{ historyError }}</text> <button class="link" @tap="loadMatchHistory()">重试</button></view>
          <text v-else-if="historyPending" class="muted" role="status">正在读取合盘历史…</text>
          <text v-else-if="!(historyKind === 'local' ? matchHistory : pairHistory).length" class="muted">这里还没有保存的合盘。</text>
          <button v-if="historyOffset !== null" class="btn" :disabled="historyPending" @tap="loadMatchHistory(true)">加载更多</button>
          <NavLink class="link" :to="destination('account', 'shares')">管理或撤销公开分享</NavLink>
        </view>
      </template>
      <template v-else>
        <view class="workspace">
          <view class="panel stack">
            <BirthProfilePicker
              v-if="needsFirst && firstProfile"
              v-model="first"
              label="出生档案"
              :items="firstOptions"
              :disabled="pending"
            />
            <BirthProfilePicker
              v-if="needsSecond && otherProfiles.length"
              v-model="second"
              label="第二份出生档案"
              :items="otherProfiles"
              :disabled="pending"
            />
            <SelectField
              v-if="astro"
              v-model="chartType"
              label="盘型"
              :options="astroTypes.map((value) => ({ value, label: value }))"
            />
            <SelectField
              v-if="view === 'cycles'"
              v-model="schedule"
              label="流盘周期"
              :options="
                cycleTypes.map((value) => ({
                  value,
                  label: value,
                }))
              "
            />
            <view v-if="cycleNeedsLongitude">
              <text class="field-label">出生地经度（真太阳时）</text>
              <input v-model="cycleLongitude" class="field" aria-label="出生地经度"
                placeholder="东经为正，西经为负" maxlength="16" />
              <text v-if="cycleLongitude.trim() && parseLongitude(cycleLongitude) === undefined" class="error">
                经度范围为 −180 至 180 度。
              </text>
            </view>
            <view v-if="chartType === '地点重置盘'"
              ><text class="field-label">重置地点</text
              ><input v-model="place" class="field" placeholder="输入城市"
            /></view>
            <DateField v-if="!realNatal" v-model="timePoint" label="查看日期" />
            <DateField v-if="view === 'cycles' && ['大运', '流时'].includes(schedule)"
              v-model="cycleClock" :label="schedule === '大运' ? '查看时间（UTC+08:00）' : '查看时间'" mode="time" />
            <view v-if="!realNatal" class="actions"
              ><button class="btn" @tap="advance(-1)">‹ 上一段</button
              ><button class="btn" @tap="jumpToToday">回今天</button
              ><button class="btn" @tap="advance(1)">下一段</button></view
            >
            <view v-if="astro && !realNatal" class="switch-row"
              ><text>双盘对照</text><AppSwitch label="双盘对照" :checked="dual" @change="dual = $event"
            /></view>
            <view v-if="realNatal && firstProfile && !firstProfile.time" class="stack">
              <text class="muted">西洋本命盘需要出生时刻。</text>
              <button class="btn" @tap="editChartProfile(firstProfile.id)">补充出生时刻</button>
            </view>
            <template v-else-if="realNatal && firstProfile">
              <view class="cols-2">
                <view><text class="field-label">出生地经度</text><input v-model="longitude" class="field" placeholder="东经为正" /></view>
                <view><text class="field-label">出生地纬度</text><input v-model="latitude" class="field" placeholder="北纬为正" /></view>
              </view>
              <text class="muted small">请填写出生地坐标，东经和北纬为正，西经和南纬为负。</text>
              <text v-if="error" class="error">{{ error }}</text>
              <button class="btn primary" :disabled="pending" @tap="calculateNatal">{{ pending ? '正在排盘…' : '计算本命盘' }}</button>
            </template>
            <NavLink class="link"
              :to="destination('charts', 'settings', view === 'cycles' ? { scope: 'bazi' } : undefined)"
            >{{ view === 'cycles' ? '八字生辰设置' : '排盘设置' }}</NavLink>
          </view>
          <view class="stack">
            <view v-if="(needsFirst && !firstProfile) || (needsSecond && !otherProfiles.length)" class="panel">
              <ProfileRequired :pair="needsSecond" :add="editChartProfile" :sample="view === 'astro' ? showSampleNatal : undefined" />
            </view>
            <view v-else-if="needsSecond && !secondProfile" class="panel muted">请从第二份出生档案中选择另一位成员。</view>
            <view v-else-if="realNatal && !natal" class="panel muted">{{ firstProfile?.time
              ? '确认出生地经纬度后，可计算星体、宫位和相位。' : '补充出生时刻后即可继续。' }}</view>
            <template v-else-if="astro">
              <view class="panel stack">
                <SectionHeading
                  :title="chartType"
                  :to="destination('charts', 'knowledge')"
                  action="盘面术语"
                />
                <text class="muted small">{{ natal
                  ? (natal.ascendant != null && natal.midheaven != null
                  ? '上升 ' + (natal.ascendant?.toFixed(2) || '待定') + '° · 天顶 ' + (natal.midheaven?.toFixed(2) || '待定') + '° · ' + settings.state.value.house
                    : '出生时刻未知 · 宫位与四轴省略')
                  : '示例盘面 · ' + timePoint }}</text>
                <ChartWheel
                  :title="chartType"
                  :data="astroData"
                  :second="!realNatal && dual ? secondData : undefined"
                  :cusps="natal?.cusps"
                />
                <DataTable
                  :headings="['行星', '星座', '度数', '宫位', '相位', '状态']"
                  :rows="
                    astroData.map((item) => [
                      item.planet,
                      useText ? item.sign.name : item.sign.glyph,
                      (item.degree % 30).toFixed(2) + '°',
                      item.house,
                      useText ? item.aspect : '—',
                      item.retrograde ? '逆行' : '顺行',
                    ])
                  "
                />
                <view v-if="chartType === '法达盘'" class="stack"
                  ><text class="panel-head">法达周期样例</text
                  ><DataTable
                    :headings="['主星', '起始', '截止']"
                    :rows="[
                      ['太阳', '2026', '2036'],
                      ['金星', '2036', '2044'],
                      ['水星', '2044', '2057'],
                    ]"
                /></view>
                <view v-if="sampleNatal" class="actions">
                  <NavLink class="btn" :to="destination('charts', 'astro')" mode="redirect">用自己的档案排盘</NavLink>
                </view>
                <view v-else class="actions"
                  ><button class="btn primary" @tap="saveChart">保存盘面</button
                  ><NavLink
                    class="btn"
                    :to="destination('charts', 'match-astro', { id: first })"
                    >进入合盘</NavLink
                  ></view
                >
              </view>
            </template>
            <view v-else-if="view === 'cycles'" class="panel stack">
              <text class="panel-head"
                >{{ schedule }} · {{ timePoint }}{{ schedule === '流时' ? ' ' + cycleClock : '' }}</text
              >
              <text v-if="query.source && cycleOrigin" class="muted small">
                历史流盘 · {{ baziClockConvention(cycleOrigin.lateZi, cycleOrigin.splitZi) }}
                · {{ cycleOrigin.solarTime ? '真太阳时（近似） · 经度 ' + cycleOrigin.longitude + '°' : '当地钟表时间' }}
              </text>
              <text v-if="cycleLoading" class="muted">正在读取原命盘…</text>
              <text v-else-if="!cycleOrigin" class="muted">{{ error || '请核对出生档案，或从八字命盘结果进入。采用真太阳时时需填写出生地经度。' }}</text>
              <template v-else-if="schedule === '大运'">
                <template v-if="majorCycles?.status === 'ready'">
                  <text class="gold">
                    {{ majorCycles.direction === 'forward' ? '顺排' : '逆排' }} ·
                    {{ majorCycles.age[0] }}岁 {{ majorCycles.age[1] }}月 {{ majorCycles.age[2] }}天
                    {{ majorCycles.age[3] ? majorCycles.age[3] + '小时' : '' }}起运
                  </text>
                  <text class="muted small">按年干阴阳及所填性别定顺逆，按距离交节的时长折算，三日折一岁。交运时间按北京时间显示。</text>
                  <view v-for="period in majorCycles.periods" :key="period.start" class="row">
                    <text :class="{ gold: period.start <= majorAt && majorAt < period.end }">{{ period.ganzhi }}</text>
                    <text class="muted small">{{ period.start }} 起</text>
                    <text v-if="period.start <= majorAt && majorAt < period.end" class="gold small">所选时段</text>
                  </view>
                </template>
                <text v-else class="notice">
                  {{ majorCycles?.status === 'need_gender' ? '请在生辰中填写起运使用的性别后重排。'
                    : '起运需要可确定的出生时刻和交节归属，请补充时间后重排。' }}
                </text>
                <NavLink v-if="majorCycles?.status !== 'ready' && !query.source && firstProfile" class="link"
                  :to="destination('account', 'profile-edit', { id: firstProfile.id })">补充出生档案</NavLink>
                <NavLink v-else-if="majorCycles?.status !== 'ready'" class="link"
                  :to="query.source ? destination('account', 'result', { id: query.source }) : destination('charts', 'bazi', { id: first })"
                >查看原命盘</NavLink>
              </template>
              <text v-else-if="cycleCalculation && !cycleCalculation.ok" class="error">{{ cycleCalculation.error }}</text>
              <template v-else-if="cycleChart">
                <text class="muted">
                  {{ schedule }} {{ selectedCycle?.sound ? selectedCycle.text : '待定' }} · {{ timeZoneLabel(cycleOrigin.timezone || 'Asia/Shanghai') }}
                </text>
                <text v-if="cycleTenGod" class="gold">{{ schedule }}天干对日主 {{ cycleOrigin.dayMaster }} 为{{ cycleTenGod }}</text>
                <text v-if="cycleChart.candidates?.[pillarKeys[cycleIndex]!]">
                  所选日期内有交接。{{ schedule }}可能为 {{ cycleChart.candidates[pillarKeys[cycleIndex]!]!.join(' 或 ') }}。
                </text>
              <DataTable
                :headings="['项目', '年柱', '月柱', '日柱', '时柱']"
                :rows="[
                  ['原局', ...cycleOrigin.pillars.map((item) => item.text)],
                  ['流盘', ...cycleChart.pillars.map((item, index) => index === 3 && schedule !== '流时' ? '—' : item.text)],
                ]"
              />
              </template>
              <NavLink v-if="query.source && cycleOrigin" class="btn" :to="destination('account', 'result', { id: query.source })">
                查看原命盘
              </NavLink>
              <NavLink v-if="query.source && !cycleLoading" class="btn primary"
                :to="destination('charts', 'bazi', { chapter: 'annual', id: currentCycleProfile })">按当前资料看</NavLink>
              <NavLink
                v-else-if="!query.source && cycleOrigin"
                class="btn primary"
                :to="destination('today', 'personal', { id: first, date: timePoint })"
                >查看个人运势</NavLink
              >
            </view>
          </view>
        </view>
      </template>
    </view>
  </AppShell>
</template>

<style scoped>
.chart-type-nav { margin-bottom: 8px; }
@media (max-width: 767px) {
  .chart-type-nav { gap: 4px; }
  .chart-type-nav .chip { flex: 1 0 auto; }
}
.natal-backdrop { position:absolute; inset:0; }
.natal-backdrop::after { content:''; position:absolute; inset:0; background:linear-gradient(180deg,#120b1a32,#100b1c67 72%,#100b1ca8); }
.atlas-entry { border-top:1px solid #a6806759; padding:12px 0 4px; gap:5px; max-width:44em; overflow-wrap:anywhere; }
 /* #ifdef H5 */
@media (min-width:1000px) {
  :global(.natal-route .shell-heading) { display:flex; align-items:center; min-height:66px; gap:14px; }
  :global(.natal-route .page-heading) { min-height:0; margin:0; padding:0; }
  :global(.natal-route .page-title) { font-size:30px; }
}
/* #endif */
</style>
