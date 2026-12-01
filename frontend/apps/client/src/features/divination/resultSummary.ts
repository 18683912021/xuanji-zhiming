import { destination, type Query } from '../../shared/navigation'
import { displayDate } from '../../shared/storage'
import { signById, signs } from '../catalog/zodiac'
import { degreeText, houseSystems, type NatalResult } from '../charts/astro'
import type { Reading } from './records'
import { cards, positionNotes, tarotVersion } from './tarot'

export type ResultKind = 'tarot' | 'astro'
export type ResultOrigin = 'home' | 'explore' | 'records' | 'favorites'
export interface ResultSummary {
  title: string
  context: string
  source: string
  conclusion: string
  facts: string[]
  basis: { label: string; value: string }[]
  icon: string
}

export function resultOrigin(value?: string): ResultOrigin | undefined {
  if (value === 'home' || value === 'explore' || value === 'records' || value === 'favorites') return value
}

export function resultReturn(query: Query) {
  const from = resultOrigin(query.from)
  return from === 'home' || from === 'explore' ? destination(from) : destination('account', from || 'records')
}

export function resultExample(query: Query): ResultKind | undefined {
  if (!query.id && (query.sample === 'tarot' || query.sample === 'astro')) return query.sample
}

export function tarotSummary(reading?: Reading): ResultSummary | undefined {
  const drawn = reading ? reading.cards : [{ index: 17, reversed: false, position: '此刻' }]
  if (!drawn?.length) return
  const facts = drawn.map(card => `${card.position} · ${card.name || cards[card.index]?.[0] || '历史牌面'}${card.reversed ? '（逆位）' : '（正位）'}`)
  const meanings = drawn.map((card, index) => reading?.sections[index]?.content || card.meaning || cards[card.index]?.[card.reversed ? 2 : 1] || '')
  const config = reading?.snapshot?.configuration
  return {
    title: reading?.title || '塔罗示例',
    context: reading ? [displayDate(reading.date), reading.topic].filter(Boolean).join(' · ') : '示例问题 · 当前可以从哪一步开始？',
    source: !reading ? '固定示例 · 玄机知命塔罗牌义' : reading.snapshot ? '体验快照 · 玄机知命塔罗牌义' : '历史记录 · 当时保存的牌义',
    conclusion: reading?.spreadReading || meanings[0] || reading?.summary || facts[0]!,
    facts,
    basis: [
      { label: '资料与版本', value: [reading?.snapshot?.input_source || (reading ? '历史记录' : '固定示例牌面'), config?.spread, config?.timezone, reading?.version || tarotVersion].filter(Boolean).join(' · ') },
      ...drawn.map((card, i) => ({ label: facts[i]!, value: [card.position_note || positionNotes[card.position], meanings[i]].filter(Boolean).join('。') })),
    ],
    icon: 'book',
  }
}

export function natalSummary(chart: NatalResult, reading?: Reading): ResultSummary {
  const bodies = ['sun', 'moon'].flatMap(id => {
    const planet = chart.planets.find(item => item.id === id)
    if (!planet) return []
    const names = planet.range?.signs.map(id => signById(id).name).join('／') || (planet.sign ? signById(planet.sign).name : '')
    const degrees = planet.range ? `${degreeText(planet.range.from, 3)} 至 ${degreeText(planet.range.to, 3)}` : planet.longitude == null ? '' : degreeText(planet.longitude)
    return [{ label: planet.name, names, degrees }]
  })
  const rising = chart.ascendant == null ? undefined : signs[Math.floor(chart.ascendant / 30)]?.name
  const facts = [...bodies.map(body => `${body.label} · ${body.names}`), rising ? '上升 · ' + rising : '上升 · 需出生时刻与地点']
  const context = [chart.local_time?.replace('T', ' ') || chart.local_date, chart.place, chart.timezone].filter(Boolean).join(' · ')
  return {
    title: reading ? (chart.mode === 'date' ? '出生日期盘' : '西洋本命盘') : '西洋本命盘示例',
    context,
    source: `${reading ? '体验快照' : '固定示例'} · pyephemera 星历`,
    conclusion: rising ? `本命盘的上升点落在${rising}。` : chart.mode === 'date'
      ? '这份日期盘展示出生当天的太阳与月亮位置范围。' : '这份本命盘保留了出生时刻的星体位置。',
    facts,
    basis: [
      { label: '计算口径', value: [chart.zodiac === 'sidereal' ? '恒星黄道 · Lahiri' : '回归黄道', houseSystems.find(item => item.value === chart.house_system)?.label, chart.timezone, reading?.version || chart.ephemeris_version].filter(Boolean).join(' · ') },
      ...bodies.map(body => ({ label: body.label, value: `${body.names} · 黄经 ${body.degrees}` })),
      ...(chart.ascendant == null ? [{ label: '取样时段（UTC）', value: `${chart.utc_start || '未记录'} 至 ${chart.utc_end || '未记录'}` }] : [{ label: '上升点黄经', value: degreeText(chart.ascendant) }]),
    ],
    icon: 'seal',
  }
}
