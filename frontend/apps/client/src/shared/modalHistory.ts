// #ifdef H5
interface ModalEntry {
  id: number
  url: string
  dismiss: () => boolean
  removed?: boolean
  finish?: () => void
  unwinding?: Promise<void>
}
const stack: ModalEntry[] = []
let sequence = 0

function pushMarker(entry: ModalEntry) {
  history.pushState({ ...history.state, xuanjiModal: entry.id }, '', entry.url)
}
function popEntry(entry: ModalEntry) {
  stack.pop()
  entry.finish?.()
  const parent = stack.at(-1)
  if (parent?.removed) void release(parent)
  if (!parent) window.removeEventListener('popstate', onPop, true)
}
function onPop(event: PopStateEvent) {
  const top = stack.at(-1)
  if (!top) return
  if (location.href !== top.url) {
    while (stack.length) stack.pop()?.finish?.()
    window.removeEventListener('popstate', onPop, true)
    return
  }
  event.stopImmediatePropagation()
  if (top.unwinding) popEntry(top)
  else {
    // Keep the route guarded through a dirty-form prompt and the exit animation.
    pushMarker(top)
    top.dismiss()
  }
}
function release(entry: ModalEntry): Promise<void> {
  entry.removed = true
  if (stack.at(-1) !== entry) return Promise.resolve()
  if (entry.unwinding) return entry.unwinding
  if (history.state?.xuanjiModal !== entry.id) {
    popEntry(entry)
    return Promise.resolve()
  }
  entry.unwinding = new Promise<void>(resolve => { entry.finish = resolve })
  history.back()
  return entry.unwinding
}
export function trackModalHistory(dismiss: () => boolean) {
  const entry: ModalEntry = { id: ++sequence, url: location.href, dismiss }
  async function register() {
    while (stack.at(-1)?.unwinding) await stack.at(-1)!.unwinding
    if (entry.removed || location.href !== entry.url) return
    if (!stack.length) window.addEventListener('popstate', onPop, true)
    stack.push(entry)
    pushMarker(entry)
  }
  void register()
  return () => release(entry)
}
export async function releaseModalHistory() {
  while (stack.length) await release(stack.at(-1)!)
}
export function dismissCurrentModal() {
  const top = stack.at(-1)
  if (top) top.dismiss()
  return Boolean(top)
}
// #endif
