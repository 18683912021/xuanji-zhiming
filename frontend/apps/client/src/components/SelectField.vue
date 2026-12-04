<script setup lang="ts">
import { computed, getCurrentInstance, nextTick, onBeforeUnmount, ref, useSlots, watch } from 'vue'
import ScrollRegion from './ScrollRegion.vue'
import { dismissDropdown, openDropdownId, type SelectColumn, type SelectOption } from '../shared/dropdown'
import { useDropdownPosition } from '../shared/dropdownPosition'

defineOptions({ options: { virtualHost: true } })
const props = defineProps<{
  label: string
  modelValue?: string
  options?: readonly SelectOption[]
  columns?: readonly SelectColumn[]
  placeholder?: string
  display?: string
  inline?: boolean
  hideLabel?: boolean
  disabled?: boolean
  invalid?: string
  emptyText?: string
}>()
const emit = defineEmits<{
  'update:modelValue': [value: string]
  open: []
  pick: [column: number, value: string]
  confirm: []
}>()

const fieldId = 'select-' + getCurrentInstance()!.uid
const triggerId = fieldId + '-trigger'
const panelId = fieldId + '-menu'
const expanded = computed(() => openDropdownId.value === fieldId)
const groups = computed<readonly SelectColumn[]>(() => props.columns ?? [
  { label: props.label, value: props.modelValue ?? '', options: props.options ?? [] },
])
const current = computed(() => props.display ?? props.options?.find(item => item.value === props.modelValue)?.label ?? props.placeholder ?? '请选择')
const slots = useSlots()
function preferredHeight(rowHeight: number, viewportHeight: number) {
  const cap = Math.min(224, viewportHeight * .38)
  const rows = (props.options || []).slice(0, 6).reduce((height, option) =>
    height + rowHeight * (option.description ? 1.5 : 1), 0)
  const list = props.columns ? cap : Math.min(cap, Math.max(rowHeight, rows))
  return 10 + list + (props.columns ? rowHeight * .75 : 0) + (props.columns || slots.footer ? rowHeight + 14 : 0)
}
const { host: menuHost, style: menuStyle } = useDropdownPosition(expanded, triggerId, panelId, preferredHeight, close)
const rowId = (column: number, row: number) => fieldId + '-option-' + column + '-' + row
const scrollTargets = ref<string[]>([])
function selectedIndex(group: SelectColumn) {
  return Math.max(0, group.options.findIndex(item => item.value === group.value))
}

function open() {
  if (props.disabled || expanded.value) return
  emit('open')
  openDropdownId.value = fieldId
}
function close() {
  if (expanded.value) dismissDropdown()
}
function toggle() {
  if (expanded.value) close()
  else open()
}
function finish() {
  close()
  // #ifdef H5
  document.getElementById(triggerId)?.focus({ preventScroll: true })
  // #endif
}
function choose(column: number, value: string) {
  if (props.disabled || !expanded.value) return
  if (props.columns) emit('pick', column, value)
  else {
    finish()
    emit('update:modelValue', value)
  }
}
function confirm() {
  if (props.disabled || props.invalid || !expanded.value) return
  finish()
  emit('confirm')
}

watch(() => props.disabled, disabled => { if (disabled) close() })
watch(() => expanded.value ? groups.value.map(group => group.value) : null, (values) => {
  if (values) scrollTargets.value = groups.value.map((group, col) => rowId(col, Math.max(0, selectedIndex(group) - 1)))
}, { immediate: true })
onBeforeUnmount(close)
defineExpose({ open, close })

