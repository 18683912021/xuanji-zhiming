<script setup lang="ts">
import { computed, ref } from 'vue'
import SelectField from '../../components/SelectField.vue'
import { situationOptions, usedSituation, type Situation } from './situation'
const props = defineProps<{ modelValue?: Situation; relationship?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: Situation] }>()
const more = ref(false)
const used = computed(() => usedSituation(props.modelValue))
function change(field: keyof Situation, value: string) {
  emit('update:modelValue', usedSituation({ ...props.modelValue, [field]: value }) || {})
}
</script>
<template>
  <view class="stack">
    <SelectField label="这件事到了哪一步？（可跳过）" :model-value="modelValue?.stage || ''" :options="situationOptions('stage')" @update:model-value="change('stage', $event)" />
    <button class="link" :aria-expanded="more" @tap="more = !more">{{ more ? '收起补充项' : '补充观察期限或关系' }}</button>
    <template v-if="more">
      <SelectField label="想观察多久" :model-value="modelValue?.horizon || ''" :options="situationOptions('horizon')" @update:model-value="change('horizon', $event)" />
      <SelectField label="涉及哪种关系（可选）" :model-value="modelValue?.relationship || ''" :options="situationOptions('relationship')" @update:model-value="change('relationship', $event)" />
    </template>
    <text v-if="used" class="muted small">本次采用 · {{ Object.values(used).join(' · ') }}</text>
  </view>
</template>
