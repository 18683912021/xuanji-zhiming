<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { onLoad, onPageScroll } from '@dcloudio/uni-app'
import { Solar } from 'lunar-typescript'
import AppShell from '../../components/AppShell.vue'
import AppSwitch from '../../components/AppSwitch.vue'
import NavLink from '../../components/NavLink.vue'
import DateField from '../../components/DateField.vue'
import SelectField from '../../components/SelectField.vue'
import DataTable from '../../components/DataTable.vue'
import SectionHeading from '../../components/SectionHeading.vue'
import ChartWheel from '../../features/charts/ChartWheel.vue'
import { apiMessage, live, requestId, restoreIdentity } from '../../shared/api'
import { birthInput } from '../../features/account/birth'
import { astroDisplay, baziProfileLongitude, birthCities, parseLongitude } from '../../features/charts/astro'
import { refreshBirthProfiles, savedProfiles, type BirthProfile } from '../../features/account/state'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import ProfileRequired from '../../features/account/ProfileRequired.vue'
import { birthdaySign, compatibility } from '../../features/catalog/zodiac'
import { collectionDestination } from '../../features/catalog/tools'
import { baziBoundaryChoices, baziGender, baziStemRelation, calculateBazi, pillarKeys } from '../../features/charts/bazi'
import BaziBackdrop from '../../features/charts/BaziBackdrop.vue'
import BaziStudyWorkspace from '../../features/charts/BaziStudyWorkspace.vue'
import BaziPicker from '../../features/charts/BaziPicker.vue'
import {
  astroTypes,
  astrologyKnowledge,
  baseSettings,
  chartFixture,
  cycleTypes,
  fixtureSeed,
  mansions,
  synastryTypes,
  ziweiFixture,
} from '../../features/charts/fixtures'
import { createReading, fetchReading, performReading, readings, removeReading, type Reading, type ReadingSection } from '../../features/divination/records'
import { confirmAction, destination, go, toast, type Query } from '../../shared/navigation'
import { dateKey, localStore, offsetDate, parseDate } from '../../shared/storage'

const titles: Record<string, string> = {
  bazi: '八字命盘',
  cycles: '八字流盘',
  ziwei: '紫微斗数',
  mansion: '二十八星宿',
  'match-bazi': '八字合盘',
  astro: '西洋星盘',
  'match-astro': '西洋合盘',
  match: '缘分合盘',
  history: '缘分合盘历史',
  knowledge: '星盘知识',
  settings: '排盘设置',
}
const query = ref<Query>({})
const view = computed(() => (query.value.view && Object.prototype.hasOwnProperty.call(titles, query.value.view) ? query.value.view : 'bazi'))
const routeLoaded = ref(false)
let pageScroll = 0
const currentScroll = () => pageScroll
onPageScroll(({scrollTop}) => { pageScroll = scrollTop })
const studyRoute = computed(() => ['bazi','match-bazi'].includes(view.value) || (view.value==='cycles' && !query.value.source))
const settings = localStore('chart-settings', { ...baseSettings })
const edits = ref({ ...settings.state.value })
const baziSettings = computed(() => view.value === 'settings' && query.value.scope === 'bazi')
const chartCollection = computed(() => studyRoute.value ? destination('explore') : collectionDestination(
  ['bazi', 'cycles', 'match-bazi'].includes(view.value) || baziSettings.value ? 'bazi'
    : ['ziwei', 'mansion'].includes(view.value) ? 'eastern' : 'astrology',
))
const settingsBoundary = computed(() => edits.value.lateZi ? 'late' : edits.value.splitZi ? 'split' : 'midnight')
const firstOverride = ref('')
const secondOverride = ref('')
const firstProfile = computed(() => savedProfiles.value.find((item) => item.id === firstOverride.value) || savedProfiles.value[0])
const otherProfiles = computed(() => savedProfiles.value.filter((item) => item.id !== firstProfile.value?.id))
const secondProfile = computed(() => otherProfiles.value.find((item) => item.id === secondOverride.value) || otherProfiles.value[0])
const first = computed({
  get: () => firstProfile.value?.id || '',
  set: (id: string) => { firstOverride.value = id },
})
const second = computed({
  get: () => secondProfile.value?.id || '',
  set: (id: string) => { secondOverride.value = id },
})
const isPair = computed(() => ['match', 'match-astro'].includes(view.value))
const astro = computed(() => ['astro', 'match-astro'].includes(view.value))
const chartType = ref(astroTypes[0]!)
const timePoint = ref(dateKey())
const schedule = ref('流年')
const known = ref('')
const compared = ref(false)
const dual = ref(false)
const error = ref('')
const pending = ref(false)
const onlineNatal = ref<Reading>()
const realNatal = computed(() => live && view.value === 'astro' && chartType.value === '本命盘')
const longitude = ref('')
const latitude = ref('')
const cycleLongitude = ref('')
const cycleNeedsLongitude = computed(() => view.value === 'cycles' && !query.value.source
  && settings.state.value.solar && Boolean(firstProfile.value) && baziProfileLongitude(firstProfile.value) === undefined)
