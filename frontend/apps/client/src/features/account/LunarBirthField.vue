<script setup lang="ts">
import { computed } from 'vue'
import SelectField from '../../components/SelectField.vue'
import { lunarMonthsIn } from '../charts/bazi'

type LunarDate = { year: string; month: string; day: string }
const props = defineProps<{ modelValue: LunarDate; lastYear: number }>()
const emit = defineEmits<{ 'update:modelValue': [value: LunarDate] }>()
const years = computed(() => Array.from({ length: props.lastYear - 1900 }, (_, i) => {
  const year = String(props.lastYear - i)
  return { value: year, label: year + ' 年' }
}))
const lunarMonths = computed(() => props.modelValue.year ? lunarMonthsIn(Number(props.modelValue.year)) : [])
const months = computed(() => {
  const choices = lunarMonths.value.map((item) => {
    const month = item.getMonth()
    return { value: String(month), label: (month < 0 ? '闰 ' : '') + Math.abs(month) + ' 月' }
  })
  const current = props.modelValue.month
  if (current && !choices.some(option => option.value === current)) {
    choices.push({ value: current, label: '闰 ' + Math.abs(Number(current)) + ' 月（本年无此月）' })
  }
  return choices
})
const days = Array.from({ length: 30 }, (_, i) => ({ value: String(i + 1), label: (i + 1) + ' 日' }))
</script>

<template>
  <view class="lunar-birth-fields">
    <SelectField label="农历年" :model-value="modelValue.year" :options="years"
      @update:model-value="emit('update:modelValue', { ...modelValue, year: $event })" />
    <SelectField v-if="modelValue.year" label="农历月" :model-value="modelValue.month" :options="months"
      @update:model-value="emit('update:modelValue', { ...modelValue, month: $event })" />
    <SelectField v-if="modelValue.month" label="农历日" :model-value="modelValue.day" :options="days"
      @update:model-value="emit('update:modelValue', { ...modelValue, day: $event })" />
  </view>
</template>

<style scoped>
.lunar-birth-fields { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
</style>
