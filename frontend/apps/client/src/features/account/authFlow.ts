import { computed, onUnmounted, ref, type Ref } from 'vue'
import { destination, go, toast, type Query } from '../../shared/navigation'
import { makeId } from '../../shared/storage'
import { refreshConversations } from '../ai/remote'
import { refreshReports } from '../ai/reports'
import { reportPreviewContext } from '../ai/reportThemes'
import { refreshReadings } from '../divination/records'
import type { DreamContext } from '../divination/dream'
import type { WishDraft } from '../../pages/divination/wishes'
import { defaultProfile, refreshBirthProfiles, refreshPersonal } from './state'
import { refreshFavorites } from './favorites'
import { refreshCalendarEvents } from '../calendar/events'
import { accountProfileOrigin, profileReturnFields, returnFromProfileEditor } from './profileFlow'
import { lightResultContext, resultOrigin } from '../divination/resultSummary'
import { benefitContext } from '../commerce/benefitFlow'
import { advancedRouteQuery, type AdvancedDraft } from '../charts/advancedAstro'
import { concernOrigin } from '../catalog/concerns'
import { apiMessage, identity, live } from '../../shared/api'

export const minPasswordLength = 8
export const usernamePattern = /^[a-z][a-z0-9_]{2,23}$/i
export const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export function useCodeCooldown(email: Readonly<Ref<string>>) {
  const now = ref(Date.now())
  const cooldowns = ref<Record<string, number>>({})
  const countdown = computed(() => Math.max(0, Math.ceil(((cooldowns.value[email.value] || 0) - now.value) / 1000)))
  let timer: ReturnType<typeof setInterval> | undefined
  let disposed = false

  function stopTimer() {
    clearInterval(timer)
    timer = undefined
  }
  function startCooldown(address: string, seconds: number) {
    if (disposed) return
    now.value = Date.now()
    cooldowns.value[address] = now.value + seconds * 1000
    timer ||= setInterval(() => {
      now.value = Date.now()
      if (Object.values(cooldowns.value).every(until => until <= now.value)) stopTimer()
    }, 500)
  }
  onUnmounted(() => {
    disposed = true
    stopTimer()
  })
  return { countdown, startCooldown }
}

type ResumeDraft = { kind: 'save-reading' } | { kind: 'note'; text: string }
  | { kind: 'journal'; title: string; text: string; date: string }
  | { kind: 'dream-review'; clues: DreamContext }
  | { kind: 'ai-first'; text: string }
  | { kind: 'feedback'; category: string; text: string; includePlatform: boolean }
  | { kind: 'private-wish'; wish: WishDraft }
  | { kind: 'advanced-astro'; draft: AdvancedDraft }

let pendingDraft: { key: string; value: ResumeDraft; owner?: string } | undefined

export function holdLoginDraft(value: ResumeDraft) {
  const key = makeId()
  pendingDraft = { key, value, owner: identity.value?.is_guest ? undefined : identity.value?.id }
  return key
}

export function takeLoginDraft(key?: string) {
  if (!pendingDraft || pendingDraft.key !== key) return
  const { value, owner } = pendingDraft
  pendingDraft = undefined
  if (!owner || owner === identity.value?.id) return value
}

function readingId(value?: string) {
  return value && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(value) ? value : undefined
}

export function guestReading(query: Query) {
  if (query.baziReturn === '1' || query.kind === 'event' || (query.nextView === 'share-preview' && query.report)) return
  if (query.next === 'ai' || query.nextView === 'journal-edit') return readingId(query.source)
  if (query.next === 'commerce') return readingId(benefitContext(query).originSource)
  if (query.nextView === 'result' || query.nextView === 'share-preview') return readingId(query.id)
}

let deferredRefresh = false

export function deferAccountRefresh() { deferredRefresh = true }

export function resumeAccountRefresh() {
  if (deferredRefresh) {
    deferredRefresh = false
    void refreshAccountData()
  }
}

export function refreshAccountData() {
  return Promise.allSettled([refreshPersonal(), refreshReadings(), refreshConversations(), refreshReports(), refreshFavorites(), refreshCalendarEvents()])
}

const accountViews = new Set(['result', 'records', 'share-preview', 'journal-edit', 'profiles', 'profile-edit', 'public-edit', 'settings', 'shares', 'support'])
const aiViews = new Set(['new', 'role', 'preview', 'chat', 'history', 'custom', 'role-edit', 'reports', 'report', 'my-reports'])

async function continueProfile(query: Query, id?: string) {
  if (query.useExisting === '1' && !id) {
    try { await refreshBirthProfiles() }
    catch (cause) { toast(apiMessage(cause)); return }
    if (defaultProfile.value) return returnFromProfileEditor(query, defaultProfile.value.id)
  }
  return go(destination('account', 'profile-edit', { ...profileReturnFields(query), id }), 'replace')
}

