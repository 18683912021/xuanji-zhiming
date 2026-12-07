import type { FortuneCulture } from '../calendar/fortuneReference'
import { computed, shallowRef, watch, type Ref } from 'vue'
import { api, live } from '../../shared/api'
import { todayClock, todayMoment, zonedDay } from '../calendar/todayClock'
import type { AstronomicalEvent } from '../calendar/astronomy'
import { signs, type Zodiac } from './zodiac'
import { clientPlatform } from './contentOps'

export type FortunePeriod = 'today' | 'tomorrow' | 'week' | 'month' | 'year'

export interface Fortune {
  sign: string
  date: string
  anchor: string
  period: FortunePeriod
  start_date: string
  end_date: string
  timezone: string
  availability: 'published' | 'reference' | 'missing'
  content_kind: 'base_editorial' | 'period_editorial' | 'transit_theme'
  content_version: string
  revision?: number
  content_revision?: number
  primary_topic?: string | null
  previous_published_start?: string | null
  source: string
  basis?: string
  published_at?: string
  summary: string
  action?: string
  overall_stars?: number
  stage?: { key: string; label: string; advice: string; elapsed: number; duration: number } | null
  review_points?: { label: string; content: string }[]
  relationship: string
  sections: { id: string; title: string; content: string }[]
  cultural: FortuneCulture
}
export interface FortuneSelection {
  sign: string
  day: string
  period: FortunePeriod
  timezone: string
  platform: 'h5' | 'mp-weixin'
  content_version: string
  revision?: number
  content_revision?: number
  stage_key?: string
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

// Only published public editions enter this cache. A different date, zone or revision gets a separate entry.
const publishedEditions = new Map<string, { value: Fortune; readAt: string }>()
export function useFortunePeriod(sign: Readonly<Ref<Zodiac | undefined>>, date: Readonly<Ref<string>>, period: Readonly<Ref<FortunePeriod>>,
  pinned?: { timezone: Readonly<Ref<string>>; revision: Readonly<Ref<number | undefined>>; contentRevision?: Readonly<Ref<number | undefined>>; keepPublished?: boolean }) {
  const result = shallowRef<Fortune>()
  const readAt = shallowRef('')
  const loading = shallowRef(false)
  const failed = shallowRef(false)
  const refresh = shallowRef(0)
  const timezone = computed(() => pinned?.timezone.value || todayClock.value.timezone)
  const revision = computed(() => pinned?.revision.value)
  const contentRevision = computed(() => pinned?.contentRevision?.value)
  const clockDay = computed(() => date.value ? '' : zonedDay(new Date(todayMoment.value), timezone.value))
  watch([sign, date, period, refresh, timezone, revision, contentRevision, clockDay], ([current, day, cycle, _count, zone, edition, published], _old, onCleanup) => {
    const key = JSON.stringify([current?.id, day || clockDay.value, cycle, zone, edition || 0, published || 0])
    const previous = current && pinned?.keepPublished ? publishedEditions.get(key) : undefined
    result.value = previous?.value
    readAt.value = previous?.readAt || ''
    failed.value = false
    loading.value = Boolean(current && live)
    if (!current || !live) return
    let active = true
    onCleanup(() => { active = false })
    const params = 'period=' + cycle + '&timezone=' + encodeURIComponent(zone) + '&platform=' + clientPlatform()
      + (day ? '&day=' + encodeURIComponent(day) : '') + (edition ? '&revision=' + edition : '')
      + (published ? '&content_revision=' + published : '')
    void api<Fortune>('/fortune/' + current.id + '?' + params)
      .then((data) => {
        if (!active) return
        result.value = data
        if (!pinned?.keepPublished) return
        publishedEditions.delete(key)
        if (data.availability === 'published') {
          readAt.value = new Date().toISOString()
          publishedEditions.set(key, { value: data, readAt: readAt.value })
          if (publishedEditions.size > 24) publishedEditions.delete(publishedEditions.keys().next().value!)
        } else readAt.value = ''
      })
      .catch(() => { if (active) failed.value = true })
      .finally(() => { if (active) loading.value = false })
  }, { immediate: true })
  return { result, loading, failed, timezone, readAt, retry: () => { refresh.value++ } }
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
