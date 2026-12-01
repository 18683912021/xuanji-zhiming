<script setup lang="ts">
import { degreeText } from './astro'
import { clockText, markLabels, phaseLabels, type DailyAspect, type DailyEventSnapshot } from './personalDaily'

defineProps<{ event: DailyAspect; scope: Omit<DailyEventSnapshot, 'event' | 'name'>; subject: string }>()
</script>

<template>
  <view class="stack">
    <text>{{ subject }} · {{ scope.day }} · {{ scope.timezone }}</text>
    <text class="gold">标准角 {{ event.angle }}° · 实测角距 {{ event.separation?.toFixed(6) }}°</text>
    <text>行运体黄经 {{ degreeText(event.transit_longitude, 6) }} · 本命体黄经 {{ degreeText(event.natal_longitude, 6) }}</text>
    <text>偏差 {{ event.orb.toFixed(6) }}° · 容许度 {{ scope.orb_limit }}°</text>
    <text>取样 {{ clockText(event.observed_local) }} · {{ phaseLabels[event.phase] }}</text>
    <text v-for="mark in event.marks" :key="mark.kind + mark.utc" class="muted small">
      {{ markLabels[mark.kind] }} {{ clockText(mark.local) }} · UTC {{ mark.utc.slice(0, 19).replace('T', ' ') }}
    </text>
    <text class="muted small">UTC 日界 {{ scope.day_start }} 至 {{ scope.day_end }}，结束点不计入当天。</text>
    <text class="muted small">pyephemera 星历 · {{ scope.ephemeris_version }} · {{ scope.rules_version }}</text>
  </view>
</template>
