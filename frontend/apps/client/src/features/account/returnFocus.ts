import { nextTick } from 'vue'

export async function focusAccountLink(id: string) {
  // #ifdef H5
  if (!id) return
  await nextTick()
  requestAnimationFrame(() => {
    const link = document.getElementById(id)
    if (link?.getClientRects().length) link.focus({ preventScroll: true })
  })
  // #endif
}