// #ifdef H5
watch(expanded, (shown, _, onCleanup) => {
  if (!shown) return
  const outside = (event: Event) => {
    if (event.target instanceof Node && !document.getElementById(fieldId)?.contains(event.target)
      && !document.getElementById(panelId)?.contains(event.target)) close()
  }
  document.addEventListener('pointerdown', outside, true)
  document.addEventListener('focusin', outside, true)
  window.addEventListener('hashchange', close)
  onCleanup(() => {
    document.removeEventListener('pointerdown', outside, true)
    document.removeEventListener('focusin', outside, true)
    window.removeEventListener('hashchange', close)
  })
})
// #endif
function leaveMenu(event: KeyboardEvent) {
  // #ifdef H5
  const stops = document.getElementById(panelId)?.querySelectorAll<HTMLElement>(
    '[tabindex="0"]:not([disabled]), uni-button:not([tabindex="-1"]):not([disabled]), a[href]')
  if (!stops?.length || document.activeElement !== stops[event.shiftKey ? 0 : stops.length - 1]) return
  finish()
  if (event.shiftKey) event.preventDefault()
  // #endif
}
async function focusOption(col: number, row?: number) {
  open()
  await nextTick()
  const group = groups.value[col]
  if (!expanded.value || !group?.options.length) return
  const index = Math.min(group.options.length - 1, Math.max(0, row ?? selectedIndex(group)))
  // #ifdef H5
  const option = document.getElementById(rowId(col, index))
  option?.focus({ preventScroll: true })
  const list = option?.closest<HTMLElement>('.select-scroll')
  if (list && option) {
    const box = option.getBoundingClientRect()
    const bounds = list.getBoundingClientRect()
    if (box.top < bounds.top) list.scrollTop += box.top - bounds.top
    else if (box.bottom > bounds.bottom) list.scrollTop += box.bottom - bounds.bottom
  }
  // #endif
}
function onKey(event: KeyboardEvent, col = -1, row = 0) {
  if (event.altKey || event.ctrlKey || event.metaKey) return
  switch (event.key) {
    case 'Escape':
      if (!expanded.value) return
      finish()
      break
    case 'Enter':
    case ' ':
      if (col < 0) {
        if (expanded.value) finish()
        else void focusOption(0)
      } else choose(col, groups.value[col]!.options[row]!.value)
      break
    case 'ArrowDown':
    case 'ArrowUp':
      void focusOption(Math.max(col, 0), col < 0 ? undefined : row + (event.key === 'ArrowDown' ? 1 : -1))
      break
    case 'Home':
    case 'End':
      if (col < 0) return
      void focusOption(col, event.key === 'Home' ? 0 : groups.value[col]!.options.length - 1)
      break
    case 'ArrowLeft':
    case 'ArrowRight':
      if (!props.columns || col < 0) return
      void focusOption(Math.min(groups.value.length - 1, Math.max(0, col + (event.key === 'ArrowRight' ? 1 : -1))))
      break
    default: return
  }
  event.stopPropagation()
  event.preventDefault()
}
</script>

<template>
  <view :id="fieldId" class="select-wrap" :class="{ 'select-inline': inline, 'select-open': expanded }">
    <text v-if="!inline && !hideLabel" class="field-label">{{ label }}</text>
    <button :id="triggerId" class="select-trigger" :class="{ 'custom-trigger': !!$slots.trigger }"
      :role="columns ? 'button' : 'combobox'" :aria-role="columns ? 'button' : 'combobox'"
      :aria-haspopup="columns ? undefined : 'listbox'" :aria-expanded="expanded"
      :aria-controls="expanded ? (columns ? panelId : panelId + '-0') : undefined" :aria-label="label + '，' + current"
      :disabled="disabled" tabindex="0" hover-class="select-press" @tap.stop="toggle" @keydown="onKey($event)">
      <slot name="trigger"><text class="select-value">{{ current }}</text></slot>
      <view class="select-arrow" aria-hidden="true" />
    </button>
    <!-- #ifdef H5 -->
    <Teleport v-if="expanded && menuStyle" :to="menuHost">
    <!-- #endif -->
    <!-- #ifdef MP-WEIXIN -->
    <root-portal v-if="expanded && menuStyle">
    <!-- #endif -->
    <view :id="panelId" class="select-menu" :style="menuStyle" :role="columns ? 'group' : undefined"
      :aria-role="columns ? 'group' : undefined" :aria-label="label" @tap.stop
      @keydown.esc.stop.prevent="finish" @keydown.tab="leaveMenu">
      <view class="select-columns">
        <view v-for="(group, col) in groups" :key="col" :id="panelId + '-' + col" class="select-column" role="listbox" aria-role="listbox" :aria-label="group.label">
          <text v-if="columns" class="select-column-label">{{ group.label }}</text>
          <ScrollRegion v-if="group.options.length" class="select-scroll" tabindex="-1" :label="group.label" :target="scrollTargets[col]"
            :style="{ height: group.options.length > 5 || columns ? 'min(224px, 38vh)' : undefined }">
            <button v-for="(item, row) in group.options" :id="rowId(col, row)" :key="item.value"
              class="select-option" :class="{ 'is-selected': item.value === group.value }"
              role="option" aria-role="option" :aria-selected="item.value === group.value"
              :tabindex="row === selectedIndex(group) ? 0 : -1" hover-class="select-press"
              @tap.stop="choose(col, item.value)" @keydown="onKey($event, col, row)">
              <view class="option-copy"><text>{{ item.label }}</text><text v-if="item.description" class="option-description">{{ item.description }}</text></view>
              <text v-if="item.value === group.value" class="select-check" aria-hidden="true">✓</text>
            </button>
          </ScrollRegion>
          <text v-else class="select-empty" role="status">{{ emptyText || '暂无可选项' }}</text>
        </view>
      </view>
      <view v-if="columns" class="select-footer">
        <text v-if="invalid" class="error" role="alert">{{ invalid }}</text>
        <button class="btn" @tap.stop="finish">取消</button>
        <button class="btn primary" :disabled="!!invalid" @tap.stop="confirm">确定</button>
      </view>
      <view v-if="$slots.footer" class="select-footer"><slot name="footer" /></view>
    </view>
    <!-- #ifdef MP-WEIXIN -->
    </root-portal>
    <!-- #endif -->
    <!-- #ifdef H5 -->
    </Teleport>
    <!-- #endif -->
  </view>
