<script setup lang="ts">
import { beijingStamp } from '../../shared/beijingTime'
import { readingSource } from '../../shared/readingText'
import CopyButton from '../../components/CopyButton.vue'
import { computed, onMounted, ref, shallowRef, watch, type ComponentPublicInstance } from 'vue'
import DateField from '../../components/DateField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import SceneImage from '../../components/SceneImage.vue'
import NavLink from '../../components/NavLink.vue'
import MansionDetail from '../../features/charts/MansionDetail.vue'
import { mansions } from '../../features/charts/mansions'
import SelectField from '../../components/SelectField.vue'
import AlmanacPanel from '../../features/calendar/AlmanacPanel.vue'
import MoonDisk from '../../features/calendar/MoonDisk.vue'
import { birthTimezoneLabel } from '../../features/account/birth'
import { astronomicalEventDate, calendarSelection, dateInZone, fetchCalendarDetail, fetchCalendarMonth, validZone,
  type AstronomicalEvent, type CalendarDetail, type CalendarMonth } from '../../features/calendar/astronomy'
import { calendarDay, monthDays, monthOffset, supportedCalendarDate } from '../../features/calendar/calendar'
import { countdown, events, happensOn, refreshCalendarEvents, type CalendarEvent } from '../../features/calendar/events'
import { account, preferences } from '../../features/account/state'
import { readReminderPermission, reminderDelivery } from '../../features/calendar/eventReminders'
import { todayActivation, todayClock, todayMoment, zonedDay } from '../../features/calendar/todayClock'
import { isFavorited, toggleFavorite } from '../../features/account/favorites'
import { apiMessage, identity, live, restoreIdentity } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'
import { displayDate, offsetDate } from '../../shared/storage'

const props = defineProps<{ mode: 'calendar' | 'star' | 'perpetual' | 'almanac'; query: Query }>()
const previous = calendarSelection.state.value
const requestedZone = props.query.timezone || props.query.tz || (previous.date ? previous.timezone : todayClock.value.timezone)
const timezone = ref(validZone(requestedZone) ? requestedZone : todayClock.value.timezone)
const today = computed(() => zonedDay(new Date(todayMoment.value), timezone.value))
const linkedEvent = props.query.event || props.query.eventId
const referenced = ref(linkedEvent)
const eventDate = astronomicalEventDate(referenced.value, timezone.value)
const requestedDate = supportedCalendarDate(eventDate) ? eventDate : props.query.date
const date = ref(supportedCalendarDate(requestedDate) ? requestedDate :
  supportedCalendarDate(previous.date) ? previous.date : dateInZone(timezone.value))
const month = computed(() => date.value.slice(0, 7) + '-01')
const gridMode = computed(() => props.mode === 'calendar' || props.mode === 'perpetual')
const loadedMonth = shallowRef<CalendarMonth>()
const detail = shallowRef<CalendarDetail>()
const monthError = ref('')
const dayError = ref('')
const loadingDay = ref(false)
const loadingMonth = ref(false)
const retryMonth = ref(0)
const retryDay = ref(0)
const opened = ref<AstronomicalEvent>()
const tracking = ref(referenced.value)
const pane = ref(props.query.pane === 'private' && !referenced.value ? 'private' : 'sky')
const member = computed(() => live ? !!identity.value && !identity.value.is_guest : !!account.state.value)
const privateLoading = ref(false)
const privateError = ref('')
let privateSequence = 0
const groups = {
  term: { label: '节气', meaning: '太阳到达该节气对应的黄经。' },
  phase: { label: '月相时刻', meaning: '日月视黄经差到达四个主要月相的对应角度。' },
  station: { label: '顺逆变化', meaning: '从地球看，这颗星体在黄道上的视运动改变方向。' },
  ingress: { label: '换座', meaning: '这颗星体穿过回归黄道的一个星座边界。' },
  aspect: { label: '精确相位', meaning: '两颗星体的视黄经差达到这一相位的精确角度。' },
} as const
const markerLegend = [
  { id: 'sky', label: '天象' }, { id: 'festival', label: '节日' },
  { id: 'holiday', label: '放假' }, { id: 'work', label: '补班' },
  { id: 'private', label: '我的事项' },
] as const
const activeLegend = computed(() => markerLegend.filter(item => item.id !== 'private' || member.value))
const showAll = ref(false)
const calendarSourceOpen = ref(false)

