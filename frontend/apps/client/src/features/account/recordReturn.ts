import { identity } from '../../shared/api'
import { watch } from 'vue'

interface RecordReturn {
  owner: string
  routeKind?: string
  routeMode?: string
  search: string
  kind: string
  day: string
  mode: 'recent' | 'saved' | 'drafts'
  filtersOpen: boolean
  itemIds: string[] | null
  offset: number | null
  listTop: number
  pageTop: number
}

let previous: RecordReturn | undefined
watch(() => identity.value?.id, () => { previous = undefined }, { flush: 'sync' })

export function rememberRecordReturn(value: RecordReturn) {
  previous = value
}

export function takeRecordReturn(owner: string, routeKind?: string, routeMode?: string) {
  if (previous?.owner !== owner || previous.routeKind !== routeKind || previous.routeMode !== routeMode) return
  const value = previous
  previous = undefined
  return value
}
