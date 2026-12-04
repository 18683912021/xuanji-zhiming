<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { apiMessage } from '../../shared/api'
import { BEIJING_TIME_ZONE, birthTimezoneLabel, clockOccurrences } from '../account/birth'
import { saveChartBirth, type BirthProfile } from '../account/state'
import ChartPlaceField from './ChartPlaceField.vue'
import { chartBirth, chartSite, type ChartBirth, type ChartSite } from './chartBirth'

const props = defineProps<{ modelValue: ChartBirth; profile?: BirthProfile; disabled?: boolean; readOnlySave?: boolean; field?: string }>()
const emit = defineEmits<{ 'update:modelValue': [draft: ChartBirth] }>()
const clockOpen = ref(props.field === 'clock')
const saving = ref(false)
const status = ref('')
const error = ref('')
const original = computed(() => chartBirth(props.profile))
const placeChanged = computed(() => JSON.stringify(original.value.site) !== JSON.stringify(props.modelValue.site))
const changed = computed(() => placeChanged.value || original.value.clock !== props.modelValue.clock || original.value.fold !== props.modelValue.fold)
watch(changed, value => { if (value) status.value = '' })

function edit(draft: ChartBirth) {
  error.value = ''
  emit('update:modelValue', draft)
}
function changeClock(event: Event) {
  const clock = (event as CustomEvent<{ value: string }>).detail?.value ?? (event.target as HTMLInputElement | null)?.value ?? ''
  edit({ ...props.modelValue, clock, fold: '' })
}
function changeSite(site: ChartSite) {
  edit({ ...props.modelValue, site, fold: site.timezone === props.modelValue.site.timezone ? props.modelValue.fold : '' })
}

async function save() {
  if (!props.profile || saving.value || props.disabled) return
  const site = props.modelValue.site
  if (placeChanged.value && (!site.timezone.trim() || ((site.latitude || site.longitude) && !chartSite(site)))) {
    error.value = '请填写成对的有效经纬度。'
    return
  }
  saving.value = true
  error.value = ''
  const profile = props.profile
  const draft = props.modelValue
  try {
    const saved = await saveChartBirth(profile, draft, placeChanged.value)
    if (props.profile?.id !== saved.id) return
    if (props.modelValue === draft) emit('update:modelValue', chartBirth(saved))
    status.value = '出生档案已更新。'
  } catch (cause) {
    if (props.profile?.id === profile.id) error.value = apiMessage(cause)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <view class="stack chart-birth">
    <view class="clock-heading">
      <view class="clock-identity">
        <text class="field-label">出生时刻</text>
        <text>{{ modelValue.clock || '时辰不详' }} · {{ birthTimezoneLabel(modelValue.site.timezone) }}</text>
      </view>
      <button class="link" :disabled="disabled || saving" :aria-expanded="clockOpen" role="button" tabindex="0" @tap="clockOpen = !clockOpen" @keydown.enter.prevent="clockOpen = !clockOpen">
        {{ clockOpen ? '收起' : modelValue.clock ? '更改时刻' : '补出生时刻' }}
      </button>
    </view>
    <view v-if="clockOpen" class="stack">
      <view>
        <text class="field-label">出生时间</text>
        <input class="field chart-birth-clock" :value="modelValue.clock" maxlength="8" placeholder="HH:mm 或 HH:mm:ss"
          aria-label="出生时间" :disabled="disabled || saving" @input="changeClock" />
      </view>
      <view v-if="modelValue.clock && modelValue.site.timezone !== BEIJING_TIME_ZONE" class="stack clock-occurrences">
        <text class="field-label">当地时刻重复时</text>
        <view class="chips">
          <button v-for="item in clockOccurrences" :key="item.value" class="chip" :class="{ selected: item.value === modelValue.fold }"
            :aria-pressed="item.value === modelValue.fold" :disabled="disabled || saving" role="button" tabindex="0"
            @tap="edit({ ...modelValue, fold: item.value })" @keydown.enter.prevent="edit({ ...modelValue, fold: item.value })">{{ item.label }}</button>
        </view>
      </view>
      <text v-if="modelValue.clock && modelValue.site.timezone !== BEIJING_TIME_ZONE" class="muted small">当地回拨可能使同一时刻出现两次。遇到跳过的时刻时，请核对原记录。</text>
    </view>
    <ChartPlaceField :model-value="modelValue.site" :disabled="disabled || saving" :initially-open="field === 'place'" @update:model-value="changeSite" />
    <view v-if="changed && profile && !readOnlySave" class="stack birth-save">
      <text class="muted small">本次排盘会记录当前输入。长期使用这份资料时，可更新出生档案。</text>
      <button class="btn" :disabled="disabled || saving" role="button" tabindex="0" @tap="save" @keydown.enter.prevent="save">{{ saving ? '正在更新…' : '更新出生档案' }}</button>
    </view>
    <text v-if="status" class="gold small" role="status">{{ status }}</text>
    <text v-if="error" class="error small" role="alert">{{ error }}</text>
  </view>
</template>

<style scoped>
.chart-birth { gap: 12px; }
.clock-heading { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.clock-identity { min-width: 0; overflow-wrap: anywhere; }
.clock-identity .field-label { margin-bottom: 2px; }
.clock-occurrences { gap: 4px; }
.clock-occurrences .chip { padding-inline: 8px; font-size: 12px; }
.birth-save { padding-top: 8px; border-top: 1px solid #d0a36c45; }
</style>
