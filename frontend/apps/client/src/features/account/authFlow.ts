import { destination, go, toast, type Query } from '../../shared/navigation'
import { makeId } from '../../shared/storage'
import { refreshConversations } from '../ai/remote'
import { refreshReports } from '../ai/reports'
import { refreshReadings } from '../divination/records'
import type { DreamContext } from '../divination/dream'
import { refreshPersonal } from './state'
import { refreshFavorites } from './favorites'
import { refreshCalendarEvents } from '../calendar/events'
import { profileReturnFields } from './profileFlow'
import { resultOrigin } from '../divination/resultSummary'
import { benefitContext } from '../commerce/benefitFlow'

export const minPasswordLength = 8
export const usernamePattern = /^[a-z][a-z0-9_]{2,23}$/i
export const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

type ResumeDraft = { kind: 'save-reading' } | { kind: 'note'; text: string }
  | { kind: 'journal'; title: string; text: string; date: string }
  | { kind: 'dream-review'; clues: DreamContext }
  | { kind: 'ai-first'; text: string }
  | { kind: 'feedback'; category: string; text: string; includePlatform: boolean }

let pendingDraft: { key: string; value: ResumeDraft } | undefined

export function holdLoginDraft(value: ResumeDraft) {
  const key = makeId()
  pendingDraft = { key, value }
  return key
}

export function takeLoginDraft(key?: string) {
  if (!pendingDraft || pendingDraft.key !== key) return
  const { value } = pendingDraft
  pendingDraft = undefined
  return value
}

function readingId(value?: string) {
  return value && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(value) ? value : undefined
}

export function guestReading(query: Query) {
  if (query.baziReturn === '1' || query.kind === 'event' || (query.nextView === 'share-preview' && query.report)) return
  if (query.next === 'ai' || query.nextView === 'journal-edit') return readingId(query.source)
  if (query.nextView === 'result' || query.nextView === 'share-preview') return readingId(query.id)
}

export function refreshAccountData() {
  return Promise.allSettled([refreshPersonal(), refreshReadings(), refreshConversations(), refreshReports(), refreshFavorites(), refreshCalendarEvents()])
}

const accountViews = new Set(['result', 'records', 'share-preview', 'journal-edit', 'profiles', 'profile-edit', 'public-edit', 'settings', 'shares', 'support'])
const aiViews = new Set(['new', 'preview', 'chat', 'history', 'custom', 'role-edit', 'reports', 'report', 'my-reports'])

export function finishAuth(query: Query, moved?: string | null, lostReading = false) {
  const { next, nextView, id, role, source, profile, report, date, resume, kind } = query
  if (nextView === 'profile-edit' && query.returnView) {
    return go(destination('account', 'profile-edit', { ...profileReturnFields(query), id }), 'replace')
  }
  if (query.baziReturn === '1' && nextView === 'profile-edit') {
    const { chapter, year, topic, scene, members } = query
    return go(destination('account', 'profile-edit', { baziReturn: '1', chapter, year, topic, scene, members, id }), 'replace')
  }
  const reading = guestReading(query)
  const handoffId = reading && reading === id ? (moved || (lostReading ? undefined : id)) : id
  const handoffSource = reading && reading === source ? (moved || (lostReading ? undefined : source)) : source
  if (lostReading) toast('这份游客记录未带入账号。')
  if (next === 'social') {
    const allowed = ['person', 'post', 'feed', 'profile-edit', 'publish', 'following', 'blocks', 'reports', 'moderation', 'matching', 'birthday', 'messages', 'chat']
    return go(destination('social', nextView && allowed.includes(nextView) ? nextView : undefined, { id, post: query.post, peer: readingId(query.peer) }), 'replace')
  }
  if (next === 'pair') {
    const view = nextView && ['invite', 'pair-result', 'pair-invites'].includes(nextView) ? nextView : 'pair-invites'
    return go(destination('social', view, { invite: readingId(query.invite), recipient: readingId(query.recipient) }), 'replace')
  }
  if (next === 'wishes') return go(destination('divination', 'wishes'), 'replace')
  if (next === 'commerce') {
    const view = nextView && ['member', 'wallet', 'referral'].includes(nextView) ? nextView : undefined
    return go(destination('commerce', view, benefitContext(query)), 'replace')
  }
  if (next === 'ai') {
    const view = nextView && aiViews.has(nextView) ? nextView : 'new'
    return go(destination('ai', view, {
      id: handoffId, role, source: handoffSource, profile, report,
      topic: view === 'preview' ? query.topic : undefined, resume: view === 'new' ? resume : undefined,
    }), 'replace')
  }
  const view = nextView && accountViews.has(nextView) ? nextView : undefined
  const fallback = lostReading && (view === 'result' || view === 'share-preview') ? 'records' : view
  return go(destination('account', fallback, { id: handoffId, source: handoffSource, date, resume, kind, report, from: view === 'result' ? resultOrigin(query.from) : undefined }), 'replace')
}
