<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import ModalLayer from './ModalLayer.vue'
import { useReducedMotion } from '../shared/reducedMotion'

defineProps<{ title: string; category: string; returnLabel: string; side?: boolean }>()
const emit = defineEmits<{ close: [] }>()
const visible = ref(true)
const closing = ref(false)
const reduceMotion = useReducedMotion()
let nativePortal = false
// #ifdef MP-WEIXIN
nativePortal = true
// #endif
const viewportStyle = ref<{ top?: string; bottom?: string }>({})
// #ifdef H5
const viewport = window.visualViewport
function fitViewport() {
  if (!viewport || viewport.scale !== 1) {
    viewportStyle.value = {}
    return
  }
  viewportStyle.value = {
    top: `${viewport.offsetTop}px`,
    bottom: `${Math.max(0, window.innerHeight - viewport.height - viewport.offsetTop)}px`,
  }
}
onMounted(() => {
  fitViewport()
  viewport?.addEventListener('resize', fitViewport)
  viewport?.addEventListener('scroll', fitViewport)
})
onBeforeUnmount(() => {
  viewport?.removeEventListener('resize', fitViewport)
  viewport?.removeEventListener('scroll', fitViewport)
})
// #endif
// #ifdef MP-WEIXIN
let closeTimer: ReturnType<typeof setTimeout> | undefined
function fitKeyboard({ height }: { height: number }) {
  viewportStyle.value = { bottom: `${height}px` }
}
onMounted(() => uni.onKeyboardHeightChange?.(fitKeyboard))
onBeforeUnmount(() => {
  clearTimeout(closeTimer)
  uni.offKeyboardHeightChange?.(fitKeyboard)
})
// #endif

function dismiss() {
  // #ifdef H5
  if (!visible.value) return
  if (!reduceMotion.value) {
    visible.value = false
    return
  }
  // #endif
  // #ifdef MP-WEIXIN
  if (closing.value) return
  if (!reduceMotion.value) {
    closing.value = true
    closeTimer = setTimeout(() => emit('close'), 160)
    return
  }
  // #endif
  emit('close')
}
</script>

<template>
  <ModalLayer :label="title" @close="dismiss">
  <!-- #ifdef H5 -->
    <Transition name="detail" :appear="!reduceMotion" @after-leave="emit('close')">
  <!-- #endif -->
      <view v-if="visible" class="detail-overlay" :class="{ 'detail-side': side }" :style="viewportStyle">
        <view class="detail-scrim" aria-hidden="true" @tap="dismiss" @touchmove.stop.prevent />
        <view class="detail-surface" style="background-color: #26192f" :role="nativePortal ? 'dialog' : undefined"
          :aria-modal="nativePortal ? true : undefined" :aria-label="nativePortal ? title : undefined"
          :class="{ 'detail-opening': !reduceMotion && !closing, 'detail-closing': !reduceMotion && closing }">
          <view class="detail-head">
            <view class="detail-heading">
              <text class="detail-category">{{ category }}</text>
              <text class="detail-title">{{ title }}</text>
            </view>
            <button class="detail-close" role="button" tabindex="0" aria-label="关闭详情"
              @keydown.enter.prevent="dismiss" @keydown.space.prevent="dismiss" @tap="dismiss">
              <view class="detail-cross" aria-hidden="true" />
            </button>
          </view>
          <scroll-view scroll-y class="detail-scroll">
            <view class="detail-content"><slot /></view>
          </scroll-view>
          <view class="detail-foot">
            <button class="detail-return" role="button" tabindex="0"
              @keydown.enter.prevent="dismiss" @keydown.space.prevent="dismiss" @tap="dismiss">{{ returnLabel }}</button>
          </view>
        </view>
      </view>
  <!-- #ifdef H5 -->
    </Transition>
  <!-- #endif -->
  </ModalLayer>
</template>

