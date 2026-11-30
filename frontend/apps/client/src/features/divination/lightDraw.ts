import catalog from '../../../../../../backend/app/readings/light_catalog.json'

export const diceCatalog = catalog.dice
export const bookCatalog = catalog.book
export const topicCatalog: readonly { id: string; title: string; description: string; example: string[]; ends_at: string | null }[] = catalog.topics

export function activeTopic(id?: string) {
  const topic = topicCatalog.find(item => item.id === id)
  return topic && (!topic.ends_at || Date.parse(topic.ends_at) > Date.now()) ? topic : undefined
}

export function matchingTopics(search = '', scope?: 'divination' | 'tarot') {
  const words = search.toLocaleLowerCase().split(/\s+/).filter(Boolean)
  return topicCatalog.filter(topic => activeTopic(topic.id)
    && (!scope || (scope === 'tarot') === (topic.id === 'tarot'))
    && words.every(word => (topic.title + ' ' + topic.description).toLocaleLowerCase().includes(word)))
}
export interface DiceFace { id: string; label: string; mark: string; meaning: string }
export interface DiceReading {
  planet: number; sign: string; house: number
  faces?: DiceFace[]
  mappingVersion?: string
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
  return planet && sign && house ? [planet, sign, house] : []
}

export function diceSections(result: DiceReading) {
  return diceFaces(result).map((face, index) => ({ title: diceLabels[index]!.lens + ' · ' + face.label, content: face.meaning }))
}
