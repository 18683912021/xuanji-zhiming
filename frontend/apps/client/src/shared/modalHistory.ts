// #ifdef H5
let active: { release: () => Promise<void>; dismiss: () => boolean } | undefined
let nextId = 0
let pendingRelease: Promise<void> | undefined

export function trackModalHistory(dismiss: () => boolean) {
  const parent = location.href
  const id = ++nextId
  let below: typeof active
  let unwind: Promise<void> | undefined
  let finish: (() => void) | undefined
  let closed = false

  function unregister() {
    window.removeEventListener('popstate', onPop, true)
    if (active === modal) active = below
  }

  function onPop(event: PopStateEvent) {
    if (active !== modal) return
    // A modal history entry shares the underlying route's URL.
    if (location.href === parent) event.stopImmediatePropagation()
    unregister()
    if (finish) {
      finish()
    } else if (!dismiss() && location.href === parent) {
      register()
    }
  }

  const modal = {
    dismiss,
    release() {
      if (unwind) return unwind
      if (history.state?.xuanjiModal !== id) {
        unregister()
        return Promise.resolve()
      }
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
    below = active
    history.pushState({ ...history.state, xuanjiModal: id }, '', parent)
    active = modal
    window.addEventListener('popstate', onPop, true)
  }

  if (pendingRelease) void pendingRelease.then(register)
  else register()

  return () => {
    closed = true
    return modal.release()
  }
}

export async function releaseModalHistory() {
  while (active) await active.release()
}

export function dismissCurrentModal() {
  if (!active) return false
  active.dismiss()
  return true
}
// #endif
