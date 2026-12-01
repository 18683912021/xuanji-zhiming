import type { Query } from '../../shared/navigation'
import type { BirthProfile } from '../account/state'
import type { BaziWireResult, PillarKey } from './bazi'

export type Chapter = 'natal' | 'decade' | 'annual' | 'relations'
export interface Evidence {
  rule: string
  value: string
  source: string
  refs: { member: string; pillar: PillarKey }[]
}
export interface Insight {
  id: string
  title: string
  text: string
  advice: string
  evidence: Evidence[]
  periods?: { label: string; value: string; range: string }[]
}
export interface StudyMember {
  id: string
  name: string
  chart: BaziWireResult & {
    candidate_periods?: { start: string; end: string; pillars: Partial<Record<PillarKey, string>> }[]
  }
}
export interface Period {
  ganzhi: string
  start: string
  end: string
}
export interface Pair {
  ids: string[]
  names: string[]
  types: string[]
  partial: boolean
  headline: string
  overview?: Insight[]
  priority?: string | null
}
export interface Study {
  version: string
  title: string
  chapter: Chapter
  scene: string
  members: StudyMember[]
  cards: Insight[]
  segments: { start: string; end: string; stage: string; cards: Insight[] }[]
  pairs: Pair[]
  groups: { label: string; pairs: string[][]; insight: Insight }[]
  current_year: number
  year?: number
  bounds?: [number, number]
  annual?: string
  period?: Period
  current_period?: Period | null
  next_period?: Period | null
  next_insight?: Insight
  active_segment_start?: string | null
}
export const sampleProfiles: BirthProfile[] = [
  ['sample-a', '小岑', '1990-06-15', '10:30', '男'],
  ['sample-b', '阿禾', '1992-03-08', '14:20', '女'],
  ['sample-c', '小川', '1994-09-23', '08:10', '女'],
].map(([id, name, date, time, gender], index) => ({
  id: id!,
  name: name!,
  date: date!,
  time: time!,
  gender: gender!,
  relation: '示例',
  city: '',
  currentCity: '',
  timezone: 'Asia/Shanghai',
  isDefault: index === 0,
}))
export const chapters: { key: Chapter; label: string; title: string }[] = [
  { key: 'natal', label: '看特点', title: '命盘解读' },
  { key: 'decade', label: '看十年', title: '十年大运' },
  { key: 'annual', label: '看年份', title: '流年解读' },
]
export const maxRelationMembers = 6
export const scenes = ['日常相处', '伴侣', '家人', '朋友', '合作']
export const topics = [
  { key: '', label: '全部' },
  { key: 'career', label: '事业' },
  { key: 'money', label: '财务' },
  { key: 'love', label: '感情' },
  { key: 'health', label: '生活节律' },
]

// uni.navigateTo can leave escaped query values in onLoad after a web or mini-program redirect.
export function studyQuery(input: Query): Query {
  const query = { ...input }
  for (const key of ['scene', 'members', 'period', 'insight']) {
    let value = query[key]
    for (let pass = 0; value && /%[0-9a-f]{2}/i.test(value) && pass < 4; pass++) {
      try {
        value = decodeURIComponent(value)
      } catch {
        break
      }
    }
    query[key] = value
  }
  return query
}
