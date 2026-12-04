import { getCurrentInstance, nextTick, onActivated, onBeforeUnmount, ref, type ComponentPublicInstance } from 'vue'
import { onHide, onShow } from '@dcloudio/uni-app'

// uni-app detaches cached H5 pages during navigation. Browsers can reset the
// scrollTop of an overflow container even when Vue retains its component state.
export function useListViewport() {
  const listViewport = ref<ComponentPublicInstance>()
  let savedTop = 0
  function rememberViewport() {
    // #ifdef H5
    savedTop = listViewport.value?.$el.scrollTop || 0
    // #endif
  }
  function restoreViewport(top: number) {
    savedTop = top
    // #ifdef H5
    requestAnimationFrame(() => {
      const element = listViewport.value?.$el as HTMLElement | undefined
      if (element && element.scrollTop !== top) element.scrollTop = top
    })
    // #endif
  }
  onActivated(() => restoreViewport(savedTop))
  return { listViewport, rememberViewport, restoreViewport, viewportTop: () => savedTop }
}


// Mobile readers use the page itself as their vertical scrolling surface.
export function usePageViewport(rememberOnHide?: (top: number) => void) {
  const appearance = ref(0)
  let top = 0
  onShow(() => { appearance.value++ })
  onHide(() => rememberOnHide?.(top))
  // Register this handler in the page SFC so uni includes the native WeChat scroll hook.
  function trackScroll({ scrollTop }: { scrollTop: number }) { top = scrollTop }
  return { appearance, readScroll: () => top, trackScroll }
}

export async function restorePageViewport(top: number) {
  await nextTick()
  uni.pageScrollTo({ scrollTop: top, duration: 0 })
}

export function usePageAnchor() {
  const component = getCurrentInstance()?.proxy
  let visible = true
  onShow(() => { visible = true })
  onHide(() => { visible = false })
  onBeforeUnmount(() => { visible = false })
  return (selector: string, inset = 0) => {
    if (!component || !visible) return
    const query = uni.createSelectorQuery().in(component)
    let top: number | undefined
    query.select(selector).boundingClientRect(node => { top = !Array.isArray(node) ? node?.top : undefined })
    query.selectViewport().scrollOffset(viewport => {
      if (visible && top !== undefined && !Array.isArray(viewport)) {
        uni.pageScrollTo({ scrollTop: Math.max(0, (viewport?.scrollTop || 0) + top - inset), duration: 0 })
      }
    })
    query.exec()
  }
}
