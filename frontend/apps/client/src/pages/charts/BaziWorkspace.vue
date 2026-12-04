<script setup lang="ts">
import { computed, nextTick, onMounted, ref, shallowRef, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import SelectField from '../../components/SelectField.vue'
import AppSwitch from '../../components/AppSwitch.vue'
import NavLink from '../../components/NavLink.vue'
import { apiMessage, live, requestId } from '../../shared/api'
import { back, destination, go, toast } from '../../shared/navigation'
import { useReducedMotion } from '../../shared/reducedMotion'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import ProfileRequired from '../../features/account/ProfileRequired.vue'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import { birthInput } from '../../features/account/birth'
import { defaultProfile, profileExamples, savedProfiles } from '../../features/account/state'
import { createReading, performReading, updateReading, type Reading } from '../../features/divination/records'
import { baziProfileLongitude, parseLongitude } from '../../features/charts/astro'
import { baziBoundaryChoices, baziGender, calculateBazi, type BaziInput, type BaziReading } from '../../features/charts/bazi'
import BaziBoard from '../../features/charts/BaziBoard.vue'
import ColumnPicker from '../../components/ColumnPicker.vue'

const props = defineProps<{ profileId?: string; initialSample?: boolean; lateZiDefault: boolean; splitZiDefault: boolean; solarDefault: boolean }>()
const profileOverride = ref('')
const sample = ref(false)
const selected = computed(() => {
  if (sample.value) return profileExamples[0]
  const id = profileOverride.value || props.profileId
  return id ? savedProfiles.value.find(item => item.id === id) : defaultProfile.value
})
const temporaryGender = ref('')
const boundary = ref(props.lateZiDefault ? 'late' : props.splitZiDefault ? 'split' : 'midnight')
const boundaryLabel = computed(() => baziBoundaryChoices.find((item) => item.value === boundary.value)?.label || '')
const solarTime = ref(props.solarDefault)
const manualLongitude = ref('')
const savedLongitude = computed(() => baziProfileLongitude(selected.value))
const needsLongitude = computed(() => solarTime.value && Boolean(selected.value) && savedLongitude.value === undefined)
const showSettings = ref(false)
const pending = ref(false)
const saving = ref(false)
const error = ref('')
const result = shallowRef<{ key: string; reading: BaziReading; snapshot: string; record?: Reading }>()
let lastRequest: { key: string; fingerprint: string } | undefined

const input = computed<BaziInput | undefined>(() => {
  const profile = selected.value
  if (!profile) return
  const lunar = profile.lunarBirth
  const timezone = birthInput(profile.date, profile.time, profile.timezone).timezone
  return {
    calendar: lunar ? 'lunar' : 'solar',
    date: lunar?.date || profile.date,
    leapMonth: Boolean(lunar?.leap),
    time: profile.approximateTime ? '' : profile.time,
    timeUnknown: !profile.time || Boolean(profile.approximateTime),
    timezone,
    occurrence: profile.occurrence,
    gender: baziGender(profile.gender) || baziGender(temporaryGender.value),
    lateZi: boundary.value === 'late',
    splitZi: boundary.value === 'split',
    longitude: solarTime.value ? savedLongitude.value ?? parseLongitude(manualLongitude.value) : undefined,
  }
})
const fingerprint = computed(() => JSON.stringify([selected.value?.id, selected.value?.city, input.value]))
const currentResult = computed(() => result.value?.key === fingerprint.value ? result.value : undefined)
const missingLongitude = computed(() => Boolean(input.value && solarTime.value && input.value.longitude === undefined))
const busy = computed(() => pending.value || saving.value)
const reducedMotion = useReducedMotion()

watch(fingerprint, () => { error.value = '' })
watch(() => selected.value?.id, () => { manualLongitude.value = ''; temporaryGender.value = '' }, { flush: 'sync' })
watch(needsLongitude, (needed) => { if (needed) showSettings.value = true }, { immediate: true })

function returnToBazi() {
  return back(destination('explore', 'collection', { id: 'bazi' }))
}

function editProfile(id?: string) {
  void openChartProfileEditor(destination('charts', 'bazi', { id }), 'first', (saved) => { profileOverride.value = saved }, id)
}

function showSample() {
  sample.value = true
  solarTime.value = false
  void calculate()
}
onMounted(() => { if (props.initialSample) showSample() })

async function scrollToResult() {
  await nextTick()
  uni.pageScrollTo({ selector: '#bazi-result', duration: reducedMotion.value ? 0 : 280 })
}

async function calculate() {
  const profile = selected.value
  const birth = input.value
  if (!profile || !birth || busy.value || missingLongitude.value) return
  if (currentResult.value) return scrollToResult()

  const key = fingerprint.value
  const city = profile.city.trim()
  const snapshot = [
    (birth.calendar === 'lunar' ? (birth.leapMonth ? '农历闰月 ' : '农历 ') : '') + birth.date,
    profile.approximateTime ? '约 ' + profile.approximateTime + '（按日期）' : birth.time || '时辰不详', city, birth.timezone,
  ].filter(Boolean).join(' · ')
  pending.value = true
  error.value = ''
  try {
    if (live) {
      if (lastRequest?.fingerprint !== key) lastRequest = { key: requestId(), fingerprint: key }
      const record = await performReading('bazi', {
        profile_id: profile.id,
        late_zi: birth.lateZi,
        split_zi: birth.splitZi,
        minute_precision: birth.time.length === 5,
        longitude: birth.longitude,
        city: city || undefined,
        gender: birth.gender,
      }, lastRequest.key)
      if (key !== fingerprint.value) return
      if (!record.bazi) { error.value = '服务未返回命盘，请稍后重试。'; return }
      result.value = { key, reading: record.bazi, record, snapshot }
    } else {
      const chart = calculateBazi(birth)
      if (!chart.ok) { error.value = chart.error; return }
      result.value = { key, reading: { ...chart.reading, birthCity: city || undefined }, snapshot }
    }
    await scrollToResult()
  } catch (cause) {
    if (key === fingerprint.value) error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}

async function saveChart() {
  const current = currentResult.value
  if (!current || busy.value || sample.value) return
  saving.value = true
  try {
    const record = current.record || createReading({
      kind: 'bazi', title: '八字命盘', topic: current.snapshot,
      summary: current.reading.pillars.map((item) => item.text).join(' · '),
      sections: [{ title: '出生资料快照', content: current.snapshot }],
      bazi: current.reading, source: destination('charts', 'bazi'),
    }, true)
    if (!record || (current.record && !await updateReading(record.id, { saved: true }))) {
      toast('命盘暂时无法保存，请重试。')
      return
    }
    result.value = { ...current, record: { ...record, saved: true } }
    toast('命盘已保存')
  } catch (cause) {
    toast(apiMessage(cause))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <view class="bazi-page content-width" :class="{ 'reduce-motion': reducedMotion }">
    <view class="bazi-hero">
      <view class="bazi-intro">
        <button class="bazi-back" role="button" tabindex="0" @tap="returnToBazi"
          @keydown.enter.prevent="returnToBazi" @keydown.space.prevent="returnToBazi"><text aria-hidden="true">‹</text> 返回</button>
        <AppIcon class="bazi-emblem" name="bazi" />
        <text class="bazi-title" role="heading" aria-level="1">八字命盘</text>
        <text class="bazi-lead">查四柱、识日主，查看命盘中的五行与藏干。</text>
      </view>

      <view class="bazi-panel chart-control">
        <view class="control-links">
          <NavLink v-if="selected" class="text-button" :to="destination('account', 'profiles')">档案管理</NavLink>
          <NavLink class="text-button" :to="destination('account', 'records', { kind: 'bazi' })">排盘记录</NavLink>
        </view>
        <ProfileRequired v-if="!selected" :add="editProfile" :sample="showSample" />

        <template v-else>
          <view v-if="sample" class="actions"><text>命盘示例</text><button class="btn" @tap="sample = false">用自己的档案排盘</button></view>
          <BirthProfilePicker v-else :items="savedProfiles"
            :model-value="selected.id" :disabled="busy" @update:model-value="profileOverride = $event" />

          <view class="control-actions">
            <button class="bazi-submit" :disabled="busy || missingLongitude"
              @tap="calculate" @keydown.enter.prevent="calculate" @keydown.space.prevent="calculate">
              {{ pending ? '正在排盘…' : currentResult ? '查看命盘' : '开始排盘' }}
            </button>
            <button class="settings-button" aria-label="排盘设置" :aria-expanded="showSettings"
              @tap="showSettings = !showSettings" @keydown.enter.prevent="showSettings = !showSettings">
              <AppIcon name="settings" /><text>设置</text>
            </button>
          </view>

          <view v-if="selected && !baziGender(selected.gender)" class="stack">
            <SelectField label="本次起运口径" v-model="temporaryGender" :options="[{ value: '', label: '跳过，只看可定的柱' }, { value: '男', label: '男命' }, { value: '女', label: '女命' }]" />
            <text class="muted small">仅用于 {{ selected.name }} 本盘的大运顺逆。档案性别为{{ selected.gender || '未填写' }}。</text>
          </view>
          <view v-if="showSettings" class="settings-panel">
            <view class="settings-choice">
              <text class="field-label">子时口径</text>
              <ColumnPicker label="子时口径" :value="boundary" :display="boundaryLabel"
                :options="baziBoundaryChoices" :disabled="busy" @update:model-value="boundary = $event" />
            </view>
            <view class="settings-line">
              <text>真太阳时（近似）</text>
              <AppSwitch label="使用真太阳时" :checked="solarTime" :disabled="busy" @change="solarTime = $event" />
            </view>
            <view v-if="needsLongitude" class="settings-choice">
              <text class="field-label">出生地经度</text>
              <input v-model="manualLongitude" class="field" aria-label="出生地经度"
                placeholder="东经为正，西经为负" maxlength="16" :disabled="busy" />
            </view>
          </view>
          <text v-if="missingLongitude" class="form-error" role="status">
            {{ manualLongitude.trim() ? '经度范围为 −180 至 180 度。' : '使用真太阳时，请在排盘设置填写经度。' }}
          </text>
          <text v-else-if="error" class="form-error" role="alert">{{ error }}</text>
          <button v-if="error && !sample" class="text-button fix-profile" @tap="editProfile(selected.id)">检查出生档案</button>
        </template>
      </view>
    </view>

    <view class="bazi-panel result-panel" :aria-busy="pending">
      <view id="bazi-result" class="page-scroll-anchor" aria-hidden="true" />
      <view class="result-heading">
        <view class="result-emblem"><AppIcon name="chart" /></view>
        <text class="panel-title" role="heading" aria-level="2">四柱与五行</text>
        <text v-if="currentResult && selected" class="result-name">{{ selected.name }}</text>
        <button v-if="currentResult && selected && !sample" class="text-button result-edit" @tap="editProfile(selected.id)">编辑档案</button>
      </view>
      <view v-if="currentResult" :key="currentResult.key" class="result-content">
        <BaziBoard :reading="currentResult.reading" compact />
        <view v-if="!sample" class="result-actions">
          <button v-if="!currentResult.record?.saved" class="btn primary" :disabled="busy" @tap="saveChart">
            {{ saving ? '正在保存…' : '保存命盘' }}
          </button>
          <NavLink v-else class="btn primary" :to="destination('account', 'result', { id: currentResult.record.id })">查看已保存命盘</NavLink>
          <NavLink v-if="currentResult.record" class="text-button"
            :to="destination('charts', 'cycles', { source: currentResult.record.id })">查看流盘</NavLink>
          <NavLink v-if="currentResult.record" class="text-button"
            :to="destination('ai', 'preview', { id: 'bazi', source: currentResult.record.id })">查看八字报告</NavLink>
        </view>
      </view>
      <view v-else class="empty-board" :class="{ casting: pending }">
        <view class="empty-pillars" aria-hidden="true">
          <view v-for="label in ['年柱', '月柱', '日柱', '时柱']" :key="label" class="empty-pillar">
            <text class="empty-label">{{ label }}</text>
            <text class="empty-stem">—</text>
          </view>
        </view>
        <text class="empty-status" role="status">{{ pending ? '正在推算四柱…' : selected ? '开始排盘后，四柱将在这里展开。' : '添加档案后即可排盘。' }}</text>
      </view>
    </view>
  </view>
</template>

<style scoped>
.bazi-page {
  --bazi-gold: #f0ce90;
  --bazi-muted: #dbcee2;
  max-width: 1180px;
  padding-block: 12px 30px;
}
.bazi-back, .text-button {
  margin: 0;
  padding: 0;
  border: 0;
  color: var(--bazi-gold);
  background: transparent;
  font-size: 13px;
  text-shadow: 0 2px 5px #110918;
}
.bazi-back { display: inline-flex; align-items: center; justify-self: start; gap: 4px; min-width: 44px; min-height: 44px; }
.text-button { display: inline-flex; align-items: center; min-height: 36px; }
.bazi-hero {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) minmax(315px, .85fr);
  align-items: center;
  min-height: clamp(285px, 36vh, 395px);
  padding: 15px 0 32px;
  gap: clamp(22px, 5vw, 85px);
}
.bazi-intro { display: grid; justify-items: start; min-width: 0; gap: 8px; padding-bottom: 8px; }
.bazi-emblem { width: 49px; height: 49px; filter: drop-shadow(0 4px 10px #e6ab665e); }
.bazi-title {
  color: #fff0d7;
  font: 700 clamp(45px, 6vw, 83px)/1.16 var(--serif);
  letter-spacing: .095em;
  text-shadow: 0 1px #af7959bc, 0 3px 1px #190c1b,
    0 0 3px #000, 0 0 9px #000, 0 0 19px #000, 0 0 33px #000, 0 0 48px #000e;
}
.bazi-lead {
  max-width: 24em;
  margin-top: 7px;
  color: #f0def0;
  font: 450 clamp(15px, 1.38vw, 19px)/1.58 var(--serif);
  letter-spacing: .03em;
  text-shadow: 0 1px #180a1c, 0 0 5px #000, 0 0 12px #000, 0 0 24px #000d;
}
.bazi-panel {
  position: relative;
  min-width: 0;
  border: 1px solid #c5a37676;
  border-radius: 14px;
  background: radial-gradient(100% 125% at 94% 0%, #744d6c61, transparent 68%),
    linear-gradient(156deg, #2c1b3ab8, #150e22a3);
  box-shadow: inset 0 1px 0 #f2d9b94c, inset 0 -9px 25px #180e296b, 0 10px 32px #09051267;
}
.bazi-panel::before {
  content: '';
  position: absolute;
  inset: 4px;
  border: 1px solid #e7b98925;
  border-radius: 10px;
  pointer-events: none;
}
.bazi-panel::after {
  content: '';
  position: absolute;
  top: 0;
  left: 12%;
  right: 12%;
  height: 1px;
  background: linear-gradient(90deg, transparent, #edca7cb0, transparent);
  pointer-events: none;
}
.chart-control { display: grid; gap: 13px; padding: clamp(15px, 2vw, 24px); }
.control-links { display: flex; justify-content: flex-end; flex-wrap: wrap; gap: 2px 15px; margin-top: -7px; }
.control-actions { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 10px; }
.bazi-submit, .settings-button {
  display: flex;
  min-width: 0;
  min-height: 48px;
  align-items: center;
  justify-content: center;
  gap: 8px;
  margin: 0;
  border-radius: 8px;
}
.bazi-submit {
  border: 1px solid #ffdf9ccf;
  color: #24162a;
  background: radial-gradient(100% 125% at 24% 0%, #fff0bc9c, transparent 72%),
    linear-gradient(114deg, #c59650, #f1ce85 49%, #c08c48);
  box-shadow: inset 0 1px #fff3cc, inset 0 -2px #a06c389c, 0 4px 13px #100b1cb5;
  font: 700 18px/1.4 var(--serif);
}
.bazi-submit:active:not([disabled]) { transform: translateY(1px); }
.bazi-submit[disabled] { opacity: .63; }
.settings-button { padding: 0 11px; border: 1px solid #b99a7170; color: var(--bazi-gold); background: #20152db3; font-size: 13px; }
.settings-button .app-icon { width: 17px; height: 17px; }
.settings-panel { display: grid; gap: 12px; padding: 12px; border-radius: 8px; background: #160e2296; }
.settings-choice { display: grid; min-width: 0; gap: 4px; }
.settings-choice .field-label { margin: 0; }
.settings-line { display: flex; align-items: center; justify-content: space-between; gap: 10px; font-size: 13px; }
.form-error { color: #ffd5ce; font-size: 13px; }
.fix-profile { justify-self: start; margin-top: -8px; }
.result-panel { padding: clamp(15px, 2.8vw, 34px); }
.result-heading { display: flex; align-items: center; gap: 11px; min-width: 0; margin-bottom: 18px; }
.result-emblem {
  display: grid;
  place-items: center;
  width: 39px;
  height: 39px;
  flex: 0 0 auto;
  border: 1px solid #c7a27f67;
  background: radial-gradient(circle at 35% 20%, #74526796, #2f1c3896);
  border-radius: 50%;
  box-shadow: inset 0 1px #eec58c26, 0 3px 8px #14091b;
}
.result-emblem .app-icon { width: 25px; height: 25px; }
.panel-title { color: #fce6c6; font: 650 clamp(22px, 2.7vw, 29px)/1.3 var(--serif); text-shadow: 0 2px 8px #0f0718; }
.result-name { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--bazi-muted); font-size: 13px; }
.result-edit { margin-left: auto; }
.panel-title, .result-edit { flex-shrink: 0; }
.empty-board, .result-content { display: grid; gap: 16px; }
.empty-pillars { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: clamp(6px, 1.3vw, 13px); }
.empty-pillar {
  display: grid;
  justify-items: center;
  align-content: center;
  min-height: clamp(76px, 11vw, 126px);
  gap: 7px;
  padding: 7px 3px;
  border: 1px solid #d2abc346;
  border-radius: 9px;
  background: radial-gradient(ellipse at 40% 0%, #8b607b4a, transparent 65%),
    linear-gradient(145deg, #48314c64, #1a112d78);
  box-shadow: inset 0 1px #e8c89a1f, 0 3px 7px #0c061842;
}
.empty-label { font: 600 clamp(13px, 2.25vw, 18px)/1.2 var(--serif); color: var(--bazi-muted); }
.empty-stem { color: #e1c38c; font: 600 25px/1 var(--serif); }
.empty-status { text-align: center; color: var(--bazi-muted); font-size: 13px; }
.casting .empty-stem { animation: casting 900ms ease-in-out infinite alternate; }
.result-content { animation: reveal 260ms ease-out both; }
.result-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 14px; }
.reduce-motion .result-content, .reduce-motion .empty-stem { animation: none; }
@keyframes reveal { from { opacity: .46; } to { opacity: 1; } }
@keyframes casting { from { opacity: .38; } to { opacity: 1; } }
@media (max-width: 767px) {
  .bazi-page { padding-block: 7px 22px; }
  .bazi-hero { grid-template-columns: minmax(0, 1fr); min-height: 0; padding: 8px 0 17px; gap: 18px; }
  .bazi-intro { gap: 6px; padding-bottom: 0; }
  .bazi-emblem { width: 37px; height: 37px; }
  .bazi-lead { margin-top: 5px; }
  .chart-control { padding: 13px; }
  .result-heading { margin-bottom: 13px; gap: 9px; }
  .result-emblem { width: 33px; height: 33px; }
  .result-emblem .app-icon { width: 21px; height: 21px; }
}
@media (prefers-reduced-motion: reduce) {
  .result-content, .empty-stem { animation: none; }
}
</style>
