<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import ZiweiPalaceDetails from './ZiweiPalaceDetails.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import ProfileRequired from '../../features/account/ProfileRequired.vue'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import { defaultProfile, refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { palaceThemes, type ZiweiPalace, type ZiweiPeriod, type ZiweiResult } from '../../features/charts/ziwei'
import { fetchReading, performReading, updateReading, type Reading } from '../../features/divination/records'
import { api, apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'

const props = defineProps<{ query: Query }>()
const initial = props.query.snapshot
const selected = ref(props.query.id || '')
const profile = computed(() => savedProfiles.value.find(item => item.id === selected.value) || defaultProfile.value)
const sample = ref(props.query.sample === 'rat' || props.query.sample === 'ox' ? props.query.sample : '')
const gender = ref('')
const boundary = ref('midnight')
const leap = ref('split_after_15')
const busy = ref(false)
const loadingYear = ref(false)
const saving = ref(false)
const error = ref('')
const yearError = ref('')
const advanced = ref(false)
const details = ref(false)
const showRules = ref(false)
const layout = ref('matrix')
const enlarged = ref(false)
const inlinePalace = ref(uni.getWindowInfo().windowWidth >= 1000)
function measureLayout() { inlinePalace.value = uni.getWindowInfo().windowWidth >= 1000 }
onMounted(() => uni.onWindowResize?.(measureLayout))
onBeforeUnmount(() => uni.offWindowResize?.(measureLayout))
const activeTab = ref<'natal' | 'decadal' | 'yearly'>('natal')
const reading = shallowRef<Reading>()
const diagram = shallowRef<ZiweiResult>()
const period = shallowRef<ZiweiPeriod>()
const selection = ref<number>()
const openPalace = ref(false)
const chosenYear = ref('')
const validTarget = ref('')
const yearInput = computed(() => Number(chosenYear.value))
const yearValid = computed(() => /^\d{4}$/.test(chosenYear.value) && yearInput.value >= 1901 && yearInput.value <= 2099)
const tabs = [{ id:'natal', label:'本命' }, { id:'decadal', label:'大限' }, { id:'yearly', label:'流年' }] as const
const genderOptions = [{ value:'male', label:'男命' }, { value:'female', label:'女命' }]
const boundaries = [{ value:'midnight', label:'午夜换日' }, { value:'late_zi', label:'23:00 换日' }]
const leapOptions = [{ value:'split_after_15', label:'闰月十六日起按次月安宫' }, { value:'same_month', label:'闰月沿用本月' }]
const sampleOptions = [{ value:'rat', label:'甲子年正月初一 · 子时' }, { value:'ox', label:'甲子年正月初一 · 丑时' }]
const order = [[4,1],[3,1],[2,1],[1,1],[1,2],[1,3],[1,4],[2,4],[3,4],[4,4],[4,3],[4,2]]
let request: { payload: string; key: string } | undefined
let revision = 0
let loadingRevision = 0

const palace = computed(() => diagram.value?.palaces[selection.value ?? diagram.value.soul_palace])
const layer = computed(() => activeTab.value === 'decadal' ? period.value?.decadal : activeTab.value === 'yearly' ? period.value?.yearly : undefined)
const transformations = computed(() => (activeTab.value === 'natal' ? diagram.value?.transformations : layer.value?.transformations || []) || [])
const selectedTransformations = computed(() => transformations.value.filter(item => item.palace === palace.value?.index))
const yearPalace = computed(() => period.value && diagram.value?.palaces[period.value.yearly.index])
const decadePalace = computed(() => period.value?.decadal && diagram.value?.palaces[period.value.decadal.index])
const periodTheme = computed(() => yearPalace.value && palaceThemes[yearPalace.value.name])
const decades = computed(() => [...(diagram.value?.palaces || [])].sort((a, b) => a.decade[0] - b.decade[0]))
function decadeYear(item: ZiweiPalace) {
  const current = period.value
  return current ? current.year - current.nominal_age + item.decade[0] : 0
}
function chooseDecade(item: ZiweiPalace) {
  activeTab.value = 'decadal'
  selection.value = item.index
  void changeYear(decadeYear(item))
}
const timeLabel = computed(() => {
  const item = diagram.value?.input
  return item ? (item.hour_index === 0 ? '早子时' : item.hour_index === 12 ? '晚子时' : item.hour_branch + '时') : ''
})
const incomplete = computed(() => !sample.value && !initial && profile.value && !profile.value.time)
const selectedKey = computed(() => [profile.value?.id, gender.value, boundary.value, leap.value].join(':'))
const needsCalculate = computed(() => Boolean(!sample.value && !initial && diagram.value && selectedKey.value !== validTarget.value))

watch(() => profile.value?.id, () => {
  if (!profile.value || initial) return
  gender.value = { 男:'male', 女:'female' }[profile.value.gender] || ''
}, { immediate:true })

function setDiagram(result: ZiweiResult, record?: Reading) {
  diagram.value = result
  reading.value = record
  period.value = result.period
  chosenYear.value = String(result.period.year)
  selection.value = result.soul_palace
  activeTab.value = 'natal'
  openPalace.value = false
  yearError.value = ''
}

async function sampleChart(value = 'rat', year?: number) {
  const current = ++revision
  sample.value = value
  busy.value = true
  loadingYear.value = false
  error.value = ''
  try {
    const data = await api<ZiweiResult>('/ziwei/example?example=' + value + (year ? '&year=' + year : ''))
    if (revision === current) setDiagram(data)
  } catch (cause) { if (revision === current) error.value = apiMessage(cause) }
  finally { if (revision === current) busy.value = false }
}

async function useMyProfile() {
  revision++
  sample.value = ''
  diagram.value = undefined
  period.value = undefined
  error.value = ''
  busy.value = false
  await restoreIdentity()
  await refreshBirthProfiles().catch(cause => { error.value = apiMessage(cause) })
}

onMounted(async () => {
  if (!live) return
  if (sample.value) { await sampleChart(sample.value); return }
  await restoreIdentity()
  if (initial) {
    busy.value = true
    try {
      const saved = await fetchReading(initial)
      if (!saved?.ziwei) error.value = '找不到这份紫微命盘。'
      else setDiagram(saved.ziwei, saved)
    } catch (cause) { error.value = apiMessage(cause) }
    finally { busy.value = false }
  } else await refreshBirthProfiles().catch(cause => { error.value = apiMessage(cause) })
})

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
  selection.value = undefined
  error.value = ''
  void refreshBirthProfiles().catch(cause => { error.value = apiMessage(cause) })
})

