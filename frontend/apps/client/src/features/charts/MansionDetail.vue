<script setup lang="ts">
import DetailDialog from '../../components/DetailDialog.vue'
import { mansionReference, mansionRule, mansionSource, type Mansion } from './mansions'

defineProps<{ mansion: Mansion; artwork?: string; context?: string }>()
defineEmits<{ close: [] }>()
function copySource() { uni.setClipboardData({ data: mansionSource }) }
</script>

<template>
  <DetailDialog :title="mansion.id + '宿'" :category="mansion.groupName" return-label="关闭星宿图鉴" @close="$emit('close')">
    <view class="stack">
      <view v-if="artwork" class="detail-art" :class="mansion.group">
        <image class="group-sheet" :src="artwork" mode="scaleToFill" aria-hidden="true" />
      </view>
      <text v-if="context" class="gold small">{{ context }}</text>
      <text class="panel-head">{{ mansion.label }}</text>
      <text>{{ mansion.groupName }} · 二十八宿第 {{ mansion.order }} 宿</text>
      <text>七曜属{{ mansion.luminary }} · 配兽{{ mansion.animal }}</text>
      <text class="muted small">{{ mansionRule }}。宿名、四象和配日七曜取传统历法编目。</text>
      <view class="actions">
        <!-- #ifdef H5 -->
        <a class="link" :href="mansionSource" target="_blank" rel="noopener noreferrer">查 Lunar 值日表</a>
        <a class="link" :href="mansionReference" target="_blank" rel="noopener noreferrer">查《协纪辨方书》</a>
        <!-- #endif -->
        <!-- #ifdef MP-WEIXIN -->
        <button class="link" @tap="copySource">复制值日表出处</button>
        <!-- #endif -->
      </view>
    </view>
  </DetailDialog>
</template>

<style scoped>
.detail-art { position: relative; overflow: hidden; aspect-ratio: 2; border: 1px solid #c49a6340; border-radius: 11px; }
.group-sheet { position: absolute; width: 200%; height: 200%; top: 0; left: 0; }
.north .group-sheet, .south .group-sheet { left: -100%; }
.west .group-sheet, .south .group-sheet { top: -100%; }
</style>
