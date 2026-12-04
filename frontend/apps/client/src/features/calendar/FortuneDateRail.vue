<script setup lang="ts">
import { computed } from 'vue'
import ScrollRegion from '../../components/ScrollRegion.vue'
import { fortuneDateOptions, type FortuneDateUnit } from './fortuneDates'

const props = defineProps<{ date: string; unit: FortuneDateUnit; dayOffset?: number }>()
const emit = defineEmits<{ select: [date: string] }>()
const options = computed(() => fortuneDateOptions(props.date, props.unit, props.dayOffset))
</script>

<template>
  <ScrollRegion :key="unit + date" axis="x" label="运势日期带" class="fortune-date-rail">
    <view class="fortune-date-track">
      <button v-for="item in options" :key="item.day" class="chip fortune-date" :class="{ selected: item.day === date }"
        :aria-pressed="item.day === date" @tap="emit('select', item.day)"
        @keydown.enter.prevent="emit('select', item.day)" @keydown.space.prevent="emit('select', item.day)">
        {{ item.label }}
      </button>
    </view>
  </ScrollRegion>
</template>

<style scoped>
.fortune-date-rail { max-width:100%; }
.fortune-date-track { display:flex; gap:6px; align-items:center; width:max-content; padding:4px 2px; }
.fortune-date { flex:none; min-height: var(--control-height); margin:0; white-space:nowrap; font-variant-numeric:tabular-nums; }
</style>