</template>

<style scoped>
.select-wrap { --select-arrow-inset: 16px; --select-arrow-space: calc(var(--select-arrow-inset) + 21px); min-width: 0; max-width: 100%; text-align: left; }
.select-inline { display: inline-block; vertical-align: middle; }
.select-trigger {
  position: relative; box-sizing: border-box; width: 100%; min-width: 0; height: var(--control-height);
  display: flex; align-items: center; justify-content: space-between; gap: 9px;
  margin: 0; padding: 0 var(--select-arrow-space) 0 11px; border: 1px solid var(--control-edge); border-radius: 8px;
  background: var(--reading-contrast, #21172d); color: var(--text); font: inherit;
  font-size: var(--reader-label); line-height: 1.35; text-align: left;
}
.select-trigger::after, .select-option::after { border: 0; }
.select-trigger[disabled] { opacity: .55; }
.select-open > .select-trigger { border-color: var(--gold); }
.select-inline .select-trigger { padding: 0 var(--select-arrow-space) 0 4px; border: 0; background: transparent; color: inherit; font: inherit; }
.select-trigger.custom-trigger {
  display: grid; grid-template-columns: minmax(0, 1fr); align-items: stretch; justify-content: stretch;
  height: auto; gap: 0; padding: 0; background: transparent; border: 0;
}
.select-value { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.select-arrow {
  position: absolute; top: 50%; right: var(--select-arrow-inset); width: 12px; height: 8px;
  transform: translateY(-50%); pointer-events: none; color: var(--gold);
}
.select-arrow::before, .select-arrow::after {
  content: ''; position: absolute; top: 50%; width: 7.5px; height: 2px;
  background: currentColor; border-radius: 2px;
}
.select-arrow::before { left: 0; transform: translateY(-50%) rotate(40deg); }
.select-arrow::after { right: 0; transform: translateY(-50%) rotate(-40deg); }
.select-open .select-arrow { transform: translateY(-50%) rotate(180deg); }
.select-menu {
  position: fixed; z-index: 2200; display: flex; flex-direction: column;
  box-sizing: border-box; margin: 0; padding: 4px; min-width: 0;
  border: 1px solid var(--gilt-edge); border-radius: 8px;
  background: #281b31; color: var(--text); box-shadow: 0 4px 12px #10091c52;
  font: 400 var(--reader-label)/1.4 var(--sans); text-align: left;
}
.select-columns { display: flex; gap: 4px; min-height: 0; overflow: hidden; }
.select-column { flex: 1; display: flex; flex-direction: column; min-width: 0; min-height: 0; }
.select-column-label, .select-empty { display: block; flex: none; padding: 5px 8px; color: var(--muted); }
.select-scroll { min-height: 0; max-height: min(224px, 38vh); scrollbar-width: thin; scrollbar-color: #856680 #261a30; }
.select-option {
  box-sizing: border-box; display: flex; align-items: center; justify-content: space-between;
  gap: 4px; width: 100%; min-height: var(--control-height); padding: 6px 9px; margin: 0;
  border: 0; border-radius: 4px; background: transparent; color: var(--text);
  font: inherit; text-align: left; white-space: normal; overflow-wrap: anywhere;
}
.option-copy { display: grid; min-width: 0; }
.option-description { color: var(--muted); font-size: var(--reader-small, .86em); }
.select-check { flex: none; color: var(--gold); }
.select-option.is-selected, .select-press { background: #493246; color: #ffe1a2; }
.select-footer { flex: none; display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 6px; border-top: 1px solid #72546b; margin-top: 4px; padding: 6px 2px 2px; }
.select-footer .error { flex-basis: 100%; }
.select-option:focus-visible, .select-trigger:focus-visible { outline: 2px solid var(--gold); outline-offset: -2px; }
</style>
