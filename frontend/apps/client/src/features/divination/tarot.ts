import deepEditorial from '../../../../../../backend/app/readings/tarot_deep.json'
import dailyEditorial from '../../../../../../backend/app/readings/daily_tarot_editorial.json'
import catalog from '../../../../../../backend/app/readings/tarot_catalog.json'
// #ifdef MP-WEIXIN
import { publicAssetUrl } from '../../shared/api'
// #endif

// #ifdef H5
declare const __TAROT_DECK_REVISION__: string
// #endif

export const tarotEditorial = deepEditorial
export function cardPractice(index: number, reversed: boolean) {
  const name = cards[index]?.[0]
  const entry = name && (deepEditorial.entries as Record<string, string[]>)[name]
  return entry ? { theme: entry[0]!, action: entry[reversed ? 2 : 1]!, limit: deepEditorial.limits[Number(reversed)]! } : undefined
}
export const cards = catalog.cards
export const spreads = catalog.spreads
export const positionNotes: Record<string,string> = catalog.position_notes
export const tarotVersion = catalog.version
const spreadActions: Record<string, string> = catalog.spread_actions

export type DrawnCard = { index: number; reversed: boolean; position: string; meaning?: string; name?: string; position_note?: string }
export type TarotChoices = [string, string]
export const defaultChoices: TarotChoices = ['选项 A', '选项 B']

export function choicePosition(position: string, index: number, choices?: TarotChoices) {
  const label = index < 2 ? choices?.[index] : undefined
  return label && label !== position ? position + ' · ' + label : position
}

export const tarotFamilies = ['全部', '大阿卡纳', '权杖', '圣杯', '宝剑', '星币'] as const
export function tarotFamily(index: number) {
  return index < 22 ? 1 : 2 + Math.floor((index - 22) / 14)
}

export interface DailyTarotText {
  version: string
  insight: string
  action: string
  topics: { title: string; content: string }[]
}

export function dailyTarotText(card: DrawnCard): DailyTarotText {
  const direction = card.reversed ? 1 : 0
  return {
    version: deepEditorial.version,
    insight: cards[card.index]![direction + 1]!,
    action: cardPractice(card.index, card.reversed)?.action || '',
    topics: Object.entries(dailyEditorial.topics).map(([title, texts]) => ({ title, content: texts[direction]! })),
  }
}

export function tarotAction(spread: string, card: DrawnCard) {
  return spread === 'single' ? dailyTarotText(card).action : spreadActions[spread]
}

export function tarotImage(index?: number, localDeck = false) {
  const face = index !== undefined && cards[index] ? 'faces/' + String(index).padStart(2, '0') : ''
  // #ifdef MP-WEIXIN
  if (!face) return '/static/mp-weixin/tarot/back.jpg'
  return localDeck ? '/pages/divination/static/tarot/' + face + '.jpg' : publicAssetUrl('/api/tarot-art/v1/' + face + '.webp')
  // #endif
  // #ifdef H5
  return import.meta.env.BASE_URL + 'tarot/' + (face || 'back') + '.webp?v=' + __TAROT_DECK_REVISION__
  // #endif
}

export function deal() {
  const available = cards.map((_, index) => index)
  for (let i = available.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[available[i], available[j]] = [available[j]!, available[i]!]
  }
  return available.map((index) => ({ index, reversed: Math.random() < 0.5 }))
}
