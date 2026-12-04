<script setup lang="ts">
import { computed, ref } from 'vue'
import ColumnPicker, { type PickerColumn } from '../../components/ColumnPicker.vue'
import { dateKey } from '../../shared/storage'

const props = defineProps<{ label: string; modelValue: string; mode?: 'time'; start?: string; end?: string }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
const parts = ref<string[]>([])
const time = computed(() => props.mode === 'time')
const draft = computed(() => parts.value.join(time.value ? ':' : '-'))
function open() {
  const initial = props.modelValue || (time.value ? '00:00' : dateKey())
  parts.value = initial.split(time.value ? ':' : '-')
}
function column(label: string, index: number, start: number, end: number): PickerColumn {
  return { label, value: parts.value[index] || '', options: Array.from({ length: end - start + 1 }, (_, i) => {
    const value = String(i + start).padStart(2, '0')
    return { value, label: value + label }
  }) }
}
const columns = computed(() => {
  if (time.value) return [column('时', 0, 0, 23), column('分', 1, 0, 59)]
  return [column('年', 0, Number((props.start || '1901').slice(0, 4)), Number((props.end || dateKey()).slice(0, 4))),
    column('月', 1, 1, 12), column('日', 2, 1, 31)]
})
const invalid = computed(() => {
  if (!parts.value.length || time.value) return ''
  const [year = 0, month = 0, day = 0] = parts.value.map(Number)
  if (day > new Date(Date.UTC(year, month, 0)).getUTCDate()) return '所选月份没有这一天，请重新选日。'
  if ((props.start && draft.value < props.start) || (props.end && draft.value > props.end)) return '请选择允许范围内的出生日期。'
  return ''
})
</script>
<template>
  <view>
    <text class="field-label">{{ label }}</text>
    <ColumnPicker :label="label" :display="modelValue || (time ? '选择时刻' : '选择日期')" :columns="columns" :invalid="invalid"
      @open="open" @pick="(index, value) => { parts[index] = value }" @confirm="emit('update:modelValue', draft)" />
  </view>
</template>
