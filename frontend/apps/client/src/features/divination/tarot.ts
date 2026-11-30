import catalog from '../../../../../../backend/app/readings/tarot_catalog.json'

export const cards = catalog.cards
export const spreads = catalog.spreads
export const positionNotes: Record<string,string> = catalog.position_notes
export const tarotVersion = catalog.version

export type DrawnCard = { index: number; reversed: boolean; position: string; meaning?: string; name?: string; position_note?: string }

export const tarotFamilies = ['全部', '大阿卡纳', '权杖', '圣杯', '宝剑', '星币'] as const
export function tarotFamily(index: number) {
  return index < 22 ? 1 : 2 + Math.floor((index - 22) / 14)
}

export function tarotImage(index?: number) {
  const file = index !== undefined && cards[index] ? 'faces/' + String(index).padStart(2, '0') : 'back'
  // #ifdef MP-WEIXIN
  return '/static/mp-weixin/tarot/' + file + '.jpg'
  // #endif
  // #ifdef H5
  return import.meta.env.BASE_URL + 'tarot/' + file + '.webp'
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
