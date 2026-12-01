<script setup lang="ts">
import { palaceThemes, type ZiweiLayer, type ZiweiPalace, type ZiweiPeriod, type ZiweiResult, type ZiweiTransformation } from '../../features/charts/ziwei'

defineProps<{
  palace: ZiweiPalace
  chart: ZiweiResult
  period: ZiweiPeriod
  layer?: ZiweiLayer | null
  marks: ZiweiTransformation[]
  expanded: boolean
}>()
defineEmits<{ select: [index: number] }>()
</script>

<template>
  <view class="stack">
    <text class="gold">{{ period.year }} 农历年 · 流年{{ period.yearly.palace_names[palace.index] }}</text>
    <text v-if="period.decadal" class="muted small">大限{{ period.decadal.palace_names[palace.index] }}</text>
    <text class="gold">本命主星</text>
    <text>{{ palace.major.map(star => star.name + (star.brightness && expanded ? ' · ' + star.brightness : '')).join('、') || '本宫无主星，可兼看对宫。' }}</text>
    <text v-if="expanded && palace.minor.length">辅曜 · {{ palace.minor.map(star => star.name).join('、') }}</text>
    <text v-if="expanded && palace.other.length">杂曜 · {{ palace.other.map(star => star.name).join('、') }}</text>
    <text v-if="layer?.stars[palace.index]?.length">该层运曜 · {{ layer.stars[palace.index]?.join('、') }}</text>
    <text v-if="marks.length">四化 · {{ marks.map(mark => mark.star + '化' + mark.kind).join('、') }}</text>
    <text class="gold">三方四正</text>
    <view class="chips">
      <button v-for="(index, i) in [palace.opposite, ...palace.trines]" :key="index" class="chip" @tap="$emit('select', index)">
        {{ i === 0 ? '对宫' : '三合' }} · {{ chart.palaces[index]?.name }}
      </button>
    </view>
    <text>传统上以{{ palaceThemes[palace.name] || palace.name }}为观察主题。可结合本宫、对宫和三合宫的星曜与四化。</text>
    <text class="muted small">{{ chart.rules.school }} · {{ chart.version }} · 宫位 {{ palace.index + 1 }}</text>
  </view>
</template>
