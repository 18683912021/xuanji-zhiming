import { accountStore, ApiError, identity, requestId } from '../../shared/api'
import { fetchReading, performReading } from './records'

export type AttemptKind = 'tarot' | 'daily' | 'oracle' | 'liuyao' | 'dice' | 'book' | 'dream' | 'bazi-study' | 'match-astro'
interface Attempt {
  key: string
  payload: object
  day?: string
  timezone?: string
  readingId?: string
  createdAt?: string
}

export const readingAttempts = accountStore<Partial<Record<AttemptKind, Attempt>>>('reading-attempts', {})

export function setAttempt(kind: AttemptKind, attempt: Attempt | undefined) {
  return readingAttempts.write({ ...readingAttempts.state.value, [kind]: attempt })
}

export function prepareAttempt(kind: AttemptKind, payload: object, options: Partial<Pick<Attempt, 'key' | 'day' | 'timezone'>> = {}) {
  const attempt = { payload, key: requestId(), ...options, createdAt: new Date().toISOString() }
  if (!setAttempt(kind, attempt)) throw new ApiError(0, 'reading_storage', '暂时无法保存体验进度，请重试。')
  return attempt
}

export async function submitAttempt(kind: AttemptKind, attempt: Attempt, account: string) {
  if (identity.value?.id !== account) throw new ApiError(409, 'reading_account_changed', '账号已切换，请回到当前账号的体验。')
  if (attempt.readingId) {
    const record = await fetchReading(attempt.readingId)
    if (!record) throw new ApiError(404, 'reading_not_found', '这份体验记录暂时无法读取。')
    return record
  }
  const item = await performReading(kind, attempt.payload, attempt.key, attempt.timezone, attempt.day, account)
  if (readingAttempts.state.value[kind]?.key === attempt.key) setAttempt(kind, { ...attempt, readingId: item.id })
  return item
}
