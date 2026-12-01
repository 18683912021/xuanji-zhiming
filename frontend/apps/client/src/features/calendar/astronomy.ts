import { api } from '../../shared/api'
import { dateKey, localStore } from '../../shared/storage'

export interface CalendarSource { name: string; url: string; version?: string; reference?: string }
type HolidaySource = CalendarSource & { year: number }
export interface AstronomicalEvent {
  id: string; kind: 'phase' | 'term' | 'aspect' | 'station' | 'ingress'; name: string; utc: string; local: string; date: string
  precision: string; source: CalendarSource
}
interface CalendarDate {
  date: string
  mansion?: { name: string; group: string; luminary: string; animal: string; basis: string }
  lunar: { label: string; day: number; leap_month: boolean }
  festivals: string[]
  gregorian_festivals: string[]
  holiday: { kind: 'work' | 'holiday'; name: string } | null
}
export interface CalendarDetail extends CalendarDate {
  events: AstronomicalEvent[]
  holiday_source: CalendarSource | null
  holiday_sources: HolidaySource[]
  lunar_source: CalendarSource
  moon_phase: { name: string; illumination: number; elongation: number; sample: string; timezone: string; basis: 'local_noon' }
}
export interface CalendarMonth {
  month: string; timezone: string; days: CalendarDate[]; events: AstronomicalEvent[]
  holiday_source: CalendarSource | null
  holiday_sources: HolidaySource[]
  lunar_source?: CalendarSource
}

export const zoneOptions = [
  { value: 'Asia/Shanghai', label: '北京时间' },
  { value: 'UTC', label: '协调世界时' },
  { value: 'Europe/London', label: '伦敦' },
  { value: 'America/New_York', label: '纽约' },
  { value: 'America/Los_Angeles', label: '洛杉矶' },
  { value: 'Asia/Tokyo', label: '东京' },
  { value: 'Australia/Sydney', label: '悉尼' },
]

export function validZone(zone?: string): zone is string {
  if (!zone || zone.length > 64) return false
  try { return Boolean(new Intl.DateTimeFormat('en', { timeZone: zone }).resolvedOptions().timeZone) }
  catch { return false }
}

export function dateInZone(zone: string, instant = new Date()) {
  try {
    const parts = new Intl.DateTimeFormat('en-CA', { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(instant)
    return ['year', 'month', 'day'].map(type => parts.find(part => part.type === type)?.value).join('-')
  } catch { return dateKey(instant) }
}

export function astronomicalEventDate(id: string | undefined, zone: string) {
  const parts = /^(?:phase|term|aspect|station|ingress)-(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z(?:-[a-z0-9-]+)?$/.exec(id || '')
  if (!parts) return
  const instant = new Date(parts[1] + '-' + parts[2] + '-' + parts[3] + 'T' + parts[4] + ':' + parts[5] + ':' + parts[6] + 'Z')
  if (Number.isFinite(instant.getTime())) return dateInZone(zone, instant)
}

export const calendarSelection = localStore<{ date?: string; timezone: string }>('calendar-selection', { timezone: 'Asia/Shanghai' })

export function fetchCalendarDetail(date: string, zone: string) {
  return api<CalendarDetail>('/calendar/day?timeline=true&day=' + date + '&timezone=' + encodeURIComponent(zone))
}

export function fetchCalendarMonth(date: string, zone: string) {
  return api<CalendarMonth>('/calendar/month?timeline=true&year=' + date.slice(0, 4) + '&month=' + date.slice(5, 7) + '&timezone=' + encodeURIComponent(zone))
}

export function fetchCalendarTerms(year: string, zone: string) {
  return api<{ events: AstronomicalEvent[] }>('/calendar/terms?year=' + year + '&timezone=' + encodeURIComponent(zone))
}
