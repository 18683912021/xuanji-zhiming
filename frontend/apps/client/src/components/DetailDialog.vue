<script setup lang="ts">
import { dismissDropdown } from '../shared/dropdown'
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import ModalLayer from './ModalLayer.vue'
import ScrollRegion from './ScrollRegion.vue'
import { useReducedMotion } from '../shared/reducedMotion'
import { useVisibleViewport, wechatTextSize } from '../shared/visibleViewport'

const props = defineProps<{ title: string; inline?: boolean; category?: string; returnLabel?: string; dirty?: boolean; activeField?: string; startExpanded?: boolean; scrollTarget?: string }>()
const emit = defineEmits<{ close: [] }>()
const visible = ref(true)
const closing = ref(false)
const expanded = ref(!!props.startExpanded)
const confirming = ref(false)
const panel = ref()
const modal = ref<InstanceType<typeof ModalLayer>>()
const reduceMotion = useReducedMotion()
const textSize = wechatTextSize()
const { top, height, keyboard } = useVisibleViewport(() => !props.inline)
function focusedField(event: FocusEvent) {
  // #ifdef H5
  if (event.target instanceof HTMLElement && event.target.matches('textarea, input, [contenteditable="true"]')) {
    editingField = event.target
  }
  // #endif
}
// #ifdef H5
let editingField: HTMLElement | undefined
watch([keyboard, height], ([open]) => {
  if (!open) return
  void nextTick(() => {
    const field = editingField
    const scroll = field?.closest<HTMLElement>('.detail-scroll')
    if (!field || !scroll || field !== document.activeElement) return
    const box = field.getBoundingClientRect()
    const viewport = scroll.getBoundingClientRect()
    if (box.top < viewport.top + 8) scroll.scrollTop -= viewport.top + 8 - box.top
    else if (box.bottom > viewport.bottom - 12) scroll.scrollTop += Math.min(box.bottom - viewport.bottom + 12, box.top - viewport.top - 8)
  })
})
// #endif
let nativePortal = false
let topGap = 16
// #ifdef MP-WEIXIN
nativePortal = true
topGap = Math.max(topGap, uni.getMenuButtonBoundingClientRect().bottom + 4)
// #endif
let closeTimer: ReturnType<typeof setTimeout> | undefined
onBeforeUnmount(() => clearTimeout(closeTimer))

function requestClose() {
  if (closing.value) return
  if (confirming.value) {
    continueEditing()
    return
  }
  if (props.dirty) {
    confirming.value = true
    // #ifdef H5
    void nextTick(() => panel.value?.$el?.querySelector('.keep-editing')?.focus())
    // #endif
    return
  }
  dismiss()
}
function continueEditing() {
  confirming.value = false
  // #ifdef H5
  void nextTick(() => {
    const target = editingField?.isConnected ? editingField : panel.value?.$el?.querySelector('.detail-close')
    target?.focus({ preventScroll: true })
  })
  // #endif
}

async function dismiss() {
  if (closing.value) return
  closing.value = true
  // #ifdef MP-WEIXIN
  await modal.value?.releaseNativeScroll()
  // #endif
  if (reduceMotion.value) {
    emit('close')
    return
  }
  // #ifdef H5
  visible.value = false
  // #endif
  // #ifdef MP-WEIXIN
  closeTimer = setTimeout(() => emit('close'), 160)
  // #endif
}
defineExpose({ dismiss })
</script>

