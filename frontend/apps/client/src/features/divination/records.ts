import { beijingStamp } from '../../shared/beijingTime'
import { forgetInterpretation, type InterpretationPreview } from './interpretation'
import type { Situation } from './situation'
import type { PersonalityResult } from './personality'
import { forgetDreamClues, type DreamObservation } from './dream'
import { dateKey, makeId, readPreviousWebData } from '../../shared/storage'
import { accountStore, ApiError, api, identity, live, requireVisitor } from '../../shared/api'
import { degreeText, type NatalResult, type TransitResult } from '../charts/astro'
import type { PersonalPeriod } from '../charts/personalPeriod'
import { aspectTitle, type DailyEventSnapshot, type DailyOverviewSnapshot } from '../charts/personalDaily'
import type { AdvancedResult } from '../charts/advancedAstro'
import { cards, choicePosition, type DailyTarotText, type DrawnCard, type TarotChoices } from './tarot'
import { readComparison } from './choiceComparison'
import { type OracleResult } from './oracle'
import { type ZiweiResult } from '../charts/ziwei'
import { basicLiuyao, hexagram, yaoNames, type RecordedMethod, type LiuyaoResult, type LiuyaoWireResult, type Yao } from './liuyao'
import { diceSections, type BookReading, type DiceFace, type DiceReading } from './lightDraw'
import { baziClockConvention, projectBazi, type BaziReading, type BaziWireResult } from '../charts/bazi'
import { projectBaziPair, type BaziPair, type BaziWirePair } from '../charts/baziPair'
import { destination, type Destination } from '../../shared/navigation'

import type { Chapter, Study } from '../charts/study'
import type { SynastryResult } from '../charts/synastry'
const pendingReads = new Map<string, Promise<Reading | undefined>>()

export interface ReadingSection {
  title: string
  content: string
  insight_id?: string | null
}
export interface ReadingSnapshot {
  schema_version: 1
  input_source: string
  configuration: {
    birth?: BirthSnapshot
    timezone?: string
    time_precision?: string
    method?: RecordedMethod
    cast_time?: string
    day_boundary?: 'midnight' | 'late_zi'
    date?: string
    spread?: string
    choices?: TarotChoices
    choice_criterion?: string
    chart?: ChartConfiguration
    profile_id?: string | null
    profile_name?: string
    profile_relation?: string
    members?: ChartConfiguration[]
    house_system?: string
    zodiac?: string
    orb?: number
    latitude?: number
    longitude?: number | null
  }
  sources: { kind: 'calculation' | 'traditional' | 'editorial' | 'random' | 'user'; name: string; version: string | null; scope: string }[]
  summary: string
  evidence: { label: string; path: string; value: string }[]
}

interface ChartConfiguration {
  birth_snapshot?: BirthSnapshot
  name?: string
  timezone?: string
  time_precision?: string
  clock_basis?: string
  day_boundary?: string
  hour_stem_basis?: string
  solar_term_basis?: string
  longitude?: number | null
}

interface BirthSnapshot {
  year: number
  month: number
  day: number
  calendar: 'solar' | 'lunar'
  leap_month: boolean
  birth_time?: string | null
  fold?: number | null
}

export interface Reading {
  id: string
  kind: string
  title: string
  topic: string
  summary: string
  sections: ReadingSection[]
  createdAt: string
  date: string
  note: string
  saved: boolean
  version: string
  snapshot?: ReadingSnapshot | null
  cards?: DrawnCard[]
  spreadReading?: string
  dailyText?: DailyTarotText
  lines?: Yao[]
  castContext?: { topic?: string; at?: string; zone?: string }
  liuyao?: LiuyaoResult
  bazi?: BaziReading
  studyChapter?: Chapter
  study?: Study
  baziPair?: BaziPair
  synastry?: SynastryResult
  source?: Destination
  online?: boolean
  preview?: InterpretationPreview | null
  summaryOnly?: boolean
  inputSource?: string
  profileName?: string
  natal?: NatalResult
  advanced?: AdvancedResult
  transit?: TransitResult
  personalPeriod?: PersonalPeriod
  dailyEvent?: DailyEventSnapshot
  tarotTopic?: string
  tarotChoices?: TarotChoices
  tarotAction?: string
  situation?: Situation
  tarotCriterion?: string
  ziwei?: ZiweiResult
  dice?: DiceReading
  book?: BookReading
  dream?: DreamObservation
  personality?: PersonalityResult
  oracle?: OracleResult
}

