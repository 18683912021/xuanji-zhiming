import type { Situation } from './situation'
import { localStore } from '../../shared/storage'
import { accountStore, live } from '../../shared/api'
import type { CastMethod, CoinRound, Yao } from './liuyao'
import type { DrawnCard } from './tarot'
import { destination } from '../../shared/navigation'
import { dailyTarotDay } from './dailyTarot'
import { personalityDraft } from './personality'
import { readingAttempts, type AttemptKind } from './readingAttempts'

export type DivinationKind = 'oracle' | 'liuyao' | 'dice' | 'book' | 'dream'
export const divinationDrafts = accountStore<Partial<Record<DivinationKind, {
  question: string; lines: Yao[]; method: string; theme: string; dream: string; mood: string; updatedAt?: string
}>>>('divination-drafts', {})

export const tarotDraft = accountStore<{
  drawId: string; restartKey?: string; preset?: 'tarot-topic'; spread: string; topic: string; question: string; choices?: [string, string]; started?: boolean
  situation?: Situation
  questionVersion?: 2
  questionApproval?: string
  criterion?: string
  localDeck?: Pick<DrawnCard, 'index' | 'reversed'>[]
  localResultId?: string
  picks: { slot: number; card: DrawnCard }[]; updatedAt?: string
} | null>('tarot-draft', null)

export const liuyaoDraft = localStore('liuyao-draft', {
  question: '',
  lines: [] as Yao[],
  method: 'coins',
})

export interface LiuyaoDraft {
  situation?: Situation
  question: string
  method: CastMethod
  rounds: { value: Yao; coins?: CoinRound }[]
  reviewing?: boolean
  started?: string
  resultId?: string
  legacy?: boolean
  timezone?: string
  dayBoundary?: 'midnight' | 'late_zi'
  focus?: string
  updatedAt?: string
}

export function freshLiuyaoDraft(): LiuyaoDraft {
  return { question: '', method: 'coins', rounds: [] }
}

export const liuyaoCast = accountStore<LiuyaoDraft | null>('liuyao-cast', null)

export function readLiuyaoDraft(): LiuyaoDraft {
  if (liuyaoCast.state.value) return liuyaoCast.state.value
  const legacy = live ? divinationDrafts.state.value.liuyao : liuyaoDraft.state.value
  if (!legacy) return freshLiuyaoDraft()
  const rounds = legacy.lines.filter(value => [6, 7, 8, 9].includes(value)).slice(0, 6).map(value => ({ value }))
  return { question: legacy.question, method: rounds.length || legacy.method === 'manual' ? 'manual' : 'coins', rounds,
    legacy: Boolean(rounds.length && legacy.method === 'coins') }
}

export const experienceNames: Record<string, string> = {
  tarot: '塔罗占卜', daily: '每日塔罗', liuyao: '六爻问事', oracle: '占卜问签', dice: '星座骰子',
  book: '答案之书', dream: '梦境记录', 'bazi-study': '八字解读', bazi: '八字命盘',
  'match-bazi': '八字合盘', astro: '西洋星盘',
  mbti: '性格测验', 'match-astro': '西洋比较盘',
}

export function continuableDrafts(day = dailyTarotDay.value) {
  const kinds: AttemptKind[] = ['tarot', 'daily', 'liuyao', 'oracle', 'dice', 'book', 'dream', 'bazi-study', 'match-astro']
  const drafts = kinds.flatMap(kind => {
    const attempt = readingAttempts.state.value[kind]
    const to = kind === 'bazi-study' ? destination('charts', 'bazi', { resume: '1' })
      : kind === 'match-astro' ? destination('charts', 'match-astro', { resume: '1' })
      : destination('divination', kind, ['dice', 'book', 'dream'].includes(kind) ? { from: 'records', mode: 'drafts' } : {})
    const base = { kind, title: experienceNames[kind]!, to }
    if (attempt) {
      if (attempt.readingId || (kind === 'daily' && attempt.day !== day)) return []
      return [{ ...base, status: '待确认提交', time: attempt.createdAt || attempt.day || '', submitted: true }]
    }
    if (kind === 'bazi-study' || kind === 'daily' || kind === 'match-astro') return []
    if (kind === 'tarot') {
      const draft = tarotDraft.state.value
      if (draft?.localResultId) return []
      if (!draft?.started && !draft?.picks.length && !draft?.question.trim() && !draft?.choices?.some(Boolean) && !draft?.criterion) return []
      return [{ ...base, status: draft.picks.length ? '已选 ' + draft.picks.length + ' 张牌' : '未完成草稿', time: draft.updatedAt || '', submitted: false }]
    }
    if (kind === 'liuyao') {
      const draft = readLiuyaoDraft()
      if (draft.resultId || (!draft.rounds.length && !draft.question.trim())) return []
      return [{ ...base, status: draft.reviewing ? '正在核对六爻' : '已录入 ' + draft.rounds.length + '/6 爻', time: draft.updatedAt || draft.started || '', submitted: false }]
    }
    const draft = divinationDrafts.state.value[kind]
    return draft?.question.trim() || draft?.dream.trim() || (kind === 'oracle' && draft?.theme && draft.theme !== 'general')
      ? [{ ...base, status: '未完成草稿', time: draft.updatedAt || '', submitted: false }]
      : []
  })
  const quiz = personalityDraft.state.value
  const personality = quiz && !quiz.readingId ? [{
    kind: 'mbti', title: experienceNames.mbti!, to: destination('divination', 'mbti', { resume: '1' }),
    status: '已答 ' + Object.keys(quiz.answers).length + '/' + quiz.order.length + ' 题',
    time: quiz.updatedAt, submitted: false,
  }] : []
  return [...drafts, ...personality].sort((a, b) => Number(b.submitted) - Number(a.submitted) || b.time.localeCompare(a.time))
}
