<script setup lang="ts">
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import DateField from '../../components/DateField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import { defaultProfile, refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { supportedCalendarDate } from '../../features/calendar/calendar'
import { todayClock } from '../../features/calendar/todayClock'
import { periods, personalPeriodTarget, periodEventKey, periodEventTitle, type Period, type PeriodEvent,
  type PeriodInput, type PersonalPeriod } from '../../features/charts/personalPeriod'
import { fetchReading, performReading } from '../../features/divination/records'
import { ApiError, api, apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'

const props = defineProps<{ query: Query }>()
const archive = props.query.snapshot
const date = ref(supportedCalendarDate(props.query.date) ? props.query.date : todayClock.value.day)
const timezone = ref(props.query.timezone || todayClock.value.timezone)
const zoneDraft = ref(timezone.value)
const longerPeriods = periods.filter(item => item.value !== 'day')
const period = ref<Period>(longerPeriods.find(item => item.value === props.query.period)?.value || 'week')
const selected = ref(props.query.id || '')
const sample = ref(props.query.sample === '1')
const profile = computed(() => sample.value ? undefined
  : selected.value ? savedProfiles.value.find(item => item.id === selected.value) : defaultProfile.value)
const inactiveProfile = computed(() => !!selected.value && !sample.value && !profile.value)
const workflowReady = ref(!live)
const pending = ref(false)
const saving = ref(false)
const saved = ref(false)
const issue = ref('')
const profilesIssue = ref('')
const result = shallowRef<PersonalPeriod>()
const event = shallowRef<PeriodEvent>()
const detailOpen = ref(false)
const expanded = ref<Record<string, boolean>>({})
const cache = new Map<string, PersonalPeriod>()
const running = new Map<string, Promise<PersonalPeriod>>()
const title = computed(() => '个人' + (periods.find(item => item.value === (result.value?.period || period.value))?.label || '周') + '行运')
const target = (view: Period, day = date.value) => personalPeriodTarget(view, day, timezone.value, profile.value?.id, !profile.value)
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
  workflowReady.value = false
  profilesIssue.value = ''
  issue.value = ''
  pending.value = true
  try {
    await restoreIdentity()
    if (archive) {
      const owner = identity.value?.id
      const entry = owner ? await fetchReading(archive) : undefined
      if (identity.value?.id !== owner) return
      if (!entry?.personalPeriod) {
        issue.value = '这份行运快照不可用，请核对登录账号。'
        return
      }
      result.value = entry.personalPeriod
      date.value = result.value.date
      timezone.value = result.value.timezone
      selected.value = result.value.subject.profile_id || ''
      saved.value = true
    } else {
      await refreshBirthProfiles()
    }
  } catch (cause) {
    profilesIssue.value = apiMessage(cause)
  } finally {
    pending.value = false
    workflowReady.value = true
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
  expanded.value = {}
  saved.value = false
  if (profilesIssue.value || inactiveProfile.value) return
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
  sample.value = !id
  selected.value = id
}

function addProfile() {
  return openChartProfileEditor(target(period.value), 'first', choose)
}

function sectionOpen(section: string, index: number) {
  if (expanded.value[section] != null) return expanded.value[section]
  const current = result.value
  if (!current) return false
  if (current.period === 'week') return index === current.sections.findIndex(item => item.count > 0)
  return current.sections[index]!.start <= current.date && current.date <= current.sections[index]!.end
}

async function save() {
  const reading = result.value
  if (!reading || reading.subject.kind === 'sample' || saving.value || saved.value || !identity.value) return
  const input = { ...payload.value, source_revision: reading.subject.revision }
  const signature = JSON.stringify(input)
  const owner = identity.value.id
  const key = fingerprint.value
  if (saveKey?.signature !== signature) saveKey = { signature, key: requestId() }
  saving.value = true
  issue.value = ''
  try {
    const record = await performReading('astro-period', input, saveKey.key)
    if (owner === identity.value?.id && fingerprint.value === key) saved.value = !!record.personalPeriod
  } catch (cause) {
    if (owner === identity.value?.id && fingerprint.value === key) {
      issue.value = apiMessage(cause)
      if (cause instanceof ApiError && cause.code === 'period_source_changed') cache.delete(key)
    }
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
    <view v-if="!archive" class="panel stack period-panel period-controls">
      <BirthProfilePicker v-if="savedProfiles.length" :items="savedProfiles" :model-value="profile?.id || ''"
        :clearable="sample" :show-manage="false" @update:model-value="choose" />
      <view v-else class="period-title"><AppIcon name="user" /><text>{{ workflowReady ? '公开示例 · 伦敦' : '正在读取档案' }}</text></view>
      <view class="period-tabs" aria-label="行运周期">
        <NavLink class="chip" :to="target('day')">日</NavLink>
        <button v-for="item in longerPeriods" :key="item.value" class="chip" :class="{ selected: period === item.value }"
          :aria-pressed="period === item.value" @tap="period = item.value">{{ item.label }}</button>
      </view>
      <view class="period-steps">
        <button class="btn" :disabled="!result?.previous" @tap="date = result!.previous!">上一{{ periods.find(item => item.value === period)?.label }}</button>
        <button class="btn" :disabled="!result?.next" @tap="date = result!.next!">下一{{ periods.find(item => item.value === period)?.label }}</button>
      </view>
      <DateField v-model="date" label="定位日期" start="1901-01-01" end="2099-12-31" />
      <view class="period-zone">
        <view><text class="field-label">分析时区</text><input v-model="zoneDraft" class="field" aria-label="分析时区" maxlength="64" /></view>
        <button class="btn" :disabled="!zoneDraft.trim() || zoneDraft.trim() === timezone" @tap="timezone = zoneDraft.trim()">应用</button>
      </view>
      <button v-if="!profile && workflowReady" class="btn" @tap="addProfile">添加出生档案</button>
    </view>

    <view class="panel stack period-panel period-summary">
      <view class="period-title">
        <AppIcon name="chart" />
        <view class="stack">
          <text class="gold small">西洋个人行运<text v-if="result?.subject.kind === 'sample'"> · 公开示例</text><text v-if="archive"> · 历史快照</text></text>
          <text class="panel-head">{{ title }}<text v-if="result"> · {{ result.subject.name }}</text></text>
        </view>
      </view>
      <text v-if="pending" class="muted" role="status">正在读取所选周期…</text>
      <view v-if="issue || profilesIssue" class="notice stack" role="alert">
        <text>{{ profilesIssue || issue }}</text>
        <button class="link" @tap="archive || profilesIssue ? initialize() : load(true)">重试读取</button>
      </view>
      <text v-if="inactiveProfile && !archive" class="notice">所选档案已不可用，请选择可用的出生档案。</text>
      <template v-if="result">
        <text class="muted small">{{ dateRange(result.start, result.end) }} · {{ result.timezone }}</text>
        <text class="period-theme">{{ result.theme }}</text>
        <text>{{ result.summary }}</text>
        <text class="muted">{{ result.action }}</text>
        <button v-if="result.events[0]" class="period-event" @tap="event = result.events[0]">
          <text>{{ periodEventTitle(result.events[0]) }}</text>
          <text class="gold small">精确 {{ eventLocal(result.events[0].local) }} · 查看依据</text>
        </button>
        <text v-if="result.natal.mode === 'date'" class="notice">出生时刻待补，可核对出生当天的黄经范围。</text>
        <text v-else-if="result.natal.ascendant == null" class="notice">当前按地心星体核算相位。宫位与四轴待确认。</text>
        <view class="actions">
          <NavLink class="btn" :to="sourceTarget">{{ result.natal.mode === 'date' && result.subject.kind !== 'sample' ? '补出生时刻' : '查看来源本命盘' }}</NavLink>
          <button v-if="!archive && result.subject.kind !== 'sample'" class="btn" :disabled="saved || saving || pending" @tap="save">
            {{ saving ? '正在保存…' : saved ? '已保存' : '保存本期' }}
          </button>
          <NavLink v-if="!result.count && result.natal.mode !== 'date'" class="link"
            :to="destination('today', 'calendar', { date: result.date, timezone: result.timezone })">查看星象日历</NavLink>
          <NavLink v-if="archive" class="btn" :to="target(result.period)">按当前资料查看</NavLink>
        </view>
        <button class="link" :aria-expanded="detailOpen" @tap="detailOpen = !detailOpen">{{ detailOpen ? '收起计算口径' : '查看计算口径' }}</button>
        <view v-if="detailOpen" class="stack muted small">
          <text>{{ result.scope }}</text>
          <text>本命时区 {{ result.natal.timezone }} · {{ result.natal.zodiac === 'sidereal' ? '恒星黄道' : '回归黄道' }}</text>
          <text>分析 UTC 区间 {{ result.utc_start }} 至 {{ result.utc_end }}（结束点另计）</text>
          <text>星历 {{ result.ephemeris_version }} · 主题规则 {{ result.version }}</text>
        </view>
      </template>
    </view>

    <view v-if="result && result.natal.mode !== 'date'" class="panel stack period-panel period-timeline">
      <text class="panel-head">{{ result.period === 'year' ? '逐月重点' : result.period === 'month' ? '月内阶段' : '本周时间点' }}</text>
      <text class="muted small">{{ result.scope }}</text>
      <view v-for="(section, index) in result.sections" :key="section.start" class="stack period-stage">
        <button class="period-stage-head" :aria-expanded="sectionOpen(section.start, index)" @tap="expanded[section.start] = !sectionOpen(section.start, index)">
          <text>{{ dateRange(section.start.slice(5), section.end.slice(5)) }}</text>
          <text class="muted small">{{ section.count ? section.count + ' 个精确时刻' : '暂无入选时刻' }}</text>
        </button>
        <template v-if="sectionOpen(section.start, index)">
          <button v-for="item in section.events" :key="periodEventKey(item)" class="period-event" @tap="event = item">
            <text>{{ periodEventTitle(item) }}</text><text class="gold small">精确 {{ eventLocal(item.local) }}</text>
          </button>
          <NavLink v-if="!archive" class="link" :to="target(result.period === 'year' ? 'month' : result.period === 'month' ? 'week' : 'day', section.start)">
            {{ result.period === 'year' ? '查看该月' : result.period === 'month' ? '查看该周' : '查看当天' }}
          </NavLink>
        </template>
      </view>
    </view>
  </view>
  <DetailDialog v-if="event && result" :title="periodEventTitle(event)" category="行运相位依据" return-label="返回本期行运" side @close="event = undefined">
    <view class="stack">
      <text class="gold">精确 {{ eventLocal(event.local) }} · {{ result.timezone }}</text>
      <text>UTC {{ event.exact_at }}</text>
      <text>标准角 {{ event.angle }}° · 实测角距 {{ event.separation.toFixed(6) }}° · 偏差 {{ event.orb.toFixed(6) }}°</text>
      <text>行运体黄经 {{ event.transit_longitude.toFixed(6) }}° · {{ event.retrograde ? '逆行' : '顺行' }}</text>
      <text>本命体黄经 {{ result.natal.planets.find(body => body.id === event?.second)?.longitude?.toFixed(6) }}°</text>
      <NavLink v-if="!archive" class="btn" :to="dayWithEvent(event)" @tap="event = undefined">在当天查看同一相位</NavLink>
    </view>
  </DetailDialog>
</template>

<style scoped>
.period-layout { display: grid; grid-template-columns: minmax(205px, .7fr) minmax(0, 1.25fr) minmax(240px, 1fr); align-items: start; gap: 16px; }
.period-panel { min-width: 0; border-color: #c49a685c; background: radial-gradient(ellipse at 12% 0%, #5439527a, transparent 64%), #22172f; }
.period-title { display: flex; align-items: center; gap: 9px; }
.period-title .app-icon { width: 29px; height: 29px; flex: none; }
.period-title .stack { gap: 4px; }
.period-theme { color: #ffe0aa; font: 700 clamp(23px, 3vw, 34px)/1.3 var(--serif); }
.period-tabs, .period-steps { display: flex; flex-wrap: wrap; gap: 5px; }
.period-tabs .chip, .period-steps .btn { flex: 1; min-width: 34px; margin: 0; padding-inline: 4px; text-align: center; }
.period-zone { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: end; gap: 6px; }
.period-zone .btn { padding-inline: 8px; }
.period-stage { gap: 5px; }
.period-stage-head, .period-event { display: grid; gap: 3px; width: 100%; margin: 0; padding: 8px 10px; color: #f7eaf5; text-align: left; white-space: normal; font-size: 14px; line-height: 1.45; background: #32213d; border: 1px solid #ba946452; border-radius: 8px; }
.period-stage-head { grid-template-columns: minmax(0, 1fr) auto; align-items: center; }
.period-stage-head:focus-visible, .period-event:focus-visible { outline: 2px solid #f0ca89; }
@media (max-width: 950px) {
  .period-layout { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .period-summary { grid-row: 1; }
}
/* #ifdef H5 */
@media (min-width: 768px) {
  .period-layout { grid-template-columns: minmax(225px, .8fr) minmax(0, 2fr); gap: 18px; }
  .period-controls { grid-column: 1; grid-row: 1 / span 2; grid-template-columns: minmax(0, 1fr); }
  .period-summary { grid-row: 1; }
  .period-summary { grid-column: 2; } .period-timeline { grid-column: 2; }
  .period-summary:first-child, .period-summary:first-child + .period-timeline { grid-column: 1 / -1; }
}
/* #endif */
</style>
