<script setup lang="ts">
import { timeZoneLabel, beijingStamp } from '../../shared/beijingTime'
import { computed, ref } from 'vue'
import DataTable from '../../components/DataTable.vue'
import { signById } from '../catalog/zodiac'
import { angularDistance, houseSystems } from './astro'
import { advancedDegree, advancedPlace, advancedPlanetChanges, advancedTime, type AdvancedResult } from './advancedAstro'
import { placePrecision } from './chartBirth'

const props = defineProps<{ result: AdvancedResult }>()
const data = computed(() => props.result)
const details = computed(() => data.value.details)
const base = computed(() => data.value.members[0]?.chart)
const second = computed(() => data.value.members[1]?.chart)
const chart = computed(() => data.value.chart)
const selectedPoint = ref('sun')
const midpointOptions = computed(() => {
  if (data.value.method !== 'composite' || !second.value || !chart.value) return []
  const points = (base.value?.planets || []).map(point => ({
    value: point.id, label: point.name, first: point.longitude,
    second: second.value?.planets.find(item => item.id === point.id)?.longitude,
    result: chart.value?.planets.find(item => item.id === point.id)?.longitude,
  }))
  return [
    ...points,
    { value: 'asc', label: '上升', first: base.value?.ascendant, second: second.value.ascendant, result: chart.value.ascendant },
    { value: 'mc', label: '天顶', first: base.value?.midheaven, second: second.value.midheaven, result: chart.value.midheaven },
    ...chart.value.cusps.map((value, index) => ({
      value: 'cusp-' + index, label: '第 ' + (index + 1) + ' 宫宫头', first: base.value?.cusps[index],
      second: second.value?.cusps[index], result: value,
    })),
  ]
})
const midpoint = computed(() => midpointOptions.value.find(point => point.value === selectedPoint.value) || midpointOptions.value[0])
const midpointDistance = computed(() => midpoint.value?.first != null && midpoint.value.second != null
  ? angularDistance(midpoint.value.first, midpoint.value.second) : undefined)

const residualScale = computed(() => Math.max(.00001, Math.abs(details.value.residual || 0) * 1.25))
const residualPosition = computed(() => (50 + 50 * (details.value.residual || 0) / residualScale.value) + '%')
const changes = computed(() => advancedPlanetChanges(data.value))
const skyOptions = computed(() => [...changes.value.map(point => ({ value: point.id, label: point.name })),
  ...(data.value.method === 'solar-arc' ? [{ value: 'asc', label: '上升' }, { value: 'mc', label: '天顶' }] : []),
])
const verificationOptions = computed(() => midpoint.value ? midpointOptions.value : details.value.ephemeris_utc ? skyOptions.value : [])
const skyPoint = computed(() => {
  if (selectedPoint.value === 'asc') return {
    name: '上升', before: base.value?.ascendant, after: chart.value?.ascendant,
  }
  if (selectedPoint.value === 'mc') return {
    name: '天顶', before: base.value?.midheaven, after: chart.value?.midheaven,
  }
  return changes.value.find(point => point.id === selectedPoint.value) || changes.value[0]
})

const periods = computed(() => details.value.periods || [])
const currentPeriod = computed(() => periods.value.findIndex(period => period.active))
const manualPeriod = ref<number>()
const periodIndex = computed(() => manualPeriod.value ?? Math.max(0, currentPeriod.value))
const period = computed(() => periods.value[periodIndex.value])
const timelineEnd = computed(() => periods.value.at(-1)?.end)
const firdaria = computed(() => data.value.method === 'firdaria')
const longitudeSample = computed(() => changes.value.find(point => point.id === 'sun') || changes.value[0])
const houseSystem = computed(() => houseSystems.find(item => item.value === data.value.settings.house_system)?.label || data.value.settings.house_system)
const angles = computed(() => [
  ['上升', advancedDegree(base.value?.ascendant), advancedDegree(chart.value?.ascendant)],
  ['天顶', advancedDegree(base.value?.midheaven), advancedDegree(chart.value?.midheaven)],
  ...(chart.value?.cusps || []).map((point, index) => [
    '第 ' + (index + 1) + ' 宫', advancedDegree(base.value?.cusps[index]), advancedDegree(point),
  ]),
])
</script>

