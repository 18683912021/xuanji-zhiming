import type { DreamContext } from '../divination/dream'
import { ApiError, api, identity, live, streamPost } from '../../shared/api'
import { shallowRef } from 'vue'
import { projectRole, type RoleSnapshot } from './privateRoles'
import { readings, fetchReading } from '../divination/records'
import { officialRoles, readingContext, sessions, type Citation, type Message, type Role, type Session } from './state'

interface ApiConversation {
  id: string
  role: string
  title: string
  reading_id: string | null
  report_id?: string | null
  dream_context?: DreamContext | null
  updated_at: string
  latest_message?: string | null
  archived?: boolean
  role_snapshot?: RoleSnapshot
}

interface ApiTurn {
  id: string
  client_message_id: string
  conversation_id?: string
  attempt_id: string
  question: string
  status: 'running' | 'stopped' | 'failed' | 'complete'
  reply: { text: string; citations: NonNullable<Message['citations']>; follow_up: string | null
    points?: Message['points']; needs_input?: boolean } | null
  error_code: string | null
  partial_text?: string
  last_seq?: number
  updated_at?: string
  task: 'general' | 'reading'
  reference_reading_id?: string | null
  reference_report_id?: string | null
}

const fallbackKinds: Record<string, string[]> = {
  astrologer: ['astro', 'match-astro', 'astro-transit', 'astro-daily', 'astro-period', 'guide'], tarot: ['tarot', 'daily'], diviner: ['liuyao', 'oracle', 'dice', 'book'],
  dream: ['dream'], report: ['astro', 'bazi', 'match-bazi', 'bazi-study', 'match-astro', 'astro-transit', 'advanced-astro', 'ziwei', 'mbti'],
}
interface RemoteRole {
  id: string
  name: string
  opening?: string
  scope: string
  reading_kinds: string[]
  reading_labels: string[]
  example?: string
  model_available: boolean
}
export const remoteRoles = shallowRef<Record<string, RemoteRole>>({})
export function roleKinds(role?: string) {
  return role ? remoteRoles.value[role]?.reading_kinds || fallbackKinds[role] || [] : []
}

export async function refreshAgentRoles() {
  if (!live) return
  const values = await api<RemoteRole[]>('/ai/roles')
  remoteRoles.value = Object.fromEntries(values.map(item => [item.id, item]))
}

export function cloudRole(role: string) {
  return live && Object.prototype.hasOwnProperty.call(fallbackKinds, role)
}

function fromApi(value: ApiConversation, messages: Message[] = []): Session {
  const snapshot = value.role_snapshot ? projectRole(value.role_snapshot) : undefined
  return {
    id: value.id, roleId: snapshot?.id || value.role, roleSnapshot: snapshot,
    roleName: snapshot?.name || officialRoles.find((role) => role.id === value.role)?.name || value.role,
    title: value.title, context: readingContext(value.reading_id || undefined),
    messages, updated: value.updated_at, latestMessage: value.latest_message || undefined, online: true, archived: value.archived,
    readingId: value.reading_id || undefined,
    reportId: value.report_id || undefined,
    dreamSourceRemoved: value.role === 'dream' && !!value.dream_context && !value.reading_id,
  }
}

function setSession(value: Session) {
  sessions.write([value, ...sessions.state.value.filter((item) => item.id !== value.id)])
  return value
}

function mapTurn(value: ApiTurn): Message {
  const citations = value.reply?.citations
  const context = citations?.filter(citation => !citation.report_id)
    .map(citation => readingContext(citation.reading_id || citation.id)).find(Boolean)
  return {
    id: value.client_message_id, question: value.question,
    status: value.status, attempt: value.attempt_id, serverId: value.id, errorCode: value.error_code, referenceId: value.reference_reading_id,
    referenceReportId: value.reference_report_id,
    answer: value.reply?.text, partial: value.partial_text, lastSeq: value.last_seq, citations, context, remote: true, task: value.task, updated: value.updated_at,
    points: value.reply?.points, followUp: value.reply?.follow_up, needsInput: value.reply?.needs_input,
  }
}

export async function refreshConversations() {
  await searchConversations(false, '', 0, 100)
}

export async function searchConversations(archived: boolean, search: string, offset: number, limit: number, before?: Session) {
  const user = identity.value
  if (!live || !user || user.is_guest) return
  const items = await api<ApiConversation[]>('/ai/conversations?archived=' + archived + '&search=' + encodeURIComponent(search) + '&offset=' + offset + '&limit=' + limit
    + (before ? '&before_id=' + before.id + '&before_at=' + encodeURIComponent(before.updated) : ''))
  if (identity.value?.id !== user.id) return
  const old = sessions.state.value
  sessions.write([
    ...items.map(item => {
      const known = old.find(value => value.id === item.id)
      return { ...fromApi(item, known?.messages), hasOlder: known?.hasOlder }
    }),
    ...old.filter(item => !items.some(value => value.id === item.id)),
  ])
  return items.map(item => item.id)
}

