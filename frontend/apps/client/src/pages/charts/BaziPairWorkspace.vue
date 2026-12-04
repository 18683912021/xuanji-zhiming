<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import AppSwitch from '../../components/AppSwitch.vue'
import NavLink from '../../components/NavLink.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import ProfileRequired from '../../features/account/ProfileRequired.vue'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import { defaultProfile, profileExamples, savedProfiles, type BirthProfile } from '../../features/account/state'
import { birthInput } from '../../features/account/birth'
import { createReading, performReading, updateReading, type Reading } from '../../features/divination/records'
import { apiMessage, live, requestId } from '../../shared/api'
import { destination, go } from '../../shared/navigation'
import { baziProfileLongitude } from '../../features/charts/astro'
import { baziBoundaryChoices, calculateBazi } from '../../features/charts/bazi'
import { compareBazi, type BaziPair } from '../../features/charts/baziPair'
import BaziPairBoard from '../../features/charts/BaziPairBoard.vue'
import ColumnPicker from '../../components/ColumnPicker.vue'

const props = defineProps<{ profileId?: string; secondId?: string; lateZi: boolean; splitZi?: boolean; solar: boolean }>()
const manualFirst = ref('')
const manualSecond = ref('')
const first = computed(() => savedProfiles.value.find((item) => item.id === (manualFirst.value || props.profileId))
  || defaultProfile.value)
const secondOptions = computed(() => savedProfiles.value.filter((item) => item.id !== first.value?.id))
const second = computed(() => secondOptions.value.find((item) => item.id === (manualSecond.value || props.secondId))
  || secondOptions.value[0])
const boundary = ref(props.lateZi ? 'late' : props.splitZi ? 'split' : 'midnight')
const choices = baziBoundaryChoices
const trueSolar = ref(props.solar)
const longitudeA = ref('')
const longitudeB = ref('')
const pending = ref(false)
const saving = ref(false)
const error = ref('')
function addProfile() {
  const slot = first.value ? 'second' : 'first'
  void openChartProfileEditor(destination('charts', 'match-bazi', { id: first.value?.id, second: second.value?.id }), slot, (id) => {
    if (slot === 'second') manualSecond.value = id
    else manualFirst.value = id
  })
}
const result = shallowRef<{ pair: BaziPair; key: string; sample: boolean; record?: Reading }>()
let request: { fingerprint: string; key: string } | undefined

const estimateA = computed(() => baziProfileLongitude(first.value))
const estimateB = computed(() => baziProfileLongitude(second.value))
const key = computed(() => JSON.stringify([first.value, second.value, boundary.value, trueSolar.value, longitudeA.value, longitudeB.value]))
const stale = computed(() => result.value && !result.value.sample && result.value.key !== key.value)

function localPair(left: BirthProfile, right: BirthProfile, longitudes: [number | undefined, number | undefined]) {
  const sides = [left, right].map((profile, index) => {
    const lunar = profile.lunarBirth
    const value = calculateBazi({
      calendar: lunar ? 'lunar' : 'solar', leapMonth: Boolean(lunar?.leap), date: lunar?.date || profile.date,
      time: profile.approximateTime ? '' : profile.time, timeUnknown: !profile.time || Boolean(profile.approximateTime),
      timezone: birthInput(profile.date, profile.time, profile.timezone).timezone, occurrence: profile.occurrence,
      longitude: longitudes[index], lateZi: boundary.value === 'late', splitZi: boundary.value === 'split',
    })
    if (!value.ok) throw new Error(profile.name + ' · ' + value.error)
    return { name: profile.name, chart: { ...value.reading, birthCity: profile.city } }
  })
  return compareBazi(sides[0]!, sides[1]!)
}

