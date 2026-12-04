import { accountStore } from '../../shared/api'

export const dreamMoods = ['平静', '好奇', '紧张', '欣喜', '困惑']
export const dreamThemes = ['日常', '关系', '工作学习', '反复出现', '其他']

export interface DreamObservation {
  mood: string
  topic?: string
  fragments?: string[]
  people?: string[]
}

export interface DreamContext {
  scenes: string
  people: string
  feelings: string
  include_original: boolean
  include_topic: boolean
}

type SavedDreamClues = Pick<DreamContext, 'scenes' | 'people' | 'feelings'>
export const dreamClues = accountStore<Record<string, SavedDreamClues>>('dream-clues', {})

export function forgetDreamClues(id: string) {
  if (!dreamClues.state.value[id]) return
  const entries = { ...dreamClues.state.value }
  delete entries[id]
  dreamClues.write(entries)
}
