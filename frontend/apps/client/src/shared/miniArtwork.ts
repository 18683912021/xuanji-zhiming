import { ref, watch } from 'vue'

declare const wx: { loadSubpackage(options: { name: string; success: () => void; fail: () => void }): void }

// Record pages can open in the main package before the original tool has ever loaded.
export function useMiniArtwork(source: () => string) {
  const ready = ref('')
  watch(source, (path, _, cleanup) => {
    let active = true
    cleanup(() => { active = false })
    ready.value = ''
    const root = path.match(/^\/(pages\/[^/]+)\/static\//)?.[1]
    if (!root || getCurrentPages().at(-1)?.route?.startsWith(root + '/')) { ready.value = path; return }
    wx.loadSubpackage({ name: root, success: () => { if (active) ready.value = path }, fail: () => undefined })
  }, { immediate: true })
  return ready
}
