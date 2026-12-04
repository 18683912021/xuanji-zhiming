<script lang="ts">
// #ifdef H5
// Touch browsers do not always give the tapped control keyboard focus.
let pointerTrigger: HTMLElement | undefined
const openDialogs: HTMLDialogElement[] = []
window.addEventListener('pointerdown', (event) => {
  pointerTrigger = event.target instanceof Element
    ? event.target.closest<HTMLElement>('button, a[href], [tabindex="0"], [role="button"], uni-button')
      ?? undefined
    : undefined
}, true)
window.addEventListener('keydown', () => { pointerTrigger = undefined }, true)
// #endif
// #ifdef MP-WEIXIN
import { shallowReactive } from 'vue'
// WeChat allows one native back interceptor per page. Other layers keep
// their own portal and scroll position while the first one owns the interceptor.
const pageLayers = new WeakMap<object, Array<() => void>>()
// #endif
</script>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
// #ifdef H5
import { trackModalHistory } from '../shared/modalHistory'
// #endif

const props = defineProps<{ label: string; skipHistory?: boolean; preventClose?: boolean; passThrough?: boolean }>()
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
  if (['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) {
    const option = event.target instanceof HTMLElement ? event.target.closest<HTMLElement>('[aria-pressed], [role="option"]') : null
    const group = option?.parentElement
    if (!option || !group || option.closest('dialog') !== dialog.value) return
    const options = Array.from(group.children).filter((node): node is HTMLElement =>
      node instanceof HTMLElement && node.matches('[aria-pressed], [role="option"]') && !node.hasAttribute('disabled'))
    const i = options.indexOf(option)
    if (i < 0) return
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? options.length - 1
      : (i + (['ArrowUp', 'ArrowLeft'].includes(event.key) ? -1 : 1) + options.length) % options.length
    event.preventDefault()
    options[next]?.focus()
    return
  }
  if (event.key !== 'Tab' || event.defaultPrevented || !dialog.value?.open) return
  if ((event.target as Element)?.closest('dialog') !== dialog.value) return
  const stops = Array.from(dialog.value.querySelectorAll<HTMLElement>(
    'a[href], button, input, select, textarea, [tabindex]',
  )).filter(node => node.closest('dialog') === dialog.value && node.tabIndex >= 0 && node.getClientRects().length > 0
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
  openDialogs.push(node)
  node.showModal()
  node.querySelector<HTMLElement>('[data-modal-focus]')?.focus({ preventScroll: true })
  if (!props.skipHistory) release = trackModalHistory(requestClose)
})

onBeforeUnmount(() => {
  const node = dialog.value
  if (!node) return
  const wasTop = openDialogs.at(-1) === node
  openDialogs.splice(openDialogs.indexOf(node), 1)
  const parent = openDialogs.at(-1)
  node.close()
  const restore = () => {
    if (!wasTop || openDialogs.at(-1) !== parent || origin?.url !== location.href) return
    if (window.scrollY !== origin.top) window.scrollTo({ top: origin.top, behavior: 'instant' })
    if (trigger?.isConnected) trigger.focus({ preventScroll: true })
  }
  restore()
  void release?.().then(restore)
})
// #endif

// #ifdef MP-WEIXIN
const shown = ref(true)
const hasPageContainer = uni.canIUse('page-container')
const owner = getCurrentPages().at(-1)!
const layers = pageLayers.get(owner) || shallowReactive<Array<() => void>>([])
const closeLayer = () => emit('close')
pageLayers.set(owner, layers)
layers.push(closeLayer)
const rank = computed(() => layers.indexOf(closeLayer))
onBeforeUnmount(() => {
  layers.splice(layers.indexOf(closeLayer), 1)
  if (!layers.length) pageLayers.delete(owner)
})

let leaving = false
let finishRelease: (() => void) | undefined
function didLeave() {
  if (leaving) { finishRelease?.(); return }
  layers.at(-1)?.()
  void nextTick(() => { if (!leaving) shown.value = true })
}
// #endif

async function releaseNativeScroll() {
  // #ifdef MP-WEIXIN
  leaving = true
  if (!hasPageContainer || rank.value !== 0 || !shown.value) return
  // Native page-container restores the page offset on hide. Removing it while
  // shown can leave the underlying page clipped to a single viewport.
  await new Promise<void>(resolve => {
    const timer = setTimeout(done, 350)
    function done() { clearTimeout(timer); finishRelease = undefined; resolve() }
    finishRelease = done
    shown.value = false
  })
  // #endif
}
defineExpose({ releaseNativeScroll })
</script>

<template>
  <!-- #ifdef H5 -->
  <dialog ref="dialog" class="web-modal-layer" :aria-label="label" @cancel.prevent="requestClose" @keydown="containTab">
    <slot />
  </dialog>
  <!-- #endif -->
  <!-- #ifdef MP-WEIXIN -->
  <root-portal>
    <page-container v-if="hasPageContainer && rank === 0" :show="shown" :overlay="false" :duration="0" :z-index="1999"
      position="bottom" custom-style="height:1px;background:transparent" :lock-scroll="!passThrough"
      @beforeleave="shown = false" @afterleave="didLeave" />
    <view class="portal-layer" :style="{ zIndex: 2100 + rank, pointerEvents: rank === layers.length - 1 && !passThrough ? 'auto' : 'none' }"
      :aria-hidden="rank !== layers.length - 1 || passThrough">
      <slot />
    </view>
  </root-portal>
  <!-- #endif -->
</template>

<style scoped>
/* #ifdef MP-WEIXIN */
.portal-layer { position: fixed; inset: 0; }
/* #endif */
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