export async function hydrateConversation(id: string) {
  const user = identity.value
  if (!live || !user || user.is_guest || !/^[a-f0-9-]{36}$/i.test(id)) return
  const path = '/ai/conversations/' + id
  const [meta, turns] = await Promise.all([
    api<ApiConversation>(path),
    api<ApiTurn[]>(path + '/turns?limit=30'),
  ]).catch(cause => {
    if (identity.value?.id === user.id && cause instanceof ApiError && cause.code === 'conversation_not_found')
      sessions.write(sessions.state.value.filter(item => item.id !== id))
    throw cause
  })
  if (meta.reading_id && !readings.state.value.some((item) => item.id === meta.reading_id && !item.summaryOnly))
    await fetchReading(meta.reading_id).catch(() => undefined)
  if (identity.value?.id === user.id) {
    const previous = sessions.state.value.find(item => item.id === id)?.messages || []
    const byId = new Map(turns.map(item => [item.client_message_id, mapTurn(item)]))
    for (const message of previous) {
      if (!byId.has(message.id) && !message.remote) byId.set(message.id, message)
    }
    const session = { ...fromApi(meta, [...byId.values()]), hasOlder: turns.length === 30 }
    setSession(session)
    return session
  }
}

export async function olderRemoteTurns(conversation: string, before: string) {
  const rows = await api<ApiTurn[]>('/ai/conversations/' + conversation + '/turns?limit=30&before=' + before)
  return rows.map(mapTurn)
}

export async function getRemoteTurn(conversation: string, message: string) {
  return mapTurn(await api<ApiTurn>('/ai/conversations/' + conversation + '/turns/' + message))
}

export async function getTurnCitation(conversation: string, message: string, source: string) {
  return api<Citation>('/ai/conversations/' + conversation + '/turns/' + message + '/citation?source_id=' + encodeURIComponent(source))
}

export async function stopRemoteTurn(conversation: string, message: Message) {
  return mapTurn(await api<ApiTurn>('/ai/conversations/' + conversation + '/turns/' + message.id + '/stop', {
    method: 'PUT', body: { attempt_id: message.attempt },
  }))
}

export async function locateOfficialRoom(roleId: string) {
  return api<{ conversation_id: string | null; archived_id: string | null }>('/ai/roles/' + encodeURIComponent(roleId) + '/room')
}

export function acceptOfficialRoom(id: string, role: Role, reply: Message) {
  const existing = sessions.state.value.find(item => item.id === id)
  if (existing) return existing
  return setSession({ id, roleId: role.id, roleName: role.name, title: role.name, online: true, messages: [reply],
    updated: reply.updated || new Date().toISOString() })
}

export async function newRemoteSession(role: Role, readingId?: string, dreamContext?: DreamContext, key?: string, reportId?: string) {
  const owner = identity.value?.id
  const item = await api<ApiConversation>('/ai/conversations', {
    method: 'POST', key, body: {
      role: role.domain || role.id, private_role_id: role.privateRole ? role.id : undefined,
      private_role_version: role.privateRole ? role.version : undefined,
      reading_id: readingId, report_id: reportId, dream_context: dreamContext, title: readingContext(readingId)?.title,
    },
  })
  if (identity.value?.id !== owner) throw new ApiError(401, 'session_changed', '登录状态已变更，请重新打开会话。')
  return setSession(fromApi(item, sessions.state.value.find(existing => existing.id === item.id)?.messages))
}

export async function updateRemoteSession(item: Session, change: { reading_id?: string | null; title?: string; archived?: boolean }) {
  const owner = identity.value?.id
  const value = await api<ApiConversation>('/ai/conversations/' + item.id, { method: 'PUT', body: change })
  if (identity.value?.id !== owner) return
  const latest = sessions.state.value.find(session => session.id === item.id)
  return setSession({ ...fromApi(value, latest?.messages || item.messages), hasOlder: latest?.hasOlder ?? item.hasOlder })
}

export async function removeRemoteSession(id: string) {
  const owner = identity.value?.id
  await api('/ai/conversations/' + id, { method: 'DELETE' })
  if (identity.value?.id === owner) sessions.write(sessions.state.value.filter(item => item.id !== id))
}

interface WireDelta { id: string; client_message_id: string; attempt_id: string; seq: number; text: string }
export function sendRemoteTurn(
  session: Session | { officialRole: string }, message: Message, onState: (event: string, reply: Message, roomId?: string) => void,
  onDelta?: (text: string) => void, resume?: { attempt: string; seq: number },
) {
  const owner = identity.value?.id
  let attempt = resume?.attempt || '', seq = resume?.seq || 0, ended = false
  const waiting = new Map<number, string>()
  const path = 'officialRole' in session
    ? '/ai/roles/' + encodeURIComponent(session.officialRole) + '/room/turns'
    : '/ai/conversations/' + session.id + '/turns'
  return streamPost<ApiTurn | WireDelta>(path, {
    client_message_id: message.id, text: message.question, task: message.task || 'general',
    reference_reading_id: message.task === 'reading' && 'readingId' in session ? message.referenceId ?? session.readingId ?? null : undefined,
    reference_report_id: message.task === 'reading' && 'reportId' in session ? message.referenceReportId ?? session.reportId ?? null : undefined,
    retry: !resume && Boolean(message.remote), stream_version: 1, after_seq: resume?.seq, resume_attempt: resume?.attempt,
  }, (event, wire) => {
    if (ended || identity.value?.id !== owner || wire.client_message_id !== message.id
      || (attempt && wire.attempt_id !== attempt)) return
    if (event === 'delta' && 'seq' in wire) {
      if (!attempt || !Number.isInteger(wire.seq) || wire.seq <= seq || wire.seq > 3000 || typeof wire.text !== 'string') return
      waiting.set(wire.seq, wire.text)
      while (waiting.has(seq + 1)) {
        const text = waiting.get(++seq)!
        waiting.delete(seq)
        onDelta?.(text)
      }
    } else if ((event === 'status' || event === 'result') && 'status' in wire) {
      attempt = wire.attempt_id
      ended = event === 'result'
      onState(event, mapTurn(wire), wire.conversation_id)
    }
  })
}
