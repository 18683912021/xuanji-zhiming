import type { BirthProfile } from '../account/state'
import { signById } from '../catalog/zodiac'
import { destination, type Query } from '../../shared/navigation'
import { degreeText, type AstroPlanet, type NatalResult } from './astro'
import { chartBirthInput, chartSite, type ChartBirth } from './chartBirth'

export interface NatalOptions {
  zodiac: string
  house_system: string
  extras: boolean
  node_type: string
  orb: number
}

export function natalInput(profile: Pick<BirthProfile, 'date' | 'lunarBirth'> & { id?: string }, draft: ChartBirth,
  date: string, onlyDate: boolean, options: NatalOptions) {
  const site = chartSite(draft.site)
  return {
    ...chartBirthInput(profile, draft, date, onlyDate), profile_id: profile.id,
    ...site, place: draft.site.place.trim(), planets_only: !onlyDate && !site || undefined, ...options,
  }
}

export type NatalSource = { kind: 'sample' } | { kind: 'profile' | 'snapshot'; id: string }
export function natalDestination(source: NatalSource, focus: Query = {}) {
  return destination('charts', 'astro', {
    ...focus, profile: undefined, id: source.kind === 'profile' ? source.id : undefined,
    snapshot: source.kind === 'snapshot' ? source.id : undefined, sample: source.kind === 'sample' ? '1' : undefined,
  })
}

export const natalTables = [
  { id: 'planets', name: '行星' }, { id: 'houses', name: '宫位' }, { id: 'aspects', name: '相位' },
] as const
export type NatalTable = typeof natalTables[number]['id']
export function tableFromQuery(value?: string): NatalTable {
  return natalTables.find(table => table.id === value)?.id || 'planets'
}
export function positionLabel(body: AstroPlanet) {
  if (body.range) return degreeText(body.range.from, 3) + ' 至 ' + degreeText(body.range.to, 3) + (body.range.wraps_zero ? '（跨 0°）' : '')
  return body.longitude != null ? degreeText(body.longitude, 3) : '待确认'
}
export function signLabel(body: AstroPlanet) {
  return body.range ? body.range.signs.map(id => signById(id).name).join(' / ') : body.sign ? signById(body.sign).name : '待确认'
}
export function motion(body: AstroPlanet) {
  if (body.range) return { direct: '顺行', retrograde: '逆行', variable: '日内转向' }[body.range.motion]
  return body.retrograde == null ? '—' : body.retrograde ? '逆行' : '顺行'
}
export function planetPosition(body: AstroPlanet) {
  return [body.name, signLabel(body), positionLabel(body), body.house ? '第 ' + body.house + ' 宫' : '', motion(body)].filter(Boolean).join(' · ')
}
export function precisionLabel(chart: NatalResult) {
  if (chart.mode === 'date') return '时刻未知 · 当地整日范围'
  return { minute: '分钟精度', second: '秒级精度', unspecified: '历史时刻精度未注明' }[chart.time_precision || ''] || '历史时刻精度未注明'
}
