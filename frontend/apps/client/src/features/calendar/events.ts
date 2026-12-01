import { Lunar, LunarMonth, Solar } from 'lunar-typescript'
import { accountStore, api, identity, live, requestId } from '../../shared/api'
import { dateKey, offsetDate } from '../../shared/storage'
import { decodeRouteValue, destination, type Query } from '../../shared/navigation'
import { supportedCalendarDate } from './calendar'
import { validZone } from './astronomy'

export type Repeat = '单次' | '每周' | '每月' | '每年'
export type Overflow = 'skip' | 'last_day'
export interface LunarEventDay { year: number; month: number; day: number; leap_month: boolean }
export interface CalendarEvent {
  id: string
  title: string
  note?: string
  date: string
  repeat: Repeat
  reminder: boolean
  birthday: boolean
  overflow?: Overflow
  timezone?: string
  lunar?: LunarEventDay | null
  source_profile_id?: string | null
  source_profile_name?: string | null
  online?: boolean
  syncId?: string
}

export const events = accountStore<CalendarEvent[]>('events', [])
let refreshing: { owner: string; work: Promise<void> } | undefined

const parts = (value: string) => value.split('-').map(Number) as [number, number, number]
const signedMonth = (lunar: LunarEventDay) => lunar.leap_month ? -lunar.month : lunar.month
const daysBetween = (a: string, b: string) => Math.round((Date.parse(a) - Date.parse(b)) / 86400000)

export function calendarEventReturn(query: Query) {
  if (!['calendar', 'star', 'almanac', 'perpetual'].includes(query.calendarView || '') || !supportedCalendarDate(query.calendarDay)) return
  const zone = decodeRouteValue(query.calendarZone)
  return destination('today', query.calendarView, { date: query.calendarDay,
    timezone: validZone(zone) ? zone : undefined, pane: 'private' })
}

export function eventDay(timezone = 'Asia/Shanghai') {
  try {
    const values = new Intl.DateTimeFormat('en-CA', {
      timeZone: timezone, year: 'numeric', month: '2-digit', day: '2-digit',
    }).formatToParts(new Date())
    return ['year', 'month', 'day'].map(name => values.find(part => part.type === name)?.value).join('-')
  } catch {
    return dateKey()
  }
}

export function eventSolarDate(value: LunarEventDay) {
  const month = signedMonth(value)
  const calendarMonth = LunarMonth.fromYm(value.year, month)
  if (!calendarMonth || value.day < 1 || value.day > calendarMonth.getDayCount()) throw new Error('所选农历月没有这一天。')
  return Lunar.fromYmd(value.year, month, value.day).getSolar().toYmd()
}

function compareDay(days: number, day: number, anchor: number, overflow?: Overflow) {
  return day === anchor || (overflow === 'last_day' && anchor > days && day === days)
}

export function happensOn(event: CalendarEvent, value = eventDay(event.timezone)) {
  if (event.date === value) return true
  if (value < event.date || event.repeat === '单次') return false
  if (event.repeat === '每周') return daysBetween(value, event.date) % 7 === 0
  const [year, month, day] = parts(value)
  if (event.lunar) {
    const lunar = Solar.fromYmd(year, month, day).getLunar()
    if (event.repeat === '每年' && lunar.getMonth() !== signedMonth(event.lunar)) return false
    const days = LunarMonth.fromYm(lunar.getYear(), lunar.getMonth())!.getDayCount()
    return compareDay(days, lunar.getDay(), event.lunar.day, event.overflow)
  }
  const [, anchorMonth, anchorDay] = parts(event.date)
  if (event.repeat === '每年' && month !== anchorMonth) return false
  const days = new Date(Date.UTC(year, month, 0)).getUTCDate()
  return compareDay(days, day, anchorDay, event.overflow)
}

export function nextOccurrence(event: CalendarEvent, from = eventDay(event.timezone)): string | undefined {
  if (event.date >= from) return event.date
  if (event.repeat === '单次') return
  if (event.repeat === '每年' && event.lunar) {
    const lunar = event.lunar
    const year = Solar.fromYmd(...parts(from)).getLunar().getYear()
    const month = signedMonth(lunar)
    for (let candidate = year; candidate <= 2099; candidate++) {
      const length = LunarMonth.fromYm(candidate, month)?.getDayCount()
      if (!length || (lunar.day > length && event.overflow !== 'last_day')) continue
      const next = Lunar.fromYmd(candidate, month, Math.min(lunar.day, length)).getSolar().toYmd()
      if (next >= from) return next
    }
    return
  }
  const limit = event.repeat === '每年' ? 366 * 8 : event.repeat === '每月' ? 62 : 6
  for (let step = 0; step <= limit; step++) {
    const day = offsetDate(from, step)
    if (day > '2099-12-31') return
    if (happensOn(event, day)) return day
  }
}

export function countdown(date: string, timezone?: string) {
  return daysBetween(date, eventDay(timezone))
}

function toWire(item: CalendarEvent) {
  return {
    title: item.title, note: item.note, date: item.date, repeat: item.repeat, overflow: item.overflow || 'skip',
    birthday: item.birthday, reminder: item.reminder, timezone: item.timezone || 'Asia/Shanghai',
    lunar: item.lunar || null, source_profile_id: item.source_profile_id || null,
  }
}

function store(item: CalendarEvent, previousId = item.id) {
  return events.write([item, ...events.state.value.filter(value => value.id !== previousId && value.id !== item.id)])
}

export async function refreshCalendarEvents() {
  const owner = identity.value
  if (!live || !owner || owner.is_guest) return
  if (refreshing?.owner === owner.id) return refreshing.work
  const work = (async () => {
    for (const event of events.state.value.filter(item => !item.online)) {
      if (identity.value?.id !== owner.id) return
      const syncId = event.syncId || requestId()
      if (!event.syncId && !store({ ...event, syncId })) continue
      const result = await api<CalendarEvent>('/me/events/' + syncId, { method: 'PUT', body: toWire(event) })
      if (identity.value?.id === owner.id) store({ ...result, online: true }, event.id)
    }
    const values = await api<CalendarEvent[]>('/me/events')
    if (identity.value?.id === owner.id) events.write([
      ...values.map(event => ({ ...event, online: true })), ...events.state.value.filter(event => !event.online),
    ])
  })()
  refreshing = { owner: owner.id, work }
  try { await work }
  finally { if (refreshing?.work === work) refreshing = undefined }
}

export async function saveCalendarEvent(event: CalendarEvent) {
  const owner = identity.value
  if (live && owner && !owner.is_guest) {
    if (refreshing?.owner === owner.id) await refreshing.work.catch(() => undefined)
    if (identity.value?.id !== owner.id) return
    const current = events.state.value.find(item => item.id === event.id)
    let id = current?.syncId || event.id
    if (!/^[a-f0-9-]{36}$/i.test(id)) {
      id = requestId()
      if (current && !store({ ...current, syncId: id })) return
    }
    const result = await api<CalendarEvent>('/me/events/' + id, { method: 'PUT', body: toWire(event) })
    if (identity.value?.id !== owner.id) return
    store({ ...result, online: true }, event.id)
    return result
  }
  return store(event) ? event : undefined
}

export async function removeCalendarEvent(item: CalendarEvent) {
  const owner = identity.value?.id
  if (item.online || item.syncId) await api('/me/events/' + (item.syncId || item.id), { method: 'DELETE' })
  if (identity.value?.id === owner)
    return events.write(events.state.value.filter(value => value.id !== item.id))
  return false
}
