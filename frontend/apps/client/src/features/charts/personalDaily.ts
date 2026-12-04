import type { FortuneCulture, FortuneReferenceIndex } from '../calendar/fortuneReference'
import { computed, shallowRef, watch, type Ref } from 'vue'
import type { BirthProfile } from '../account/state'
import { ApiError, api, apiMessage, identity, live } from '../../shared/api'
import { destination } from '../../shared/navigation'
import type { AstroAspect, NatalResult, TransitAspect } from './astro'

export type DailyMark = { kind: 'start' | 'ongoing' | 'exact' | 'ended'; utc: string; local: string }
export interface DailyAspect extends AstroAspect {
  id: string; transit_name: string; natal_name: string; phase: TransitAspect['phase']
  transit_longitude: number; natal_longitude: number; observed_at: string; observed_local: string
  marks: DailyMark[]
}
export interface PersonalDaily {
  day: string; timezone: string; sample: boolean; day_start: string; day_end: string
  orb_limit: number; rules_version: string; ephemeris_version: string; editorial_version: string
  index?: FortuneReferenceIndex
  cultural?: FortuneCulture
  source_revision?: string
  editorial: { theme: string; focus: string; note: string | null }
  facts: {
    natal: NatalResult; events: DailyAspect[]; total: number; missing: ('time' | 'location')[]
    location_basis: 'geonames' | 'manual' | 'coordinates' | 'example' | null
  }
}

export type DailyEventSnapshot = Pick<PersonalDaily, 'day' | 'timezone' | 'day_start' | 'day_end' | 'orb_limit' | 'rules_version' | 'ephemeris_version'> & {
  name: string
  event: DailyAspect
}
export type DailyOverviewSnapshot = Omit<DailyEventSnapshot, 'event'> & {
  event: null
  overview: { theme: string; action: string; natal_signs: Record<string, string>; missing: string[] }
}

export const markLabels = { start: '开始', ongoing: '进行中', exact: '精确', ended: '已过' }
export const phaseLabels = { applying: '入相', exact: '精确', separating: '出相', stationary: '接近停滞' }
export const aspectTitle = (item: DailyAspect) => item.transit_name + '与本命' + item.natal_name + ' · ' + item.name
export const leadMark = (item: DailyAspect) => item.marks.find(mark => mark.kind === 'exact') || item.marks[0]
export const clockText = (value: string) => value.slice(11, 19)
export const personalDayTarget = (day: string, timezone: string, profile?: string, sample?: boolean) =>
  destination('today', 'personal', { date: day, timezone, id: profile, sample: sample ? '1' : undefined })

const cache = new Map<string, PersonalDaily>()
const requests = new Map<string, Promise<PersonalDaily>>()
watch(() => identity.value?.id, () => { cache.clear(); requests.clear() }, { flush: 'sync' })

export function usePersonalDaily(day: Readonly<Ref<string>>, zone: Readonly<Ref<string>>,
  profile: Readonly<Ref<BirthProfile | undefined>>, enabled: Readonly<Ref<boolean>>, event?: string) {
  const loaded = shallowRef<{ key: string; value: PersonalDaily }>()
  const pending = shallowRef(false)
  const issue = shallowRef('')
  const retryKey = shallowRef(0)
  const owner = computed(() => identity.value?.id)
  const key = computed(() => {
    const item = profile.value
    return JSON.stringify([item ? owner.value : 'sample', day.value, zone.value, item?.id,
      item?.date, item?.lunarBirth, item?.time, item?.timezone, item?.occurrence, item?.city, item?.longitude, item?.latitude, item?.placeSource, event])
  })
  const result = computed(() => loaded.value?.key === key.value ? loaded.value.value : undefined)
  const retry = () => { retryKey.value++ }

  watch([key, enabled, retryKey], ([fingerprint, active, retryVersion], previous, onCleanup) => {
    pending.value = false
    issue.value = ''
    if (!active) return
    const item = profile.value
    const cached = cache.get(fingerprint)
    loaded.value = cached ? { key: fingerprint, value: cached } : undefined
    if (cached && retryVersion === previous?.[2]) return
    if (!live || (item && (!identity.value || identity.value.is_guest))) {
      issue.value = '连接星历服务后可计算所选日期。'
      return
    }
    pending.value = true
    const account = owner.value
    let valid = true
    onCleanup(() => { valid = false })
    let request = requests.get(fingerprint)
    if (!request) {
      const body = { day: day.value, timezone: zone.value, event }
      request = api<PersonalDaily>(item ? '/readings/personal-daily/' + item.id + '/preview' : '/personal-daily/example',
        { method: 'POST', body })
      requests.set(fingerprint, request)
      const started = request
      void started.then(value => {
        if (owner.value !== account || requests.get(fingerprint) !== started) return
        if (cache.size >= 24) cache.delete(cache.keys().next().value!)
        cache.set(fingerprint, value)
      }, () => undefined).finally(() => {
        if (requests.get(fingerprint) === started) requests.delete(fingerprint)
      })
    }
    void request.then(value => {
      if (valid && owner.value === account) loaded.value = { key: fingerprint, value }
    }).catch((cause: unknown) => {
      if (!valid || owner.value !== account) return
      issue.value = !(cause instanceof ApiError) || cause.status === 0
        ? '星历暂时无法连接，请联网后重试。' : apiMessage(cause)
    }).finally(() => { if (valid) pending.value = false })
  }, { immediate: true })
  return { result, pending, issue, retry }
}
