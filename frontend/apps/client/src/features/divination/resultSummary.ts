import { readableFacts } from '../../shared/readingText'
import { beijingStamp, timeZoneLabel } from '../../shared/beijingTime'
import { destination, type Query } from '../../shared/navigation'
import { displayDate } from '../../shared/storage'
import { signById, signs } from '../catalog/zodiac'
import { concernReturn } from '../catalog/concerns'
import { reportReturn } from '../ai/reportThemes'
import { degreeText, houseSystems, type NatalResult } from '../charts/astro'
import { localInterpretation, starRecord } from './interpretation'
import type { Reading } from './records'
import { cards, choicePosition, positionNotes } from './tarot'
import { basicLiuyao, yaoNames } from './liuyao'

export type ResultKind = 'tarot' | 'astro'
export function lightToolView(value?: string) {
  if (value === 'dice' || value === 'book' || value === 'dream') return value
}
export type ResultOrigin = 'home' | 'explore' | 'records' | 'favorites' | 'journal' | 'mine' | 'mbti' | 'light-tool'

export function lightToolHistory(tool: NonNullable<ReturnType<typeof lightToolView>>, query: Query, mode?: 'drafts') {
  return destination('account', 'records', { kind: tool, from: 'light-tool', tool, origin: query.from, topic: query.topic, mode })
}

export function lightResultContext(query: Query): Query {
  const mode = query.mode === 'drafts' ? 'drafts' : undefined
  if (query.from === 'light-tool' && lightToolView(query.tool)) {
    return { tool: query.tool, origin: query.origin, topic: query.topic, mode }
  }
  if (query.from === 'records' && query.historyFrom === 'light-tool' && lightToolView(query.kind)) {
    return { kind: query.kind, historyFrom: 'light-tool', origin: query.origin, topic: query.topic, mode }
  }
  return {}
}
export interface ResultSummary {
  title: string
  context: string
  source: string
  conclusion: string
  action?: string
  facts: string[]
  basis: { label: string; value: string }[]
  icon: string
}

export function resultOrigin(value?: string): ResultOrigin | undefined {
  if (value === 'home' || value === 'explore' || value === 'records' || value === 'favorites' || value === 'journal' || value === 'mine' || value === 'mbti' || value === 'light-tool') return value
}

export function resultReturn(query: Query) {
  const report = reportReturn(query, query.from === 'report-preview' ? query.id : undefined)
  if (report) return report
  if (query.report && /^[0-9a-f-]{36}$/i.test(query.report)) return destination('ai', 'report', {
    id: query.report, chapter: query.reportChapter,
    anchor: query.reportAnchor === 'original-reading' ? query.reportAnchor : undefined,
  })
  if (query.from === 'ai-chat' && /^[a-f0-9-]{36}$/i.test(query.chat || '')) {
    return destination('ai', 'chat', { id: query.chat, message: query.message })
  }
  if (query.from === 'journal' && /^\d{4}-\d{2}-\d{2}$/.test(query.journalDay || '')) {
    return destination('account', query.journalView === 'journal-edit' ? 'journal-edit' : 'journal-entry', { id: query.journalDay, anchor: 'reading' })
  }
  if (query.from === 'favorites') return destination('account', 'favorites', { entry: query.favorite })
  if (query.from === 'mbti') return destination('divination', 'mbti', {
    resume: '1', topic: query.topic,
    from: ['home', 'explore', 'concern'].includes(query.origin || '') ? query.origin : undefined,
  })
  if (query.from === 'tarot-table' || query.from === 'tarot-daily') return destination('divination', query.from === 'tarot-table' ? 'tarot' : 'daily', {
    spread: query.spread, from: query.tableFrom, topic: query.topic,
  })
  if (query.from === 'cast-tool' && (query.tool === 'liuyao' || query.tool === 'oracle'))
    return destination('divination', query.tool, { from: query.origin, topic: query.topic, oracleTopic: query.oracleTopic })
  if (query.from === 'records' && query.historyFrom === 'cast-tool' && (query.kind === 'liuyao' || query.kind === 'oracle'))
    return destination('account', 'records', { from: 'cast-tool', kind: query.kind, tool: query.kind,
      origin: query.origin, topic: query.topic, oracleTopic: query.oracleTopic })
  const tool = lightToolView(query.tool)
  if (query.from === 'light-tool' && tool) return destination('divination', tool, {
    from: ['home', 'explore', 'concern', 'records'].includes(query.origin || '') ? query.origin : undefined,
    topic: query.topic, mode: query.mode === 'drafts' ? 'drafts' : undefined,
  })
  const historyTool = lightToolView(query.kind)
  if (query.from === 'records' && historyTool) {
    return query.historyFrom === 'light-tool'
      ? lightToolHistory(historyTool, { from: query.origin, topic: query.topic }, query.mode === 'drafts' ? 'drafts' : undefined)
      : destination('account', 'records', { kind: historyTool })
  }
  const concern = concernReturn(query)
  if (concern) return concern
  const from = resultOrigin(query.from)
  if (from === 'records' && (query.kind === 'tarot' || query.kind === 'daily')) return destination('account', 'records', {
    kind: query.kind, from: query.historyFrom, tableFrom: query.tableFrom, spread: query.spread, topic: query.topic,
  })
  if (from === 'mine') return destination('account')
  if (from === 'records' && query.chapter === 'relations') return destination('account', 'records', { kind: 'bazi-study', chapter: 'relations' })
  return from === 'home' || from === 'explore' ? destination(from) : destination('account', from || 'records')
}

