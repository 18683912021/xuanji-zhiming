<script setup lang="ts">
import { flowLayers, type FlowLayer } from '../../features/charts/study'
const props = defineProps<{ modelValue: FlowLayer[] }>()
const emit = defineEmits<{ 'update:modelValue': [FlowLayer[]] }>()
function toggle(key: FlowLayer) {
  emit('update:modelValue', props.modelValue.includes(key) ? props.modelValue.filter(k => k !== key) : [...props.modelValue, key])
}
</script>
<template>
  <view class="layer-picker"><text class="panel-head">流盘显示列</text>
    <view class="layer-options"><button v-for="l in flowLayers" :key="l.key" class="btn" :class="{ chosen: modelValue.includes(l.key) }"
      :aria-pressed="modelValue.includes(l.key)" @tap="toggle(l.key)">{{ l.label }}</button></view>
  </view>
</template>
<style scoped>
.layer-picker { display:grid; gap:6px; }
.layer-options { display:flex; gap:8px; flex-wrap:wrap; }
.layer-options .btn { min-height: var(--control-height); }
.layer-options .chosen { color:var(--gold); border-color:var(--gilt-edge); background:var(--reading-contrast); }
</style>
