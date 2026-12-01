<script setup lang="ts">
import { ref } from 'vue'
import BaziBoard from './BaziBoard.vue'
import BaziPairColumns from './BaziPairColumns.vue'
import BaziPairRelations from './BaziPairRelations.vue'
import type { BaziPair } from './baziPair'

defineProps<{ pair: BaziPair }>()
const selected = ref<'first' | 'second'>('first')
</script>

<template>
  <view class="stack">
    <BaziPairColumns :first="pair.first" :second="pair.second" />
    <BaziPairRelations :relations="pair.relations" :first-label="pair.first.name" :second-label="pair.second.name" />

    <view class="chips">
      <button v-for="side in (['first', 'second'] as const)" :key="side" class="chip"
        :class="{ selected: selected === side }" :aria-pressed="selected === side" @tap="selected = side"
      >{{ side === 'first' ? '甲方' : '乙方' }} · {{ pair[side].name }}</button>
    </view>
    <BaziBoard :key="selected" :reading="pair[selected].chart" />
  </view>
</template>
