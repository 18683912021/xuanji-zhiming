<script setup lang="ts">
import { computed, nextTick, onMounted, ref, shallowRef, watch } from 'vue'
import DateField from '../../components/DateField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { holdLoginDraft } from '../../features/account/authFlow'
import { clockOccurrences, deviceTimezone } from '../../features/account/birth'
import { defaultProfile } from '../../features/account/state'
import { aspectGlyphs, astroGlyphs, degreeText, type TransitAspect, type TransitEvent, type TransitResult } from '../../features/charts/astro'
import { aspectReading } from './astroKnowledge'
import { fetchReading, loadReadingSummaries, performReading, updateReading, type Reading } from '../../features/divination/records'
import { api, apiMessage, identity, live, requestId, requireVisitor, restoreIdentity } from '../../shared/api'
import { destination, go, type Query } from '../../shared/navigation'
import { dateKey, offsetDate } from '../../shared/storage'
import AstroWheel from './AstroWheel.vue'

const props = defineProps<{ query: Query }>()
type Input = { natal_id?: string; instant?: string; local?: string; timezone: string; fold?: number; days: number; orb?: number }
type View = 'active' | 'upcoming' | 'positions'
const natalId = ref(props.query.natal || '')
const isPersonal = props.query.personal === '1'
const date = ref(dateKey())
const time = ref('12:00')
const timezone = ref(deviceTimezone())
const fold = ref('')
const orb = ref('3')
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
const mark = shallowRef<{ first: string; second: string; transit: boolean }>()
let generation = 0
let last: { signature: string; key: string } | undefined

const phaseLabels = { applying: '入相', exact: '精确', separating: '出相', stationary: '接近停滞' }
const active = computed(() => chart.value?.active || [])
const incoming = computed(() => chart.value?.upcoming || [])
const samplePlanets = computed(() => chart.value?.natal?.planets || chart.value?.moving || [])
const names = computed(() => Object.fromEntries((chart.value?.moving || []).map(item => [item.id, item.name])))
const baseNames = computed(() => Object.fromEntries((chart.value?.natal?.planets || []).map(item => [item.id, item.name])))
const selectedPlanet = computed(() => {
  const choice = movingSelection.value
  if (!choice) return
  return (choice.moving || !chart.value?.natal ? chart.value?.moving : chart.value.natal.planets)?.find(item => item.id === choice.id)
})
const natalChoices = computed(() => isPersonal ? options.value : [{ value: '', label: '仅查看天象' }, ...options.value])
const nextOptions = [{ value: '1', label: '接下来 24 小时' }, { value: '3', label: '接下来 3 天' }, { value: '7', label: '接下来 7 天' }]
const settingsChanged = computed(() => {
  const item = chart.value
  return !!item && (
    date.value !== item.local.slice(0, 10) || time.value !== item.local.slice(11, 16)
    || timezone.value.trim() !== item.timezone || natalId.value !== (item.natal_id || '') || Number(orb.value) !== item.orb
  )
})

function setMoment(result: TransitResult) {
  date.value = result.local.slice(0, 10)
  time.value = result.local.slice(11, 16)
  timezone.value = result.timezone
  orb.value = String(result.orb)
  natalId.value = result.natal_id || ''
}

