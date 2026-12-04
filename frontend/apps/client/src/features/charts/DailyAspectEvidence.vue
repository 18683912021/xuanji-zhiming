<script setup lang="ts">
import { timeZoneLabel, beijingStamp } from '../../shared/beijingTime'
import { degreeText } from './astro'
import { clockText, markLabels, phaseLabels, type DailyAspect, type DailyEventSnapshot } from './personalDaily'

defineProps<{ event: DailyAspect; scope: Omit<DailyEventSnapshot, 'event' | 'name'>; subject: string }>()
</script>

<template>
  <view class="stack">
    <text>{{ subject }} · {{ scope.day }} · {{ timeZoneLabel(scope.timezone) }}</text>
    <text class="gold">标准角 {{ event.angle }}° · 实测角距 {{ event.separation?.toFixed(6) }}°</text>
    <text>行运体黄经 {{ degreeText(event.transit_longitude, 6) }} · 本命体黄经 {{ degreeText(event.natal_longitude, 6) }}</text>
    <text>偏差 {{ event.orb.toFixed(6) }}° · 容许度 {{ scope.orb_limit }}°</text>
    <text>取样 {{ clockText(event.observed_local) }} · {{ phaseLabels[event.phase] }}</text>
    <text v-for="mark in event.marks" :key="mark.kind + mark.utc" class="muted small">
      {{ markLabels[mark.kind] }} {{ clockText(mark.local) }}
    </text>
    <text class="muted small">当天的起止时刻（北京时间） · {{ beijingStamp(scope.day_start, true, true) }} 至 {{ beijingStamp(scope.day_end, true, true) }}。结束时刻计入下一天。</text>
    <text class="muted small">以上时刻由星历中的天体位置计算。</text>
  </view>
</template>
