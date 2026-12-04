<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import FortuneIndex from './FortuneIndex.vue'
import FortuneCulture from './FortuneCulture.vue'
import SceneImage from '../../components/SceneImage.vue'
import AppIcon from '../../components/AppIcon.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import ResultCardFrame from '../../components/ResultCardFrame.vue'
import { defaultProfile, preferences } from '../../features/account/state'
import { calendarDay } from '../../features/calendar/calendar'
import { events, happensOn, refreshCalendarEvents } from '../../features/calendar/events'
import { todayActivation, todayClock } from '../../features/calendar/todayClock'
import { useTodaySubject } from '../../features/calendar/todaySubject'
import FortuneSignPicker from '../../features/catalog/FortuneSignPicker.vue'
import { useCalendarStatus, useFortunePeriod, type FortunePeriod } from '../../features/catalog/remote'
import ZodiacBadge from '../../features/catalog/ZodiacBadge.vue'
import { personalDayTarget, usePersonalDaily } from '../../features/charts/personalDaily'
import { useDailyTarot } from '../../features/divination/dailyTarot'
import TarotCardArt from '../../features/divination/TarotCardArt.vue'
import { identity, live } from '../../shared/api'
import { destination } from '../../shared/navigation'
import { displayDate } from '../../shared/storage'

const { sign, personal, subject, chooseSign, togglePersonal } = useTodaySubject()
const showSigns = ref(false)
const { day: tarotDay, daily, record: dailyRecord, action: dailyAction,
  loading: tarotLoading, error: tarotError, reload: reloadTarot } = useDailyTarot()
const day = computed(() => todayClock.value.day)
const localDay = computed(() => calendarDay(day.value))
const { result: calendar, loading: calendarLoading, failed: calendarFailed, retry: reloadCalendar } = useCalendarStatus(day, true)
const { result: fortune, loading: fortuneLoading, failed: fortuneFailed, retry: reloadFortune } = useFortunePeriod(sign, day, ref<FortunePeriod>('today'))
const eventLoading = ref(false)
const eventFailed = ref(false)
const eventRetry = ref(0)
const member = computed(() => !live || (!!identity.value && !identity.value.is_guest))
const dayEvents = computed(() => member.value ? events.state.value.filter(item => happensOn(item, day.value)) : [])
const visibleEvents = computed(() => dayEvents.value.slice(0, 3))
const calendarTarget = computed(() => destination('today', 'calendar', { date: day.value, timezone: todayClock.value.timezone }))
const skyHighlight = computed(() => calendar.value?.events?.find(item => item.kind === 'term' || item.kind === 'phase')
  || calendar.value?.events?.[0])
const skyTarget = computed(() => destination('today', 'star', {
  date: day.value, timezone: todayClock.value.timezone, event: skyHighlight.value?.id,
}))
const dailyCard = computed(() => daily.value?.cards?.[0])
const tarotState = computed(() => tarotError.value ? 'error' : dailyRecord.value ? 'success' : tarotLoading.value ? 'loading' : undefined)
const readingTarget = computed(() => destination('divination', 'daily'))
const personalZone = computed(() => todayClock.value.timezone)
const dailyProfile = usePersonalDaily(day, personalZone, defaultProfile, personal)
const { result: personalResult, issue: personalIssue, retry: retryPersonal } = dailyProfile
const dailyFortuneTarget = computed(() => personalDayTarget(day.value, personalZone.value, defaultProfile.value?.id))
const personalExample = computed(() => personalDayTarget(day.value, personalZone.value, undefined, true))
const zodiacFortuneTarget = computed(() => destination('today', 'fortune', {
  sign: sign.value.id, date: day.value, timezone: todayClock.value.timezone,
}))

function selectSign(id: string) {
  showSigns.value = false
  chooseSign(id)
}

watch([() => identity.value?.id, todayActivation, eventRetry], ([owner], _old, onCleanup) => {
  eventFailed.value = false
  eventLoading.value = Boolean(live && owner && member.value)
  if (!eventLoading.value) return
  let active = true
  onCleanup(() => { active = false })
  void refreshCalendarEvents()
    .catch(() => { if (active) eventFailed.value = true })
    .finally(() => { if (active) eventLoading.value = false })
}, { immediate: true })
</script>

