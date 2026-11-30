<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import AppSwitch from '../../components/AppSwitch.vue'
import DataTable from '../../components/DataTable.vue'
import DateField from '../../components/DateField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import ProfileRequired from '../../features/account/ProfileRequired.vue'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import { birthInput } from '../../features/account/birth'
import { defaultProfile, refreshBirthProfiles, savedProfiles, type BirthProfile } from '../../features/account/state'
import { signById } from '../../features/catalog/zodiac'
import { advancedDestination, advancedMethods } from '../../features/charts/advancedAstro'
import { birthCities, degreeText, houseSystems, type AstroAspect } from '../../features/charts/astro'
import { fetchReading, performReading, updateReading, type Reading } from '../../features/divination/records'
import { apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'
import { dateKey } from '../../shared/storage'
import AstroWheel from './AstroWheel.vue'
import NatalDetails from './NatalDetails.vue'

const props = defineProps<{ query: Query }>()
const source = props.query.snapshot
const method = ref(advancedMethods.find(item => item.value === props.query.method)?.value || 'composite')
const selected = ref(props.query.id || '')
const secondSelected = ref(props.query.second || '')
const profile = computed(() => savedProfiles.value.find(item => item.id === selected.value) || defaultProfile.value)
const alternatives = computed(() => savedProfiles.value.filter(item => item.id !== profile.value?.id))
const other = computed(() => alternatives.value.find(item => item.id === secondSelected.value)
  || (alternatives.value.length === 1 ? alternatives.value[0] : undefined))
const isPair = computed(() => method.value === 'composite')
const isReturn = computed(() => method.value === 'solar-return' || method.value === 'lunar-return')
const useLocation = computed(() => isReturn.value || method.value === 'relocation')
const useDate = computed(() => !isPair.value && method.value !== 'relocation')
const needs = computed(() => !profile.value || (isPair.value && !alternatives.value.length))
const methodOptions = advancedMethods.map(item => ({ value: item.value, label: item.label }))
const description = computed(() => advancedMethods.find(item => item.value === (reading.value?.advanced?.method || method.value))?.description)

const firstSite = reactive({ place: '', longitude: '', latitude: '' })
const secondSite = reactive({ place: '', longitude: '', latitude: '' })
const location = reactive({ place: '', longitude: '', latitude: '', timezone: '' })
const target = ref(dateKey())
const windowDays = ref(method.value === 'lunar-return' ? '30' : '370')
const house = ref('placidus')
const zodiac = ref('tropical')
const orb = ref('6')
const extras = ref(false)
const node = ref('true')
const pending = ref(false)
const saving = ref(false)
const ready = ref(false)
const error = ref('')
const unavailable = props.query.method === 'methods'
const rules = ref(false)
const settings = ref(true)
const reading = shallowRef<Reading>()
const pane = ref('chart')
const origin = ref(false)
const selectedPlanet = ref('')
const highlighted = shallowRef<AstroAspect>()
let last: { payload: string; key: string } | undefined

function loadSite(site: typeof firstSite, item?: BirthProfile) {
  const city = item?.city || ''
  const coordinates = birthCities[city.trim().replace(/市$/, '')]
  site.place = city
  site.longitude = (item?.longitude ?? coordinates?.[0])?.toString() || ''
  site.latitude = coordinates?.[1].toString() || ''
}

watch(() => profile.value?.id, () => { loadSite(firstSite, profile.value) }, { immediate: true })
watch(() => other.value?.id, () => { loadSite(secondSite, other.value) }, { immediate: true })
watch(method, () => {
  windowDays.value = method.value === 'lunar-return' ? '30' : '370'
  error.value = ''
})
const output = computed(() => reading.value?.advanced)
const outputHouse = computed(() => houseSystems.find(item => item.value === output.value?.settings.house_system)?.label)
const chart = computed(() => origin.value ? output.value?.members[0]?.chart : output.value?.chart)
const periods = computed(() => output.value?.details.periods || [])
const active = computed(() => periods.value.find(period => period.active))
const activeSub = computed(() => active.value?.subperiods?.find(period => period.active))
const subperiodIndex = ref(-1)
const subperiods = computed(() => periods.value[subperiodIndex.value]?.subperiods || [])
const canRun = computed(() => profile.value?.time && (!isPair.value || other.value?.time))
const isNightTable = computed(() => output.value?.method === 'firdaria')
const shortTime = (value: string) => value.replace('T', ' ').replace(/\.\d+/, '')
const chartTime = (value: string) => value.replace('T', ' ').replace(/\.(\d{3})\d+/, '.$1')
const longitudeText = (value: number | undefined) => value == null ? '—' : value.toFixed(6) + '°'
const relocatedAngles = computed(() => {
  const moved = output.value?.chart
  const current = output.value?.members[0]?.chart
  if (!moved || !current || output.value?.method !== 'relocation') return []
  return [
    ['上升', longitudeText(current.ascendant ?? undefined), longitudeText(moved.ascendant ?? undefined)],
    ['天顶', longitudeText(current.midheaven ?? undefined), longitudeText(moved.midheaven ?? undefined)],
    ...moved.cusps.map((value, index) => ['第 ' + (index + 1) + ' 宫', longitudeText(current.cusps[index]), longitudeText(value)]),
  ]
})

onMounted(async () => {
  if (unavailable) return
  if (!live) { ready.value = true; return }
  try {
    await restoreIdentity()
    if (source) {
      reading.value = await fetchReading(source)
      if (!reading.value?.advanced) error.value = '找不到这份进阶星盘。'
      selectPeriod()
    } else await refreshBirthProfiles()
  } catch (cause) { error.value = apiMessage(cause) }
  finally { ready.value = true }
})

function edit(slot: 'first' | 'second', id?: string) {
  const target = advancedDestination(method.value, profile.value?.id, other.value?.id)
  void openChartProfileEditor(target, slot, savedId => {
    if (slot === 'first') selected.value = savedId
    else secondSelected.value = savedId
  }, id)
}

function copyBirthPlace() {
  const item = profile.value
  if (!item) return
  Object.assign(location, firstSite, { timezone: birthInput(item.date, item.time, item.timezone).timezone })
}

function coordinates(site: typeof firstSite) {
  const latitude = site.latitude.trim() ? Number(site.latitude) : NaN
  const longitude = site.longitude.trim() ? Number(site.longitude) : NaN
  if (!Number.isFinite(latitude) || !Number.isFinite(longitude) || Math.abs(latitude) >= 90 || Math.abs(longitude) > 180) return
  return { place: site.place, longitude, latitude }
}

function selectPeriod() {
  subperiodIndex.value = Math.max(0, periods.value.findIndex(period => period.active))
}

async function calculate() {
  if (!canRun.value || !profile.value || pending.value) return
  error.value = ''
  const first = coordinates(firstSite)
  const second = isPair.value && other.value ? coordinates(secondSite) : undefined
  const targetSite = useLocation.value ? coordinates(location) : undefined
  if (!first || (isPair.value && !second) || (useLocation.value && (!targetSite || !location.timezone.trim()))) {
    error.value = '请填齐所需坐标及时区。纬度在 ±90° 之间，经度在 ±180° 内。'
    return
  }
  const limit = Number(orb.value)
  if (!Number.isFinite(limit) || limit < 1 || limit > 10) {
    error.value = '相位容许度须在 1° 至 10° 之间。'
    return
  }
  const days = Number(windowDays.value)
  if (isReturn.value && (!Number.isInteger(days) || days < 1 || days > (method.value === 'lunar-return' ? 33 : 370))) {
    error.value = method.value === 'lunar-return' ? '月返搜索范围为 1–33 日。' : '日返搜索范围为 1–370 日。'
    return
  }
  const input = {
    method: method.value, first: { ...first, profile_id: profile.value.id },
    second: second && other.value ? { ...second, profile_id: other.value.id } : undefined,
    target_date: useDate.value ? target.value : undefined,
    window_days: isReturn.value ? days : undefined,
    location: targetSite ? { ...targetSite, timezone: location.timezone.trim() } : undefined,
    house_system: house.value, zodiac: zodiac.value, orb: limit, extras: extras.value, node_type: node.value,
  }
  const payload = JSON.stringify(input)
  if (last?.payload !== payload) last = { payload, key: requestId() }
  pending.value = true
  try {
    const entry = await performReading('advanced-astro', input, last.key)
    if (!entry.advanced) return
    reading.value = entry
    origin.value = false
    selectedPlanet.value = ''
    highlighted.value = undefined
    pane.value = 'chart'
    selectPeriod()
    if (uni.getWindowInfo().windowWidth < 900) {
      await nextTick()
      uni.pageScrollTo({ selector: '#advanced-result', duration: 0 })
    }
  } catch (cause) { error.value = apiMessage(cause) }
  finally { pending.value = false }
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
  try {
    if (await updateReading(entry.id, { saved: true }) && reading.value?.id === entry.id)
      reading.value = { ...entry, saved: true }
  } catch (cause) { error.value = apiMessage(cause) }
  finally { saving.value = false }
}

function nextInput() {
  const data = output.value
  return advancedDestination(data?.method, data?.members[0]?.id, data?.members[1]?.id)
}
</script>

<template>
  <view class="content-width stack advanced-workspace">
    <view v-if="unavailable" class="panel stack advanced-panel">
      <text class="panel-head">时空盘与马盘 A/B</text>
      <text class="gold">暂不开放</text>
      <text>时空盘的候选口径使用 UTC 时间平均和球面地点中点。相距接近反足时需要指定参考地点。时空盘和马盘还需确认采用的流派、A/B 方向及用例。</text>
      <NavLink class="btn" :to="advancedDestination('composite')">查看组合盘</NavLink>
    </view>
    <view v-else-if="!live || !ready || (source && !output)" class="panel stack">
      <text role="status">{{ !live ? '连接星历服务后可计算进阶星盘。' : error || '正在读取盘面…' }}</text>
      <NavLink v-if="source && error && !identity" class="btn" :to="destination('login', undefined, { nextView: 'result', id: source })">登录后回看</NavLink>
    </view>
    <view v-else class="advanced-layout" :class="{ 'has-output': !!output, 'snapshot-layout': !!source }">
      <view v-if="!source" class="panel stack advanced-panel advanced-settings">
        <button class="advanced-settings-toggle" :aria-expanded="settings" @tap="settings = !settings">
          <text class="panel-head">进阶盘设置</text><text class="gold small">{{ settings ? '收起' : '展开' }}</text>
        </button>
        <view v-if="settings" class="stack">
          <SelectField v-model="method" label="盘型" :options="methodOptions" />
          <button class="link" @tap="rules = true">查看计算口径</button>
          <ProfileRequired v-if="needs" :pair="isPair" :add="() => edit(isPair && !!profile ? 'second' : 'first')" />
          <template v-else>
            <view class="stack birthplace">
              <BirthProfilePicker :model-value="profile?.id || ''" :items="savedProfiles" :label="isPair ? '成员 A' : '出生档案'" @update:model-value="selected = $event" />
              <button v-if="!profile?.time" class="btn" @tap="edit('first', profile?.id)">补充出生时刻</button>
              <text class="muted small">{{ profile?.date }} · {{ profile?.time || '时刻待补' }} · {{ profile?.city || '自填出生地' }}</text>
              <view class="cols-2">
                <view><text class="field-label">出生地经度{{ isPair ? ' · A' : '' }}</text><input v-model="firstSite.longitude" class="field advanced-origin-lon" maxlength="16" placeholder="东正西负" /></view>
                <view><text class="field-label">出生地纬度{{ isPair ? ' · A' : '' }}</text><input v-model="firstSite.latitude" class="field advanced-origin-lat" maxlength="16" placeholder="北正南负" /></view>
              </view>
            </view>
            <view v-if="isPair" class="stack birthplace">
              <BirthProfilePicker :model-value="other?.id || ''" :items="alternatives" label="成员 B" @update:model-value="secondSelected = $event" />
              <button v-if="other && !other.time" class="btn" @tap="edit('second', other.id)">补充 B 的出生时刻</button>
              <text v-if="other" class="muted small">{{ other.date }} · {{ other.time || '时刻待补' }} · {{ other.city || '自填出生地' }}</text>
              <view v-if="other" class="cols-2">
                <view><text class="field-label">出生地经度 · B</text><input v-model="secondSite.longitude" class="field advanced-second-lon" maxlength="16" placeholder="东正西负" /></view>
                <view><text class="field-label">出生地纬度 · B</text><input v-model="secondSite.latitude" class="field advanced-second-lat" maxlength="16" placeholder="北正南负" /></view>
              </view>
            </view>
            <DateField v-if="useDate" v-model="target" :label="isReturn ? '当地搜索起始日' : '目标日期（出生地）'" start="1901-01-01" end="2099-12-31" />
            <view v-if="isReturn"><text class="field-label">搜索天数</text><input v-model="windowDays" class="field advanced-window" type="number" maxlength="3" /></view>
            <view v-if="useLocation" class="stack birthplace">
              <text class="panel-head">{{ isReturn ? '返回地点' : '新地点' }}</text>
              <button class="link" @tap="copyBirthPlace">使用出生地点</button>
              <view><text class="field-label">地点名称</text><input v-model="location.place" class="field advanced-place" placeholder="可选" maxlength="80" /></view>
              <view><text class="field-label">地点时区（IANA）</text><input v-model="location.timezone" class="field advanced-zone" placeholder="如 Asia/Tokyo" maxlength="64" /></view>
              <view class="cols-2">
                <view><text class="field-label">地点经度</text><input v-model="location.longitude" class="field advanced-location-lon" maxlength="16" placeholder="东正西负" /></view>
                <view><text class="field-label">地点纬度</text><input v-model="location.latitude" class="field advanced-location-lat" maxlength="16" placeholder="北正南负" /></view>
              </view>
            </view>
            <SelectField v-model="house" label="宫位制" :options="houseSystems" />
            <SelectField v-model="zodiac" label="黄道制" :options="[{ value: 'tropical', label: '回归黄道' }, { value: 'sidereal', label: '恒星黄道 · Lahiri' }]" />
            <view><text class="field-label">相位容许度（°）</text><input v-model="orb" class="field" type="digit" /></view>
            <view class="switch-row"><text>包含凯龙星与北交点</text><AppSwitch label="包含凯龙星与北交点" :checked="extras" @change="extras = $event" /></view>
            <SelectField v-if="extras" v-model="node" label="交点类型" :options="[{ value: 'true', label: '真北交点' }, { value: 'mean', label: '平均北交点' }]" />
            <button class="btn primary advanced-calculate" :disabled="!canRun || pending" @tap="calculate">{{ pending ? '正在计算…' : '计算盘面' }}</button>
          </template>
          <text v-if="error" class="error" role="alert">{{ error }}</text>
        </view>
      </view>

      <view id="advanced-result" class="panel stack advanced-panel advanced-result">
        <template v-if="output">
          <text class="panel-head advanced-title">{{ output.title }}</text>
          <text class="small gold">{{ output.convention }} · {{ output.version }}</text>
          <text v-if="method !== output.method && !source" class="notice">当前展示上一次的{{ output.title }}。计算后更新为所选盘型。</text>
          <text class="small muted">{{ outputHouse }} · {{ output.settings.zodiac === 'sidereal' ? '恒星黄道 · Lahiri' : '回归黄道' }}</text>
          <text v-if="output.settings.target_date" class="small">目标日期 {{ output.settings.target_date }}</text>
          <text v-if="output.details.houses_defined === false" class="notice">中点宫头未能按顺序组成十二宫，盘面保留星体、上升和天顶。</text>
          <text v-if="output.details.tie_points?.length" class="notice">精确对冲取较小中点 · {{ output.details.tie_points.join('、') }}</text>
          <template v-if="chart">
            <view v-if="output.method === 'relocation'" class="chips">
              <button class="chip" :class="{ selected: !origin }" @tap="selectChart(false)">重置盘</button>
              <button class="chip" :class="{ selected: origin }" @tap="selectChart(true)">原本命盘</button>
            </view>
            <view class="chips advanced-legend"><text class="gold">星体</text><text class="muted">宫位线</text><text class="advanced-aspects">相位线</text></view>
            <AstroWheel class="advanced-wheel" :planets="chart.planets" :cusps="chart.cusps" :ascendant="chart.ascendant" :aspects="chart.aspects" :highlight="highlighted" @planet="selectedPlanet = $event" />
            <text v-if="chart.ascendant != null && chart.midheaven != null" class="small">上升 {{ degreeText(chart.ascendant, 3) }} · 天顶 {{ degreeText(chart.midheaven, 3) }}</text>
            <text v-if="chart.local_time" class="muted small">{{ chartTime(chart.local_time) }} · {{ chart.timezone }} · {{ chart.place || '指定坐标' }}</text>
            <text v-if="chart.utc" class="muted small">UTC {{ chartTime(chart.utc) }}</text>
          </template>
          <template v-if="periods.length">
            <text v-if="output.details.sect" class="muted small">{{ output.details.sect }} · 本命太阳高度 {{ longitudeText(output.details.solar_altitude) }}</text>
            <text class="panel-head">{{ active ? (active.house ? '第 ' + active.house + ' 宫 · ' + active.ruler : active.ruler + ' 主段') : '目标日期已超出首个 75 年周期' }}</text>
            <text v-if="active" class="muted small">{{ shortTime(active.start) }} 至 {{ shortTime(active.end) }}</text>
            <text v-if="activeSub" class="gold small">{{ activeSub.ruler }} 子段 · {{ shortTime(activeSub.start) }} 至 {{ shortTime(activeSub.end) }}</text>
          </template>
          <view class="actions">
            <button class="btn primary" :disabled="saving || reading?.saved" @tap="save">{{ reading?.saved ? '已保存' : '保存盘面' }}</button>
            <button class="btn" @tap="rules = true">计算口径</button>
            <NavLink v-if="source" class="btn" :to="nextInput()">按当前档案新建</NavLink>
            <NavLink v-else-if="reading" class="link" :to="destination('account', 'result', { id: reading.id })">打开体验记录</NavLink>
          </view>
          <text v-if="error" class="error" role="alert">{{ error }}</text>
        </template>
        <template v-else>
          <text class="panel-head">{{ methodOptions.find(option => option.value === method)?.label }}</text>
          <text class="muted">{{ description }}</text>
        </template>
      </view>

      <view v-if="output" class="panel stack advanced-panel advanced-inspector">
        <template v-if="periods.length">
          <text class="panel-head">{{ isNightTable ? '法达主段' : '十二宫小限' }}</text>
          <DataTable :headings="isNightTable ? ['主星', '年数', '起始', '截止'] : ['周岁', '宫位与星座', '守护星', '起始', '截止']"
            :rows="periods.map(item => isNightTable
              ? [item.ruler + (item.active ? ' · 当前' : ''), item.years || 0, shortTime(item.start), shortTime(item.end)]
              : [item.age || 0, '第 ' + item.house + ' 宫 · ' + signById(item.sign || '').name, item.ruler + (item.active ? ' · 当前' : ''), item.start, item.end])" />
          <template v-if="isNightTable">
            <SelectField :model-value="String(subperiodIndex)" label="查看子段" :options="periods.map((period, index) => ({ value: String(index), label: period.ruler + '主段' }))"
              @update:model-value="subperiodIndex = Number($event)" />
            <DataTable v-if="subperiods.length" :headings="['子段主星', '起始', '截止']"
              :rows="subperiods.map(item => [item.ruler + (item.active ? ' · 当前' : ''), shortTime(item.start), shortTime(item.end)])" />
            <text v-else class="muted small">交点主段无子段。</text>
          </template>
        </template>
        <template v-else-if="chart">
          <view class="chips">
            <button class="chip" :class="{ selected: pane === 'chart' }" @tap="pane = 'chart'">计算依据</button>
            <button class="chip" :class="{ selected: pane === 'data' }" @tap="pane = 'data'">星体数据</button>
          </view>
          <NatalDetails v-if="pane === 'data' || selectedPlanet" :chart="chart" :pane="pane === 'data' ? 'data' : 'evidence'"
            :selection="selectedPlanet" :evidence-label="output.title + '证据'" @inspect="selectedPlanet = $event" @mark="highlighted = $event" />
          <template v-if="pane === 'chart'">
            <template v-if="output.details.body">
              <text>{{ output.details.body }} · 本命 {{ longitudeText(output.details.birth_degree) }} · 返回 {{ longitudeText(output.details.return_degree) }}</text>
              <text class="muted small">黄经差 {{ output.details.residual }}°</text>
              <text class="muted small">UTC 搜索窗 {{ output.details.window_start }} 至 {{ output.details.window_end }}（截止时刻除外）</text>
            </template>
            <template v-if="output.details.ephemeris_utc">
              <text>经过 {{ output.details.elapsed_days }} 天，映射 {{ output.details.mapped_days?.toFixed(6) }} 个星历日</text>
              <text class="muted small">星历时刻 {{ shortTime(output.details.ephemeris_utc) }} UTC</text>
              <text>{{ output.details.houses_basis }}</text>
              <text v-if="output.details.solar_arc != null">正向真太阳弧 +{{ degreeText(output.details.solar_arc, 6) }}</text>
            </template>
            <template v-if="output.method === 'relocation'">
              <text>原地与重置地宫位</text>
              <text class="muted small">重置地点 {{ output.settings.location?.place || '自填坐标' }} · {{ output.settings.location?.latitude }} / {{ output.settings.location?.longitude }}</text>
              <DataTable :headings="['宫位或四轴', '原盘', '重置盘']" :rows="relocatedAngles" />
            </template>
          </template>
        </template>
        <template v-if="pane === 'chart'">
          <view v-for="person in output.members" :key="person.id" class="stack birthplace advanced-source">
            <text class="gold">{{ person.name }} · 本命档案</text>
            <text v-if="person.chart.local_time">{{ chartTime(person.chart.local_time) }} · {{ person.chart.timezone }}</text>
            <text class="muted small">{{ person.chart.place || '自填出生地' }} · 纬度 {{ person.chart.latitude }}° · 经度 {{ person.chart.longitude }}°</text>
          </view>
        </template>
      </view>
    </view>

    <DetailDialog v-if="rules" title="进阶盘计算口径" category="排盘参数" return-label="返回进阶盘" @close="rules = false">
      <view class="stack">
        <view v-for="item in advancedMethods" :key="item.value" class="stack advanced-rule">
          <text class="gold">{{ item.label }}</text><text>{{ item.description }}</text>
        </view>
        <view class="stack advanced-rule">
          <text class="gold">时空盘、马盘 A/B · 暂不开放</text>
          <text>时空盘可按 UTC 时间平均与球面地点中点建立，反足地点须另定参考点。流派、A/B 方向与用例确认后再开放。</text>
        </view>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.advanced-layout { display:grid; grid-template-columns:minmax(230px,.55fr) minmax(0,1fr); gap:16px; align-items:start; }
