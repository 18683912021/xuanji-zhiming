import type { Reading } from '../divination/records'

interface RecordReturn {
  owner: string
  routeKind?: string
  routeMode?: string
  search: string
  kind: string
  day: string
  mode: string
  filtersOpen: boolean
  items: Reading[] | null
  offset: number | null
  listTop: number
  pageTop: number
}

let previous: RecordReturn | undefined

export function rememberRecordReturn(value: RecordReturn) {
  previous = value
}

export function takeRecordReturn(owner: string, routeKind?: string, routeMode?: string) {
  if (previous?.owner !== owner || previous.routeKind !== routeKind || previous.routeMode !== routeMode) return
  const value = previous
  previous = undefined
  return value
}
