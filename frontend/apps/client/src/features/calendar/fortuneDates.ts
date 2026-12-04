import { displayDate, offsetDate, parseDate } from '../../shared/storage'
import { supportedCalendarDate } from './calendar'

export type FortuneDateUnit = 'day' | 'week' | 'month' | 'year'

export function fortuneDateOffset(day: string, unit: FortuneDateUnit, offset: number) {
  if (unit === 'day' || unit === 'week') return offsetDate(day, offset * (unit === 'week' ? 7 : 1))
  const date = parseDate(day)
  const year = date.getUTCFullYear() + (unit === 'year' ? offset : 0)
  const month = date.getUTCMonth() + (unit === 'month' ? offset : 0)
  const monthEnd = new Date(Date.UTC(year, month + 1, 0)).getUTCDate()
  return new Date(Date.UTC(year, month, Math.min(date.getUTCDate(), monthEnd))).toISOString().slice(0, 10)
}

export function fortuneDateLabel(day: string, unit: FortuneDateUnit) {
  if (unit === 'year') return day.slice(0, 4) + ' 年'
  if (unit === 'month') return displayDate(day).slice(0, 7)
  if (unit === 'week') {
    const start = offsetDate(day, -((parseDate(day).getUTCDay() + 6) % 7))
    return displayDate(start) + ' 周起'
  }
  return displayDate(day)
}

export function fortuneDateOptions(anchor: string, unit: FortuneDateUnit, dayOffset = 0) {
  if (!supportedCalendarDate(anchor)) return []
  return Array.from({ length: 9 }, (_, index) => fortuneDateOffset(anchor, unit, index - 2))
    .filter(day => supportedCalendarDate(day) && supportedCalendarDate(offsetDate(day, dayOffset)))
    .map(day => ({ day, label: fortuneDateLabel(offsetDate(day, dayOffset), unit) }))
}
