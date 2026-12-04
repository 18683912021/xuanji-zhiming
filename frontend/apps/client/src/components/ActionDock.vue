<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch, type ComponentPublicInstance } from 'vue'
import { useVisibleViewport } from '../shared/visibleViewport'
const props = withDefaults(defineProps<{ label: string; form?: boolean; pinned?: boolean }>(), { pinned: true })
const { keyboardBottom, height, top } = useVisibleViewport(() => !!props.form && props.pinned)
// #ifdef H5
const dock = ref<HTMLElement | ComponentPublicInstance>()
let scope: HTMLElement | null = null
let frame = 0
function keepFieldVisible() {
  cancelAnimationFrame(frame)
  frame = requestAnimationFrame(() => {
    const node = dock.value instanceof HTMLElement ? dock.value : dock.value?.$el as HTMLElement | undefined
    const field = document.activeElement
    if (!node || !props.form || !props.pinned || getComputedStyle(node).position !== 'fixed'
      || !(field instanceof HTMLElement) || !scope?.contains(field) || !field.matches('input, textarea')) return
    const box = field.getBoundingClientRect()
    const remaining = node.getBoundingClientRect().top - 10
    const delta = Math.min(box.bottom - remaining, box.top - (window.visualViewport?.offsetTop || 0) - 8)
    if (delta > 0) window.scrollBy({ top: Math.ceil(delta), behavior: 'instant' })
  })
}
onMounted(() => {
  if (!props.form) return
  const node = dock.value instanceof HTMLElement ? dock.value : dock.value?.$el as HTMLElement | undefined
  scope = node?.parentElement || null
  scope?.addEventListener('focusin', keepFieldVisible)
})
onBeforeUnmount(() => {
  scope?.removeEventListener('focusin', keepFieldVisible)
  cancelAnimationFrame(frame)
})
watch([height, top, () => props.pinned], keepFieldVisible, { flush: 'post' })
// #endif
defineOptions({ options: { virtualHost: true } })
</script>
<template>
  <view ref="dock" class="action-dock" :class="{ pinned }" :aria-label="label" role="group" :style="{ bottom: keyboardBottom }"><slot /></view>
</template>
<style scoped>
.action-dock { display:flex; flex-wrap:wrap; align-items:center; gap:8px; min-width:0; }
.action-dock :deep(.dock-message) { flex:1 0 100%; font-size:var(--reader-label); line-height:1.4; }
.action-dock :deep(.btn) { min-height: var(--control-height); font-size:var(--reader-label); margin:0; }
@media (max-width:767px) {
  .action-dock.pinned { position:fixed; bottom:0; left:0; right:0; z-index:21; padding:8px var(--content-gutter) max(8px, env(safe-area-inset-bottom, 0px)); background:var(--curtain); border-top:1px solid var(--gilt-edge); }
  .action-dock.pinned :deep(.btn) { flex:1 1 auto; }
  .action-dock :deep(.primary) { flex-grow:2; }
}
</style>
