<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import AppSwitch from '../../components/AppSwitch.vue'
import DateField from '../../components/DateField.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import BirthProfilePicker from '../account/BirthProfilePicker.vue'
import LunarBirthField from '../account/LunarBirthField.vue'
import { deviceTimezone } from '../account/birth'
import { defaultProfile, preferences, refreshBirthProfiles, savedProfiles } from '../account/state'
import { apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { back, confirmAction, decodeRouteValue, destination, go, toast, type Query } from '../../shared/navigation'
import { dateKey, displayDate, parseDate } from '../../shared/storage'
import { solarDateToLunar } from '../charts/bazi'
import {
  calendarEventReturn, countdown, events, eventSolarDate, nextOccurrence, refreshCalendarEvents, removeCalendarEvent, saveCalendarEvent,
  type CalendarEvent, type LunarEventDay, type Overflow, type Repeat,
} from './events'
import { checkEventReminders, readReminderPermission, reminderDelivery, reminderLog, requestCalendarPermission } from './eventReminders'
import { validZone } from './astronomy'

const props = defineProps<{ view: string; query: Query }>()
const eventId = ref(props.query.id || requestId())
const current = computed(() => events.state.value.find(item => item.id === eventId.value))
const pending = ref(false)
const loading = ref(live)
const error = ref('')
const detailsOpen = ref(false)
const title = ref('')
const note = ref('')
const initialZone = decodeRouteValue(props.query.timezone)
const timeZone = ref(validZone(initialZone) ? initialZone : deviceTimezone())
const initialDate = props.query.date || ''
const chosenDate = ref(/^\d{4}-\d{2}-\d{2}$/.test(initialDate) && dateKey(parseDate(initialDate)) === initialDate ? initialDate : dateKey())
const calendar = ref<'solar' | 'lunar'>('solar')
const lunar = ref({ year: '', month: '', day: '' })
const repeat = ref<Repeat>('单次')
const overflow = ref<Overflow>('skip')
const reminder = ref(false)
const birthday = ref(false)
const sourceId = ref('')
const sourceName = ref('')
const profileOverride = ref('')
const profile = computed(() => savedProfiles.value.find(item => item.id === profileOverride.value) || defaultProfile.value)
const importedBirthday = computed(() => events.state.value.find(item => item.birthday && item.source_profile_id === profile.value?.id))
const occurrences = computed(() => events.state.value.map(item => ({ item, date: nextOccurrence(item) }))
  .sort((left, right) => (left.date || '9999').localeCompare(right.date || '9999')))
const lastReminder = computed(() => reminderLog.state.value[eventId.value])
const deliveryLabels = { system: '浏览器通知', in_app: '应用内提醒', denied: '浏览器拒绝，改用应用内提醒', failed: '系统通知未送达，改用应用内提醒' }
const reminderStatus = computed(() => {
  if (!preferences.state.value.reminders) return '全站提醒已关闭，可在设置中恢复。'
  if (reminderDelivery.value === 'denied') return '浏览器拒绝了系统通知。事件仍会在应用打开时提醒。'
  if (reminderDelivery.value === 'failed') return '当前设备无法送达系统通知。事件仍会在应用打开时提醒。'
  if (reminderDelivery.value === 'granted') return '已授权系统通知。事件当天打开应用时会提示。'
  return '事件当天打开应用时会提示。'
})

function lunarInput(date: string, leap: boolean) {
  const [year = '', month = '', day = ''] = date.split('-')
  return { year, month: String(Number(month) * (leap ? -1 : 1)), day: String(Number(day)) }
}

function setCalendar(value: 'solar' | 'lunar') {
  if (calendar.value === value) return
  if (value === 'lunar') {
    const day = solarDateToLunar(chosenDate.value)
    lunar.value = { year: String(day.year), month: String(day.month), day: String(day.day) }
  } else if (lunar.value.year && lunar.value.month && lunar.value.day) {
    try { chosenDate.value = eventSolarDate(lunarParts()) }
    catch { /* Keep the last valid civil date while the lunar fields are edited. */ }
  }
  calendar.value = value
}

function lunarParts(): LunarEventDay {
  const month = Number(lunar.value.month)
  return { year: Number(lunar.value.year), month: Math.abs(month), day: Number(lunar.value.day), leap_month: month < 0 }
}

function useEvent(item: CalendarEvent) {
  title.value = item.title
  note.value = item.note || ''
  chosenDate.value = item.date
  repeat.value = item.repeat
  overflow.value = item.overflow || 'skip'
  reminder.value = item.reminder
  birthday.value = item.birthday
  timeZone.value = item.timezone || deviceTimezone()
  sourceId.value = item.source_profile_id || ''
  sourceName.value = item.source_profile_name || ''
  if (item.lunar) {
    calendar.value = 'lunar'
    lunar.value = {
      year: String(item.lunar.year), month: String(item.lunar.month * (item.lunar.leap_month ? -1 : 1)), day: String(item.lunar.day),
    }
  }
}

onMounted(async () => {
  readReminderPermission()
  try {
    if (live) {
      await restoreIdentity()
      if (props.view === 'event-edit' && !props.query.id) await refreshBirthProfiles()
      if (!props.query.id || !current.value || current.value.online) await refreshCalendarEvents()
    }
    if (current.value) useEvent(current.value)
    checkEventReminders()
  } catch (cause) {
    if (current.value) useEvent(current.value)
    error.value = apiMessage(cause)
  } finally {
    loading.value = false
  }
})

function fromProfile() {
  const selected = profile.value
  if (!selected || importedBirthday.value) return
  sourceId.value = selected.id
  sourceName.value = selected.name
  title.value = selected.name + '的生日'
  chosenDate.value = selected.date
  timeZone.value = selected.timezone || deviceTimezone()
  repeat.value = '每年'
  birthday.value = true
  if (selected.lunarBirth) {
    calendar.value = 'lunar'
    lunar.value = lunarInput(selected.lunarBirth.date, selected.lunarBirth.leap)
  } else calendar.value = 'solar'
}

async function save() {
  if (!title.value.trim() || pending.value) return
  pending.value = true
  error.value = ''
  try {
    const lunarDate = calendar.value === 'lunar' ? lunarParts() : undefined
    const date = lunarDate ? eventSolarDate(lunarDate) : chosenDate.value
    const value = await saveCalendarEvent({
      id: eventId.value, title: title.value.trim(), note: note.value.trim(), date, timezone: timeZone.value.trim() || deviceTimezone(),
      repeat: repeat.value, overflow: overflow.value, birthday: birthday.value, reminder: reminder.value, lunar: lunarDate,
      source_profile_id: sourceId.value || undefined, source_profile_name: sourceName.value || undefined,
    })
    if (value) {
      checkEventReminders()
      returnToCalendar()
    }
  } catch (cause) {
    error.value = cause instanceof Error && cause.message === '所选农历月没有这一天。' ? cause.message : apiMessage(cause)
  } finally {
    pending.value = false
  }
}

function returnToCalendar() {
  const target = calendarEventReturn(props.query)
  if (target) void back(target)
  else void go(destination('account', 'events'), 'replace')
}

function remove() {
  const item = current.value
  if (!item || pending.value) return
  confirmAction('删除事件？', '这条事件及后续的重复提醒会从私人日历移除。', async () => {
    pending.value = true
    try {
      if (await removeCalendarEvent(item)) returnToCalendar()
    } catch (cause) { toast(apiMessage(cause)) }
    finally { pending.value = false }
  })
}

function status(date: string | undefined, timezone?: string) {
  if (!date) return '已结束'
  const days = countdown(date, timezone)
  return days === 0 ? '今天' : days > 0 ? '还有 ' + days + ' 天' : '已过去 ' + Math.abs(days) + ' 天'
}
</script>

<template>
  <view class="content-width stack">
    <text v-if="error" class="notice error" role="alert">{{ error }}</text>
    <template v-if="view === 'events'">
      <view v-if="occurrences[0]?.date" class="panel stack">
        <text class="muted small">仅自己 · 最近的特别日期</text>
        <text class="panel-head">{{ occurrences[0].item.title }}</text>
        <text class="gold">{{ displayDate(occurrences[0].date) }} · {{ status(occurrences[0].date, occurrences[0].item.timezone) }}</text>
        <NavLink class="link" :to="destination('today', 'calendar', { date: occurrences[0].date, timezone: occurrences[0].item.timezone, pane: 'private' })">在日历看这一天</NavLink>
      </view>
      <view class="actions">
        <NavLink class="btn primary" :to="destination('account', 'event-edit')">添加事件</NavLink>
        <NavLink class="btn" :to="destination('today', 'calendar')">查看日历</NavLink>
      </view>
      <view class="panel stack">
        <text v-if="live && (!identity || identity.is_guest)" class="muted small">访客的私人事件保存在当前设备。</text>
        <text v-if="loading" class="muted">正在读取私人事件…</text>
        <NavLink v-for="{ item, date } in occurrences" :key="item.id" class="row-link event-row"
          :to="destination('account', 'event-edit', { id: item.id })">
          <AppIcon :name="item.birthday ? 'today' : 'note'" />
          <view class="stack event-copy"><text>{{ item.title }}</text>
            <text class="muted small">{{ displayDate(date || item.date) }} · {{ item.repeat }}{{ item.reminder ? ' · 提醒已选' : '' }}</text>
          </view>
          <text class="gold small">{{ status(date || (item.repeat === '单次' ? item.date : undefined), item.timezone) }}</text>
        </NavLink>
        <text v-if="!loading && !occurrences.length" class="muted">暂无私人事件。</text>
      </view>
    </template>
    <text v-else-if="loading" class="panel muted" role="status">正在读取事件…</text>
    <text v-else-if="query.id && !current" class="panel muted">这条事件已删除或当前账号无权查看。</text>
    <view v-else class="panel stack event-form">
      <text class="muted small">仅自己</text>
      <view><text class="field-label">事件名称</text><input v-model="title" class="field" aria-label="事件名称" maxlength="48" placeholder="例如第一次观星" /></view>
      <view v-if="detailsOpen || calendar === 'lunar'" class="chips">
        <button class="chip" :class="{ selected: calendar === 'solar' }" @tap="setCalendar('solar')">公历</button>
        <button class="chip" :class="{ selected: calendar === 'lunar' }" @tap="setCalendar('lunar')">农历</button>
      </view>
      <DateField v-if="calendar === 'solar'" v-model="chosenDate" label="目标日期" start="1901-01-01" />
      <LunarBirthField v-else v-model="lunar" :last-year="2099" />
      <text v-if="sourceName" class="muted small">导入来源 · {{ sourceName }} · 出生日期、时区及闰月标记 · 每年重复</text>
      <view class="actions">
        <button class="btn primary" :disabled="!title.trim() || pending || loading" @tap="save">{{ pending ? '正在保存…' : '保存事件' }}</button>
        <button class="link" :aria-expanded="detailsOpen" @tap="detailsOpen = !detailsOpen">{{ detailsOpen ? '收起事件选项' : '生日导入、农历与提醒' }}</button>
      </view>
      <template v-if="detailsOpen">
      <view v-if="!query.id && profile" class="stack">
        <BirthProfilePicker :model-value="profile.id" :items="savedProfiles" @update:model-value="profileOverride = $event" />
        <NavLink v-if="importedBirthday" class="link" :to="destination('account', 'event-edit', { id: importedBirthday.id })">查看已导入的生日</NavLink>
        <button v-else class="btn" @tap="fromProfile">导入 {{ profile.name }} 的生日</button>
      </view>
      <view><text class="field-label">私人备注</text><textarea v-model="note" class="field area" aria-label="私人备注" maxlength="500" placeholder="写下想记住的细节" /></view>
      <view>
        <text class="field-label">事件时区</text>
        <input v-model="timeZone" class="field" aria-label="事件时区" maxlength="64" placeholder="Asia/Shanghai" />
        <text class="muted small">全天事件保留所选日期，倒数和提醒按此时区计算。</text>
      </view>
      <SelectField label="重复方式" :model-value="repeat" :options="['单次', '每周', '每月', '每年'].map(value => ({ value, label: value }))"
        @update:model-value="repeat = $event as Repeat" />
      <SelectField v-if="repeat === '每月' || repeat === '每年'" label="遇到没有对应日的月份" :model-value="overflow"
        :options="[{ value: 'skip', label: '跳过这次' }, { value: 'last_day', label: '在当月最后一天' }]"
        @update:model-value="overflow = $event as Overflow" />
      <text v-if="calendar === 'lunar' && repeat === '每年' && Number(lunar.month) < 0" class="muted small">每年仅在所选闰月出现时重复。</text>
      <text v-if="calendar === 'lunar' && repeat === '每月'" class="muted small">闰月作为独立的一个月重复。</text>
      <view class="switch-row"><text>生日事件</text><AppSwitch label="生日事件" :checked="birthday" @change="birthday = $event" /></view>
      <view class="switch-row"><text>事件当天提醒</text><AppSwitch label="事件当天提醒" :checked="reminder" @change="reminder = $event" /></view>
      <view v-if="reminder" class="stack">
        <text class="muted small">{{ reminderStatus }}</text>
        <button v-if="reminderDelivery === 'supported'" class="btn" @tap="requestCalendarPermission">授权浏览器通知</button>
      </view>
      <text v-if="lastReminder" class="muted small">本机上次提醒 · {{ displayDate(lastReminder.day) }} · {{ deliveryLabels[lastReminder.outcome] }}</text>
      </template>
      <view class="actions">
        <NavLink v-if="current?.birthday" class="btn" :to="destination('account', 'share-preview', { id: current.id, kind: 'event' })">预览生日祝福</NavLink>
        <button v-if="current" class="btn" :disabled="pending" @tap="remove">删除事件</button>
      </view>
    </view>
  </view>
</template>
<style scoped>
.event-form { max-width: 680px; border-color: #c69f6d68; }
.event-row { justify-content: flex-start; align-items: center; gap: 14px; }
.event-copy { flex: 1; min-width: 0; gap: 3px; overflow-wrap: anywhere; }
.event-row .app-icon { width: 30px; height: 30px; flex: 0 0 auto; }
</style>
