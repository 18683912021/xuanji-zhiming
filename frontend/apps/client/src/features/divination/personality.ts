import bundledCatalog from '../../../../../../backend/app/readings/personality_v1.json'
import { accountStore, api, identity } from '../../shared/api'

export interface PersonalityQuestion {
  id: string
  axis: string
  prompt: string
  options: readonly string[]
  weight: number
  reverse: boolean
}

export interface PersonalityAxis {
  id: string
  name: string
  symbol: string
  left: string
  right: string
  left_label: string
  right_label: string
}

export interface PersonalityCatalog {
  version: string
  near_margin: number
  axes: PersonalityAxis[]
  questions: PersonalityQuestion[]
  types: Record<string, { title: string; description: string; reflection: string }>
}

export type Choice = 0 | 1
export interface PersonalityInput {
  version: string
  order: string[]
  answers: Partial<Record<string, Choice>>
}

export interface PersonalityResult {
  version: string
  near_margin: number
  pattern: string
  axes: (PersonalityAxis & { left_score: number; right_score: number; total: number; preference: string; near_midline: boolean })[]
  review: (PersonalityQuestion & { answer: Choice; award: string })[]
  profileName?: string
  profileRelation?: string
  candidates: string[]
}

interface PersonalityDraft extends PersonalityInput {
  key: string
  step: number
  phase: 'questions' | 'review' | 'result'
  updatedAt: string
  profileId?: string
  readingId?: string
}

export const personalityCatalog: PersonalityCatalog = bundledCatalog
export const personalityDraft = accountStore<PersonalityDraft | null>('personality-draft', null)

export function previewPersonality(bank: PersonalityCatalog, input: PersonalityInput): PersonalityResult | undefined {
  const questions = new Map(bank.questions.map(item => [item.id, item]))
  if (bank.version !== input.version || questions.size !== input.order.length || new Set(input.order).size !== questions.size
    || Object.keys(input.answers).length !== questions.size) return
  const totals = new Map(bank.axes.map(axis => [axis.id, [0, 0] as [number, number]]))
  const review: PersonalityResult['review'] = []
  for (const id of input.order) {
    const question = questions.get(id)
    const answer = input.answers[id]
    if (!question || (answer !== 0 && answer !== 1)) return
    const axis = bank.axes.find(item => item.id === question.axis)!
    const side = (question.reverse ? 1 - answer : answer) as Choice
    totals.get(question.axis)![side] += question.weight
    review.push({ ...question, answer, award: side ? axis.right : axis.left })
  }
  const axes = bank.axes.map(axis => {
    const [left, right] = totals.get(axis.id)!
    return {
      ...axis, left_score: left, right_score: right, total: left + right,
      preference: left === right ? 'X' : left > right ? axis.left : axis.right,
      near_midline: Math.abs(left - right) <= bank.near_margin,
    }
  })
  const pattern = axes.map(axis => axis.preference).join('')
  const candidates = Object.keys(bank.types).filter(type => axes.every((axis, index) => axis.preference === 'X' || axis.preference === type[index]))
  return { version: bank.version, near_margin: bank.near_margin, pattern, axes, review, candidates }
}

export function fetchPersonalityCatalog(version?: string) {
  return api<PersonalityCatalog>('/personality/catalog' + (version ? '?version=' + encodeURIComponent(version) : ''))
}

export async function syncPersonality(id: string) {
  const owner = identity.value?.id
  const account = await api<NonNullable<typeof identity.value>>('/readings/' + encodeURIComponent(id) + '/personality-profile', { method: 'PUT' })
  if (owner === identity.value?.id) identity.value = account
}
