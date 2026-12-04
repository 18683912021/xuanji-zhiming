<script lang="ts">
export type PickerOption = { value: string; label: string }
export type PickerColumn = { label: string; value: string; options: PickerOption[] }
</script>

<script setup lang="ts">
import DetailDialog from './DetailDialog.vue'
import ScrollRegion from './ScrollRegion.vue'
import { computed, getCurrentInstance, nextTick, ref } from 'vue'

const props = defineProps<{
  label: string
  display: string
  options?: PickerOption[]
  columns?: PickerColumn[]
  value?: string
  disabled?: boolean
  invalid?: string
}>()
const emit = defineEmits<{
  open: []
  pick: [column: number, value: string]
  confirm: []
  'update:modelValue': [value: string]
}>()
const opened = ref(false)
let commit: (() => void) | undefined
const dialog = ref<InstanceType<typeof DetailDialog>>()
const pickerId = 'picker-' + getCurrentInstance()!.uid
const initialTargets = ref<string[]>([])
function optionId(column: number, row: number) {
  return pickerId + '-' + column + '-' + row
}
const visibleColumns = computed(() => props.columns || [{ label: props.label, value: props.value ?? '', options: props.options || [] }])

async function open() {
  if (props.disabled) return
  emit('open')
  commit = undefined
  await nextTick()
  initialTargets.value = visibleColumns.value.map((column, index) => {
    const selected = column.options.findIndex((item) => item.value === column.value)
    return optionId(index, Math.max(0, selected - 2))
  })
  opened.value = true
}
function close() {
  dialog.value?.dismiss()
}
function finish() {
  opened.value = false
  commit?.()
  commit = undefined
}
function choose(column: number, value: string) {
  if (props.columns) emit('pick', column, value)
  else {
    commit = () => emit('update:modelValue', value)
    close()
  }
}
function confirm() {
  if (props.invalid) return
  commit = () => emit('confirm')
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
    <DetailDialog v-if="opened" ref="dialog" :title="label" @close="finish">
        <view class="columns" :class="{ 'single-column': !columns }">
          <view v-for="(column, columnIndex) in visibleColumns" :key="column.label" class="picker-column">
            <text v-if="columns" class="column-label">{{ column.label }}</text>
            <ScrollRegion class="option-scroll" :label="column.label" :target="initialTargets[columnIndex]">
              <button v-for="(option, rowIndex) in column.options" :key="option.value" :id="optionId(columnIndex, rowIndex)"
                class="picker-option" :class="{ selected: column.value === option.value }"
                role="button" :aria-pressed="column.value === option.value" tabindex="0"
                @tap="choose(columnIndex, option.value)" @keydown.enter.prevent="choose(columnIndex, option.value)">
                {{ option.label }}
              </button>
            </ScrollRegion>
          </view>
        </view>
      <template v-if="columns" #footer>
        <text v-if="invalid" class="error" role="alert">{{ invalid }}</text>
        <button class="btn primary" :disabled="!!invalid" :aria-disabled="!!invalid" @tap="confirm">确认</button>
      </template>
    </DetailDialog>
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
  font-size: var(--reader-label);
}
.trigger-label { min-width: 0; white-space: normal; overflow-wrap: anywhere; }
.trigger-arrow { color: #dfbd85; flex: 0 0 auto; }
.columns { display: flex; min-width: 0; gap: 6px; }
.picker-column { flex: 1; min-width: 0; }
.column-label { display: block; margin-bottom: 5px; text-align: center; font-size: var(--reader-label); color: #d0c0d7; }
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
  min-height: 44px;
  line-height: 1.45;
  padding: 5px 2px;
  border-bottom: 1px solid #bea1cc21;
  border-radius: 0;
  font-size: var(--dense-type);
  white-space: normal;
}
.single-column .picker-option { padding: 7px 9px; text-align: left; line-height: 1.5; overflow-wrap: anywhere; }
.picker-option.selected {
  background: #68485583;
  color: #ffdda0;
  box-shadow: inset 0 1px #f3d49b39, inset 0 -1px #f3d49b2c;
}
@media (max-height: 480px) {
  .option-scroll { height: 29vh; }
}
</style>
