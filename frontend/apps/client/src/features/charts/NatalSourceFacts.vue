<script setup lang="ts">
import { beijingStamp, timeZoneLabel } from '../../shared/beijingTime'
import { degreeText, type NatalResult } from './astro'
import { placePrecision } from './chartBirth'

defineProps<{ chart: NatalResult }>()
</script>

<template>
  <view class="stack">
    <text class="gold">{{ chart.local_time?.replace('T', ' ') || chart.local_date }} · {{ timeZoneLabel(chart.timezone) }} · {{ chart.zodiac === 'sidereal' ? '恒星黄道' : '回归黄道' }}</text>
    <text v-if="chart.utc" class="muted small">出生时刻换算成北京时间 · {{ beijingStamp(chart.utc, true, true) }}</text>
    <text v-else-if="chart.utc_start" class="muted small">出生日期覆盖的时段（北京时间） · {{ beijingStamp(chart.utc_start, true, true) }} 至 {{ beijingStamp(chart.utc_end || '未记录', true, true) }}</text>
    <text v-if="chart.place_source" class="muted small">{{ chart.place }} · {{ placePrecision(chart.place_source) }}</text>
    <text v-if="chart.ascendant != null && chart.midheaven != null" class="gold small">
      上升 {{ degreeText(chart.ascendant, 4) }} · 天顶 {{ degreeText(chart.midheaven, 4) }}
    </text>
    <view v-for="body in chart.planets" :key="body.id" class="row natal-fact">
      <text>{{ body.name }}</text>
      <text v-if="body.longitude != null">{{ degreeText(body.longitude, 6) }}<text v-if="body.house"> · 第 {{ body.house }} 宫</text></text>
      <text v-else-if="body.range">{{ degreeText(body.range.from, 4) }} 至 {{ degreeText(body.range.to, 4) }}{{ body.range.wraps_zero ? ' · 跨 0°' : '' }}</text>
    </view>
  </view>
</template>

<style scoped>
.natal-fact { border-bottom: 1px solid #b8925c40; padding-bottom: 5px; flex-wrap: wrap; }
</style>