<style scoped>
.detail-overlay {
  position: fixed;
  inset: 0;
  z-index: 2000;
  display: grid;
  grid-template-rows: minmax(0, 1fr);
  place-items: center;
  padding: 24px;
}
.detail-scrim {
  position: absolute;
  inset: 0;
  background: #0f0918b8;
}
.detail-surface {
  position: relative;
  isolation: isolate;
  display: flex;
  flex-direction: column;
  width: min(712px, 100%);
  max-height: min(86vh, 100%);
  overflow: hidden;
  color: #f4eaf1;
  border: 1px solid transparent;
  border-radius: 16px;
  background:
    var(--silk-weave), radial-gradient(ellipse at 16% 0%, #483048, var(--matte-purple) 70%, #1c1426) padding-box,
    linear-gradient(135deg, #e5c38c, var(--gilt-edge) 29%, #574158 52%, #bf8d57 88%, #e5c38c) border-box;
  box-shadow: var(--gilt-inset), 0 2px 0 #432e34, 0 26px 84px #07040dc9;
  text-align: left;
}
.detail-surface::before {
  position: absolute;
  z-index: -1;
  inset: 5px;
  border: 1px solid #f0d0a027;
  border-radius: 11px;
  pointer-events: none;
  content: '';
}
.detail-head {
  display: flex;
  flex: none;
  justify-content: space-between;
  align-items: flex-start;
  gap: 18px;
  margin: 0 32px;
  padding: 26px 0 18px;
  border-bottom: 1px solid #dfb77e45;
  box-shadow: 0 1px #140e2059;
}
.detail-heading { min-width: 0; }
.detail-category, .detail-title { display: block; }
.detail-category {
  color: #debd86;
  font-size: 12px;
  letter-spacing: .16em;
}
.detail-title {
  margin-top: 4px;
  color: #fff0d1;
  font: 650 36px/1.28 var(--serif);
  letter-spacing: .055em;
  text-shadow: 0 2px #3e2534, 0 4px 12px #14091dc7;
}
.detail-close, .detail-return {
  margin: 0;
  border: 1px solid #b58e5f80;
  color: #fae2b3;
}
.detail-close::after, .detail-return::after { border: 0; }
.detail-close:active, .detail-return:active { border-color: var(--gilt-edge-active); }
.detail-close {
  display: grid;
  flex: none;
  place-items: center;
  width: 44px;
  height: 44px;
  padding: 0;
  border-radius: 8px;
  background: linear-gradient(145deg, #55403fbb, #241829);
  box-shadow: inset 0 1px #f5d0a129, 0 2px 5px #130c1c66;
}
/* #ifdef H5 */
.detail-close:hover, .detail-close:focus-visible {
  border-color: #e6bb81;
  background: linear-gradient(145deg, #674c48, #312035);
}
.detail-close:focus-visible { outline: 2px solid #dbb77f; outline-offset: 2px; }
/* #endif */
.detail-cross {
  position: relative;
  width: 16px;
  height: 16px;
}
.detail-cross::before, .detail-cross::after {
  position: absolute;
  top: 7px;
  left: 0;
  width: 16px;
  height: 1.5px;
  border-radius: 1px;
  background: currentColor;
  transform: rotate(45deg);
  content: '';
}
.detail-cross::after { transform: rotate(-45deg); }
.detail-scroll { flex: 0 1 auto; min-height: 0; max-height: 65vh; overscroll-behavior: contain; }
.detail-content { padding: 26px 32px 32px; }
.detail-foot { display: none; }

/* #ifdef H5 */
.detail-enter-active, .detail-leave-active { transition: opacity 160ms ease-out; }
.detail-enter-active { transition-duration: 240ms; }
.detail-enter-active .detail-surface { transition: transform 240ms cubic-bezier(.19, 1, .32, 1); }
.detail-leave-active .detail-surface { transition: transform 160ms cubic-bezier(.4, 0, .85, .55); }
.detail-enter-from, .detail-leave-to { opacity: 0; }
.detail-enter-from .detail-surface { transform: translateY(8px) scale(.94); }
.detail-leave-to .detail-surface { transform: translateY(4px) scale(.98); }
.detail-leave-active .detail-surface { pointer-events: none; }
/* #endif */

/* #ifdef MP-WEIXIN */
.detail-surface {
  border-color: #ab8657;
  background-color: #26192f;
  background-image: var(--silk-weave), radial-gradient(ellipse at 16% 0%, #483048, #26192f 70%, #1c1426);
  box-shadow: inset 0 1px #ffe0ab26, 0 2px 0 #432e34, 0 26px 84px #07040dc9;
}
.detail-opening { animation: detail-reveal 220ms ease-out both; }
.detail-closing { animation: detail-reveal 160ms ease-in reverse both; pointer-events: none; }
@keyframes detail-reveal {
  from { opacity: 0; transform: translateY(5px) scale(.98); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}
/* #endif */

/* #ifdef H5 */
@media (min-width: 768px) {
  .detail-side { justify-items: end; }
  .detail-side .detail-surface { width: min(480px, 100%); }
}
/* #endif */
@media (max-width: 767px) {
  .detail-overlay { padding: 0; align-items: end; }
  .detail-surface { width: 100%; border-radius: 18px 18px 0 0; }
  .detail-head { margin: 0 18px; padding: 16px 0 10px; }
  .detail-title { font-size: 26px; }
  .detail-content { padding: 16px 18px; }
  .detail-scroll { max-height: 54vh; }
  .detail-foot {
    display: block;
    flex: none;
    padding: 10px 18px calc(12px + env(safe-area-inset-bottom, 0px));
    border-top: 1px solid #a38a5c45;
  }
  .detail-return {
    width: 100%;
    min-height: 44px;
    border-radius: 7px;
    color: #2b1c27;
    background: var(--gold-gradient, #e5c589);
    box-shadow: inset 0 1px #fff2cb, 0 3px 8px #1109188a;
    font: 600 16px/1.35 var(--serif);
  }
  /* #ifdef H5 */
  .detail-enter-from .detail-surface, .detail-leave-to .detail-surface { transform: translateY(5px) scale(.98); }
  /* #endif */
}
</style>
