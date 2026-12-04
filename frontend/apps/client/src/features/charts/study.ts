import type { Query } from '../../shared/navigation'
import type { BirthProfile } from '../account/state'
import { baziStemRelation, type BaziWireResult, type PillarKey } from './bazi'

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
  profile_time_precision?: 'minute' | 'second' | 'approximate' | 'unknown'
  approximate_time?: string
  profile_gender?: string
  gender_source?: 'profile' | 'this_reading' | 'unspecified'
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
  cards?: Insight[]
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
  group_action?: string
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

export function relationPairStudy(group: Study, pair: Pair): Study {
  const members = pair.ids.flatMap(id => group.members.filter(member => member.id === id))
  // Older groups retained the pillars and shared overview but omitted the directional cards.
  const cards = pair.cards || members.flatMap((observer, index) => {
    const target = members[1 - index]
    const sourceStem = observer.chart.day_master
    const targetStem = target?.chart.day_master
    const relation = sourceStem && targetStem && baziStemRelation(sourceStem, targetStem)
    if (!relation || !target) return []
    return [{
      id: 'from-' + observer.id,
      title: '从' + observer.name + '看' + target.name,
      text: observer.name + '以' + sourceStem + '日干为参照，看' + target.name + '的' + targetStem + '日干为' + relation + '。',
      advice: '',
      evidence: [{
        rule: '十神',
        source: '子平十神 · 以日干为参照，依五行生克与阴阳取十神',
        value: observer.name + ' · 日柱 ' + observer.chart.pillars.day?.ganzhi
          + '；' + target.name + ' · 日柱 ' + target.chart.pillars.day?.ganzhi,
        refs: [{ member: observer.id, pillar: 'day' as const }, { member: target.id, pillar: 'day' as const }],
      }],
    }]
  })
  return { ...group, title: '双人相处', members, cards, pairs: [pair], groups: [] }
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
export const personalTabs = [
  { key: 'birth', label: '生辰' }, { key: 'chart', label: '排盘' }, { key: 'flow', label: '流盘' },
] as const
export type PersonalTab = typeof personalTabs[number]['key']
export type RelationPanel = 'parameters' | 'compare' | 'reading'
export type RelationPosition = { panel: RelationPanel; tops: Partial<Record<RelationPanel, number>> }
export type FlowLayer = 'month' | 'day' | 'hour'
export const flowLayers: { key: FlowLayer; label: string }[] = [
  { key: 'month', label: '流月' }, { key: 'day', label: '流日' }, { key: 'hour', label: '流时' },
]
export function studyPrecision(member: StudyMember) {
  const precision = member.profile_time_precision || member.chart.time_precision
  if (precision === 'approximate') return '约 ' + (member.approximate_time || '未记具体时刻') + ' · 按日期排盘'
  if (!precision && member.chart.birth_snapshot?.birth_time) return '旧档时刻 · 精度未记'
  return precision === 'minute' ? '时刻到分钟' : precision === 'second' ? '时刻到秒' : '时辰不详'
}

export function changesToStudy(before: Study, after: Study): string[] {
  const changes: string[] = []
  for (const next of after.members) {
    const old = before.members.find(m => m.id === next.id)
    if (!old) continue
    const chart = next.chart
    const label = (m: StudyMember, k: PillarKey) => m.chart.pillars[k]?.ganzhi || m.chart.candidates?.[k]?.join('／') || '待定'
    for (const [key, name] of [['year', '年柱'], ['month', '月柱'], ['day', '日柱'], ['hour', '时柱']] as const) {
      if (label(old, key) !== label(next, key)) changes.push(next.name + ' · ' + name + ' ' + label(old, key) + ' → ' + label(next, key))
    }
    if (old.chart.day_master !== chart.day_master) changes.push('十神参照日干 ' + (old.chart.day_master || '待定') + ' → ' + (chart.day_master || '待定'))
    if (JSON.stringify(old.chart.candidate_periods || []) !== JSON.stringify(chart.candidate_periods || [])) changes.push(next.name + '的候选时段已更新，可在排盘页查看起止。')
    if (JSON.stringify(old.chart.major_cycles) !== JSON.stringify(chart.major_cycles)) changes.push(next.name + '的起运条件或大运起止已更新。')
  }
  return changes.length ? changes : ['按新口径复算，四柱、十神参照和运段相同。']
}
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
