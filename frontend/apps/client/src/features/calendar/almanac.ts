import { api } from '../../shared/api'
import { localStore } from '../../shared/storage'

export interface AlmanacSource {
  name: string; version: string; url: string; basis: string; rule_version: string; timezone: string
}
export interface AlmanacDay {
  date: string; lunar: string; year_pillar: string; month_pillar: string; day_pillar: string
  leap_month: boolean; term: string | null
  yi: string[]; ji: string[]; clash: string; sha: string
  duty?: { name: string; type: string; fortune: string }
  directions: { name: string; value: string }[]
  hours: { pillar: string; start: string; end: string; yi: string[]; ji: string[]; clash: string; sha: string }[]
  source: AlmanacSource
}
export interface AuspiciousOptions { activities: string[]; max_days: number; source: AlmanacSource }
export type ExclusionReason = 'weekday' | 'taboo' | 'not_listed'
export interface AuspiciousPage {
  items: { date: string; lunar: string; day_pillar: string; clash: string; sha: string; matched: string[] }[]
  total: number
  next_offset: number | null
  excluded: Record<ExclusionReason, number>
  exclusions: { date: string; reason: ExclusionReason; evidence: string }[]
  status: 'matched' | 'empty'
  query: AuspiciousQuery
  source: AlmanacSource
  activity: string
  activity_key: string
}
export interface AuspiciousQuery { start: string; end: string; activity: string; weekends_only: boolean }
export interface AuspiciousSearch {
  id: string
  anchor: string
  timezone: string
  page: AuspiciousPage
  selected?: string
  pageTop?: number
}

export const auspiciousSearches = localStore<AuspiciousSearch[]>('auspicious-searches', [])

export function saveAuspiciousSearch(search: AuspiciousSearch) {
  auspiciousSearches.write([search, ...auspiciousSearches.state.value.filter(item => item.id !== search.id)].slice(0, 3))
}

export function fetchAlmanac(day: string, includeHours = true) {
  return api<AlmanacDay>('/calendar/almanac?day=' + encodeURIComponent(day) + '&include_hours=' + includeHours)
}

export function fetchAuspicious(query: AuspiciousQuery, offset = 0) {
  const params = Object.entries({ ...query, offset })
    .map(([name, value]) => name + '=' + encodeURIComponent(String(value)))
    .join('&')
  return api<AuspiciousPage>('/calendar/auspicious?' + params)
}
