<script lang="ts">
export type PickerOption = { value: string; label: string }
export type PickerColumn = { label: string; value: string; options: PickerOption[] }
</script>

<script setup lang="ts">
// #ifdef H5
import WebModalLayer from '../../components/WebModalLayer.vue'
// #endif
import { computed, nextTick, ref } from 'vue'

const props = defineProps<{
  label: string
  display: string
  options?: PickerOption[]
  columns?: PickerColumn[]
  value?: string
  disabled?: boolean
}>()
const emit = defineEmits<{
  open: []
  pick: [column: number, value: string]
  confirm: []
  'update:modelValue': [value: string]
}>()
const opened = ref(false)
const scrollPositions = ref<number[]>([])
const visibleColumns = computed(() => props.columns || [{ label: props.label, value: props.value ?? '', options: props.options || [] }])

async function open() {
  if (props.disabled) return
  emit('open')
  scrollPositions.value = []
  opened.value = true
  await nextTick()
  scrollPositions.value = visibleColumns.value.map((column) => {
    const selected = column.options.findIndex((item) => item.value === column.value)
    return Math.max(0, selected - 2) * 42
  })
}
function close() {
  opened.value = false
}
function choose(column: number, value: string) {
  if (props.columns) emit('pick', column, value)
  else {
    emit('update:modelValue', value)
    close()
  }
}
function confirm() {
  emit('confirm')
  close()
}
</script>

<template>
  <view class="picker-field">
    <button class="picker-trigger" role="button" :aria-label="label + ' · ' + display"
      :aria-expanded="opened" :disabled="disabled" tabindex="0" @tap="open" @keydown.enter.prevent="open" @keydown.space.prevent="open">
      <text class="trigger-label">{{ display }}</text>
      <text class="trigger-arrow" aria-hidden="true">⌄</text>
    </button>
    <!-- #ifdef H5 -->
    <WebModalLayer v-if="opened" :label="label" @close="close">
    <!-- #endif -->
    <view v-if="opened" class="picker-overlay" @tap.self="close" @keydown.esc.stop="close">
      <view class="picker-dialog" role="dialog" aria-modal="true" :aria-label="label">
        <view class="dialog-head">
          <text class="dialog-title">{{ label }}</text>
          <button class="dialog-close" role="button" tabindex="0" aria-label="关闭选择"
            @tap="close" @keydown.enter.prevent="close">×</button>
        </view>
        <view class="columns" :class="{ 'single-column': !columns }">
          <view v-for="(column, columnIndex) in visibleColumns" :key="column.label" class="picker-column">
            <text v-if="columns" class="column-label">{{ column.label }}</text>
            <scroll-view class="option-scroll" scroll-y :scroll-top="scrollPositions[columnIndex]" :show-scrollbar="false">
              <button v-for="option in column.options" :key="option.value"
                class="picker-option" :class="{ selected: column.value === option.value }"
                role="button" :aria-pressed="column.value === option.value" tabindex="0"
                @tap="choose(columnIndex, option.value)" @keydown.enter.prevent="choose(columnIndex, option.value)">
                {{ option.label }}
              </button>
            </scroll-view>
          </view>
        </view>
        <view v-if="columns" class="dialog-actions">
          <button class="dialog-confirm" role="button" tabindex="0" @tap="confirm" @keydown.enter.prevent="confirm">确认</button>
        </view>
      </view>
    </view>
    <!-- #ifdef H5 -->
    </WebModalLayer>
    <!-- #endif -->
  </view>
</template>

<style scoped>
.picker-field { min-width: 0; }
.picker-trigger {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-width: 0;
  width: 100%;
  min-height: 46px;
  padding: 8px 11px;
  gap: 8px;
  margin: 0;
  border: 1px solid #bd9fbb60;
  border-radius: 8px;
  box-shadow: inset 0 2px 5px #0e071c67;
  background: linear-gradient(155deg, #120b22ae, #35234480);
  text-align: left;
  color: #f0eaf6;
  font-size: 14px;
}
.trigger-label { min-width: 0; white-space: normal; overflow-wrap: anywhere; }
.trigger-arrow { color: #dfbd85; flex: 0 0 auto; }
.picker-overlay {
  position: fixed;
  z-index: 45;
  top: var(--shell-header-height, 0px);
  right: 0;
  bottom: var(--shell-bottom-inset, 0px);
  left: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 12px;
  background: #0e0918ba;
}
.picker-dialog {
  width: 100%;
  max-width: 460px;
  padding: 14px;
  border: 1px solid #ccaa827d;
  border-radius: 14px;
  background: linear-gradient(148deg, #30213d, #1b1228 78%);
  box-shadow: inset 0 1px 0 #f4d09c3d, 0 16px 44px #090511c2;
  color: #f0eaf6;
}
.dialog-head, .dialog-actions { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.dialog-head { margin-bottom: 10px; }
.dialog-title { color: #f5dfbd; font: 600 20px/1.4 var(--serif); }
.dialog-close, .picker-option, .dialog-confirm { margin: 0; padding: 0; color: #f0eaf6; background: transparent; }
.dialog-close { width: 38px; min-height: 38px; flex-shrink: 0; color: #f0ce91; font-size: 23px; }
.columns { display: flex; min-width: 0; gap: 6px; }
.picker-column { flex: 1; min-width: 0; }
.column-label { display: block; margin-bottom: 5px; text-align: center; font-size: 12px; color: #d0c0d7; }
.option-scroll {
  display: block;
  height: min(250px, 30vh);
  border: 1px solid #baa0bb3f;
  border-radius: 6px;
  background: #150e238c;
  color-scheme: dark;
}
.option-scroll :deep(.uni-scroll-view) { scrollbar-color: #886c91 #1a1224; scrollbar-width: thin; }
.single-column .option-scroll { height: min(360px, 39vh); }
.picker-option {
  display: block;
  text-align: center;
  width: 100%;
  min-height: 42px;
  line-height: 41px;
  border-bottom: 1px solid #bea1cc21;
  border-radius: 0;
  font-size: 13px;
  white-space: normal;
}
.single-column .picker-option { padding: 7px 9px; text-align: left; line-height: 1.5; overflow-wrap: anywhere; }
.picker-option.selected {
  background: #68485583;
  color: #ffdda0;
  box-shadow: inset 0 1px #f3d49b39, inset 0 -1px #f3d49b2c;
}
.dialog-actions { margin-top: 12px; justify-content: end; }
.dialog-confirm {
  min-width: 88px;
  min-height: 38px;
  border-radius: 6px;
  background: linear-gradient(135deg, #efd096, #c2975c);
  color: #241427;
  font-weight: 600;
}
@media (max-height: 480px) {
  .option-scroll { height: 29vh; }
}
/* #ifdef H5 */
.picker-overlay { inset: 0; }
/* #endif */
</style>
