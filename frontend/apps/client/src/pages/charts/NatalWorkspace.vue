<script setup lang="ts">
import ResultQuestion from '../../features/ai/ResultQuestion.vue'
import InterpretationPanel from '../../features/divination/InterpretationPanel.vue'
import { chartGuide } from '../../features/charts/chartInterpretation'
import { computed, nextTick, onMounted, onScopeDispose, ref, shallowRef, watch } from 'vue'
import AppSwitch from '../../components/AppSwitch.vue'
import DateField from '../../components/DateField.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import ProfileRequired from '../../features/account/ProfileRequired.vue'
import { holdLoginDraft } from '../../features/account/authFlow'
import ChartBirthFields from '../../features/charts/ChartBirthFields.vue'
import { chartBirth, chartBirthInput, chartSite, placePrecision, siteFromPayload } from '../../features/charts/chartBirth'
import { type BirthProfile } from '../../features/account/state'
import { degreeText, houseSystems, type AstroAspect, type NatalBasis, type NatalResult } from '../../features/charts/astro'
import { signById, signs } from '../../features/catalog/zodiac'
import { houses as houseTopics } from '../../features/divination/content'
import { planetSubjects } from './astroKnowledge'
import { lunarDateToSolar } from '../../features/charts/bazi'
import { fetchReading, performReading, updateReading, type Reading } from '../../features/divination/records'
import { ApiError, api, apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { destination, go, type Query } from '../../shared/navigation'
import { reportPreviewContext, reportReturn } from '../../features/ai/reportThemes'
import DetailDialog from '../../components/DetailDialog.vue'
import AstroWheel from './AstroWheel.vue'
import NatalDetails from './NatalDetails.vue'
import AstroTermNotes from './AstroTermNotes.vue'

const props = defineProps<{ query: Query; profile?: BirthProfile; checking?: boolean;
  defaults?: { zodiac: string; house: string; extras: boolean; orb: string; text: boolean } }>()
const emit = defineEmits<{ basis: [value: NatalBasis]; transit: []; add: []; sample: [] }>()
const source = props.query.snapshot
const sample = !source && props.query.sample === '1'
const profile = computed(() => props.profile)
let disposed = false
onScopeDispose(() => { disposed = true })
const draft = ref(chartBirth())
const birthDate = ref('')
const zodiac = ref(props.query.daily !== '1' && props.defaults?.zodiac === '恒星黄道' ? 'sidereal' : 'tropical')
const house = ref((props.query.daily !== '1' && houseSystems.find(item => item.label === props.defaults?.house)?.value) || 'placidus')
const extras = ref(props.query.daily !== '1' && Boolean(props.defaults?.extras))
const node = ref('true')
const orb = ref((props.query.daily !== '1' && props.defaults?.orb) || '6')
const onlyDate = ref(false)
const expanded = ref(Boolean(props.query.field) && !sample)
const pending = ref(false)
const saving = ref(false)
const error = ref('')
const highLatitude = ref(false)
const pane = ref('chart')
const detailPlanet = ref('')
const focusedPlanet = ref('')
const highlighted = shallowRef<AstroAspect>()
const zoom = ref(false)
const detailHouse = ref<number>()
const focusedHouse = ref<number>()
const result = shallowRef<{ chart: NatalResult; reading?: Reading; input?: string; config?: object }>()
let last: { fingerprint: string; key: string } | undefined
let jumpedToField = false
const zodiacOptions = [{ value: 'tropical', label: '回归黄道' }, { value: 'sidereal', label: '恒星黄道 · Lahiri' }]
const nodeOptions = [{ value: 'true', label: '真北交点' }, { value: 'mean', label: '平均北交点' }]
const panes = [{ id: 'chart', name: '盘面' }, { id: 'data', name: '星体参数' }, { id: 'meaning', name: '文字解读' }]

watch(profile, () => {
  const item = profile.value
  if (!item || source) return
  birthDate.value = item.date
  draft.value = chartBirth(item)
  onlyDate.value = false
}, { immediate: true })

const usesDate = computed(() => onlyDate.value || !draft.value.clock.trim())
const point = computed(() => chartSite(draft.value.site))
const settingsKey = computed(() => JSON.stringify([
  profile.value?.id, birthDate.value, draft.value, onlyDate.value,
  zodiac.value, house.value, extras.value, node.value, orb.value,
]))
const oldResult = computed(() => result.value?.input && result.value.input !== settingsKey.value)
const chart = computed(() => result.value?.chart)
const currentId = computed(() => result.value?.reading?.id)
const reportTarget = computed(() => currentId.value ? reportReturn(props.query, currentId.value) : undefined)
const summaryInterpretation = computed(() => {
  const body = chart.value?.planets.find(item => item.id === 'sun')
  if (!body?.sign) return '太阳星座在出生当日可能变化，可先核对出生日期的黄经范围。'
  const sign = signById(body.sign)
  const prompt = {
    火: '回想最近一次有人先提出方案，你更愿意马上试一步，还是先观望？',
    土: '回想上次把一件事做下去，哪个具体安排最帮你保持节奏？',
    风: '挑一次意见不一致的谈话，想想哪句话让双方终于说到同一个问题。',
    水: '想想最近一次你察觉气氛变了，当时哪条信息最值得再确认？',
  }[sign.element]
  return '传统占星从太阳观察' + planetSubjects.sun + '。' + (prompt || '回想一次你主动表达偏好的经历。')
})
const summary = computed(() => {
  const item = chart.value
  if (!item) return []
  const planets = ['sun', 'moon'].map(id => {
    const planet = item.planets.find(body => body.id === id)
    const ids = planet?.range?.signs || (planet?.sign ? [planet.sign] : [])
    const range = planet?.range
    return { id, label: planet?.name || '', value: ids.map(sign => signById(sign).name).join(' / ') || '待确认',
      hint: ids.length > 1 ? '出生当日可能换座' : range ? degreeText(range.from, 1) + ' 至 ' + degreeText(range.to, 1) : undefined }
  })
  if (item.ascendant != null) {
    const rising = signs[Math.floor(item.ascendant / 30)]
    planets.push({ id: 'ascendant', label: '上升', value: rising?.name || '', hint: degreeText(item.ascendant, 3) })
  } else planets.push({ id: 'ascendant', label: '上升', value: '待确认', hint: item.mode === 'date' ? '需出生时刻和地点' : '需确认出生地与宫制' })
  return planets
})
const selectedBody = computed(() => chart.value?.planets.find(body => body.id === focusedPlanet.value))
const sourceLabel = computed(() => sample ? '公开示例' : source ? '历史快照' : '本人档案')
const recalculation = computed(() => destination('charts', 'astro', {
  id: result.value?.reading?.snapshot?.configuration.profile_id || undefined,
}))
watch(result, entry => {
  if (!entry) return
  emit('basis', { chart: entry.chart, id: entry.reading?.online ? entry.reading.id : undefined,
    input: entry.config, sample, label: sample ? '伦敦例盘' : profile.value?.name })
  if (props.query.field && expanded.value && !jumpedToField) {
    jumpedToField = true
    void nextTick(() => uni.pageScrollTo({ selector: '#natal-birth-fields', offsetTop: -100, duration: 0 }))
  }
})

function applySaved(chart: NatalResult, reading: Reading) {
  const config = reading.snapshot?.configuration
  const stored = config?.birth
  const storedDate = stored ? [stored.year, stored.month, stored.day].map(value => String(value).padStart(2, '0')).join('-') : ''
  birthDate.value = chart.local_date || (stored?.calendar === 'lunar' ? lunarDateToSolar(storedDate, stored.leap_month) : storedDate) || ''
  draft.value = {
    clock: chart.local_time?.slice(11, chart.time_precision === 'second' ? 19 : 16) || stored?.birth_time?.slice(0, 8) || '',
    fold: stored?.fold == null ? '' : String(stored.fold),
    site: siteFromPayload(chartBirth().site, { ...chart, timezone: chart.timezone || config?.timezone }),
  }
  zodiac.value = chart.zodiac
  house.value = chart.house_system || 'placidus'
  node.value = chart.node_type || 'true'
  orb.value = (chart.orb ?? config?.orb ?? 6).toString()
  extras.value = chart.planets.length > 10
  onlyDate.value = chart.mode === 'date'
  result.value = { chart, reading, input: settingsKey.value }
}

async function loadSource() {
  if (!live || pending.value) return
  if (source || sample) {
    pending.value = true
    error.value = ''
    try {
      if (source) {
        await restoreIdentity()
        if (disposed) return
        if (!identity.value) { error.value = '登录原账号后可读取这份本命快照。'; return }
        const previous = await fetchReading(source)
        if (disposed) return
        if (previous?.natal) applySaved(previous.natal, previous)
        else error.value = '找不到这份本命盘快照。'
      } else {
        const example = await api<NatalResult>('/astro/example')
        if (!disposed) result.value = { chart: example }
      }
    } catch (cause) { error.value = apiMessage(cause) }
    finally { pending.value = false }
    return
  }
}
onMounted(loadSource)

watch(profile, item => {
  if (live && item && !source && !sample) void calculate(true)
}, { immediate: true, flush: 'post' })

function inspectPlanet(id: string) {
  detailPlanet.value = id
  if (id) {
    focusedPlanet.value = id
    focusedHouse.value = undefined
  }
}

function inspectHouse(index: number) {
  focusedPlanet.value = ''
  focusedHouse.value = index || undefined
  detailHouse.value = index
}

function inspectSummary(id: string) {
  if (id !== 'ascendant') { inspectPlanet(id); return }
  if (chart.value?.ascendant != null) inspectHouse(0)
  else if (!sample && !source) {
    expanded.value = true
    void nextTick(() => uni.pageScrollTo({ selector: '#natal-birth-fields', duration: 0 }))
  }
}

function coordinate(value: string) {
  return value.trim() ? Number(value) : undefined
}

async function calculate(preview = false) {
  if (pending.value || !live || (!profile.value && !source)) return
  error.value = ''
  highLatitude.value = false
  if (!birthDate.value || (!usesDate.value && !/^\d{2}:\d{2}(:\d{2})?$/.test(draft.value.clock.trim()))) {
    error.value = '请选择出生日期，出生时刻使用 HH:mm 或 HH:mm:ss。'
    return
  }
  const limit = coordinate(orb.value)
  if (limit == null || !Number.isFinite(limit) || limit < 1 || limit > 10) {
    error.value = '相位容许度需要在 1° 至 10° 之间。'
    return
  }
  const { birth, time_precision } = chartBirthInput(
    (!source && profile.value ? profile.value : { date: birthDate.value }), draft.value, birthDate.value, usesDate.value,
  )
  const input = {
    birth, time_precision, profile_id: source ? undefined : profile.value?.id,
    ...point.value, place: draft.value.site.place.trim(), planets_only: !usesDate.value && !point.value ? true : undefined,
    zodiac: zodiac.value, house_system: house.value, orb: limit, extras: extras.value, node_type: node.value,
  }
  const fingerprint = JSON.stringify(input)
  const currentSettings = settingsKey.value
  if (last?.fingerprint !== fingerprint) last = { fingerprint, key: requestId() }
  pending.value = true
  try {
    const owner = identity.value?.id
    const reading = preview ? undefined : await performReading('astro', input, last.key)
    const value = preview ? await api<NatalResult>('/readings/astro/preview', { method: 'POST', body: input }) : reading?.natal
    if (!value || disposed || currentSettings !== settingsKey.value || (owner && identity.value?.id !== owner)) return
    result.value = { chart: value, reading, input: currentSettings, config: input }
    detailPlanet.value = ''
    focusedPlanet.value = ''
    detailHouse.value = undefined
    focusedHouse.value = undefined
    highlighted.value = undefined
    pane.value = 'chart'
    if (!preview && uni.getWindowInfo().windowWidth < 768) {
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
  if (!entry || saving.value || entry.reading?.saved || (!entry.reading && !entry.config)) return
  saving.value = true
  error.value = ''
  try {
    let reading = entry.reading
    if (!reading && entry.config) {
      const fingerprint = JSON.stringify(entry.config)
      if (last?.fingerprint !== fingerprint) last = { fingerprint, key: requestId() }
      reading = await performReading('astro', entry.config, last.key)
      if (disposed || result.value !== entry) return
      result.value = { ...entry, reading }
    }
    if (!reading) return
    if (identity.value?.is_guest) {
      const resume = holdLoginDraft({ kind: 'save-reading' })
      return void go(destination('login', undefined, { nextView: 'result', id: reading.id, resume }))
    }
    if (await updateReading(reading.id, { saved: true }) && !disposed && currentId.value === reading.id)
      result.value = { ...entry, reading: { ...reading, saved: true } }
  } catch (cause) { error.value = apiMessage(cause) }
  finally { saving.value = false }
}

function showEqual() {
  house.value = 'equal'
  void calculate()
}
const guide = computed(() => {
  const c = chart.value
  if (!c) return
  const planet = Math.max(0,c.planets.findIndex(p=>p.id===focusedPlanet.value))
  return chartGuide(c.mode === 'date' ? 'astro-date' : 'astro-timed',c,{ id:currentId.value, sample, scope:sourceLabel.value, indices:{planet},
    action:c.planets[planet]?.id === 'moon' ? '回想最近一次休息，写下当时什么环境让自己放松。' : undefined })
})
</script>

<template>
  <view class="stack">
    <view v-if="!live" class="panel stack"><text class="panel-head">西洋本命盘</text><text class="muted">连接星历服务后即可计算本命盘。</text></view>
    <template v-else>
      <view v-if="!profile && !sample && !source" class="panel stack natal-panel">
        <text v-if="checking" class="muted" role="status">正在读取出生档案…</text>
        <ProfileRequired v-else :add="() => emit('add')" :sample="() => emit('sample')" />
        <text v-if="error" class="error">{{ error }}</text>
      </view>
      <view v-else class="natal-workspace" :class="{ 'with-chart': !!chart, 'snapshot-layout': !!source || sample }">
        <view v-if="!sample && !source" id="natal-birth-fields" class="panel stack natal-panel natal-settings">
          <button class="natal-toggle" @tap="expanded = !expanded" :aria-expanded="expanded"><text class="panel-head">出生资料与设置</text><text class="gold small">{{ expanded ? '收起' : '展开' }}</text></button>
          <view v-if="expanded" class="stack">
            <DateField :model-value="birthDate" label="出生日期（公历）" start="1901-01-01" end="2099-12-31"
              @update:model-value="birthDate = $event; draft.fold = ''" />
            <ChartBirthFields :key="profile?.id || source" v-model="draft" :profile="source ? undefined : profile" :field="query.field"
              :disabled="pending" :read-only-save="birthDate !== profile?.date" />
            <view v-if="draft.clock" class="switch-row"><text>仅按出生日期计算</text><AppSwitch label="仅按出生日期计算" :checked="onlyDate" @change="onlyDate = $event" /></view>
            <text v-if="usesDate" class="muted small">日期盘展示日内黄经范围。上升与宫位需要出生时刻和地点。</text>
            <view v-else-if="!point" class="stack">
              <text class="muted small">可先计算地心星体。确认出生地后可查看宫位与四轴。</text>
              <button class="link" @tap="onlyDate = true">先看出生日期盘</button>
            </view>
            <SelectField v-if="!usesDate && point" v-model="house" label="宫位制" :options="houseSystems" />
            <SelectField v-model="zodiac" label="黄道制" :options="zodiacOptions" />
            <view v-if="!usesDate"><text class="field-label">相位容许度（°）</text><input v-model="orb" class="field" type="digit" /></view>
            <view class="switch-row"><text>包含凯龙星与北交点</text><AppSwitch label="包含凯龙星与北交点" :checked="extras" @change="extras = $event" /></view>
            <SelectField v-if="extras" v-model="node" label="交点类型" :options="nodeOptions" />
            <AstroTermNotes :terms="[zodiac, usesDate ? undefined : house]" />
            <text v-if="error" class="error" role="alert">{{ error }}</text>
            <button v-if="highLatitude" class="btn" @tap="showEqual">改用等宫制计算</button>
            <button class="btn primary natal-calculate" :disabled="pending" @tap="calculate()">{{ pending ? '正在排盘…' : chart ? '按当前设置重新排盘' : '计算本命盘' }}</button>
          </view>
        </view>
        <view id="natal-result" class="panel reading-panel stack natal-panel natal-visual" :class="{ 'pane-data': pane !== 'chart' }">
          <text class="gold small">{{ sourceLabel }}</text>
          <text class="panel-head natal-title">{{ sample ? '伦敦 · 本命例盘' : profile ? profile.name + ' · 本命' : chart?.mode === 'date' ? '出生日期盘' : '西洋本命盘' }}</text>
          <template v-if="chart">
        <InterpretationPanel :document="guide" label="把本命盘放回日常生活" />
            <view class="natal-summary">
              <button v-for="item in summary" :key="item.id" class="natal-summary-item"
                @tap="inspectSummary(item.id)">
                <text class="muted small">{{ item.label }}</text><text class="gold">{{ item.value }}</text>
                <text v-if="item.hint" class="muted small">{{ item.hint }}</text>
              </button>
            </view>
            <text class="natal-meaning">{{ summaryInterpretation }}</text>
            <text class="gold small">{{ chart.zodiac === 'sidereal' ? '恒星黄道 · Lahiri' : '回归黄道' }} · {{ chart.ephemeris_version || result?.reading?.version }}</text>
            <text v-if="chart.local_time || chart.local_date" class="muted small">{{ (chart.local_time || chart.local_date)?.replace('T', ' ') }} · {{ chart.timezone }}<text v-if="chart.place"> · {{ chart.place }}</text><text v-if="chart.time_precision === 'minute'"> · 分钟精度，以该分钟起点计算</text></text>
            <text v-if="chart.place_source" class="muted small">{{ placePrecision(chart.place_source) }} {{ chart.place_source.version || '' }}</text>
            <text v-if="oldResult" class="notice">待重算 · 当前显示上一次计算的盘面。</text>
            <text v-if="chart.mode === 'date'" class="muted">查看本地出生日期的星体位置范围。取样时段（UTC）{{ chart.utc_start }} 至 {{ chart.utc_end }}。</text>
            <template v-else>
              <text v-if="chart.ascendant == null" class="muted small">目前可查地心星体和相位。确认出生地与适用宫制后可查宫位、上升和天顶。</text>
              <view class="natal-wheel-slot"><AstroWheel :planets="chart.planets" :cusps="chart.cusps" :ascendant="chart.ascendant"
                :midheaven="chart.midheaven" :aspects="chart.aspects" :highlight="highlighted"
                :selection="focusedPlanet ? { id: focusedPlanet } : undefined" :selected-house="focusedHouse"
                @planet="inspectPlanet" @house="inspectHouse" /></view>
              <view class="actions"><button class="btn" @tap="zoom = true">放大盘面</button><text class="muted small">宫头为辐射线，刑相与对冲用虚线，四轴有文字标签。</text></view>
              <text v-if="chart.ascendant != null && chart.midheaven != null" class="muted small">上升 {{ degreeText(chart.ascendant) }} · 天顶 {{ degreeText(chart.midheaven) }} · UTC {{ chart.utc }}</text>
            </template>
            <view class="actions natal-actions">
              <button v-if="result?.reading || result?.config" class="btn primary" :disabled="saving || pending || result?.reading?.saved" @tap="save">{{ result?.reading?.saved ? '已保存' : '保存盘面' }}</button>
              <NavLink v-if="reportTarget" class="btn" :to="reportTarget" mode="redirect">用这份记录看报告</NavLink>
              <ResultQuestion v-if="currentId" :reading-id="currentId" role-id="astrologer" scope="当前保存的本命盘" />
              <button v-if="chart.mode !== 'date'" class="btn" @tap="emit('transit')">查看这个本命的行运</button>
              <NavLink v-if="source" class="btn" :to="recalculation">用当前档案另排</NavLink>
              <NavLink v-if="sample" class="btn primary" :to="destination('charts', 'astro', reportPreviewContext(query))" mode="redirect">用自己的档案排盘</NavLink>
              <NavLink class="link" :to="destination('charts', 'knowledge')">查看星盘图鉴</NavLink>
            </view>
            <text v-if="error && !expanded" class="error">{{ error }}</text>
          </template>
          <template v-else>
            <text class="muted" role="status">{{ pending ? '正在读取盘面…' : error || '确认出生资料后即可排盘。' }}</text>
            <view v-if="error" class="actions">
              <button class="link" @tap="source || sample ? loadSource() : calculate(true)">重试读取</button>
              <NavLink v-if="source" class="link" :to="destination('account', 'records', { kind: 'astro' })">回体验记录</NavLink>
            </view>
          </template>
        </view>
        <view v-if="chart" class="panel reading-panel stack natal-panel natal-inspector" :class="{ 'pane-chart': pane === 'chart' && chart.mode !== 'date' && !detailPlanet }">
          <view class="chips natal-tabs">
            <button v-for="item in panes" :key="item.id" class="chip" :class="{ selected: pane === item.id }" @tap="pane = item.id">{{ item.name }}</button>
          </view>
          <button v-if="selectedBody" class="link" @tap="inspectPlanet(selectedBody.id)">当前选中 · {{ selectedBody.name }} · 查看依据</button>
          <view class="natal-data-slot">
            <NatalDetails :chart="chart" :pane="pane" :selection="detailPlanet" :focus="focusedPlanet" :focused-house="focusedHouse"
              :aspect-text="source || sample ? true : defaults?.text" @inspect="inspectPlanet" @house="inspectHouse" @mark="highlighted = $event" />
          </view>
        </view>
      </view>
    </template>
  </view>
  <DetailDialog v-if="zoom && chart" title="放大本命盘" category="本命盘" return-label="返回本命" @close="zoom = false">
    <AstroWheel :planets="chart.planets" :cusps="chart.cusps" :ascendant="chart.ascendant" :midheaven="chart.midheaven"
      :aspects="chart.aspects" :highlight="highlighted" :selection="focusedPlanet ? { id: focusedPlanet } : undefined" :selected-house="focusedHouse"
      @planet="zoom = false; inspectPlanet($event)" @house="zoom = false; inspectHouse($event)" />
  </DetailDialog>
  <DetailDialog v-if="detailHouse != null && chart" :title="detailHouse ? '第 ' + detailHouse + ' 宫' : '上升与天顶'"
    category="本命盘依据" return-label="返回本命" @close="detailHouse = undefined">
    <view class="stack">
      <text v-if="detailHouse" class="gold">宫头地心黄经 {{ degreeText(chart.cusps[detailHouse - 1], 6) }}</text>
      <text v-else-if="chart.ascendant != null && chart.midheaven != null" class="gold">
        上升 {{ degreeText(chart.ascendant, 6) }} · 天顶 {{ degreeText(chart.midheaven, 6) }}
      </text>
      <text v-if="detailHouse">{{ houseTopics[detailHouse - 1] }}是该宫在传统占星中的观察领域。</text>
      <text v-else>上升对应东方地平线与黄道的交点，天顶对应地方子午圈与黄道的上交点。</text>
      <text class="muted small">{{ houseSystems.find(item => item.value === chart?.house_system)?.label }} · {{ chart.ephemeris_version }} · 角度单位为度</text>
      <AstroTermNotes :terms="[detailHouse ? 'house:' + detailHouse : undefined, chart.house_system]" />
    </view>
  </DetailDialog>
</template>

<style scoped>
.natal-workspace { display:grid; grid-template-columns:minmax(0,1.4fr) minmax(260px,1fr); grid-template-areas:"main settings" "main inspector"; grid-template-rows:auto 1fr; gap:14px; align-items:start; }
.natal-visual { grid-area:main; min-width:0; }
.natal-settings { grid-area:settings; min-width:0; }
.natal-inspector { grid-area:inspector; min-width:0; }
.natal-summary { display:grid; grid-template-columns:repeat(auto-fit,minmax(86px,1fr)); gap:6px; }
.natal-summary-item { display:grid; text-align:left; gap:4px; background:#34263e; border:1px solid #b8905765; padding:8px; margin:0; line-height:1.4; }
.natal-meaning { line-height:1.65; }
.natal-panel { border-color:#c8a36e71; background:radial-gradient(ellipse at 15% 0%, #57395186, transparent 65%), #22162dda; box-shadow:inset 0 1px #f5d8a425, 0 16px 40px #12091c82; }
.natal-title { font:700 clamp(26px,3vw,38px)/1.2 var(--serif); text-shadow:0 2px 10px #0d0715; }
.natal-toggle { margin:0; background:transparent; color:inherit; padding:0; text-align:left; display:flex; justify-content:space-between; align-items:center; gap:8px; }
.natal-tabs { flex-wrap:nowrap; overflow-x:auto; }
.natal-tabs .chip { min-width:48px; }
@media (min-width: 900px) { .natal-data-slot { max-height:68vh; overflow:auto; } }
@media (max-width: 899px) {
  .natal-workspace { grid-template-columns:minmax(0,1fr); grid-template-areas:'main' 'settings' 'inspector'; grid-template-rows:auto; }
  .natal-inspector.pane-chart .natal-data-slot,.natal-visual.pane-data .natal-wheel-slot { display:none; }
}
/* #ifdef H5 */
@media (min-width: 1000px) {
  .natal-workspace { grid-template-columns: minmax(0, 1fr) minmax(230px, .7fr); grid-template-areas: "main settings"; grid-template-rows: auto; gap: 16px; }
  .natal-workspace.with-chart { grid-template-columns: minmax(0, 1fr) minmax(250px, .79fr); grid-template-areas: "main inspector" "settings inspector"; }
  .natal-workspace.snapshot-layout { grid-template-columns: minmax(0, 1fr) minmax(250px, .79fr); grid-template-areas: "main inspector"; }
}
/* #endif */
</style>