<template>
  <view class="stack today-overview">
    <view class="panel reading-panel stack today-theme">
      <view class="today-art" aria-hidden="true"><SceneImage scene="today" priority /></view>
      <view class="today-date-copy">
        <text class="today-date-main">{{ displayDate(day) }} · {{ localDay.weekday }}</text>
      </view>
      <view class="today-person">
        <AppIcon v-if="personal" name="personal" class="today-person-icon" />
        <ZodiacBadge v-else :sign="sign" contrast />
        <text class="panel-head">{{ subject }}</text>
      </view>
      <text v-if="personal" class="theme-copy">{{ personalResult?.editorial.focus || personalIssue || '正在读取当天行动…' }}</text>
      <text v-else class="theme-copy">{{ fortune?.action || fortune?.summary || sign.prompt }}</text>
      <view class="actions today-primary">
        <NavLink class="btn primary" :to="personal ? dailyFortuneTarget : zodiacFortuneTarget">查看今日解读</NavLink>
        <text v-if="personal" class="gold small">西洋个人行运</text>
        <text v-else-if="fortuneLoading" class="muted small" role="status">正在读取今日稿</text>
        <text v-else-if="fortune?.availability === 'published'" class="gold small">今日编辑稿</text>
        <text v-else class="muted small">{{ fortuneFailed ? '暂用星座图鉴' : live ? '今日暂无稿 · 星座图鉴' : '星座图鉴' }}</text>
      </view>
      <FortuneIndex v-if="personal && personalResult?.index" :index="personalResult.index" />
      <FortuneCulture :items="personal ? personalResult?.cultural || {} : fortune?.cultural || {}" />
      <view class="actions today-subjects">
        <button class="btn today-switch" aria-haspopup="dialog" role="button" tabindex="0"
          @tap="showSigns = true" @keydown.enter.prevent="showSigns = true">选择星座</button>
        <button v-if="defaultProfile" class="btn today-switch" role="button" tabindex="0"
          @tap="togglePersonal" @keydown.enter.prevent="togglePersonal">{{ personal ? '切回星座' : '切到我的行运' }}</button>
        <NavLink v-else class="link" :to="personalExample">个人行运示例</NavLink>
        <button v-if="personal && personalIssue" class="link" @tap="retryPersonal">重试读取</button>
        <button v-if="!personal && fortuneFailed" class="link" @tap="reloadFortune">重试读取</button>
      </view>
    </view>

    <view class="overview-grid">
      <view class="today-tarot">
        <ResultCardFrame title="每日塔罗" :date="displayDate(tarotDay)" :state="tarotState">
          <template #media>
            <TarotCardArt :index="dailyCard?.index" :reversed="dailyCard?.reversed" decorative lazy />
          </template>
          <text v-if="dailyRecord" class="gold daily-card-name">{{ dailyRecord.summary }}</text>
          <text v-else-if="tarotLoading" class="muted small">正在查找今天的日签。</text>
          <text v-else-if="!tarotError" class="muted small">每天翻开一张，当天随时回看。</text>
          <view v-if="tarotError" class="stack daily-failure">
            <text class="muted small">{{ dailyRecord ? '当前显示 ' + displayDate(tarotDay) + ' 的日签缓存。' : '暂时无法读取日签。' }}</text>
            <button class="link" @tap="reloadTarot">重试读取</button>
          </view>
          <view class="actions"><NavLink class="btn" :to="readingTarget">{{ dailyAction }}</NavLink></view>
        </ResultCardFrame>
      </view>

      <view class="panel stack overview-panel today-sky">
        <view class="today-module-head">
          <AppIcon name="today" class="today-module-icon" />
          <text class="panel-head">今日星象与历法</text>
        </view>
        <NavLink v-if="skyHighlight" class="row-link" :to="skyTarget">
          <text>{{ skyHighlight.name }}</text><text class="gold">{{ skyHighlight.local.slice(11, 16) }}</text>
        </NavLink>
        <view class="today-sky-facts">
          <view class="stack today-fact"><text class="muted small">月相</text><text class="gold">{{ calendar?.moon_phase?.name || localDay.moon }}</text></view>
          <view class="stack today-fact"><text class="muted small">节气</text><text class="gold">{{ calendar?.solar_term || localDay.season }}</text></view>
        </view>
        <text v-if="calendarLoading" class="muted small" role="status">正在读取历法…</text>
        <text v-else class="muted small">{{ calendar?.moon_phase ? '月相按当地中午计算' : '月相为根据农历日期估计' }}</text>
        <view v-if="calendarFailed" class="actions"><text class="muted small">当前显示基础历法。</text><button class="link" @tap="reloadCalendar">重试读取</button></view>
        <view class="actions"><NavLink class="btn" :to="calendarTarget">查看完整历法</NavLink><NavLink class="link" :to="destination('charts', 'transit', { ...skyTarget.query, from: 'today-sky' })">查看实时天象</NavLink></view>
      </view>

      <view class="panel stack overview-panel today-events">
        <view class="today-module-head">
          <AppIcon name="note" class="today-module-icon" />
          <text class="panel-head">我的事件</text>
        </view>
        <text v-if="!member" class="muted small">登录后查看今天的私人事件。</text>
        <template v-else>
          <text v-if="eventLoading && !dayEvents.length" class="muted small" role="status">正在同步个人事件…</text>
          <text v-else-if="!dayEvents.length && !eventFailed" class="muted small">今天没有个人事件。</text>
          <NavLink v-for="event in visibleEvents" :key="event.id" class="row-link today-event-row" :to="destination('account', 'event-edit', { id: event.id })">
            <text>{{ event.title }}</text><text v-if="preferences.state.value.reminders && event.reminder" class="gold small event-label">今日提醒</text>
          </NavLink>
          <view v-if="eventFailed" class="actions"><text class="muted small">个人事件暂时无法同步。</text><button class="link" @tap="eventRetry++">重试同步</button></view>
        </template>
        <view class="actions">
          <NavLink v-if="member" class="btn" :to="destination('account', 'events')">{{ dayEvents.length > visibleEvents.length ? '查看全部事件' : '管理私人事件' }}</NavLink>
          <NavLink v-else class="btn" :to="destination('login')">登录</NavLink>
          <NavLink class="link" :to="destination('account', 'journal-edit', { date: day })">写今天的日记</NavLink>
        </view>
      </view>
    </view>
    <view class="actions today-tools">
      <NavLink class="btn" :to="destination('today', 'almanac', { date: day })">万年历与老黄历</NavLink>
      <NavLink class="btn" :to="destination('today', 'auspicious', { date: day })">传统择吉</NavLink>
    </view>
  </view>
  <DetailDialog v-if="showSigns" title="选择星座" category="今日" return-label="返回今日" @close="showSigns = false">
    <FortuneSignPicker :selected="sign.id" grid compact @select="selectSign" />
  </DetailDialog>
