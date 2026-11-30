<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import DateField from '../../components/DateField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import MansionDetail from '../../features/charts/MansionDetail.vue'
import { mansions } from '../../features/charts/mansions'
import SelectField from '../../components/SelectField.vue'
import AlmanacPanel from '../../features/calendar/AlmanacPanel.vue'
import MoonDisk from '../../features/calendar/MoonDisk.vue'
import { astronomicalEventDate, calendarSelection, dateInZone, fetchCalendarDetail, fetchCalendarMonth, validZone, zoneOptions,
  type AstronomicalEvent, type CalendarDetail, type CalendarMonth } from '../../features/calendar/astronomy'
import { calendarDay, monthDays, monthOffset, supportedCalendarDate } from '../../features/calendar/calendar'
import { events, happensOn } from '../../features/calendar/events'
import { isFavorited, toggleFavorite } from '../../features/account/favorites'
import { apiMessage, live } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'
import { displayDate } from '../../shared/storage'

const props = defineProps<{ mode: 'calendar' | 'star' | 'perpetual' | 'almanac'; query: Query }>()
const previous = calendarSelection.state.value
const requestedZone = props.query.timezone || props.query.tz || previous.timezone
const timezone = ref(validZone(requestedZone) ? requestedZone : 'Asia/Shanghai')
const referenced = ref(props.query.event || props.query.eventId)
const eventDate = astronomicalEventDate(referenced.value, timezone.value)
const requestedDate = supportedCalendarDate(eventDate) ? eventDate : props.query.date
const date = ref(supportedCalendarDate(requestedDate) ? requestedDate :
  supportedCalendarDate(previous.date) ? previous.date : dateInZone(timezone.value))
const month = computed(() => date.value.slice(0, 7) + '-01')
const gridMode = computed(() => props.mode === 'calendar' || props.mode === 'perpetual')
const options = computed(() => zoneOptions.some(item => item.value === timezone.value) ? zoneOptions :
  [...zoneOptions, { value: timezone.value, label: timezone.value }])
const loadedMonth = shallowRef<CalendarMonth>()
const detail = shallowRef<CalendarDetail>()
const monthError = ref('')
const dayError = ref('')
const loadingDay = ref(false)
const loadingMonth = ref(false)
const retryMonth = ref(0)
const retryDay = ref(0)
const opened = ref<AstronomicalEvent>()

watch([date, timezone], ([current, zone]) => calendarSelection.write({ date: current, timezone: zone }), { immediate: true })
watch([month, timezone, gridMode, retryMonth], ([value, zone, show], _previous, onCleanup) => {
  loadedMonth.value = undefined
  monthError.value = ''
  if (!live || !show) return
  loadingMonth.value = true
  let active = true
  onCleanup(() => { active = false })
  void fetchCalendarMonth(value, zone)
    .then(data => { if (active) loadedMonth.value = data })
    .catch(cause => { if (active) monthError.value = apiMessage(cause) })
    .finally(() => { if (active) loadingMonth.value = false })
}, { immediate: true })
watch([date, timezone, retryDay], ([value, zone], _previous, onCleanup) => {
  detail.value = undefined
  dayError.value = ''
  if (!live) return
  loadingDay.value = true
  let active = true
  onCleanup(() => { active = false })
  void fetchCalendarDetail(value, zone)
    .then(data => { if (active) detail.value = data })
    .catch(cause => { if (active) dayError.value = apiMessage(cause) })
    .finally(() => { if (active) loadingDay.value = false })
}, { immediate: true })

