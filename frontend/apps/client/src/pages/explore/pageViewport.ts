import { onPageScroll, onShow } from '@dcloudio/uni-app'
import { ref } from 'vue'

export function useExploreViewport() {
  const appearance = ref(0)
  let top = 0
  onShow(() => { appearance.value++ })
  onPageScroll(({ scrollTop }) => { top = scrollTop })
  return { appearance, readScroll: () => top }
}
