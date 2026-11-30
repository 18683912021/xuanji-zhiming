import type { Calendar } from '../charts/bazi'

export const BEIJING_TIME_ZONE = 'Asia/Shanghai'
const oldZones: Record<string, string> = {
  'UTC+08:00': BEIJING_TIME_ZONE,
  'UTC+00:00': 'Etc/UTC',
  'UTC+09:00': 'Asia/Tokyo',
  'UTC-05:00': 'Etc/GMT+5',
}
function normalizeBirthTimezone(timezone: string) {
  return (oldZones[timezone] || timezone) || BEIJING_TIME_ZONE
}

export function birthTimezoneLabel(timezone: string) {
  const zone = normalizeBirthTimezone(timezone)
  return zone === BEIJING_TIME_ZONE ? '北京时间' : zone
}

export const clockOccurrences = [
  { value: '', label: '默认（未重复）' },
  { value: '0', label: '第一次出现' },
  { value: '1', label: '第二次出现' },
]

export function birthInput(date: string, time: string, timezone: string, calendar: Calendar = 'solar', leap = false, occurrence = '') {
  const [year, month, day] = date.split('-').map(Number)
  const fold = time && (occurrence === '0' || occurrence === '1') ? Number(occurrence) : undefined
  return { year, month, day, birth_time: time || null, timezone: normalizeBirthTimezone(timezone), calendar, leap_month: leap, fold }
}

export function deviceTimezone() {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Shanghai'
  } catch {
    return 'Asia/Shanghai'
  }
}
