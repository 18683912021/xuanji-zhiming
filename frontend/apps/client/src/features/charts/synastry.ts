import type { PlaceSource } from './chartBirth'
export type PairSlot = 'A' | 'B'
export interface PairPlanet {
  id: string; name: string; longitude: number | null; house: number | null
  range?: { from: number; to: number; wraps_zero: boolean; signs: string[] }
}
export interface PairMember {
  slot: PairSlot
  id: string
  name: string
  birth: { year: number; month: number; day: number; calendar: 'solar' | 'lunar'; timezone: string; birth_time?: string | null }
  location: { longitude: number; latitude: number; place: string; place_source?: PlaceSource } | null
  chart: {
    mode: 'timed' | 'date'
    time_precision: string
    timezone: string
    house_system: string | null
    cusps: number[]
    planets: PairPlanet[]
    utc: string | null
    utc_start?: string
    utc_end?: string
  }
  missing_houses: string | null
}
export interface PairAspect {
  id: string
  first: string
  second: string
  name: string
  angle: number
  separation: [number, number]
  max_deviation: number
}
export interface PairOverlay {
  planet: string
  house: number
  cusps: [number, number]
  longitude: [number, number]
  from: PairSlot
  to: PairSlot
}
export interface SynastryResult {
  version: string
  natal_version: string
  members: [PairMember, PairMember]
  aspects: PairAspect[]
  overlays: PairOverlay[]
  uncertain_pairs: number
  settings: { zodiac: string; house_system: string; orb: number; extras: boolean; node_type: string }
  topic: { id: string; label: string; prompt: string }
}

export interface PairSettings {
  zodiac: string
  house: string
  orb: string
  extras: boolean
}

export const pairTopics = [
  { value: 'relationship', label: '爱情与沟通' }, { value: 'peers', label: '朋友与同事' }, { value: 'routine', label: '生活节奏' },
]
export const houseLabels: Record<string, string> = { placidus: '普拉西德制', equal: '等宫制', whole_sign: '整宫制' }
