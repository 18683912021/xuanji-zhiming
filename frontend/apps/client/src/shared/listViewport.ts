import { onActivated, ref, type ComponentPublicInstance } from 'vue'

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
  // #ifdef H5
  onActivated(() => {
    requestAnimationFrame(() => {
      if (listViewport.value && savedTop) listViewport.value.$el.scrollTop = savedTop
    })
  })
  // #endif
  function restoreViewport(top: number) {
    // #ifdef H5
    requestAnimationFrame(() => {
      if (listViewport.value) listViewport.value.$el.scrollTop = top
    })
    // #endif
  }
  return { listViewport, rememberViewport, restoreViewport, viewportTop: () => savedTop }
}
