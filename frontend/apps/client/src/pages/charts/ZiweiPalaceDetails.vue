<script setup lang="ts">
import { computed } from 'vue'
import { palaceObservations, palaceThemes, ziweiPalaceName, type ZiweiLayer, type ZiweiPalace, type ZiweiPeriod, type ZiweiResult, type ZiweiTransformation } from '../../features/charts/ziwei'

const props = defineProps<{
  palace: ZiweiPalace
  chart: ZiweiResult
  period: ZiweiPeriod
  layer?: ZiweiLayer | null
  marks: ZiweiTransformation[]
  scope: string
  expanded: boolean
}>()
defineEmits<{ select: [index: number] }>()
const name = computed(() => props.layer?.palace_names[props.palace.index] || props.palace.name)
const topic = computed(() => palaceThemes[name.value] || palaceThemes[name.value.replace(/宫$/, '')])
const observation = computed(() => palaceObservations[name.value] || palaceObservations[name.value.replace(/宫$/, '')])
</script>

<template>
  <view class="stack">
    <text v-if="topic">{{ ziweiPalaceName(name) }}主要看{{ topic }}。</text>
    <text v-if="observation">{{ observation }}</text>
    <text v-if="scope === '流年'" class="gold">{{ period.year }} 农历年 · {{ period.yearly.stem }}{{ period.yearly.branch }} · 虚岁 {{ period.nominal_age }}</text>
    <text v-else-if="scope === '大限' && period.decadal?.age_range" class="gold">虚岁 {{ period.decadal.age_range.join(' 至 ') }} · {{ period.decadal.stem }}{{ period.decadal.branch }}大限</text>
    <text v-else-if="scope === '大限'" class="muted">所选年份尚无对应大限层，以下为本命盘资料。</text>
    <text class="muted small">本命{{ ziweiPalaceName(palace.name) }} · {{ palace.stem }}{{ palace.branch }}位</text>
    <text class="gold">本命主星</text>
    <text>{{ palace.major.map(star => star.name + (star.brightness && expanded ? ' · ' + star.brightness : '')).join('、') || '本宫无主星，可兼看对宫。' }}</text>
    <text v-if="expanded && palace.minor.length">辅曜 · {{ palace.minor.map(star => star.name).join('、') }}</text>
    <text v-if="expanded && palace.other.length">杂曜 · {{ palace.other.map(star => star.name).join('、') }}</text>
    <text v-if="layer?.stars[palace.index]?.length">{{ scope }}运曜 · {{ layer.stars[palace.index]?.join('、') }}</text>
    <text>{{ scope }}四化 · {{ marks.length ? marks.map(mark => mark.star + '化' + mark.kind).join('、') : '本宫无四化落点' }}</text>
    <text class="gold">和这个宫一起看的三个宫位（三方四正）</text>
    <view class="chips">
      <button v-for="(index, i) in [palace.opposite, ...palace.trines]" :key="index" class="chip" role="button" tabindex="0"
        @tap="$emit('select', index)" @keydown.enter.prevent="$emit('select', index)">
        {{ i === 0 ? '对宫' : '三合' }} · {{ ziweiPalaceName(layer?.palace_names[index] || chart.palaces[index]?.name || '') }}
      </button>
    </view>
  </view>
</template>
