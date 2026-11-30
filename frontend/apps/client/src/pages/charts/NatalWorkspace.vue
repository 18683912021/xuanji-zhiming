<script setup lang="ts">
import { computed, nextTick, onMounted, ref, shallowRef, watch } from 'vue'
import AppSwitch from '../../components/AppSwitch.vue'
import DateField from '../../components/DateField.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import ProfileRequired from '../../features/account/ProfileRequired.vue'
import { holdLoginDraft } from '../../features/account/authFlow'
import { birthInput, clockOccurrences } from '../../features/account/birth'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import { defaultProfile, refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { birthCities, degreeText, houseSystems, type AstroAspect, type NatalResult } from '../../features/charts/astro'
import { advancedDestination } from '../../features/charts/advancedAstro'
import { lunarDateToSolar } from '../../features/charts/bazi'
import { fetchReading, performReading, updateReading, type Reading } from '../../features/divination/records'
import { ApiError, api, apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { destination, go, type Query } from '../../shared/navigation'
import AstroWheel from './AstroWheel.vue'
import NatalDetails from './NatalDetails.vue'

const props = defineProps<{ query: Query; defaults?: { zodiac: string; house: string; extras: boolean; orb: string } }>()
const sample = props.query.sample === '1'
const source = props.query.snapshot
const selected = ref(props.query.id || '')
const profile = computed(() => savedProfiles.value.find(item => item.id === selected.value) || defaultProfile.value)
const clock = ref('')
const birthDate = ref('')
const timezone = ref('Asia/Shanghai')
const occurrence = ref('')
const place = ref('')
const latitude = ref('')
const longitude = ref('')
const zodiac = ref(props.defaults?.zodiac === '恒星黄道' ? 'sidereal' : 'tropical')
const house = ref(houseSystems.find(item => item.label === props.defaults?.house)?.value || 'placidus')
const extras = ref(Boolean(props.defaults?.extras))
const node = ref('true')
const orb = ref(props.defaults?.orb || '6')
const onlyDate = ref(false)
const expanded = ref(!source)
const pending = ref(false)
const saving = ref(false)
const error = ref('')
const highLatitude = ref(false)
const pane = ref('chart')
const detailPlanet = ref('')
const highlighted = shallowRef<AstroAspect>()
const result = shallowRef<{ chart: NatalResult; reading?: Reading; input?: string }>()
let last: { fingerprint: string; key: string } | undefined
const cities = [{ value: '', label: '自填坐标' }, ...Object.keys(birthCities).map(value => ({ value, label: value }))]
const zodiacOptions = [{ value: 'tropical', label: '回归黄道' }, { value: 'sidereal', label: '恒星黄道 · Lahiri' }]
const nodeOptions = [{ value: 'true', label: '真北交点' }, { value: 'mean', label: '平均北交点' }]
const panes = [{ id: 'chart', name: '盘面' }, { id: 'data', name: '数据' }, { id: 'meaning', name: '解读' }]

function chooseCity(name: string) {
  place.value = name
  const coords = birthCities[name]
  if (coords) {
    longitude.value = String(coords[0])
    latitude.value = String(coords[1])
  }
}

watch(() => profile.value?.id, () => {
  const item = profile.value
  if (!item || source) return
  birthDate.value = item.date
  clock.value = item.time
  occurrence.value = item.occurrence || ''
  timezone.value = birthInput(item.date, item.time, item.timezone).timezone
  place.value = item.city || ''
  const coordinates = birthCities[place.value.replace(/市$/, '')]
  latitude.value = coordinates ? String(coordinates[1]) : ''
  longitude.value = item.longitude != null ? String(item.longitude) : coordinates ? String(coordinates[0]) : ''
  onlyDate.value = !item.time
}, { immediate: true })

const usesDate = computed(() => onlyDate.value || !clock.value.trim())
const settingsKey = computed(() => JSON.stringify([
  profile.value?.id, birthDate.value, clock.value, onlyDate.value, timezone.value, occurrence.value,
  place.value, latitude.value, longitude.value, zodiac.value, house.value, extras.value, node.value, orb.value,
]))
const oldResult = computed(() => result.value?.input && result.value.input !== settingsKey.value)
const chart = computed(() => result.value?.chart)
const currentId = computed(() => result.value?.reading?.id)

function applySaved(chart: NatalResult, reading: Reading) {
  const config = reading.snapshot?.configuration
  const stored = config?.birth
  const storedDate = stored ? [stored.year, stored.month, stored.day].map(value => String(value).padStart(2, '0')).join('-') : ''
  birthDate.value = chart.local_date || (stored?.calendar === 'lunar' ? lunarDateToSolar(storedDate, stored.leap_month) : storedDate) || ''
  clock.value = chart.local_time?.slice(11, chart.time_precision === 'second' ? 19 : 16) || stored?.birth_time?.slice(0, 8) || ''
  timezone.value = chart.timezone || config?.timezone || 'Asia/Shanghai'
  occurrence.value = stored?.fold == null ? '' : String(stored.fold)
  place.value = chart.place || ''
  latitude.value = (chart.latitude ?? config?.latitude)?.toString() || ''
  longitude.value = (chart.longitude ?? config?.longitude)?.toString() || ''
  zodiac.value = chart.zodiac
  house.value = chart.house_system || 'placidus'
  node.value = chart.node_type || 'true'
  orb.value = (chart.orb ?? config?.orb ?? 6).toString()
  extras.value = chart.planets.length > 10
  onlyDate.value = chart.mode === 'date'
  result.value = { chart, reading, input: settingsKey.value }
}

onMounted(async () => {
  if (!live) return
  await restoreIdentity()
  if (source) {
    try {
      if (!identity.value) return
      const previous = await fetchReading(source)
      if (previous?.natal) applySaved(previous.natal, previous)
      else error.value = '找不到这份本命盘快照。'
    } catch (cause) { error.value = apiMessage(cause) }
  } else if (sample) {
    pending.value = true
    try { result.value = { chart: await api<NatalResult>('/astro/example') } }
    catch (cause) { error.value = apiMessage(cause) }
    finally { pending.value = false }
  } else await refreshBirthProfiles().catch(cause => { error.value = apiMessage(cause) })
})

function editProfile(id?: string) {
  void openChartProfileEditor(destination('charts', 'astro', { id }), 'first', value => { selected.value = value }, id)
}

function coordinate(value: string) {
  return value.trim() ? Number(value) : undefined
}

async function calculate() {
  if (pending.value || !live || (!profile.value && !source)) return
  error.value = ''
  highLatitude.value = false
  if (!birthDate.value || (!usesDate.value && !/^\d{2}:\d{2}(:\d{2})?$/.test(clock.value.trim()))) {
    error.value = '请选择出生日期，出生时刻使用 HH:mm 或 HH:mm:ss。'
    return
  }
  const east = coordinate(longitude.value)
  const north = coordinate(latitude.value)
  if (!usesDate.value && (east == null || north == null || !Number.isFinite(east) || !Number.isFinite(north)
    || Math.abs(east) > 180 || Math.abs(north) >= 90)) {
    error.value = '请填写有效的经纬度。经度在 ±180° 内，纬度在 ±90° 之间。'
    return
  }
  const limit = coordinate(orb.value)
  if (limit == null || !Number.isFinite(limit) || limit < 1 || limit > 10) {
    error.value = '相位容许度需要在 1° 至 10° 之间。'
    return
  }
  const lunar = !source && profile.value?.date === birthDate.value ? profile.value?.lunarBirth : undefined
  const birth = birthInput(lunar?.date || birthDate.value, usesDate.value ? '' : clock.value.trim(), timezone.value.trim(),
    lunar ? 'lunar' : 'solar', lunar?.leap, occurrence.value)
  const input = {
    birth, time_precision: usesDate.value ? undefined : clock.value.trim().length > 5 ? 'second' : 'minute',
    profile_id: source ? undefined : profile.value?.id,
    longitude: usesDate.value ? undefined : east, latitude: usesDate.value ? undefined : north,
    zodiac: zodiac.value, house_system: house.value, orb: limit, extras: extras.value, node_type: node.value, place: place.value,
  }
  const fingerprint = JSON.stringify(input)
  const currentSettings = settingsKey.value
  if (last?.fingerprint !== fingerprint) last = { fingerprint, key: requestId() }
  pending.value = true
  try {
    const reading = await performReading('astro', input, last.key)
    if (!reading.natal) return
    result.value = { chart: reading.natal, reading, input: currentSettings }
    pane.value = 'chart'
    if (uni.getWindowInfo().windowWidth < 768) {
      expanded.value = false
      await nextTick()
      uni.pageScrollTo({ selector: '#natal-result', duration: 0 })
    }
  } catch (cause) {
    highLatitude.value = cause instanceof ApiError && cause.code === 'high_latitude_house_system'
    error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}

async function save() {
  const entry = result.value
  const reading = entry?.reading
  if (!entry || !reading || saving.value || reading.saved) return
  if (identity.value?.is_guest) {
    const resume = holdLoginDraft({ kind: 'save-reading' })
    return void go(destination('login', undefined, { nextView: 'result', id: reading.id, resume }))
  }
  saving.value = true
  error.value = ''
  try {
    if (await updateReading(reading.id, { saved: true }) && currentId.value === reading.id)
      result.value = { ...entry, reading: { ...reading, saved: true } }
  } catch (cause) { error.value = apiMessage(cause) }
  finally { saving.value = false }
}

function showEqual() {
  house.value = 'equal'
  void calculate()
}
</script>

<template>
  <view class="content-width stack">
    <view v-if="!live" class="panel stack"><text class="panel-head">西洋本命盘</text><text class="muted">连接星历服务后即可计算本命盘。</text></view>
    <template v-else>
      <view v-if="!profile && !sample && !source" class="panel stack natal-panel">
        <ProfileRequired :add="editProfile" :sample="() => go(destination('charts', 'astro', { sample: '1' }))" />
        <text v-if="error" class="error">{{ error }}</text>
      </view>
      <view v-else class="natal-workspace" :class="{ 'with-chart': !!chart }">
        <view v-if="!sample" class="panel stack natal-panel natal-settings">
          <button class="natal-toggle" @tap="expanded = !expanded" :aria-expanded="expanded"><text class="panel-head">出生资料与设置</text><text class="gold small">{{ expanded ? '收起' : '展开' }}</text></button>
          <view v-if="expanded" class="stack">
            <BirthProfilePicker v-if="profile && !source" :model-value="profile.id" :items="savedProfiles" @update:model-value="selected = $event" />
            <DateField v-model="birthDate" label="出生日期（公历）" start="1901-01-01" end="2099-12-31" />
            <view><text class="field-label">出生时间（当地钟表）</text><input v-model="clock" class="field natal-clock" placeholder="例如 14:30 或 14:30:20" maxlength="8" /></view>
            <view class="switch-row"><text>仅按出生日期计算</text><AppSwitch label="仅按出生日期计算" :checked="onlyDate" @change="onlyDate = $event" /></view>
            <text v-if="usesDate" class="muted small">日期盘展示日内黄经范围。上升、宫位与精确相位需出生时刻。</text>
            <view><text class="field-label">出生时区（IANA）</text><input v-model="timezone" class="field natal-zone" placeholder="Asia/Shanghai" maxlength="64" /></view>
            <template v-if="!usesDate">
              <SelectField v-model="occurrence" label="夏令时回拨（时刻重复时）" :options="clockOccurrences" />
              <SelectField :model-value="place" label="出生城市坐标" :options="cities" placeholder="选择城市或自填" @update:model-value="chooseCity" />
              <view><text class="field-label">地点名称</text><input v-model="place" class="field" placeholder="自填地点（可选）" maxlength="80" /></view>
              <view class="cols-2">
                <view><text class="field-label">经度 · 东正西负</text><input v-model="longitude" class="field natal-lon" placeholder="-0.1278" /></view>
                <view><text class="field-label">纬度 · 北正南负</text><input v-model="latitude" class="field natal-lat" placeholder="51.5074" /></view>
              </view>
              <SelectField v-model="house" label="宫位制" :options="houseSystems" />
            </template>
            <SelectField v-model="zodiac" label="黄道制" :options="zodiacOptions" />
            <view v-if="!usesDate"><text class="field-label">相位容许度（°）</text><input v-model="orb" class="field" type="digit" /></view>
            <view class="switch-row"><text>包含凯龙星与北交点</text><AppSwitch label="包含凯龙星与北交点" :checked="extras" @change="extras = $event" /></view>
            <SelectField v-if="extras" v-model="node" label="交点类型" :options="nodeOptions" />
            <text v-if="error" class="error" role="alert">{{ error }}</text>
            <button v-if="highLatitude" class="btn" @tap="showEqual">改用等宫制计算</button>
            <button class="btn primary natal-calculate" :disabled="pending" @tap="calculate">{{ pending ? '正在排盘…' : chart ? '按当前设置重新排盘' : '计算本命盘' }}</button>
          </view>
        </view>
        <view id="natal-result" class="panel stack natal-panel natal-visual" :class="{ 'pane-data': pane !== 'chart' }">
          <text class="panel-head natal-title">{{ sample ? '伦敦 · 本命例盘' : chart?.mode === 'date' ? '出生日期盘' : '西洋本命盘' }}</text>
          <template v-if="chart">
            <text class="gold small">{{ chart.zodiac === 'sidereal' ? '恒星黄道 · Lahiri' : '回归黄道' }} · {{ chart.ephemeris_version || result?.reading?.version }}</text>
            <text v-if="chart.local_time || chart.local_date" class="muted small">{{ (chart.local_time || chart.local_date)?.replace('T', ' ') }} · {{ chart.timezone }}<text v-if="chart.place"> · {{ chart.place }}</text><text v-if="chart.time_precision === 'minute'"> · 分钟精度，以该分钟起点计算</text></text>
            <text v-if="oldResult" class="notice">设置已修改。当前仍显示上一次计算的盘面。</text>
            <text v-if="chart.mode === 'date'" class="muted">查看本地出生日期的星体位置范围。取样时段（UTC）{{ chart.utc_start }} 至 {{ chart.utc_end }}。</text>
            <template v-else>
              <view class="natal-wheel-slot"><AstroWheel :planets="chart.planets" :cusps="chart.cusps" :ascendant="chart.ascendant" :aspects="chart.aspects" :highlight="highlighted" @planet="detailPlanet = $event" /></view>
              <text v-if="chart.ascendant != null && chart.midheaven != null" class="muted small">上升 {{ degreeText(chart.ascendant) }} · 天顶 {{ degreeText(chart.midheaven) }} · UTC {{ chart.utc }}</text>
            </template>
            <view class="actions natal-actions">
              <button v-if="result?.reading" class="btn primary" :disabled="saving || result.reading.saved" @tap="save">{{ result.reading.saved ? '已保存' : '保存盘面' }}</button>
              <NavLink v-if="currentId" class="btn" :to="destination('ai', 'new', { role: 'astrologer', source: currentId })">向占星师追问</NavLink>
              <NavLink v-if="currentId && chart.mode !== 'date'" class="btn" :to="destination('charts', 'transit', { natal: currentId })">查看行运</NavLink>
              <NavLink v-if="!sample" class="btn" :to="destination('charts', 'match-astro', { id: profile?.id })">比较两份星盘</NavLink>
              <NavLink v-if="profile && !source && !sample" class="btn" :to="advancedDestination('secondary', profile.id)">进阶推运</NavLink>
              <NavLink v-if="sample" class="btn primary" :to="destination('charts', 'astro')" mode="redirect">用自己的档案排盘</NavLink>
              <NavLink class="link" :to="destination('charts', 'knowledge')">查看星盘图鉴</NavLink>
            </view>
            <text v-if="error && !expanded" class="error">{{ error }}</text>
          </template>
          <text v-else class="muted" role="status">{{ pending ? '正在读取盘面…' : error || '确认出生资料后即可排盘。' }}</text>
        </view>
        <view v-if="chart" class="panel stack natal-panel natal-inspector" :class="{ 'pane-chart': pane === 'chart' && chart.mode !== 'date' && !detailPlanet }">
          <view class="chips natal-tabs">
            <button v-for="item in panes" :key="item.id" class="chip" :class="{ selected: pane === item.id }" @tap="pane = item.id">{{ item.name }}</button>
          </view>
          <view class="natal-data-slot">
            <NatalDetails :chart="chart" :pane="pane" :selection="detailPlanet" @inspect="detailPlanet = $event" @mark="highlighted = $event" />
          </view>
        </view>
      </view>
    </template>
  </view>
</template>

<style scoped>
.natal-workspace { display:grid; grid-template-columns:minmax(230px,.55fr) minmax(0,1fr); gap:16px; align-items:start; }
.natal-workspace.with-chart { grid-template-columns:minmax(218px,.57fr) minmax(0,1fr) minmax(250px,.79fr); }
.natal-panel { border-color:#c8a36e71; background:radial-gradient(ellipse at 15% 0%, #57395186, transparent 65%), #22162dda; box-shadow:inset 0 1px #f5d8a425, 0 16px 40px #12091c82; }
.natal-title { font:700 clamp(26px,3vw,38px)/1.2 var(--serif); text-shadow:0 2px 10px #0d0715; }
.natal-toggle { margin:0; background:transparent; color:inherit; padding:0; text-align:left; display:flex; justify-content:space-between; align-items:center; gap:8px; }
.natal-tabs { flex-wrap:nowrap; overflow-x:auto; }
.natal-tabs .chip { min-width:48px; }
@media (min-width: 900px) { .natal-data-slot { max-height:68vh; overflow:auto; } }
@media (max-width: 899px) {
  .natal-workspace,.natal-workspace.with-chart { grid-template-columns:minmax(0,1fr); }
  .natal-workspace.with-chart .natal-visual { order:-2; }
  .natal-inspector { order:-1; }
  .natal-inspector.pane-chart .natal-data-slot,.natal-visual.pane-data .natal-wheel-slot { display:none; }
}
</style>
