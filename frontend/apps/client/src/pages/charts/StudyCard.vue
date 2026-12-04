<script setup lang="ts">
import type { Insight } from '../../features/charts/study'
defineProps<{ insight: Insight }>()
defineEmits<{ inspect: [insight: Insight] }>()
</script>

<template>
  <view class="insight">
    <view class="insight-heading"
      ><text class="content-title">{{ insight.title }}</text
      ><button class="inspect action-button" role="button" tabindex="0" aria-haspopup="dialog" @keydown.enter.prevent="$emit('inspect', insight)" @keydown.space.prevent="$emit('inspect', insight)" :aria-label="'查看依据 · ' + insight.title" @tap="$emit('inspect', insight)">
        查看依据
      </button></view
    >
    <text class="observation">{{ insight.text }}</text>
    <text v-if="insight.evidence[0]" class="fact">{{ insight.evidence[0].value }}</text>
    <text class="advice">{{ insight.advice }}</text>
  </view>
</template>

<style scoped>
.insight {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 20px 0;
  border-top: 1px solid rgba(214, 182, 108, 0.21);
  min-width: 0;
}
.insight-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  color: #f7edd4;
  font-size: 20px;
  font-weight: 600;
}
.inspect {
  margin: 0;
  background: transparent;
  color: #e2c488;
  border: 1px solid rgba(214, 182, 108, 0.36);
  border-radius: 20px;
  padding: 5px 12px;
  font-size: 12px;
  flex-shrink: 0;
  line-height: 1.5;
}
.observation {
  color: #f0eaf6;
  line-height: 1.7;
}
.fact {
  color: #c5b6d2;
  font-size: 13px;
  line-height: 1.65;
}
.advice {
  color: #e0cdae;
  line-height: 1.7;
  font-size: 14px;
  border-left: 2px solid #937743;
  padding-left: 10px;
}
</style>