export function resultExample(query: Query): ResultKind | undefined {
  if (!query.id && (query.sample === 'tarot' || query.sample === 'astro')) return query.sample
}

export function tarotSummary(reading?: Reading): ResultSummary | undefined {
  const drawn = reading ? reading.cards : [{ index: 17, reversed: false, position: '此刻' }]
  if (!drawn?.length) return
  const first = reading?.preview || localInterpretation(reading || starRecord, !reading)
  const facts = drawn.map((card, index) => `${choicePosition(card.position, index, reading?.tarotChoices)} · ${card.name || cards[card.index]?.[0] || '历史牌面'}${card.reversed ? '（逆位）' : '（正位）'}`)
  const meanings = drawn.map((card, index) => reading?.sections[index]?.content || card.meaning || cards[card.index]?.[card.reversed ? 2 : 1] || '')
  const config = reading?.snapshot?.configuration
  return {
    title: reading?.title || '塔罗示例',
    context: reading ? [displayDate(reading.date), reading.topic].filter(Boolean).join(' · ') : '公开示例 · 一直想跟朋友修复关系，今天可以从哪一步开始？',
    source: !reading ? '公开示例 · 命盘说-万象有解塔罗牌义' : reading.snapshot ? '体验快照 · 命盘说-万象有解塔罗牌义' : '历史记录 · 当时保存的牌义',
    conclusion: first.summary || (drawn.length === 1 ? reading?.tarotAction : reading?.spreadReading) || meanings[0] || reading?.summary || facts[0]!,
    action: first.action || reading?.dailyText?.action || (drawn.length > 1 ? reading?.tarotAction : undefined) || '从一个牌位选出今天可以试的一小步。',
    facts,
    basis: [
      { label: '抽牌时使用的资料', value: [reading?.snapshot?.input_source || (reading ? '历史记录' : '固定示例牌面'), config?.spread, timeZoneLabel(config?.timezone)].filter(Boolean).join(' · ') },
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
  const context = [chart.local_time?.replace('T', ' ') || chart.local_date, chart.place, timeZoneLabel(chart.timezone)].filter(Boolean).join(' · ')
  return {
    title: reading ? (chart.mode === 'date' ? '出生日期盘' : '西洋本命盘') : '西洋本命盘示例',
    context,
    source: `${reading ? '体验快照' : '公开示例'} · 按出生日期计算的星体位置`,
    conclusion: rising ? `本命盘的上升点落在${rising}。` : chart.mode === 'date'
      ? '这份日期盘展示出生当天的太阳与月亮位置范围。' : '这份本命盘保留了出生时刻的星体位置。',
    facts,
    action: '挑一颗星体，查看它在这份快照中的位置。',
    basis: [
      { label: '计算口径', value: [chart.zodiac === 'sidereal' ? '恒星黄道 · 拉希里岁差' : '回归黄道', houseSystems.find(item => item.value === chart.house_system)?.label, timeZoneLabel(chart.timezone)].filter(Boolean).join(' · ') },
      ...bodies.map(body => ({ label: body.label, value: `${body.names} · 黄经 ${body.degrees}` })),
      ...(chart.ascendant == null ? [{ label: '出生当天的计算时段（北京时间）', value: `${beijingStamp(chart.utc_start || '未记录', true, true)} 至 ${beijingStamp(chart.utc_end || '未记录', true, true)}` }] : [{ label: '上升点黄经', value: degreeText(chart.ascendant) }]),
    ],
    icon: 'seal',
  }
}

export function savedResultSummary(reading: Reading): ResultSummary {
  const { kind, snapshot } = reading
  const data = readableFacts(snapshot?.evidence || [])
  const lead = reading.study?.groups[0]?.insight || reading.study?.cards[0]
  const pair = reading.study?.pairs[0]
  const hexagram = reading.liuyao || (reading.lines ? basicLiuyao(reading.lines) : undefined)
  const dream = reading.dream?.fragments?.find(part => part && reading.topic.includes(part)) || reading.topic.slice(0, 110)
  const focus = hexagram?.moving.map(position => yaoNames[position - 1]).filter(Boolean)
  const conclusion = lead?.text || (kind === 'dream' && dream ? '梦境摘录 · ' + dream : '')
    || (hexagram ? [reading.summary || hexagram.hexagram, focus?.length ? '动爻 ' + focus.join('、') : '六爻阴阳保持不变'].join(' · ') : '')
    || reading.summary || reading.sections[0]?.content || '这条记录保留了当时可读的内容。'
  const actions: Record<string, string> = {
    dream: '从原文挑一个画面，记下醒来时最明显的感受。', mbti: '挑一项分数，回看那一维的原题和实际选择。',
    liuyao: '从原问题里选一项今天可以核实的条件。', oracle: '选一句签文，写下一件它让你想到、今天能试的事。',
    book: '写下一件这句话让你想到的小事。', dice: '分别核对星体、星座与宫位，再选一个生活场景试试。',
    ziwei: '先核对命宫、身宫及其保存的宫位与星体。', 'match-bazi': '先核对双方同一柱位，再选一件可以商量的事。',
  }
  const derived = kind === 'dream' && dream ? [{ label: '原梦境摘录', value: dream }]
    : kind === 'mbti' && reading.personality?.review?.length ? [{ label: '作答依据', value: '本次保存了 ' + reading.personality.review.length + ' 道题的作答。' }]
    : reading.bazi ? reading.bazi.pillars.map(item => ({ label: item.label, value: item.text + ' · ' + item.elements })) : []
  return {
    title: reading.title,
    context: displayDate(reading.date),
    source: snapshot?.input_source || (reading.online ? '历史记录' : '本机记录'),
    conclusion, action: lead?.advice || actions[kind] || '选一项原始依据，和当时的问题对照后记下一步。',
    facts: [pair?.names.join(' × ') || '', ...data.slice(0, 2).map(item => item.label + ' · ' + item.value)].filter(Boolean),
    basis: [
      ...derived, ...(lead?.evidence.map(item => ({ label: item.source, value: item.value })) || []),
      ...data.map(item => ({ label: item.label, value: item.value })),
      ...(!data.length ? reading.sections.map(item => ({ label: item.title, value: item.content })) : []),
      ...(!data.length && !derived.length && !lead?.evidence.length && !reading.sections.length
        ? [{ label: '已保存摘要', value: conclusion }] : []),
    ],
    icon: ({ dream: 'note', mbti: 'test', ziwei: 'chart', 'bazi-study': 'bazi', 'match-bazi': 'match' } as Record<string, string>)[kind] || kind,
  }
}
