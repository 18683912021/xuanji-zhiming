<script setup lang="ts">
import SelectField from '../../components/SelectField.vue'
import { computed, ref } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import NavLink from '../../components/NavLink.vue'
import { destination } from '../../shared/navigation'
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
  nameOnly?: boolean
  paired?: boolean
  allowAdd?: boolean
}>(), { label: '当前档案', emptyLabel: '不关联档案', showManage: true })
const emit = defineEmits<{ 'update:modelValue': [id: string]; empty: []; add: [] }>()
const selected = computed(() => props.items.find((item) => item.id === props.modelValue))
const canChoose = computed(() => props.allowAdd || props.clearable || props.items.length > 1 || !selected.value)
const oneLine = computed(() => props.label === '当前档案')
const triggerClass = computed(() => props.nameOnly ? 'chip compact-chip name-trigger' : 'profile-trigger')
const triggerName = computed(() => {
  if (selected.value) return selected.value.name
  if (props.clearable) return props.emptyLabel
  return !props.items.length && props.allowAdd ? '添加档案' : '请选择档案'
})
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
const field = ref<InstanceType<typeof SelectField>>()
const options = computed(() => [
  ...(props.clearable ? [{ value: '', label: props.emptyLabel }] : []),
  ...props.items.map(item => ({
    value: item.id,
    label: optionName(item),
    description: props.nameOnly ? undefined : [item.relation, profileTimeLabel(item),
      item.latitude != null && item.longitude != null ? '已有坐标' : '待补坐标', item.isDefault ? '默认档案' : ''].filter(Boolean).join(' · '),
  })),
])
function open() {
  if (props.disabled || !canChoose.value) return
  if (!props.items.length && props.allowAdd) emit('add')
  else if (!props.items.length && props.paired) emit('empty')
  else field.value?.open()
}
function add() {
  field.value?.close()
  emit('add')
}
defineExpose({ open })
</script>

<template>
  <view v-if="items.length || paired || allowAdd" class="profile-picker" :class="{ 'compact-picker': compact, 'paired-picker': paired, 'name-only-picker': nameOnly }">
    <view v-if="!canChoose && selected" :class="triggerClass">
      <view class="profile-emblem" aria-hidden="true"><AppIcon :name="nameOnly ? 'note' : 'user'" /></view>
      <text v-if="nameOnly" class="profile-name">{{ selected.name }}</text>
      <template v-else>
        <view class="profile-identity">
          <text v-if="!oneLine" class="profile-caption">{{ label }}</text>
          <text class="profile-name">{{ oneLine ? label + ' · ' : '' }}{{ selected.name }}</text>
        </view>
        <text v-if="selected.isDefault" class="default-mark">默认档案</text>
      </template>
    </view>
    <button v-else-if="!items.length && (allowAdd || paired)" :class="triggerClass" :disabled="disabled"
      :aria-label="label + '，' + triggerName" @tap="open" @keydown.enter.prevent="open" @keydown.space.prevent="open">
      <view class="profile-emblem" aria-hidden="true"><AppIcon :name="nameOnly ? 'note' : 'user'" /></view>
      <view class="profile-identity"><text v-if="!nameOnly && !oneLine" class="profile-caption">{{ label }}</text>
        <text class="profile-name">{{ triggerName }}</text></view>
    </button>
    <SelectField v-else ref="field" hide-label :label="label" :model-value="modelValue" :display="triggerName"
      :options="options" :disabled="disabled" @update:model-value="id => { if (id !== modelValue) emit('update:modelValue', id) }">
      <template #trigger>
        <view :class="[triggerClass, 'profile-interactive']">
          <view class="profile-emblem" aria-hidden="true"><AppIcon :name="nameOnly ? 'note' : 'user'" /></view>
          <text v-if="nameOnly" class="profile-name">{{ triggerName }}</text>
          <template v-else>
            <view class="profile-identity">
              <text v-if="!oneLine" class="profile-caption">{{ label }}</text>
              <text class="profile-name">{{ oneLine && selected ? label + ' · ' : '' }}{{ triggerName }}</text>
            </view>
            <text v-if="selected?.isDefault || paired" class="default-mark" :class="{ 'default-space': paired && !selected?.isDefault }">{{ selected?.isDefault ? '默认档案' : '　' }}</text>
          </template>
        </view>
      </template>
      <template v-if="allowAdd || showManage" #footer>
        <button v-if="allowAdd" class="btn" :disabled="disabled" @tap="add">新增出生档案</button>
        <NavLink v-if="showManage" class="link" :to="destination('account', 'profiles')" @tap="field?.close()" @click="field?.close()">档案管理</NavLink>
      </template>
    </SelectField>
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
  grid-template-columns: auto minmax(0, 1fr) auto;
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
.profile-emblem {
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
.profile-name {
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
.compact-picker .profile-trigger { grid-template-columns: 31px minmax(0, 1fr); gap: 4px 7px; min-height: 58px; padding: 8px; }
.compact-picker .profile-emblem { grid-column: 1; grid-row: 1 / span 2; width: 31px; }
.compact-picker .profile-emblem .app-icon { width: 22px; height: 22px; }
.compact-picker .profile-identity { grid-column: 2; }
.compact-picker .profile-caption { white-space: nowrap; }
.compact-picker .profile-name { font-size: 16px; }
.compact-picker .profile-trigger > .default-mark { grid-column: 2; grid-row: 2; justify-self: start; }
.profile-picker .profile-interactive { box-sizing: border-box; width: 100%; padding-right: var(--select-arrow-space); }
.name-only-picker { max-width: min(100%, 18em); }
.name-trigger { max-width: 100%; }
.name-trigger .profile-emblem {
  box-sizing: border-box;
  width: 22px;
  height: 22px;
  border: 1px solid #c29b66;
  border-radius: 5px;
  background: linear-gradient(140deg, #684b4b, #39243a 50%, #24172b);
  box-shadow: inset 0 1px #f6d89d66, inset 0 -1px #170e20, 0 1px 2px #160d21;
}
.name-trigger .profile-emblem .app-icon { width: 18px; height: 18px; filter: drop-shadow(0 1px 1px #170e20); }
.name-trigger .profile-name { min-width: 0; font: inherit; text-shadow: none; }
.paired-picker, .paired-picker .profile-trigger { width:100%; min-width:0; }
.paired-picker .profile-trigger { min-height:88px; grid-template-rows:auto 18px; align-content:center; }
.paired-picker .profile-name { white-space:normal; overflow-wrap:anywhere; }
.paired-picker .default-space { visibility:hidden; }
</style>