function editProfile(id?: string) {
  void openChartProfileEditor(destination('charts', 'ziwei', { id }), 'first', value => { selected.value = value }, id)
}

async function calculate() {
  const entry = profile.value
  if (!entry?.time || !gender.value || busy.value) return
  const payload = { profile_id: entry.id, gender: gender.value, day_boundary: boundary.value, leap_policy: leap.value }
  const fingerprint = JSON.stringify(payload)
  const current = ++revision
  loadingRevision++
  loadingYear.value = false
  const target = selectedKey.value
  if (request?.payload !== fingerprint) request = { payload: fingerprint, key: requestId() }
  busy.value = true
  error.value = ''
  try {
    const record = await performReading('ziwei', payload, request.key)
    if (record.ziwei && revision === current) {
      setDiagram(record.ziwei, record)
      validTarget.value = target
    }
  } catch (cause) { if (revision === current) error.value = apiMessage(cause) }
  finally { if (revision === current) busy.value = false }
}

async function changeYear(year: number) {
  if (!diagram.value || year < 1901 || year > 2099) return
  const current = ++loadingRevision
  const owner = identity.value?.id
  yearError.value = ''
  loadingYear.value = true
  try {
    let next: ZiweiPeriod | undefined
    if (sample.value) next = (await api<ZiweiResult>('/ziwei/example?example=' + sample.value + '&year=' + year)).period
    else if (reading.value) next = await api<ZiweiPeriod>('/readings/ziwei/' + reading.value.id + '/periods?year=' + year)
    if (!next || current !== loadingRevision || owner !== identity.value?.id) return
    period.value = next
    chosenYear.value = String(next.year)
  } catch (cause) { if (current === loadingRevision) yearError.value = apiMessage(cause) }
  finally { if (current === loadingRevision) loadingYear.value = false }
}

