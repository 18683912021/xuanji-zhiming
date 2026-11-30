import { api } from '../../shared/api'

export interface AlmanacSource { name: string; version: string; url: string; basis: string }
export interface AlmanacDay {
  date: string; lunar: string; year_pillar: string; month_pillar: string; day_pillar: string
  yi: string[]; ji: string[]; clash: string; sha: string
  directions: { name: string; value: string }[]
  hours: { pillar: string; start: string; end: string; yi: string[]; ji: string[]; clash: string; sha: string }[]
  source: AlmanacSource
}
export interface AuspiciousOptions { activities: string[]; max_days: number; source: AlmanacSource }
export interface AuspiciousPage {
  items: { date: string; lunar: string; day_pillar: string; clash: string; sha: string; matched: string[] }[]
  total: number
  next_offset: number | null
  excluded: { weekday: number; taboo: number; not_listed: number }
  source: AlmanacSource
  activity: string
  activity_key: string
}
export interface AuspiciousQuery { start: string; end: string; activity: string; weekends_only: boolean }

export function fetchAlmanac(day: string) {
  return api<AlmanacDay>('/calendar/almanac?day=' + encodeURIComponent(day))
}

export function fetchAuspicious(query: AuspiciousQuery, offset = 0) {
  const params = Object.entries({ ...query, offset })
    .map(([name, value]) => name + '=' + encodeURIComponent(String(value)))
    .join('&')
  return api<AuspiciousPage>('/calendar/auspicious?' + params)
}
