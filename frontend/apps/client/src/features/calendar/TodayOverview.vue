<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import NavLink from '../../components/NavLink.vue'
import ResultCardFrame from '../../components/ResultCardFrame.vue'
import SelectField from '../../components/SelectField.vue'
import { defaultProfile, preferences } from '../../features/account/state'
import { calendarDay } from '../../features/calendar/calendar'
import { events, happensOn, refreshCalendarEvents } from '../../features/calendar/events'
import { todayActivation, todayClock } from '../../features/calendar/todayClock'
import { todaySignOptions, useTodaySubject } from '../../features/calendar/todaySubject'
import { useCalendarStatus, useFortunePeriod, type FortunePeriod } from '../../features/catalog/remote'
import ZodiacBadge from '../../features/catalog/ZodiacBadge.vue'
import { aspectTitle, clockText, leadMark, markLabels, personalDayTarget, usePersonalDaily } from '../../features/charts/personalDaily'
import { useDailyTarot } from '../../features/divination/dailyTarot'
import TarotCardArt from '../../features/divination/TarotCardArt.vue'
import { identity, live } from '../../shared/api'
import { destination } from '../../shared/navigation'
import { displayDate } from '../../shared/storage'

const { sign, personal, chooseSign, togglePersonal } = useTodaySubject()
const { day, daily, loading: tarotLoading, error: tarotError, reload: reloadTarot } = useDailyTarot()
const localDay = computed(() => calendarDay(day.value))
const { result: calendar, loading: calendarLoading, failed: calendarFailed, retry: reloadCalendar } = useCalendarStatus(day)
const { result: fortune, loading: fortuneLoading, failed: fortuneFailed, retry: reloadFortune } = useFortunePeriod(sign, day, ref<FortunePeriod>('today'))
const eventLoading = ref(false)
const eventFailed = ref(false)
const eventRetry = ref(0)
const member = computed(() => !live || (!!identity.value && !identity.value.is_guest))
const dayEvents = computed(() => member.value ? events.state.value.filter(item => happensOn(item, day.value)) : [])
const visibleEvents = computed(() => dayEvents.value.slice(0, 3))
const calendarTarget = computed(() => destination('today', 'calendar', { date: day.value, timezone: todayClock.value.timezone }))
const dailyCard = computed(() => daily.value?.cards?.[0])
const tarotState = computed(() => tarotError.value ? 'error' : daily.value ? 'success' : tarotLoading.value ? 'loading' : undefined)
const readingTarget = computed(() => destination('divination', 'daily'))
const personalZone = computed(() => todayClock.value.timezone)
const dailyProfile = usePersonalDaily(day, personalZone, defaultProfile, personal)
const { result: personalResult, issue: personalIssue, retry: retryPersonal } = dailyProfile
const personalEvent = computed(() => personalResult.value?.facts.events[0])
const personalMark = computed(() => personalEvent.value && leadMark(personalEvent.value))
const dailyFortuneTarget = computed(() => personalDayTarget(day.value, personalZone.value, defaultProfile.value?.id))
const zodiacFortuneTarget = computed(() => destination('today', 'fortune', {
  sign: sign.value.id, date: day.value, timezone: todayClock.value.timezone,
}))
const annualTarget = computed(() => destination('charts', 'bazi', {
  chapter: 'annual', year: day.value.slice(0, 4), id: defaultProfile.value?.id, sample: defaultProfile.value ? undefined : '1',
}))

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
    <view class="panel overview-panel today-datebar">
      <view class="today-date-copy">
        <text class="today-date-main">{{ displayDate(day) }} · {{ localDay.weekday }}</text>
        <text class="muted small">{{ calendar?.lunar.label || localDay.lunar }} · {{ todayClock.timezone }}</text>
      </view>
      <view class="today-picker"><SelectField label="选择星座" :model-value="sign.id" :options="todaySignOptions" @update:model-value="chooseSign" /></view>
      <button class="btn today-subject" @tap="togglePersonal">{{ personal ? '切回星座今日' : '个人每日' }}</button>
    </view>

    <view class="overview-grid">
      <view class="panel stack overview-panel today-theme">
        <view class="today-module-head">
          <AppIcon v-if="personal" name="chart" class="today-module-icon" />
          <ZodiacBadge v-else :sign="sign" small />
          <view class="stack today-module-title">
            <text class="panel-head">{{ personal ? defaultProfile?.name + ' · 个人每日' : sign.name + ' · 星座今日' }}</text>
            <text v-if="!personal && !fortuneLoading" class="gold small">{{ fortune?.availability === 'published' ? '今日编辑稿' : '星座图鉴 · 常驻内容' }}</text>
          </view>
        </view>
        <template v-if="personal">
          <text class="gold small">西洋个人行运 · {{ personalZone }}</text>
          <text class="theme-copy">{{ personalResult?.editorial.theme || personalIssue || '正在读取当天主题…' }}</text>
          <text v-if="personalEvent && personalMark" class="muted small">{{ aspectTitle(personalEvent) }} · {{ markLabels[personalMark.kind] }} {{ clockText(personalMark.local) }}</text>
          <view class="actions">
            <NavLink class="btn primary" :to="dailyFortuneTarget">查看当天相位</NavLink>
            <button v-if="personalIssue" class="link" @tap="retryPersonal">重试读取</button>
            <NavLink class="link" :to="annualTarget">查看八字流年</NavLink>
          </view>
        </template>
        <template v-else>
          <text v-if="fortuneLoading" class="muted" role="status">正在读取今日主题…</text>
          <text v-else class="theme-copy">{{ fortune?.summary || sign.prompt }}</text>
          <text v-if="live && !fortuneLoading && !fortuneFailed && fortune?.availability !== 'published'" class="muted small">今日暂无发布稿。</text>
          <view v-if="fortuneFailed" class="actions"><text class="muted small">今日内容暂时无法读取。</text><button class="link" @tap="reloadFortune">重试</button></view>
          <view class="actions"><NavLink class="btn" :to="zodiacFortuneTarget">查看星座运势</NavLink>
            <NavLink class="link" :to="dailyFortuneTarget">{{ defaultProfile ? '查看个人每日' : '查看个人每日示例' }}</NavLink>
            <NavLink class="link" :to="annualTarget">{{ defaultProfile ? '查看八字流年' : '查看八字流年例盘' }}</NavLink></view>
        </template>
      </view>

      <view class="today-tarot">
        <ResultCardFrame title="每日塔罗" :date="displayDate(day)" :state="tarotState">
          <template #media>
            <TarotCardArt :index="dailyCard?.index" :reversed="dailyCard?.reversed" decorative lazy />
          </template>
          <text v-if="daily" class="gold daily-card-name">{{ daily.summary }}</text>
          <text v-else-if="tarotLoading" class="muted small">正在查找今天的日签。</text>
          <text v-else-if="!tarotError" class="muted small">每天翻开一张，当天随时回看。</text>
          <view v-if="tarotError" class="stack daily-failure">
            <text class="muted small">{{ daily ? '当前显示已保存的日签。' : '暂时无法读取日签。' }}</text>
            <button class="link" @tap="reloadTarot">重试读取</button>
          </view>
          <view class="actions"><NavLink class="btn primary" :to="readingTarget">{{ daily ? '回看今日塔罗' : tarotLoading || tarotError ? '打开每日塔罗' : '翻开今日塔罗' }}</NavLink></view>
        </ResultCardFrame>
      </view>

      <view class="panel stack overview-panel today-sky">
        <view class="today-module-head">
          <AppIcon name="today" class="today-module-icon" />
          <text class="panel-head">今日星象与历法</text>
        </view>
        <view class="today-sky-facts">
          <view class="stack today-fact"><text class="muted small">月相</text><text class="gold">{{ calendar?.moon_phase?.name || localDay.moon }}</text></view>
          <view class="stack today-fact"><text class="muted small">节气</text><text class="gold">{{ calendar?.solar_term || localDay.season }}</text></view>
        </view>
        <text v-if="calendarLoading" class="muted small" role="status">正在读取历法…</text>
        <text v-else class="muted small">{{ calendar?.moon_phase ? '月相按当地中午计算' : '月相为根据农历日期估计' }}</text>
        <view v-if="calendarFailed" class="actions"><text class="muted small">当前显示基础历法。</text><button class="link" @tap="reloadCalendar">重试读取</button></view>
        <view class="actions"><NavLink class="btn" :to="calendarTarget">查看完整历法</NavLink><NavLink class="link" :to="destination('charts', 'transit')">查看实时天象</NavLink></view>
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
</template>

