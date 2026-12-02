<script setup lang="ts">
import InterpretationPanel from '../../features/divination/InterpretationPanel.vue'
import { dailyReading } from '../../features/calendar/todayInterpretation'
import { computed, onMounted, ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
// #ifdef H5
import SceneImage from '../../components/SceneImage.vue'
// #endif
import DateField from '../../components/DateField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import { defaultProfile, refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { todayClock, zonedDay } from '../../features/calendar/todayClock'
import { supportedCalendarDate } from '../../features/calendar/calendar'
import DailyAspectEvidence from '../../features/charts/DailyAspectEvidence.vue'
import NatalSourceFacts from '../../features/charts/NatalSourceFacts.vue'
import { performReading } from '../../features/divination/records'
import {
  aspectTitle, clockText, leadMark, markLabels, personalDayTarget, usePersonalDaily,
  type DailyAspect, type PersonalDaily,
} from '../../features/charts/personalDaily'
import { periods, personalPeriodTarget } from '../../features/charts/personalPeriod'
import exampleData from '../../features/charts/personalDailyExample.json'
import { ApiError, apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { destination, go, type Query } from '../../shared/navigation'
import { displayDate, offsetDate } from '../../shared/storage'
import { signById } from '../../features/catalog/zodiac'

const props = defineProps<{ query: Query }>()
const timezone = ref(props.query.timezone || todayClock.value.timezone)
const date = ref(supportedCalendarDate(props.query.date) ? props.query.date : zonedDay(new Date(), timezone.value))
const zoneDraft = ref(timezone.value)
const selected = ref(props.query.id || props.query.profile || '')
const sample = ref(props.query.sample === '1')
const checking = ref(live)
const profileIssue = ref('')
const profile = computed(() => sample.value ? undefined
  : selected.value ? savedProfiles.value.find(item => item.id === selected.value) : defaultProfile.value)
const inaccessible = computed(() => !sample.value && !!selected.value && !profile.value)
const enabled = computed(() => !checking.value && !inaccessible.value && (!profileIssue.value || !!profile.value))
const { result, pending, issue, retry } = usePersonalDaily(date, timezone, profile, enabled, props.query.event)
const fixedExample = exampleData as unknown as PersonalDaily
const offlineExample = computed(() => enabled.value && !profile.value && !!issue.value && !result.value)
const shown = computed(() => result.value || (offlineExample.value ? fixedExample : undefined))
const first = computed(() => shown.value?.facts.events[0])
const selection = ref<DailyAspect>()
const sharing = ref(false)
const shareIssue = ref('')
let eventAttempt: { fingerprint: string; key: string } | undefined
const guide = computed(() => shown.value && dailyReading(shown.value, shown.value.sample ? '公开示例 · 伦敦' : profile.value?.name || '我的档案'))

const natalOpen = ref(false)
const fullEvidence = ref(false)
const settingsOpen = ref(false)
const isSample = computed(() => !profile.value)
const dateRail = computed(() => [-1, 0, 1].map(step => ({ step, day: offsetDate(date.value, step) })))
const target = computed(() => {
  const target = personalDayTarget(date.value, timezone.value, profile.value?.id)
  return { ...target, query: { ...target.query, event: props.query.event } }
})
const context = computed(() => ({ date: date.value, timezone: timezone.value, id: profile.value?.id }))
const sourceTarget = computed(() => destination('charts', 'astro', {
  ...context.value, daily: '1', sample: isSample.value ? '1' : undefined,
}))
const annualTarget = computed(() => destination('charts', 'bazi', {
  id: profile.value?.id, chapter: 'annual', year: date.value.slice(0, 4), sample: isSample.value ? '1' : undefined,
}))
let loadProfileRun = 0

async function loadProfiles() {
  const run = ++loadProfileRun
  checking.value = true
  profileIssue.value = ''
  try {
    await restoreIdentity()
    await refreshBirthProfiles()
  } catch (error) {
    if (run === loadProfileRun) profileIssue.value = apiMessage(error)
  } finally {
    if (run === loadProfileRun) checking.value = false
  }
}
onMounted(() => { if (live) void loadProfiles() })
watch(() => identity.value?.id, (next, before) => {
  if (before && next !== before) { selected.value = ''; if (live) void loadProfiles() }
})
watch([date, timezone, profile], () => { selection.value = undefined; natalOpen.value = false; fullEvidence.value = false })
watch(selection, () => { shareIssue.value = '' })

function chooseDate(value: string) {
  if (supportedCalendarDate(value)) date.value = value
}

function useProfile(id: string) {
  sample.value = !id
  selected.value = id
}

function editProfile(id?: string) {
  return openChartProfileEditor(target.value, 'first', useProfile, id)
}

async function askAboutEvent() {
  const day = result.value
  const event = selection.value
  const account = identity.value
  if (!day?.source_revision || !event || !profile.value || !account || account.is_guest || sharing.value) return
  const payload = {
    day: day.day, timezone: day.timezone, profile_id: profile.value.id,
    event: props.query.event, selected_event: event.id, source_revision: day.source_revision,
  }
  const fingerprint = JSON.stringify([account.id, payload])
  if (eventAttempt?.fingerprint !== fingerprint) eventAttempt = { fingerprint, key: requestId() }
  sharing.value = true
  shareIssue.value = ''
  try {
    const record = await performReading('astro-daily', payload, eventAttempt.key, undefined, undefined, account.id)
    if (selection.value !== event || result.value !== day || identity.value?.id !== account.id) return
    selection.value = undefined
    await go(destination('account', 'result', { id: record.id }))
  } catch (cause) {
    if (selection.value !== event) return
    shareIssue.value = apiMessage(cause)
    if (cause instanceof ApiError && cause.code === 'daily_source_changed') {
      await loadProfiles()
      retry()
    }
  } finally {
    sharing.value = false
  }
}
</script>

<template>
  <view class="daily-layout">
    <view class="panel stack daily-panel daily-brief">
      <view class="daily-backdrop" aria-hidden="true">
        <!-- #ifdef H5 -->
        <SceneImage scene="natal" />
        <!-- #endif -->
        <!-- #ifdef MP-WEIXIN -->
        <AppIcon name="chart" class="daily-watermark" />
        <!-- #endif -->
      </view>
      <view class="stack daily-brief-copy">
        <view class="daily-heading">
          <AppIcon name="chart" class="daily-icon" />
          <view class="stack daily-title">
            <text class="gold small">西洋个人行运<text v-if="shown?.sample"> · 公开示例</text></text>
            <text class="panel-head">{{ profile?.name || (inaccessible ? '档案不可用' : checking ? '个人每日' : '伦敦例盘') }} · {{ displayDate(shown?.day || date) }}</text>
          </view>
        </view>
        <text class="muted small">{{ shown?.timezone || timezone }}</text>
        <view v-if="inaccessible && !checking" class="stack">
          <text class="notice">原链接的档案无法读取。可重新选择档案，或先查看公开示例。</text>
          <button v-if="defaultProfile" class="btn" @tap="useProfile(defaultProfile.id)">使用默认档案</button>
          <button class="btn" @tap="sample = true">查看公开示例</button>
        </view>
        <text v-else-if="checking || (pending && !shown)" class="muted" role="status">{{ checking ? '正在读取出生档案…' : '正在计算这一天的相位…' }}</text>
        <view v-if="profileIssue || issue" class="notice stack" role="status">
          <text>{{ profileIssue || issue }}</text>
          <text v-if="offlineExample" class="small">当前展示 2025 年 1 月 1 日的离线公开示例。</text>
          <text v-else-if="result" class="small">当前展示本次会话中已读取的同日结果。</text>
          <button class="link" @tap="profileIssue ? loadProfiles() : retry()">重试读取</button>
        </view>
        <template v-if="shown">
          <text class="daily-theme">{{ shown.editorial.theme }}</text>
          <text class="muted">{{ shown.editorial.focus }}</text>
          <InterpretationPanel v-if="guide" :document="guide" button-only label="深入读当天的个人行运" />
          <button v-if="first" class="daily-lead" @tap="selection = first">
            <text class="gold">{{ aspectTitle(first) }}</text>
            <text v-if="leadMark(first)" class="small">{{ markLabels[leadMark(first).kind] }} {{ clockText(leadMark(first).local) }} · 查看依据</text>
          </button>
          <text v-else-if="shown.facts.natal.planets[0]?.sign" class="gold">可核对本命太阳 · {{ signById(shown.facts.natal.planets[0].sign).name }}</text>
          <text v-if="shown.facts.missing.includes('time')" class="notice">出生时刻待补，目前可查看出生当天的星体黄经范围。</text>
          <text v-else-if="shown.facts.missing.includes('location')" class="notice">出生地待确认，目前可查地心星体相位。</text>
          <text v-else-if="shown.facts.natal.ascendant == null" class="notice">所在地无法用当前宫制核算宫位。可在星盘设置中选择其他宫制。</text>
          <view class="actions">
            <button class="link" @tap="natalOpen = true">{{ shown.facts.natal.mode === 'date' ? '查看星体黄经范围' : '查看来源本命盘' }}</button>
            <NavLink v-if="profile && shown.facts.missing.includes('time')" class="link"
              :to="{ ...sourceTarget, query: { ...sourceTarget.query, field: 'clock' } }">补出生时刻</NavLink>
            <NavLink v-else-if="profile && shown.facts.missing.includes('location')" class="link" :to="{ ...sourceTarget, query: { ...sourceTarget.query, field: 'place' } }">补出生地</NavLink>
          </view>
        </template>
        <view class="daily-periods" aria-label="行运周期">
          <text class="chip selected" aria-current="true">日</text>
          <NavLink v-for="period in periods.slice(1)" :key="period.value" class="chip"
            :to="personalPeriodTarget(period.value, date, timezone, profile?.id, isSample)">{{ period.label }}</NavLink>
        </view>
        <view class="daily-dates" aria-label="日期轨道">
          <button v-for="item in dateRail" :key="item.step" class="chip" :class="{ selected: !item.step }"
            :aria-pressed="!item.step" :disabled="!supportedCalendarDate(item.day)" @tap="chooseDate(item.day)">
            {{ item.step < 0 ? '‹ ' : '' }}{{ item.day.slice(5).replace('-', '/') }}{{ item.step > 0 ? ' ›' : '' }}
          </button>
        </view>
        <DateField :model-value="date" label="自选日期" start="1901-01-01" @update:model-value="chooseDate" />
        <view class="actions">
          <button v-if="!profile && !checking" class="btn" @tap="editProfile()">添加出生档案</button>
          <button class="link" :aria-expanded="settingsOpen" @tap="settingsOpen = !settingsOpen">{{ settingsOpen ? '收起档案与时区' : '档案与时区' }}</button>
        </view>
        <view v-if="settingsOpen" class="stack daily-settings">
          <BirthProfilePicker v-if="savedProfiles.length" :items="savedProfiles" :model-value="profile?.id || ''"
            clearable empty-label="公开示例 · 伦敦" :show-manage="false" compact @update:model-value="useProfile" />
          <view class="daily-zone">
            <view><text class="field-label">分析时区</text><input v-model="zoneDraft" class="field" aria-label="分析时区" maxlength="64" placeholder="Asia/Shanghai" /></view>
            <button class="btn" :disabled="!zoneDraft.trim() || zoneDraft.trim() === timezone" @tap="timezone = zoneDraft.trim()">应用</button>
          </view>
        </view>
      </view>
    </view>

    <view v-if="shown" class="panel stack daily-panel daily-timeline">
      <view class="daily-heading"><AppIcon name="today" class="daily-icon" /><text class="panel-head">当天相位</text></view>
      <text class="muted small">日界按 {{ shown.timezone }} · 容许度 {{ shown.orb_limit }}°</text>
      <template v-if="shown.facts.events.length">
        <button v-for="item in shown.facts.events" :key="item.id" class="daily-event" @tap="selection = item">
          <text>{{ aspectTitle(item) }}</text>
          <view class="daily-marks">
            <text v-for="mark in item.marks" :key="mark.kind + mark.utc" class="daily-mark" :class="'mark-' + mark.kind">
              {{ markLabels[mark.kind] }} {{ clockText(mark.local) }}
            </text>
          </view>
        </button>
      </template>
      <text v-else class="notice">{{ shown.facts.missing.includes('time') ? '补齐出生时刻后可查当天相位。' : '当天覆盖五种主要相位，暂无落在容许度内的相位。' }}</text>
      <button class="link" :aria-expanded="fullEvidence" @tap="fullEvidence = !fullEvidence">{{ fullEvidence ? '收起计算口径' : '查看计算口径' }}</button>
      <view v-if="fullEvidence" class="stack muted small">
        <text>UTC 日界 {{ shown.day_start }} 至 {{ shown.day_end }}，结束点不计入当天。</text>
        <text>相位按行运体与本命体的地心黄经最短角距核验。开始与已过是进出容许度的当地时刻。跨日相位只列本日确认的边界。</text>
        <text>规则 {{ shown.rules_version }} · 本命 {{ shown.ephemeris_version }}</text>
        <text>文字解读独立于星历数值，为占星文化参考 · {{ shown.editorial_version }}</text>
      </view>
    </view>

    <view class="panel stack daily-panel daily-annual">
      <text class="panel-head">八字流年</text>
      <text class="muted small">以立春划分年度，依据原局、大运和流年干支。</text>
      <NavLink class="link" :to="annualTarget">{{ profile ? '查看八字流年' : '查看八字流年例盘' }}</NavLink>
    </view>
  </view>

  <DetailDialog v-if="selection && shown" :title="aspectTitle(selection)" :category="shown.sample ? '公开示例 · 当天相位依据' : '当天相位依据'"
    return-label="返回当天相位" @close="selection = undefined">
    <view class="stack">
      <DailyAspectEvidence :event="selection" :scope="shown" :subject="shown.sample ? '伦敦例盘' : profile?.name || '当前档案'" />
      <text v-if="selection.id === first?.id && shown.editorial.note" class="notice">编辑解读 · {{ shown.editorial.note }} · {{ shown.editorial_version }}</text>
      <text v-if="shareIssue" class="error" role="alert">{{ shareIssue }}</text>
      <view class="actions">
        <button v-if="profile && shown.source_revision" class="btn" :disabled="sharing" @tap="askAboutEvent">
          {{ sharing ? '正在保存相位…' : '带这个相位问 AI' }}
        </button>
        <button class="btn" @tap="selection = undefined; natalOpen = true">打开来源本命盘</button>
        <NavLink class="link" :to="destination('charts', 'transit', {
          date: shown.day, timezone: shown.timezone, id: profile?.id, daily: '1', personal: '1',
          sample: shown.sample ? '1' : undefined, instant: selection.observed_at, event: props.query.event,
          transitFirst: selection.first, transitSecond: selection.second,
          transitAngle: String(selection.angle), transitOrb: String(shown.orb_limit),
        })">在行运盘核对这一刻</NavLink>
      </view>
    </view>
  </DetailDialog>

  <DetailDialog v-if="natalOpen && shown" title="来源本命盘" :category="shown.sample ? '公开示例 · 伦敦' : profile?.name || '出生档案'"
    return-label="返回个人每日" @close="natalOpen = false">
    <view class="stack">
      <NatalSourceFacts :chart="shown.facts.natal" />
      <NavLink class="btn primary" :to="sourceTarget">在星盘工作区打开</NavLink>
    </view>
  </DetailDialog>
