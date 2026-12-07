<script setup lang="ts">
import { timeZoneLabel, beijingStamp } from '../../shared/beijingTime'
import FortuneDateRail from '../../features/calendar/FortuneDateRail.vue'
import FortuneIndex from '../../features/calendar/FortuneIndex.vue'

import InterpretationPanel from '../../features/divination/InterpretationPanel.vue'
import { periodReading } from '../../features/calendar/todayInterpretation'
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import DateField from '../../components/DateField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import ResultQuestion from '../../features/ai/ResultQuestion.vue'
import { defaultProfile, refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { supportedCalendarDate } from '../../features/calendar/calendar'
import { todayClock, zonedDay } from '../../features/calendar/todayClock'
import { markLabels } from '../../features/charts/personalDaily'
import NatalSourceFacts from '../../features/charts/NatalSourceFacts.vue'
import { periods, personalPeriodTarget, periodEventKey, periodEventTitle, type Period, type PeriodEvent,
  type PeriodInput, type PeriodSection, type PersonalPeriod } from '../../features/charts/personalPeriod'
import { fetchReading, performReading } from '../../features/divination/records'
import { ApiError, api, apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'
import { displayDate } from '../../shared/storage'

const props = defineProps<{ query: Query }>()
const archive = props.query.snapshot
const timezone = ref(props.query.timezone || todayClock.value.timezone)
const date = ref(supportedCalendarDate(props.query.date) ? props.query.date : zonedDay(new Date(), timezone.value))
const followingToday = ref(!props.query.date && !props.query.snapshot && !props.query.event)
watch(() => todayClock.value.day, () => {
  if (followingToday.value) date.value = zonedDay(new Date(), timezone.value)
})
const longerPeriods = periods.filter(item => item.value !== 'day')
const period = ref<Period>(longerPeriods.find(item => item.value === props.query.period)?.value || 'week')
const selected = ref(props.query.id || '')
const profile = computed(() => selected.value ? savedProfiles.value.find(item => item.id === selected.value) : savedProfiles.value[0])
const inactiveProfile = computed(() => !!selected.value && !profile.value)
const sample = computed(() => props.query.sample === '1' && !profile.value)
const workflowReady = ref(!live)
const pending = ref(false)
const saving = ref(false)
const savedId = ref('')
const savedDate = ref('')
const issue = ref('')
const profilesIssue = ref('')
const result = shallowRef<PersonalPeriod>()
const event = shallowRef<PeriodEvent>()
const detailOpen = ref(false)
const guide = computed(() => result.value && periodReading(result.value))

const natalOpen = ref(false)
const settingsOpen = ref(false)
const expanded = ref<Record<string, boolean>>({})
const cache = new Map<string, PersonalPeriod>()
const running = new Map<string, Promise<PersonalPeriod>>()
const title = computed(() => '个人' + (periods.find(item => item.value === (result.value?.period || period.value))?.label || '周') + '行运')
const target = (view: Period, day = date.value) => personalPeriodTarget(view, day, timezone.value, profile.value?.id, sample.value, props.query.from)
const currentTarget = computed(() => personalPeriodTarget(
  result.value?.period || period.value, date.value, timezone.value, result.value?.subject.profile_id,
))
const lead = computed(() => result.value?.events[0])
const focusedQuarter = computed(() => Math.ceil(Number(date.value.slice(5, 7)) / 3))
const quarters = computed(() => {
  const sections = result.value?.sections || []
  return [1, 2, 3, 4].map(number => {
    const months = sections.slice((number - 1) * 3, number * 3)
    return { number, months, count: months.reduce((count, month) => count + month.count, 0) }
  })
})
const sourceTarget = computed(() => destination('charts', 'astro', {
  id: result.value?.subject.profile_id, snapshot: result.value?.subject.kind === 'natal' ? result.value.subject.id : undefined,
  daily: '1', date: date.value, timezone: timezone.value, period: period.value,
  field: result.value?.natal.mode === 'date' ? 'clock' : undefined,
  sample: result.value?.subject.kind === 'sample' ? '1' : undefined,
}))
const payload = computed<PeriodInput>(() => ({
  date: date.value, timezone: timezone.value, period: period.value, profile_id: profile.value?.id,
}))
const fingerprint = computed(() => JSON.stringify([identity.value?.id, payload.value, profile.value]))
let saveKey: { signature: string; key: string } | undefined
let loadToken = 0
let initialization = 0

watch([fingerprint, workflowReady], () => { if (!archive && workflowReady.value) void load() }, { immediate: true })
watch(() => identity.value?.id, (owner, previous) => {
  if (!live || owner === previous) return
  cache.clear()
  running.clear()
  if (previous) {
    selected.value = ''
    result.value = undefined
    event.value = undefined
    if (archive || workflowReady.value) void initialize()
  }
})
onMounted(() => { if (live) void initialize() })

async function initialize() {
  const run = ++initialization
  workflowReady.value = false
  profilesIssue.value = ''
  issue.value = ''
  pending.value = true
  try {
    await restoreIdentity()
    if (archive) {
      const owner = identity.value?.id
      const entry = owner ? await fetchReading(archive) : undefined
      if (run !== initialization || identity.value?.id !== owner) return
      if (!entry?.personalPeriod) {
        issue.value = '这份行运快照不可用，请核对登录账号。'
        return
      }
      result.value = entry.personalPeriod
      date.value = result.value.date
      timezone.value = result.value.timezone
      selected.value = result.value.subject.profile_id || ''
      savedId.value = entry.id
      savedDate.value = zonedDay(new Date(entry.createdAt), result.value.timezone)
    } else {
      await refreshBirthProfiles()
    }
  } catch (cause) {
    if (run === initialization) profilesIssue.value = apiMessage(cause)
  } finally {
    if (run === initialization) {
      pending.value = false
      workflowReady.value = true
    }
  }
}

async function load(force = false) {
  const run = ++loadToken
  const key = fingerprint.value
  const owner = identity.value?.id
  const cached = cache.get(key)
  result.value = cached
  pending.value = false
  issue.value = ''
  event.value = undefined
  detailOpen.value = false
  natalOpen.value = false
  expanded.value = {}
  savedId.value = ''
  if (profilesIssue.value || inactiveProfile.value || (!profile.value && !sample.value)) return
  if (cached && !force) return
  if (!live) {
    issue.value = '连接星历服务后即可查看所选周期。'
    return
  }
  pending.value = true
  try {
    let request = running.get(key)
    if (!request) {
      const path = profile.value ? '/readings/astro-period/preview' : '/personal-period/example'
      request = api<PersonalPeriod>(path, { method: 'POST', body: payload.value })
      running.set(key, request)
      const started = request
      const forget = () => { if (running.get(key) === started) running.delete(key) }
      void started.then(forget, forget)
    }
    const value = await request
    if (run !== loadToken || owner !== identity.value?.id) return
    if (cache.size >= 18) cache.delete(cache.keys().next().value!)
    cache.set(key, value)
    result.value = value
  } catch (cause) {
    if (run === loadToken) issue.value = apiMessage(cause)
  } finally {
    if (run === loadToken) {
      pending.value = false
    }
  }
}

function choose(id: string) {
  selected.value = id
}

function addProfile() {
  return openChartProfileEditor(target(period.value), 'first', choose)
}

function chooseDate(value: string) {
  if (!supportedCalendarDate(value)) return
  followingToday.value = false
  date.value = value
}

function sectionOpen(section: string, index: number) {
  if (expanded.value[section] != null) return expanded.value[section]
  const current = result.value
  if (!current) return false
  if (current.period === 'week') return index === current.sections.findIndex(item => item.count > 0)
  return current.sections[index]!.start <= current.date && current.date <= current.sections[index]!.end
}

function sectionTarget(section: PeriodSection, view: Period) {
  const anchor = section.start <= date.value && date.value <= section.end ? date.value : section.start
  return target(view, anchor)
}

function quarterOpen(number: number) {
  return expanded.value['quarter' + number] ?? number === focusedQuarter.value
}

function toggleQuarter(number: number) {
  expanded.value['quarter' + number] = !quarterOpen(number)
}

async function save(showError = true) {
  const reading = result.value
  if (savedId.value) return savedId.value
  if (!reading || reading.subject.kind === 'sample' || saving.value || !identity.value) return
  const input = { ...payload.value, source_revision: reading.subject.revision }
  const signature = JSON.stringify(input)
  const owner = identity.value.id
  const key = fingerprint.value
  if (saveKey?.signature !== signature) saveKey = { signature, key: requestId() }
  saving.value = true
  issue.value = ''
  try {
    const record = await performReading('astro-period', input, saveKey.key, undefined, undefined, owner)
    if (owner === identity.value?.id && fingerprint.value === key && record.personalPeriod) {
      savedId.value = record.id
      return record.id
    }
  } catch (cause) {
    if (owner === identity.value?.id && fingerprint.value === key) {
      issue.value = apiMessage(cause)
      if (cause instanceof ApiError && cause.code === 'period_source_changed') cache.delete(key)
    }
    if (!showError) throw cause
  } finally {
    saving.value = false
  }
}

const eventLocal = (value: string) => value.slice(0, 19).replace('T', ' ')
const dateRange = (start: string, end: string) => start === end ? start : start + ' 至 ' + end
function dayWithEvent(value: PeriodEvent) {
  if (!result.value) return target('day', value.date)
  const subject = result.value.subject
  const day = personalPeriodTarget('day', value.date, result.value.timezone, subject.profile_id, subject.kind === 'sample')
  return { ...day, query: { ...day.query, event: periodEventKey(value) } }
}
</script>

<template>
  <view class="period-layout">
    <view class="panel stack period-panel period-summary">
      <view class="period-title">
        <AppIcon name="chart" />
        <view class="stack">
          <text class="gold small">西洋个人行运<text v-if="result?.subject.kind === 'sample'"> · 公开示例</text><text v-if="archive"> · 历史快照</text></text>
          <text class="panel-head">{{ result?.subject.name || profile?.name || title }}</text>
          <text v-if="result" class="muted small">{{ dateRange(result.start, result.end) }} · {{ timeZoneLabel(result.timezone) }}</text>
        </view>
      </view>
      <text v-if="pending" class="muted" role="status">正在读取所选周期…</text>
      <view v-if="issue || profilesIssue" class="notice stack" role="alert">
        <text>{{ profilesIssue || issue }}</text>
        <button class="link" @tap="archive || profilesIssue ? initialize() : load(true)">重试读取</button>
        <NavLink v-if="archive" class="link" :to="destination('account', 'records', { kind: 'astro-period' })">回体验记录</NavLink>
        <NavLink v-if="archive" class="link" :to="currentTarget">按当前资料查看</NavLink>
      </view>
      <view v-if="inactiveProfile && !archive" class="notice stack">
        <text>所选档案已不可用，请选择可用的出生档案。</text>
        <button v-if="defaultProfile" class="link" @tap="choose(defaultProfile.id)">使用默认档案</button>
      </view>
      <view v-if="!archive && !profile && !sample && !inactiveProfile && workflowReady && !profilesIssue" class="actions">
        <text>添加出生档案后即可查看个人行运。</text>
        <button class="btn primary" @tap="addProfile">添加出生档案</button>
      </view>
      <template v-if="result">
        <text v-if="archive && savedDate" class="muted small">保存于 {{ displayDate(savedDate) }}</text>
        <text class="period-theme content-title">{{ result.theme }}</text>
        <text>{{ result.action }}</text>
        <InterpretationPanel v-if="guide" :document="guide" button-only label="深入读本期的个人行运" />
        <button v-if="lead" class="period-event" @tap="event = lead">
          <text>{{ periodEventTitle(lead) }}</text>
          <text class="gold small">精确 {{ eventLocal(lead.local) }} · 查看依据</text>
        </button>
        <text v-else class="muted small">{{ result.summary }}<text v-if="result.natal.mode !== 'date'"> {{ result.scope }}</text></text>
        <FortuneIndex v-if="result.index" :index="result.index" />
        <text v-if="result.natal.mode === 'date'" class="notice">出生时刻待补，目前可查出生当天的星体黄经范围。</text>
        <text v-else-if="result.natal.ascendant == null" class="notice">目前可查地心相位。补齐出生地后可核对宫位与上升。</text>
      </template>
      <template v-if="!archive && (profile || sample)">
        <view class="period-tabs" aria-label="行运周期">
          <NavLink class="chip" :to="target('day')">日</NavLink>
          <button v-for="item in longerPeriods" :key="item.value" class="chip" :class="{ selected: period === item.value }"
            :aria-pressed="period === item.value" @tap="period = item.value">{{ item.label }}</button>
        </view>
        <FortuneDateRail :date="date" :unit="period" @select="chooseDate" />
        <view class="period-steps">
          <button class="btn" :disabled="!result?.previous" @tap="chooseDate(result!.previous!)">上一{{ periods.find(item => item.value === period)?.label }}</button>
          <DateField :model-value="date" label="定位日期" start="1901-01-01" end="2099-12-31" @update:model-value="chooseDate" />
          <button class="btn" :disabled="!result?.next" @tap="chooseDate(result!.next!)">下一{{ periods.find(item => item.value === period)?.label }}</button>
        </view>
        <view class="actions">
          <button v-if="sample && workflowReady" class="btn" @tap="addProfile">添加出生档案</button>
          <ResultQuestion v-if="result && result.subject.kind !== 'sample'" :key="fingerprint" :prepare="() => save(false)" role-id="astrologer" scope="本期个人行运" />
          <button v-if="result && result.subject.kind !== 'sample' && !savedId" class="btn" :disabled="saving || pending" @tap="save()">{{ saving ? '正在保存…' : '保存本期' }}</button>
          <NavLink v-if="savedId" class="btn" :to="destination('today', 'personal', { snapshot: savedId })">查看本期快照</NavLink>
          <button class="link" :aria-expanded="settingsOpen" @tap="settingsOpen = !settingsOpen">{{ settingsOpen ? '收起出生档案' : '出生档案' }}</button>
        </view>
        <view v-if="settingsOpen" class="stack period-settings">
          <BirthProfilePicker v-if="savedProfiles.length" :items="savedProfiles" :model-value="profile?.id || ''"
            empty-label="选择出生档案" :show-manage="false" compact @update:model-value="choose" />
        </view>
      </template>
      <template v-if="result">
        <view class="actions">
          <button class="link" @tap="natalOpen = true">{{ result.natal.mode === 'date' ? '查看星体黄经范围' : '查看来源本命盘' }}</button>
          <NavLink v-if="!archive && profile && result.natal.mode === 'date'" class="link" :to="sourceTarget">补出生时刻</NavLink>
          <NavLink v-else-if="!archive && profile && result.natal.ascendant == null" class="link"
            :to="{ ...sourceTarget, query: { ...sourceTarget.query, field: 'place' } }">检查出生地</NavLink>
          <NavLink v-if="archive" class="link" :to="currentTarget">按当前资料查看</NavLink>
          <NavLink v-if="!result.count && result.natal.mode !== 'date'" class="link"
            :to="destination('today', 'calendar', { date: result.date, timezone: result.timezone })">查看星象日历</NavLink>
        </view>
        <button class="link" :aria-expanded="detailOpen" @tap="detailOpen = !detailOpen">{{ detailOpen ? '收起计算口径' : '查看计算口径' }}</button>
        <view v-if="detailOpen" class="stack muted small">
          <text>{{ result.scope }}</text>
          <text>本命时区 {{ timeZoneLabel(result.natal.timezone) }} · {{ result.natal.zodiac === 'sidereal' ? '恒星黄道' : '回归黄道' }}</text>
          <text>这次分析覆盖的时段（北京时间） · {{ beijingStamp(result.utc_start, true, true) }} 至 {{ beijingStamp(result.utc_end, true, true) }}，结束时刻计入下一期。</text>
        </view>
      </template>
    </view>

    <view v-if="result && result.natal.mode !== 'date'" class="panel stack period-panel period-timeline">
      <text class="panel-head">{{ result.period === 'year' ? '年度季度' : result.period === 'month' ? '月内各周' : '本周各日' }}</text>
      <text class="muted small">{{ result.scope }}</text>
      <template v-if="result.period === 'year'">
        <view v-for="quarter in quarters" :key="quarter.number" class="stack period-stage">
          <button class="period-stage-head" :aria-expanded="quarterOpen(quarter.number)" @tap="toggleQuarter(quarter.number)">
            <text>第 {{ quarter.number }} 季度</text><text class="muted small">{{ quarter.count }} 个精确时刻</text>
          </button>
          <view v-if="quarterOpen(quarter.number)" class="stack">
            <view v-for="month in quarter.months" :key="month.start" class="stack period-stage">
              <text class="muted small">{{ Number(month.start.slice(5, 7)) }} 月 · {{ month.count }} 个精确时刻</text>
              <button v-for="item in month.events" :key="periodEventKey(item)" class="period-event" @tap="event = item">
                <text>{{ periodEventTitle(item) }}</text><text class="gold small">精确 {{ eventLocal(item.local) }} · 查看依据</text>
              </button>
              <NavLink v-if="!archive" class="link" :to="sectionTarget(month, 'month')">查看 {{ Number(month.start.slice(5, 7)) }} 月</NavLink>
            </view>
          </view>
        </view>
      </template>
      <view v-else v-for="(section, index) in result.sections" :key="section.start" class="stack period-stage">
        <button class="period-stage-head" :aria-expanded="sectionOpen(section.start, index)" @tap="expanded[section.start] = !sectionOpen(section.start, index)">
          <text>{{ dateRange(section.start.slice(5), section.end.slice(5)) }}</text>
          <text class="muted small">{{ section.count ? section.count + ' 个精确时刻' : '暂无入选时刻' }}</text>
        </button>
        <template v-if="sectionOpen(section.start, index)">
          <button v-for="item in section.events" :key="periodEventKey(item)" class="period-event" @tap="event = item">
            <text>{{ periodEventTitle(item) }}</text><text class="gold small">精确 {{ eventLocal(item.local) }}</text>
          </button>
          <NavLink v-if="!archive" class="link" :to="sectionTarget(section, result.period === 'month' ? 'week' : 'day')">
            {{ result.period === 'month' ? '查看该周' : '查看当天' }}
          </NavLink>
        </template>
      </view>
    </view>
  </view>
  <DetailDialog v-if="event && result" :title="periodEventTitle(event)" :category="result.subject.kind === 'sample' ? '公开示例 · 行运相位依据' : '行运相位依据'" return-label="返回本期行运" @close="event = undefined">
    <view class="stack">
      <text class="gold">精确 {{ eventLocal(event.local) }} · {{ timeZoneLabel(result.timezone) }}</text>
      <text>北京时间 {{ beijingStamp(event.exact_at, true, true) }}</text>
      <text>标准角 {{ event.angle }}° · 实测角距 {{ event.separation.toFixed(6) }}° · 偏差 {{ event.orb.toFixed(6) }}°</text>
      <text>行运体黄经 {{ event.transit_longitude.toFixed(6) }}° · {{ event.retrograde ? '逆行' : '顺行' }}</text>
      <text>本命体黄经 {{ result.natal.planets.find(body => body.id === event?.second)?.longitude?.toFixed(6) }}°</text>
      <text v-if="event.window_orb != null">容许度 {{ event.window_orb }}° · {{ event.date }} 当地日</text>
      <text v-for="mark in event.day_marks?.filter(item => item.kind !== 'exact')" :key="mark.kind + mark.utc" class="muted small">
        {{ markLabels[mark.kind] }} {{ eventLocal(mark.local) }}
      </text>
      <text v-if="event.day_marks?.length && !event.day_marks.some(item => item.kind === 'ended')" class="muted small">到当地日结束仍在容许度内。</text>
      <button class="link" @tap="event = undefined; natalOpen = true">查看来源本命盘 · {{ result.subject.name }}</button>
      <NavLink v-if="!archive" class="btn" :to="dayWithEvent(event)" @tap="event = undefined">在当天查看同一相位</NavLink>
    </view>
  </DetailDialog>
  <DetailDialog v-if="natalOpen && result" title="来源本命盘" :category="result.subject.kind === 'sample' ? '公开示例' : result.subject.name"
    return-label="返回本期行运" @close="natalOpen = false">
    <NatalSourceFacts :chart="result.natal" />
    <NavLink v-if="!archive" class="link" :to="sourceTarget">在星盘工作区打开</NavLink>
  </DetailDialog>
</template>

<style scoped>
.period-layout { display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr); align-items: start; gap: 16px; }
.period-panel { min-width: 0; border-color: #c49a685c; background: radial-gradient(ellipse at 12% 0%, #5439527a, transparent 64%), #22172f; }
.period-title { display: flex; align-items: center; gap: 9px; }
.period-title .app-icon { width: 29px; height: 29px; flex: none; }
.period-title .stack { gap: 4px; }
.period-theme { color: #ffe0aa; font: 700 clamp(23px, 3vw, 34px)/1.3 var(--serif); }
.period-tabs { display: flex; flex-wrap: wrap; gap: 5px; }
.period-steps { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; align-items: end; gap: 6px; }
.period-tabs .chip, .period-steps .btn { flex: 1; min-width: 34px; margin: 0; padding-inline: 4px; text-align: center; }
.period-settings { padding-top: 8px; border-top: 1px solid #ba946452; }
.period-zone { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: end; gap: 6px; }
.period-zone .btn { padding-inline: 8px; }
.period-stage { gap: 5px; padding-left: 8px; border-left: 1px solid #ba946452; }
.period-stage-head, .period-event { display: grid; gap: 3px; width: 100%; margin: 0; padding: 8px 10px; color: #f7eaf5; text-align: left; white-space: normal; font-size: 14px; line-height: 1.45; background: #32213d; border: 1px solid #ba946452; border-radius: 8px; }
.period-stage-head { grid-template-columns: minmax(0, 1fr) auto; align-items: center; }
.period-stage-head:focus-visible, .period-event:focus-visible { outline: 2px solid #f0ca89; }
@media (max-width: 950px) {
  .period-layout { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .period-summary { grid-row: 1; }
}
</style>
