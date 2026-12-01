import type { PlaceSource } from './chartBirth'
import { destination } from '../../shared/navigation'
import type { NatalResult } from './astro'

export const advancedMethods = [
  { value: 'composite', label: '组合盘', description: '短弧中点，精确对冲取较小的候选黄经。四轴和宫头使用同法。' },
  { value: 'solar-return', label: '日返盘', description: '在目标地点的日期窗内寻找首次回到本命太阳黄经的时刻。' },
  { value: 'lunar-return', label: '月返盘', description: '在目标地点的日期窗内寻找首次回到本命月亮黄经的时刻。' },
  { value: 'tertiary', label: '三限盘', description: '三限 I。每满 27.32158218 天映射一个星历日，沿用本命宫头和四轴。' },
  { value: 'secondary', label: '次限盘', description: '每 365.2422 天映射一个星历日，沿用本命宫头和四轴。' },
  { value: 'solar-arc', label: '日弧盘', description: '取次限太阳正向黄经弧，所有本命星体、宫头和四轴推移同一弧。' },
  { value: 'firdaria', label: '法达', description: '以本命太阳几何高度划分昼夜，列出首个 75 年周期，夜盘交点置于末尾。' },
  { value: 'profection', label: '年小限', description: '出生为第一宫，每逢公历生日顺推一宫。闰日生日在平年使用 2 月 28 日。' },
  { value: 'relocation', label: '地点重置盘', description: '沿用本命 UTC 时刻与星体位置，在新地点重算宫头和四轴。' },
] as const

export type AdvancedMethod = typeof advancedMethods[number]['value']
export const advancedGroups: { label: string; icon: string; methods: AdvancedMethod[] }[] = [
  { label: '关系组合盘', icon: 'match', methods: ['composite'] },
  { label: '人生阶段与年度主题', icon: 'chart', methods: ['secondary', 'tertiary', 'solar-arc', 'firdaria', 'profection'] },
  { label: '查看日月返照', icon: 'today', methods: ['solar-return', 'lunar-return'] },
  { label: '换地点看星盘', icon: 'explore', methods: ['relocation'] },
]
export const advancedDestination = (method?: AdvancedMethod, id?: string, second?: string) =>
  destination('charts', 'advanced', { method, id, second })

export interface AdvancedPeriod {
  ruler: string
  start: string
  end: string
  active: boolean
  sign?: string
  house?: number
  age?: number
  years?: number
  subperiods?: AdvancedPeriod[]
}

export interface AdvancedResult {
  title: string
  method: AdvancedMethod
  convention: string
  version: string
  natal_version: string
  members: { id: string; name: string; chart: NatalResult }[]
  chart: NatalResult | null
  settings: {
    target_date: string | null; house_system: string; zodiac: string; orb: number; node_type: string
    extras: boolean
    location: { place: string; latitude: number; longitude: number; timezone: string; place_source?: PlaceSource } | null
  }
  details: {
    tie_points?: string[]
    houses_defined?: boolean
    body?: string
    birth_degree?: number
    return_degree?: number
    residual?: number
    window_start?: string
    window_end?: string
    elapsed_days?: number
    mapped_days?: number
    ephemeris_utc?: string
    houses_basis?: string
    solar_arc?: number
    sect?: string
    solar_altitude?: number
    observation?: string
    periods?: AdvancedPeriod[]
  }
}
