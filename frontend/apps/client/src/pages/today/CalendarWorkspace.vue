<script setup lang="ts">
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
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
import { countdown, events, happensOn, refreshCalendarEvents, type CalendarEvent } from '../../features/calendar/events'
import { preferences } from '../../features/account/state'
import { readReminderPermission, reminderDelivery } from '../../features/calendar/eventReminders'
import { todayActivation } from '../../features/calendar/todayClock'
import { isFavorited, toggleFavorite } from '../../features/account/favorites'
import { apiMessage, identity, live, restoreIdentity } from '../../shared/api'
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
const tracking = ref(referenced.value)
const pane = ref(props.query.pane === 'private' && !referenced.value ? 'private' : 'sky')
const member = computed(() => !!identity.value && !identity.value.is_guest)
const privateLoading = ref(false)
const privateError = ref('')
let privateSequence = 0
const groups = {
  term: { label: '节气', icon: 'today' }, phase: { label: '月相时刻', icon: 'today' },
  station: { label: '顺逆变化', icon: 'explore' }, ingress: { label: '换座', icon: 'zodiac' },
  aspect: { label: '精确相位', icon: 'chart' },
} as const

function eventLabel(event: AstronomicalEvent) {
  if (event.kind === 'phase') return event.name.match(/（(.+)）/)?.[1] || event.name
  if (event.kind === 'station') return event.name.endsWith('逆行') ? '逆行' : '顺行'
  return event.kind === 'ingress' ? '换座' : '相位'
}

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
const dayHighlight = computed(() => observed.value.find(item => item.kind === 'term' || item.kind === 'phase') || observed.value[0])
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
    const personal = events.state.value.filter(item => happensOn(item, day.day))
    const holiday = days.get(day.day)?.holiday
    const term = astronomy.find(item => item.kind === 'term')
    const marker = (['phase', 'station', 'ingress', 'aspect'] as const)
      .map(kind => astronomy.find(item => item.kind === kind)).find(item => item !== undefined)
    const marks = [
      ...(personal.length ? [{ label: personal.some(item => item.birthday) ? '生日' : '事项', style: 'private-mark' }] : []),
      ...(marker ? [{ label: eventLabel(marker), style: 'sky-mark' }] : []),
      ...(holiday ? [{ label: holiday.kind === 'work' ? '补班' : '放假', style: holiday.kind === 'work' ? 'work-mark' : 'holiday-mark' }] : []),
    ]
    return { ...day, available: supportedCalendarDate(day.day), marks: marks.slice(0, 2),
      description: term?.name || day.description,
      summary: [day.day, term?.name || day.description, ...(marker ? [marker.name] : []),
        ...(personal.length ? ['有私人事件'] : []), ...(holiday ? [holiday.name + (holiday.kind === 'work' ? '补班' : '放假')] : [])].join('，') }
  })
})
const holidays = computed(() => detail.value?.holiday_source || loadedMonth.value?.holiday_source)
const holidaySources = computed(() => detail.value?.holiday_sources || loadedMonth.value?.holiday_sources || [])
const holidaySourcesOpen = ref(false)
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
  tracking.value = undefined
  opened.value = undefined
  date.value = value
}

function switchMonth(step: number) {
  selectDay(monthOffset(date.value, step))
}

function chooseZone(zone: string) {
  timezone.value = zone
  const eventDay = astronomicalEventDate(tracking.value, zone)
  if (supportedCalendarDate(eventDay)) {
    opened.value = undefined
    referenced.value = tracking.value
    date.value = eventDay
  }
}

function openEvent(event: AstronomicalEvent) {
  tracking.value = event.id
  opened.value = event
}

