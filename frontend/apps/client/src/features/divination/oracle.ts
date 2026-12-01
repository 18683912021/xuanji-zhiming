import catalog from '../../../../../../backend/app/readings/oracle_catalog.json'

export const oracleTopics = [
  { value: 'general', label: '通用' }, { value: 'love', label: '爱情' },
  { value: 'relationship', label: '人际' }, { value: 'work', label: '工作' },
  { value: 'study', label: '学习' }, { value: 'life', label: '生活' },
  { value: 'choices', label: '选择' }, { value: 'self', label: '自我探索' },
] as const

export type OracleTopic = typeof oracleTopics[number]['value']
export interface OracleResult {
  id?: string
  title: string
  verse: string
  reading: string
  source: string
  reflection?: string
  library_version?: string
  requested_topic?: OracleTopic
  topic_label?: string
  pool_label?: string
  candidate_count?: number
  fallback?: boolean
}

const concernTopics: Record<string, OracleTopic> = {
  love: 'love', career: 'work', relationships: 'relationship', choices: 'choices', self: 'self', daily: 'life',
}
const previousThemes: Record<string, OracleTopic> = {
  人际关系: 'relationship', 学习工作: 'work', 自我观察: 'self', 当下选择: 'choices',
}

export function oracleTopic(value?: string, concern?: string): OracleTopic {
  return oracleTopics.find(topic => topic.value === value)?.value
    || previousThemes[value || ''] || concernTopics[concern || ''] || 'general'
}

export function drawLocalOracle(topic: OracleTopic): OracleResult {
  const matching = catalog.entries.filter(entry => entry.topics.includes(topic))
  const pool = matching.length ? topic : 'general'
  const candidates = matching.length ? matching : catalog.entries.filter(entry => entry.topics.includes(pool))
  const entry = candidates[Math.floor(Math.random() * candidates.length)]!
  return {
    ...entry, source: catalog.source, library_version: catalog.version, requested_topic: topic,
    topic_label: catalog.topics[topic], pool_label: catalog.topics[pool],
    fallback: pool !== topic, candidate_count: candidates.length,
  }
}
