<script setup lang="ts">
import MansionDetail from '../charts/MansionDetail.vue'
import { mansionForDate } from '../charts/mansions'
import { computed, ref, watch } from 'vue'
import DateField from '../../components/DateField.vue'
import SelectField from '../../components/SelectField.vue'
import { ApiError, api, apiMessage, live } from '../../shared/api'
import { dateKey, offsetDate, parseDate } from '../../shared/storage'
import { BEIJING_TIME_ZONE, birthInput, clockOccurrences } from '../account/birth'
import { birthdaySign, signById } from './zodiac'

const props = defineProps<{ initialOpen?: boolean; initialDate?: string; openRequest?: number }>()
const emit = defineEmits<{ inspect: [id: string] }>()
const initialDate = props.initialDate || ''
const birth = ref(/^\d{4}-\d{2}-\d{2}$/.test(initialDate) && dateKey(parseDate(initialDate)) === initialDate ? initialDate : '')
const open = ref(!!props.initialOpen || !!birth.value)
const mansion = computed(() => mansionForDate(birth.value)?.mansion)
const mansionOpen = ref(false)
const time = ref('')
const second = ref('')
const timezone = ref(BEIJING_TIME_ZONE)
const occurrence = ref('')
const repeated = ref(false)
const pending = ref(false)
const error = ref('')
interface SunSign {
  signs: string[]
  longitude_start: number
  longitude_end: number
  start: string
  end: string
  time_precision: 'day' | 'minute' | 'second'
  timezone: string
  ephemeris_version: string
}
const result = ref<SunSign>()
let generation = 0
const candidates = computed(() => birth.value ? [...new Set([-2, 0, 2].map(delta => birthdaySign(offsetDate(birth.value, delta)).id))] : [])
const degrees = (n: number) => (Math.floor(n * 1000000) / 1000000).toFixed(6) + '°'
const clock = (value: string) => value.replace('T', ' ')

watch(() => props.openRequest, () => { open.value = true })

watch([birth, time, second, timezone, occurrence], () => {
  generation++
  result.value = undefined
  error.value = ''
  pending.value = false
}, { flush: 'sync' })
watch([birth, time, timezone], () => { repeated.value = false; occurrence.value = '' })

async function lookup() {
  if (!birth.value || pending.value || !live) return
  const request = ++generation
  const zone = timezone.value.trim()
  if (!zone) { error.value = '请输入出生地的 IANA 时区。'; return }
  pending.value = true
  error.value = ''
  try {
    const clockTime = time.value && second.value ? time.value + ':' + second.value : time.value
    const data = await api<SunSign>('/zodiac/sun', {
      method: 'POST', body: {
        birth: birthInput(birth.value, clockTime, zone, 'solar', false, occurrence.value),
        time_precision: time.value && second.value ? 'second' : 'minute',
      },
    })
    if (request === generation) result.value = data
  } catch (cause) {
    if (request !== generation) return
    repeated.value = cause instanceof ApiError && cause.code === 'repeated_birth_time'
    error.value = apiMessage(cause)
  } finally {
    if (request === generation) pending.value = false
  }
}
</script>

<template>
  <view class="stack">
    <button class="btn birth-toggle" :aria-expanded="open" @tap="open = !open">{{ open ? '收起生日查询' : '按生日查找' }}</button>
    <view v-if="open" class="birth-fields stack">
      <text class="muted small">常用日期区间可快速查找。临界生日可填出生地时区、时间，按出生时的太阳黄经核对。</text>
      <view class="cols-2">
        <DateField v-model="birth" label="公历生日" start="1901-01-01" />
        <DateField v-model="time" label="出生时间（可选）" mode="time" />
      </view>
      <view v-if="live" class="cols-2">
        <view>
          <text class="field-label">出生地时区</text>
          <input v-model="timezone" class="field" aria-label="出生地时区" maxlength="64" placeholder="例如 Asia/Shanghai" />
        </view>
        <SelectField v-if="time" v-model="second" label="秒（可选）"
          :options="[{ value: '', label: '未填写' }, ...Array.from({ length: 60 }, (_, index) => ({ value: String(index).padStart(2, '0'), label: index + ' 秒' }))]" />
      </view>
      <SelectField v-if="repeated" v-model="occurrence" label="重复的出生时间" :options="clockOccurrences" />
      <view v-if="birth && !result" class="stack">
        <text class="muted small">{{ candidates.length > 1 ? '常用日期区间临界附近，可先看相邻星座。' : '按常用日期区间定位。' }}</text>
        <view class="chips">
          <button v-for="id in candidates" :key="id" class="chip" @tap="emit('inspect', id)">{{ signById(id).name }}</button>
        </view>
      </view>
      <view class="actions">
        <button v-if="live" class="btn primary" :disabled="!birth || pending" @tap="lookup">{{ pending ? '正在核对…' : '核对太阳黄经' }}</button>
        <button v-if="time" class="link" @tap="time = ''; second = ''">清除出生时间</button>
      </view>
      <text v-if="error" class="notice error" role="alert">{{ error }}</text>
      <view v-if="result" class="stack" aria-live="polite">
        <text class="panel-head">{{ result.signs.length > 1 ? '所选时段跨越两个星座' : '太阳位于' + signById(result.signs[0]).name }}</text>
        <text class="muted small">{{ result.time_precision === 'day' ? '按当地全天核对' : result.time_precision === 'minute' ? '按整分钟核对' : '按所填时刻核对' }} · {{ result.timezone }}</text>
        <text>回归黄道太阳黄经 · {{ degrees(result.longitude_start) }}{{ result.start !== result.end ? ' → ' + degrees(result.longitude_end) : '' }}</text>
        <text class="muted small">{{ clock(result.start) }}{{ result.start !== result.end ? ' 至 ' + clock(result.end) : '' }} · {{ result.ephemeris_version }}</text>
        <view class="chips">
          <button v-for="id in result.signs" :key="id" class="chip" @tap="emit('inspect', id)">{{ signById(id).name }}</button>
        </view>
      </view>
      <button v-if="mansion" class="btn birthday-mansion" aria-haspopup="dialog" role="button" tabindex="0"
        @tap="mansionOpen = true" @keydown.enter.prevent="mansionOpen = true" @keydown.space.prevent="mansionOpen = true">查看这天的本命星宿</button>
      <MansionDetail v-if="mansionOpen && mansion" :mansion="mansion" @close="mansionOpen = false" />
    </view>
  </view>
</template>
<style scoped>
.birth-toggle { justify-self: start; }
.birth-fields { padding-top: 12px; border-top: 1px solid #b28d5159; }
</style>
