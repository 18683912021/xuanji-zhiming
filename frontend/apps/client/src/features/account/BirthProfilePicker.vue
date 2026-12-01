<script setup lang="ts">
import ModalLayer from '../../components/ModalLayer.vue'
import { computed, nextTick, ref } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import NavLink from '../../components/NavLink.vue'
import { destination } from '../../shared/navigation'
import { silkTexture } from '../../shared/artwork'
import { useReducedMotion } from '../../shared/reducedMotion'
import type { BirthProfile } from './state'

defineOptions({ options: { virtualHost: true } })

const props = withDefaults(defineProps<{
  modelValue: string
  items: readonly BirthProfile[]
  label?: string
  clearable?: boolean
  showManage?: boolean
  disabled?: boolean
  compact?: boolean
}>(), { label: '出生档案', showManage: true })
const emit = defineEmits<{ 'update:modelValue': [id: string] }>()
const selected = computed(() => props.items.find((item) => item.id === props.modelValue))
const canChoose = computed(() => props.clearable || props.items.length > 1 || !selected.value)
const opened = ref(false)
const panel = ref()
const opener = ref()
const reducedMotion = useReducedMotion()

// #ifdef H5
function element(refValue: { $el?: HTMLElement } | HTMLElement | undefined): HTMLElement | undefined {
  if (refValue instanceof HTMLElement) return refValue
  return refValue?.$el
}
// #endif

async function open() {
  if (props.disabled || !canChoose.value || opened.value) return
  opened.value = true
  // #ifdef H5
  await nextTick()
  const dialog = element(panel.value)
  const focus = dialog?.querySelector<HTMLElement>('[aria-pressed="true"]') || dialog?.querySelector<HTMLElement>('.pick-close')
  focus?.focus({ preventScroll: true })
  // #endif
}

async function close(restoreFocus = true) {
  if (!opened.value) return
  opened.value = false
  // #ifdef H5
  if (restoreFocus) {
    await nextTick()
    element(opener.value)?.focus({ preventScroll: true })
  }
  // #endif
}

function choose(id: string) {
  if (props.disabled) return
  if (id !== props.modelValue) emit('update:modelValue', id)
  void close()
}

function onKeydown(event: KeyboardEvent) {
  // #ifdef H5
  if (event.key === 'Escape') {
    event.preventDefault()
    void close()
  } else if (event.key === 'Tab') {
    const stops = element(panel.value)?.querySelectorAll<HTMLElement>('a[href], [tabindex="0"]')
    const first = stops?.[0]
    const last = stops?.[stops.length - 1]
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault()
      last?.focus()
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault()
      first?.focus()
    }
  }
  // #endif
}
</script>

<template>
  <view v-if="items.length" class="profile-picker" :class="{ 'motion-off': reducedMotion, 'compact-picker': compact }">
    <view v-if="!canChoose && selected" class="profile-trigger">
      <view class="profile-emblem"><AppIcon name="user" /></view>
      <view class="profile-identity">
        <text class="profile-caption">{{ label }}</text>
        <text class="profile-name">{{ selected.name }}</text>
      </view>
      <text v-if="selected.isDefault" class="default-mark">默认档案</text>
    </view>
    <button v-else ref="opener" class="profile-trigger profile-interactive"
      role="button" tabindex="0" aria-haspopup="dialog" :aria-expanded="opened"
      :aria-label="(selected ? '切换' : '选择') + label + (selected ? '，当前 ' + selected.name : '')"
      :disabled="disabled" @tap="open" @keydown.enter.prevent="open" @keydown.space.prevent="open">
      <view class="profile-emblem"><AppIcon name="user" /></view>
      <view class="profile-identity">
        <text class="profile-caption">{{ label }}</text>
        <text class="profile-name">{{ selected?.name || (clearable ? '不关联档案' : '请选择档案') }}</text>
      </view>
      <text v-if="selected?.isDefault" class="default-mark">默认档案</text>
      <text class="pick-chevron" aria-hidden="true">⌄</text>
    </button>

    <ModalLayer v-if="opened" :label="'选择' + label" @close="close()">
    <view class="pick-overlay">
      <view class="pick-scrim" aria-hidden="true" @tap="close()" @touchmove.stop.prevent @wheel.prevent />
      <view ref="panel" class="pick-panel" role="dialog" aria-modal="true" :aria-label="'选择' + label" @keydown="onKeydown">
        <image class="pick-texture" :src="silkTexture" mode="aspectFill" aria-hidden="true" />
        <view class="pick-heading">
          <view class="pick-seal"><AppIcon name="seal" /></view>
          <text class="pick-title">选择{{ label }}</text>
          <button class="pick-close" role="button" tabindex="0" aria-label="关闭档案选择"
            @tap="close()" @keydown.enter.prevent="close()" @keydown.space.prevent="close()">×</button>
        </view>

        <scroll-view class="pick-scroll" scroll-y :show-scrollbar="false" :style="{ height: ((items.length + (clearable ? 1 : 0)) * 65 - 4) + 'px' }">
          <view class="pick-options">
            <button v-if="clearable" class="pick-option" :class="{ 'is-selected': !selected }"
              role="button" tabindex="0" :aria-pressed="!selected"
              @tap="choose('')" @keydown.enter.prevent="choose('')" @keydown.space.prevent="choose('')">
              <view class="option-emblem"><AppIcon name="note" /></view>
              <text class="option-name">不关联档案</text>
              <text v-if="!selected" class="option-state" aria-hidden="true">✓</text>
            </button>
            <button v-for="item in items" :key="item.id" class="pick-option"
              :class="{ 'is-selected': item.id === selected?.id }" role="button" tabindex="0"
              :aria-label="item.name + (item.isDefault ? '，默认档案' : (item.relation ? '，' + item.relation : ''))"
              :aria-pressed="item.id === selected?.id"
              @tap="choose(item.id)" @keydown.enter.prevent="choose(item.id)" @keydown.space.prevent="choose(item.id)">
              <view class="option-emblem"><AppIcon name="user" /></view>
              <text class="option-name">{{ item.name }}</text>
              <text v-if="item.isDefault" class="default-mark">默认档案</text>
              <text v-else-if="item.relation" class="option-relation">{{ item.relation }}</text>
              <text v-if="item.id === selected?.id" class="option-state" aria-hidden="true">✓</text>
            </button>
          </view>
        </scroll-view>

        <view class="pick-footer">
          <NavLink v-if="showManage" class="pick-manage" :to="destination('account', 'profiles')" @tap="close(false)" @click="close(false)">档案管理</NavLink>
        </view>
      </view>
    </view>
    </ModalLayer>
  </view>
