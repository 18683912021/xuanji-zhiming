import { destination } from '../../shared/navigation'

export const reportThemes: Record<string, readonly string[]> = {
  love: ['match-bazi', 'tarot'],
  career: ['bazi', 'tarot'],
  relationships: ['match-bazi', 'review'],
  choices: ['tarot', 'liuyao'],
  self: ['astro', 'bazi', 'review'],
  daily: ['tarot', 'review'],
}

export const reportNames: Record<string, string> = {
  bazi: '四柱与五行报告',
  'match-bazi': '八字合盘报告',
  astro: '本命星盘报告',
  tarot: '塔罗牌阵报告',
  liuyao: '六爻卦象报告',
  review: '近期自我观察报告',
}

export function reportThemeTarget(topic: string) {
  return destination('ai', 'reports', { topic })
}

export function reportSourceTarget(section: Parameters<typeof destination>[0], view: string, template: string) {
  if (template === 'match-bazi' || template === 'social-boundary') return destination('charts', 'bazi', { chapter: 'relations' })
  if (template === 'career-direction') return destination('charts', 'bazi', { chapter: 'annual', topic: 'career' })
  if (template === 'choice-clarity') return destination('divination', 'tarot', { spread: 'choices', topic: 'choices' })
  if (template === 'review') return destination('account', 'records')
  return destination(section, view)
}