</template>

<style scoped>
.daily-layout { display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr); gap: 16px; align-items: start; }
.daily-panel { min-width: 0; border-color: #c49a685c; background: radial-gradient(ellipse at 12% 0%, #5439527a, transparent 64%), #22172f; }
.daily-heading { display: flex; justify-content: flex-start; align-items: center; gap: 9px; }
.daily-icon { width: 31px; height: 31px; flex: none; }
.daily-dates { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 4px; }
.daily-dates .chip { padding: 3px; white-space: nowrap; }
.daily-periods { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 4px; text-align: center; }
.daily-settings { padding-top: 8px; border-top: 1px solid #ba946452; }
.daily-zone { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: end; gap: 6px; }
.daily-zone .btn { padding-inline: 8px; }
.daily-brief { position: relative; overflow: hidden; }
.daily-backdrop { position: absolute; inset: 0 0 auto; height: 122px; pointer-events: none; opacity: .25; }
.daily-backdrop { mask-image: linear-gradient(to bottom, #000, transparent); }
.daily-watermark { position: absolute; right: 24px; width: 112px; height: 112px; opacity: .46; }
.daily-brief-copy { position: relative; }
.daily-title { gap: 3px; }
.daily-theme { color: #ffe0aa; font: 700 clamp(24px, 3vw, 36px)/1.3 var(--serif); }
.daily-lead, .daily-event { display: grid; gap: 6px; width: 100%; margin: 0; padding: 12px; text-align: left; line-height: 1.5; color: var(--text); background: #34243e; border: 1px solid #b8925c58; border-radius: 8px; font-size: 14px; }
.daily-lead:focus-visible, .daily-event:focus-visible { outline: 2px solid #f1c985; }
.daily-marks { display: flex; flex-wrap: wrap; gap: 5px; }
.daily-mark { padding: 2px 5px; font-size: 12px; color: #edd9eb; background: #201729; border-radius: 4px; }
.mark-exact { color: #ffe2a4; border: 1px solid #b9905e80; }
.mark-ended { color: #cfbad5; }
.daily-annual { grid-column: 1 / -1; }
@media (max-width: 950px) {
  .daily-layout { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .daily-brief { grid-row: 1; }
  .daily-timeline { grid-row: 2; }
  .daily-annual { grid-column: auto; }
}

</style>
