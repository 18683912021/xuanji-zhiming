import { computed, shallowRef, watch, type Ref } from 'vue'
import { api, live } from '../../shared/api'
import { todayClock, todayMoment, zonedDay } from '../calendar/todayClock'
import type { AstronomicalEvent } from '../calendar/astronomy'
import { signs, type Zodiac } from './zodiac'

export type FortunePeriod = 'today' | 'tomorrow' | 'week' | 'month' | 'year'

export interface Fortune {
  sign: string
  date: string
  anchor: string
  period: FortunePeriod
  start_date: string
  end_date: string
  timezone: string
  availability: 'published' | 'missing'
  content_kind: 'base_editorial' | 'period_editorial' | 'transit_theme'
  content_version: string
  revision?: number
  primary_topic?: string | null
  previous_published_start?: string | null
  source: string
  basis?: string
  published_at?: string
  summary: string
  action?: string
  review_points?: { label: string; content: string }[]
  relationship: string
  sections: { id: string; title: string; content: string }[]
  cultural: { color?: string; number?: number; direction?: string }
}
interface CalendarInfo {
  date: string
  lunar: { label: string }
  solar_term: string | null
  festivals: string[]
  moon_phase?: { name: string; elongation: number; timezone: string }
  events?: AstronomicalEvent[]
}

export async function refreshZodiac() {
  if (!live) return
  const items = await api<Zodiac[]>('/zodiac')
  if (items.length === 12) signs.splice(0, signs.length, ...items)
}

export function useFortune(sign: Readonly<Ref<Zodiac>>, date: Readonly<Ref<string>>) {
  return useFortunePeriod(sign, date, shallowRef('today')).result
}

export function useFortunePeriod(sign: Readonly<Ref<Zodiac>>, date: Readonly<Ref<string>>, period: Readonly<Ref<FortunePeriod>>,
  pinned?: { timezone: Readonly<Ref<string>>; revision: Readonly<Ref<number | undefined>> }) {
  const result = shallowRef<Fortune>()
  const loading = shallowRef(false)
  const failed = shallowRef(false)
  const refresh = shallowRef(0)
  const timezone = computed(() => pinned?.timezone.value || todayClock.value.timezone)
  const revision = computed(() => pinned?.revision.value)
  const clockDay = computed(() => date.value ? '' : zonedDay(new Date(todayMoment.value), timezone.value))
  watch([sign, date, period, refresh, timezone, revision, clockDay], ([current, day, cycle, _count, zone, edition], _old, onCleanup) => {
    result.value = undefined
    failed.value = false
    if (!live) return
    let active = true
    loading.value = true
    onCleanup(() => { active = false })
    const params = 'period=' + cycle + '&timezone=' + encodeURIComponent(zone)
      + (day ? '&day=' + encodeURIComponent(day) : '') + (edition ? '&revision=' + edition : '')
    void api<Fortune>('/fortune/' + current.id + '?' + params)
      .then((data) => { if (active) result.value = data })
      .catch(() => { if (active) failed.value = true })
      .finally(() => { if (active) loading.value = false })
  }, { immediate: true })
  return { result, loading, failed, timezone, retry: () => { refresh.value++ } }
}

export function useCalendar(date: Readonly<Ref<string>>) {
  return useCalendarStatus(date).result
}

export function useCalendarStatus(date: Readonly<Ref<string>>, timeline = false) {
  const result = shallowRef<CalendarInfo>()
  const failed = shallowRef(false)
  const loading = shallowRef(false)
  const refresh = shallowRef(0)
  watch([date, () => todayClock.value.timezone, refresh], ([day, timezone], _old, onCleanup) => {
    result.value = undefined
    failed.value = false
    if (!live) return
    let active = true
    loading.value = true
    onCleanup(() => { active = false })
    const query = 'day=' + encodeURIComponent(day) + '&timezone=' + encodeURIComponent(timezone) + (timeline ? '&timeline=true' : '')
    void api<CalendarInfo>('/calendar/day?' + query)
      .then((data) => { if (active) result.value = data })
      .catch(() => { if (active) failed.value = true })
      .finally(() => { if (active) loading.value = false })
  }, { immediate: true })
  return { result, failed, loading, retry: () => { refresh.value++ } }
}
