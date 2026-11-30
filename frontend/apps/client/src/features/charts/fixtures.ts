import { signs } from '../catalog/zodiac'
import { houses, planets } from '../divination/content'

export const astroTypes = [
  '本命盘',
  '天象盘',
  '行运盘',
  '三限盘',
  '次限盘',
  '月返盘',
  '日返盘',
  '日弧盘',
  '法达盘',
  '小限盘',
  '地点重置盘',
]
export const cycleTypes = ['大运', '流年', '流月', '流日', '流时']
const aspects = ['合相', '六合', '刑相', '拱相', '对冲']
export const baseSettings = {
  preset: '现代',
  zodiac: '回归黄道',
  house: '普拉西德',
  extras: false,
  text: true,
  orb: '6',
  lateZi: false,
  splitZi: false,
  solar: false,
}
export function fixtureSeed(value: string) {
  return Array.from(value).reduce((number, part) => (Math.imul(number, 31) + part.charCodeAt(0)) >>> 0, 7)
}
export function chartFixture(seed: number, extras: boolean) {
  return [...planets, ...(extras ? ['凯龙星', '婚神星', '北交点'] : [])].map((planet, index) => {
    const degree = ((seed % 360) + index * 37 + index * index * 3) % 360
    const house = Math.floor(((degree + 29) % 360) / 30)
    return {
      planet,
      degree,
      house: house + 1,
      topic: houses[house]!,
      sign: signs[Math.floor(degree / 30)]!,
      retrograde: index > 2 && (index + seed) % 5 === 0,
      aspect: aspects[(seed + index) % aspects.length]!,
    }
  })
}