<template>
  <view class="stack method-evidence">
    <text class="gold">{{ result.convention }}</text>
    <template v-if="verificationOptions.length">
      <text class="small">{{ midpoint ? '核对星体、轴点或宫头' : '核对推移前后的同一点' }}</text>
      <scroll-view scroll-x class="point-scroll">
        <view class="chips comparison-points">
          <button v-for="point in verificationOptions" :key="point.value" class="chip" role="button" tabindex="0"
            :class="{ selected: selectedPoint === point.value }" :aria-pressed="selectedPoint === point.value"
            @tap="selectedPoint = point.value" @keydown.enter.prevent="selectedPoint = point.value"
            @keydown.space.prevent="selectedPoint = point.value">{{ point.label }}</button>
        </view>
      </scroll-view>
    </template>

    <template v-if="midpoint">
      <view class="midpoint-diagram" aria-hidden="true"><view /><view class="midpoint-center" /><view /></view>
      <view class="comparison-values three">
        <view><text>成员 A</text><text class="gold">{{ advancedDegree(midpoint.first) }}</text></view>
        <view><text>{{ midpoint.label }}中点</text><text class="gold">{{ advancedDegree(midpoint.result) }}</text></view>
        <view><text>成员 B</text><text class="gold">{{ advancedDegree(midpoint.second) }}</text></view>
      </view>
      <text>短弧角距 {{ advancedDegree(midpointDistance) }}，从两端各走 {{ advancedDegree(midpointDistance == null ? undefined : midpointDistance / 2) }} 到中点。</text>
      <text v-if="details.tie_points?.length" class="notice">
        正对冲有两个候选中点，本盘取归一化后较小的黄经。涉及 {{ details.tie_points.join('、') }}。
      </text>
      <text v-if="details.houses_defined === false" class="notice">
        中点宫头未能按顺序组成十二宫，本次可核对星体、上升与天顶。
      </text>
    </template>

    <template v-else-if="details.body">
      <view class="residual-scale" aria-hidden="true">
        <view class="residual-zero" /><view class="residual-needle" :style="{ left: residualPosition }" />
      </view>
      <view class="residual-labels" aria-hidden="true">
        <text>−{{ residualScale.toFixed(8) }}°</text><text>原黄经</text><text>+{{ residualScale.toFixed(8) }}°</text>
      </view>
      <view class="comparison-values">
        <view><text>本命{{ details.body }}</text><text class="gold">{{ advancedDegree(details.birth_degree) }}</text></view>
        <view><text>返照{{ details.body }}</text><text class="gold">{{ advancedDegree(details.return_degree) }}</text></view>
      </view>
      <text>黄经残差 {{ advancedDegree(details.residual, 8) }}</text>
      <text>当地 {{ advancedTime(chart?.local_time) }} · {{ timeZoneLabel(chart?.timezone) }} · {{ advancedPlace(chart) }}</text>
      <text>返照时刻（北京时间） · {{ beijingStamp(chart?.utc, true, true) }}</text>
      <text>寻找返照的时段（北京时间） · {{ beijingStamp(details.window_start, true, true) }} 至 {{ beijingStamp(details.window_end, true, true) }}，截止时刻除外。</text>
      <text v-if="details.window_days">从 {{ result.settings.target_date }} 起查 {{ details.window_days }} 个当地公历日。</text>
      <text>返照地上升 {{ advancedDegree(chart?.ascendant) }} · 天顶 {{ advancedDegree(chart?.midheaven) }}</text>
    </template>

    <template v-else-if="details.ephemeris_utc">
      <view class="comparison-values dated">
        <view><text>目标日 · 出生地</text><text class="gold">{{ result.settings.target_date }} · {{ timeZoneLabel(base?.timezone) }}</text></view>
        <view><text>对应的星历时刻 · 北京时间</text><text class="gold">{{ beijingStamp(details.ephemeris_utc, true, true) }}</text></view>
      </view>
      <text>出生时刻（北京时间） · {{ beijingStamp(base?.utc, true, true) }}，经过 {{ details.elapsed_days }} 个公历日，映射 {{ details.mapped_days?.toFixed(9) }} 个星历日。</text>
      <text>{{ details.houses_basis }}</text>
      <text v-if="details.solar_arc != null">正向太阳弧 +{{ advancedDegree(details.solar_arc) }}</text>
      <view v-if="skyPoint" class="comparison-values">
        <view><text>{{ skyPoint.name }} · 本命黄经</text><text class="gold">{{ advancedDegree(skyPoint.before) }}</text></view>
        <view><text>推运后黄经</text><text class="gold">{{ advancedDegree(skyPoint.after) }}</text></view>
      </view>
    </template>

    <template v-else-if="period">
      <text v-if="firdaria">
        {{ details.sect }} · 出生时太阳几何高度 {{ advancedDegree(details.solar_altitude) }}。高度为 0° 时按昼盘。
      </text>
      <text v-if="firdaria">首个 75 年周期 · {{ advancedTime(periods[0]?.start) }} 至 {{ advancedTime(timelineEnd) }}</text>
      <text v-if="firdaria && details.observation">取目标日 {{ advancedTime(details.observation) }} 对照时间段。</text>
      <text v-else-if="!firdaria && details.ascendant_sign">
        从{{ signById(details.ascendant_sign).name }}所在的第一宫起，每满一周岁推进一宫。
      </text>
      <text v-if="!firdaria">非闰年按 2 月 28 日计算 2 月 29 日的生日边界。守护星采用传统七曜。</text>
      <scroll-view scroll-x class="period-scroll" :scroll-into-view="'advanced-segment-' + periodIndex">
        <view class="period-axis" :class="{ 'age-axis': !firdaria }">
          <button v-for="(item, index) in periods" :id="'advanced-segment-' + index" :key="item.start"
            class="period-segment" :class="{ 'period-chosen': periodIndex === index, 'period-current': item.active }"
            :style="firdaria ? { flexGrow: item.years || 1 } : undefined" :aria-pressed="periodIndex === index"
            role="button" tabindex="0" @tap="manualPeriod = index"
            @keydown.enter.prevent="manualPeriod = index" @keydown.space.prevent="manualPeriod = index">
            <text>{{ firdaria ? item.ruler : item.age + ' 岁' }}</text>
            <text class="small">{{ firdaria ? item.years + ' 年' : '第 ' + item.house + ' 宫' }}{{ item.active ? ' · 当前' : '' }}</text>
          </button>
        </view>
      </scroll-view>
      <text v-if="firdaria">{{ period.ruler }}主限 · {{ advancedTime(period.start) }} 至 {{ advancedTime(period.end) }}</text>
      <text v-else-if="period.sign">第 {{ period.house }} 宫 · {{ signById(period.sign).name }} · {{ period.ruler }}守护</text>
      <DataTable v-if="firdaria && period.subperiods?.length" :headings="['小限主星', '起始', '截止']"
        :rows="period.subperiods.map(item => [item.ruler + (item.active ? ' · 当前' : ''), advancedTime(item.start), advancedTime(item.end)])" />
      <text v-else-if="firdaria">交点主限无小限，按首尾完整时段读取。</text>
      <text v-else>{{ period.start }} 至 {{ period.end }}，下次生日换段。</text>
      <DataTable :headings="firdaria ? ['主限（顺序）', '年数', '起始', '截止'] : ['周岁', '宫位、星座与守护星', '生日', '下次生日']"
        :rows="periods.map(item => firdaria
          ? [item.ruler + (item.active ? ' · 当前' : ''), item.years || 0, advancedTime(item.start), advancedTime(item.end)]
          : [item.age || 0, '第 ' + item.house + ' 宫 · ' + signById(item.sign).name + ' · ' + item.ruler
            + (item.active ? ' · 当前' : ''), item.start, item.end])" />
    </template>

    <template v-else-if="result.method === 'relocation'">
      <view class="comparison-values">
        <view><text>原出生地</text><text class="gold">{{ advancedPlace(base) }}</text><text>{{ timeZoneLabel(base?.timezone) }}</text></view>
        <view><text>重置地点</text><text class="gold">{{ advancedPlace(chart) }}</text><text>{{ timeZoneLabel(chart?.timezone) }}</text></view>
      </view>
      <text>原地当地 {{ advancedTime(base?.local_time) }}；重置地当地 {{ advancedTime(chart?.local_time) }}。</text>
      <text>同一出生时刻（北京时间） · {{ beijingStamp(base?.utc, true, true) }}。</text>
      <text v-if="longitudeSample">{{ longitudeSample.name }}黄经原地 {{ advancedDegree(longitudeSample.before) }}，重置地 {{ advancedDegree(longitudeSample.after) }}。</text>
      <DataTable :headings="['宫位或轴点', '原盘', '重置盘']" :rows="angles" />
    </template>

    <view class="stack method-inputs">
      <text class="panel-head">所用资料与设置</text>
      <text>{{ houseSystem }} · {{ result.settings.zodiac === 'sidereal' ? '恒星黄道 · 拉希里岁差' : '回归黄道' }} · 容许度 {{ result.settings.orb }}°</text>
      <text v-if="result.settings.target_date">输入日期 {{ result.settings.target_date }}</text>
      <text v-if="result.settings.location">
        {{ result.method === 'relocation' ? '重置地点' : '返照地点' }}
        {{ result.settings.location.place || '指定坐标' }} ·
        {{ result.settings.location.latitude }}° / {{ result.settings.location.longitude }}° · {{ timeZoneLabel(result.settings.location.timezone) }}
      </text>
      <text v-if="result.settings.location?.place_source" class="muted small">{{ placePrecision(result.settings.location.place_source) }}</text>
      <text v-if="result.settings.extras">含凯龙星与{{ result.settings.node_type === 'mean' ? '平均' : '真' }}北交点</text>
      <view v-for="(member, index) in result.members" :key="member.id" class="stack method-member">
        <text class="gold">{{ result.method === 'composite' ? (index === 0 ? '成员 A · ' : '成员 B · ') : '' }}{{ member.name }}</text>
        <text>出生 {{ advancedTime(member.chart.local_time) }} · {{ timeZoneLabel(member.chart.timezone) }} · {{ advancedPlace(member.chart) }}</text>
        <text v-if="member.chart.latitude != null && member.chart.longitude != null">
          纬度 {{ member.chart.latitude }}° · 经度 {{ member.chart.longitude }}°
        </text>
        <text v-if="member.chart.place_source" class="muted small">{{ placePrecision(member.chart.place_source) }}</text>
      </view>
      <text class="muted small">以上位置根据出生盘和所选方法计算。</text>
    </view>
  </view>
