import { destination, type Query } from '../../shared/navigation'
import { concerns } from '../catalog/concerns'

export const reportThemes: Record<string, readonly string[]> = {
  love: ['astro'],
  career: ['bazi'],
  relationships: ['match-bazi'],
  choices: ['tarot'],
  self: ['astro'],
  daily: ['tarot'],
}

export const reportNames: Record<string, string> = {
  bazi: '四柱与五行报告',
  'match-bazi': '八字合盘报告',
  astro: '本命星盘报告',
  ziwei: '紫微命盘与运限报告',
  tarot: '塔罗牌阵报告',
  liuyao: '六爻卦象报告',
  review: '近期自我观察报告',
}

export function reportThemeTarget(topic: string) {
  return destination('ai', 'reports', { topic })
}

export function reportPreviewContext(query: Query) {
  const id = query.reportTemplate
  if (id && (Object.prototype.hasOwnProperty.call(reportNames, id) || concerns.some(item => item.report === id))) {
    return { reportTemplate: id, reportTopic: query.reportTopic, reportCategory: query.reportCategory }
  }
}

export function reportReturn(query: Query, source?: string) {
  const context = reportPreviewContext(query)
  if (context) return destination('ai', 'preview', {
    id: context.reportTemplate, topic: context.reportTopic, category: context.reportCategory, source,
    anchor: query.from === 'report-preview' ? 'report-source' : undefined,
  })
}

export function reportSourceTarget(section: Parameters<typeof destination>[0], view: string, template: string, query: Query) {
  const resume = { reportTemplate: template, reportTopic: query.topic, reportCategory: query.category }
  if (template === 'match-bazi' || template === 'social-boundary') return destination('charts', 'bazi', { ...resume, chapter: 'relations' })
  if (template === 'career-direction') return destination('charts', 'bazi', { ...resume, chapter: 'annual', topic: 'career' })
  if (template === 'choice-clarity') return destination('divination', 'tarot', { ...resume, spread: 'choices', topic: 'choices' })
  if (template === 'review') return destination('account', 'records', resume)
  return destination(section, view, resume)
}
