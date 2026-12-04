<script setup lang="ts">
import CopyButton from '../../components/CopyButton.vue'
import InterpretationPanel from '../divination/InterpretationPanel.vue'
import { mansionGuide } from './chartInterpretation'
import DetailDialog from '../../components/DetailDialog.vue'
import { mansionGroupNotes, mansionMethodBasis, mansionMethodLabel, mansionReference, mansionSource, sukuyoSource, type Mansion, type MansionDay } from './mansions'

defineProps<{ mansion: Mansion; artwork?: string; context?: string; facts?: MansionDay; timezone?: string }>()
defineEmits<{ close: [] }>()
</script>

<template>
  <DetailDialog :title="mansion.id + '宿'" :category="mansion.groupName" return-label="关闭星宿图鉴" @close="$emit('close')">
    <view class="stack">
      <view v-if="artwork" class="detail-art" :class="mansion.group">
        <image class="group-sheet" :src="artwork" mode="scaleToFill" aria-hidden="true" />
      </view>
      <text v-if="context" class="gold small">{{ context }}</text>
      <text class="panel-head">{{ mansion.label }}</text>
      <text>{{ mansion.groupName }} · 方位{{ mansionGroupNotes[mansion.group].direction }} · {{ facts?.method === 'sukuyo27' ? '二十七宿' : '二十八宿' }}第 {{ facts?.order || mansion.order }} 宿</text>
      <text>七曜属{{ mansion.luminary }} · 配兽{{ mansion.animal }}</text>
      <text>{{ mansionGroupNotes[mansion.group].meaning }}</text>
      <text v-if="facts" class="gold small">采用公历 {{ facts.date }} · {{ timezone || '出生当地日期' }}</text>
      <text v-if="facts?.fullMoon">农历{{ facts.lunar }} · 本月望宿{{ facts.fullMoon }}宿</text>
      <text v-else-if="facts">农历{{ facts.lunar }} · 日支{{ facts.branch }} · {{ facts.weekday }}</text>
      <text class="muted small">{{ mansionMethodLabel(facts?.method || 'daily28') }} · {{ mansionMethodBasis(facts?.method || 'daily28') }}</text>
      <view v-if="facts?.method === 'sukuyo27'" class="actions">
        <!-- #ifdef H5 -->
        <a class="link" :href="sukuyoSource" target="_blank" rel="noopener noreferrer">查《宿曜经》生日取宿</a>
        <!-- #endif -->
        <!-- #ifdef MP-WEIXIN -->
        <CopyButton :value="sukuyoSource" label="复制《宿曜经》取宿出处" />
        <!-- #endif -->
      </view>
      <view v-else class="actions">
        <!-- #ifdef H5 -->
        <a class="link" :href="mansionSource" target="_blank" rel="noopener noreferrer">查 Lunar 值日表</a>
        <a class="link" :href="mansionReference" target="_blank" rel="noopener noreferrer">查《协纪辨方书》</a>
        <!-- #endif -->
        <!-- #ifdef MP-WEIXIN -->
        <CopyButton :value="mansionSource" label="复制值日表出处" />
        <!-- #endif -->
      </view>
    </view>
    <InterpretationPanel v-if="!facts" :document="mansionGuide('atlas',mansion)" button-only label="核对图鉴里的宿序与四象" />
  </DetailDialog>
</template>

<style scoped>
.detail-art { position: relative; overflow: hidden; aspect-ratio: 2; border: 1px solid #c49a6340; border-radius: 11px; }
.group-sheet { position: absolute; width: 200%; height: 200%; top: 0; left: 0; }
.north .group-sheet, .south .group-sheet { left: -100%; }
.west .group-sheet, .south .group-sheet { top: -100%; }
</style>
