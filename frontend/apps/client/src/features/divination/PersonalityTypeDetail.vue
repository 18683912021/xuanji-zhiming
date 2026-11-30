<script setup lang="ts">
import { computed } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import { personalityCatalog } from './personality'

const props = defineProps<{ code: string }>()
defineEmits<{ close: [] }>()
const guide = computed(() => personalityCatalog.types[props.code])
</script>

<template>
  <DetailDialog v-if="guide" :title="code + ' · ' + guide.title" category="四维偏好图鉴" return-label="返回原处" @close="$emit('close')">
    <view class="stack">
      <text>{{ guide.description }}</text>
      <view v-for="(axis, index) in personalityCatalog.axes" :key="axis.id" class="row">
        <text>{{ axis.symbol }} · {{ axis.name }}</text>
        <text class="gold">{{ code[index] === axis.left ? axis.left_label : axis.right_label }}</text>
      </view>
      <text class="field-label">试着观察</text>
      <text>{{ guide.reflection }}</text>
      <text class="muted small">这是对偏好组合的描述。你在不同环境下可能采用不同做法。</text>
    </view>
  </DetailDialog>
</template>
