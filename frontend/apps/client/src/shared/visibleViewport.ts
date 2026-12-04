import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

export function headerInsets() {
  let statusPadding = '0px'
  let capsulePadding: string | undefined
  // #ifdef MP-WEIXIN
  const capsule = uni.getMenuButtonBoundingClientRect()
  const { windowWidth, statusBarHeight } = uni.getWindowInfo()
  statusPadding = (statusBarHeight || 0) + 'px'
  if (capsule.top > 0 && capsule.left > 0) {
    statusPadding = Math.max(statusBarHeight || 0, capsule.top - (56 - capsule.height) / 2) + 'px'
    capsulePadding = Math.max(0, windowWidth - capsule.left + 8 - 16) + 'px'
  }
  // #endif
  return { statusPadding, capsulePadding }
}

export function wechatTextSize() {
  // #ifdef MP-WEIXIN
  const size = uni.getAppBaseInfo().hostFontSizeSetting
  // WeChat serializes an undefined inline custom property as the literal "undefined".
  return (size && size > 0 ? size : 16) + 'px'
  // #endif
}

// On H5 the layout viewport can stay behind the soft keyboard. WeChat
// reports the keyboard height separately when automatic panning is disabled.
export function useVisibleViewport(enabled: () => boolean = () => true) {
  const top = ref(0)
  const height = ref(0)
  const keyboard = ref(false)
  const bottom = ref(0)

  // #ifdef H5
  const viewport = window.visualViewport
  function measure() {
    if (!viewport || viewport.scale !== 1) {
      top.value = height.value = bottom.value = 0
      keyboard.value = false
      return
    }
    top.value = viewport.offsetTop
    height.value = viewport.height
    bottom.value = Math.max(0, window.innerHeight - viewport.offsetTop - viewport.height)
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
  let restingHeight = 0
  function measureKeyboard({ height: inset }: { height: number }) {
    keyboard.value = inset > 0
    const current = uni.getWindowInfo().windowHeight
    if (!inset) restingHeight = current
    bottom.value = inset ? Math.max(0, inset - Math.max(0, restingHeight - current)) : 0
    height.value = inset > 0 ? Math.max(0, current - bottom.value) : 0
  }
  function startKeyboard() { restingHeight = uni.getWindowInfo().windowHeight; uni.onKeyboardHeightChange?.(measureKeyboard) }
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
      top.value = height.value = bottom.value = 0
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
  const keyboardBottom = computed(() => bottom.value > 0 ? bottom.value + 'px' : undefined)
  return { top, height, keyboard, keyboardBottom }
}