async function loadPrivate() {
  const request = ++privateSequence
  privateError.value = ''
  privateLoading.value = false
  if (!live || !member.value) return
  privateLoading.value = true
  try { await refreshCalendarEvents() }
  catch (cause) { if (request === privateSequence) privateError.value = apiMessage(cause) }
  finally { if (request === privateSequence) privateLoading.value = false }
}

onMounted(() => { readReminderPermission(); void restoreIdentity(); void loadPrivate() })
watch([() => identity.value?.id, todayActivation], loadPrivate)
watch(member, active => { if (!active) selectPane('sky') })
watch([date, timezone], () => { showAll.value = false })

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
const dayHighlight = computed(() => observed.value.find(item => props.mode === 'star' && item.id === linkedEvent)
  || observed.value.find(item => item.kind === 'term' || item.kind === 'phase') || observed.value[0])
const orderedSky = computed(() => dayHighlight.value
  ? [dayHighlight.value, ...observed.value.filter(item => item.id !== dayHighlight.value?.id)] : observed.value)
const personal = computed(() => member.value ? events.state.value : [])
const privateEvents = computed(() => personal.value.filter(item => happensOn(item, date.value)))
const timeline = computed(() => {
  const sky = orderedSky.value.map(item => ({ key: item.id, event: item, item: undefined }))
  const mine = privateEvents.value.map(item => ({ key: item.id, event: undefined, item }))
  if (pane.value === 'private' && member.value) return mine
  if (props.mode !== 'calendar' || !mine.length) return sky
  // Keep a private item visible in the short daily preview when both kinds exist.
  return [...sky.slice(0, 1), ...mine.slice(0, 1), ...sky.slice(1), ...mine.slice(1)]
})
const visibleEvents = computed(() => showAll.value ? timeline.value : timeline.value.slice(0, 3))
const monthEvents = computed(() => {
  const indexed = new Map<string, AstronomicalEvent[]>()
  for (const event of loadedMonth.value?.events || []) {
    const items = indexed.get(event.date) || []
    items.push(event)
    indexed.set(event.date, items)
  }
  return indexed
})
const grid = computed(() => {
  const days = new Map(loadedMonth.value?.days.map(item => [item.date, item]))
  return monthDays(month.value).map(day => {
    const info = days.get(day.day)
    const astronomy = monthEvents.value.get(day.day) || []
    const myItems = personal.value.filter(item => happensOn(item, day.day))
    const holiday = info?.holiday
    const term = astronomy.find(item => item.kind === 'term')
    const festival = info ? [...new Set([...(info.festivals || []), ...(info.gregorian_festivals || [])])].join('、') : day.festival
    const description = term?.name || day.description
    const marks = [
      ...(astronomy.length ? ['sky'] : []),
      ...(festival ? ['festival'] : []),
      ...(holiday ? [holiday.kind] : []),
      ...(myItems.length ? ['private'] : []),
    ]
    const summary = [
      day.day, description, festival, astronomy.length && astronomy.length + ' 条天象',
      holiday && holiday.name + (holiday.kind === 'work' ? '补班' : '放假'),
      myItems.length && (myItems.some(item => item.birthday) ? '有私人生日' : '有私人事项'),
    ].filter(Boolean).join('，')
    return { ...day, available: supportedCalendarDate(day.day), marks, description, summary }
  })
})
const holidays = computed(() => detail.value?.holiday_source || loadedMonth.value?.holiday_source)
const holidaySources = computed(() => detail.value?.holiday_sources || loadedMonth.value?.holiday_sources || [])
const holidaySourcesOpen = ref(false)
const lunarSource = computed(() => detail.value?.lunar_source || loadedMonth.value?.lunar_source)
const backToTerms = props.mode === 'star' && props.query.from === 'terms'
const holiday = computed(() => detail.value?.holiday || loadedMonth.value?.days.find(item => item.date === date.value)?.holiday)
const festivals = computed(() => detail.value
  ? [...new Set([...detail.value.festivals, ...(detail.value.gregorian_festivals || [])])].join('、') : local.value.holiday)