<style scoped>
.today-overview { gap: 17px; }
.overview-grid { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); grid-template-areas: "theme sky" "tarot events"; gap: 17px; align-items: start; }
.overview-panel { border-color: #c49a685c; background: radial-gradient(ellipse at 12% 0%, #5439527a, transparent 63%), linear-gradient(138deg, #2b1d37ef, #1b1326de); box-shadow: inset 0 1px #e5cba31f, 0 14px 30px #0e08164f; }
.today-datebar { display: grid; grid-template-columns: minmax(0, 1fr) minmax(160px, 230px) auto; gap: 14px; align-items: end; }
.today-date-copy { min-height: 47px; display: grid; align-content: center; gap: 4px; }
.today-date-main { color: #f4d8a0; font: 700 clamp(21px, 3vw, 30px)/1.25 var(--serif); text-shadow: 0 2px 8px #140d20; }
.today-theme { grid-area: theme; }
.today-tarot { grid-area: tarot; }
.today-sky { grid-area: sky; }
.today-events { grid-area: events; }
.today-module-head { display: flex; align-items: center; gap: 11px; min-width: 0; }
.today-module-icon { flex: 0 0 37px; width: 37px; height: 37px; }
.today-module-title { gap: 4px; }
.theme-copy { line-height: 1.75; }
.daily-card-name { font: 650 17px/1.35 var(--serif); }
.daily-failure { gap: 4px; }
.today-sky-facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }
.today-fact { gap: 4px; padding: 12px; border: 1px solid #b9936a36; border-radius: 8px; background: #1c142b9c; }
.today-event-row { gap: 8px; }
.event-label { white-space: nowrap; }
@media (max-width: 767px) {
  .overview-grid { grid-template-columns: minmax(0, 1fr); grid-template-areas: "theme" "tarot" "sky" "events"; gap: 13px; }
  .today-datebar { grid-template-columns: minmax(0, 1fr) auto; gap: 9px; }
  .today-date-copy { grid-column: 1 / -1; }
}
</style>