watch(() => firstProfile.value?.id, () => { cycleLongitude.value = '' }, { flush: 'sync' })
let previous: { data: string; key: string } | undefined

async function runNatal(payload: object) {
  if (pending.value) return
  const data = JSON.stringify(payload)
  if (previous?.data !== data) previous = { data, key: requestId() }
  pending.value = true
  error.value = ''
  try {
    return await performReading('astro', payload, previous.key)
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}
const place = ref('')
const mansionType = ref('值日')
const needsFirst = computed(() => !(view.value === 'cycles' && query.value.source) && !(view.value === 'mansion' && mansionType.value === '值日'))
const needsSecond = computed(() => isPair.value || (view.value === 'mansion' && mansionType.value === '关系') || (astro.value && !realNatal.value && dual.value))
const stepSize = computed(() => ({ 大运: 3650, 流年: 365, 流月: 30, 流日: 1, 流时: 0 })[schedule.value] || 1)
const hour = ref(12)
const cycleClock = ref('12:00')
const cycleLoading = ref(false)
const periodNames = cycleTypes.slice(1)

onLoad(async (value) => {
  query.value = value || {}
  routeLoaded.value = true
  if (studyRoute.value) { uni.setNavigationBarTitle({ title: '八字运势' }); return }
  if (view.value === 'cycles' && query.value.date && /^\d{4}-\d{2}-\d{2}$/.test(query.value.date)
    && dateKey(parseDate(query.value.date)) === query.value.date) timePoint.value = query.value.date
  if (view.value === 'cycles' && query.value.period && cycleTypes.includes(query.value.period))
    schedule.value = query.value.period
  if (live && (query.value.id || ['bazi', 'match-bazi', 'cycles', 'astro', 'match', 'match-astro', 'ziwei', 'mansion'].includes(view.value))) {
    await restoreIdentity()
    await refreshBirthProfiles().catch(() => undefined)
  }
  if (query.value.id) first.value = query.value.id
  if (query.value.second) second.value = query.value.second
  if (live && view.value === 'cycles' && query.value.source) {
    cycleLoading.value = true
    try {
      await restoreIdentity()
      await fetchReading(query.value.source)
    } catch (cause) {
      error.value = apiMessage(cause)
    } finally {
      cycleLoading.value = false
    }
  }
  if (view.value === 'match-astro') chartType.value = synastryTypes[0]!
  if (view.value === 'knowledge') known.value = query.value.topic || 'planet'
})

function calculateSource(item: BirthProfile) {
  const selected = settings.state.value
  const normalizedZone = birthInput(item.date, item.time, item.timezone).timezone
  const longitude = baziProfileLongitude(item) ?? parseLongitude(cycleLongitude.value)
  if (selected.solar && longitude === undefined) return
  const result = calculateBazi({
    calendar: item.lunarBirth ? 'lunar' : 'solar',
    date: item.lunarBirth?.date || item.date,
    time: item.time,
    leapMonth: Boolean(item.lunarBirth?.leap),
    timeUnknown: !item.time,
    lateZi: selected.lateZi,
    splitZi: selected.splitZi,
    timezone: normalizedZone,
    occurrence: item.occurrence,
    gender: baziGender(item.gender),
    longitude: selected.solar ? longitude : undefined,
  })
  return result.ok ? result.reading : undefined
}
function sendReading(
  kind: string,
  title: string,
  topic: string,
  summary: string,
  sections: ReadingSection[],
) {
  const created = createReading(
    {
      kind,
      title,
      topic,
      summary,
      sections,
      source: destination('charts', view.value, { id: first.value }),
    },
    true,
  )
  if (created) go(destination('account', 'result', { id: created.id }))
}

const seed = computed(() =>
  fixtureSeed(
    [
      firstProfile.value?.date,
      firstProfile.value?.time,
      chartType.value,
      timePoint.value,
      place.value,
      settings.state.value.house,
      settings.state.value.zodiac,
    ].join('|'),
  ),
)
const natal = computed(() => realNatal.value ? onlineNatal.value?.natal : undefined)
const astroData = computed(() => natal.value
  ? astroDisplay(natal.value) : chartFixture(seed.value, settings.state.value.extras))

watch([firstProfile, realNatal], () => {
  onlineNatal.value = undefined
  if (!realNatal.value) return
  const profile = firstProfile.value
  const knownCity = profile && birthCities[profile.city.replace(/市$/, '').trim()]
  longitude.value = (profile?.longitude ?? knownCity?.[0])?.toString() || ''
  latitude.value = knownCity ? String(knownCity[1]) : ''
}, { immediate: true })

async function calculateNatal() {
  const person = firstProfile.value
  if (!person?.time) { error.value = '本命盘需要准确的出生时刻，请先补充档案。'; return }
  if (!longitude.value.trim() || !latitude.value.trim()
    || !Number.isFinite(Number(longitude.value)) || !Number.isFinite(Number(latitude.value))) {
    error.value = '请输入出生地经纬度。'
    return
  }
  const orb = Number(settings.state.value.orb)
  if (orb < 1 || orb > 10 || !Number.isFinite(orb)) {
    error.value = '请在排盘设置中把相位容许度调整为 1–10°。'
    return
  }
  const house = { 普拉西德: 'placidus', 整宫制: 'whole_sign', 等宫制: 'equal' }[settings.state.value.house] || 'placidus'
  const input = {
    birth: birthInput(person.date, person.time, person.timezone, 'solar', false, person.occurrence),
    longitude: Number(longitude.value), latitude: Number(latitude.value), house_system: house,
    zodiac: settings.state.value.zodiac === '恒星黄道' ? 'sidereal' : 'tropical',
    extras: settings.state.value.extras, orb,
  }
  const item = await runNatal(input)
  if (item && realNatal.value && first.value === person.id) onlineNatal.value = item
}
const secondData = computed(() =>
  secondProfile.value && chartFixture(fixtureSeed(secondProfile.value.date + chartType.value), settings.state.value.extras),
)
const ziwei = computed(() =>
  ziweiFixture(fixtureSeed((firstProfile.value?.date || '') + schedule.value + timePoint.value)),
)
const compatibilityData = computed(() =>
  firstProfile.value && secondProfile.value && compatibility(birthdaySign(firstProfile.value.date), birthdaySign(secondProfile.value.date)),
)
const firstBazi = computed(() => firstProfile.value && calculateSource(firstProfile.value))
const cycleOrigin = computed(() => query.value.source
  ? readings.state.value.find((item) => item.id === query.value.source)?.bazi
  : firstBazi.value)
const cycleIndex = computed(() => periodNames.indexOf(schedule.value))
const majorCycles = computed(() => cycleOrigin.value?.majorCycles)
const majorAt = computed(() => timePoint.value + ' ' + cycleClock.value + ':00')
const cycleCalculation = computed(() => {
  if (view.value !== 'cycles' || !cycleOrigin.value || cycleIndex.value < 0) return
  const origin = cycleOrigin.value
  return calculateBazi({
    calendar: 'solar', leapMonth: false, date: timePoint.value,
    time: cycleClock.value, timeUnknown: cycleIndex.value !== 3,
    timezone: origin.timezone, lateZi: origin.lateZi, splitZi: origin.splitZi, longitude: origin.longitude,
  })
})
const cycleChart = computed(() => cycleCalculation.value?.ok ? cycleCalculation.value.reading : undefined)
const selectedCycle = computed(() => cycleChart.value?.pillars[cycleIndex.value])
const cycleTenGod = computed(() => cycleOrigin.value?.dayMaster && selectedCycle.value?.sound
  ? baziStemRelation(cycleOrigin.value.dayMaster, selectedCycle.value.text)
  : undefined)
const man = computed(() =>
  Solar.fromDate(
    parseDate(mansionType.value === '值日' ? timePoint.value : firstProfile.value?.date || timePoint.value),
  ).getLunar(),
)
const mansionName = computed(() => man.value.getXiu())
const secondMansion = computed(() => secondProfile.value && Solar.fromDate(parseDate(secondProfile.value.date)).getLunar().getXiu())
const matchHistory = computed(() => readings.state.value.filter((item) => item.kind.startsWith('match')))
const useText = computed(() => settings.state.value.text)

function advance(amount: number) {
  if (view.value === 'cycles') {
    if (['大运', '流年', '流月'].includes(schedule.value)) {
      const [year, month, day] = timePoint.value.split('-').map(Number)
      const targetMonth = month! - 1 + amount * (schedule.value === '大运' ? 120 : schedule.value === '流年' ? 12 : 1)
      const lastDay = new Date(Date.UTC(year!, targetMonth + 1, 0)).getUTCDate()
      timePoint.value = new Date(Date.UTC(year!, targetMonth, Math.min(day!, lastDay))).toISOString().slice(0, 10)
    } else if (schedule.value === '流时') {
      const [currentHour, minute] = cycleClock.value.split(':').map(Number)
      const next = currentHour! + amount
      if (next < 0 || next > 23) timePoint.value = offsetDate(timePoint.value, amount)
      cycleClock.value = String((next + 24) % 24).padStart(2, '0') + ':' + String(minute).padStart(2, '0')
    } else timePoint.value = offsetDate(timePoint.value, amount)
    return
  }
  const date = view.value === 'ziwei' ? amount * stepSize.value : amount
  if (schedule.value === '流时' && view.value === 'ziwei') {
    const next = hour.value + amount
    hour.value = (next + 24) % 24
    if (next < 0 || next > 23) timePoint.value = offsetDate(timePoint.value, amount)
  } else {
    timePoint.value = offsetDate(timePoint.value, date)
  }
}
function compare() {
  if (!first.value || !second.value) return toast('请分别选择两个档案。')
  compared.value = true
}
function saveChart() {
  const left = firstProfile.value
  const right = secondProfile.value
  if (!left) return
  if (realNatal.value) {
    if (onlineNatal.value) go(destination('account', 'result', { id: onlineNatal.value.id }))
    return
  }
  if (isPair.value && (!compared.value || !right)) return
  const topic = isPair.value && right ? left.name + ' × ' + right.name : left.name
  if (astro.value) {
    return sendReading(
      view.value,
      titles[view.value]!,
      topic,
      chartType.value + ' · ' + timePoint.value,
      astroData.value.slice(0, 5).map((item) => ({
        title: item.planet,
        content: item.sign.name + ' ' + (item.degree % 30) + '° · 第' + item.house + '宫 · ' + item.aspect,
      })),
    )
  }
  if (view.value === 'ziwei')
    return sendReading(
      'ziwei',
      '紫微斗数',
      topic,
      schedule.value + ' · ' + timePoint.value,
      ziwei.value.map((item) => ({
        title: item.label,
        content: item.star + ' · ' + item.transformation + ' · ' + item.period,
      })),
    )
  const pair = compatibilityData.value
  if (!pair || !right) return
  sendReading(view.value, titles[view.value]!, topic, '互动参考 ' + pair.score + ' 分', [
    {
      title: '相处主题',
      content:
        birthdaySign(left.date).relationship +
        ' ' +
        birthdaySign(right.date).relationship,
    },
    { title: '星宿观察', content: mansionName.value + '宿 × ' + secondMansion.value + '宿' },
    { title: '口径', content: '关系指数为 Mock 示例指标。双方出生数据保留在档案页。' },
  ])
}
function saveSettings() {
  if (baziSettings.value) {
    if (settings.write({ ...settings.state.value, lateZi: edits.value.lateZi, splitZi: edits.value.splitZi, solar: edits.value.solar })) {
      toast('生辰设置已保存。')
    }
    return
  }
  const orb = Number(edits.value.orb)
  const [min, max] = live ? [1, 10] : [0, 20]
  if (!edits.value.orb.trim() || !Number.isFinite(orb) || orb < min || orb > max) {
    return toast('容许度请填 ' + min + '–' + max + '°。')
  }
  if (settings.write({ ...edits.value })) toast('排盘设置已保存。')
}

function selectBoundary(value: string) {
  edits.value.lateZi = value === 'late'
  edits.value.splitZi = value === 'split'
}

function jumpToToday() {
  timePoint.value = dateKey()
  hour.value = 12
  cycleClock.value = '12:00'
}
</script>

<template>
  <AppShell section="charts" :title="studyRoute ? undefined : baziSettings ? '八字生辰设置' : titles[view]"
    :back-to="chartCollection" detail>
    <template v-if="['bazi', 'match-bazi', 'cycles'].includes(view) || baziSettings" #backdrop><BaziBackdrop /></template>
    <template v-if="studyRoute">
      <BaziStudyWorkspace v-if="routeLoaded" :query="query" :current-scroll="currentScroll" :boundary-default="settings.state.value.lateZi ? 'late' : settings.state.value.splitZi ? 'split' : 'midnight'" :solar-default="settings.state.value.solar" />
    </template>
    <view v-else class="content-width stack">
      <view v-if="baziSettings" class="panel stack">
        <text class="field-label">默认子时口径</text>
        <BaziPicker label="默认子时口径" :display="baziBoundaryChoices.find((item) => item.value === settingsBoundary)?.label || ''"
          :options="baziBoundaryChoices" :value="settingsBoundary" @update:model-value="selectBoundary" />
        <view class="switch-row">
          <text>默认采用真太阳时（近似）</text>
          <AppSwitch label="默认采用真太阳时" :checked="edits.solar" @change="edits.solar = $event" />
        </view>
        <text class="notice">定年月柱始终按交节时刻。真太阳时用于日柱、时柱，需要出生地经度。</text>
        <view class="actions">
          <button class="btn primary" @tap="saveSettings">保存设置</button>
          <button class="btn" @tap="selectBoundary('midnight'); edits.solar = false">恢复默认</button>
        </view>
      </view>
      <template v-else-if="view === 'settings'">
        <view class="panel stack">
          <text class="panel-head">星盘显示与排盘口径</text>
          <view class="cols-2"
            ><SelectField
              v-model="edits.preset"
              label="预设"
              :options="['现代', '古典'].map((value) => ({ value, label: value }))"
            />
            <SelectField
              v-model="edits.zodiac"
              label="黄道制"
              :options="['回归黄道', '恒星黄道'].map((value) => ({ value, label: value }))"
            />
            <SelectField
              v-model="edits.house"
              label="宫位制"
              :options="['普拉西德', '整宫制', '等宫制'].map((value) => ({ value, label: value }))"
            />
            <view
              ><text class="field-label">相位容许度（°）</text
              ><input v-model="edits.orb" class="field" type="digit"
            /></view>
          </view>
          <view class="switch-row"
            ><text>显示小行星与虚点</text
            ><AppSwitch label="显示小行星与虚点" :checked="edits.extras" @change="edits.extras = $event"
          /></view>
          <view class="switch-row"
            ><text>显示相位文字</text
            ><AppSwitch label="显示相位文字" :checked="edits.text" @change="edits.text = $event"
          /></view>
          <view class="actions"
            ><button class="btn primary" @tap="saveSettings">保存设置</button
            ><button class="btn" @tap="edits = { ...baseSettings }">恢复默认</button></view
          >
        </view>
      </template>
      <template v-else-if="view === 'knowledge'">
        <view class="workspace"
          ><view class="panel stack">
            <button
              v-for="item in astrologyKnowledge"
              :key="item.id"
              class="btn"
              :class="{ primary: known === item.id }"
              @tap="known = item.id"
            >
              {{ item.title }}
            </button> </view
          ><view
            v-for="item in astrologyKnowledge.filter((item) => item.id === known)"
            :key="item.id"
            class="panel stack"
          >
            <text class="panel-head">{{ item.title }}</text
            ><text>{{ item.body }}</text>
            <view class="actions"
              ><NavLink class="btn" :to="destination('charts', 'astro')">打开本命盘</NavLink
              ><NavLink class="btn" :to="destination('ai', 'new', { role: 'astrologer' })"
                >询问 AI 占星师</NavLink
              ></view
            >
          </view></view
        >
      </template>
      <template v-else-if="view === 'history'">
        <view class="panel stack">
          <view v-for="item in matchHistory" :key="item.id" class="row">
            <NavLink class="link" :to="destination('account', 'result', { id: item.id })"
              >{{ item.title }} · {{ item.topic }}</NavLink
            >
            <button
              class="link"
              @tap="
                confirmAction('删除合盘', '删除这条本机合盘记录。', () =>
                  removeReading(item.id).catch((cause) => toast(apiMessage(cause))),
                )
              "
            >
              删除
            </button>
          </view>
          <text v-if="!matchHistory.length" class="muted">还没有保存合盘。</text>
        </view>
      </template>
      <template v-else>
        <view class="workspace">
          <view class="panel stack">
            <BirthProfilePicker
              v-if="needsFirst && firstProfile"
              v-model="first"
              :label="isPair ? '第一份出生档案' : '出生档案'"
              :items="savedProfiles"
              :disabled="pending"
              @update:model-value="compared = false"
            />
            <BirthProfilePicker
              v-if="needsSecond && otherProfiles.length"
              v-model="second"
              label="第二份出生档案"
              :items="otherProfiles"
              :disabled="pending"
              @update:model-value="compared = false"
            />
            <SelectField
              v-if="astro"
              v-model="chartType"
              label="盘型"
              :options="(isPair ? synastryTypes : astroTypes).map((value) => ({ value, label: value }))"
            />
            <SelectField
              v-if="['cycles', 'ziwei'].includes(view)"
              v-model="schedule"
              label="流盘周期"
              :options="
                (view === 'ziwei' ? ['大限', ...periodNames] : cycleTypes).map((value) => ({
                  value,
                  label: value,
                }))
              "
            />
            <view v-if="cycleNeedsLongitude">
              <text class="field-label">出生地经度（真太阳时）</text>
              <input v-model="cycleLongitude" class="field" aria-label="出生地经度"
                placeholder="东经为正，西经为负" maxlength="16" />
              <text v-if="cycleLongitude.trim() && parseLongitude(cycleLongitude) === undefined" class="error">
                经度范围为 −180 至 180 度。
              </text>
            </view>
            <SelectField
              v-if="view === 'mansion'"
              v-model="mansionType"
              label="星宿类型"
              :options="['值日', '本命', '关系'].map((value) => ({ value, label: value }))"
            />
            <view v-if="chartType === '地点重置盘'"
              ><text class="field-label">重置地点</text
              ><input v-model="place" class="field" placeholder="输入城市"
            /></view>
            <DateField v-if="!realNatal && (!isPair || astro)" v-model="timePoint" label="查看日期" />
            <DateField v-if="view === 'cycles' && ['大运', '流时'].includes(schedule)"
              v-model="cycleClock" :label="schedule === '大运' ? '查看时间（UTC+08:00）' : '查看时间'" mode="time" />
            <view v-if="!realNatal && (!isPair || astro)" class="actions"
              ><button class="btn" @tap="advance(-1)">‹ 上一段</button
              ><button class="btn" @tap="jumpToToday">回今天</button
              ><button class="btn" @tap="advance(1)">下一段</button></view
            >
            <view v-if="astro && !isPair && !realNatal" class="switch-row"
              ><text>双盘对照</text><AppSwitch label="双盘对照" :checked="dual" @change="dual = $event"
            /></view>
            <button v-if="isPair && firstProfile && secondProfile" class="btn primary" @tap="compare">查看双方对照</button>
            <view v-if="realNatal && firstProfile && !firstProfile.time" class="stack">
              <text class="muted">西洋本命盘需要出生时刻。</text>
              <NavLink class="btn" :to="destination('account', 'profile-edit', { id: firstProfile.id })">补充出生时刻</NavLink>
            </view>
            <template v-else-if="realNatal && firstProfile">
              <view class="cols-2">
                <view><text class="field-label">出生地经度</text><input v-model="longitude" class="field" placeholder="东经为正" /></view>
                <view><text class="field-label">出生地纬度</text><input v-model="latitude" class="field" placeholder="北纬为正" /></view>
              </view>
              <text class="muted small">请填写出生地坐标，东经和北纬为正，西经和南纬为负。</text>
              <text v-if="error" class="error">{{ error }}</text>
              <button class="btn primary" :disabled="pending" @tap="calculateNatal">{{ pending ? '正在排盘…' : '计算本命盘' }}</button>
            </template>
            <NavLink class="link"
              :to="destination('charts', 'settings', view === 'cycles' ? { scope: 'bazi' } : undefined)"
            >{{ view === 'cycles' ? '八字生辰设置' : '排盘设置' }}</NavLink>
          </view>
          <view class="stack">
            <view v-if="(needsFirst && !firstProfile) || (needsSecond && !secondProfile)" class="panel"><ProfileRequired :pair="needsSecond" /></view>
            <view v-else-if="isPair && !compared" class="panel muted">选定双方档案后，打开盘面与关系摘要。</view>
            <view v-else-if="realNatal && !natal" class="panel muted">{{ firstProfile?.time
              ? '确认出生地经纬度后，可计算星体、宫位和相位。' : '补充出生时刻后即可继续。' }}</view>
            <template v-else-if="astro">
              <view class="panel stack">
                <SectionHeading
                  :title="chartType"
                  :to="destination('charts', 'knowledge')"
                  action="盘面术语"
                />
                <text class="muted small">{{ natal
                  ? '上升 ' + natal.ascendant.toFixed(2) + '° · 天顶 ' + natal.midheaven.toFixed(2) + '° · ' + settings.state.value.house
                  : '示例盘面 · ' + timePoint }}</text>
                <ChartWheel
                  :title="chartType"
                  :data="astroData"
                  :second="!realNatal && (dual || isPair) ? secondData : undefined"
                  :cusps="natal?.cusps"
                />
                <DataTable
                  :headings="['行星', '星座', '度数', '宫位', '相位', '状态']"
                  :rows="
                    astroData.map((item) => [
                      item.planet,
                      useText ? item.sign.name : item.sign.glyph,
                      (item.degree % 30).toFixed(2) + '°',
                      item.house,
                      useText ? item.aspect : '—',
                      item.retrograde ? '逆行' : '顺行',
                    ])
                  "
                />
                <view v-if="chartType === '法达盘'" class="stack"
                  ><text class="panel-head">法达周期样例</text
                  ><DataTable
                    :headings="['主星', '起始', '截止']"
                    :rows="[
                      ['太阳', '2026', '2036'],
                      ['金星', '2036', '2044'],
                      ['水星', '2044', '2057'],
                    ]"
                /></view>
                <view class="actions"
                  ><button class="btn primary" @tap="saveChart">保存盘面</button
                  ><NavLink
                    class="btn"
                    :to="destination('charts', isPair ? 'astro' : 'match-astro', { id: first })"
                    >{{ isPair ? '查看单方本命盘' : '进入合盘' }}</NavLink
                  >
                  <NavLink v-if="isPair" class="btn" :to="destination('charts', 'astro', { id: second })"
                    >查看另一方</NavLink
                  ></view
                >
              </view>
            </template>
            <view v-else-if="view === 'ziwei'" class="panel stack">
              <SectionHeading title="十二宫与四化" /><text class="muted"
                >Mock 命主 · 禄存　身主 · 天相　{{ schedule }} {{ timePoint }}</text
              >
              <view class="cols-4"
                ><view v-for="palace in ziwei" :key="palace.label" class="panel stack"
                  ><text class="gold">{{ palace.label }}</text
                  ><text>{{ palace.star }} · {{ palace.transformation }}</text
                  ><text class="muted small">{{ palace.period }}</text></view
                ></view
              >
              <button class="btn primary" @tap="saveChart">保存紫微盘</button>
            </view>
            <view v-else-if="view === 'cycles'" class="panel stack">
              <text class="panel-head"
                >{{ schedule }} · {{ timePoint }}{{ schedule === '流时' ? ' ' + cycleClock : '' }}</text
              >
              <text v-if="cycleLoading" class="muted">正在读取原命盘…</text>
              <text v-else-if="!cycleOrigin" class="muted">{{ error || '请核对出生档案，或从八字命盘结果进入。采用真太阳时时需填写出生地经度。' }}</text>
              <template v-else-if="schedule === '大运'">
                <template v-if="majorCycles?.status === 'ready'">
                  <text class="gold">
                    {{ majorCycles.direction === 'forward' ? '顺排' : '逆排' }} ·
                    {{ majorCycles.age[0] }}岁 {{ majorCycles.age[1] }}月 {{ majorCycles.age[2] }}天
                    {{ majorCycles.age[3] ? majorCycles.age[3] + '小时' : '' }}起运
                  </text>
                  <text class="muted small">按年干阴阳及所填性别定顺逆，按距离交节的时长折算，三日折一岁。交运时间以 UTC+08:00 显示。</text>
                  <view v-for="period in majorCycles.periods" :key="period.start" class="row">
                    <text :class="{ gold: period.start <= majorAt && majorAt < period.end }">{{ period.ganzhi }}</text>
                    <text class="muted small">{{ period.start }} 起</text>
                    <text v-if="period.start <= majorAt && majorAt < period.end" class="gold small">所选时段</text>
                  </view>
                </template>
                <text v-else class="notice">
                  {{ majorCycles?.status === 'need_gender' ? '请在生辰中填写起运使用的性别后重排。'
                    : '起运需要可确定的出生时刻和交节归属，请补充时间后重排。' }}
                </text>
                <NavLink v-if="majorCycles?.status !== 'ready' && !query.source && firstProfile" class="link"
                  :to="destination('account', 'profile-edit', { id: firstProfile.id })">补充出生档案</NavLink>
                <NavLink v-else-if="majorCycles?.status !== 'ready'" class="link"
                  :to="query.source ? destination('account', 'result', { id: query.source }) : destination('charts', 'bazi', { id: first })"
                >查看原命盘</NavLink>
              </template>
              <text v-else-if="cycleCalculation && !cycleCalculation.ok" class="error">{{ cycleCalculation.error }}</text>
              <template v-else-if="cycleChart">
                <text class="muted">
                  {{ schedule }} {{ selectedCycle?.sound ? selectedCycle.text : '待定' }} · {{ cycleOrigin.timezone || 'Asia/Shanghai' }}
                </text>
                <text v-if="cycleTenGod" class="gold">{{ schedule }}天干对日主 {{ cycleOrigin.dayMaster }} 为{{ cycleTenGod }}</text>
                <text v-if="cycleChart.candidates?.[pillarKeys[cycleIndex]!]">
                  所选日期内有交接。{{ schedule }}可能为 {{ cycleChart.candidates[pillarKeys[cycleIndex]!]!.join(' 或 ') }}。
                </text>
              <DataTable
                :headings="['项目', '年柱', '月柱', '日柱', '时柱']"
                :rows="[
                  ['原局', ...cycleOrigin.pillars.map((item) => item.text)],
                  ['流盘', ...cycleChart.pillars.map((item, index) => index === 3 && schedule !== '流时' ? '—' : item.text)],
                ]"
              />
              </template>
              <NavLink v-if="query.source && cycleOrigin" class="btn" :to="destination('account', 'result', { id: query.source })">
                查看原命盘
              </NavLink>
              <NavLink
                v-else-if="cycleOrigin"
                class="btn primary"
                :to="destination('today', 'personal', { id: first, date: timePoint })"
                >查看个人运势</NavLink
              >
            </view>
            <view v-else-if="view === 'mansion'" class="panel stack">
              <text class="panel-head gold"
                >{{ mansionName }}宿{{ mansionType === '关系' ? ' × ' + secondMansion + '宿' : '' }}</text
              >
              <text class="muted"
                >{{ mansionType }}星宿 · {{ mansionType === '值日' ? timePoint : firstProfile?.name }}</text
              >
              <view v-for="group in mansions" :key="group[0]" class="row"
                ><text>{{ group[0] }}</text
                ><text class="gold">{{ group[1] }}</text></view
              >
              <NavLink class="link" :to="destination('charts', 'match', { id: first })"
                >前往缘分合盘</NavLink
              >
            </view>
            <view v-else-if="isPair && compatibilityData && firstProfile && secondProfile" class="panel stack">
              <SectionHeading
                :title="firstProfile.name + ' × ' + secondProfile.name"
                :to="destination('charts', 'history')"
                action="合盘历史"
              />
              <text class="gold"
                >互动 {{ compatibilityData.score }} · 交流 {{ compatibilityData.ease }} · 节奏
                {{ compatibilityData.rhythm }}</text
              >
              <text
                >{{ birthdaySign(firstProfile.date).relationship }}
                {{ birthdaySign(secondProfile.date).relationship }}</text
              >
              <view class="actions"
                ><button class="btn primary" @tap="saveChart">保存合盘</button
                ><NavLink class="btn" :to="destination('charts', 'bazi', { id: first })"
                  >查看第一方命盘</NavLink
                ><NavLink class="btn" :to="destination('charts', 'bazi', { id: second })"
                  >查看第二方命盘</NavLink
                ></view
              >
            </view>
          </view>
        </view>
      </template>
    </view>
  </AppShell>
</template>