function selectPane(value: 'sky' | 'private') {
  pane.value = value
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
      <AlmanacPanel v-if="mode === 'perpetual'" :date="date" :timezone="timezone" summary />
      <template v-if="gridMode">
        <view class="calendar-month-heading">
          <button class="btn" :disabled="!allowedPrevious" @tap="switchMonth(-1)">上月</button>
          <text class="panel-head" aria-live="polite">{{ month.slice(0, 7) }}</text>
          <button class="btn" :disabled="!allowedNext" @tap="switchMonth(1)">下月</button>
        </view>
        <view v-if="mode === 'calendar'" class="mobile-day-brief stack">
          <text class="gold small">{{ displayDate(date) }} · 农历 {{ detail?.lunar.label || local.lunar }}</text>
          <template v-if="dayHighlight">
            <text>{{ dayHighlight.local.slice(11, 16) }} · {{ dayHighlight.name }}</text>
            <button class="link" aria-haspopup="dialog" @tap="openEvent(dayHighlight)">查看这条天象依据</button>
          </template>
          <text v-else class="muted small">{{ loadingDay ? '正在读取当日天象…' : dayError ? '暂时无法读取当日天象' : '当日暂无列出的天象事件' }}</text>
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
              <text v-for="mark in cell.marks" :key="mark.style" :class="mark.style">{{ mark.label }}</text>
            </view>
          </button>
        </view>
        <text v-if="loadingMonth" class="muted small" role="status">正在读取本月天象与班休…</text>
        <view v-if="monthError" class="actions"><text class="error">{{ monthError }}</text><button class="btn" @tap="retryMonth++">重试本月</button></view>
      </template>
    </view>

    <view class="panel stack calendar-details">
      <AlmanacPanel v-if="mode === 'almanac'" :date="date" :timezone="timezone"
        :rule="date === query.date && /^[\w.-]{1,90}$/.test(query.rule || '') ? query.rule : undefined" />
      <view class="stack calendar-date-head">
        <template v-if="mode !== 'almanac'">
          <text class="panel-head">{{ displayDate(date) }} · {{ local.weekday }}</text>
          <text class="gold">农历 {{ detail?.lunar.label || local.lunar }}</text>
        </template>
        <text v-if="festivals">历法节日 {{ festivals }}</text>
        <text v-if="holiday" class="calendar-holiday" :class="{ 'work-mark': holiday.kind === 'work', 'holiday-mark': holiday.kind === 'holiday' }">
          中国大陆班休 · {{ holiday.name }}{{ holiday.kind === 'work' ? '补班' : '放假' }}
        </text>
        <text v-else-if="holidays" class="muted small">中国大陆班休 · 当日无通知安排</text>
        <text v-else-if="detail || loadedMonth" class="muted small">中国大陆班休 · {{ date.slice(0, 4) }} 年资料未收录</text>
        <text v-else-if="!live || (dayError && (monthError || !gridMode))" class="muted small">中国大陆班休 · 暂无可核对数据</text>
        <view v-if="holidaySources.length" class="actions">
          <text class="muted small">班休覆盖 {{ holidaySources.map(item => item.year).join('、') }} 年</text>
          <button class="link" aria-haspopup="dialog" @tap="holidaySourcesOpen = true">查看班休来源</button>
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
      <view v-if="detail?.moon_phase && Number.isFinite(detail.moon_phase.illumination)" class="moon-row">
        <MoonDisk :illumination="detail.moon_phase.illumination" :elongation="detail.moon_phase.elongation" />
        <view><text class="gold block">{{ detail.moon_phase.name }} · 照亮约 {{ Math.round(detail.moon_phase.illumination * 100) }}%</text>
          <text class="muted small">月面状态取当地 12:00 · {{ timezone }}</text></view>
      </view>
      <text v-else-if="loadingDay" class="muted small" role="status">正在读取当地中午月相…</text>
      <text v-else class="muted small">当前可查公农历。月相照明与发生时刻需连接历法服务。</text>
      <view v-if="dayError" class="actions"><text class="error">{{ dayError }}</text><button class="btn" @tap="retryDay++">重试当日</button></view>
      <view class="chips" role="tablist" aria-label="选中日期的时间线">
        <button class="chip" :class="{ selected: pane === 'sky' }" role="tab" tabindex="0" :aria-selected="pane === 'sky'"
          @tap="selectPane('sky')" @keydown.enter.prevent="selectPane('sky')" @keydown.space.prevent="selectPane('sky')">天象变化</button>
        <button class="chip" :class="{ selected: pane === 'private' }" role="tab" tabindex="0" :aria-selected="pane === 'private'"
          @tap="selectPane('private')" @keydown.enter.prevent="selectPane('private')" @keydown.space.prevent="selectPane('private')">我的事项</button>
      </view>
      <view v-if="pane === 'sky'" class="stack">
        <button v-for="event in observed" :key="event.id" class="row-link event-line" aria-haspopup="dialog" role="button" tabindex="0"
          @tap="openEvent(event)" @keydown.enter.prevent="openEvent(event)" @keydown.space.prevent="openEvent(event)">
          <view class="event-caption"><AppIcon :name="groups[event.kind].icon" /><view class="stack event-text"><text>{{ event.name }}</text>
            <text class="muted small">{{ groups[event.kind].label }} · {{ event.kind === 'term' ? 'Lunar 节气' : 'pyephemera 星历' }}</text></view></view>
          <text class="gold event-time">{{ event.local.slice(11, 19) }}</text>
        </button>
        <text v-if="!observed.length && detail" class="muted small">当地日界内暂无天象节点。</text>
      </view>
      <view v-else class="stack">
        <text v-if="live && !member" class="muted small">访客事项保存在当前设备。</text>
        <text v-if="privateLoading" class="muted small" role="status">正在同步私人事项…</text>
        <view v-if="privateError" class="notice stack"><text>{{ privateError }}</text><button class="link" @tap="loadPrivate">重试同步</button></view>
        <NavLink v-for="item in privateEvents" :key="item.id" class="row-link event-line" :to="editEvent(item)">
          <view class="event-caption"><AppIcon :name="item.birthday ? 'today' : 'note'" /><view class="stack event-text">
            <text>{{ item.title }}</text><text class="muted small">{{ item.birthday ? '生日' : '私人事项' }} · {{ item.repeat }} · {{ eventDistance(item) }}</text>
            <text v-if="item.note" class="small private-note">{{ item.note }}</text>
            <text v-if="item.reminder && preferences.state.value.reminders" class="muted small">{{ reminderDelivery === 'granted' ? '已授权浏览器提醒' : '应用内提醒' }}</text>
          </view></view><text class="gold small">编辑</text>
        </NavLink>
        <text v-if="!privateLoading && !privateEvents.length && !privateError" class="muted small">这一天还没有私人事项。</text>
        <NavLink class="btn primary" :to="editEvent()">添加事件</NavLink>
      </view>
      <view v-if="pane === 'sky' && dailyMansion" class="stack">
        <text class="field-label">传统值日</text>
        <button class="row-link event-line calendar-mansion" aria-haspopup="dialog" role="button" tabindex="0"
          @tap="mansionOpen = true" @keydown.enter.prevent="mansionOpen = true" @keydown.space.prevent="mansionOpen = true">
          <text>{{ dailyMansion.id }}宿</text><text class="gold">查看星宿图鉴</text>
        </button>
        <NavLink class="link" :to="destination('charts', 'mansion', { mode: 'day', date, timezone })">打开值日星宿</NavLink>
      </view>
      <view class="actions">
        <NavLink v-if="mode !== 'star'" class="btn" :to="dateLink('star')">当日星象</NavLink>
        <NavLink v-if="mode !== 'perpetual'" class="btn" :to="dateLink('perpetual')">万年历</NavLink>
        <NavLink v-if="mode !== 'almanac' && mode !== 'perpetual'" class="btn" :to="dateLink('almanac')">老黄历</NavLink>
        <button class="btn" @tap="saveDate">{{ isFavorited(favorite) ? '取消收藏' : '收藏日期' }}</button>
      </view>
    </view>
    <DetailDialog v-if="holidaySourcesOpen" title="班休覆盖与来源" category="中国大陆班休" return-label="返回当天" @close="holidaySourcesOpen = false">
      <view class="stack">
        <text>资料来自国务院办公厅各年度节假日安排通知。</text>
        <view v-for="item in holidaySources" :key="item.year" class="row">
          <text>{{ item.year }} 年</text>
          <!-- #ifdef H5 -->
          <a class="link" :href="item.url" target="_blank" rel="noopener noreferrer">{{ item.name }}</a>
          <!-- #endif -->
          <!-- #ifdef MP-WEIXIN -->
          <button class="link" @tap="copySource(item.url)">复制 {{ item.name }} 链接</button>
          <!-- #endif -->
        </view>
      </view>
    </DetailDialog>
    <MansionDetail v-if="mansionOpen && dailyMansion" :mansion="dailyMansion" :context="'值日星宿 · ' + date + ' · ' + timezone" @close="mansionOpen = false" />
    <DetailDialog v-if="opened" :title="opened.name" :category="groups[opened.kind].label"
      return-label="返回当天" @close="opened = undefined">
      <view class="stack">
        <text>当地时刻 {{ opened.local.slice(0, 19).replace('T', ' ') }} · {{ timezone }}（UTC{{ opened.local.slice(-6) }}）</text>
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
.day-marks { display: flex; justify-content: center; flex-wrap: wrap; align-content: center; min-height: 14px; gap: 1px 3px; font-size: 10px; color: #ead18b; }
.mobile-day-brief { display:none; }
.work-mark { color: #95ddd8; }
.holiday-mark { color: #ffb8a9; }
.private-mark { color: #d8bdfb; }
.calendar-date-head { gap: 4px; }
.moon-row { display: flex; gap: 13px; align-items: center; }
.event-line { width: 100%; text-align: left; min-height: 44px; }
.event-caption { flex:1; min-width:0; display:flex; gap:8px; align-items:flex-start; }
.event-caption .app-icon { width:27px; height:27px; flex:0 0 27px; }
.event-text { gap:3px; min-width:0; overflow-wrap:anywhere; }
.event-time { flex:none; }
.private-note { white-space:pre-wrap; }
@media (max-width: 767px) {
  .calendar-two-columns { grid-template-columns: minmax(0, 1fr); }
  .calendar-controls, .calendar-details { padding: 11px; }
  .astro-month-grid { gap: 3px; }
  .astro-day { min-height: 57px; }
  .mobile-day-brief { display:grid; gap:4px; border-left:2px solid #b09068; padding:7px 10px; background:#291c34; border-radius:5px; }
  .mobile-day-brief .link { justify-self:start; }
}
</style>
