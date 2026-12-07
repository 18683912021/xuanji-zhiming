<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'

const props = withDefaults(defineProps<{
  id: string
  label: string
  modelValue: string
  placeholder?: string
  hint?: string
  autocomplete?: string
  kind?: 'text' | 'password' | 'number' | 'email'
  limit?: number
  error?: string
  focusRequest?: number
}>(), { kind: 'text', limit: 128 })
const emit = defineEmits<{ 'update:modelValue': [value: string]; confirm: [] }>()
const revealed = ref(false)
const focused = ref(false)
watch(() => props.focusRequest, async request => {
  if (!request) return
  focused.value = false
  await nextTick()
  focused.value = true
  // #ifdef H5
  document.getElementById(props.id)?.focus()
  // #endif
})
function input(event: Event) {
  const value = (event as CustomEvent<{ value: string }>).detail?.value ?? (event.target as HTMLInputElement)?.value
  emit('update:modelValue', value || '')
}
// #ifdef H5
function confirmWeb(event: KeyboardEvent) {
  if (event.isComposing) return
  event.preventDefault()
  emit('confirm')
}
// #endif
</script>

<template>
  <view class="credential-field">
    <label class="credential-label" :for="id">{{ label }}</label>
    <view class="credential-input">
      <!-- #ifdef H5 -->
      <!-- Use a native input so a quick edit and submit reads the latest value. -->
      <component :is="'input'" :id="id" class="credential-web-input" :value="modelValue" :placeholder="placeholder" :autocomplete="autocomplete"
        :aria-label="label" :aria-invalid="Boolean(error)" :aria-describedby="error ? id + '-error' : hint ? id + '-hint' : undefined"
        :type="kind === 'password' && !revealed ? 'password' : kind === 'email' ? 'email' : 'text'"
        :inputmode="kind === 'number' ? 'numeric' : kind === 'email' ? 'email' : undefined" :maxlength="limit" @input="input" @keydown.enter="confirmWeb" />
      <!-- #endif -->
      <!-- #ifdef MP-WEIXIN -->
      <input
        :id="id" :value="modelValue" :aria-label="label" :aria-invalid="Boolean(error)" :placeholder="placeholder"
        :cursor-spacing="76" :focus="focused" @blur="focused = false"
        :type="kind === 'number' ? 'number' : 'text'" :password="kind === 'password' && !revealed"
        :maxlength="limit" placeholder-class="credential-placeholder"
        :confirm-type="kind === 'password' ? 'go' : 'next'"
        @input="input" @confirm="$emit('confirm')"
      />
      <!-- #endif -->
      <button v-if="kind === 'password'" class="credential-reveal" role="button" tabindex="0" @keydown.enter.prevent="revealed = !revealed" @keydown.space.prevent="revealed = !revealed"
        :aria-label="(revealed ? '隐藏' : '显示') + label" @tap="revealed = !revealed">
        {{ revealed ? '隐藏' : '显示' }}
      </button>
      <slot />
    </view>
    <text v-if="error" :id="id + '-error'" class="credential-error" role="alert">{{ error }}</text>
    <text v-else-if="hint" :id="id + '-hint'" class="credential-hint">{{ hint }}</text>
  </view>
</template>

<style scoped>
.credential-field { min-width: 0; }
.credential-label { display: block; margin-bottom: 5px; font-size: 13px; color: #f0e6f2; text-shadow: 0 1px 5px #08040d; }
.credential-input {
  display: flex;
  align-items: center;
  min-height: 46px;
  border: 1px solid #bda08079;
  border-radius: 7px;
  background: linear-gradient(180deg, #08051037, #160e2220 57%, #36243c25);
  box-shadow: inset 0 2px 5px #09050e9c, inset 0 -1px #edd6a327, 0 1px #07040d99;
}
.credential-input:focus-within {
  border-color: #d2ad6f;
  box-shadow: inset 0 2px 5px #09050e9c, inset 0 -1px #edd6a335, 0 0 0 2px #d6b66c2a;
}
.credential-input input {
  flex: 1;
  min-width: 0;
  min-height: 44px;
  padding: 0 11px;
  color: #f3edf7;
  font-size: 15px;
}
.credential-web-input { border: 0; outline: 0; background: transparent; }
.credential-web-input::placeholder { color: #aca0b9; }
.credential-placeholder { color: #aca0b9; }
.credential-reveal {
  padding: 10px 12px;
  color: #d4bdd9;
  background: transparent;
  font-size: 12px;
}
.credential-error { display: block; margin-top: 4px; font-size: 12px; color: #ffc1c4; }
.credential-hint { display: block; margin-top: 4px; font-size: 12px; color: #c1b0cd; }
</style>