function displayedTime(value: string) {
  try {
    const parts = new Intl.DateTimeFormat('en-CA', { timeZone: chart.value?.timezone, hourCycle: 'h23',
      year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit' }).formatToParts(new Date(value))
    const get = (name: string) => parts.find(item => item.type === name)?.value
    return [get('year'), get('month'), get('day')].join('-') + ' ' + [get('hour'), get('minute'), get('second')].join(':')
  } catch { return value.slice(0, 19).replace('T', ' ') + ' UTC' }
}

function accept(result: TransitResult, input?: Input) {
  chart.value = result
  submitted.value = input
  saved.value = undefined
  setMoment(result)
}

async function calculate(instant?: string, days = 0, keepMark = false) {
  if (!live || (isPersonal && !natalId.value)) return
  const revision = ++generation
  pending.value = true
  error.value = ''
  if (!keepMark) mark.value = undefined
  const value: Input = {
    natal_id: natalId.value || undefined,
    instant: instant || undefined,
    local: instant ? undefined : date.value + 'T' + time.value + ':00',
    timezone: timezone.value.trim(),
    fold: fold.value === '' || instant ? undefined : Number(fold.value),
    days, orb: Number(orb.value),
  }
  try {
    const owner = await requireVisitor()
    if (revision !== generation) return
    const result = await api<TransitResult>('/readings/astro-transit/preview', { method: 'POST', body: value })
    if (revision !== generation || identity.value?.id !== owner.id) return
    accept(result, value)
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
  const valid = details.flatMap(item => item.status === 'fulfilled' && item.value?.natal?.ascendant != null ? [item.value] : [])
  options.value = valid.map(item => ({ value: item.id, label: [
    item.natal?.place || '本命盘', item.natal?.local_date || item.date,
  ].join(' · ') }))
  if (isPersonal && !natalId.value) {
    const profile = props.query.profile || defaultProfile.value?.id
    const own = profile ? valid.find(item => item.snapshot?.configuration.profile_id === profile) : undefined
    if (own) natalId.value = own.id
  }
}

watch(() => identity.value?.id, (next, before) => {
  if (!before || next === before) return
  generation++
  pending.value = false
  natalId.value = ''
  options.value = []
  chart.value = undefined
  submitted.value = undefined
  saved.value = undefined
  mark.value = undefined
  activeSelection.value = undefined
  movingSelection.value = undefined
  void optionsLoad().catch(cause => { error.value = apiMessage(cause) })
})
onMounted(async () => {
  if (!live) return
  await optionsLoad().catch(cause => { error.value = apiMessage(cause) })
  if (props.query.snapshot) {
    try {
      const item = await fetchReading(props.query.snapshot)
      if (!item?.transit) { error.value = '找不到这份行运快照。'; return }
      accept(item.transit)
      saved.value = item
    } catch (cause) { error.value = apiMessage(cause) }
    return
  }
  if (!isPersonal || natalId.value) await calculate(new Date().toISOString())
})

function selectNatal(value: string) {
  natalId.value = value
  view.value = value ? 'active' : 'positions'
  const instant = chart.value?.utc || new Date().toISOString()
  void calculate(instant)
}

function step(days: number) {
  date.value = offsetDate(date.value, days)
  fold.value = ''
  void calculate(undefined, view.value === 'upcoming' ? Number(futureDays.value) : 0)
}

function selectView(next: View) {
  view.value = next
  if (next === 'upcoming' && chart.value?.days !== Number(futureDays.value))
    void calculate(chart.value?.utc, Number(futureDays.value))
}

function inspect(item: TransitAspect | TransitEvent) {
  activeSelection.value = item
  mark.value = { first: item.first, second: item.second, transit: true }
}

async function focusChart() {
  activeSelection.value = undefined
  chartShown.value = true
  await nextTick()
  uni.pageScrollTo({ selector: '#transit-wheel', duration: 0 })
}

function atEvent() {
  const item = activeSelection.value
  if (!item || !('exact_at' in item)) return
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
</script>

<template>
  <view class="content-width stack">
    <view v-if="!live" class="panel transit-panel">连接星历服务后即可查看实时天象和行运。</view>
    <template v-else>
      <view class="panel transit-panel transit-clock">
        <view class="stack">
          <text class="panel-head">{{ chart?.natal || isPersonal ? '本命盘行运' : '实时天象' }}</text>
          <text v-if="chart" class="gold">{{ chart.local.slice(0, 16).replace('T', ' ') }} · {{ chart.timezone }}</text>
          <text v-if="chart" class="muted small">UTC {{ chart.utc.slice(0, 19).replace('T', ' ') }} · {{ chart.zodiac === 'sidereal' ? '恒星黄道 · Lahiri' : '回归黄道' }}</text>
        </view>
        <view class="actions">
          <button class="btn" :disabled="pending || !chart" @tap="step(-1)">上一日</button>
          <button class="btn" :disabled="pending || !chart" @tap="step(1)">下一日</button>
          <button class="btn" :disabled="pending || (isPersonal && !natalId)" @tap="calculate(new Date().toISOString())">回到现在</button>
          <button class="link" @tap="settings = !settings">{{ settings ? '收起时间与本命盘' : '选择时间与本命盘' }}</button>
        </view>
      </view>
      <view v-if="settings || (!chart && !pending)" class="panel stack transit-panel">
        <SelectField :model-value="natalId" label="本命盘快照" :options="natalChoices" @update:model-value="selectNatal" />
        <text v-if="isPersonal && !natalId" class="muted">请选择自己的本命盘。出生日期盘需要补齐时刻和地点后再计算。</text>
        <NavLink v-if="!natalId" class="link" :to="destination('charts', 'astro', { id: query.profile })">排一张本命盘</NavLink>
        <view class="cols-2">
          <DateField v-model="date" label="当地日期" start="1901-01-01" end="2099-12-31" />
          <DateField v-model="time" label="当地时间" mode="time" />
        </view>
        <view class="cols-2">
          <view><text class="field-label">显示时区（IANA）</text><input v-model="timezone" class="field transit-zone" maxlength="64" placeholder="Asia/Shanghai" /></view>
          <view v-if="natalId"><text class="field-label">相位容许度（°）</text><input v-model="orb" class="field" type="digit" /></view>
        </view>
        <SelectField v-model="fold" label="夏令时回拨（时刻重复时）" :options="clockOccurrences" />
        <view class="actions">
          <button class="btn primary" :disabled="pending || (isPersonal && !natalId)" @tap="calculate()">查看所选时刻</button>
          <button v-if="chart && timezone.trim() !== chart.timezone" class="btn" :disabled="pending" @tap="calculate(chart.utc, chart.days)">按新时区显示同一瞬间</button>
        </view>
      </view>
      <text v-if="error" role="alert" class="notice error">{{ error }}</text>
      <text v-if="pending" role="status" class="notice">正在计算星体位置与相位…</text>
      <template v-if="chart">
        <text v-if="settingsChanged" class="notice">已修改查询条件，当前展示上一次计算结果。</text>
        <view class="transit-layout" :class="{ 'wheel-first': chartShown }">
          <view id="transit-wheel" class="panel stack transit-panel transit-visual">
            <text class="panel-head">{{ chart.natal ? '本命与行运双盘' : '地心黄道天象图' }}</text>
            <text v-if="chart.natal" class="muted small">暖金 · 本命星体　浅紫 · 行运星体</text>
            <AstroWheel :planets="samplePlanets" :ascendant="chart.natal?.ascendant" :cusps="chart.natal?.cusps"
              :transit="chart.natal ? chart.moving : undefined" :highlight="mark" @planet="(id, moving) => movingSelection = { id, moving }" />
            <view class="actions">
              <button v-if="submitted || saved" class="btn" :disabled="saving || pending || saved?.saved" @tap="save">{{ saved?.saved ? '已保存' : '保存快照' }}</button>
              <NavLink v-if="saved" class="btn" :to="destination('ai', 'new', { role: 'astrologer', source: saved.id })">用这份行运追问</NavLink>
              <NavLink v-if="chart.natal_id" class="link" :to="destination('charts', 'astro', { snapshot: chart.natal_id })">查看源本命盘</NavLink>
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
              <button v-for="body in chart.moving" :key="body.id" class="row-link transit-row" @tap="movingSelection = { id: body.id, moving: true }">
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
              <text v-if="chart.days" class="muted small">搜索至 {{ chart.window_end.slice(0, 16).replace('T', ' ') }} · {{ chart.timezone }}</text>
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

  <DetailDialog v-if="activeSelection && chart" :title="names[activeSelection.first] + '与本命' + baseNames[activeSelection.second] + ' · ' + activeSelection.name"
    category="行运相位证据" return-label="返回相位列表" @close="activeSelection = undefined">
    <view class="stack">
      <text class="gold">标准 {{ activeSelection.angle }}° · 实测 {{ activeSelection.separation?.toFixed(4) }}°</text>
      <text>偏差 {{ activeSelection.orb.toFixed(6) }}° · 容许度 {{ chart.orb }}°</text>
      <text v-if="'phase' in activeSelection">{{ phaseLabels[activeSelection.phase] }} · 本命盘版本 {{ chart.natal_version }}</text>
      <text v-else>精确时刻 {{ displayedTime(activeSelection.exact_at) }} · {{ chart.timezone }}<text v-if="activeSelection.retrograde"> · 行运体逆行</text></text>
      <text class="muted small">依据为两颗星体的黄经最短角距。相位状态比较该时刻前后的角度偏差。</text>
      <text>{{ aspectReading(activeSelection.angle) }}</text>
      <button v-if="'exact_at' in activeSelection" class="btn primary" @tap="atEvent">查看这一刻的盘面</button>
      <button v-else class="btn" @tap="focusChart">定位盘面</button>
      <NavLink class="link" :to="destination('today', 'calendar', { date: 'exact_at' in activeSelection ? displayedTime(activeSelection.exact_at).slice(0, 10) : chart.local.slice(0, 10), timezone: chart.timezone })">查看对应日期的历法</NavLink>
    </view>
  </DetailDialog>

  <DetailDialog v-if="selectedPlanet" :title="selectedPlanet.name + '的位置'" category="星历证据" return-label="返回盘面" @close="movingSelection = undefined">
    <view class="stack">
      <text class="gold">地心黄经 {{ selectedPlanet.longitude != null ? degreeText(selectedPlanet.longitude, 4) : '—' }}</text>
      <text>{{ selectedPlanet.retrograde ? '逆行' : '顺行' }}<text v-if="selectedPlanet.speed != null"> · {{ selectedPlanet.speed.toFixed(6) }}° / 日</text></text>
      <text class="muted small">{{ chart?.ephemeris_version }}</text>
    </view>
  </DetailDialog>
</template>

<style scoped>
.transit-clock { display:flex; justify-content:space-between; align-items:center; gap:14px; flex-wrap:wrap; }
.transit-panel { border-color:#c8a36e71; background:radial-gradient(ellipse at 15% 0%, #57395186, transparent 65%), #22162de3; box-shadow:inset 0 1px #f5d8a425, 0 16px 40px #12091c82; }
.transit-layout { display:grid; grid-template-columns:minmax(0,1.35fr) minmax(0,1fr); align-items:start; gap:16px; }
.transit-list { display:flex; flex-direction:column; min-width:0; max-height:63vh; overflow:auto; gap:7px; }
.transit-row { display:flex; flex:0 0 auto; align-items:center; justify-content:space-between; width:100%; min-height:44px; padding:9px 11px; margin:0; text-align:left; gap:10px; line-height:1.5; font-size:14px; color:#f0eaf6; background:#271a33; border:1px solid #9b748438; border-radius:8px; }
.transit-row:hover { background:#3c2946; border-color:#c7a16983; }
.transit-row .gold { white-space:nowrap; }
.transit-timeline { gap:5px; }
@media (max-width: 767px) {
  .transit-layout { grid-template-columns:minmax(0,1fr); }
  .transit-visual { order:1; }
  .wheel-first .transit-visual { order:-1; }
  .transit-list { max-height:none; }
}
</style>
