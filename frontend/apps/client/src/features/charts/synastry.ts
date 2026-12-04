import { destination, type Query } from '../../shared/navigation'
import type { AstroPlanet, NatalResult } from './astro'
import type { PlaceSource } from './chartBirth'
export type PairSlot = 'A' | 'B'
export type PairPlanet = AstroPlanet
export interface PairMember {
  slot: PairSlot
  id: string
  natal_snapshot_id?: string
  name: string
  birth: { year: number; month: number; day: number; calendar: 'solar' | 'lunar'; timezone: string; birth_time?: string | null }
  location: { longitude: number; latitude: number; place: string; place_source?: PlaceSource } | null
  chart: NatalResult & { mode: 'timed' | 'date'; time_precision: string; timezone: string }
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

export function synastryDestination(first: string, source: Query = {}, snapshot?: string) {
  return destination('charts', 'match-astro', {
    ...source, from: 'natal-pair', id: first, natalA: snapshot, originNatal: snapshot, originFirst: first,
  })
}

export const pairTopics = [
  { value: 'relationship', label: '爱情与沟通' }, { value: 'peers', label: '朋友与同事' }, { value: 'routine', label: '生活节奏' },
]
export const houseLabels: Record<string, string> = { placidus: '普拉西德制', equal: '等宫制', whole_sign: '整宫制' }
