<script setup lang="ts">
// #ifdef H5
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { trackModalHistory } from '../shared/modalHistory'
// #endif

const props = defineProps<{ label: string; skipHistory?: boolean }>()
const emit = defineEmits<{ close: [] }>()

// #ifdef H5
const dialog = ref<HTMLDialogElement>()
let release: (() => Promise<void>) | undefined

function containTab(event: KeyboardEvent) {
  if (event.key !== 'Tab' || event.defaultPrevented || !dialog.value?.open) return
  const stops = Array.from(dialog.value.querySelectorAll<HTMLElement>(
    'a[href], button, input, select, textarea, [tabindex]',
  )).filter(node => node.tabIndex >= 0 && node.getClientRects().length > 0
    && !node.matches(':disabled, [disabled], [aria-disabled="true"]') && !node.closest('[inert], [hidden]'))
  if (!stops.length) return
  const current = document.activeElement
  const edge = event.shiftKey ? stops[0] : stops[stops.length - 1]
  if (current !== edge && current instanceof HTMLElement && stops.includes(current)) return
  event.preventDefault()
  const next = event.shiftKey ? stops[stops.length - 1] : stops[0]
  next?.focus({ preventScroll: true })
}

onMounted(() => {
  const node = dialog.value
  if (!node) return
  node.showModal()
  if (!props.skipHistory) release = trackModalHistory(() => emit('close'))
})

onBeforeUnmount(() => {
  dialog.value?.close()
  void release?.()
})
// #endif
</script>

<template>
  <!-- #ifdef H5 -->
  <dialog ref="dialog" class="web-modal-layer" :aria-label="label" @cancel.prevent="emit('close')" @keydown="containTab">
    <slot />
  </dialog>
  <!-- #endif -->
  <!-- #ifdef MP-WEIXIN -->
  <root-portal><slot /></root-portal>
  <!-- #endif -->
</template>

<style>
/* #ifdef H5 */
.web-modal-layer {
  position: fixed;
  inset: 0;
  width: 100%;
  height: 100%;
  max-width: none;
  max-height: none;
  margin: 0;
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  overflow: hidden;
}
.web-modal-layer::backdrop { background: transparent; }
html:has(.web-modal-layer:modal) { overflow: hidden; }
/* #endif */
</style>