type PreviousReading = {
  id: string
  question: string
  createdAt: string
  note: string
  saved: boolean
} & (
  | { kind: 'tarot'; value: { cards: DrawnCard[] } }
  | { kind: 'bazi'; value: BaziReading }
  | { kind: 'liuyao'; value: { lines: Yao[] } }
  | { kind: 'oracle'; value: { title: string; verse: string; reading: string } }
  | { kind: 'dream'; value: { mood: string } }
)

function previousReadings(): Reading[] {
  const previous = readPreviousWebData<PreviousReading[]>('results', [])
  if (!Array.isArray(previous)) return []
  return previous.flatMap((item): Reading[] => {
    if (!item?.value || !item.id || typeof item.createdAt !== 'string') return []
    const common = {
      id: item.id,
      kind: item.kind,
      topic: item.question || '',
      date: beijingStamp(item.createdAt, true).slice(0, 10),
      createdAt: item.createdAt,
      note: item.note || '',
      saved: item.saved,
      version: 'prototype-v1',
    }
    switch (item.kind) {
      case 'tarot':
        return [
          {
            ...common,
            title: '塔罗占卜',
            summary: item.value.cards.map((card) => cards[card.index]?.[0]).join(' · '),
            cards: item.value.cards,
            sections: item.value.cards.map((card) => ({
              title: card.position,
              content: cards[card.index]?.[card.reversed ? 2 : 1] || '',
            })),
            source: destination('divination', 'tarot'),
          },
        ]
      case 'bazi':
        return [
          {
            ...common,
            title: '八字命盘',
            summary: item.value.pillars.map((pillar) => pillar.text).join(' · '),
            sections: [],
            bazi: item.value,
            source: destination('charts', 'bazi'),
          },
        ]
      case 'liuyao':
        return [
          {
            ...common,
            title: '六爻问事',
            summary: hexagram(item.value.lines),
            lines: item.value.lines,
            sections: [],
            source: destination('divination', 'liuyao'),
          },
        ]
      case 'oracle':
        return [
          {
            ...common,
            title: '问签 · ' + item.value.title,
            summary: item.value.verse,
            sections: [{ title: '签文释义', content: item.value.reading }],
            source: destination('divination', 'oracle'),
          },
        ]
      case 'dream':
        return [
          {
            ...common,
            title: '梦境记录',
            summary: '醒来的感受 · ' + item.value.mood,
            sections: [],
            source: destination('divination', 'dream'),
          },
        ]
      default:
        return []
    }
  })
}

// Keep full online details in memory and persist a small index for offline browsing.
export const readings = accountStore<Reading[]>('readings', live ? [] : previousReadings(), items =>
  [...items.filter(item => item.online).slice(0, 100).map(item => ({
    id: item.id, kind: item.kind, title: item.title, summary: item.summary,
    date: item.date, createdAt: item.createdAt, saved: item.saved, version: item.version,
    studyChapter: item.studyChapter, inputSource: item.inputSource || item.snapshot?.input_source,
    profileName: item.profileName || item.snapshot?.configuration.profile_name, topic: '', sections: [], note: '',
    online: true, summaryOnly: true,
  } satisfies Reading)), ...items.filter(item => !item.online)],
)

export function createReading(
  input: Omit<Reading, 'id' | 'createdAt' | 'date' | 'note' | 'saved' | 'version'>,
  saved = false,
  version = 'mock-v1',
  day = dateKey(),
) {
  const item = {
    ...input,
    id: makeId(),
    date: day,
    createdAt: new Date().toISOString(),
    note: '',
    saved,
    version,
  }
  return readings.write([item, ...readings.state.value]) ? item : undefined
}

export async function updateReading(id: string, patch: Partial<Pick<Reading, 'note' | 'saved'>>) {
  const item = readings.state.value.find((value) => value.id === id)
  if (item?.online) {
    remember(project(await api<ApiReading>('/readings/' + id, { method: 'PUT', body: patch })))
    return true
  }
  return readings.write(readings.state.value.map((value) => value.id === id ? { ...value, ...patch } : value))
}

