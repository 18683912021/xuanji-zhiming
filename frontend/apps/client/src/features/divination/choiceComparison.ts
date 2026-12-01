import { computed } from 'vue'
import { accountStore, identity } from '../../shared/api'
import { localStore } from '../../shared/storage'

export interface ChoiceComparison {
  first: string
  second: string
  criterion: string
}

export const defaultComparison: ChoiceComparison = { first: '选项 A', second: '选项 B', criterion: '一周内的时间投入' }
const emptyComparison: ChoiceComparison = { first: '', second: '', criterion: '' }
const visitor = localStore('choice-comparison-visitor', emptyComparison)
const member = accountStore('choice-comparison', emptyComparison)
const drafts = computed(() => identity.value && !identity.value.is_guest ? member : visitor)

export const comparisonDraft = {
  state: computed(() => drafts.value.state.value),
  write: (value: ChoiceComparison) => drafts.value.write(value),
}

export function normalizeComparison(value: ChoiceComparison): ChoiceComparison {
  const first = value.first.replace(/\s+/g, ' ').trim().slice(0, 24) || defaultComparison.first
  const second = value.second.replace(/\s+/g, ' ').trim().slice(0, 24) || defaultComparison.second
  const criterion = value.criterion.replace(/\s+/g, ' ').trim().slice(0, 36) || defaultComparison.criterion
  return { first, second, criterion }
}

export function comparisonQuestion(value: ChoiceComparison, question = '') {
  const { first, second, criterion } = normalizeComparison(value)
  return [question.trim(), `选项 A：${first}\n选项 B：${second}\n共同标准：${criterion}`].filter(Boolean).join('\n\n')
}

export function readComparison(question = ''): ChoiceComparison | undefined {
  const match = /(?:^|\n)选项 A：([^\r\n]+)\r?\n选项 B：([^\r\n]+)\r?\n共同标准：([^\r\n]+)$/.exec(question.trim())
  if (match) return { first: match[1]!, second: match[2]!, criterion: match[3]! }
}
