import type { ChartBirth, ChartSite, PlaceSource } from './chartBirth'
import { destination, type Query } from '../../shared/navigation'
import { angularDistance, type NatalResult } from './astro'
import type { Reading } from '../divination/records'
import { signById } from '../catalog/zodiac'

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
export const advancedGroups: { label: string; methods: AdvancedMethod[] }[] = [
  { label: '两人共同氛围', methods: ['composite'] },
  { label: '生日与月度周期', methods: ['solar-return', 'lunar-return'] },
  { label: '近期与长期阶段', methods: ['firdaria', 'profection', 'tertiary', 'secondary', 'solar-arc'] },
  { label: '异地变化', methods: ['relocation'] },
]
export const advancedDestination = (method?: AdvancedMethod, id?: string, second?: string) =>
  destination('charts', 'advanced', { method, id, second })

export function advancedRouteQuery(query: Query): Query {
  const { snapshot, method, id, second, date, house, zodiac, orb, extras, node, resume, basis, from, originFirst, planet, pane, table, labels } = query
  if (snapshot) return { snapshot, method, resume }
  return { method, id, second, date, house, zodiac, orb, extras, node, resume, basis, from, originFirst, planet, pane, table, labels }
}

export function advancedUnavailable(method?: string) {
  const name = method?.trim().toLowerCase().replace(/[\s_/-]+/g, '')
  return name === 'methods' || name === 'davison' || name === 'davisonchart' || name === '时空盘'
    || !!name && /^(?:marks?|马克盘|马盘)(?:a|b|ab)?$/.test(name)
}

export function advancedSourceMembers(record?: Reading) {
  if (record?.synastry) return record.synastry.members
  if (record?.advanced) return record.advanced.members
  const id = record?.snapshot?.configuration.profile_id
  if (!id || !record?.natal) return []
  return [{ id, name: record.natal.place || '本命档案', chart: record.natal }]
}

export type ReturnMethod = 'solar-return' | 'lunar-return'

export interface AdvancedDraft {
  owner: string
  first?: { id: string; birth: ChartBirth }
  second?: { id: string; birth: ChartBirth }
  returnLocation?: ChartSite
  relocationLocation?: ChartSite
  returnWindows: Record<ReturnMethod, string>
  node: string
}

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
    extras: boolean; window_days?: number | null; source_reading_id?: string | null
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
    window_days?: number
    elapsed_days?: number
    mapped_days?: number
    ephemeris_utc?: string
    houses_basis?: string
    solar_arc?: number
    sect?: string
    solar_altitude?: number
    observation?: string
    age?: number
    ascendant_sign?: string
    periods?: AdvancedPeriod[]
  }
}


export function advancedTime(value?: string | null) {
  return value?.replace('T', ' ').replace(/\.(\d{3})\d+/, '.$1') || '—'
}

export function advancedDegree(value?: number | null, precision = 6) {
  return value == null ? '—' : value.toFixed(precision) + '°'
}

export function advancedPlace(chart?: NatalResult | null) {
  return chart?.place || (chart?.latitude != null && chart.longitude != null
    ? chart.latitude.toFixed(4) + '° / ' + chart.longitude.toFixed(4) + '°' : '—')
}

export function advancedPlanetChanges(result: AdvancedResult) {
  const native = result.members[0]?.chart.planets || []
  return (result.chart?.planets || []).flatMap(after => {
    const before = native.find(point => point.id === after.id)
    if (before?.longitude == null || after.longitude == null) return []
    return [{ id: after.id, name: after.name, before: before.longitude, after: after.longitude,
      distance: angularDistance(after.longitude, before.longitude) }]
  })
}

export function advancedReadingHeadline(result: AdvancedResult) {
  const { chart, details, method } = result
  if (method === 'firdaria' || method === 'profection') {
    const active = details.periods?.find(period => period.active)
    if (!active) return {
      conclusion: '所选日已超出首个 75 年周期', context: '可展开时间轴核对起止',
      action: '可换一个日期查看当时主限。',
    }
    const subperiod = active.subperiods?.find(period => period.active)
    return {
      conclusion: method === 'profection'
        ? active.age + ' 周岁 · 第 ' + active.house + ' 宫 · ' + active.ruler + ' 守护'
        : active.ruler + ' 主限' + (subperiod ? ' · ' + subperiod.ruler + ' 小限' : ''),
      context: method === 'firdaria'
        ? '主限 ' + active.start.slice(0, 10) + ' 至 ' + active.end.slice(0, 10) + ' · UTC'
        : advancedTime(active.start) + ' 至 ' + advancedTime(active.end),
      secondaryContext: subperiod && method === 'firdaria'
        ? '小限 ' + subperiod.start.slice(0, 10) + ' 至 ' + subperiod.end.slice(0, 10) + ' · UTC' : undefined,
      action: method === 'profection' && active.sign
        ? '按' + signById(active.sign).name + '所在的整宫，选一项今年想观察的生活议题。'
        : '对照这段起止日期，记下一件你想回顾的事。',
    }
  }
  if (method === 'solar-return' || method === 'lunar-return') {
    return {
      conclusion: (details.body || (method === 'solar-return' ? '太阳' : '月亮')) + '返回本命黄经',
      context: advancedTime(chart?.local_time) + ' · ' + (chart?.timezone || '') + ' · ' + advancedPlace(chart),
      action: method === 'solar-return' ? '以这次返照日期为起点，记下一件想在接下来一年回顾的事。'
        : '从这次返照日期开始，给自己留一条本月的观察记录。',
    }
  }
  if (method === 'composite') {
    const sun = chart?.planets.find(point => point.id === 'sun')
    return {
      conclusion: '两人的太阳中点 ' + advancedDegree(sun?.longitude, 3),
      context: sun?.sign ? signById(sun.sign).name + ' · 黄经短弧中点' : '黄经短弧中点',
      action: '选一件共同做过的决定，分别说说当时最重视什么。',
    }
  }
  if (method === 'relocation') {
    const native = result.members[0]?.chart
    return {
      conclusion: '换地点后，上升 ' + advancedDegree(chart?.ascendant, 3),
      context: advancedPlace(native) + ' → ' + advancedPlace(chart) + ' · 原上升 ' + advancedDegree(native?.ascendant, 3),
      action: '观察两地宫位变化时，先选一个与你实际迁移有关的生活议题。',
    }
  }
  if (method === 'solar-arc') {
    return {
      conclusion: '星体与四轴统一推移 +' + advancedDegree(details.solar_arc, 3),
      context: '目标日 ' + (result.settings.target_date || '—'),
      action: '先选一颗原盘星体，对照它加上太阳弧前后的黄经。',
    }
  }
  const largest = advancedPlanetChanges(result).sort((left, right) => right.distance - left.distance)[0]
  return {
    conclusion: !largest || largest.distance < 0.000001 ? '此次映射的星体黄经与本命一致'
      : largest.name + '的黄经变化最大 · ' + advancedDegree(largest.distance, 3),
    context: '目标日 ' + (result.settings.target_date || '—') +
      (largest && largest.distance >= 0.000001
        ? ' · ' + advancedDegree(largest.before, 3) + ' → ' + advancedDegree(largest.after, 3) : ''),
    action: '选一颗星体，对照它在目标日所用星历与本命盘上的位置。',
  }
}
