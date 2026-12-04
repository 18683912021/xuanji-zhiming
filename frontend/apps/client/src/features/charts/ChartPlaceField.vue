<script setup lang="ts">
import { timeZoneLabel } from '../../shared/beijingTime'
import { computed, nextTick, onMounted, ref } from 'vue'
import SelectField from '../../components/SelectField.vue'
import { api, apiMessage } from '../../shared/api'
import { BEIJING_TIME_ZONE } from '../account/birth'
import { chartSite, placePrecision, type ChartSite } from './chartBirth'

const props = withDefaults(defineProps<{ modelValue: ChartSite; label?: string; disabled?: boolean; initiallyOpen?: boolean; worldwide?: boolean }>(), {
  label: '出生地',
})
const emit = defineEmits<{ 'update:modelValue': [site: ChartSite] }>()
type City = { id: number; name: string; english: string; country: string; latitude: number; longitude: number; timezone: string }
const open = ref(Boolean(props.initiallyOpen))
const manual = ref(false)
const query = ref(props.modelValue.place)
const results = ref<City[]>([])
const cityField = ref<InstanceType<typeof SelectField>>()
const cityOptions = computed(() => results.value.map(city => ({
  value: String(city.id), label: city.name + ' · ' + city.country, description: city.english,
})))
const version = ref('')
const pending = ref(false)
const error = ref('')
const searched = ref(false)
const point = computed(() => chartSite(props.modelValue))
onMounted(() => { if (open.value) void search() })

async function search(expand = false) {
  if (props.disabled || pending.value) return
  error.value = ''
  pending.value = true
  searched.value = false
  results.value = []
  try {
    const response = await api<{ version: string; items: City[] }>('/astro/places?domestic=' + !props.worldwide + '&q=' + encodeURIComponent(query.value.trim()))
    version.value = response.version
    results.value = response.items
    searched.value = true
    if (expand && open.value && !manual.value) {
      await nextTick()
      cityField.value?.open()
    }
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}

function toggle() {
  if (props.disabled) return
  open.value = !open.value
  if (open.value && !searched.value && !pending.value && !manual.value) void search()
}

function choose(id: string) {
  const city = results.value.find(item => String(item.id) === id)
  if (props.disabled || !city) return
  emit('update:modelValue', {
    place: city.name, timezone: props.worldwide ? city.timezone : BEIJING_TIME_ZONE, longitude: String(city.longitude), latitude: String(city.latitude),
    reference: { source: 'geonames', precision: 'city', id: city.id, version: version.value },
  })
  open.value = false
  manual.value = false
}

function enterManual() {
  if (props.disabled) return
  manual.value = !manual.value
  if (!manual.value && !searched.value && !pending.value) void search()
}
function edit(field: 'place' | 'longitude' | 'latitude' | 'timezone', event: Event) {
  const value = (event as CustomEvent<{ value: string }>).detail?.value ?? (event.target as HTMLInputElement | null)?.value ?? ''
  const timezone = props.worldwide
    ? (field === 'timezone' ? value.trim() : props.modelValue.timezone || BEIJING_TIME_ZONE) : BEIJING_TIME_ZONE
  const site = { ...props.modelValue, [field]: value, timezone, reference: undefined }
  emit('update:modelValue', { ...site, reference: chartSite(site) ? { source: 'manual', precision: 'coordinates' } : undefined })
}
</script>

<template>
  <view class="stack chart-place">
    <view class="place-heading">
      <text class="place-marker" aria-hidden="true">⌖</text>
      <view class="place-identity">
        <text class="field-label">{{ label }}</text>
        <text v-if="point">{{ modelValue.place || '指定坐标' }}</text>
        <text v-else class="muted">{{ modelValue.place ? modelValue.place + ' · 待确认坐标' : '待补充' }}</text>
      </view>
      <button class="link" :disabled="disabled" :aria-expanded="open" role="button" tabindex="0" @tap="toggle" @keydown.enter.prevent="toggle" @keydown.space.prevent="toggle">{{ open ? '收起' : point ? '更换' : '补' + label }}</button>
    </view>
    <text v-if="point" class="muted small">{{ point.latitude }}° 纬 · {{ point.longitude }}° 经 · {{ placePrecision(modelValue.reference) }}<text v-if="worldwide"> · {{ timeZoneLabel(modelValue.timezone) }}</text></text>
    <view v-if="open" class="stack place-options">
      <view v-if="!manual" class="stack">
        <view class="place-search">
          <input v-model="query" class="field" maxlength="80" confirm-type="search" placeholder="中文或英文城市名" :aria-label="'搜索' + label" @confirm="search(true)" />
          <button class="btn" :disabled="disabled || pending" role="button" tabindex="0" @tap.stop="search(true)" @keydown.enter.prevent="!pending && search(true)">搜索</button>
        </view>
        <text v-if="pending" class="muted small" role="status">正在查询城市…</text>
        <text v-if="error" class="error small" role="alert">{{ error }} 可重试或手填。</text>
        <text v-if="searched && !results.length" class="muted small">城市库未找到匹配地点，可以换个名称搜索或手填。</text>
        <SelectField v-if="results.length" ref="cityField" label="匹配地点" placeholder="选择地点"
          :model-value="modelValue.reference?.id ? String(modelValue.reference.id) : ''" :options="cityOptions"
          :disabled="disabled" @update:model-value="choose" />
        <text v-if="results.length" class="muted small">地点资料来自 GeoNames 地名数据库</text>
      </view>
      <button class="link" :disabled="disabled" role="button" tabindex="0" @tap="enterManual" @keydown.enter.prevent="enterManual">{{ manual ? '按城市选择' : '手填经纬度' }}</button>
      <view v-if="manual" class="stack">
        <view><text class="field-label">地点名称（可选）</text><input class="field" :aria-label="label + '名称'" :value="modelValue.place" maxlength="80" @input="edit('place', $event)" /></view>
        <view v-if="worldwide"><text class="field-label">当地时区</text><input class="field" :aria-label="label + '时区'" :value="modelValue.timezone" maxlength="64" placeholder="例如 Europe/London" @input="edit('timezone', $event)" /></view>
        <view class="cols-2">
          <view><text class="field-label">经度 · 东正西负</text><input class="field" :aria-label="label + '经度'" :value="modelValue.longitude" maxlength="16" placeholder="-74.00597" @input="edit('longitude', $event)" /></view>
          <view><text class="field-label">纬度 · 北正南负</text><input class="field" :aria-label="label + '纬度'" :value="modelValue.latitude" maxlength="16" placeholder="40.71427" @input="edit('latitude', $event)" /></view>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.chart-place { gap: 8px; }
.place-heading { display: flex; align-items: center; gap: 8px; min-width: 0; }
.place-marker { flex: none; color: #f0cb92; font-size: 23px; }
.place-identity { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.place-identity .field-label { margin-bottom: 2px; }
.place-options { padding-top: 8px; border-top: 1px solid #d0a36c45; }
.place-search { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 6px; }
.place-search .btn { padding-inline: 10px; }
</style>
