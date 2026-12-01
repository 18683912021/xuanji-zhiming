import { birthInput, BEIJING_TIME_ZONE } from '../account/birth'
import type { BirthProfile } from '../account/state'

export type PlaceSource = {
  source: 'geonames' | 'manual'
  precision: 'city' | 'coordinates'
  id?: number | null
  version?: string | null
}

export type ChartSite = {
  place: string
  longitude: string
  latitude: string
  timezone: string
  reference?: PlaceSource
}

export type ChartBirth = { clock: string; fold: string; site: ChartSite }

export const emptySite = (timezone = ''): ChartSite => ({ place: '', longitude: '', latitude: '', timezone })

export function chartBirth(profile?: BirthProfile): ChartBirth {
  return {
    clock: profile?.time || '', fold: profile?.occurrence || '',
    site: profile ? {
      place: profile.city, longitude: profile.longitude?.toString() || '', latitude: profile.latitude?.toString() || '',
      timezone: birthInput(profile.date, profile.time, profile.timezone).timezone,
      reference: profile.placeSource,
    } : emptySite(BEIJING_TIME_ZONE),
  }
}

export function chartSite(site: ChartSite) {
  const latitude = site.latitude.trim() ? Number(site.latitude) : NaN
  const longitude = site.longitude.trim() ? Number(site.longitude) : NaN
  if (!site.timezone.trim() || !Number.isFinite(latitude) || !Number.isFinite(longitude) || Math.abs(latitude) >= 90 || Math.abs(longitude) > 180) return
  return {
    place: site.place.trim(), latitude, longitude,
    place_source: site.reference,
  }
}

export function chartBirthInput(profile: Pick<BirthProfile, 'date' | 'lunarBirth'>, draft: ChartBirth, date = profile.date, onlyDate = false) {
  const lunar = date === profile.date ? profile.lunarBirth : undefined
  const clock = onlyDate ? '' : draft.clock.trim()
  return {
    birth: birthInput(lunar?.date || date, clock, draft.site.timezone.trim(), lunar ? 'lunar' : 'solar', lunar?.leap, draft.fold),
    time_precision: clock ? (clock.length > 5 ? 'second' : 'minute') : undefined,
  }
}

export function siteFromPayload(
  original: ChartSite,
  location: { place?: string; longitude?: number | null; latitude?: number | null; place_source?: PlaceSource | null; timezone?: string },
): ChartSite {
  return {
    place: location.place || '', longitude: location.longitude?.toString() || '', latitude: location.latitude?.toString() || '',
    timezone: location.timezone || original.timezone, reference: location.place_source || undefined,
  }
}

export const placePrecision = (source?: PlaceSource | null) => source?.source === 'geonames'
  ? 'GeoNames · 城市级' : source?.source === 'manual' ? '自填坐标' : '历史坐标'

export function chartInputValue(event: Event) {
  return (event as CustomEvent<{ value: string }>).detail?.value ?? (event.target as HTMLInputElement | null)?.value ?? ''
}
