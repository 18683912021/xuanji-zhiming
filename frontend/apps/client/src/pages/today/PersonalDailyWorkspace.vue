<script setup lang="ts">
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
import { todayClock } from '../../features/calendar/todayClock'
import { supportedCalendarDate } from '../../features/calendar/calendar'
import { placePrecision } from '../../features/charts/chartBirth'
import { degreeText } from '../../features/charts/astro'
import {
  aspectTitle, clockText, leadMark, markLabels, personalDayTarget, phaseLabels, usePersonalDaily,
  type DailyAspect, type PersonalDaily,
} from '../../features/charts/personalDaily'
import { periods, personalPeriodTarget } from '../../features/charts/personalPeriod'
import exampleData from '../../features/charts/personalDailyExample.json'
import { apiMessage, identity, live, restoreIdentity } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'
import { displayDate, offsetDate } from '../../shared/storage'
import { signById } from '../../features/catalog/zodiac'

const props = defineProps<{ query: Query }>()
const date = ref(supportedCalendarDate(props.query.date) ? props.query.date : todayClock.value.day)
const timezone = ref(props.query.timezone || todayClock.value.timezone)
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
const natalOpen = ref(false)
const fullEvidence = ref(false)
const isSample = computed(() => !profile.value)
const dateRail = computed(() => [-1, 0, 1].map(step => ({ step, day: offsetDate(date.value, step) })))
const target = computed(() => personalDayTarget(date.value, timezone.value, profile.value?.id))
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

function chooseDate(value: string) {
  if (supportedCalendarDate(value)) date.value = value
}

function useProfile(id: string) {
  sample.value = false
  selected.value = id
}

function editProfile(id?: string) {
  return openChartProfileEditor(target.value, 'first', useProfile, id)
}
</script>

