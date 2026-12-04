import type { FortuneReferenceIndex } from '../calendar/fortuneReference'
import { destination } from '../../shared/navigation'
import type { NatalResult } from './astro'
import type { DailyMark } from './personalDaily'

export const periods = [
  { value: 'day', label: '日' }, { value: 'week', label: '周' },
  { value: 'month', label: '月' }, { value: 'year', label: '年' },
] as const
export type Period = typeof periods[number]['value']

export function personalPeriodTarget(period: Period, date: string, timezone: string, id?: string, sample?: boolean, from?: string) {
  return destination('today', 'personal', { period, date, timezone, id, sample: sample ? '1' : undefined, from })
}

export interface PeriodEvent {
  first: string; second: string; angle: number; name: string; transit_name: string; natal_name: string
  exact_at: string; local: string; date: string; separation: number; orb: number; transit_longitude: number
  retrograde: boolean
  day_marks?: DailyMark[]
  window_orb?: number
}
export interface PeriodSection { start: string; end: string; count: number; events: PeriodEvent[] }
export interface PersonalPeriod {
  version: string; ephemeris_version: string; date: string; period: Period; start: string; end: string
  timezone: string; utc_start: string; utc_end: string; next: string | null; previous: string | null
  subject: { kind: 'profile' | 'sample' | 'natal'; name: string; id?: string; revision: string; profile_id?: string }
  natal: NatalResult
  index?: FortuneReferenceIndex
  theme: string; summary: string; action: string; count: number; scope: string
  events: PeriodEvent[]; sections: PeriodSection[]
}
export interface PeriodInput {
  date: string; timezone: string; period: Period; profile_id?: string; natal_id?: string; source_revision?: string
}
export const periodEventTitle = (event: PeriodEvent) => event.transit_name + '与本命' + event.natal_name + ' · ' + event.name
export const periodEventKey = (event: PeriodEvent) => [event.first, event.second, event.angle, event.exact_at].join('~')
