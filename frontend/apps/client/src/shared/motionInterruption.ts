import { onHide } from '@dcloudio/uni-app'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useReducedMotion } from './reducedMotion'

export function useMotionInterruption(settle: () => void) {
  onHide(settle)
  onMounted(() => uni.onAppHide?.(settle))
  onBeforeUnmount(() => uni.offAppHide?.(settle))
  // #ifdef H5
  const hidden = () => { if (document.hidden) settle() }
  onMounted(() => document.addEventListener('visibilitychange', hidden))
  onBeforeUnmount(() => document.removeEventListener('visibilitychange', hidden))
  // #endif
}

export function useTimedMotion(duration: number) {
  const playing = ref(false)
  const reduced = useReducedMotion()
  let timer: ReturnType<typeof setTimeout> | undefined
  let revision = 0
  function settle() {
    clearTimeout(timer)
    playing.value = false
  }
  function interrupt() { revision++; settle() }
  useMotionInterruption(interrupt)
  onBeforeUnmount(interrupt)
  watch(reduced, value => { if (value) interrupt() })
  function play(after?: () => void, from = revision) {
    if (playing.value || reduced.value || from !== revision) return false
    playing.value = true
    timer = setTimeout(() => { settle(); after?.() }, duration)
    return true
  }
  return { playing, play, settle, revision: () => revision }
}
