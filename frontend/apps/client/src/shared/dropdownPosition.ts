import { getCurrentInstance, shallowRef, watch, type Ref, type CSSProperties } from 'vue'
import { dropdownViewportEvent } from './dropdown'

type Box = { left: number; top: number; width: number; height: number }
type Bounds = { left: number; top: number; right: number; bottom: number }

export function useDropdownPosition(open: Ref<boolean>, triggerId: string, panelId: string,
  preferredHeight: (rowHeight: number, viewportHeight: number) => number, close: () => void) {
  const owner = getCurrentInstance()!.proxy!
  const host = shallowRef<HTMLElement | string>('body')
  const style = shallowRef<CSSProperties>()

  watch(open, (shown, _, onCleanup) => {
    if (!shown) return
    let release: (() => void) | undefined
    function place(box: Box, bounds: Bounds, readerSize: number) {
      const end = box.top + box.height
      if (!box.width || end <= bounds.top || box.top >= bounds.bottom ||
        box.left + box.width <= bounds.left || box.left >= bounds.right) {
        close()
        return
      }
      const below = Math.max(0, bounds.bottom - end - 4)
      const above = Math.max(0, box.top - bounds.top - 4)
      const up = below < preferredHeight(Math.max(40, readerSize * 2.5), bounds.bottom - bounds.top) && above > below
      const width = Math.min(box.width, bounds.right - bounds.left)
      style.value = {
        left: Math.max(bounds.left, Math.min(box.left, bounds.right - width)) + 'px',
        top: (up ? box.top - 4 : end + 4) + 'px', width: width + 'px',
        maxHeight: Math.floor(up ? above : below) + 'px', transform: up ? 'translateY(-100%)' : 'none',
        '--reader-unit': readerSize + 'px',
      }
    }

    // #ifdef H5
    const trigger = document.getElementById(triggerId)
    if (!trigger) { close(); return }
    const dialog = trigger.closest('dialog[open]')
    // A native modal makes a menu portaled to the body inert. Mount in its own top layer.
    host.value = dialog instanceof HTMLElement ? dialog : document.body
    const viewport = window.visualViewport
    const shell = trigger.closest('.app-shell')
    const typeHost = trigger.closest('.detail-overlay, .app-shell, .auth-shell') || document.body
    const header = !dialog && shell?.querySelector('.site-header')
    const tabs = !dialog && shell?.querySelector('.mobile-tabs')
    function measure() {
      if (!trigger?.isConnected) { close(); return }
      const left = viewport?.offsetLeft ?? 0
      const top = viewport?.offsetTop ?? 0
      const bottom = top + (viewport?.height ?? window.innerHeight)
      const headerBottom = header ? header.getBoundingClientRect().bottom : 0
      const tabsTop = tabs && tabs.getClientRects().length ? tabs.getBoundingClientRect().top : bottom
      const unit = getComputedStyle(trigger).getPropertyValue('--reader-unit').trim()
      place(trigger.getBoundingClientRect(), {
        left: left + 8, top: Math.max(top, headerBottom) + 8,
        right: left + (viewport?.width ?? document.documentElement.clientWidth) - 8,
        bottom: Math.min(bottom, tabsTop) - 8,
      }, parseFloat(unit.endsWith('px') ? unit : getComputedStyle(typeHost).fontSize) || 16)
    }
    let frame = 0
    function schedule(event?: Event) {
      if (event?.target instanceof Node && document.getElementById(panelId)?.contains(event.target)) return
      if (!frame) frame = requestAnimationFrame(() => { frame = 0; measure() })
    }
    measure()
    const observer = typeof ResizeObserver === 'undefined' ? undefined : new ResizeObserver(() => schedule())
    observer?.observe(trigger)
    const visibility = typeof IntersectionObserver === 'undefined' ? undefined : new IntersectionObserver(([entry]) => {
      if (entry && !entry.isIntersecting) close()
    })
    visibility?.observe(trigger)
    document.addEventListener('scroll', schedule, true)
    window.addEventListener('resize', schedule)
    viewport?.addEventListener('resize', schedule)
    viewport?.addEventListener('scroll', schedule)
    release = () => {
      cancelAnimationFrame(frame)
      observer?.disconnect()
      visibility?.disconnect()
      document.removeEventListener('scroll', schedule, true)
      window.removeEventListener('resize', schedule)
      viewport?.removeEventListener('resize', schedule)
      viewport?.removeEventListener('scroll', schedule)
    }
    // #endif

    // #ifdef MP-WEIXIN
    let active = true
    let pending = false
    let timer: ReturnType<typeof setTimeout> | undefined
    const readerSize = uni.getAppBaseInfo().hostFontSizeSetting || 16
    function measureNative() {
      timer = undefined
      if (pending) { scheduleNative(); return }
      pending = true
      const { windowWidth, windowHeight, safeAreaInsets } = uni.getWindowInfo()
      const capsule = uni.getMenuButtonBoundingClientRect()
      uni.createSelectorQuery().in(owner).select('#' + triggerId).boundingClientRect(box => {
        pending = false
        if (!active) return
        if (!box || Array.isArray(box)) { close(); return }
        place(box as Box, {
          left: (safeAreaInsets?.left || 0) + 8, right: windowWidth - (safeAreaInsets?.right || 0) - 8,
          top: Math.max(safeAreaInsets?.top || 0, capsule.bottom) + 8,
          bottom: windowHeight - (safeAreaInsets?.bottom || 0) - 8,
        }, readerSize)
      }).exec()
    }
    function scheduleNative() {
      if (!timer) timer = setTimeout(measureNative, 32)
    }
    measureNative()
    uni.$on(dropdownViewportEvent, scheduleNative)
    uni.onWindowResize(scheduleNative)
    release = () => {
      active = false
      clearTimeout(timer)
      uni.$off(dropdownViewportEvent, scheduleNative)
      uni.offWindowResize(scheduleNative)
    }
    // #endif
    onCleanup(() => { release?.(); style.value = undefined })
  })
  return { host, style }
}