.advanced-layout.has-output { grid-template-columns:minmax(200px,.6fr) minmax(0,1fr) minmax(260px,.95fr); }
.advanced-layout.snapshot-layout.has-output { grid-template-columns:1.15fr minmax(290px,1fr); }
.advanced-panel { min-width:0; border-color:#c8a36e71; background:radial-gradient(ellipse at 13% 0%, #57395186, transparent 64%), #22162dda; box-shadow:inset 0 1px #f5d8a425, 0 16px 40px #12091c82; }
.advanced-settings-toggle { display:flex; justify-content:space-between; align-items:center; color:inherit; background:transparent; margin:0; padding:0; text-align:left; gap:10px; }
.advanced-title { font:700 clamp(26px,3vw,38px)/1.2 var(--serif); text-shadow:0 2px 10px #0d0715; }
.birthplace,.advanced-rule { padding:10px 0; border-block-end:1px solid #c4a27c46; }
.advanced-source { gap:5px; overflow-wrap:anywhere; }
.advanced-aspects { color:#d2b5e3; }
.advanced-legend { gap:14px; font-size:12px; }
.advanced-legend text::before { display:inline-block; content:''; background:currentColor; width:13px; height:2px; margin:0 4px 3px 0; }
.advanced-legend .gold::before { height:7px; width:7px; border-radius:50%; margin-block-end:1px; }
@media (max-width: 899px) {
  .advanced-layout,.advanced-layout.has-output,.advanced-layout.snapshot-layout.has-output { display:flex; flex-direction:column; align-items:stretch; }
  .advanced-inspector { order:1; }
}
</style>
