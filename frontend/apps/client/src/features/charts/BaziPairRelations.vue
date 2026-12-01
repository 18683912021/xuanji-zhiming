<script setup lang="ts">
import type { BaziPair } from './baziPair'

withDefaults(defineProps<{
  relations: BaziPair['relations']
  title?: string
  firstLabel?: string
  secondLabel?: string
}>(), { title: '双方干支关系', firstLabel: '甲方', secondLabel: '乙方' })
</script>

<template>
  <view class="stack">
    <text class="panel-head">{{ title }}</text>
    <text class="muted small">以双方已确定的干支逐柱对照，列出天干五合、地支六合、六冲和六害。</text>
    <view v-for="(item, index) in relations" :key="index" class="pair-relation">
      <text class="gold">{{ item.type }} · {{ item.pair }}</text>
      <text class="muted small">{{ firstLabel }}的{{ item.left }} · {{ secondLabel }}的{{ item.right }}</text>
    </view>
    <text v-if="!relations.length" class="muted">已确定的柱中没有出现上述关系。</text>
  </view>
</template>

<style scoped>
.pair-relation { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 14px; }
</style>