</template>

<style scoped>
.method-evidence { min-width: 0; overflow-wrap: anywhere; }
.comparison-values { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
.comparison-values > view { display: grid; align-content: start; gap: 2px; padding: 8px; border-radius: 7px; background: #382742; }
.comparison-values.three { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.comparison-values.dated > view { border-top: 2px solid #c9a26c; }
.midpoint-diagram, .residual-scale { position: relative; height: 24px; margin: 0 10px; }
.midpoint-diagram { display: flex; justify-content: space-between; align-items: center; }
.midpoint-diagram::before, .residual-scale::before {
  content: ''; position: absolute; left: 0; right: 0; top: 11px; height: 2px; background: #937894;
}
.midpoint-diagram > view { position: relative; width: 10px; height: 10px; border-radius: 50%; background: #c7a5d1; }
.midpoint-diagram > .midpoint-center { width: 14px; height: 14px; background: #e6bf88; }
.residual-zero, .residual-needle { position: absolute; top: 3px; width: 2px; height: 18px; background: #c7a5d1; }
.residual-zero { left: 50%; }
.residual-needle { height: 6px; width: 8px; top: 9px; transform: translateX(-50%); background: #e6bf88; }
.residual-labels { display: flex; justify-content: space-between; font-size: 12px; }
.period-scroll, .point-scroll { min-width: 0; }
.comparison-points { display: inline-flex; flex-wrap: nowrap; gap: 4px; width: max-content; }
.comparison-points .chip { flex: none; min-height: var(--control-height); margin: 0; white-space: nowrap; }
.period-axis { display: flex; min-width: 680px; gap: 4px; }
.period-axis.age-axis { min-width: 960px; }
.period-segment {
  flex: 1 1 0; min-width: 66px; min-height: 48px; display: grid; margin: 0; padding: 5px; align-content: center;
  font-size: 13px; background: #3b2944; color: #f2e5f1; border: 1px solid #806486; border-radius: 6px;
}
.period-segment.period-current { border-color: #f1c384; color: #ffe0ae; }
.period-segment.period-chosen { background: #584051; }
.method-inputs { border-top: 1px solid #81627e; gap: 6px; padding-top: 8px; }
.method-member { gap: 3px; padding: 6px 0; }
</style>