<template>
  <slot v-if="inline" />
  <ModalLayer v-else ref="modal" :label="title" :prevent-close="dirty" @close="requestClose">
  <!-- #ifdef H5 -->
    <Transition name="detail" :css="!reduceMotion" :appear="!reduceMotion" @after-leave="emit('close')">
  <!-- #endif -->
      <view v-if="visible" class="detail-overlay" :class="{ 'keyboard-open': keyboard }" :style="{
        '--reader-unit': textSize, top: top + 'px', height: height ? height + 'px' : undefined, '--detail-top-gap': topGap + 'px',
      }">
        <view class="detail-scrim" aria-hidden="true" @tap="requestClose" @touchmove.stop.prevent @wheel.prevent />
        <view ref="panel" class="detail-surface" @tap="dismissDropdown" :role="nativePortal ? 'dialog' : undefined" @focusin="focusedField"
          :aria-modal="nativePortal ? true : undefined" :aria-label="nativePortal ? title : undefined"
          :class="{ expanded, 'detail-opening': !reduceMotion && !closing, 'detail-closing': !reduceMotion && closing }">
          <view class="detail-head">
            <view class="detail-heading">
              <text v-if="category" class="detail-category">{{ category }}</text>
              <text class="detail-title">{{ title }}</text>
            </view>
            <view class="detail-tools">
              <button v-if="!confirming" class="detail-expand" hover-class="detail-press" role="button" tabindex="0" :aria-expanded="expanded"
                @tap="expanded = !expanded" @keydown.enter.prevent="expanded = !expanded" @keydown.space.prevent="expanded = !expanded">
                {{ expanded ? '收起' : '展开' }}
              </button>
              <button class="detail-close" hover-class="detail-press" role="button" tabindex="0" aria-label="关闭详情" data-modal-focus
                @keydown.enter.prevent="requestClose" @keydown.space.prevent="requestClose" @tap="requestClose">
                <view class="detail-cross" aria-hidden="true" />
              </button>
            </view>
          </view>
          <ScrollRegion v-show="!confirming" class="detail-scroll" :label="title + '正文'" :target="keyboard ? activeField : scrollTarget">
            <view class="detail-content"><slot /></view>
          </ScrollRegion>
          <view v-if="confirming" class="detail-confirmation" role="group" aria-label="退出编辑">
            <text aria-live="polite">还有未保存的修改</text>
            <view class="detail-confirm-actions">
              <button class="btn primary keep-editing" role="button" tabindex="0" @tap="continueEditing">继续编辑</button>
              <button class="btn" role="button" tabindex="0" @tap="dismiss"
                @keydown.enter.prevent="dismiss" @keydown.space.prevent="dismiss">放弃修改</button>
            </view>
          </view>
          <view v-else-if="$slots.footer" class="detail-foot detail-foot-custom"><slot name="footer" /></view>
          <view v-else-if="returnLabel && !keyboard" class="detail-foot">
            <button class="detail-return" hover-class="detail-press" role="button" tabindex="0"
              @keydown.enter.prevent="requestClose" @keydown.space.prevent="requestClose" @tap="requestClose">{{ returnLabel }}</button>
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
  box-sizing: border-box;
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
  box-sizing: border-box;
  position: relative;
  isolation: isolate;
  display: flex;
  flex-direction: column;
  width: min(640px, 100%);
  max-height: 100%;
  overflow: hidden;
  color: #f4eaf1;
  border: 1px solid transparent;
  border-radius: 16px;
  background:
    var(--reading-fill) padding-box,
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
.detail-heading { min-width: 0; max-height: 30vh; overflow: auto; overflow-wrap: anywhere; }
.detail-tools { display: flex; flex: none; align-items: center; gap: 8px; }
.detail-expand { display: none; }
.detail-category, .detail-title { display: block; }
.detail-category {
  color: #debd86;
  font-size: calc(.75 * var(--reader-unit));
  letter-spacing: .16em;
}
.detail-title {
  margin-top: 4px;
  color: #fff0d1;
  font: 650 36px/1.28 var(--serif);
  letter-spacing: .055em;

}
.detail-close, .detail-return, .detail-expand {
  margin: 0;
  border: 1px solid #b58e5f80;
  color: #fae2b3;
}
.detail-close::after, .detail-return::after, .detail-expand::after { border: 0; }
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
.detail-foot-custom, .detail-confirmation {
  display: block;
  flex: none;
  padding: 10px 24px;
  border-top: 1px solid #a38a5c45;
}
.detail-confirmation { background: #312139; }
.detail-confirm-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
.detail-confirm-actions .btn { margin: 0; }
.detail-scroll :deep(.uni-scroll-view) { overscroll-behavior-y: contain; }

/* #ifdef H5 */
.detail-enter-active, .detail-leave-active { transition: opacity 160ms ease-out; }
.detail-enter-active { transition-duration: 200ms; }
.detail-enter-active .detail-surface { transition: transform 200ms cubic-bezier(.19, 1, .32, 1); }
.detail-leave-active .detail-surface { transition: transform 160ms cubic-bezier(.4, 0, .85, .55); }
.detail-enter-from, .detail-leave-to { opacity: 0; }
.detail-enter-from .detail-surface, .detail-leave-to .detail-surface { transform: scale(.96); }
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

@media (max-width: 767px) {
  .detail-overlay { padding: 0; align-items: end; }
  .detail-surface { width: 100%; max-height: min(88%, calc(100% - var(--detail-top-gap))); border-radius: 18px 18px 0 0; padding-bottom: env(safe-area-inset-bottom, 0px); }
  .detail-surface.expanded { height: min(88%, calc(100% - var(--detail-top-gap))); }
  /* #ifdef MP-WEIXIN */
  .detail-surface { height: min(70%, calc(100% - var(--detail-top-gap))); }
  .detail-surface .detail-scroll { height: 0; flex: 1 1 0; }
  /* #endif */
  .detail-overlay.keyboard-open .detail-surface { height: 100%; }
  .detail-expand {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-height: var(--control-height);
    min-width: 44px;
    padding: 7px 9px;
    line-height: 1.35;
    background: var(--control-surface, #2d2039);
    margin: 0;
    border-radius: 7px;
    color: #fae2b3;
    font-size: var(--reader-label);
  }
  .detail-expand:focus-visible { outline: 2px solid #dbb77f; }
  .detail-head, .detail-confirmation { padding: 10px 0; margin: 0 18px; }
  .detail-confirmation { background: transparent; }
  .detail-head { flex-wrap:wrap; gap:6px 12px; }
  .detail-heading { flex:1 1 12em; }
  .detail-tools { margin-inline-start:auto; }
  .detail-title { font-size: calc(var(--reader-unit) * 1.625); }
  .detail-content { padding: 12px 18px; }
  .detail-scroll { flex: 0 1 auto; max-height: none; }
  .expanded .detail-scroll { flex: 1; min-height: 0; }
  .detail-foot {
    display: block;
    flex: none;
    padding: 10px 18px 12px;
    border-top: 1px solid #a38a5c45;
  }
  .detail-return {
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 9px 14px;
    text-align: center;
    width: 100%;
    min-height: var(--control-height);
    border-radius: 7px;
    color: #2b1c27;
    background: var(--gold-gradient, #e5c589);
    box-shadow: inset 0 1px #fff2cb, 0 3px 8px #1109188a;
    font: 600 var(--reader-unit)/1.35 var(--serif);
  }
  /* #ifdef H5 */
  .detail-enter-from .detail-surface, .detail-leave-to .detail-surface { transform: translateY(22px); }
  /* #endif */
}
.detail-expand.detail-press, .detail-close.detail-press,
.detail-expand:active, .detail-close:active { background: var(--control-press, #463153); }
.detail-return.detail-press, .detail-return:active { background: var(--control-gold-press, #c39d60); }
</style>
