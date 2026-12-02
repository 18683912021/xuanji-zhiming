<script setup lang="ts">
import { ref, watch } from 'vue'

defineOptions({ options: { virtualHost: true } })
const props = withDefaults(defineProps<{ value?: string | null; label: string; variant?: 'link' | 'btn' | 'btn primary' }>(), { variant:'link' })
const status = ref('')
watch(() => props.value, () => { status.value = '' })
function copy() {
  const data = props.value
  if (!data) return
  uni.setClipboardData({ data, showToast:false,
    success:() => { if (props.value === data) status.value = '已复制' },
    fail:() => { if (props.value === data) status.value = '复制失败，重试' },
  })
}
</script>

<template>
  <button :class="variant" :disabled="!value" :aria-label="status ? label + '，' + status : label" aria-live="polite" @tap="copy">{{ status || label }}</button>
</template>