function atInitialYear() { if (diagram.value) void changeYear(diagram.value.period.year) }
function tapPalace(palace: ZiweiPalace) {
  selection.value = palace.index
  if (!inlinePalace.value) openPalace.value = true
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
</script>

<template>
  <view class="content-width stack ziwei-workspace">
    <view v-if="!live" class="panel ziwei-panel">连接排盘服务后可生成紫微斗数命盘。</view>
    <template v-else>
      <view v-if="!sample && !initial" class="panel stack ziwei-panel ziwei-setup">
        <text class="panel-head">选择出生档案</text>
        <ProfileRequired v-if="!profile" :add="editProfile" :sample="() => sampleChart()" />
        <template v-else>
          <view class="ziwei-fields">
            <BirthProfilePicker :model-value="profile.id" :items="savedProfiles" @update:model-value="selected = $event" />
            <SelectField v-model="gender" label="排盘口径" :options="genderOptions" placeholder="选择男命或女命" />
          </view>
          <view v-if="incomplete" class="notice stack"><text>出生时辰未知。可以先看公开例盘，再补出生时刻。</text>
            <button class="btn" @tap="editProfile(profile.id)">补充出生时刻</button>
          </view>
          <view v-if="advanced" class="ziwei-fields">
            <SelectField v-model="boundary" label="早晚子时换日" :options="boundaries" />
            <SelectField v-model="leap" label="农历闰月" :options="leapOptions" />
          </view>
          <view class="actions"><button class="btn primary" :disabled="!profile.time || !gender || busy" @tap="calculate">{{ busy ? '正在排盘…' : diagram ? '按所选资料排盘' : '计算紫微命盘' }}</button>
            <button class="btn" @tap="advanced = !advanced">{{ advanced ? '收起排盘设置' : '排盘设置' }}</button>
            <button class="link" @tap="sampleChart()">看公开例盘</button>
          </view>
        </template>
      </view>
      <view v-else-if="sample" class="panel stack ziwei-panel ziwei-setup">
        <view class="ziwei-fields">
          <SelectField :model-value="sample" label="公开例盘" :options="sampleOptions" @update:model-value="sampleChart($event)" />
          <view class="actions"><button class="btn" @tap="useMyProfile">使用我的档案</button></view>
        </view>
      </view>
      <text v-if="busy" class="notice" role="status">正在计算十二宫与星曜…</text>
      <text v-if="error" class="notice error" role="alert">{{ error }}</text>
      <template v-if="diagram && period">
        <view class="panel stack ziwei-panel ziwei-heading" :class="{ 'ziwei-natal-heading': activeTab === 'natal' }">
          <view class="row ziwei-heading-title"><text class="panel-head">{{ sample ? '公开例盘' : diagram.profile_name || '紫微命盘' }} · {{ diagram.element }}</text>
            <button class="link" @tap="showRules = true">查看排盘口径</button></view>
          <text class="muted small ziwei-origin">{{ diagram.input.date }} · {{ timeLabel }} · {{ diagram.input.timezone }}</text>
          <view class="ziwei-brief">
            <view><text class="gold">紫微命宫</text><text>{{ diagram.palaces[diagram.soul_palace]?.branch }}宫 · 命主{{ diagram.soul_star }}</text></view>
            <view><text class="gold">紫微身宫</text><text>{{ diagram.palaces[diagram.body_palace]?.branch }}宫 · 身主{{ diagram.body_star }}</text></view>
            <view><text class="gold">当期大限</text><text>{{ decadePalace && period.decadal?.age_range ? decadePalace.name + ' · 虚岁 ' + period.decadal.age_range.join('–') : '虚岁 ' + diagram.decade_start_age + ' 起限' }}</text></view>
            <view><text class="gold">{{ period.year }} 农历年 · 流年</text><text>{{ yearPalace?.name }} · {{ periodTheme }}</text></view>
          </view>
          <text v-if="needsCalculate" class="notice ziwei-origin">资料已调整。当前显示上次计算的命盘。</text>
          <view class="chips ziwei-tabs">
            <button v-for="tab in tabs" :key="tab.id" class="chip" :class="{ selected: activeTab === tab.id }" @tap="activeTab = tab.id">{{ tab.label }}</button>
          </view>
          <view v-if="activeTab !== 'natal'" class="stack">
            <view class="actions ziwei-year-controls">
              <button class="btn" :disabled="loadingYear || period.year <= 1901 || (!!sample && period.year <= 1984)" @tap="changeYear(period.year - 1)">上一年</button>
              <view class="ziwei-year"><input v-model="chosenYear" class="field" type="number" maxlength="4" aria-label="农历年份" /><text>农历年</text></view>
              <button class="btn" :disabled="!yearValid || loadingYear" @tap="changeYear(yearInput)">查看</button>
              <button class="btn" :disabled="loadingYear || period.year >= 2099" @tap="changeYear(period.year + 1)">下一年</button>
              <button class="link" @tap="atInitialYear">返回排盘年份</button>
            </view>
            <text v-if="loadingYear" class="muted small" role="status">正在读取该年运限…</text>
            <text v-if="yearError" class="error" role="alert">{{ yearError }}</text>
            <text v-if="activeTab === 'yearly'" class="gold">{{ period.year }} {{ period.yearly.stem }}{{ period.yearly.branch }}流年 · 虚岁 {{ period.nominal_age }}</text>
            <text v-else-if="period.decadal?.age_range" class="gold">{{ period.decadal.stem }}{{ period.decadal.branch }}大限 · 虚岁 {{ period.decadal.age_range.join(' 至 ') }}</text>
            <text v-else class="muted">此年龄未落入命盘所列大限。首限从虚岁 {{ diagram.decade_start_age }} 起。</text>
            <text class="muted small">{{ period.year_start }} 至 {{ period.year_end }} · 年界取农历正月初一</text>
          </view>
          <view class="actions ziwei-controls">
            <button class="btn" @tap="layout = layout === 'matrix' ? 'list' : 'matrix'">{{ layout === 'matrix' ? '切换列表' : '切换宫格' }}</button>
            <button v-if="layout === 'matrix'" class="btn ziwei-zoom" :aria-pressed="enlarged" @tap="enlarged = !enlarged">{{ enlarged ? '恢复宫格' : '放大宫格' }}</button>
            <button class="btn" @tap="details = !details">{{ details ? '切换简版' : '切换详版' }}</button>
            <button v-if="reading" class="btn primary" :disabled="saving || reading.saved" @tap="save">{{ reading.saved ? '已保存' : '保存紫微盘' }}</button>
          </view>
        </view>

        <view class="ziwei-result-layout">
          <view class="panel stack ziwei-panel ziwei-period-rail">
            <text class="gold">大限轨道 · 虚岁</text>
            <scroll-view scroll-x class="ziwei-track">
              <view class="ziwei-track-items">
                <button v-for="item in decades" :key="item.index" class="chip" :class="{ selected: decadePalace?.index === item.index }"
                  :aria-pressed="decadePalace?.index === item.index" :disabled="loadingYear || decadeYear(item) < 1901 || decadeYear(item) > 2099"
                  @tap="chooseDecade(item)">
                  {{ item.decade[0] }}–{{ item.decade[1] }} · {{ item.name }}
                </button>
              </view>
            </scroll-view>
          </view>
          <scroll-view :scroll-x="enlarged && layout === 'matrix'" class="ziwei-board-scroll">
          <view class="ziwei-board" :class="{ 'ziwei-list': layout === 'list', 'ziwei-expanded': enlarged && layout === 'matrix' }">
            <view class="ziwei-center">
              <text class="center-emblem" aria-hidden="true">斗</text>
              <text class="gold center-title">{{ diagram.element }}</text>
              <text class="muted small">{{ diagram.lunar }}</text>
              <text class="muted small">{{ diagram.year_stem }}{{ diagram.year_branch }}年 · {{ timeLabel }}</text>
            </view>
            <button v-for="item in diagram.palaces" :key="item.index" class="ziwei-palace"
              :class="{ 'palace-current': selection === item.index, 'palace-key': item.soul || item.body, 'palace-layer': layer?.index === item.index }"
              :style="position(item.index)" :aria-pressed="selection === item.index" role="button" tabindex="0"
              @tap="tapPalace(item)" @keydown.enter.prevent="tapPalace(item)" @keydown.space.prevent="tapPalace(item)">
              <view class="palace-heading"><text>{{ layer?.palace_names[item.index] || item.name }}</text><text class="palace-branch">{{ item.stem }}{{ item.branch }}</text></view>
              <text class="palace-stars">{{ item.major.map(star => star.name).join('、') || '无主星' }}</text>
              <text v-if="details || layer" class="muted small palace-secondary">{{ layer?.stars[item.index]?.join('、') || (details ? item.minor.map(star => star.name).join('、') : '') }}</text>
              <view class="palace-badges">
                <text v-if="item.soul" class="palace-badge">命</text><text v-if="item.body" class="palace-badge">身</text>
                <text v-for="mark in transformations.filter(star => star.palace === item.index)" :key="mark.key" class="palace-badge palace-transform">{{ mark.kind }}</text>
              </view>
            </button>
          </view>
          </scroll-view>

          <view class="panel stack ziwei-panel ziwei-evidence">
            <template v-if="inlinePalace && palace">
              <text class="panel-head">{{ palace.name }} · {{ palace.stem }}{{ palace.branch }}</text>
              <ZiweiPalaceDetails :palace="palace" :chart="diagram" :period="period" :layer="layer" :marks="selectedTransformations"
                :expanded="details" @select="selection = $event" />
            </template>
            <text class="panel-head">盘面依据</text>
            <view class="stack ziwei-facts">
              <text>命宫 {{ diagram.palaces[diagram.soul_palace]?.branch }} · 身宫 {{ diagram.palaces[diagram.body_palace]?.branch }}</text>
              <text>命主 {{ diagram.soul_star }} · 身主 {{ diagram.body_star }}</text>
              <text>{{ diagram.element }} · 虚岁 {{ diagram.decade_start_age }} 起限 · {{ diagram.direction }}</text>
            </view>
            <text class="gold">{{ tabs.find(item => item.id === activeTab)?.label }}四化</text>
            <text class="muted small">禄、权、科、忌分别标记化禄、化权、化科、化忌。</text>
            <view class="stack ziwei-facts">
              <text v-if="!transformations.length" class="muted small">当前层暂无四化。</text>
              <button v-for="mark in transformations" :key="mark.kind" class="link transformation-row" :disabled="mark.palace == null"
                @tap="mark.palace != null && tapPalace(diagram.palaces[mark.palace]!)">
                <text class="palace-badge palace-transform">{{ mark.kind }}</text>
                <text>{{ mark.star }}<text v-if="mark.palace != null"> · {{ diagram.palaces[mark.palace]?.name }}</text></text>
              </button>
            </view>
            <text class="muted small">点宫位可查看主星、四化和三方四正。</text>
          </view>
        </view>
      </template>
    </template>
  </view>

  <DetailDialog v-if="openPalace && palace && diagram && period" :title="palace.name + ' · ' + palace.stem + palace.branch"
    category="紫微十二宫" return-label="返回十二宫" side @close="openPalace = false">
    <ZiweiPalaceDetails :palace="palace" :chart="diagram" :period="period" :layer="layer" :marks="selectedTransformations"
      :expanded="details" @select="selection = $event" />
  </DetailDialog>
  <DetailDialog v-if="showRules && diagram" title="紫微斗数排盘口径" category="规则与出处" return-label="返回紫微盘" @close="showRules = false">
    <view class="stack">
      <text class="gold">{{ diagram.rules.school }} · {{ diagram.version }}</text>
      <text>出生地使用当地钟表时间（{{ diagram.input.timezone }}）。出生日期 {{ diagram.input.date }}，排盘取 {{ diagram.input.effective_date }}。</text>
      <text class="muted small">记录时刻 {{ diagram.input.local_clock.replace('T', ' ') }} · UTC {{ diagram.input.utc.replace('T', ' ') }}</text>
      <text>{{ diagram.rules.day_boundary === 'late_zi' ? '23:00 起按次日安星' : '午夜换日，晚子时仍属原日' }} · {{ timeLabel }}</text>
      <text>{{ diagram.rules.leap_policy === 'split_after_15' ? '闰月十六日起按次月安命身宫' : '闰月沿用本月安宫' }}。本盘安命身使用农历 {{ diagram.palace_month }} 月。</text>
      <text>命宫纳音定五行局；以虚岁计大限。采用 {{ diagram.direction }}，首限始于 {{ diagram.decade_start_age }} 岁。流年以{{ diagram.rules.year_start }}为界。</text>
      <text>生年四化取{{ diagram.year_stem }}干；大限和流年四化取所选运限的天干。</text>
      <text class="muted">参考《紫微斗数全书》卷二「安身命例」与 iztro 的安星、运限实现。</text>
    </view>
  </DetailDialog>
</template>

<style scoped>
.ziwei-panel { border-color:#b6946b70; background:radial-gradient(ellipse at 12% 0,#5c3a537d,transparent 72%),#21162dda; box-shadow:inset 0 1px #e7bd8133,0 14px 36px #10091785; }
.ziwei-fields { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:13px; }
.ziwei-heading { padding:16px 20px; gap:9px; }
.ziwei-heading .panel-head { font:700 clamp(24px,3vw,35px)/1.2 var(--serif); text-shadow:0 2px 9px #08050f; }
.ziwei-brief { display:grid; grid-column:1 / -1; grid-template-columns:repeat(4,minmax(0,1fr)); gap:8px; }
.ziwei-brief > view { min-width:0; display:grid; align-content:start; gap:4px; padding:9px; border:1px solid var(--gilt-edge); border-radius:7px; background:var(--matte-purple); font-size:13px; }
.ziwei-track, .ziwei-board-scroll { width:100%; min-width:0; }
.ziwei-track-items { display:inline-flex; gap:6px; white-space:nowrap; padding:2px; }
.ziwei-track-items .chip { min-height:40px; margin:0; }
.ziwei-board.ziwei-expanded { min-width:560px; }
.ziwei-zoom { display:none; }
.ziwei-result-layout { display:grid; grid-template-columns:minmax(0,1.75fr) minmax(238px,.7fr); grid-template-areas:"board rail" "board evidence"; grid-template-rows:auto 1fr; gap:14px; align-items:start; }
.ziwei-board-scroll { grid-area:board; }
.ziwei-period-rail { grid-area:rail; min-width:0; padding:13px; }
.ziwei-evidence { grid-area:evidence; }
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
.ziwei-facts { gap:7px; font-size:14px; }.transformation-row { margin:0; display:flex; gap:7px; align-items:center; justify-content:start; min-height:33px; color:#f5dbab; }
.ziwei-list { grid-template-columns:repeat(2,minmax(0,1fr)); grid-template-rows:none; }
.ziwei-list .ziwei-center { grid-row:auto; grid-column:1 / -1; min-height:110px; }
.ziwei-year { display:flex; align-items:center; gap:5px; color:#cdbed6; font-size:12px; }.ziwei-year .field { width:70px; padding:7px; }
@media (min-width: 1000px) {
  .ziwei-natal-heading { grid-template-columns:minmax(0,1fr) auto; }
  .ziwei-heading-title,.ziwei-origin { grid-column:1 / -1; }
}
@media (max-width: 999px) {
  .ziwei-zoom { display:inline-flex; }
}
@media (max-width: 767px) {
  .ziwei-brief { grid-template-columns:repeat(2,minmax(0,1fr)); }
  .ziwei-result-layout { grid-template-columns:minmax(0,1fr); grid-template-areas:"rail" "board" "evidence"; grid-template-rows:auto; }
  .ziwei-fields { gap:10px; }
  .ziwei-board { gap:4px; padding:5px; grid-template-rows:repeat(4,minmax(73px,auto)); }
  .ziwei-palace { padding:5px 4px; min-height:72px; font-size:11px; }
  .palace-branch,.palace-secondary { font-size:10px; }.center-title { font-size:16px; }
  .ziwei-list { grid-template-rows:none; }
}
</style>
