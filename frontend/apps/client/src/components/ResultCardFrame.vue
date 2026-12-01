<script setup lang="ts">
import { computed } from 'vue'

defineOptions({ options: { virtualHost: true } })

const props = defineProps<{
  title: string
  date?: string
  state?: 'loading' | 'error' | 'success'
  disabled?: boolean
  selected?: boolean
  full?: boolean
}>()

const stateLabel = computed(() => {
  if (props.state === 'error') return '读取失败'
  if (props.state === 'loading') return '正在读取'
  if (props.state === 'success') return '已完成'
  if (props.disabled) return '暂不可用'
  return ''
})
</script>

<template>
  <view class="result-card" :class="[state && 'is-' + state, { 'is-selected': selected }]" :aria-busy="state === 'loading'">
    <view class="result-heading">
      <view class="result-title-group">
        <text class="result-title">{{ title }}</text>
        <text v-if="date" class="muted small">{{ date }}</text>
      </view>
      <view v-if="stateLabel || selected" class="result-status" role="status">
        <text v-if="selected" class="result-selected">已选中</text>
        <text v-if="stateLabel" class="result-state">{{ stateLabel }}</text>
      </view>
    </view>
    <view class="result-main" :class="{ 'result-full': full }">
      <view v-if="!full" class="result-media"><slot name="media" /></view>
      <view class="result-copy"><slot /></view>
    </view>
  </view>
</template>

<style scoped>
.result-card {
  min-width: 0;
  padding: 18px;
  border: 1px solid var(--gilt-edge);
  border-radius: 13px;
  background: var(--silk-weave), radial-gradient(ellipse at 15% 0%, #3d2b43, transparent 76%), var(--matte-purple);
  box-shadow: var(--gilt-inset), 0 12px 28px #0c071443;
  text-align: left;
}
.result-card.is-selected { border-color: var(--gilt-edge-active); }
.result-card.is-error { border-inline-start-color: var(--error); }
.result-heading { display: flex; flex-wrap: wrap; gap: 6px 14px; justify-content: space-between; align-items: start; margin-bottom: 12px; }
.result-title-group { display: grid; gap: 2px; }
.result-title { color: #f5e4c6; font: 650 21px/1.35 var(--serif); }
.result-status { display: flex; flex-wrap: wrap; gap: 5px; }
.result-state, .result-selected { padding: 1px 7px; color: var(--muted); border: 1px solid currentColor; border-radius: 5px; font-size: 12px; white-space: nowrap; }
.is-error .result-state { color: var(--error); }
.is-success .result-state { color: var(--success); }
.result-selected { color: var(--gold); }
.result-main { display: grid; grid-template-columns: var(--result-media-width, 76px) minmax(0, 1fr); align-items: start; gap: 14px; }
.result-media { min-width: 0; }
.result-copy { display: grid; min-width: 0; align-content: start; gap: 8px; }
@media (max-width: 767px) {
  .result-card { padding: 13px; }
  .result-main { grid-template-columns: var(--result-media-mobile, 60px) minmax(0, 1fr); gap: 11px; }
  .result-title { font-size: 19px; }
}
.result-main.result-full { grid-template-columns: minmax(0, 1fr); }
</style>
