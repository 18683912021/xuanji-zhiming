<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch, type ComponentPublicInstance } from 'vue'
// #ifdef MP-WEIXIN
import { notifyDropdownScroll } from '../shared/dropdown'
// #endif

const props = withDefaults(defineProps<{
  label: string; axis?: 'x' | 'y' | 'both'; target?: string; left?: number
}>(), { axis: 'y' })
const emit = defineEmits<{ horizontal: [left: number] }>()
defineOptions({ options: { virtualHost: true } })
// #ifdef MP-WEIXIN
function nativeScroll(event: { detail: { scrollLeft: number } }) {
  emit('horizontal', event.detail.scrollLeft)
  notifyDropdownScroll()
}
// #endif
// #ifdef H5
const region = ref<ComponentPublicInstance | HTMLElement>()
function element() {
  const node = region.value
  return node instanceof HTMLElement ? node : node?.$el as HTMLElement | undefined
}
async function position() {
  await nextTick()
  const el = element()
  if (!el) return
  if (props.left !== undefined) el.scrollLeft = props.left
  if (props.target) {
    const item = el.querySelector<HTMLElement>('#' + CSS.escape(props.target))
    if (item) el.scrollTop += item.getBoundingClientRect().top - el.getBoundingClientRect().top
  }
}
onMounted(() => {
  const el = element()
  el?.addEventListener('keydown', move)
  void position()
})
onBeforeUnmount(() => element()?.removeEventListener('keydown', move))
watch([() => props.target, () => props.left], position)
function move(event: KeyboardEvent) {
  const el = event.currentTarget as HTMLElement | null
  if (!el || event.target !== el || event.altKey || event.ctrlKey || event.metaKey) return
  const horizontal = props.axis === 'x' || (props.axis === 'both' && el.scrollWidth > el.clientWidth + 1)
  const step = horizontal ? el.clientWidth : el.clientHeight
  const directions: Record<string, number> = { [horizontal ? 'ArrowLeft' : 'ArrowUp']: -48,
    [horizontal ? 'ArrowRight' : 'ArrowDown']: 48, PageUp: -step, PageDown: step,
    Home: -el.scrollWidth - el.scrollHeight, End: el.scrollWidth + el.scrollHeight }
  const distance = directions[event.key]
  if (distance === undefined) return
  event.preventDefault()
  if (horizontal) el.scrollLeft += distance
  else el.scrollTop += distance
}
// #endif
</script>
<template>
  <!-- #ifdef H5 -->
  <view ref="region" class="scroll-region" :class="'scroll-' + axis" tabindex="0" role="region" :aria-label="label"><slot /></view>
  <!-- #endif -->
  <!-- #ifdef MP-WEIXIN -->
  <scroll-view class="scroll-region" :scroll-x="axis !== 'y'" :scroll-y="axis !== 'x'" :scroll-into-view="target" :scroll-left="left" @scroll="nativeScroll" :aria-label="label"><slot /></scroll-view>
  <!-- #endif -->
</template>
<style scoped>
.scroll-region { display:block; min-width:0; min-height:0; max-width:100%; }
/* #ifdef H5 */
.scroll-x { overflow-x:auto; overflow-y:hidden; overscroll-behavior-x:contain; }
.scroll-y { overflow-y:auto; overflow-x:hidden; overscroll-behavior-y:contain; }
.scroll-both { overflow:auto; }
.scroll-region:focus-visible { outline:2px solid var(--mist); outline-offset:-2px; }
/* #endif */
</style>
