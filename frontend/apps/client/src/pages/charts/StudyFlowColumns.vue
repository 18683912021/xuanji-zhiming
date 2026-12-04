<script setup lang="ts">
import { timeZoneLabel } from '../../shared/beijingTime'
import { computed, ref } from 'vue'
import DateField from '../../components/DateField.vue'
import { baziStemRelation, calculateBazi, pillarKeys } from '../../features/charts/bazi'
import { flowLayers, type FlowLayer, type Study } from '../../features/charts/study'

const props = defineProps<{ result: Study; layers: FlowLayer[] }>()
const chart = computed(() => props.result.members[0]!.chart)
const start = computed(() => props.result.segments[0]?.start.slice(0, 10))
const end = computed(() => props.result.segments.at(-1)?.end.slice(0, 10))
const date = ref(start.value || props.result.year + '-07-01')
const time = ref('12:00')
function calculate(timed: boolean) {
  return calculateBazi({
    calendar: 'solar', leapMonth: false, date: date.value, time: time.value, timeUnknown: !timed,
    timezone: chart.value.timezone, lateZi: chart.value.day_boundary === 'local_23',
    splitZi: chart.value.hour_stem_basis === 'split_zi', longitude: chart.value.longitude ?? undefined,
  })
}
const byDate = computed(() => calculate(false))
const byClock = computed(() => calculate(true))
const supported = computed(() => Number(date.value.slice(0, 4)) >= 1901 && Number(date.value.slice(0, 4)) <= 2099)
const columns = computed(() => flowLayers.filter(layer => props.layers.includes(layer.key)).map(layer => {
  const calc = layer.key === 'hour' ? byClock.value : byDate.value
  if (!calc.ok) return { ...layer, value: calc.error, deity: undefined }
  const pillar = calc.reading.pillars[pillarKeys.indexOf(layer.key)]!
  const options = calc.reading.candidates?.[layer.key]
  const deity = pillar.sound && chart.value.day_master ? baziStemRelation(chart.value.day_master, pillar.text) : ''
  return { ...layer, value: options?.length ? options.join(' 或 ') + '（跨界）' : pillar.text, deity }
}))
</script>
<template>
  <view v-if="layers.length" class="selected-columns">
    <text class="panel-head">流月、流日与流时</text>
    <text class="muted small">{{ timeZoneLabel(chart.timezone) }} · 月、日核对整天，时柱按所选分钟。十神参照本命日干。</text>
    <DateField v-model="date" label="流盘对照日期" :start="start" :end="end" />
    <DateField v-if="layers.includes('hour')" v-model="time" label="流盘当地时刻" mode="time" />
    <text v-if="!supported" class="muted">流月、流日、流时的日期对照支持 1901–2099 年。</text>
    <template v-else><view v-for="col in columns" :key="col.key" class="selected-column">
      <text>{{ col.label }}</text><text>{{ col.value }}<text v-if="col.deity"> · {{ col.deity }}</text></text>
    </view></template>
  </view>
</template>
<style scoped>
.selected-columns { display:grid; gap:8px; padding-block:14px; }
.selected-column { display:grid; grid-template-columns:3.5em 1fr; gap:8px; border-top:1px solid var(--line); padding-top:8px; }
</style>
