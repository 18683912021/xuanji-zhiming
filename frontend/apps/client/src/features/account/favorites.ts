import { computed } from 'vue'
import { accountStore, ApiError, api, apiMessage, identity, live, restoreIdentity } from '../../shared/api'
import { destination, toast, type Destination } from '../../shared/navigation'

type Category = 'reading' | 'catalog' | 'fortune' | 'calendar'
interface Target { category: Category; id?: string | null; date?: string | null; sign?: string | null; topic?: string | null; view?: string | null; entry?: string | null; period?: string | null; revision?: number | null; timezone?: string | null }
export interface Favorite { id: string; title: string; to: Destination; available?: boolean }
interface WireFavorite { target: Target; title: string; available: boolean }

const legacy = accountStore<Favorite[]>('favorites', [])
const synced = accountStore<Favorite[]>('synced-favorites', [])
let refreshing: { owner: string; task: Promise<void> } | undefined
const pending = new Set<string>()

function targetFor(to: Destination): Target | undefined {
  const { id, sign, date, period, revision, timezone } = to.query || {}
  if (to.section === 'divination' && (to.view === 'face' || to.view === 'palm') && to.query?.entry)
    return { category: 'catalog', view: to.view, entry: to.query.entry }
  if (to.section === 'account' && to.view === 'result' && id) return { category: 'reading', id }
  if (to.section === 'explore' && to.view === 'sign' && id) return { category: 'catalog', sign: id }
  if (to.section === 'explore' && to.view === 'topic' && id) return { category: 'catalog', topic: id }
  if (to.section !== 'today' || !date) return
  if (to.view === 'personal' && id) return { category: 'fortune', view: 'personal', date, id }
  if (to.view === 'fortune' && sign) return {
    category: 'fortune', view: 'fortune', date, sign, period: period === 'today' ? undefined : period,
    revision: revision ? Number(revision) : undefined, timezone: revision ? timezone : undefined,
  }
  if (to.view && ['calendar', 'star', 'perpetual', 'almanac', 'auspicious', 'terms'].includes(to.view))
    return { category: 'calendar', view: to.view, date }
}

function key(target: Target) {
  if (target.entry) return 'catalog:atlas:' + target.view + ':' + target.entry
  if (target.topic) return 'catalog:topic:' + target.topic
  return [target.category, target.view, target.date, target.id, target.sign, target.period, target.revision, target.timezone].filter(Boolean).join(':')
}

export function favoriteCategory(to: Destination): Category {
  return targetFor(to)?.category || (to.section === 'today' ? 'fortune' : 'reading')
}

const identifier = (item: Favorite) => {
  const target = targetFor(item.to)
  return target ? key(target) : item.id
}

const state = computed(() => {
  const merged = new Map(synced.state.value.map(item => [identifier(item), item]))
  for (const item of legacy.state.value) {
    const id = identifier(item)
    if (!merged.has(id)) merged.set(id, item)
  }
  return [...merged.values()]
})
export const favorites = { state }

export function isFavorited(to: Destination) {
  const target = targetFor(to)
  return !!target && state.value.some(item => identifier(item) === key(target))
}

function project(item: WireFavorite): Favorite {
  const { target, title, available } = item
  if (target.category === 'catalog' && target.entry && (target.view === 'face' || target.view === 'palm')) {
    return { id: key(target), title, available, to: destination('divination', target.view, { entry: target.entry, from: 'favorites' }) }
  }
  const to = target.category === 'reading' ? destination('account', 'result', { id: target.id || '' })
    : target.category === 'catalog'
      ? target.topic ? destination('explore', 'topic', { id: target.topic }) : destination('explore', 'sign', { id: target.sign || '' })
    : destination('today', target.view || undefined, {
      date: target.date || undefined, sign: target.sign || undefined, id: target.id || undefined, period: target.period || undefined,
      revision: target.revision?.toString(), timezone: target.timezone || undefined,
    })
  return { id: key(target), title, to, available }
}

async function pull(owner: string) {
  const items = await api<WireFavorite[]>('/me/favorites')
  if (identity.value?.id === owner) synced.write(items.map(project))
}

export async function refreshFavorites() {
  if (!live) return
  await restoreIdentity()
  const account = identity.value
  if (!account || account.is_guest) return
  if (refreshing?.owner === account.id) return refreshing.task
  const task = (async () => {
    for (const item of legacy.state.value) {
      if (identity.value?.id !== account.id) return
      const target = targetFor(item.to)
      if (!target || (target.id && !/^[a-f\d-]{36}$/i.test(target.id))) continue
      try {
        await api('/me/favorites', { method: 'PUT', body: { target, title: item.title, migrate: true } })
        if (identity.value?.id === account.id)
          legacy.write(legacy.state.value.filter(value => identifier(value) !== identifier(item)))
      } catch (cause) {
        if (!(cause instanceof ApiError && (cause.status === 404 || cause.status === 422))) throw cause
        if (identity.value?.id === account.id && cause.status === 404)
          legacy.write(legacy.state.value.map(value => identifier(value) === identifier(item) ? { ...value, available: false } : value))
      }
    }
    if (identity.value?.id === account.id) await pull(account.id)
  })()
  refreshing = { owner: account.id, task }
  try { await task }
  finally { if (refreshing?.task === task) refreshing = undefined }
}

export async function toggleFavorite(value: Favorite) {
  const id = identifier(value)
  const target = targetFor(value.to)
  const existing = state.value.find(item => identifier(item) === id)
  const account = identity.value
  if (!live || !account || account.is_guest || !target || (target.id && !/^[a-f\d-]{36}$/i.test(target.id))) {
    legacy.write(existing ? legacy.state.value.filter(item => identifier(item) !== id) : [value, ...legacy.state.value])
    return
  }
  const request = account.id + ':' + id
  if (pending.has(request)) return
  pending.add(request)
  try {
    if (refreshing?.owner === account.id) await refreshing.task.catch(() => undefined)
    if (identity.value?.id !== account.id) return
    await api('/me/favorites', { method: 'PUT', body: { target, title: value.title, active: !existing } })
    if (identity.value?.id !== account.id) return
    legacy.write(legacy.state.value.filter(item => identifier(item) !== id))
    synced.write(existing ? synced.state.value.filter(item => identifier(item) !== id) : [value, ...synced.state.value])
  } catch (cause) {
    toast(apiMessage(cause))
  } finally {
    pending.delete(request)
  }
}
