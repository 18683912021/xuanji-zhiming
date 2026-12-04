import { shallowRef, watch } from 'vue'
import { accountStore, api, identity, live } from '../../shared/api'

export type InboxCategory = 'chat' | 'interaction' | 'invitation' | 'activity'
export interface ChatPeer { id: string; name: string; avatar?: string }
export interface ChatRoom {
  id: string; peer: ChatPeer; updated_at: string; read_through: number; received_through: number; tail: number
  unread: boolean; can_send: boolean; latest?: string | null
}
export interface ChatMessage {
  id: string; room_id: string; sequence: number; mine: boolean; kind: 'text' | 'card'; sent_at: string
  client_id?: string | null; text?: string | null; card?: { available: boolean; title?: string } | null
}
export interface InboxNotice {
  id: string; title: string; summary: string; target_kind: string; target_id: string; unread: boolean; created_at: string
  actor?: ChatPeer; following?: boolean; target_available?: boolean; preview?: string
}
export interface ShareChoice { id: string; title: string; summary: string; expires_at: string }
export type ChatDraft = { client_id: string; text?: string; share_id?: string }
export type InboxCursor = { at: string; id: string }
interface InboxStats { enabled: boolean; unread: Partial<Record<InboxCategory, number>> }

export const socialStats = shallowRef<InboxStats>()
export const chatOutbox = accountStore<Partial<Record<string, ChatDraft>>>('social-chat-outbox', {})
let inFlight: { owner: string; request: Promise<void> } | undefined
watch(() => identity.value?.id, () => { socialStats.value = undefined; inFlight = undefined }, { flush: 'sync' })

export function refreshSocialStats() {
  const owner = identity.value
  if (!live || !owner || owner.is_guest) return Promise.resolve()
  if (inFlight?.owner === owner.id) return inFlight.request
  const request = api<InboxStats>('/social/inbox').then(stats => {
    if (identity.value?.id === owner.id && inFlight?.request === request) socialStats.value = stats
  }).finally(() => { if (inFlight?.request === request) inFlight = undefined })
  inFlight = { owner: owner.id, request }
  return request
}

export async function notificationsEnabled(enabled: boolean) {
  const owner = identity.value?.id
  inFlight = undefined
  await api('/social/notification-settings', { method: 'PUT', body: { enabled } })
  if (identity.value?.id !== owner) return
  socialStats.value = { enabled, unread: socialStats.value?.unread || {} }
  inFlight = undefined
  await refreshSocialStats()
}

const prefix = '/social'
const roomPath = (id: string) => prefix + '/rooms/' + encodeURIComponent(id)
function cursorQuery(cursor?: InboxCursor) {
  return cursor ? '&before_at=' + encodeURIComponent(cursor.at) + '&before_id=' + encodeURIComponent(cursor.id) : ''
}
function anchorQuery(anchor?: string) {
  return anchor ? '&anchor=' + encodeURIComponent(anchor) : ''
}
export const listRooms = (unread = false, cursor?: InboxCursor, anchor?: string) =>
  api<{ items: ChatRoom[]; next?: InboxCursor | null }>(prefix + '/rooms?unread=' + unread + cursorQuery(cursor) + anchorQuery(anchor))
export const openRoom = (value: { username: string } | { peer_id: string; via?: 'matching' }) =>
  api<ChatRoom>(prefix + '/rooms', { method: 'POST', body: value })
export const roomDetails = (id: string) => api<ChatRoom>(roomPath(id))
export const readMessages = (id: string, options?: { before: number } | { after: number }) =>
  api<{ items: ChatMessage[]; more: boolean }>(roomPath(id) + '/messages' + (options
    ? ('before' in options ? '?before=' + options.before : '?after=' + options.after) : ''))
export const sendChatMessage = (id: string, draft: ChatDraft) =>
  api<ChatMessage>(roomPath(id) + '/messages', { method: 'POST', body: draft })
export const markRoomRead = (id: string, through: number) =>
  api<{ through: number }>(roomPath(id) + '/read', { method: 'PUT', body: { through } })
export type InteractionKind = 'follow' | 'post'
export const listNotices = (category: Exclude<InboxCategory,'chat'>, unread: boolean, cursor?: InboxCursor,
  interaction?: InteractionKind, anchor?: string) => api<{ items: InboxNotice[]; next?: InboxCursor | null }>(
  prefix + '/notices?category=' + category + '&unread=' + unread + cursorQuery(cursor) + anchorQuery(anchor)
  + (category === 'interaction' ? '&include_context=true' + (interaction ? '&interaction_kind=' + interaction : '') : ''))
export const markNoticeRead = (id: string) => api(prefix + '/notices/' + encodeURIComponent(id) + '/read', { method: 'PUT' })
export const listBlocks = () => api<ChatPeer[]>(prefix + '/blocks')
export const changeBlock = (peer: string, blocked: boolean) =>
  api(prefix + '/blocks/' + encodeURIComponent(peer), { method: blocked ? 'PUT' : 'DELETE' })
export const listShareCards = () => api<ShareChoice[]>(prefix + '/cards')
export const readShareCard = (room: string, message: string) =>
  api<Pick<ShareChoice,'title'|'summary'|'expires_at'>>(roomPath(room) + '/messages/' + encodeURIComponent(message) + '/card')
export const reportChat = (room: string, reason: string, message?: string) =>
  api<{ id: string; status: string }>(roomPath(room) + '/reports', { method: 'POST', body: { reason, message_id: message } })