export function finishAuth(query: Query, moved?: string | null, lostReading = false) {
  const { next, nextView, role, resume } = query
  const report = readingId(query.report)
  const profile = live ? readingId(query.profile) : query.profile
  const source = live ? readingId(query.source) : query.source
  const id = !live || (next === 'ai' && nextView === 'preview' && reportPreviewContext({ reportTemplate: query.id })) ? query.id : readingId(query.id)
  const date = /^\d{4}-\d{2}-\d{2}$/.test(query.date || '') ? query.date : undefined
  const kind = query.kind === 'event' ? 'event' : undefined
  if (nextView === 'profile-edit' && query.returnView) {
    return continueProfile(query, id)
  }
  if (query.baziReturn === '1' && nextView === 'profile-edit') {
    const { chapter, year, topic, scene, members } = query
    return go(destination('account', 'profile-edit', { baziReturn: '1', chapter, year, topic, scene, members, id }), 'replace')
  }
  const reading = guestReading(query)
  const handoffId = reading && reading === id ? (moved || (lostReading ? undefined : id)) : id
  const handoffSource = reading && reading === source ? (moved || (lostReading ? undefined : source)) : source
  if (lostReading) toast('这份游客记录未带入账号。')
  if (next === 'charts' && nextView === 'advanced') {
    return go(destination('charts', 'advanced', advancedRouteQuery(query)), 'replace')
  }
  if (next === 'social') {
    const allowed = ['person', 'post', 'feed', 'profile-edit', 'publish', 'following', 'blocks', 'reports', 'moderation', 'matching', 'birthday', 'messages', 'chat']
    return go(destination('social', nextView && allowed.includes(nextView) ? nextView : undefined, {
      id, post: query.post, peer: readingId(query.peer), scope: query.scope, tab: query.tab, from: query.from, category: query.category, entryFrom: query.entryFrom,
      room: readingId(query.room), messageRef: readingId(query.messageRef), inboxKind: query.inboxKind,
      matchTab: query.matchTab, matchPeer: readingId(query.matchPeer),
    }), 'replace')
  }
  if (next === 'pair') {
    const view = nextView && ['invite', 'pair-result', 'pair-invites'].includes(nextView) ? nextView : 'pair-invites'
    return go(destination('social', view, { invite: readingId(query.invite), recipient: readingId(query.recipient),
      from: query.from, category: query.category, room: readingId(query.room), messageRef: readingId(query.messageRef),
      matchTab: query.matchTab, matchPeer: readingId(query.matchPeer), inboxKind: query.inboxKind, direction: query.direction,
    }), 'replace')
  }
  if (next === 'wishes') return go(destination('divination', 'wishes', { tab: query.tab, entry: readingId(query.entry), resume }), 'replace')
  if (next === 'home') return go(destination('home'), 'root')
  if (next === 'security') return go(destination('security', nextView === 'email' || nextView === 'wechat' ? nextView : 'credentials'), 'replace')
  if (next === 'commerce') {
    const view = nextView && ['member', 'wallet', 'referral'].includes(nextView) ? nextView : undefined
    const context = benefitContext(query)
    if (reading && reading === context.originSource) context.originSource = moved || (lostReading ? undefined : reading)
    return go(destination('commerce', view, context), 'replace')
  }
  if (next === 'ai') {
    const view = nextView && aiViews.has(nextView) ? nextView : 'new'
    const theme = view === 'new' ? concernOrigin(query) : undefined
    return go(destination('ai', view, {
      id: handoffId, role, source: handoffSource, profile, report,
      from: view === 'new' && handoffSource ? 'reading'
        : view === 'preview' && (query.from === 'report-catalog' || query.from === 'reading') ? query.from : theme?.from,
      topic: view === 'preview' ? query.topic : theme?.topic, category: view === 'preview' ? query.category : undefined,
      resume: view === 'new' ? resume : undefined,
    }), 'replace')
  }
  if (nextView === 'profile-edit') {
    return go(destination('account', 'profile-edit', { id, profileOrigin: accountProfileOrigin(query)?.view }), 'replace')
  }
  const view = nextView && accountViews.has(nextView) ? nextView : undefined
  const fallback = lostReading && (view === 'result' || view === 'share-preview') ? 'records' : view
  const quizOrigin = view === 'result' && query.from === 'mbti' ? { origin: query.origin, topic: query.topic } : {}
  return go(destination('account', fallback, {
    ...reportPreviewContext(query), ...quizOrigin, id: handoffId, source: handoffSource, date, resume, kind, report, ...lightResultContext(query),
    from: view === 'result' ? resultOrigin(query.from) : undefined,
  }), 'replace')
}
