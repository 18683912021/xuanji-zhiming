<script lang="ts">
// #ifdef H5
// Touch browsers do not always give the tapped control keyboard focus.
let pointerTrigger: HTMLElement | undefined
window.addEventListener('pointerdown', (event) => {
  pointerTrigger = event.target instanceof Element
    ? event.target.closest<HTMLElement>('button, a[href], [tabindex="0"], [role="button"], uni-button')
      ?? undefined
    : undefined
}, true)
window.addEventListener('keydown', () => { pointerTrigger = undefined }, true)
// #endif
</script>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
// #ifdef H5
import { trackModalHistory } from '../shared/modalHistory'
// #endif

const props = defineProps<{ label: string; skipHistory?: boolean; preventClose?: boolean }>()
const emit = defineEmits<{ close: [] }>()

// #ifdef H5
const dialog = ref<HTMLDialogElement>()
let release: (() => Promise<void>) | undefined
let trigger: HTMLElement | undefined
let origin: { url: string; top: number } | undefined

function requestClose() {
  emit('close')
  return !props.preventClose
}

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
  trigger = pointerTrigger?.isConnected ? pointerTrigger
    : document.activeElement instanceof HTMLElement ? document.activeElement : undefined
  pointerTrigger = undefined
  origin = { url: location.href, top: window.scrollY }
  node.showModal()
  node.querySelector<HTMLElement>('[data-modal-focus]')?.focus({ preventScroll: true })
  if (!props.skipHistory) release = trackModalHistory(requestClose)
})

onBeforeUnmount(() => {
  dialog.value?.close()
  if (origin?.url === location.href && window.scrollY !== origin.top) {
    window.scrollTo({ top: origin.top, behavior: 'instant' })
  }
  if (trigger?.isConnected) trigger.focus({ preventScroll: true })
  void release?.()
})
// #endif

// #ifdef MP-WEIXIN
const shown = ref(true)
const hasPageContainer = uni.canIUse('page-container')

function didLeave() {
  emit('close')
  if (props.preventClose) void nextTick(() => { shown.value = true })
}
// #endif
</script>

<template>
  <!-- #ifdef H5 -->
  <dialog ref="dialog" class="web-modal-layer" :aria-label="label" @cancel.prevent="requestClose" @keydown="containTab">
    <slot />
  </dialog>
  <!-- #endif -->
  <!-- #ifdef MP-WEIXIN -->
  <root-portal>
    <page-container v-if="hasPageContainer" :show="shown" :overlay="false" :duration="0" :z-index="2100"
      position="center" custom-style="height:100%;width:100%;background:transparent"
      @beforeleave="shown = false" @afterleave="didLeave">
      <slot />
    </page-container>
    <slot v-else />
  </root-portal>
  <!-- #endif -->
</template>

<style scoped>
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
  overscroll-behavior: none;
}
.web-modal-layer::backdrop { background: transparent; }
:global(html:has(.web-modal-layer:modal)) { overflow: hidden; }
/* #endif */
</style>
