<script setup lang="ts">
import DetailDialog from '../../components/DetailDialog.vue'
import type { Mansion } from './mansions'

defineProps<{ mansion: Mansion; artwork?: string }>()
defineEmits<{ close: [] }>()
</script>

<template>
  <DetailDialog :title="mansion.id + '宿'" :category="mansion.groupName" return-label="关闭星宿图鉴" @close="$emit('close')">
    <view class="stack">
      <view v-if="artwork" class="detail-art" :class="mansion.group">
        <image class="group-sheet" :src="artwork" mode="scaleToFill" aria-hidden="true" />
      </view>
      <text class="panel-head">{{ mansion.label }}</text>
      <text>{{ mansion.groupName }} · 二十八宿第 {{ mansion.order }} 宿</text>
      <text>七曜属{{ mansion.luminary }} · 配兽{{ mansion.animal }}</text>
      <text class="muted small">宿名、四象和配日七曜取传统历法编目。</text>
    </view>
  </DetailDialog>
</template>

<style scoped>
.detail-art { position: relative; overflow: hidden; aspect-ratio: 2; border: 1px solid #c49a6340; border-radius: 11px; }
.group-sheet { position: absolute; width: 200%; height: 200%; top: 0; left: 0; }
.north .group-sheet, .south .group-sheet { left: -100%; }
.west .group-sheet, .south .group-sheet { top: -100%; }
</style>
