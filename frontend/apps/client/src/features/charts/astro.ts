import type { PlaceSource } from './chartBirth'
import { birthInput } from '../account/birth'
import type { BirthProfile } from '../account/state'
import { signById } from '../catalog/zodiac'
import { houses } from '../divination/content'

export interface AstroPlanet {
  id: string; name: string; longitude: number | null; sign: string | null; house?: number | null; retrograde: boolean | null
  speed?: number | null
  range?: { from: number; to: number; wraps_zero: boolean; signs: string[]; motion: 'variable' | 'retrograde' | 'direct' }
}
export interface AstroAspect {
  first: string; second: string; name: string; angle: number; separation?: number; orb: number
}
export interface NatalResult {
  mode?: 'timed' | 'date'
  house_system: string | null
  zodiac: string
  ascendant: number | null
  midheaven: number | null
  cusps: number[]
  planets: AstroPlanet[]
  aspects: AstroAspect[]
  utc: string | null
  utc_start?: string
  utc_end?: string
  timezone?: string | null
  local_date?: string | null
  local_time?: string | null
  latitude?: number | null
  longitude?: number | null
  place_source?: PlaceSource
  place?: string
  orb?: number
  node_type?: 'true' | 'mean' | null
  ayanamsa?: 'lahiri' | null
  time_precision?: string
  ephemeris_version?: string
}

export interface NatalBasis {
  chart: NatalResult
  profileId?: string
  id?: string
  input?: object
  sample?: boolean
  label?: string
}

export interface TransitAspect extends AstroAspect {
  id: string
  phase: 'applying' | 'exact' | 'separating' | 'stationary'
  transit_longitude?: number
  natal_longitude?: number
  window?: { start: string | null; end: string | null; checked_from: string; checked_until: string }
}
export interface TransitEvent extends AstroAspect {
  transit_name: string; natal_name: string; exact_at: string; transit_longitude: number; retrograde: boolean
}
export interface TransitResult {
  natal_id: string | null; natal: NatalResult | null; natal_version: string | null; ephemeris_version: string
  utc: string; local: string; timezone: string; zodiac: string; orb: number; window_end: string; days: number
  moving: AstroPlanet[]; active: TransitAspect[]; upcoming: TransitEvent[]
}

export const astroGlyphs: Record<string, string> = { sun:'☉', moon:'☽', mercury:'☿', venus:'♀', mars:'♂', jupiter:'♃', saturn:'♄', uranus:'♅', neptune:'♆', pluto:'♇', chiron:'⚷', true_node:'☊', mean_node:'☊' }
export const aspectGlyphs: Record<number, string> = { 0:'☌', 60:'⚹', 90:'□', 120:'△', 180:'☍' }
export const houseSystems = [{ value: 'placidus', label: '普拉西德' }, { value: 'equal', label: '等宫制' }, { value: 'whole_sign', label: '整宫制' }]

export function angularDistance(first: number, second: number) {
  return Math.abs(((first - second + 540) % 360) - 180)
}

export function degreeText(degree: number, digits = 2) {
  const scale = 10 ** digits
  return ((Math.round(degree * scale) % (360 * scale)) / scale).toFixed(digits) + '°'
}

export const birthCities: Record<string, [longitude: number, latitude: number]> = {
  杭州: [120.1551, 30.2741],
  成都: [104.0665, 30.5728],
  北京: [116.4074, 39.9042],
  上海: [121.4737, 31.2304],
  广州: [113.2644, 23.1291],
  深圳: [114.0579, 22.5431],
  南京: [118.7969, 32.0603],
  武汉: [114.3054, 30.5931],
  重庆: [106.5516, 29.5630],
  西安: [108.9398, 34.3416],
  香港: [114.1694, 22.3193],
  台北: [121.5654, 25.0330],
}

export function baziProfileLongitude(profile?: BirthProfile) {
  if (!profile || profile.longitude !== undefined) return profile?.longitude
  const zone = birthInput(profile.date, profile.time, profile.timezone).timezone
  return ['Asia/Shanghai', 'Asia/Hong_Kong', 'Asia/Taipei', 'Asia/Macau'].includes(zone)
    ? birthCities[profile.city.trim().replace(/市$/, '')]?.[0] : undefined
}

export function parseLongitude(value: string) {
  const longitude = value.trim() ? Number(value) : NaN
  return Number.isFinite(longitude) && Math.abs(longitude) <= 180 ? longitude : undefined
}

export function astroDisplay(result: NatalResult) {
  return result.planets.filter(planet => planet.longitude !== null && planet.house).map((planet) => ({
    planet: planet.name,
    degree: planet.longitude!,
    house: planet.house!,
    topic: houses[planet.house! - 1] || '',
    sign: signById(planet.sign || ''),
    retrograde: Boolean(planet.retrograde),
    aspect: result.aspects.filter((item) => item.first === planet.id || item.second === planet.id)
      .map((item) => {
        const other = item.first === planet.id ? item.second : item.first
        return item.name + ' ' + (result.planets.find((candidate) => candidate.id === other)?.name || '')
      }).join('、') || '—',
  }))
}