export async function removeReading(id: string) {
  const account = identity.value?.id
  if (readings.state.value.find((item) => item.id === id)?.online) await api('/readings/' + id, { method: 'DELETE' })
  if (identity.value?.id === account) {
    forgetInterpretation(id)
    forgetDreamClues(id)
    readings.write(readings.state.value.filter((item) => item.id !== id))
  }
  return identity.value?.id === account
}

type WireResult =
  | { kind: 'tarot' | 'daily'; result: { spread?: { id: string; name: string }; cards?: (DrawnCard & { name: string; meaning: string })[]; spread_reading?: string; daily_text?: DailyTarotText; choices?: TarotChoices; action?: string; choice_criterion?: string } }
  | { kind: 'oracle'; result: OracleResult }
  | { kind: 'liuyao'; result: Omit<Partial<LiuyaoWireResult>, 'lines'> & { lines?: (Yao | { value: Yao })[] } }
  | { kind: 'bazi-study'; result: Study }
  | { kind: 'bazi'; result: BaziWireResult }
  | { kind: 'match-bazi'; result: BaziWirePair }
  | { kind: 'astro'; result: NatalResult }
  | { kind: 'advanced-astro'; result: AdvancedResult }
  | { kind: 'astro-transit'; result: TransitResult }
  | { kind: 'astro-period'; result: PersonalPeriod }
  | { kind: 'astro-daily'; result: DailyEventSnapshot | DailyOverviewSnapshot }
  | { kind: 'guide'; result: { subject: string; title: string; summary: string; facts: { label: string; value: string }[];
        reference?: { sign: string; period: string; day: string; start_date: string; timezone: string; revision?: number | null; content_revision?: number | null } } }
  | { kind: 'ziwei'; result: ZiweiResult }
  | { kind: 'match-astro'; result: SynastryResult }
  | { kind: 'dice'; result: { planet_index: number; planet: string; sign: string; sign_name: string; house: number; mapping_version?: string; faces?: DiceFace[] } }
  | { kind: 'book'; result: { answer: string; entry_id?: string; content_version?: string } }
  | { kind: 'mbti'; result: PersonalityResult }
  | { kind: 'dream'; result: DreamObservation }

type ApiReading = WireResult & {
  interpretation_preview?: InterpretationPreview | null
  id: string
  note: string
  saved: boolean
  rules_version: string
  snapshot?: ReadingSnapshot | null
  created_at: string
  request_data: { topic?: string; situation?: Situation; question?: string; date?: string; day?: string; text?: string; method?: RecordedMethod; birth?: BirthSnapshot; profile_id?: string | null }
}

