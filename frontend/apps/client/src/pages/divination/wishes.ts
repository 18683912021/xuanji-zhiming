import { accountStore, api, ApiError, identity, live } from '../../shared/api'
import { localStore } from '../../shared/storage'
import type { CalendarSource } from '../../features/calendar/astronomy'

export const wishThemes = ['爱情', '事业', '人际', '选择', '自我探索', '今日指引'] as const
export const wishStars = ['月亮', '金星', '木星', '织女星'] as const
export const wishColors = ['星雾紫', '玄夜金', '紫微光'] as const
export const wishProgressChoices = [
  { value: 'not_started', label: '待开始' },
  { value: 'in_progress', label: '进行中' },
  { value: 'completed', label: '已完成' },
] as const
export type WishProgress = typeof wishProgressChoices[number]['value']
type Theme = typeof wishThemes[number]
type Star = typeof wishStars[number]
type Color = typeof wishColors[number]

export interface WishTiming { day: string; timezone: string; clock: string }
export interface WishSlot {
  id: string
  name: string
  kind: 'phase' | 'plan'
  utc: string
  local: string
  date: string
  source: Omit<CalendarSource, 'url'> & { url?: string }
}
export interface WishInput {
  review_on?: string | null
  body: string
  action: string
  theme: Theme
  star: Star
  color: Color
  timing: WishTiming
  slot_id: string | null
  visibility_preference: 'private' | 'review_later'
}
export const publicationLabels = { pending: '待审核', published: '已公开', withdrawn: '已撤回', removed: '审核未通过或已隐藏' }
export type PublicationStatus = keyof typeof publicationLabels
export interface WishPublication { id: string; excerpt: string; status: PublicationStatus }
export interface PublicWish { id: string; excerpt: string; created_at: string; blessing_count: number; blessed: boolean; owner: boolean }
export interface Wish extends WishInput {
  wall_excerpt?: string | null
  wall_publication?: WishPublication | null
  blessing_count?: number
  id: string
  slot: WishSlot | null
  created_at: string
  updated_at: string
  progress: WishProgress
}
export interface WishDraft { input: WishInput; slot?: WishSlot; legacyId?: string }
interface LegacyWish { id: string; body: string; star: Star; light: Color; own: boolean; date: string }
export const legacyWishes = localStore<LegacyWish[]>('wishes', [])
const offlineWishes = localStore<Wish[]>('wishes-private', [])
export const wishDraft = accountStore<WishDraft | null>('private-wish-draft', null)
export const wishWallDrafts = accountStore<Record<string, { text: string; submission?: { id: string; text: string } }>>('wish-wall-drafts', {})
const pending = accountStore<{ id: string; input: WishInput } | null>('pending-wish-save', null)
export const pendingWish = pending.state
export const writePendingWish = pending.write
export const canSave = () => !live || Boolean(identity.value && !identity.value.is_guest)

export function getWishTimes(star: Star, timing: WishTiming) {
  const query = Object.entries({ star, ...timing }).map(([key, value]) => key + '=' + encodeURIComponent(value)).join('&')
  return api<WishSlot[]>('/me/wishes/reference-times?' + query)
}

const limit = 20
function withDefaults(item: Wish): Wish {
  return { ...item, action: item.action ?? '', progress: item.progress ?? 'not_started' }
}

export async function listWishes(offset = 0, day = '') {
  const items = live
    ? await api<Wish[]>('/me/wishes?limit=' + limit + '&offset=' + offset + (day ? '&day=' + day : ''))
    : offlineWishes.state.value.filter(item => !day || item.timing.day === day).slice(offset, offset + limit)
  return { items: items.map(withDefaults), more: items.length === limit }
}

export const getOwnWish = (id: string) => api<Wish>('/me/wishes/' + encodeURIComponent(id))

export async function saveWish(input: WishInput, id: string, editing: boolean, slot: WishSlot | null) {
  if (live) return api<Wish>('/me/wishes/' + id, { method: editing ? 'PUT' : 'POST', body: input })
  const old = offlineWishes.state.value.find(item => item.id === id)
  const now = new Date().toISOString()
  const item: Wish = { ...input, id, slot, created_at: old?.created_at || now, updated_at: now, progress: old?.progress || 'not_started' }
  if (!offlineWishes.write([item, ...offlineWishes.state.value.filter(value => value.id !== id)]))
    throw Error('Local wish save failed')
  return item
}

export async function saveWishProgress(id: string, progress: WishProgress) {
  if (live) return api<Wish>('/me/wishes/' + id + '/progress', { method: 'PUT', body: { progress } })
  const previous = offlineWishes.state.value.find(item => item.id === id)
  if (!previous) throw new ApiError(404, 'wish_not_found', '愿望不存在或已删除。')
  const item = { ...withDefaults(previous), progress, updated_at: new Date().toISOString() }
  if (!offlineWishes.write([item, ...offlineWishes.state.value.filter(value => value.id !== id)]))
    throw new ApiError(0, 'wish_storage', '暂时无法保存进展，请重试。')
  return item
}

export async function deleteWish(id: string) {
  if (live) return api('/me/wishes/' + id, { method: 'DELETE' })
  if (!offlineWishes.write(offlineWishes.state.value.filter(item => item.id !== id)))
    throw Error('Local wish delete failed')
}

type Prayer = { day: string; joined_at: string | null }
const localPrayer = localStore<Prayer | null>('wish-prayer', null)
const prayerDay = () => new Date(Date.now() + 8 * 60 * 60 * 1000).toISOString().slice(0, 10)

export async function getPrayer(): Promise<Prayer> {
  if (live) return api<Prayer>('/me/wishes/prayer')
  const day = prayerDay()
  return localPrayer.state.value?.day === day ? localPrayer.state.value : { day, joined_at: null }
}

export async function joinPrayer(): Promise<Prayer> {
  if (live) return api<Prayer>('/me/wishes/prayer', { method: 'PUT' })
  const current = await getPrayer()
  if (current.joined_at) return current
  const value = { ...current, joined_at: new Date().toISOString() }
  if (!localPrayer.write(value)) throw new ApiError(0, 'wish_storage', '暂时无法保存点灯状态，请重试。')
  return value
}

const publicWall = '/wish-wall/entries'
export function publicWishes(cursor?: PublicWish, anchor?: string) {
  const query = cursor ? '?before_at=' + encodeURIComponent(cursor.created_at) + '&before_id=' + cursor.id
    : anchor ? '?anchor=' + encodeURIComponent(anchor) : ''
  return api<PublicWish[]>(publicWall + query)
}
export const getPublicWish = (id: string) => api<PublicWish>(publicWall + '/' + encodeURIComponent(id))
export const blessWish = (id: string) => api<PublicWish>(publicWall + '/' + encodeURIComponent(id) + '/blessing', { method: 'PUT' })
export const blockWisher = (id: string) => api(publicWall + '/' + encodeURIComponent(id) + '/block', { method: 'PUT' })
export function setWishPublication(id: string, submission?: { id: string; text: string }) {
  return api<Wish>('/me/wishes/' + id + '/wall', submission === undefined ? { method: 'DELETE' }
    : { method: 'PUT', body: { excerpt: submission.text, submission_id: submission.id, consent: true } })
}