const allowedPrevious = computed(() => month.value > '1901-01-01')
const allowedNext = computed(() => month.value < '2099-12-01')
const adjacentDays = computed(() => ({ previous: offsetDate(date.value, -1), next: offsetDate(date.value, 1) }))
const favorite = computed(() => destination('today', props.mode, { date: date.value, timezone: timezone.value }))

watch(observed, items => {
  if (!referenced.value) return
  const matched = items.find(item => item.id === referenced.value)
  if (matched) {
    if (!backToTerms) opened.value = matched
    referenced.value = undefined
  }
})

const followingToday = ref(!requestedDate && !eventDate && !previous.date)
watch(today, day => { if (followingToday.value) date.value = day })

function goToday() {
  selectDay(today.value)
  followingToday.value = true
}

function selectDay(value: string) {
  if (!supportedCalendarDate(value)) return
  followingToday.value = false
  referenced.value = undefined
  tracking.value = undefined
  opened.value = undefined
  date.value = value
}

function switchMonth(step: number) {
  selectDay(monthOffset(date.value, step))
}

function switchDay(step: number) {
  selectDay(offsetDate(date.value, step))
}

type CalendarTouch = { touches: ArrayLike<{ clientX: number; clientY: number }>; changedTouches: ArrayLike<{ clientX: number; clientY: number }> }
let startPoint: { x: number; y: number } | undefined
function startSwipe(event: CalendarTouch) {
  const point = event.touches[0]
  startPoint = point && event.touches.length === 1 ? { x: point.clientX, y: point.clientY } : undefined
}
function finishSwipe(event: CalendarTouch, switchDate: (step: number) => void) {
  const start = startPoint, end = event.changedTouches[0]
  startPoint = undefined
  if (!start || !end || event.touches.length) return
  const dx = end.clientX - start.x, dy = end.clientY - start.y
  if (Math.abs(dx) >= 48 && Math.abs(dx) > Math.abs(dy) * 1.5) switchDate(dx < 0 ? 1 : -1)
}