const local = computed(() => calendarDay(date.value))
const dailyMansion = computed(() => mansions.find(item => item.id === (detail.value?.mansion?.name || local.value.mansion)))
const mansionOpen = ref(false)
const observed = computed(() => detail.value?.events || loadedMonth.value?.events.filter(item => item.date === date.value) || [])
const privateEvents = computed(() => events.state.value.filter(item => happensOn(item, date.value)))
const monthEvents = computed(() => {
  const indexed = new Map<string, AstronomicalEvent[]>()
  for (const event of loadedMonth.value?.events || []) indexed.set(event.date, [...(indexed.get(event.date) || []), event])
  return indexed
})
const grid = computed(() => {
  const days = new Map(loadedMonth.value?.days.map(item => [item.date, item]))
  return monthDays(month.value).map(day => {
    const astronomy = monthEvents.value.get(day.day) || []
    const personal = events.state.value.some(item => happensOn(item, day.day))
    const holiday = days.get(day.day)?.holiday
    const term = astronomy.find(item => item.kind === 'term')
    const marks = [...(astronomy.length ? ['天'] : []), ...(personal ? ['事'] : []), ...(holiday ? [holiday.kind === 'work' ? '班' : '休'] : [])]
    return { ...day, available: supportedCalendarDate(day.day), mark: marks,
      description: term?.name || day.description,
      summary: [day.day, term?.name || day.description, ...(astronomy.length ? ['有天象'] : []),
        ...(personal ? ['有私人事件'] : []), ...(holiday ? [holiday.name + (holiday.kind === 'work' ? '补班' : '放假')] : [])].join('，') }
  })
})
const holidays = computed(() => detail.value?.holiday_source || loadedMonth.value?.holiday_source)
const holiday = computed(() => detail.value?.holiday || loadedMonth.value?.days.find(item => item.date === date.value)?.holiday)
const festivals = computed(() => detail.value
  ? [...new Set([...detail.value.festivals, ...(detail.value.gregorian_festivals || [])])].join('、') : local.value.holiday)
const allowedPrevious = computed(() => month.value > '1901-01-01')
const allowedNext = computed(() => month.value < '2099-12-01')
const favorite = computed(() => dateLink(props.mode))

watch(observed, items => {
  if (!referenced.value) return
  const matched = items.find(item => item.id === referenced.value)
  if (matched) { opened.value = matched; referenced.value = undefined }
})

function selectDay(value: string) {
  if (!supportedCalendarDate(value)) return
  referenced.value = undefined
  opened.value = undefined
  date.value = value
}

function switchMonth(step: number) {
  selectDay(monthOffset(date.value, step))
}

function chooseZone(zone: string) {
  timezone.value = zone
  const eventDay = astronomicalEventDate(referenced.value, zone)
  if (supportedCalendarDate(eventDay)) date.value = eventDay
}

function dateLink(view: string, event?: AstronomicalEvent) {
  return destination('today', view, { date: date.value, timezone: timezone.value, event: event?.id,
    term: event?.kind === 'term' ? event.name : undefined })
}

function saveDate() {
  void toggleFavorite({ id: props.mode + ':' + date.value, title: '历法 · ' + displayDate(date.value), to: favorite.value })
}

function copySource(url: string) { uni.setClipboardData({ data: url }) }
</script>

