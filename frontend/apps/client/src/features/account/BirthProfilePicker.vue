<script setup lang="ts">
import DetailDialog from '../../components/DetailDialog.vue'
import { computed, ref } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import NavLink from '../../components/NavLink.vue'
import { destination } from '../../shared/navigation'
import { useReducedMotion } from '../../shared/reducedMotion'
import { profileTimeLabel } from './birth'
import type { BirthProfile } from './state'

defineOptions({ options: { virtualHost: true } })

const props = withDefaults(defineProps<{
  modelValue: string
  items: readonly BirthProfile[]
  label?: string
  clearable?: boolean
  emptyLabel?: string
  showManage?: boolean
  disabled?: boolean
  compact?: boolean
  paired?: boolean
  allowAdd?: boolean
}>(), { label: '当前档案', emptyLabel: '不关联档案', showManage: true })
const emit = defineEmits<{ 'update:modelValue': [id: string]; empty: []; add: [] }>()
const selected = computed(() => props.items.find((item) => item.id === props.modelValue))
const canChoose = computed(() => props.allowAdd || props.clearable || props.items.length > 1 || !selected.value)
const oneLine = computed(() => props.label === '当前档案')
const nameCounts = computed(() => {
  const counts = new Map<string, number>()
  for (const item of props.items) counts.set(item.name, (counts.get(item.name) || 0) + 1)
  return counts
})
function optionName(item: BirthProfile) {
  if ((nameCounts.value.get(item.name) || 0) < 2) return item.name
  const same = props.items.filter(other => other.name === item.name)
  const date = same.filter(other => other.date === item.date).length > 1 ? item.date + ' · ' + (same.indexOf(item) + 1) : item.date
  return item.name + ' · ' + date
}
const opened = ref(false)
const dialog = ref<InstanceType<typeof DetailDialog>>()
let picked: string | undefined
let adding = false
const reducedMotion = useReducedMotion()

function open() {
  if (props.disabled || !canChoose.value) return
  if (props.allowAdd && !props.items.length) emit('add')
  else if (props.paired && !props.items.length) emit('empty')
  else opened.value = true
}

defineExpose({ open })
function add() { adding = true; dialog.value?.dismiss() }
function choose(id: string) {
  if (props.disabled) return
  picked = id
  dialog.value?.dismiss()
}
function close() {
  opened.value = false
  if (adding) { adding = false; emit('add') }
  else if (picked !== undefined && picked !== props.modelValue) emit('update:modelValue', picked)
  picked = undefined
}
</script>

<template>
  <view v-if="items.length || paired || allowAdd" class="profile-picker" :class="{ 'motion-off': reducedMotion, 'compact-picker': compact, 'paired-picker': paired }">
    <view v-if="!canChoose && selected" class="profile-trigger">
      <view class="profile-emblem"><AppIcon name="user" /></view>
      <view class="profile-identity">
        <text v-if="!oneLine" class="profile-caption">{{ label }}</text>
        <text class="profile-name">{{ oneLine ? label + ' · ' : '' }}{{ selected.name }}</text>
      </view>
      <text v-if="selected.isDefault" class="default-mark">默认档案</text>
    </view>
    <button v-else class="profile-trigger profile-interactive"
      role="button" tabindex="0" aria-haspopup="dialog" :aria-expanded="opened"
      :aria-label="(selected ? '切换' : '选择') + label + (selected ? '，当前 ' + selected.name : '')"
      :disabled="disabled" @tap="open" @keydown.enter.prevent="open" @keydown.space.prevent="open">
      <view class="profile-emblem"><AppIcon name="user" /></view>
      <view class="profile-identity">
        <text v-if="!oneLine" class="profile-caption">{{ label }}</text>
        <text class="profile-name">{{ oneLine && selected ? label + ' · ' : '' }}{{ selected?.name || (clearable ? emptyLabel : !items.length && allowAdd ? '添加档案' : '请选择档案') }}</text>
      </view>
      <text v-if="selected?.isDefault || paired" class="default-mark" :class="{ 'default-space': paired && !selected?.isDefault }">{{ selected?.isDefault ? '默认档案' : '　' }}</text>
      <text class="pick-chevron" aria-hidden="true">⌄</text>
    </button>

    <DetailDialog v-if="opened" ref="dialog" :title="'选择' + label" return-label="返回原处" @close="close">
      <view class="pick-options">
        <button v-if="clearable" class="pick-option" :class="{ 'is-selected': !selected }"
          role="button" tabindex="0" :aria-pressed="!selected"
          @tap="choose('')" @keydown.enter.prevent="choose('')" @keydown.space.prevent="choose('')">
          <view class="option-emblem"><AppIcon name="note" /></view>
          <text class="option-name">{{ emptyLabel }}</text>
          <text v-if="!selected" class="option-state" aria-hidden="true">✓</text>
        </button>
        <button v-for="item in items" :key="item.id" class="pick-option"
          :class="{ 'is-selected': item.id === selected?.id }" role="button" tabindex="0"
          :aria-label="[optionName(item), item.relation, profileTimeLabel(item), item.isDefault ? '默认档案' : ''].filter(Boolean).join('，')"
          :aria-pressed="item.id === selected?.id"
          @tap="choose(item.id)" @keydown.enter.prevent="choose(item.id)" @keydown.space.prevent="choose(item.id)">
          <view class="option-emblem"><AppIcon name="user" /></view>
          <view class="profile-identity"><text class="option-name">{{ optionName(item) }}</text>
            <text class="option-info">{{ item.relation }} · {{ profileTimeLabel(item) }} · {{ item.latitude != null && item.longitude != null ? '已有坐标' : '待补坐标' }}</text></view>
          <text v-if="item.isDefault" class="default-mark">默认档案</text>

          <text v-if="item.id === selected?.id" class="option-state" aria-hidden="true">✓</text>
        </button>
        <button v-if="allowAdd" class="btn" :disabled="disabled" @tap="add">新增出生档案</button>
      </view>
      <template v-if="showManage" #footer>
        <NavLink class="pick-manage" :to="destination('account', 'profiles')"
          @tap="opened = false" @click="opened = false">档案管理</NavLink>
      </template>
    </DetailDialog>
  </view>
</template>

<style scoped>
.profile-picker, .pick-options, .pick-manage {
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
.profile-emblem, .option-emblem {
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
.pick-option:hover, .pick-option:focus-visible { border-color: var(--profile-gold); }
.option-emblem { width: 31px; }
.option-emblem .app-icon { width: 19px; height: 19px; }
.option-name { font-size: 17px; }
.option-info { color: var(--profile-muted); font-size: 12px; line-height: 1.4; }
.option-state { grid-column: 4; color: var(--profile-gold); font-size: 18px; line-height: 1; }
.pick-manage { min-height: 40px; display: inline-flex; align-items: center; color: var(--profile-gold); font-size: 13px; }
 .paired-picker, .paired-picker .profile-trigger { width:100%; min-width:0; }
.paired-picker .profile-trigger { min-height:88px; grid-template-rows:auto 18px; align-content:center; }
.paired-picker .profile-name { white-space:normal; overflow-wrap:anywhere; }
.paired-picker .default-space { visibility:hidden; }
</style>