async function run(sample = false) {
  if (pending.value) return
  error.value = ''
  const left = sample ? profileExamples[0] : first.value
  const right = sample ? profileExamples[1] : second.value
  if (!left || !right || left.id === right.id) { error.value = '请选择两份不同的出生档案。'; return }

  const longitudes: [number | undefined, number | undefined] = [undefined, undefined]
  if (trueSolar.value) {
    longitudes[0] = (!sample && longitudeA.value.trim()) ? Number(longitudeA.value) : baziProfileLongitude(left)
    longitudes[1] = (!sample && longitudeB.value.trim()) ? Number(longitudeB.value) : baziProfileLongitude(right)
    if (longitudes.some((value) => value === undefined || !Number.isFinite(value) || Math.abs(value) > 180)) {
      error.value = '真太阳时需要双方出生地经度，范围为 −180 至 180 度。'
      return
    }
  }

  const fingerprint = key.value
  pending.value = true
  try {
    if (live && !sample) {
      if (request?.fingerprint !== fingerprint) request = { fingerprint, key: requestId() }
      const record = await performReading('match-bazi', {
        first_id: left.id, second_id: right.id, boundary: boundary.value,
        first_longitude: longitudes[0], second_longitude: longitudes[1],
      }, request.key)
      if (record.baziPair) result.value = { pair: record.baziPair, record, key: fingerprint, sample }
    } else result.value = { pair: localPair(left, right, longitudes), key: fingerprint, sample }
  } catch (cause) {
    error.value = !live || sample
      ? (cause instanceof Error ? cause.message : '请核对双方出生资料。')
      : apiMessage(cause)
  } finally {
    pending.value = false
  }
}

async function save() {
  const current = result.value
  if (!current || current.sample || stale.value || saving.value) return
  saving.value = true
  try {
    const record = current.record || createReading({
      kind: 'match-bazi', title: '八字合盘',
      summary: current.pair.first.name + ' × ' + current.pair.second.name,
      topic: '', sections: [], baziPair: current.pair, source: destination('charts', 'match-bazi'),
    }, true)
    if (!record || (current.record && !await updateReading(record.id, { saved: true }))) {
      error.value = '合盘暂时无法保存，请重试。'
      return
    }
    go(destination('account', 'result', { id: record.id }))
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <view class="workspace content-width bazi-pair">
    <view class="panel stack">
      <view class="pair-header">
        <text class="panel-head">双方档案</text>
        <view class="pair-header">
          <NavLink class="link" :to="destination('account', 'profiles')">档案管理</NavLink>
          <NavLink class="link" :to="destination('account', 'records', { kind: 'match-bazi' })">合盘记录</NavLink>
        </view>
      </view>
      <view v-if="first" class="stack">
        <BirthProfilePicker label="甲方档案" :items="savedProfiles" :model-value="first.id" :disabled="pending || saving"
          @update:model-value="manualFirst = $event; longitudeA = ''; longitudeB = ''" />
        <BirthProfilePicker v-if="second" label="乙方档案" :items="secondOptions" :model-value="second.id" :disabled="pending || saving"
          @update:model-value="manualSecond = $event; longitudeB = ''" />
      </view>
      <ProfileRequired v-if="!second" pair :add="addProfile" />
      <view v-if="first && second" class="stack">
        <text class="field-label">子时口径</text>
        <ColumnPicker label="子时口径" :display="choices.find((item) => item.value === boundary)?.label || ''"
          :options="choices" :value="boundary" @update:model-value="boundary = $event" />
      </view>
      <view class="pair-header"><text>真太阳时（近似）</text><AppSwitch label="使用真太阳时" :checked="trueSolar" @change="trueSolar = $event" /></view>
      <view v-if="trueSolar && first && second" class="cols-2">
        <view><text class="field-label">甲方经度</text><input v-model="longitudeA" class="field" :placeholder="estimateA === undefined ? '东正西负' : String(estimateA)" /></view>
        <view><text class="field-label">乙方经度</text><input v-model="longitudeB" class="field" :placeholder="estimateB === undefined ? '东正西负' : String(estimateB)" /></view>
      </view>
      <text v-if="error" class="error" role="alert">{{ error }}</text>
      <view class="actions">
        <button v-if="first && second" class="btn primary" :disabled="pending" @tap="run()">查看合盘</button>
        <button class="btn" :disabled="pending" @tap="run(true)">查看示例</button>
      </view>
    </view>
    <view v-if="result" class="panel stack">
      <text class="panel-head">{{ result.sample ? '合盘示例' : '八字合盘' }}</text>
      <text v-if="stale" class="notice">档案或口径已修改，当前展示上一次合盘。</text>
      <BaziPairBoard :key="result.key + String(result.sample)" :pair="result.pair" />
      <view v-if="!result.sample && !stale" class="actions">
        <button class="btn primary" :disabled="saving" @tap="save">保存合盘</button>
        <NavLink v-if="result.record" class="btn"
          :to="destination('ai', 'preview', { id: 'match-bazi', source: result.record.id })">生成合盘报告</NavLink>
      </view>
    </view>
  </view>
</template>

<style scoped>
.bazi-pair .panel { background: var(--translucent-card); }
.pair-header { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px 12px; }
</style>