function project(value: ApiReading): Reading {
  const common = {
    id: value.id, kind: value.kind, createdAt: value.created_at,
    date: value.request_data.date || (value.kind === 'astro-daily' ? value.request_data.day : undefined) || beijingStamp(value.created_at, true).slice(0, 10),
    topic: value.request_data.question || '', note: value.note || '', saved: value.saved,
    version: value.rules_version, online: true,
    snapshot: value.snapshot, preview: value.interpretation_preview, situation: value.request_data.situation,
  }
  switch (value.kind) {
    case 'tarot':
    case 'daily': {
      const daily = value.kind === 'daily'
      const spread = value.result.spread
      const cards = value.result.cards || []
      const legacy = spread?.id === 'choices' ? readComparison(value.request_data.question) : undefined
      const choices: TarotChoices | undefined = value.result.choices ?? (legacy && [legacy.first, legacy.second])
      return {
        ...common, title: daily ? '今日塔罗' : spread?.name ? '塔罗 · ' + spread.name : '塔罗记录',
        summary: value.snapshot?.summary ?? cards.map((card) => card.name + ' · ' + (card.reversed ? '逆位' : '正位')).join(' / '),
        cards: cards.map((card) => ({ ...card, position: daily ? '今日' : card.position })),
        spreadReading: value.result.spread_reading, dailyText: value.result.daily_text,
        tarotTopic: value.request_data.topic, tarotChoices: choices, tarotAction: value.result.action, tarotCriterion: value.result.choice_criterion || legacy?.criterion,
        sections: cards.map((card, index) => ({
          title: (daily ? '今日' : choicePosition(card.position, index, choices)) + ' · ' + card.name,
          content: card.meaning,
        })),
        source: destination('divination', value.kind, { spread: spread?.id }),
      }
    }
    case 'oracle':
      return {
        ...common, title: '问签 · ' + value.result.title, summary: value.result.verse,
        sections: [{ title: '签文释义', content: value.result.reading }, { title: '出处', content: value.result.source }],
        oracle: value.result,
        source: destination('divination', 'oracle', value.result.requested_topic ? { oracleTopic: value.result.requested_topic } : undefined),
      }
    case 'liuyao': {
      const { result } = value
      const lines = (result.lines || []).map(line => typeof line === 'number' ? line : line?.value)
      const source = destination('divination', 'liuyao')
      if (lines.length !== 6 || !lines.every(line => [6, 7, 8, 9].includes(line))) {
        return { ...common, title:'六爻记录', summary:value.snapshot?.summary || result.hexagram || '六爻记录',
          sections:[{ title:'原始爻表', content:'这份记录缺少完整六爻。' }], source }
      }
      const base = basicLiuyao(lines, value.request_data.method, result.coins || undefined)
      const reading = { ...base, hexagram:result.hexagram || base.hexagram,
        changedHexagram:result.changed_hexagram === undefined ? base.changedHexagram : result.changed_hexagram,
        moving:result.moving_lines ?? base.moving, analysis:result.analysis }
      return {
        ...common, title: '六爻 · ' + reading.hexagram,
        summary: reading.hexagram + (reading.changedHexagram ? ' → ' + reading.changedHexagram : ' · 静卦'),
        lines, liuyao:reading,
        sections: [{
          title: '爻序与动爻', content: reading.moving.length
            ? '动爻为' + reading.moving.map(index => yaoNames[index - 1]).join('、') + '，由下往上读取。'
            : '此卦无动爻。',
        }],
        source,
      }
    }
    case 'bazi-study': {
      const study = value.result
      return {
        ...common, study, studyChapter: study.chapter, title: study.title, summary: study.members.map(m => m.name).join('、') + (study.year ? ' · ' + study.year : ''),
        sections: [], source: destination('charts', 'bazi', { snapshot: value.id }),
      }
    }
    case 'bazi': {
      const result = value.result
      const bazi = projectBazi(result, value.request_data.birth)
      return {
        ...common, title: '八字命盘', summary: bazi.pillars.map((item) => item.text).join(' · '),
        sections: [
          { title: '出生资料快照', content: [bazi.birthDate || result.solar_date, bazi.birthTime || '时辰不详', result.birth_city, result.timezone].filter(Boolean).join(' · ') },
          { title: '排盘口径', content: (bazi.solarTime ? '真太阳时（近似）' : '当地钟表时间') + ' · ' + baziClockConvention(bazi.lateZi, bazi.splitZi) },
        ],
        bazi,
        source: destination('charts', 'bazi', { id: value.request_data.profile_id || undefined }),
      }
    }
    case 'match-bazi': {
      const baziPair = projectBaziPair(value.result)
      return {
        ...common, title: '八字合盘', summary: baziPair.first.name + ' × ' + baziPair.second.name,
        sections: [], baziPair, source: destination('charts', 'match-bazi'),
      }
    }
    case 'dice': {
      const result = value.result
      const dice: DiceReading = {
        planet: result.planet_index, sign: result.sign, house: result.house - 1,
        faces: result.faces, mappingVersion: result.mapping_version,
        savedLabels: !result.faces && result.planet && result.sign_name
          ? [result.planet, result.sign_name, '第' + result.house + '宫'] : undefined,
      }
      return {
        ...common, title: '星座骰子',
        summary: result.planet + ' · ' + result.sign_name + ' · 第' + result.house + '宫',
        dice,
        sections: diceSections(dice),
        source: destination('divination', 'dice'),
      }
    }
    case 'book':
      return {
        ...common, title: '答案之书', summary: value.result.answer,
        book: { entryId: value.result.entry_id, contentVersion: value.result.content_version },
        sections: [{ title: '留给自己', content: '这句话让你最先想到哪件眼下可以尝试的事？' }],
        source: destination('divination', 'book'),
      }
    case 'mbti':
      return {
        ...common, title: '四维性格测验', summary: value.snapshot?.summary || value.result.pattern,
        personality: { ...value.result, profileName: value.snapshot?.configuration.profile_name,
          profileRelation: value.snapshot?.configuration.profile_relation }, sections: [], source: destination('divination', 'mbti'),
      }
    case 'dream':
      return {
        ...common, title: '梦境记录', topic: value.request_data.text || '',
        summary: value.result.mood ? '醒来的感受 · ' + value.result.mood : '私人梦境记录',
        sections: [], dream: value.result,
        source: destination('divination', 'dream'),
      }
    case 'astro':
      return {
        ...common, title: '西洋本命盘', summary: value.snapshot?.summary || (value.result.ascendant == null ? (value.result.mode === 'date' ? '出生日期盘 · 日内黄经范围' : '西洋本命盘 · 地心星体') : '上升点 ' + degreeText(value.result.ascendant)),
        natal: value.result,
        sections: value.result.planets.map((body) => ({
          title: body.name, content: body.range ? degreeText(body.range.from, 3) + ' 至 ' + degreeText(body.range.to, 3)
            : degreeText(body.longitude ?? 0) + (body.house == null ? '' : ' · 第 ' + body.house + ' 宫') + (body.retrograde ? ' · 逆行' : ''),
        })),
        source: destination('charts', 'astro'),
      }
    case 'advanced-astro':
      return {
        ...common, title: value.result.title, advanced: value.result,
        summary: value.snapshot?.summary || value.result.members.map(member => member.name).join(' × '),
        sections: [{ title: '计算口径', content: value.result.convention }],
        source: destination('charts', 'advanced', { snapshot: value.id }),
      }
    case 'astro-daily':
      if (value.result.event === null) return {
        ...common, title: '个人每日行运', summary: value.result.overview.theme,
        sections: [{ title: '今天可以试试', content: value.result.overview.action }],
        source: destination('today', 'personal', { date: value.result.day, timezone: value.result.timezone }),
      }
      return {
        ...common, title: '个人每日行运相位', summary: aspectTitle(value.result.event), dailyEvent: value.result,
        sections: [{ title: '取样日期与时区', content: value.result.day + ' · ' + value.result.timezone }],
        source: destination('today', 'personal', { date: value.result.day, timezone: value.result.timezone }),
      }
    case 'guide': {
      const reference = value.result.reference
      const fortuneSource = destination('today', 'fortune', reference ? {
        sign: reference.sign, period: reference.period, timezone: reference.timezone,
        date: reference.revision || reference.content_revision ? reference.start_date : reference.day,
        revision: reference.revision?.toString(), contentRevision: reference.content_revision?.toString(),
      } : {})
      return { ...common, title: value.result.title, summary: value.result.summary,
        sections: value.result.facts.map(fact => ({ title: fact.label, content: fact.value })),
        source: value.result.subject === 'mansion' ? destination('charts', 'mansion') : value.result.subject === 'zodiac-pair'
          ? destination('explore', 'compatibility') : fortuneSource }
    }
    case 'astro-period':
      return {
        ...common, title: '西洋个人行运', summary: value.result.summary,
        personalPeriod: value.result, sections: [{ title: value.result.theme, content: value.result.action }],
        source: destination('today', 'personal', { snapshot: value.id }),
      }
    case 'astro-transit':
      return {
        ...common, title: value.result.natal ? '星盘行运' : '实时天象', transit: value.result,
        summary: value.result.local.slice(0, 16).replace('T', ' ') + ' · ' + (value.result.natal ? value.result.active.length + ' 组当前相位' : '当时天象'),
        sections: [], source: destination('charts', 'transit'),
      }
    case 'ziwei': {
      const chart = value.result
      return {
        ...common, title: '紫微斗数', ziwei: chart,
        summary: '命宫 ' + chart.palaces[chart.soul_palace]?.branch + ' · 身宫 ' + chart.palaces[chart.body_palace]?.branch + ' · ' + chart.element,
        sections: [], source: destination('charts', 'ziwei'),
      }
    }
    case 'match-astro':
      return {
        ...common, title: '西洋比较盘', summary: value.snapshot?.summary || value.result.members.map(m => m.name).join(' × '),
        topic: value.result.topic.label, sections: [], synastry: value.result,
        source: destination('charts', 'match-astro', { snapshot: value.id }),
      }
  }
}

