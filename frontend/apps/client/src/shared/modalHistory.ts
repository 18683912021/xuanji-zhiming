// #ifdef H5
let active: { release: () => Promise<void>; dismiss: () => void } | undefined
let nextId = 0
let pendingRelease: Promise<void> | undefined

export function trackModalHistory(dismiss: () => void) {
  const parent = location.href
  const id = ++nextId
  let unwind: Promise<void> | undefined
  let finish: (() => void) | undefined
  let closed = false

  function onPop(event: PopStateEvent) {
    window.removeEventListener('popstate', onPop, true)
    if (active === modal) active = undefined
    // This entry only represents an overlay. Let uni-app handle real page changes.
    if (location.href === parent) event.stopImmediatePropagation()
    if (finish) finish()
    else dismiss()
  }

  const modal = {
    dismiss,
    release() {
      if (unwind) return unwind
      if (history.state?.xuanjiModal !== id) return Promise.resolve()
      unwind = new Promise<void>(resolve => { finish = resolve })
      pendingRelease = unwind
      void unwind.then(() => {
        if (pendingRelease === unwind) pendingRelease = undefined
      })
      history.back()
      return unwind
    },
  }

  function register() {
    if (closed || location.href !== parent) return
    // Retain the router's position because the modal does not push a uni-app page.
    history.pushState({ ...history.state, xuanjiModal: id }, '', parent)
    active = modal
    window.addEventListener('popstate', onPop, true)
  }

  // A replacement dialog can mount before the previous dialog's history.back() finishes.
  if (pendingRelease) void pendingRelease.then(register)
  else register()

  return () => {
    closed = true
    return modal.release()
  }
}

export function releaseModalHistory() {
  return active?.release()
}
export function dismissCurrentModal() {
  if (!active) return false
  active.dismiss()
  return true
}
// #endif
