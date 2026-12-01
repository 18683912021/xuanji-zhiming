import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

// On H5 the layout viewport can stay behind the soft keyboard. WeChat
// reports the keyboard height separately when automatic panning is disabled.
export function useVisibleViewport(enabled: () => boolean = () => true) {
  const top = ref(0)
  const height = ref(0)
  const keyboard = ref(false)

  // #ifdef H5
  const viewport = window.visualViewport
  function measure() {
    if (!viewport || viewport.scale !== 1) {
      top.value = height.value = 0
      keyboard.value = false
      return
    }
    top.value = viewport.offsetTop
    height.value = viewport.height
    const focused = document.activeElement
    keyboard.value = window.innerHeight - viewport.height > 80
      && !!focused?.matches('input, textarea, [contenteditable="true"]')
  }
  function startMeasuring() {
    measure()
    viewport?.addEventListener('resize', measure)
    viewport?.addEventListener('scroll', measure)
    window.addEventListener('focusin', measure)
    window.addEventListener('focusout', measure)
  }
  function stopMeasuring() {
    viewport?.removeEventListener('resize', measure)
    viewport?.removeEventListener('scroll', measure)
    window.removeEventListener('focusin', measure)
    window.removeEventListener('focusout', measure)
  }
  // #endif

  // #ifdef MP-WEIXIN
  function measureKeyboard({ height: inset }: { height: number }) {
    keyboard.value = inset > 0
    height.value = inset > 0 ? Math.max(0, uni.getWindowInfo().windowHeight - inset) : 0
  }
  function startKeyboard() { uni.onKeyboardHeightChange?.(measureKeyboard) }
  function stopKeyboard() { uni.offKeyboardHeightChange?.(measureKeyboard) }
  // #endif

  onMounted(() => watch(enabled, (current, previous) => {
    if (current) {
      // #ifdef H5
      startMeasuring()
      // #endif
      // #ifdef MP-WEIXIN
      startKeyboard()
      // #endif
    } else if (previous) {
      // #ifdef H5
      stopMeasuring()
      // #endif
      // #ifdef MP-WEIXIN
      stopKeyboard()
      // #endif
      top.value = height.value = 0
      keyboard.value = false
    }
  }, { immediate: true }))
  onBeforeUnmount(() => {
    // #ifdef H5
    stopMeasuring()
    // #endif
    // #ifdef MP-WEIXIN
    stopKeyboard()
    // #endif
  })
  const keyboardBottom = computed(() => {
    // #ifdef H5
    if (keyboard.value && height.value > 0) {
      return Math.max(0, window.innerHeight - top.value - height.value) + 'px'
    }
    // #endif
    return undefined
  })
  return { top, height, keyboard, keyboardBottom }
}
