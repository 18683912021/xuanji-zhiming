import { projectBazi, type BaziReading, type BaziWireResult } from './bazi'

type ChartSide<T> = { name: string; chart: T }
type Relation = { type: string; left: string; right: string; pair: string }
export type BaziPair = {
  first: ChartSide<BaziReading>
  second: ChartSide<BaziReading>
  relations: Relation[]
}
export type BaziWirePair = {
  first: ChartSide<BaziWireResult>
  second: ChartSide<BaziWireResult>
  relations: Relation[]
}

const pairRules = [
  { type: '天干五合', index: 0, pairs: ['甲己', '乙庚', '丙辛', '丁壬', '戊癸'] },
  { type: '地支六合', index: 1, pairs: ['子丑', '寅亥', '卯戌', '辰酉', '巳申', '午未'] },
  { type: '地支六冲', index: 1, pairs: ['子午', '丑未', '寅申', '卯酉', '辰戌', '巳亥'] },
  { type: '地支六害', index: 1, pairs: ['子未', '丑午', '寅巳', '卯辰', '申亥', '酉戌'] },
]

export function compareBazi(first: BaziPair['first'], second: BaziPair['second']): BaziPair {
  const relations: Relation[] = []
  for (const left of first.chart.pillars) {
    for (const right of second.chart.pillars) {
      if (!left.sound || !right.sound) continue
      for (const rule of pairRules) {
        const a = left.text.charAt(rule.index)
        const b = right.text.charAt(rule.index)
        if (rule.pairs.includes(a + b) || rule.pairs.includes(b + a)) {
          relations.push({ type: rule.type, left: left.label, right: right.label, pair: a + b })
        }
      }
    }
  }
  return { first, second, relations }
}

export function projectBaziPair(result: BaziWirePair): BaziPair {
  return {
    first: { name: result.first.name, chart: projectBazi(result.first.chart) },
    second: { name: result.second.name, chart: projectBazi(result.second.chart) },
    relations: result.relations,
  }
}
