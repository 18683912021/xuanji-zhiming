import { shallowRef, watch } from 'vue'
import { api, ApiError, identity, live } from '../../shared/api'
import { localStore } from '../../shared/storage'
import type { CalendarSource } from '../../features/calendar/astronomy'

export const wishThemes = ['爱情', '事业', '人际', '选择', '自我探索', '今日指引'] as const
export const wishStars = ['月亮', '金星', '木星', '织女星'] as const
export const wishColors = ['星雾紫', '玄夜金', '紫微光'] as const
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
  body: string
  theme: Theme
  star: Star
  color: Color
  timing: WishTiming
  slot_id: string | null
  visibility_preference: 'private' | 'review_later'
}
export interface Wish extends WishInput {
  id: string
  slot: WishSlot | null
  created_at: string
  updated_at: string
}
interface LegacyWish { id: string; body: string; star: Star; light: Color; own: boolean; date: string }
export const legacyWishes = localStore<LegacyWish[]>('wishes', [])
const offlineWishes = localStore<Wish[]>('wishes-private', [])
export const canSave = () => !live || Boolean(identity.value && !identity.value.is_guest)

export function getWishTimes(star: Star, timing: WishTiming) {
  const query = Object.entries({ star, ...timing }).map(([key, value]) => key + '=' + encodeURIComponent(value)).join('&')
  return api<WishSlot[]>('/me/wishes/reference-times?' + query)
}

const limit = 20
export async function listWishes(offset = 0, day = '') {
  const items = live
    ? await api<Wish[]>('/me/wishes?limit=' + limit + '&offset=' + offset + (day ? '&day=' + day : ''))
    : offlineWishes.state.value.filter(item => !day || item.timing.day === day).slice(offset, offset + limit)
  return { items, more: items.length === limit }
}

export async function saveWish(input: WishInput, id: string, editing: boolean, slot: WishSlot | null) {
  if (live) return api<Wish>('/me/wishes/' + id, { method: editing ? 'PUT' : 'POST', body: input })
  const old = offlineWishes.state.value.find(item => item.id === id)
  const now = new Date().toISOString()
  const item = { ...input, id, slot, created_at: old?.created_at || now, updated_at: now }
  if (!offlineWishes.write([item, ...offlineWishes.state.value.filter(value => value.id !== id)]))
    throw Error('Local wish save failed')
  return item
}

export async function deleteWish(id: string) {
  if (live) return api('/me/wishes/' + id, { method: 'DELETE' })
  if (!offlineWishes.write(offlineWishes.state.value.filter(item => item.id !== id)))
    throw Error('Local wish delete failed')
}

export const pendingWish = shallowRef<{ id: string; input: WishInput } | null>(null)
watch(() => identity.value?.id, () => { pendingWish.value = null }, { flush: 'sync' })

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
