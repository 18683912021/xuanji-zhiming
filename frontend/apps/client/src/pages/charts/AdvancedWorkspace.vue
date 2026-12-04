<script setup lang="ts">
import { timeZoneLabel } from '../../shared/beijingTime'
import InterpretationPanel from '../../features/divination/InterpretationPanel.vue'
import ResultQuestion from '../../features/ai/ResultQuestion.vue'
import { chartGuide } from '../../features/charts/chartInterpretation'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import AppSwitch from '../../components/AppSwitch.vue'
import AppIcon from '../../components/AppIcon.vue'
import DateField from '../../components/DateField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import { usePageAnchor } from '../../shared/listViewport'
import { natalTables, type NatalTable } from '../../features/charts/natal'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import { holdLoginDraft, takeLoginDraft } from '../../features/account/authFlow'
import ChartBirthFields from '../../features/charts/ChartBirthFields.vue'
import ChartPlaceField from '../../features/charts/ChartPlaceField.vue'
import { chartBirth, chartBirthInput, chartSite, emptySite, siteFromPayload, type ChartBirth, type ChartSite } from '../../features/charts/chartBirth'
import { defaultProfile, refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import AdvancedMethodEvidence from '../../features/charts/AdvancedMethodEvidence.vue'
import { advancedDestination, advancedGroups, advancedMethods, advancedReadingHeadline, advancedRouteQuery, advancedSourceMembers, advancedTime, advancedUnavailable, type AdvancedDraft, type ReturnMethod } from '../../features/charts/advancedAstro'
import { supportedCalendarDate } from '../../features/calendar/calendar'
import { dateInZone, validZone } from '../../features/calendar/astronomy'
import { degreeText, houseSystems, type AstroAspect } from '../../features/charts/astro'
import { fetchReading, performReading, updateReading, type Reading } from '../../features/divination/records'
import { ApiError, apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { destination, go, type Query } from '../../shared/navigation'
import { dateKey } from '../../shared/storage'
import AstroWheel from './AstroWheel.vue'
import NatalDetails from './NatalDetails.vue'

const props = defineProps<{ query: Query }>()
const source = props.query.snapshot
const basisId = props.query.basis
const basis = shallowRef<Reading>()
const frozenMembers = computed(() => advancedSourceMembers(basis.value))
const frozenFirst = computed(() => frozenMembers.value.find(member => member.id === selected.value) || frozenMembers.value[0])
const frozenSecond = computed(() => frozenMembers.value.find(member => member.id !== frozenFirst.value?.id
  && (!secondSelected.value || member.id === secondSelected.value)))
function frozenBirth(member: NonNullable<typeof frozenFirst.value>): ChartBirth {
  const { chart } = member
  return {
    clock: chart.local_time?.slice(11, chart.time_precision === 'second' ? 19 : 16) || '', fold: '',
    site: siteFromPayload(emptySite(), { ...chart, timezone: chart.timezone || undefined }),
  }
}
const method = ref(advancedMethods.find(item => item.value === props.query.method)?.value || 'composite')
const selected = ref(props.query.id || '')
const secondSelected = ref(props.query.second || '')
const profile = computed(() => selected.value ? savedProfiles.value.find(item => item.id === selected.value) : defaultProfile.value)
const alternatives = computed(() => savedProfiles.value.filter(item => item.id !== profile.value?.id))
const isPair = computed(() => method.value === 'composite')
const other = computed(() => !isPair.value ? undefined : secondSelected.value
  ? alternatives.value.find(item => item.id === secondSelected.value)
  : alternatives.value.length === 1 ? alternatives.value[0] : undefined)
const primary = computed(() => basisId ? frozenFirst.value : profile.value)
const partner = computed(() => basisId ? frozenSecond.value : other.value)
const returnMethod = computed(() => method.value === 'solar-return' || method.value === 'lunar-return' ? method.value : undefined)
const isReturn = computed(() => !!returnMethod.value)
const useLocation = computed(() => isReturn.value || method.value === 'relocation')
const useDate = computed(() => !isPair.value && method.value !== 'relocation')
const group = computed(() => advancedGroups.find(item => item.methods.includes(method.value))!)
const methodOptions = computed(() => advancedMethods.filter(item => group.value.methods.includes(item.value)))
const activeMethod = computed(() => advancedMethods.find(item => item.value === method.value)!)

// Only user edits assign drafts. Profile refreshes resolve the default fields without writing to reactive state.
const firstEdit = shallowRef<AdvancedDraft['first']>()
const secondEdit = shallowRef<AdvancedDraft['second']>()
const firstBirth = computed({
  get: () => frozenFirst.value ? frozenBirth(frozenFirst.value)
    : firstEdit.value && firstEdit.value.id === profile.value?.id ? firstEdit.value.birth : chartBirth(profile.value),
  set: (birth: ChartBirth) => { if (profile.value) firstEdit.value = { id: profile.value.id, birth } },
})
const secondBirth = computed({
  get: () => frozenSecond.value ? frozenBirth(frozenSecond.value)
    : secondEdit.value && secondEdit.value.id === other.value?.id ? secondEdit.value.birth : chartBirth(other.value),
  set: (birth: ChartBirth) => { if (other.value) secondEdit.value = { id: other.value.id, birth } },
})
const returnLocation = ref<ChartSite>()
const relocationLocation = ref<ChartSite>()
const initialLocation = computed(() => {
  const prior = basis.value?.advanced
  const stored = prior?.settings.location
  if (stored && (isReturn.value ? prior?.method === 'solar-return' || prior?.method === 'lunar-return' : prior?.method === 'relocation')) {
    return siteFromPayload(emptySite(), stored)
  }
  return isReturn.value ? firstBirth.value.site : emptySite()
})
const location = computed({
  get: () => (isReturn.value ? returnLocation.value : relocationLocation.value) ?? initialLocation.value,
  set: (site: ChartSite) => {
    if (isReturn.value) returnLocation.value = site
    else relocationLocation.value = site
  },
})
const targetOverride = ref(props.query.date)
const sourceDate = computed(() => props.query.date || basis.value?.advanced?.settings.target_date || undefined)
const target = computed({
  get: () => {
    const zone = isReturn.value ? location.value.timezone : firstBirth.value.site.timezone
    return targetOverride.value || sourceDate.value || (validZone(zone) ? dateInZone(zone) : dateKey())
  },
  set: (value: string) => { targetOverride.value = value },
})
const returnWindows = ref<Record<ReturnMethod, string>>({ 'solar-return': '370', 'lunar-return': '30' })
const windowDays = computed({
  get: () => returnMethod.value ? returnWindows.value[returnMethod.value] : '',
  set: (value: string) => { if (returnMethod.value) returnWindows.value[returnMethod.value] = value },
})
const house = ref(houseSystems.find(item => item.value === props.query.house)?.value || 'placidus')
const zodiac = ref(props.query.zodiac === 'sidereal' ? 'sidereal' : 'tropical')
const orb = ref(props.query.orb || '6')
const extras = ref(props.query.extras === '1')
const node = ref(props.query.node === 'mean' ? 'mean' : 'true')
const pending = ref(false)
const saving = ref(false)
type Failure = { action: 'login' | 'records' | 'reload' | 'retry' | 'edit' | 'equal'; message: string; field?: string }
const loading = ref(true)
const loadFailure = shallowRef<Failure>()
const calculationFailure = shallowRef<Failure>()
const saveError = ref('')
const unavailable = !source && advancedUnavailable(props.query.method)
const rules = ref(false)
const evidence = ref(false)
const showChart = ref(false)
const settings = ref(false)
const reading = shallowRef<Reading>()
const pane = ref('chart')
const table = ref<NatalTable>('planets')
const focusedPlanet = ref('')
const scrollTo = usePageAnchor()
async function selectTable(next: NatalTable) {
  table.value = next
  await nextTick()
  if (uni.getWindowInfo().windowWidth < 900) scrollTo('#advanced-parameter-tabs', 84)
}
function inspectPlanet(id: string) {
  selectedPlanet.value = id
  if (id) focusedPlanet.value = id
}
const origin = ref(false)
const selectedPlanet = ref('')
const highlighted = shallowRef<AstroAspect>()
let last: { payload: string; key: string } | undefined
let loadingRevision = 0
let calculationRevision = 0
let loadedOwner: string | undefined
const resume = takeLoginDraft(props.query.resume)

const output = computed(() => reading.value?.advanced)
const headline = computed(() => output.value && advancedReadingHeadline(output.value))
const chart = computed(() => origin.value ? output.value?.members[0]?.chart : output.value?.chart)
const outputHouse = computed(() => houseSystems.find(item => item.value === output.value?.settings.house_system)?.label)
const inputLocation = computed(() => useLocation.value && chartSite(location.value)
  ? (location.value.place.trim() || location.value.latitude + '° / ' + location.value.longitude + '°')
    + ' · ' + location.value.timezone
  : undefined)
const draftKey = computed(() => JSON.stringify([method.value, primary.value?.id, firstBirth.value,
  isPair.value && [partner.value?.id, secondBirth.value], useDate.value && target.value, isReturn.value && windowDays.value,
  useLocation.value && location.value, house.value, zodiac.value, orb.value, extras.value, extras.value && node.value]))
const calculatedKey = ref('')
const currentResult = computed(() => !!output.value && (source || draftKey.value === calculatedKey.value))
const validClock = (clock: string) => /^(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?$/.test(clock.trim())
const blocked = computed(() => {
  if (!primary.value) return savedProfiles.value.length
    ? { message: '原档案不可用，请选择当前账号的出生档案。', field: 'advanced-first' }
    : { message: '添加出生时刻、经纬度后即可排盘。', field: 'add-first' }
  if (isPair.value && !partner.value) return {
    message: basisId ? '这份快照只含一人。请选择单人盘型，或从双人比较进入组合盘。' : '组合盘需要两份不同的出生档案，请选择或添加成员 B。',
    field: basisId || alternatives.value.length ? 'advanced-second' : 'add-second',
  }
  if (!validClock(firstBirth.value.clock)) return { message: '请补齐出生时刻。', field: 'advanced-first' }
  if (!chartSite(firstBirth.value.site)) return { message: '请补齐出生地的经纬度。', field: 'advanced-first' }
  if (isPair.value && (!validClock(secondBirth.value.clock) || !chartSite(secondBirth.value.site)))
    return { message: '请补齐成员 B 的出生时刻、经纬度。', field: 'advanced-second' }
  if (useDate.value && !supportedCalendarDate(target.value)) return { message: '请选择有效的目标日期。', field: 'advanced-date' }
  if (useLocation.value && chartSite(location.value) && !validZone(location.value.timezone)) return {
    message: '请选择城市或填写有效的当地 IANA 时区。', field: 'advanced-location',
  }
  if (useLocation.value && !inputLocation.value) return {
    message: isReturn.value ? '请填写返照地点的经纬度。' : '请填写重置地点的经纬度。', field: 'advanced-location',
  }
  const limit = Number(orb.value)
  if (!Number.isFinite(limit) || limit < 1 || limit > 10) return { message: '相位容许度须在 1° 至 10° 之间。', field: 'advanced-options' }
  const days = Number(windowDays.value)
  if (isReturn.value && (!Number.isInteger(days) || days < 1 || days > (method.value === 'lunar-return' ? 33 : 370))) return {
    message: method.value === 'lunar-return' ? '月返搜索范围为 1–33 日。' : '日返搜索范围为 1–370 日。', field: 'advanced-date',
  }
})
watch(draftKey, () => {
  calculationRevision++
  pending.value = false
  calculationFailure.value = undefined
})
const comparisonTarget = computed(() => basis.value?.synastry ? destination('charts', 'match-astro', { snapshot: basisId, from: 'pair-history' })
  : destination('charts', 'match-astro', {
    id: primary.value?.id, second: partner.value?.id, zodiac: zodiac.value, house: house.value, orb: orb.value,
    extras: extras.value ? '1' : '0',
  }))
function failure(cause: unknown, phase: 'load' | 'calculate'): Failure {
  const message = apiMessage(cause)
  if (cause instanceof ApiError) {
    if (cause.status === 401) return { action: 'login', message: '请登录原账号，继续查看或计算这份盘面。' }
    if (cause.status === 404 || (cause.status === 403 && cause.code !== 'invalid_origin')) {
      return phase === 'calculate' ? { action: 'reload', message: '所选档案已不可用，请重新读取出生档案。' }
        : { action: 'records', message: '这份盘面当前无法访问，可查看你自己的体验记录。' }
    }
    if (cause.code === 'high_latitude_house_system') return { action: 'equal', message }
    if (['return_outside_window', 'advanced_before_birth', 'advanced_skipped_date'].includes(cause.code))
      return { action: 'edit', message, field: 'advanced-date' }
    if (cause.code === 'advanced_requires_birth_time') return { action: 'edit', message, field: 'advanced-first' }
    if (cause.status === 422 || cause.status === 400) return { action: 'edit', message }
  }
  return { action: phase === 'load' ? 'reload' : 'retry', message }
}

async function load(refresh = false) {
  if (unavailable || !live) return
  const revision = ++loadingRevision
  loading.value = true
  loadFailure.value = undefined
  calculationFailure.value = undefined
  try {
    await restoreIdentity(refresh, true)
    if (revision !== loadingRevision) return
    const owner = identity.value?.id
    if (owner && loadedOwner && owner !== loadedOwner) {
      firstEdit.value = undefined
      secondEdit.value = undefined
      returnLocation.value = undefined
      relocationLocation.value = undefined
      returnWindows.value = { 'solar-return': '370', 'lunar-return': '30' }
    }
    loadedOwner = owner
    if (source) {
      if (!identity.value) throw new ApiError(401, 'session_required', '请先登录。')
      const record = await fetchReading(source)
      if (revision !== loadingRevision || identity.value?.id !== owner) return
      if (!record?.advanced) throw new ApiError(404, 'reading_not_found', '找不到这份进阶星盘。')
      reading.value = record
    } else if (basisId) {
      if (!owner || identity.value?.is_guest) throw new ApiError(401, 'session_required', '请先登录。')
      const record = await fetchReading(basisId)
      if (revision !== loadingRevision || identity.value?.id !== owner) return
      if (!advancedSourceMembers(record).length) throw new ApiError(404, 'reading_not_found', '找不到原盘快照。')
      basis.value = record
      if (record?.advanced?.settings.window_days && returnMethod.value) {
        windowDays.value = String(record.advanced.settings.window_days)
      }
    } else {
      await refreshBirthProfiles()
      if (revision !== loadingRevision || !owner || identity.value?.id !== owner) return
      if (resume?.kind === 'advanced-astro' && resume.draft.owner === owner && !refresh) {
        const draft = resume.draft
        firstEdit.value = draft.first
        secondEdit.value = draft.second
        returnLocation.value = draft.returnLocation
        relocationLocation.value = draft.relocationLocation
        returnWindows.value = draft.returnWindows
        node.value = draft.node
      }
    }
  } catch (cause) {
    if (revision === loadingRevision) loadFailure.value = failure(cause, 'load')
  } finally {
    if (revision === loadingRevision) loading.value = false
  }
}
onMounted(() => void load())
onBeforeUnmount(() => { loadingRevision++; calculationRevision++ })
watch(() => identity.value?.id, (current, previous) => {
  if (previous) {
    calculationRevision++
    pending.value = false
    saving.value = false
    reading.value = undefined
    basis.value = undefined
    calculatedKey.value = ''
    saveError.value = ''
    last = undefined
    if (!current) loadFailure.value = failure(new ApiError(401, 'session_required', '请先登录。'), 'load')
  }
  if (current && (previous || (!loading.value && current !== loadedOwner))) void load()
})

function selectGroup(next: typeof advancedGroups[number]) {
  if (!next.methods.includes(method.value)) method.value = next.methods[0]!
}

function inputQuery() {
  return { ...props.query, method: method.value, id: primary.value?.id, second: partner.value?.id || secondSelected.value,
    date: target.value, house: house.value, zodiac: zodiac.value, orb: orb.value, extras: extras.value ? '1' : '0', node: node.value }
}

function edit(slot: 'first' | 'second') {
  const inputs = inputQuery()
  if (slot === 'second') selected.value = inputs.id || ''
  void openChartProfileEditor(destination('charts', 'advanced', inputs), slot, savedId => selectMember(slot, savedId))
}

function selectMember(slot: 'first' | 'second', id: string) {
  if (slot === 'first') { selected.value = id; firstEdit.value = undefined }
  else { secondSelected.value = id; secondEdit.value = undefined }
}

function login() {
  const resume = !source && loadedOwner ? holdLoginDraft({ kind: 'advanced-astro', draft: {
    owner: loadedOwner, first: firstEdit.value, second: secondEdit.value, returnLocation: returnLocation.value,
    relocationLocation: relocationLocation.value, returnWindows: returnWindows.value, node: node.value,
  } }) : undefined
  const query = source ? { snapshot: source, method: props.query.method } : inputQuery()
  void go(destination('login', undefined, { next: 'charts', nextView: 'advanced', ...advancedRouteQuery(query), resume }))
}

async function showField(field: string) {
  if (field === 'add-first' || field === 'add-second') return edit(field === 'add-first' ? 'first' : 'second')
  settings.value = true
  await nextTick()
  uni.pageScrollTo({ selector: '#' + field, duration: 0 })
}

function copyBirthPlace() {
  location.value = { ...firstBirth.value.site }
}
function resetLocation() {
  if (isReturn.value) returnLocation.value = undefined
  else relocationLocation.value = undefined
}

function swapMembers() {
  if (!primary.value || !partner.value) return
  const [a, b] = [primary.value.id, partner.value.id]
  const [first, second] = [firstEdit.value, secondEdit.value]
  selected.value = b
  secondSelected.value = a
  firstEdit.value = second
  secondEdit.value = first
}

async function calculate() {
  if (blocked.value || !primary.value || pending.value || loading.value || loadFailure.value) return
  calculationFailure.value = undefined
  const first = basisId ? { profile_id: primary.value.id } : {
    ...chartSite(firstBirth.value.site), ...chartBirthInput(profile.value!, firstBirth.value), profile_id: primary.value.id,
  }
  const second = isPair.value && partner.value
    ? basisId ? { profile_id: partner.value.id }
      : { ...chartSite(secondBirth.value.site), ...chartBirthInput(other.value!, secondBirth.value), profile_id: partner.value.id }
    : undefined
  const targetSite = useLocation.value ? chartSite(location.value) : undefined
  const input = {
    method: method.value, first, second, source_reading_id: basisId,
    target_date: useDate.value ? target.value : undefined,
    window_days: isReturn.value ? Number(windowDays.value) : undefined,
    location: targetSite ? { ...targetSite, timezone: location.value.timezone.trim() } : undefined,
    house_system: house.value, zodiac: zodiac.value, orb: Number(orb.value), extras: extras.value, node_type: node.value,
  }
  const payload = JSON.stringify(input)
  const requested = draftKey.value
  const owner = identity.value?.id
  const revision = ++calculationRevision
  const isCurrent = () => revision === calculationRevision && requested === draftKey.value && identity.value?.id === owner
  if (last?.payload !== payload) last = { payload, key: requestId() }
  pending.value = true
  try {
    const entry = await performReading('advanced-astro', input, last.key, undefined, undefined, owner)
    if (!isCurrent()) return
    if (!entry.advanced) throw new Error('Missing advanced chart result')
    reading.value = entry
    saving.value = false
    saveError.value = ''
    calculatedKey.value = requested
    origin.value = false
    selectedPlanet.value = ''
    if (!entry.advanced.chart?.planets.some(body => body.id === focusedPlanet.value)) focusedPlanet.value = ''
    highlighted.value = undefined
    pane.value = 'chart'
    evidence.value = false
    showChart.value = false
    if (uni.getWindowInfo().windowWidth < 900) {
      await nextTick()
      if (isCurrent()) uni.pageScrollTo({ selector: '#advanced-result-anchor', duration: 0 })
    }
  } catch (cause) {
    if (isCurrent()) calculationFailure.value = failure(cause, 'calculate')
  }
  finally { if (revision === calculationRevision) pending.value = false }
}

async function retryEqual() {
  house.value = 'equal'
  await nextTick()
  void calculate()
}

function selectChart(original: boolean) {
  origin.value = original
  selectedPlanet.value = ''
  highlighted.value = undefined
}

async function save() {
  const entry = reading.value
  if (!entry || entry.saved || saving.value) return
  saving.value = true
  saveError.value = ''
  try {
    if (await updateReading(entry.id, { saved: true }) && reading.value?.id === entry.id)
      reading.value = { ...entry, saved: true }
  } catch (cause) {
    if (reading.value?.id === entry.id) saveError.value = apiMessage(cause)
  } finally { if (reading.value?.id === entry.id) saving.value = false }
}

function nextInput() {
  const data = output.value
  const route = advancedDestination(data?.method, data?.members[0]?.id, data?.members[1]?.id)
  return { ...route, query: { ...route.query, from: 'advanced-record', basis: source, date: data?.settings.target_date || undefined,
    house: data?.settings.house_system, zodiac: data?.settings.zodiac, orb: data ? String(data.settings.orb) : undefined,
    extras: data?.settings.extras ? '1' : undefined, node: data?.settings.node_type } }
}
const guide = computed(() => {
  const r=output.value, h=headline.value
  if (!r || !h) return
  return chartGuide(r.method,r,{id:source,summary:h.conclusion,action:h.action,scope:h.context,
    indices:{period:r.details.periods?.findIndex(p=>p.active) ?? -1}})
})
</script>

<template>
  <view class="content-width stack advanced-workspace">
    <view v-if="unavailable" class="panel stack advanced-panel">
      <view class="advanced-status-title"><AppIcon name="chart" /><text class="panel-head">时空盘与马盘 A/B</text></view>
      <text class="gold">暂不开放</text>
      <text>时空盘的候选口径使用两个出生时刻的中点和球面地点中点。相距接近反足时需要指定参考地点。时空盘和马盘还需确认采用的流派、A/B 方向及用例。</text>
      <view class="actions">
        <NavLink class="btn" :to="advancedDestination('composite', props.query.id, props.query.second)">查看组合盘</NavLink>
        <NavLink class="btn" :to="destination('charts', 'match-astro', { id: props.query.id, second: props.query.second })">查看双方比较盘</NavLink>
      </view>
    </view>
    <view v-else-if="!live || loading || loadFailure || (source && !output)" class="panel stack advanced-panel advanced-status">
      <view class="advanced-status-title"><AppIcon name="chart" /><text class="panel-head">{{ source && !props.query.method ? '进阶星盘记录' : activeMethod.label }}</text></view>
      <template v-if="!live">
        <text class="gold">当前未开放</text>
        <text>此版本暂未连接星历服务。</text>
        <NavLink class="btn" :to="destination('explore', 'collection', { id: 'astrology' })">查看专业星盘</NavLink>
      </template>
      <template v-else-if="loadFailure">
        <text class="gold" role="alert">{{ loadFailure.message }}</text>
        <button v-if="loadFailure.action === 'login'" class="btn primary" @tap="login">登录后继续</button>
        <NavLink v-else-if="loadFailure.action === 'records'" class="btn" :to="destination('account', 'records')">查看体验记录</NavLink>
        <button v-else class="btn" @tap="load(true)">重新读取</button>
      </template>
      <text v-else role="status">{{ source ? '正在读取盘面…' : '正在读取出生档案…' }}</text>
    </view>
    <view v-else class="advanced-layout" :class="{ 'has-current-result': currentResult, 'snapshot-layout': !!source }">
      <view v-if="!source" class="panel stack advanced-panel advanced-settings">
        <view class="advanced-purposes" aria-label="选盘用途">
          <button v-for="item in advancedGroups" :key="item.label" class="advanced-purpose chip" :class="{ selected: group === item }"
            :aria-pressed="group === item" role="button" tabindex="0"
            @tap="selectGroup(item)" @keydown.enter.prevent="selectGroup(item)" @keydown.space.prevent="selectGroup(item)">
            {{ item.label }}
          </button>
        </view>
        <view v-if="methodOptions.length > 1" class="chips advanced-methods" aria-label="计算方法">
          <button v-for="item in methodOptions" :key="item.value" class="chip" :class="{ selected: method === item.value }"
            :aria-pressed="method === item.value" role="button" tabindex="0"
            @tap="method = item.value" @keydown.enter.prevent="method = item.value" @keydown.space.prevent="method = item.value">{{ item.label }}</button>
        </view>
        <view class="stack advanced-status">
          <view class="advanced-status-title"><AppIcon name="chart" /><text class="panel-head">{{ activeMethod.label }}</text></view>
          <text v-if="primary" class="small">{{ primary.name }}{{ isPair && partner ? ' × ' + partner.name : '' }}{{ useDate ? ' · ' + target : '' }}</text>
          <text v-if="basis" class="gold small">沿用原快照 · {{ basis.synastry ? '双人比较' : basis.natal ? '西洋本命盘' : '进阶盘' }}</text>
          <text v-if="inputLocation" class="muted small">{{ isReturn ? '返照地点 · ' : '重置地点 · ' }}{{ inputLocation }}</text>
          <template v-if="calculationFailure">
            <text class="gold" role="alert">{{ calculationFailure.message }}</text>
            <button v-if="calculationFailure.action === 'equal'" class="btn" @tap="retryEqual">改用等宫制计算</button>
            <button v-else-if="calculationFailure.action === 'login'" class="btn primary" @tap="login">登录后继续</button>
            <button v-else-if="calculationFailure.action === 'reload'" class="btn" @tap="load(true)">重新读取档案</button>
            <button v-else-if="calculationFailure.action === 'edit'" class="btn" @tap="showField(calculationFailure.field || 'advanced-fields')">{{ calculationFailure.field === 'advanced-date' ? '调整日期或范围' : '检查排盘资料' }}</button>
            <button v-else class="btn primary advanced-calculate" @tap="calculate">重试计算</button>
          </template>
          <template v-else-if="blocked">
            <text role="status">待补资料 · {{ blocked.message }}</text>
            <NavLink v-if="basisId && blocked.field.startsWith('advanced-') && ['advanced-first', 'advanced-second'].includes(blocked.field)"
              class="btn" :to="advancedDestination(method, primary?.id, partner?.id)">用当前档案补齐后排盘</NavLink>
            <button v-else class="btn primary" @tap="showField(blocked.field)">{{ blocked.field === 'add-first' ? '添加出生档案' : blocked.field === 'add-second' ? '添加成员 B' : blocked.field === 'advanced-location' ? '填写地点' : '补充排盘资料' }}</button>
          </template>
          <template v-else>
            <text role="status">{{ pending ? '正在计算…' : calculatedKey === draftKey ? '已生成盘面' : '可以计算盘面' }}</text>
            <button class="btn primary advanced-calculate" role="button" tabindex="0" :disabled="pending"
              @tap="calculate" @keydown.enter.prevent="calculate" @keydown.space.prevent="calculate">{{ calculatedKey === draftKey ? '重新计算' : '计算盘面' }}</button>
          </template>
        </view>
        <button class="advanced-settings-toggle action-button" role="button" tabindex="0" :aria-expanded="settings"
          @tap="settings = !settings" @keydown.enter.prevent="settings = !settings" @keydown.space.prevent="settings = !settings">
          <text class="panel-head">排盘资料</text><text class="gold small">{{ settings ? '收起' : '展开' }}</text>
        </button>
        <view v-if="settings" id="advanced-fields" class="stack">
          <view class="actions">
            <NavLink class="link" :to="comparisonTarget">双人比较盘</NavLink>
            <button class="link" @tap="rules = true">方法说明</button>
          </view>
          <view v-if="basis && primary" class="stack birthplace">
            <text class="field-label">原快照出生资料</text>
            <view v-for="(member, index) in (isPair && partner ? [frozenFirst, frozenSecond] : [frozenFirst])" :key="member?.id" class="stack">
              <text class="gold">{{ isPair ? (index === 0 ? 'A · ' : 'B · ') : '' }}{{ member?.name }}</text>
              <text class="muted small">{{ member?.chart.local_time ? advancedTime(member.chart.local_time) : (member?.chart.local_date || '') + ' · 时刻未知' }} · {{ member?.chart.place || timeZoneLabel(member?.chart.timezone) }}</text>
            </view>
            <button v-if="isPair && partner" class="link" @tap="swapMembers">互换 A / B</button>
          </view>
          <view v-else-if="savedProfiles.length" id="advanced-first" class="stack birthplace">
            <BirthProfilePicker :model-value="profile?.id || ''" :items="savedProfiles" :label="isPair ? '成员 A' : '出生档案'" allow-add :show-manage="false" @add="edit('first')" @update:model-value="selectMember('first', $event)" />
            <text v-if="profile" class="muted small">{{ profile.date }}</text>
            <ChartBirthFields v-if="profile" :key="profile.id" v-model="firstBirth" :profile="profile" />
          </view>
          <template v-if="primary">
            <view v-if="isPair && !basis" id="advanced-second" class="stack birthplace">
              <BirthProfilePicker :model-value="other?.id || ''" :items="alternatives" label="成员 B" allow-add :show-manage="false"
                @add="edit('second')" @update:model-value="selectMember('second', $event)" />
              <text v-if="other" class="muted small">{{ other.date }}</text>
              <ChartBirthFields v-if="other" :key="other.id" v-model="secondBirth" :profile="other" />
              <button v-if="other" class="link" @tap="swapMembers">互换 A / B</button>
            </view>
            <view v-if="useDate" id="advanced-date" class="stack">
              <DateField v-model="target" :label="isReturn ? '当地搜索起始日' : '目标日期（出生地）'" start="1901-01-01" end="2099-12-31" />
              <view class="actions"><button class="link" @tap="targetOverride = undefined">恢复原目标日期</button></view>
              <view v-if="isReturn"><text class="field-label">搜索天数</text><input v-model="windowDays" aria-label="搜索天数" class="field advanced-window" type="number" maxlength="3" /></view>
            </view>
            <view v-if="useLocation" id="advanced-location" class="stack birthplace">
              <ChartPlaceField v-model="location" worldwide :label="isReturn ? '返照地点' : '重置地点'" />
              <view class="actions">
                <button class="link" :disabled="!chartSite(firstBirth.site)" @tap="copyBirthPlace">{{ isReturn ? '改用出生地点返照' : '用出生地点对照' }}</button>
                <button class="link" @tap="resetLocation">恢复原地点</button>
              </view>
            </view>
            <SelectField v-model="house" label="宫位制" :options="houseSystems" />
            <SelectField v-model="zodiac" label="黄道制" :options="[{ value: 'tropical', label: '回归黄道' }, { value: 'sidereal', label: '恒星黄道 · 拉希里岁差' }]" />
            <view id="advanced-options"><text class="field-label">相位容许度（°）</text><input v-model="orb" class="field" type="digit" /></view>
            <view class="switch-row"><text>包含凯龙星与北交点</text><AppSwitch label="包含凯龙星与北交点" :checked="extras" @change="extras = $event" /></view>
            <SelectField v-if="extras" v-model="node" label="交点类型" :options="[{ value: 'true', label: '真北交点' }, { value: 'mean', label: '平均北交点' }]" />
          </template>
        </view>
      </view>

      <view v-if="output && headline" class="panel stack advanced-panel advanced-result">
        <view id="advanced-result-anchor" class="page-scroll-anchor" aria-hidden="true" />
        <text v-if="!currentResult" class="notice">待重算 · 当前展示上一次的{{ output.title }}。</text>
        <text v-if="source" class="muted small">历史快照 · 参数取生成时存档</text>
        <text class="gold small">{{ output.title }} · {{ output.members.map(member => member.name).join(' × ') }}</text>
        <text class="panel-head advanced-title">{{ headline.conclusion }}</text>
        <text class="advanced-context">{{ headline.context }}</text>
        <text v-if="headline.secondaryContext" class="advanced-context">{{ headline.secondaryContext }}</text>
        <text class="advanced-observation">{{ headline.action }}</text>
        <view class="actions">
          <ResultQuestion v-if="reading?.online" :reading-id="reading.id" role-id="report" :scope="output.title" />
          <button class="btn advanced-evidence-trigger" aria-haspopup="dialog" role="button" tabindex="0"
            @tap="evidence = true" @keydown.enter.prevent="evidence = true" @keydown.space.prevent="evidence = true">怎么算</button>
          <button v-if="chart" class="btn" :aria-expanded="showChart" @tap="showChart = !showChart">
            {{ showChart ? '收起盘面与星体' : '查看盘面与星体' }}
          </button>
        </view>
        <view v-if="chart && showChart" class="stack advanced-chart">
          <view v-if="output.method === 'relocation'" class="chips">
            <button class="chip" :class="{ selected: !origin }" @tap="selectChart(false)">重置盘</button>
            <button class="chip" :class="{ selected: origin }" @tap="selectChart(true)">原本命盘</button>
          </view>
          <view class="chips advanced-legend"><text class="gold">星体</text><text v-if="chart.cusps.length" class="muted">宫位线</text><text class="advanced-aspects">相位线</text></view>
          <AstroWheel class="advanced-wheel" :planets="chart.planets" :cusps="chart.cusps" :ascendant="chart.ascendant"
            :midheaven="chart.midheaven" :aspects="chart.aspects" :highlight="highlighted"
            :selection="focusedPlanet ? { id: focusedPlanet } : undefined" @planet="inspectPlanet" />
          <text v-if="chart.ascendant != null && chart.midheaven != null" class="small">
            上升 {{ degreeText(chart.ascendant, 3) }} · 天顶 {{ degreeText(chart.midheaven, 3) }}
          </text>
          <text v-if="chart.local_time" class="muted small">{{ advancedTime(chart.local_time) }} · {{ timeZoneLabel(chart.timezone) }}</text>
          <text class="muted small">{{ outputHouse }} · {{ output.settings.zodiac === 'sidereal' ? '恒星黄道 · 拉希里岁差' : '回归黄道' }}</text>
          <button class="link" :aria-expanded="pane === 'data'" @tap="pane = pane === 'data' ? 'chart' : 'data'">
            {{ pane === 'data' ? '收起星体数据' : '查看星体数据' }}
          </button>
          <view v-if="pane === 'data'" id="advanced-parameter-tabs" class="chips" aria-label="进阶盘参数分类">
            <button v-for="item in natalTables" :key="item.id" class="chip" :class="{ selected: table === item.id }"
              :aria-pressed="table === item.id" @tap="selectTable(item.id)">{{ item.name }}</button>
          </view>
          <NatalDetails v-if="pane === 'data' || selectedPlanet" :chart="chart" :pane="pane === 'data' ? 'data' : 'evidence'" :table="table"
            :selection="selectedPlanet" :focus="focusedPlanet" :context="output.title" :evidence-label="output.title + '依据'"
            :empty-houses="output.method === 'composite' ? '短弧中点未形成有序的十二宫，本次只列可确定的四轴。' : undefined"
            @inspect="inspectPlanet" @mark="highlighted = $event" />
        </view>
        <view class="actions">
          <button class="btn" :disabled="saving || reading?.saved" @tap="save">{{ reading?.saved ? '已保存' : '保存盘面' }}</button>
          <NavLink v-if="source" class="link" :to="nextInput()">用原资料复算</NavLink>
          <template v-else>
            <button class="link advanced-edit-result" @tap="showField('advanced-fields')">调整排盘资料</button>
            <NavLink v-if="reading" class="link" :to="destination('account', 'result', { id: reading.id })">打开体验记录</NavLink>
          </template>
        </view>
        <text v-if="saveError" class="error" role="alert">{{ saveError }}</text>
      </view>
      <view v-else class="panel stack advanced-panel advanced-result">
        <text class="panel-head">{{ activeMethod.label }}</text>
        <text>{{ activeMethod.description }}</text>
        <button class="link" @tap="rules = true">查看全部计算方法</button>
      </view>
    </view>

    <DetailDialog v-if="evidence && output" :title="output.title + '怎么算'" category="本次排盘依据"
      return-label="返回盘面" @close="evidence = false">
      <AdvancedMethodEvidence :key="reading?.id" :result="output" />
      <InterpretationPanel :document="guide" button-only label="对照这次所用的时段与盘位" />
    </DetailDialog>

    <DetailDialog v-if="rules" title="进阶盘计算口径" category="排盘参数" return-label="返回进阶盘" @close="rules = false">
      <view class="stack">
        <view v-for="item in advancedMethods" :key="item.value" class="stack advanced-rule">
          <text class="gold">{{ item.label }}</text><text>{{ item.description }}</text>
        </view>
        <view class="stack advanced-rule">
          <text class="gold">时空盘、马盘 A/B · 暂不开放</text>
          <text>时空盘可按两个出生时刻的中点与球面地点中点建立，反足地点须另定参考点。流派、A/B 方向与用例确认后再开放。</text>
          <view class="actions">
            <NavLink class="link" :to="advancedDestination('composite', profile?.id, other?.id)" @tap="rules = false" @click="rules = false">打开组合盘</NavLink>
            <NavLink class="link" :to="comparisonTarget" @tap="rules = false" @click="rules = false">打开双方比较盘</NavLink>
          </view>
        </view>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.advanced-layout { display: grid; grid-template-columns: minmax(240px, .65fr) minmax(0, 1fr); gap: 16px; align-items: start; }
.advanced-layout.snapshot-layout { grid-template-columns: minmax(0, 760px); justify-content: center; }
.advanced-panel { min-width: 0; border-color: #c8a36e71; background: #25192f; box-shadow: inset 0 1px #f5d8a425, 0 12px 28px #12091c60; }
.advanced-status { justify-items: start; gap: 6px; }
.advanced-status-title { display: flex; align-items: center; gap: 8px; }
.advanced-status-title .app-icon { flex: none; width: 26px; height: 26px; }
.advanced-settings-toggle {
  display: flex; justify-content: space-between; align-items: center; color: inherit; background: transparent;
  margin: 0; padding: 5px 0; min-height: var(--control-height); text-align: left; gap: 10px;
}
.advanced-title { color: #fff2d3; font: 700 clamp(22px, 3vw, 36px)/1.3 var(--serif); }
.advanced-purposes { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 5px; }
.advanced-purpose.chip { display: flex; align-items: center; justify-content: center; margin: 0; padding: 3px 5px; min-height: var(--control-height); font-size: 13px; }
.advanced-methods { gap: 4px; }
.advanced-methods .chip { min-height: var(--control-height); margin: 0; }
.advanced-context { color: #efdfed; overflow-wrap: anywhere; }
.advanced-observation { padding: 6px 9px; border-left: 2px solid #b89067; }
.advanced-result { position: relative; }
.birthplace, .advanced-rule { padding: 10px 0; border-block-end: 1px solid #c4a27c46; }
.advanced-aspects { color: #d2b5e3; }
.advanced-legend { gap: 14px; font-size: 12px; }
.advanced-legend text::before { display: inline-block; content: ''; background: currentColor; width: 13px; height: 2px; margin: 0 4px 3px 0; }
.advanced-legend .gold::before { height: 7px; width: 7px; border-radius: 50%; margin-block-end: 1px; }
@media (max-width: 899px) {
  .advanced-layout, .advanced-layout.snapshot-layout { display: flex; flex-direction: column; align-items: stretch; gap: 10px; }
  .advanced-layout.has-current-result .advanced-result { order: -1; }
  .advanced-panel { padding: 11px; gap: 7px; }
}
</style>