function remember(item: Reading) {
  const items = readings.state.value
  const index = items.findIndex(value => value.id === item.id)
  if (index >= 0) {
    const updated = items.slice()
    updated[index] = item
    readings.write(updated)
  } else {
    readings.write([item, ...items].sort((a, b) => b.createdAt.localeCompare(a.createdAt)))
  }
  return item
}

export async function performReading(
  kind: WireResult['kind'], payload: object, key: string | undefined, timezone?: string, day?: string, expectedAccount?: string,
) {
  const user = await requireVisitor()
  if (expectedAccount && user.id !== expectedAccount) throw new ApiError(409, 'reading_account_changed', '账号已切换，请回到当前账号的体验。')
  const path = kind === 'daily'
    ? 'daily-tarot?timezone=' + encodeURIComponent(timezone || 'Asia/Shanghai') + (day ? '&day=' + encodeURIComponent(day) : '')
    : kind
  const result = await api<ApiReading>('/readings/' + path, { method: 'POST', body: payload, key })
  const item = project(result)
  if (identity.value?.id !== user.id) throw new ApiError(409, 'reading_account_changed', '账号已切换，请回到当前账号的体验。')
  return remember(item)
}

export async function refreshDailyTarot(timezone: string, day: string) {
  const account = identity.value
  if (!live || !account) return
  const cached = readings.state.value.find(item => item.kind === 'daily' && item.date === day)
  const result = await api<ApiReading | null>('/readings/daily-tarot?day=' + day + '&timezone=' + encodeURIComponent(timezone))
  if (identity.value?.id !== account.id) return
  if (result) return remember(project(result))
  if (cached && readings.state.value.includes(cached)) {
    readings.write(readings.state.value.filter(item => item !== cached))
  }
}

