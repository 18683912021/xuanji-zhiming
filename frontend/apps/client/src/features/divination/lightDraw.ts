import catalog from '../../../../../../backend/app/readings/light_catalog.json'
import { destination } from '../../shared/navigation'
import { catalogWords } from '../catalog/search'

export const diceCatalog = catalog.dice
export const bookCatalog = catalog.book
export const topicCatalog: readonly { id: string; title: string; description: string; example: string[]; ends_at: string | null }[] = catalog.topics

export const topicActions: Record<string, { label: string; takeaway?: string; to: ReturnType<typeof destination> }> = {
  tarot: { label: '试三张牌', takeaway: '可以先留一点时间整理信息，再试一个能持续的小行动。', to: destination('divination', 'tarot', { spread: 'timeline', from: 'tarot-topic' }) },
  dice: { label: '掷星骰', takeaway: '可以把没说清的事拆成一个具体问题，问对方下一步怎么做。', to: destination('divination', 'dice') },
  book: { label: '翻开一页', to: destination('divination', 'book') },
}

export function activeTopic(id?: string) {
  const topic = topicCatalog.find(item => item.id === id)
  return topic && (!topic.ends_at || Date.parse(topic.ends_at) > Date.now()) ? topic : undefined
}

export function matchingTopics(search = '', scope?: 'divination' | 'tarot') {
  const words = catalogWords(search)
  return topicCatalog.filter(topic => activeTopic(topic.id)
    && (!scope || (scope === 'tarot') === (topic.id === 'tarot'))
    && words.every(word => (topic.title + ' ' + topic.description + ' ' + topicActions[topic.id]?.label).includes(word)))
}
export interface DiceFace { id: string; label: string; mark: string; meaning: string }
export interface DiceReading {
  planet: number; sign: string; house: number
  faces?: DiceFace[]
  mappingVersion?: string
  savedLabels?: [string, string, string]
}
export interface BookReading { entryId?: string; contentVersion?: string }

export const diceLabels = [
  { die: '行星', lens: '什么动力' },
  { die: '星座', lens: '怎样表达' },
  { die: '宫位', lens: '落在哪个生活场景' },
] as const

export function diceFaces(result: DiceReading) {
  if (result.faces?.length === 3) return result.faces
  const planet = diceCatalog.planets[result.planet]
  const sign = diceCatalog.signs.find(face => face.id === result.sign)
  const house = diceCatalog.houses[result.house]
  if (!planet || !sign || !house) return []
  return [planet, sign, house].map((face, index) => ({
    ...face, label: result.savedLabels?.[index] || face.label,
  }))
}

export function diceSections(result: DiceReading) {
  return diceFaces(result).map((face, index) => ({ title: diceLabels[index]!.lens + ' · ' + face.label, content: face.meaning }))
}