<template>
  <view class="calendar-workspace" :class="{ 'calendar-two-columns': gridMode }">
    <view class="panel stack calendar-controls">
      <view class="calendar-jump">
        <DateField :model-value="date" label="跳转日期" start="1901-01-01" end="2099-12-31" @update:model-value="selectDay" />
        <SelectField :model-value="timezone" label="天象时区" :options="options" @update:model-value="chooseZone" />
      </view>
      <view class="actions"><button class="btn" @tap="selectDay(dateInZone(timezone))">回到今天</button></view>
      <template v-if="gridMode">
        <view class="calendar-month-heading">
          <button class="btn" :disabled="!allowedPrevious" @tap="switchMonth(-1)">上月</button>
          <text class="panel-head" aria-live="polite">{{ month.slice(0, 7) }}</text>
          <button class="btn" :disabled="!allowedNext" @tap="switchMonth(1)">下月</button>
        </view>
        <view class="astro-month-grid" aria-label="月历">
          <text v-for="name in ['一', '二', '三', '四', '五', '六', '日']" :key="name" class="weekday">{{ name }}</text>
          <button v-for="cell in grid" :key="cell.day" class="astro-day"
            :class="{ 'selected-day': cell.day === date, 'adjacent-day': !cell.current }"
            :disabled="!cell.available" :aria-label="cell.summary" :aria-pressed="cell.day === date" role="button" tabindex="0"
            @tap="selectDay(cell.day)" @keydown.enter.prevent="selectDay(cell.day)" @keydown.space.prevent="selectDay(cell.day)">
            <text class="day-number">{{ cell.number }}</text>
            <text class="day-lunar">{{ cell.description }}</text>
            <view class="day-marks" aria-hidden="true">
              <text v-for="mark in cell.mark" :key="mark" :class="{ 'work-mark': mark === '班', 'holiday-mark': mark === '休', 'private-mark': mark === '事' }">{{ mark }}</text>
            </view>
          </button>
        </view>
        <text class="muted small">天 · 天象　事 · 私人事件　休 · 放假　班 · 补班</text>
        <text v-if="loadingMonth" class="muted small" role="status">正在读取本月天象与班休…</text>
        <view v-if="monthError" class="actions"><text class="error">{{ monthError }}</text><button class="btn" @tap="retryMonth++">重试本月</button></view>
      </template>
    </view>

    <view class="panel stack calendar-details">
      <view class="stack calendar-date-head">
        <text class="panel-head">{{ displayDate(date) }} · {{ local.weekday }}</text>
        <text class="gold">农历 {{ detail?.lunar.label || local.lunar }}</text>
        <text v-if="festivals">历法节日 {{ festivals }}</text>
        <text v-if="holiday" class="calendar-holiday" :class="{ 'work-mark': holiday.kind === 'work', 'holiday-mark': holiday.kind === 'holiday' }">
          中国大陆班休 · {{ holiday.name }}{{ holiday.kind === 'work' ? '补班' : '放假' }}
        </text>
        <text v-else-if="holidays" class="muted small">中国大陆班休 · 当日无通知安排</text>
        <text v-else-if="detail || loadedMonth" class="muted small">中国大陆班休 · {{ date.slice(0, 4) }} 年资料未收录</text>
        <text v-else-if="!live || (dayError && (monthError || !gridMode))" class="muted small">中国大陆班休 · 暂无可核对数据</text>
      </view>
      <view v-if="detail?.moon_phase && Number.isFinite(detail.moon_phase.illumination)" class="moon-row">
        <MoonDisk :illumination="detail.moon_phase.illumination" :elongation="detail.moon_phase.elongation" />
        <view><text class="gold block">{{ detail.moon_phase.name }} · 照亮约 {{ Math.round(detail.moon_phase.illumination * 100) }}%</text>
          <text class="muted small">月面状态取当地 12:00 · {{ timezone }}</text></view>
      </view>
      <text v-else-if="loadingDay" class="muted small" role="status">正在读取当地中午月相…</text>
      <text v-else class="muted small">当前可查公农历。月相照明与发生时刻需连接历法服务。</text>
      <view v-if="dayError" class="actions"><text class="error">{{ dayError }}</text><button class="btn" @tap="retryDay++">重试当日</button></view>
      <view class="stack">
        <text class="field-label">当日天象</text>
        <button v-for="event in observed" :key="event.id" class="row-link event-line" aria-haspopup="dialog" role="button" tabindex="0"
          @tap="opened = event" @keydown.enter.prevent="opened = event" @keydown.space.prevent="opened = event">
          <text>{{ event.kind === 'term' ? '节气' : '月相时刻' }} · {{ event.name }}</text><text class="gold">{{ event.local.slice(11, 19) }}</text>
        </button>
        <text v-if="!observed.length && detail" class="muted small">当日没有朔、望、上下弦或节气节点。</text>
      </view>
      <view v-if="dailyMansion" class="stack">
        <text class="field-label">传统值日</text>
        <button class="row-link event-line calendar-mansion" aria-haspopup="dialog" role="button" tabindex="0"
          @tap="mansionOpen = true" @keydown.enter.prevent="mansionOpen = true" @keydown.space.prevent="mansionOpen = true">
          <text>{{ dailyMansion.id }}宿</text><text class="gold">查看星宿图鉴</text>
        </button>
        <NavLink class="link" :to="destination('charts', 'mansion', { date, timezone })">打开值日星宿</NavLink>
      </view>
      <AlmanacPanel v-if="mode === 'almanac'" :date="date" />
      <view v-if="privateEvents.length" class="stack">
        <text class="field-label">我的事件</text>
        <NavLink v-for="item in privateEvents" :key="item.id" class="row-link" :to="destination('account', 'event-edit', { id: item.id })">{{ item.title }}</NavLink>
      </view>
      <view class="actions">
        <NavLink v-if="mode !== 'star'" class="btn" :to="dateLink('star')">当日星象</NavLink>
        <NavLink v-if="mode !== 'perpetual'" class="btn" :to="dateLink('perpetual')">万年历</NavLink>
        <NavLink v-if="mode !== 'almanac'" class="btn" :to="dateLink('almanac')">老黄历</NavLink>
        <button class="btn" @tap="saveDate">{{ isFavorited(favorite) ? '取消收藏' : '收藏日期' }}</button>
        <NavLink class="btn" :to="destination('account', 'event-edit', { date, timezone })">添加事件</NavLink>
      </view>
      <view v-if="holidays" class="source-link">
        <!-- #ifdef H5 -->
        <a class="link" :href="holidays.url" target="_blank" rel="noopener noreferrer">{{ holidays.name }}</a>
        <!-- #endif -->
        <!-- #ifdef MP-WEIXIN -->
        <button class="link" @tap="copySource(holidays.url)">复制班休来源</button>
        <!-- #endif -->
      </view>
    </view>
    <MansionDetail v-if="mansionOpen && dailyMansion" :mansion="dailyMansion" @close="mansionOpen = false" />
    <DetailDialog v-if="opened" :title="opened.name" :category="opened.kind === 'term' ? '节气节点' : '月相发生时刻'"
      return-label="返回当天" @close="opened = undefined">
      <view class="stack">
        <text>当地时刻 {{ opened.local.slice(0, 19).replace('T', ' ') }} · {{ timezone }}</text>
        <text>UTC {{ opened.utc.slice(0, 19).replace('T', ' ') }}</text>
        <text class="muted small">{{ opened.source.name }} · {{ opened.source.version }} · 显示计算时刻</text>
        <!-- #ifdef H5 -->
        <a class="link" :href="opened.source.reference || opened.source.url" target="_blank" rel="noopener noreferrer">查阅天文参考</a>
        <!-- #endif -->
        <!-- #ifdef MP-WEIXIN -->
        <button class="link" @tap="copySource(opened.source.reference || opened.source.url)">复制天文参考链接</button>
        <!-- #endif -->
        <NavLink v-if="opened.kind === 'term'" class="btn" :to="dateLink('terms', opened)">打开节气图鉴</NavLink>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.calendar-workspace { display: grid; gap: 14px; align-items: start; }
