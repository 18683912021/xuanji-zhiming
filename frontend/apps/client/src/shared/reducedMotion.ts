import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { preferences } from '../features/account/state'

export function useReducedMotion() {
  const system = ref(false)
  // #ifdef H5
  const media = window.matchMedia('(prefers-reduced-motion: reduce)')
  const sync = () => { system.value = media.matches }
  sync()
  onMounted(() => {
    sync()
    media.addEventListener('change', sync)
  })
  onBeforeUnmount(() => media.removeEventListener('change', sync))
  // #endif
  return computed(() => preferences.state.value.reducedMotion || system.value)
}