</template>

<style scoped>
.today-overview { gap: 17px; }
.overview-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 17px; align-items: start; }
.overview-panel { border-color: #c49a685c; background: radial-gradient(ellipse at 12% 0%, #5439527a, transparent 63%), linear-gradient(138deg, #2b1d37ef, #1b1326de); box-shadow: inset 0 1px #e5cba31f, 0 14px 30px #0e08164f; }
.today-date-main { color: var(--gold); font-size: .95em; }
.today-person { display: flex; align-items: center; gap: 8px; min-width: 0; }
.today-person-icon { width: 28px; height: 28px; }
.today-primary { gap: 8px 12px; }
.today-subjects { padding-top: 6px; border-top: 1px solid var(--gilt-edge); }
.today-switch { min-height: 44px; }
.today-module-head { display: flex; align-items: center; gap: 11px; min-width: 0; }
.today-module-icon { flex: 0 0 37px; width: 37px; height: 37px; }
.theme-copy { color: var(--text); font: 600 clamp(19px, 2.2vw, 27px)/1.55 var(--serif); }
.daily-card-name { font: 650 17px/1.35 var(--serif); }
.daily-failure { gap: 4px; }
.today-sky-facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }
.today-fact { gap: 4px; padding: 12px; border: 1px solid #b9936a36; border-radius: 8px; background: #1c142b9c; }
.today-event-row { gap: 8px; }
.event-label { white-space: nowrap; }
@media (max-width: 767px) {
  .overview-grid { grid-template-columns: minmax(0, 1fr); gap: 13px; }
}

.today-theme { position:relative; overflow:hidden; isolation:isolate; }
.today-art { position:absolute; z-index:-1; inset:0 0 auto auto; height:120px; width:min(66%,670px); background:#23172d; }
.today-art::after { position:absolute; inset:0; content:''; background:linear-gradient(90deg,#291c36,transparent 90%),linear-gradient(0deg,#291c36,transparent 72%); }
@media (max-width:767px) { .today-art { height:108px; width:75%; } }
</style>
