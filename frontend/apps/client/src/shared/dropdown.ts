import { shallowRef } from 'vue'

export type SelectOption = { value: string; label: string; description?: string }
export type SelectColumn = { label: string; value: string; options: readonly SelectOption[] }

// Cached tab pages share the same open field, including fields inside a detail view.
export const openDropdownId = shallowRef('')
export function dismissDropdown() {
  openDropdownId.value = ''
}

// Native page and scroll-view events do not bubble to a portaled menu.
export const dropdownViewportEvent = 'select-field:viewport'
export function notifyDropdownScroll() {
  if (openDropdownId.value) uni.$emit(dropdownViewportEvent)
}
