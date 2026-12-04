<script setup lang="ts">
import type { BaziReading } from './bazi'

defineProps<{
  first: { name: string; chart: BaziReading }
  second: { name: string; chart: BaziReading }
}>()
</script>
<template>
  <view class="pair-columns" aria-label="双方可确认的四柱">
    <view v-for="(pillar, index) in first.chart.pillars" :key="pillar.label" class="pair-column">
      <text class="column-label">{{ pillar.label }}</text>
      <view v-for="(person, side) in [first, second]" :key="side" class="member-column">
        <text class="member-name content-title">{{ side === 0 ? 'A' : 'B' }} · {{ person.name }}</text>
        <text class="ganzhi">{{ person.chart.pillars[index]?.text || '待定' }}</text>
        <text>{{ person.chart.pillars[index]?.deity || '十神待定' }}</text>
        <text>{{ person.chart.pillars[index]?.sound || '纳音待定' }}</text>
      </view>
    </view>
  </view>
</template>
<style scoped>
.pair-columns { display:grid; gap:4px; padding:6px; background:var(--reading-contrast); border:1px solid var(--gilt-edge); border-radius:9px; }
.pair-column { display:grid; align-items:start; grid-template-columns:0.55fr 1fr 1fr; gap:6px; border-bottom:1px solid var(--line); padding:7px 0; }
.column-label,.ganzhi { color:var(--gold); font-weight:600; }
.member-column { min-width:0; display:grid; gap:3px; overflow-wrap:anywhere; font-size:13px; }
.member-name { color:var(--muted); }
@media (max-width:767px) {
  .pair-columns { grid-template-columns:repeat(4,minmax(0,1fr)); align-items:stretch; }
  .pair-column { grid-template-columns:1fr; grid-template-rows:auto 1fr 1fr; border-bottom:0; align-items:stretch; }
  .member-column { border-top:1px solid var(--line); padding-top:6px; grid-template-rows:minmax(3em,auto) auto auto 1fr; align-content:start; }
}
</style>