.calendar-two-columns { grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr); }
.calendar-jump { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }
.calendar-month-heading { display: grid; grid-template-columns: auto 1fr auto; text-align: center; align-items: center; gap: 8px; }
.astro-month-grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 4px; }
.weekday { color: var(--muted); text-align: center; }
.astro-day {
  display: flex; flex-direction: column; align-items: center; gap: 1px; min-height: 65px; min-width: 0; padding: 2px 0;
  border: 1px solid #d6b66c42; border-radius: 6px; line-height: 1.25; color: #f2eaf5; background: #1b1228;
}
.astro-day:focus-visible, .selected-day { border-color: var(--gold); background: #473047; }
.adjacent-day { color: #b5abbe; }
.day-number { font-weight: 650; }
.day-lunar { font-size: 11px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
.day-marks { display: flex; justify-content: center; flex-wrap: wrap; align-content: center; min-height: 14px; gap: 1px 2px; font-size: 10px; color: #ead18b; }
.work-mark { color: #95ddd8; }
.holiday-mark { color: #ffb8a9; }
.private-mark { color: #d8bdfb; }
.calendar-date-head { gap: 4px; }
.moon-row { display: flex; gap: 13px; align-items: center; }
.event-line { width: 100%; text-align: left; min-height: 44px; }
@media (max-width: 767px) {
  .calendar-two-columns { grid-template-columns: minmax(0, 1fr); }
  .calendar-controls, .calendar-details { padding: 11px; }
  .astro-month-grid { gap: 3px; }
  .astro-day { min-height: 55px; }
}
</style>