</template>

<style scoped>
.profile-picker {
  --profile-gold: #f2d59b;
  --profile-muted: #c9b7d2;
  min-width: 0;
}
.profile-trigger {
  position: relative;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto auto;
  align-items: center;
  gap: 11px;
  min-width: 0;
  min-height: 76px;
  width: 100%;
  margin: 0;
  padding: 10px 13px;
  border: 1px solid #c59c685e;
  border-radius: 11px;
  background: radial-gradient(ellipse at 6% 5%, #74536d5e, transparent 72%),
    linear-gradient(145deg, #37223cd5, #1c1129bd 68%, #25182dbd);
  color: #f5e8f3;
  text-align: left;
  box-shadow: inset 0 1px #ffdda233, inset 0 -6px 15px #10091d5c, 0 5px 14px #0b051841;
}
.profile-trigger::after {
  content: '';
  position: absolute;
  inset: 3px;
  pointer-events: none;
  border: 1px solid #edc58b15;
  border-radius: 8px;
}
.profile-interactive { transition: box-shadow 180ms ease, border-color 180ms ease; }
.profile-interactive:hover, .profile-interactive:focus-visible {
  border-color: #e5bc84c7;
  box-shadow: inset 0 1px #ffdda25c, inset 0 -6px 15px #10091d5c, 0 5px 20px #0b05188f;
}
.profile-emblem, .option-emblem, .pick-seal {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  aspect-ratio: 1;
  border-radius: 50%;
  background: radial-gradient(circle at 39% 30%, #7d5c645f, #20142e 72%);
  border: 1px solid #c69b5e57;
  box-shadow: inset 0 1px #f9d99529, 0 2px 7px #0906149c;
}
.profile-emblem { width: 42px; }
.profile-emblem .app-icon { width: 26px; height: 26px; filter: drop-shadow(0 1px 3px #d4a26287); }
.profile-identity { display: grid; min-width: 0; gap: 2px; }
.profile-caption { font-size: 12px; color: var(--profile-muted); line-height: 1.3; }
.profile-name, .option-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font: 650 19px/1.35 var(--serif);
  text-shadow: 0 2px 6px #0c0616;
}
.default-mark {
  color: var(--profile-gold);
  border: 1px solid #d9ae6b65;
  border-radius: 4px;
  padding: 2px 6px;
  background: #a67b4a25;
  font-size: 11px;
  line-height: 1.35;
  white-space: nowrap;
}
.pick-chevron { color: var(--profile-gold); font-size: 20px; line-height: 1; }
.compact-picker .profile-trigger { grid-template-columns: 31px minmax(0, 1fr) 12px; gap: 4px 7px; min-height: 58px; padding: 8px; }
.compact-picker .profile-emblem { grid-column: 1; grid-row: 1 / span 2; width: 31px; }
.compact-picker .profile-emblem .app-icon { width: 22px; height: 22px; }
.compact-picker .profile-identity { grid-column: 2; }
.compact-picker .profile-caption { white-space: nowrap; }
.compact-picker .profile-name { font-size: 16px; }
.compact-picker .profile-trigger > .default-mark { grid-column: 2; grid-row: 2; justify-self: start; }
.compact-picker .pick-chevron { grid-column: 3; grid-row: 1 / span 2; }
.pick-overlay {
  position: fixed;
  inset: 0;
  z-index: 50;
  display: grid;
  place-items: center;
  padding: 12px;
  isolation: isolate;
}
.pick-scrim {
  position: absolute;
  inset: 0;
  z-index: -1;
  background: #10091cca;
  backdrop-filter: blur(6px);
  animation: profile-fade 200ms ease-out both;
}
.pick-panel {
  position: relative;
  display: flex;
  flex-direction: column;
  width: 100%;
  max-width: 450px;
  max-height: 100%;
  min-width: 0;
  overflow: hidden;
  padding: 23px clamp(14px, 4vw, 24px) 13px;
  border: 1px solid #d1a873bd;
  border-radius: 17px;
  background: radial-gradient(ellipse at 50% 0%, #674666, transparent 68%), #271933;
  box-shadow: inset 0 1px #f8db9c69, inset 0 -11px 20px #10081991,
    0 24px 70px #080411ce, 0 0 33px #a87c7833;
  animation: profile-open 250ms cubic-bezier(.2, .72, .23, 1) both;
}
.pick-panel::before {
  content: '';
  position: absolute;
  z-index: 1;
  inset: 5px;
  pointer-events: none;
  border: 1px solid #f0c8942b;
  border-radius: 12px;
}
.pick-texture {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: .26;
  mix-blend-mode: screen;
  pointer-events: none;
}
.pick-heading, .pick-scroll, .pick-footer { position: relative; }
.pick-heading {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 0 0 12px;
}
.pick-seal { width: 36px; }
.pick-seal .app-icon { width: 24px; height: 24px; }
.pick-title { color: #ffe7c6; font: 650 23px/1.35 var(--serif); text-shadow: 0 2px 7px #170621; }
.pick-close {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  flex-shrink: 0;
  margin: 0 0 0 auto;
  padding: 0;
  border: 1px solid #d7b68e58;
  border-radius: 7px;
  background: #1e122b9c;
  color: var(--profile-gold);
  font-size: 25px;
  line-height: 1;
}
.pick-scroll { min-height: 0; max-height: min(50vh, 370px); }
.pick-options { display: grid; gap: 8px; padding: 2px; }
.pick-option {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto auto;
  align-items: center;
  gap: 10px;
  width: 100%;
  min-height: 57px;
  margin: 0;
  padding: 8px 10px;
  border-radius: 8px;
  border: 1px solid #a388a960;
  background: linear-gradient(145deg, #43304bd1, #21132dd1);
  color: #f3e5f3;
  text-align: left;
}
.pick-option.is-selected {
  border-color: #e9c88eaf;
  background: radial-gradient(100% 160% at 12% 0%, #78566c, transparent), #35223f;
  box-shadow: inset 0 1px #f5db9e42, inset 0 -3px 9px #1a0c2880, 0 3px 7px #120b227a;
}
.pick-option:hover, .pick-option:focus-visible, .pick-close:focus-visible { border-color: var(--profile-gold); }
.option-emblem { width: 31px; }
.option-emblem .app-icon { width: 19px; height: 19px; }
.option-name { font-size: 17px; }
.option-relation { color: var(--profile-muted); font-size: 12px; white-space: nowrap; }
.option-state { grid-column: 4; color: var(--profile-gold); font-size: 18px; line-height: 1; }
.pick-footer { display: flex; justify-content: flex-end; margin-top: 6px; }
.pick-manage { min-height: 40px; display: inline-flex; align-items: center; color: var(--profile-gold); font-size: 13px; }
.motion-off .pick-panel, .motion-off .pick-scrim { animation: none; }
@keyframes profile-fade { from { opacity: 0; } to { opacity: 1; } }
@keyframes profile-open {
  from { opacity: 0; transform: translateY(11px) scale(.985); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}
@media (max-width: 767px) {
  .pick-overlay { align-items: end; padding: 8px 10px 10px; }
  .pick-panel { border-radius: 16px; padding-top: 16px; }
  .pick-title { font-size: 20px; }
}
@media (prefers-reduced-motion: reduce) {
  .pick-panel, .pick-scrim { animation: none; }
  .profile-interactive { transition: none; }
}
</style>
