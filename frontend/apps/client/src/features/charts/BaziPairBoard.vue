<script setup lang="ts">
import { ref } from 'vue'
import BaziBoard from './BaziBoard.vue'
import BaziPairRelations from './BaziPairRelations.vue'
import type { BaziPair } from './baziPair'

defineProps<{ pair: BaziPair }>()
const selected = ref<'first' | 'second'>('first')
</script>

<template>
  <view class="stack">
    <view class="pair-line pair-heading">
      <text>四柱</text><text>{{ pair.first.name }}</text><text>{{ pair.second.name }}</text>
    </view>
    <view v-for="(pillar, index) in pair.first.chart.pillars" :key="pillar.label" class="pair-line">
      <text>{{ pillar.label }}</text>
      <text>{{ pillar.text }}</text>
      <text>{{ pair.second.chart.pillars[index]?.text }}</text>
    </view>

    <BaziPairRelations :relations="pair.relations" />

    <view class="chips">
      <button v-for="side in (['first', 'second'] as const)" :key="side" class="chip"
        :class="{ selected: selected === side }" :aria-pressed="selected === side" @tap="selected = side"
      >{{ side === 'first' ? '甲方' : '乙方' }} · {{ pair[side].name }}</button>
    </view>
    <BaziBoard :key="selected" :reading="pair[selected].chart" />
  </view>
</template>

<style scoped>
.pair-line {
  display: grid;
  grid-template-columns: minmax(46px, .55fr) repeat(2, minmax(0, 1fr));
  gap: 7px;
  padding: 7px 5px;
  border-bottom: 1px solid #bf9abd3b;
  font-size: 14px;
  min-width: 0;
  overflow-wrap: anywhere;
}
.pair-heading { color: #f2d29d; font-weight: 600; }
</style>
