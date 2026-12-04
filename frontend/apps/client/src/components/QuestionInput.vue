<script setup lang="ts">
// #ifdef H5
import { defineComponent, h } from 'vue'
// #endif

const question = defineModel<string>({ required: true })
withDefaults(defineProps<{ label?: string; placeholder: string; disabled?: boolean }>(), { label: '我的问题' })

// #ifdef H5
const WebTextarea = defineComponent({
  props: { modelValue: String, label: String, placeholder: String, disabled: Boolean },
  emits: ['update:modelValue'],
  setup: (field, { emit }) => () => h('textarea', {
    class: 'field area question-input-area',
    'aria-label': field.label,
    value: field.modelValue,
    disabled: field.disabled,
    placeholder: field.placeholder,
    maxlength: 160,
    onInput: (event: Event) => emit('update:modelValue', (event.target as HTMLTextAreaElement).value),
  }),
})
// #endif
</script>

<template>
  <view class="question-input">
    <text class="field-label">{{ label }} <text class="question-input-optional">选填</text></text>
    <!-- #ifdef H5 -->
    <WebTextarea v-model="question" :label="label" :disabled="disabled" :placeholder="placeholder" />
    <!-- #endif -->
    <!-- #ifdef MP-WEIXIN -->
    <textarea v-model="question" class="field area question-input-area" :aria-label="label" :cursor-spacing="90"
      :disabled="disabled" maxlength="160" :placeholder="placeholder" />
    <!-- #endif -->
  </view>
</template>

<style scoped>
.question-input { min-width: 0; }
.question-input .field-label { margin: 0 0 8px; color: #f7e9e2; }
.question-input-optional { margin-left: 4px; color: #d3bfd2; font-size: 12px; font-weight: 400; }
.question-input .question-input-area {
  box-sizing: border-box;
  width: 100%;
  height: 82px;
  min-height: 0;
  resize: vertical;
  background: #1a11277d;
  border: 1px solid #b191777c;
  box-shadow: inset 0 2px 6px #120a1a45;
  color: #fbf2ec;
}
@media (max-width: 767px) {
  .question-input .question-input-area { height: 72px; }
}
</style>
