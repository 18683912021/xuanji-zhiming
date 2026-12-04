<script setup lang="ts">
import { computed, ref } from 'vue'
import SelectField from './SelectField.vue'
import type { SelectColumn } from '../shared/dropdown'
import { dateKey } from '../shared/storage'

defineOptions({ options: { virtualHost: true } })
const props = defineProps<{ label: string; modelValue: string; mode?: 'date' | 'time'; start?: string; end?: string }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
const time = computed(() => props.mode === 'time')
const lower = computed(() => props.start || (time.value ? '00:00' : '1900-01-01'))
const upper = computed(() => props.end || (time.value ? '23:59' : '2099-12-31'))
const parts = ref<number[]>([])
const padded = (value: number) => String(value).padStart(2, '0')
const draft = computed(() => parts.value.map(padded).join(time.value ? ':' : '-'))
function open() {
  const initial = props.modelValue || (time.value ? lower.value : dateKey())
  const bounded = initial < lower.value ? lower.value : initial > upper.value ? upper.value : initial
  parts.value = time.value ? bounded.slice(0, 5).split(':').map(Number) : bounded.split('-').map(Number)
}
function column(label: string, index: number, start: number, end: number): SelectColumn {
  return { label, value: padded(parts.value[index] ?? start), options: Array.from({ length: Math.max(0, end - start + 1) }, (_, i) => {
    const value = padded(start + i)
    return { value, label: value + label }
  }) }
}
const columns = computed(() => {
  if (!parts.value.length) return []
  const separator = time.value ? ':' : '-'
  const [lo, midLo, dayLo] = lower.value.split(separator).map(Number)
  const [hi, midHi, dayHi] = upper.value.split(separator).map(Number)
  const [first = lo!, second = 1] = parts.value
  if (time.value) return [column('时', 0, lo!, hi!), column('分', 1, first === lo ? midLo! : 0, first === hi ? midHi! : 59)]
  return [column('年', 0, lo!, hi!), column('月', 1, first === lo ? midLo! : 1, first === hi ? midHi! : 12),
    column('日', 2, first === lo && second === midLo ? dayLo! : 1,
      first === hi && second === midHi ? dayHi! : new Date(Date.UTC(first, second, 0)).getUTCDate())]
})
function pick(index: number, value: string) {
  parts.value[index] = Number(value)
  // A change of year/month can remove the current day, including February 29.
  for (let i = index + 1; i < columns.value.length; i++) {
    const options = columns.value[i]!.options
    if (options.length) parts.value[i] = Math.min(Number(options.at(-1)!.value), Math.max(Number(options[0]!.value), parts.value[i]!))
  }
}
</script>
<template>
  <SelectField :label="label" :display="modelValue || (time ? '选择时刻' : '选择日期')" :columns="columns"
    :invalid="lower > upper ? '当前没有可选范围' : undefined" @open="open" @pick="pick"
    @confirm="emit('update:modelValue', draft)" />
</template>