export async function refreshReadings() {
  await loadReadingSummaries({ limit: 100 })
}

type SummaryFilters = { kind?: string; study_chapter?: 'relations'; saved?: boolean; search?: string; day?: string; profile_id?: string; timezone?: string; offset?: number; limit?: number }
interface WireSummary {
  id: string; kind: string; title: string; summary: string; saved: boolean; date: string | null
  created_at: string; rules_version: string; study_chapter: Chapter | null
  input_source?: string | null; profile_name?: string | null
}

export async function loadReadingSummaries(filters: SummaryFilters) {
  const user = identity.value?.id
  if (!live || !user) return { items: [] as Reading[], next: null }
  const query = Object.entries(filters).filter(([, value]) => value !== undefined && value !== '')
    .map(([key, value]) => key + '=' + encodeURIComponent(String(value))).join('&')
  const values = await api<{ items: WireSummary[]; next_offset: number | null }>('/readings/summaries?' + query)
  if (identity.value?.id !== user) return { items: [] as Reading[], next: null }
  const items = values.items.map((row): Reading => ({
    id: row.id, kind: row.kind, title: row.title, summary: row.summary, saved: row.saved,
    date: row.date || beijingStamp(row.created_at, true).slice(0, 10), createdAt: row.created_at,
    version: row.rules_version, studyChapter: row.study_chapter || undefined,
    inputSource: row.input_source || undefined, profileName: row.profile_name || undefined,
    topic: '', sections: [], note: '', online: true, summaryOnly: true,
  }))
  const merged = new Map(readings.state.value.map(item => [item.id, item]))
  for (const item of items) {
    const previous = merged.get(item.id)
    merged.set(item.id, previous && !previous.summaryOnly ? { ...previous, saved: item.saved } : item)
  }
  readings.write([...merged.values()].sort((a, b) => b.createdAt.localeCompare(a.createdAt)))
  return { items, next: values.next_offset }
}

export async function fetchReading(id: string) {
  if (!live || !identity.value || !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id)) return
  const user = identity.value.id
  const key = user + ':' + id
  let pending = pendingReads.get(key)
  if (!pending) {
    pending = api<ApiReading>('/readings/' + id).then(value => {
      if (identity.value?.id === user) return remember(project(value))
    }).catch(cause => {
      if (cause instanceof ApiError && cause.status === 404 && identity.value?.id === user)
        readings.write(readings.state.value.filter((item) => item.id !== id))
      throw cause
    }).finally(() => { pendingReads.delete(key) })
    pendingReads.set(key, pending)
  }
  return pending
}