<template>
  <view class="daily-layout">
    <view class="panel stack daily-panel daily-controls">
      <BirthProfilePicker v-if="savedProfiles.length" :items="savedProfiles" :model-value="profile?.id || ''"
        :clearable="isSample" :show-manage="false" compact @update:model-value="useProfile" />
      <view v-else class="row daily-control-label">
        <AppIcon name="user" class="daily-icon" /><text>{{ checking ? '正在读取档案' : '公开示例 · 伦敦' }}</text>
      </view>
      <view class="daily-dates" aria-label="行运周期">
        <NavLink v-for="period in periods.slice(1)" :key="period.value" class="chip"
          :to="personalPeriodTarget(period.value, date, timezone, profile?.id, isSample)">{{ period.label }}行运</NavLink>
      </view>
      <view class="daily-dates" aria-label="日期轨道">
        <button v-for="item in dateRail" :key="item.step" class="chip" :class="{ selected: !item.step }"
          :aria-pressed="!item.step" :disabled="!supportedCalendarDate(item.day)" @tap="chooseDate(item.day)">
          {{ item.step < 0 ? '‹ ' : '' }}{{ item.day.slice(5).replace('-', '/') }}{{ item.step > 0 ? ' ›' : '' }}
        </button>
      </view>
      <DateField :model-value="date" label="自选日期" start="1901-01-01" @update:model-value="chooseDate" />
      <view class="daily-zone">
        <view><text class="field-label">分析时区</text><input v-model="zoneDraft" class="field" maxlength="64" placeholder="Asia/Shanghai" /></view>
        <button class="btn" :disabled="!zoneDraft.trim() || zoneDraft.trim() === timezone" @tap="timezone = zoneDraft.trim()">应用</button>
      </view>
      <button v-if="!profile && !checking" class="btn" @tap="editProfile()">添加出生档案</button>
    </view>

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
            <text class="gold small">西洋个人行运<text v-if="isSample"> · 公开示例</text></text>
            <text class="panel-head">{{ profile?.name || (inaccessible ? '档案不可用' : '伦敦例盘') }} · 个人每日</text>
          </view>
        </view>
        <text class="muted small">{{ displayDate(shown?.day || date) }} · {{ shown?.timezone || timezone }}</text>
        <view v-if="inaccessible && !checking" class="stack">
          <text class="notice">原链接的档案无法读取。可重新选择档案，或先查看公开示例。</text>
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
          <button v-if="first" class="daily-lead" @tap="selection = first">
            <text class="gold">{{ aspectTitle(first) }}</text>
            <text v-if="leadMark(first)" class="small">{{ markLabels[leadMark(first).kind] }} {{ clockText(leadMark(first).local) }} · 查看依据</text>
          </button>
          <text v-else-if="shown.facts.natal.planets[0]?.sign" class="gold">可核对本命太阳 · {{ signById(shown.facts.natal.planets[0].sign).name }}</text>
          <text v-if="shown.facts.missing.includes('time')" class="notice">缺出生时刻。可查看出生当日的黄经范围。精确行运、宫位及四轴隐藏。</text>
          <text v-else-if="shown.facts.missing.includes('location')" class="notice">缺可用出生地坐标。可核对地心星体相位。宫位、四轴和依赖位置的主题隐藏。</text>
          <text v-else-if="shown.facts.natal.ascendant == null" class="notice">所在地无法用当前宫制核算宫位。可在星盘设置中选择其他宫制。</text>
          <view class="actions">
            <button class="btn" @tap="natalOpen = true">打开来源本命盘</button>
            <NavLink v-if="profile && shown.facts.missing.includes('time')" class="link"
              :to="{ ...sourceTarget, query: { ...sourceTarget.query, field: 'clock' } }">补出生时刻</NavLink>
            <NavLink v-else-if="profile && shown.facts.missing.includes('location')" class="link" :to="{ ...sourceTarget, query: { ...sourceTarget.query, field: 'place' } }">补出生地</NavLink>
          </view>
        </template>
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
      <text v-else class="notice">{{ shown.facts.missing.includes('time') ? '补齐出生时刻后可查当天相位。' : '这一天暂无可用相位。可以查看自己的日程，或切换到其他日期。' }}</text>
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

  <DetailDialog v-if="selection && shown" :title="aspectTitle(selection)" category="当天相位依据"
    return-label="返回当天相位" side @close="selection = undefined">
    <view class="stack">
      <text class="gold">标准角 {{ selection.angle }}° · 实测角距 {{ selection.separation?.toFixed(6) }}°</text>
      <text>行运体黄经 {{ degreeText(selection.transit_longitude, 6) }} · 本命体黄经 {{ degreeText(selection.natal_longitude, 6) }}</text>
      <text>偏差 {{ selection.orb.toFixed(6) }}° · 容许度 {{ shown.orb_limit }}°</text>
      <text>取样 {{ clockText(selection.observed_local) }} · {{ phaseLabels[selection.phase] }} · {{ shown.timezone }}</text>
      <text v-for="mark in selection.marks" :key="mark.kind + mark.utc" class="muted small">
        {{ markLabels[mark.kind] }} {{ clockText(mark.local) }} · UTC {{ mark.utc.slice(0, 19).replace('T', ' ') }}
      </text>
      <text v-if="selection.id === first?.id && shown.editorial.note" class="notice">占星解读 · {{ shown.editorial.note }}</text>
      <view class="actions">
        <button class="btn" @tap="selection = undefined; natalOpen = true">打开来源本命盘</button>
        <NavLink class="link" :to="destination('charts', 'transit', {
          date: shown.day, timezone: shown.timezone, id: profile?.id, daily: '1', personal: '1',
          sample: shown.sample ? '1' : undefined, instant: selection.observed_at,
        })">在行运盘核对这一刻</NavLink>
      </view>
    </view>
  </DetailDialog>

  <DetailDialog v-if="natalOpen && shown" title="来源本命盘" :category="shown.sample ? '公开示例 · 伦敦' : profile?.name || '出生档案'"
    return-label="返回个人每日" side @close="natalOpen = false">
    <view class="stack">
      <text class="gold">{{ shown.facts.natal.local_date }} · {{ shown.facts.natal.timezone }} · 回归黄道</text>
      <text v-if="shown.facts.natal.utc" class="muted small">出生 UTC {{ shown.facts.natal.utc }}</text>
      <text v-else class="muted small">出生 UTC 范围 {{ shown.facts.natal.utc_start }} 至 {{ shown.facts.natal.utc_end }}</text>
      <text v-if="shown.facts.natal.place_source" class="muted small">{{ placePrecision(shown.facts.natal.place_source) }}</text>
      <text v-if="shown.facts.natal.ascendant != null && shown.facts.natal.midheaven != null" class="gold small">
        上升 {{ degreeText(shown.facts.natal.ascendant, 4) }} · 天顶 {{ degreeText(shown.facts.natal.midheaven, 4) }}
      </text>
      <view v-for="body in shown.facts.natal.planets" :key="body.id" class="row daily-natal-row">
        <text>{{ body.name }}</text>
        <text v-if="body.longitude != null">{{ degreeText(body.longitude, 6) }}<text v-if="body.house"> · 第 {{ body.house }} 宫</text></text>
        <text v-else-if="body.range">{{ degreeText(body.range.from, 4) }} 至 {{ degreeText(body.range.to, 4) }}{{ body.range.wraps_zero ? ' · 跨 0°' : '' }}</text>
      </view>
      <NavLink class="btn primary" :to="sourceTarget">在星盘工作区打开</NavLink>
    </view>
  </DetailDialog>
</template>

<style scoped>
.daily-layout { display: grid; grid-template-columns: minmax(200px, .7fr) minmax(0, 1.35fr) minmax(240px, 1fr); gap: 16px; align-items: start; }
.daily-panel { min-width: 0; border-color: #c49a685c; background: radial-gradient(ellipse at 12% 0%, #5439527a, transparent 64%), #22172f; }
.daily-control-label, .daily-heading { display: flex; justify-content: flex-start; align-items: center; gap: 9px; }
.daily-icon { width: 31px; height: 31px; flex: none; }
.daily-dates { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 4px; }
.daily-dates .chip { padding: 3px; white-space: nowrap; }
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
.daily-natal-row { border-bottom: 1px solid #b8925c40; padding-bottom: 5px; }
.daily-annual { grid-column: 2 / -1; }
@media (max-width: 950px) {
  .daily-layout { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .daily-brief { grid-row: 1; }
  .daily-timeline { grid-row: 2; }
  .daily-controls { grid-template-columns: 1fr 1fr; }
  .daily-controls .daily-control-label, .daily-controls .daily-zone, .daily-controls > .btn { grid-column: 1 / -1; }
  .daily-annual { grid-column: auto; }
}

/* #ifdef H5 */
@media (min-width: 768px) {
  .daily-layout { grid-template-columns: minmax(225px, .8fr) minmax(0, 2fr); gap: 18px; }
  .daily-controls { grid-column: 1; grid-row: 1 / span 3; grid-template-columns: minmax(0, 1fr); }
  .daily-brief { grid-row: 1; }
  .daily-brief { grid-column: 2; } .daily-timeline { grid-column: 2; } .daily-annual { grid-column: 2; }
}
/* #endif */
</style>
