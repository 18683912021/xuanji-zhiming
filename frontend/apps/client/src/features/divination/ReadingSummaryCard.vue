<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, type ComponentPublicInstance } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import ResultCardFrame from '../../components/ResultCardFrame.vue'
import type { ResultSummary } from './resultSummary'

const props = defineProps<{ result: ResultSummary; compact?: boolean; evidencePage?: boolean }>()
const emit = defineEmits<{ open: []; close: [] }>()
const width = ref(uni.getWindowInfo().windowWidth)
const open = ref(false)
const trigger = ref<ComponentPublicInstance>()
function showEvidence() {
  if (props.compact) emit('open')
  else {
    // #ifdef H5
    trigger.value?.$el.focus({ preventScroll: true })
    // #endif
    open.value = true
  }
}

// #ifdef H5
function resize() { width.value = uni.getWindowInfo().windowWidth }
onMounted(() => window.addEventListener('resize', resize))
onBeforeUnmount(() => window.removeEventListener('resize', resize))
// #endif
</script>

<template>
  <view class="result-card-layout" :class="{ 'result-card-compact': compact }">
    <ResultCardFrame :title="result.title" :date="result.context" class="reading-summary">
      <template #media><AppIcon :name="result.icon" /></template>
      <text class="result-source small">{{ result.source }}</text>
      <text class="result-conclusion">{{ result.conclusion }}</text>
      <text v-if="result.action && result.action !== result.conclusion" class="result-action">{{ result.action }}</text>
      <view class="result-facts"><text v-for="fact in result.facts" :key="fact">{{ fact }}</text></view>
      <view class="actions">
        <button v-if="compact || width < 768" ref="trigger" class="btn" aria-haspopup="dialog" role="button" tabindex="0"
          @tap="showEvidence" @keydown.enter.prevent="showEvidence" @keydown.space.prevent="showEvidence">查看结果依据</button>
        <slot />
      </view>
    </ResultCardFrame>
    <view v-if="!compact && width >= 768" class="panel stack result-basis">
      <view class="result-card-heading"><AppIcon name="note" /><text class="panel-head">结果依据</text></view>
      <view v-for="(item, index) in result.basis" :key="index" class="result-basis-row"><text class="gold small">{{ item.label }}</text><text>{{ item.value }}</text></view>
    </view>
    <DetailDialog v-if="open || evidencePage" title="结果依据" :category="result.title" return-label="返回结果"
      @close="evidencePage ? $emit('close') : open = false">
      <view class="stack">
        <view v-for="(item, index) in result.basis" :key="index" class="result-basis-row"><text class="gold small">{{ item.label }}</text><text>{{ item.value }}</text></view>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.result-card-layout { display: grid; grid-template-columns: minmax(0, 1fr); align-items: start; gap: 16px; min-width: 0; }
.reading-summary { --result-media-width: 36px; --result-media-mobile: 30px; }
.reading-summary .app-icon { width: 100%; height: 30px; }
.result-basis { min-width: 0; border-color: #ac865d86; background: linear-gradient(140deg, #37253b, #20162c 74%); }
.result-card-heading { display: flex; align-items: center; gap: 10px; }
.result-card-heading .app-icon { width: 30px; height: 30px; flex: 0 0 30px; }
.result-source { color: #e7c583; }
.result-conclusion { color: #fff0d7; line-height: 1.55; font: 650 clamp(19px, 2vw, 28px)/1.5 var(--serif); overflow-wrap: anywhere; }
.result-facts { display: flex; flex-wrap: wrap; gap: 6px 14px; color: #dccce0; font-size: 14px; }
.result-basis-row { display: grid; gap: 5px; padding-top: 9px; border-top: 1px solid #ba965c45; line-height: 1.55; overflow-wrap: anywhere; }
.result-card-compact { grid-template-columns: minmax(0, 1fr); }
@media (max-width: 767px) {
  .result-card-layout { grid-template-columns: minmax(0, 1fr); }
}
</style>
