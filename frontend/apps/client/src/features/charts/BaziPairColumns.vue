<script setup lang="ts">
import type { BaziReading } from './bazi'

defineProps<{
  first: { name: string; chart: BaziReading }
  second: { name: string; chart: BaziReading }
}>()
</script>

<template>
  <view class="pair-columns" aria-label="双方可确认的四柱">
    <view class="pair-line pair-heading">
      <text>四柱</text><text>A · {{ first.name }}</text><text>B · {{ second.name }}</text>
    </view>
    <view v-for="(pillar, index) in first.chart.pillars" :key="pillar.label" class="pair-line">
      <text>{{ pillar.label }}</text>
      <text>{{ pillar.text }}</text>
      <text>{{ second.chart.pillars[index]?.text || '待确定' }}</text>
    </view>
  </view>
</template>

<style scoped>
.pair-columns { padding: 2px 9px 5px; border: 1px solid var(--gilt-edge); border-radius: 9px; background: var(--reading-contrast); }
.pair-line { display: grid; grid-template-columns: minmax(40px, .55fr) repeat(2, minmax(0, 1fr)); gap: 8px; padding: 7px 0; border-bottom: 1px solid var(--line); overflow-wrap: anywhere; }
.pair-line:last-child { border-bottom: 0; }
.pair-heading { color: var(--gold); font-weight: 600; }
</style>