// #ifdef H5
const monthGrid = ref<HTMLElement | ComponentPublicInstance>()
watch(monthGrid, (node, _, onCleanup) => {
  const element = node instanceof HTMLElement ? node : node?.$el as HTMLElement | undefined
  if (!element) return
  function keydown(event: KeyboardEvent) {
    if (event.target !== element || (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight')) return
    event.preventDefault()
    switchMonth(event.key === 'ArrowRight' ? 1 : -1)
  }
  element.addEventListener('keydown', keydown)
  element.addEventListener('wheel', wheelMonth, { passive: false })
  onCleanup(() => {
    element.removeEventListener('keydown', keydown)
    element.removeEventListener('wheel', wheelMonth)
  })
}, { flush: 'post' })
let lastMonthWheel = 0
function wheelMonth(event: WheelEvent) {
  if (Math.abs(event.deltaX) < 2 || Math.abs(event.deltaX) <= Math.abs(event.deltaY) * 1.5) return
  event.preventDefault()
  const now = Date.now()
  if (now - lastMonthWheel > 230) switchMonth(event.deltaX > 0 ? 1 : -1)
  lastMonthWheel = now
}
// #endif

function openEvent(event: AstronomicalEvent) {
  tracking.value = event.id
  opened.value = event
}

function selectPane(value: 'sky' | 'private') {
  pane.value = value
  showAll.value = false
  if (value === 'private') {
    tracking.value = undefined
    referenced.value = undefined
  }
}

function editEvent(item?: CalendarEvent) {
  return destination('account', 'event-edit', { id: item?.id, date: date.value, timezone: timezone.value,
    calendarView: props.mode, calendarDay: date.value, calendarZone: timezone.value })
}

function eventDistance(item: CalendarEvent) {
  const days = countdown(date.value, item.timezone)
  return days === 0 ? '今天' : days > 0 ? `还有 ${days} 天` : `已过去 ${Math.abs(days)} 天`
}

function dateLink(view: string, event?: AstronomicalEvent) {
  return destination('today', view, { date: date.value, timezone: timezone.value, event: event?.id,
    term: event?.kind === 'term' ? event.name : undefined, from: props.mode })
}

function saveDate() {
  void toggleFavorite({ id: props.mode + ':' + date.value, title: '历法 · ' + displayDate(date.value), to: favorite.value })
}

</script>

<template>
  <view class="calendar-workspace" :class="{ 'calendar-two-columns': gridMode }">
    <view v-if="gridMode" class="panel stack calendar-controls">
      <view class="calendar-month-heading">
        <button class="btn month-step" :disabled="!allowedPrevious" aria-label="上月" @tap="switchMonth(-1)">‹</button>
        <text class="panel-head" aria-live="polite">{{ month.slice(0, 4) }} 年 {{ Number(month.slice(5, 7)) }} 月</text>
        <button class="btn month-step" :disabled="!allowedNext" aria-label="下月" @tap="switchMonth(1)">›</button>
        <button class="link month-today" @tap="goToday">回今天</button>
      </view>
      <text v-if="!allowedPrevious || !allowedNext" class="muted small">可查月份从 1901 年 1 月到 2099 年 12 月。</text>
      <view ref="monthGrid" class="astro-month-grid calendar-swipe" aria-label="月历" role="group" tabindex="0" @touchstart="startSwipe" @touchend="finishSwipe($event, switchMonth)" @touchcancel="startPoint = undefined">
        <text v-for="name in ['一', '二', '三', '四', '五', '六', '日']" :key="name" class="weekday">{{ name }}</text>
        <button v-for="cell in grid" :key="cell.day" class="astro-day" :data-day="cell.day"
          :class="{ 'selected-day': cell.day === date, 'adjacent-day': !cell.current, 'current-day': cell.day === today }"
          :disabled="!cell.available" :aria-label="cell.summary + (cell.day === today ? '，今天' : '')"
          :aria-current="cell.day === today ? 'date' : undefined" :aria-pressed="cell.day === date" role="button" tabindex="0"
          @tap="selectDay(cell.day)" @keydown.enter.prevent="selectDay(cell.day)" @keydown.space.prevent="selectDay(cell.day)">
          <text class="day-number">{{ cell.number }}</text>
          <text class="day-lunar">{{ cell.description }}</text>
          <view v-if="cell.marks.length" class="day-marks" aria-hidden="true">
            <view v-for="mark in cell.marks" :key="mark" class="calendar-dot" :class="'mark-' + mark" />
          </view>
        </button>
      </view>
      <view class="calendar-legend">
        <view v-for="item in activeLegend" :key="item.id" class="legend-item">
          <view class="calendar-dot" :class="'mark-' + item.id" aria-hidden="true" /><text>{{ item.label }}</text>
        </view>
      </view>
      <text v-if="loadingMonth" class="muted small" role="status">正在读取本月天象与班休…</text>
      <view v-if="monthError" class="actions"><text class="error">{{ monthError }}</text><button class="btn" @tap="retryMonth++">重试本月</button></view>
    </view>

    <view class="panel reading-panel stack calendar-details" tabindex="0" role="region" aria-label="当天详情">
      <template v-if="mode === 'almanac'">
        <view class="calendar-month-heading calendar-swipe" role="group" aria-label="黄历换日"
          @touchstart="startSwipe" @touchend="finishSwipe($event, switchDay)" @touchcancel="startPoint = undefined">
          <button class="btn month-step" :disabled="!supportedCalendarDate(adjacentDays.previous)" aria-label="前一天" @tap="switchDay(-1)">‹</button>
          <text class="panel-head" aria-live="polite">{{ displayDate(date) }}</text>
          <button class="btn month-step" :disabled="!supportedCalendarDate(adjacentDays.next)" aria-label="后一天" @tap="switchDay(1)">›</button>
        </view>
        <AlmanacPanel :date="date" :timezone="timezone"
          :rule="date === query.date && /^[\w.-]{1,90}$/.test(query.rule || '') ? query.rule : undefined" />
      </template>
      <view v-else class="stack calendar-date-head">
        <text class="panel-head">{{ displayDate(date) }} · {{ local.weekday }}</text>
        <text class="gold">农历 {{ detail?.lunar.label || local.lunar }}</text>
      </view>
      <view v-if="mode === 'star' && dayHighlight" class="star-highlight">
        <SceneImage scene="today" class="star-thumbnail" />
        <view class="star-scale" aria-hidden="true" />
        <view class="stack">
          <text class="gold">{{ groups[dayHighlight.kind].label }} · {{ dayHighlight.local.slice(11, 16) }}</text>
          <text class="panel-head">{{ dayHighlight.name }}</text>
          <button class="link" aria-haspopup="dialog" role="button" tabindex="0" @tap="openEvent(dayHighlight)"
            @keydown.enter.prevent="openEvent(dayHighlight)" @keydown.space.prevent="openEvent(dayHighlight)">查看天象依据</button>
        </view>
      </view>
      <text v-else-if="mode === 'star' && detail" class="muted">这一天暂无列出的关键天象。</text>

      <template v-if="gridMode">
        <button v-if="member && pane === 'private'" class="link" role="button" tabindex="0"
          @tap="selectPane('sky')" @keydown.enter.prevent="selectPane('sky')" @keydown.space.prevent="selectPane('sky')">
          返回当天摘要
        </button>
        <view class="stack calendar-timeline">
          <template v-for="entry in visibleEvents" :key="entry.key">
            <button v-if="entry.event" class="row-link event-line" aria-haspopup="dialog" role="button" tabindex="0"
              :aria-label="'查看天象依据 · ' + entry.event.name + ' · ' + entry.event.local.slice(11, 16)" @tap="openEvent(entry.event)" @keydown.enter.prevent="openEvent(entry.event)" @keydown.space.prevent="openEvent(entry.event)">
              <text class="event-text">{{ entry.event.name }}</text>
              <text class="gold event-time">{{ entry.event.local.slice(11, 16) }}</text>
            </button>
            <NavLink v-else-if="entry.item" class="row-link event-line" :to="editEvent(entry.item)">
              <view class="stack event-text">
                <text>{{ entry.item.title }}</text><text class="muted small">{{ entry.item.birthday ? '生日' : '私人事项' }} · {{ entry.item.repeat }} · {{ eventDistance(entry.item) }}</text>
                <text v-if="pane === 'private' && entry.item.note" class="small private-note">{{ entry.item.note }}</text>
                <text v-if="pane === 'private' && entry.item.reminder && preferences.state.value.reminders" class="muted small">
                  {{ reminderDelivery === 'granted' ? '已授权浏览器提醒' : '应用内提醒' }}
                </text>
              </view>
              <text class="gold small">编辑</text>
            </NavLink>
          </template>
        </view>
        <button v-if="timeline.length > 3" class="link" :aria-expanded="showAll" @tap="showAll = !showAll">
          {{ showAll ? '收起当天列表' : '查看当天全部（' + timeline.length + ' 项）' }}
        </button>
        <text v-if="pane === 'sky' && !observed.length && detail" class="muted small">当地日界内暂无天象节点。</text>
        <template v-if="member">
          <button v-if="pane === 'sky'" class="link" @tap="selectPane('private')">查看我的当天事项</button>
          <text v-if="privateLoading && pane === 'private'" class="muted small" role="status">正在同步私人事项…</text>
          <view v-if="privateError && pane === 'private'" class="notice stack"><text>{{ privateError }}</text><button class="link" @tap="loadPrivate">重试同步</button></view>
          <text v-if="pane === 'private' && !privateLoading && !privateEvents.length && !privateError" class="muted small">这一天还没有私人事项。</text>
          <NavLink class="link" :to="editEvent()">添加私人事项</NavLink>
        </template>
      </template>
      <view v-if="mode === 'star' && orderedSky.length > 1" class="stack">
        <button class="link" :aria-expanded="showAll" @tap="showAll = !showAll">
          {{ showAll ? '收起其他天象' : '查看当天全部（' + orderedSky.length + ' 项）' }}
        </button>
        <button v-for="event in showAll ? orderedSky.slice(1) : []" :key="event.id" class="row-link event-line"
          aria-haspopup="dialog" role="button" tabindex="0" @tap="openEvent(event)"
          @keydown.enter.prevent="openEvent(event)" @keydown.space.prevent="openEvent(event)">
          <text>{{ event.name }}</text><text class="gold event-time">{{ event.local.slice(11, 16) }}</text>
        </button>
      </view>
      <view v-if="detail?.moon_phase && Number.isFinite(detail.moon_phase.illumination)" class="moon-row">
        <MoonDisk :illumination="detail.moon_phase.illumination" :elongation="detail.moon_phase.elongation" />
        <view><text class="gold block">{{ detail.moon_phase.name }} · 照亮约 {{ Math.round(detail.moon_phase.illumination * 100) }}%</text>
          <text class="muted small">月面状态取当地 12:00 · {{ birthTimezoneLabel(timezone) }}</text></view>
      </view>
      <text v-else-if="loadingDay" class="muted small" role="status">正在读取当天月相…</text>
      <text v-else class="muted small">当前可查公农历。月相照明与发生时刻需连接历法服务。</text>
      <view v-if="dayError" class="actions"><text class="error">{{ dayError }}</text><button class="btn" @tap="retryDay++">重试当日</button></view>

      <view class="stack calendar-date-head">
        <text v-if="festivals">历法节日 · {{ festivals }}</text>
        <text v-if="holiday" class="calendar-holiday" :class="{ 'work-mark': holiday.kind === 'work', 'holiday-mark': holiday.kind === 'holiday' }">
          中国大陆班休 · {{ holiday.name }}{{ holiday.kind === 'work' ? '补班' : '放假' }}
        </text>
        <text v-else-if="holidays" class="muted small">中国大陆班休 · 当日无通知安排</text>
        <text v-else-if="detail || loadedMonth" class="muted small">中国大陆班休 · {{ date.slice(0, 4) }} 年资料未收录</text>
        <text v-else-if="!live || (dayError && (monthError || !gridMode))" class="muted small">中国大陆班休 · 暂无可核对数据</text>
        <view class="actions">
          <button v-if="lunarSource" class="link" aria-haspopup="dialog" @tap="calendarSourceOpen = true">查看公农历来源</button>
          <button v-if="holidaySources.length" class="link" aria-haspopup="dialog" @tap="holidaySourcesOpen = true">查看班休覆盖与来源</button>
        </view>
      </view>
      <AlmanacPanel v-if="mode === 'perpetual'" :date="date" :timezone="timezone" summary />
      <view class="calendar-jump">
        <DateField :model-value="date" label="跳转日期" start="1901-01-01" end="2099-12-31" @update:model-value="selectDay" />
      </view>
      <view v-if="mode !== 'almanac' && dailyMansion" class="actions">
        <button class="link" aria-haspopup="dialog" role="button" tabindex="0"
          @tap="mansionOpen = true" @keydown.enter.prevent="mansionOpen = true" @keydown.space.prevent="mansionOpen = true">
          查看值日星宿 · {{ dailyMansion.id }}宿
        </button>
        <NavLink class="link" :to="destination('charts', 'mansion', { mode: 'day', date, timezone, from: 'calendar-mansion', calendarView: mode })">打开星宿图鉴</NavLink>
      </view>
      <view class="actions">
        <button v-if="!gridMode" class="link" @tap="goToday">回今天</button>
        <NavLink v-if="mode !== 'star'" class="btn" :to="dateLink('star')">当日星象</NavLink>
        <NavLink v-if="mode !== 'perpetual'" class="btn" :to="dateLink('perpetual')">万年历</NavLink>
        <NavLink v-if="mode === 'calendar' || mode === 'star'" class="btn" :to="dateLink('almanac')">老黄历</NavLink>
        <NavLink v-if="mode === 'calendar'" class="btn" :to="dateLink('terms')">二十四节气</NavLink>
        <button class="btn" @tap="saveDate">{{ isFavorited(favorite) ? '取消收藏' : '收藏日期' }}</button>
      </view>
    </view>
    <DetailDialog v-if="calendarSourceOpen && lunarSource" title="公农历来源" category="日期口径" return-label="返回当天" @close="calendarSourceOpen = false">
      <view class="stack">
        <text>公历为 {{ date }}。农历和历法节日按中国农历表的同名公历日读取。</text>
        <text>天象发生时刻按 {{ birthTimezoneLabel(timezone) }} 换算，可能落在相邻公历日。</text>
        <text>{{ readingSource(lunarSource.name) }}</text>
        <!-- #ifdef H5 -->
        <a class="link" :href="lunarSource.url" target="_blank" rel="noopener noreferrer">查看农历数据来源</a>
        <!-- #endif -->
        <!-- #ifdef MP-WEIXIN -->
        <CopyButton :value="lunarSource.url" label="复制农历来源" />
        <!-- #endif -->
      </view>
    </DetailDialog>
    <DetailDialog v-if="holidaySourcesOpen" title="班休覆盖与来源" category="中国大陆班休" return-label="返回当天" @close="holidaySourcesOpen = false">
      <view class="stack">
        <text>覆盖 {{ holidaySources.map(item => item.year).join('、') }} 年。资料来自国务院办公厅各年度节假日安排通知。</text>
        <text v-if="!holidays">{{ date.slice(0, 4) }} 年尚无收录资料。</text>
        <view v-for="item in holidaySources" :key="item.year" class="row">
          <text>{{ item.year }} 年</text>
          <!-- #ifdef H5 -->
          <a class="link" :href="item.url" target="_blank" rel="noopener noreferrer">{{ item.name }}</a>
          <!-- #endif -->
          <!-- #ifdef MP-WEIXIN -->
          <CopyButton :value="item.url" :label="'复制 ' + item.name + ' 链接'" />
          <!-- #endif -->
        </view>
      </view>
    </DetailDialog>
    <MansionDetail v-if="mansionOpen && dailyMansion" :mansion="dailyMansion" :context="'值日星宿 · ' + date + ' · ' + timezone" @close="mansionOpen = false" />
    <DetailDialog v-if="opened" :title="opened.name" :category="groups[opened.kind].label"
      return-label="返回当天" @close="opened = undefined">
      <view class="stack">
        <text>当地时刻 {{ opened.local.slice(0, 19).replace('T', ' ') }} · {{ birthTimezoneLabel(timezone) }}</text>
        <text>编辑说明 · {{ groups[opened.kind].meaning }}</text>
        <text v-if="birthTimezoneLabel(timezone) !== '北京时间'">北京时间 {{ beijingStamp(opened.utc, true, true) }}</text>
        <text class="muted small">{{ readingSource(opened.source.name) }}</text>
        <!-- #ifdef H5 -->
        <a class="link" :href="opened.source.reference || opened.source.url" target="_blank" rel="noopener noreferrer">查阅天文参考</a>
        <!-- #endif -->
        <!-- #ifdef MP-WEIXIN -->
        <CopyButton :value="opened.source.reference || opened.source.url" label="复制天文参考链接" />
        <!-- #endif -->
        <NavLink v-if="opened.kind === 'term'" class="btn" :to="dateLink('terms', opened)" @click="opened = undefined" @tap="opened = undefined">打开节气图鉴</NavLink>
        <NavLink class="link" :to="destination('charts', 'transit', { date, timezone, event: opened.id, instant: opened.utc, from: 'today-sky', calendarView: mode })"
          @click="opened = undefined" @tap="opened = undefined">查看这一刻的天象盘</NavLink>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.calendar-workspace { display: grid; gap: 14px; align-items: start; }
.calendar-two-columns { grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr); }
.calendar-jump { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }
.calendar-month-heading { display:grid; grid-template-columns:minmax(0,1fr) minmax(max-content,auto) minmax(0,1fr); align-items:center; gap:4px 6px; text-align:center; }
.calendar-month-heading .panel-head { grid-column:2; }
.calendar-month-heading .month-step:first-child { justify-self:start; }
.calendar-month-heading .month-step:nth-child(3) { justify-self:end; }
.month-step { min-width: 44px; min-height: var(--control-height); margin: 0; padding: 0; font-size: 24px; }
.month-today { grid-column:1/-1; justify-self:end; display:flex; align-items:center; min-height: var(--control-height); padding:0 6px; white-space:nowrap; }
.astro-month-grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 4px; }
.calendar-swipe { touch-action: pan-y pinch-zoom; }
.weekday { color: var(--muted); text-align: center; }
.astro-day {
  display: flex; flex-direction: column; justify-content: center; align-items: center; gap: 2px;
  min-height: 52px; min-width: 0; padding: 2px 0; margin: 0; border: 1px solid #d6b66c42;
  border-radius: 6px; line-height: 1.2; color: #f2eaf5; background: #1b1228;
}
.astro-day:focus-visible, .selected-day { border-color: var(--gold); background: #473047; }
.current-day .day-number { text-decoration:underline; text-decoration-color:var(--gold); text-underline-offset:3px; }
.adjacent-day { color: #b5abbe; }
.day-number { font-weight: 650; }
.day-lunar { font-size: 11px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
.day-marks, .calendar-legend, .legend-item { display: flex; justify-content: center; align-items: center; gap: 2px; }
.calendar-legend { justify-content: flex-start; gap: 4px 12px; flex-wrap: wrap; font-size: 11px; color: #e7d9ea; }
.legend-item { gap: 5px; }
.calendar-dot { width: 5px; height: 5px; border-radius: 50%; flex-shrink: 0; }
.mark-sky { background: #efd17c; }
.mark-festival { background: #ff9f88; border-radius: 1px; }
.mark-holiday { border: 1px solid #ffb8a9; border-radius: 1px; }
.mark-work { background: #95ddd8; transform: rotate(45deg); border-radius: 0; }
.mark-private { background: #d8bdfb; width: 7px; height: 4px; border-radius: 2px; }
.work-mark { color: #95ddd8; }
.holiday-mark { color: #ffb8a9; }
.calendar-date-head { gap: 4px; }
.moon-row { display: flex; gap: 13px; align-items: center; }
.star-highlight { display: grid; grid-template-columns: 72px minmax(0, 1fr); align-items: center; gap: 12px; }
.star-highlight .stack { gap: 2px; }
.star-thumbnail { height: 70px; border-radius: 8px; }
.calendar-details .event-line {
  width: 100%; text-align: left; min-height: 44px; gap: 8px; color: #f5ecf7;
  border: 1px solid #86669080; border-radius: 8px; background: #2c2038;
}
.calendar-details .event-line:focus-visible { outline: 2px solid var(--gold); outline-offset: 2px; }
.event-text { gap: 2px; min-width: 0; overflow-wrap: anywhere; }
.event-time { flex: none; }
.private-note { white-space: pre-wrap; }
@media (max-width: 767px) {
  .calendar-two-columns { grid-template-columns: minmax(0, 1fr); gap: 8px; }
  .calendar-controls, .calendar-details { padding: 8px; gap: 6px; }
  .calendar-date-head:first-child { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 10px; }
  .calendar-date-head .panel-head { font-size: 19px; }
  .calendar-timeline { gap: 4px; }
  .calendar-timeline:empty { display: none; }
  .calendar-details .event-line { padding: 5px 8px; margin: 0; line-height: 1.35; font-size: 15px; }
  .day-number { font-size: 14px; line-height: 1.15; }
  .day-lunar { line-height: 1.1; }
  .calendar-month-heading .panel-head { font-size: 18px; }
  .astro-month-grid { gap: 3px; }
  .astro-day { min-height: 44px; }
}
@media (max-height: 520px) and (orientation: landscape) {
  .calendar-two-columns { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }
}

.star-highlight { position:relative; }
.star-scale { position:absolute; bottom:3px; inset-inline:12px; height:4px; opacity:.52; background:repeating-linear-gradient(90deg,#cbaa79 0 1px,transparent 1px 10px); }

.astro-month-grid { touch-action:pan-y; }
@media (min-width:1024px) { .calendar-two-columns .calendar-details { max-height:calc(100vh - var(--shell-header-height) - 32px); overflow-y:auto; overscroll-behavior:contain; } }
</style>
