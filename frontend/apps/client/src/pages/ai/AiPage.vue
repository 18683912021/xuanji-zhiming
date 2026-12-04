<script setup lang="ts">
import { readingSource } from '../../shared/readingText'
import SelectField from '../../components/SelectField.vue'
import { useAnswerDraft } from '../../features/ai/answerDraft'
import ChatReportPicker from '../../features/ai/ChatReportPicker.vue'
import { useReducedMotion } from '../../shared/reducedMotion'
import { restorePageViewport, useListViewport } from '../../shared/listViewport'
import { refreshBenefits } from '../../features/commerce/benefits'
import { benefitDestination } from '../../features/commerce/benefitFlow'
import { computed, getCurrentInstance, nextTick, onBeforeMount, onMounted, onUnmounted, ref, toRef, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import SceneImage from '../../components/SceneImage.vue'
import ArtworkThumbnail from '../../components/ArtworkThumbnail.vue'
import AppShell from '../../components/AppShell.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SectionHeading from '../../components/SectionHeading.vue'
import { holdLoginDraft, takeLoginDraft } from '../../features/account/authFlow'
import { account } from '../../features/account/state'
import { ApiError, accountStore, api, apiMessage, identity, live, requestId, restoreIdentity, type StreamHandle } from '../../shared/api'
import { acceptOfficialRoom, cloudRole, locateOfficialRoom, newRemoteSession, roleKinds, getRemoteTurn, getTurnCitation, hydrateConversation, olderRemoteTurns, refreshAgentRoles, remoteRoles, removeRemoteSession, searchConversations, sendRemoteTurn, stopRemoteTurn, updateRemoteSession } from '../../features/ai/remote'
import { fetchReading, loadReadingSummaries, type Reading } from '../../features/divination/records'
import ReportCenter from './ReportCenter.vue'
import {
  credits,
  firstConversation,
  officialRoles,
  mockReply,
  newSession,
  questionUsesReading,
  readingContext,
  roleForReading,
  remaining,
  roles,
  sessions,
  updateSession,
  type Citation,
  type Message,
  type Role,
  type Session,
} from '../../features/ai/state'
import { confirmAction, destination, go, toast, type Query } from '../../shared/navigation'
import { beijingStamp } from '../../shared/beijingTime'
import { makeId } from '../../shared/storage'
import { rolePortrait, silkTexture } from '../../shared/artwork'
import { concernQuestion, concernReturn, findConcern } from '../../features/catalog/concerns'
import { roleProgress } from '../../features/ai/progress'

const titles: Record<string, string> = {
  index: 'AI 对话',
  role: '角色详情',
  history: '历史对话',
  new: '新建对话',
  chat: '解读对话',
  custom: '自定义角色',
  'role-edit': '编辑私有角色',
  reports: '深度报告',
  preview: '报告预览',
  report: '报告详情',
  'my-reports': '我的报告',
}
const props = withDefaults(defineProps<{ query?: Query; entering?: boolean; readScroll?: () => number }>(), { query: () => ({}), entering: true })
const query = toRef(props, 'query')
const requestedView = computed(() => {
  const route = query.value.view
  if (route === 'reports') {
    if (query.value.id || query.value.reportTemplate) return 'preview'
    if (!query.value.source && !query.value.topic && !query.value.category && query.value.catalog !== '1') return 'my-reports'
  }
  return route && Object.prototype.hasOwnProperty.call(titles, route) ? route : 'index'
})
const reportQuery = computed(() => query.value.reportTemplate && !query.value.id
  ? { ...query.value, id: query.value.reportTemplate } : query.value)
const roomId = ref('')
const archivedRoomId = ref('')
const view = computed(() => requestedView.value === 'new' && roomId.value ? 'chat' : requestedView.value)
const chatId = computed(() => requestedView.value === 'chat' ? query.value.id : roomId.value)
const sourceConcern = computed(() => concernReturn(query.value))
const themedComposer = computed(() => requestedView.value === 'new' && !!sourceConcern.value)
const previewCatalog = computed(() => requestedView.value === 'preview' && query.value.from === 'report-catalog'
  ? destination('ai', 'reports', { catalog: '1', topic: query.value.topic, category: query.value.category, source: query.value.source })
  : undefined)
const roleId = ref('astrologer')
const linkedReading = ref<Reading>()
const sourceRemoved = ref(false)
const readingIssue = ref('')
const sourceTarget = computed(() => {
  if (query.value.sourceReport) return destination('ai', 'report', { id: query.value.sourceReport })
  return query.value.source ? destination('account', 'result', { id: query.value.source }) : undefined
})
const pendingContext = computed(() => sourceRemoved.value ? undefined : readingContext(linkedReading.value?.id))
const requestedContext = computed(() => !!query.value.source && !sourceRemoved.value)
const pendingRoleCompatible = computed(() => !linkedReading.value || !requestedContext.value || roleKinds(roleId.value).includes(linkedReading.value.kind))
function removePendingContext() { sourceRemoved.value = true; readingIssue.value = '' }
async function readSource() {
  if (!requestedContext.value) return
  const owner = identity.value?.id
  readingIssue.value = ''
  try {
    const item = await fetchReading(query.value.source!)
    if (owner !== identity.value?.id || sourceRemoved.value) return
    linkedReading.value = item
    if (!item) readingIssue.value = '这份记录暂不可读取。可以移除引用后新开会话。'
    else if (!query.value.role) roleId.value = roleForReading(item.kind)
  } catch (cause) { if (owner === identity.value?.id && !sourceRemoved.value) readingIssue.value = apiMessage(cause) }
}
const { listViewport, rememberViewport } = useListViewport()
const historyFilters = accountStore('ai-history-filters', { search: '', archived: false })
const search = ref(historyFilters.state.value.search)
const historyMenu = ref<Session>()
const input = ref('')
const chatDrafts = accountStore<Record<string, string>>('chat-drafts', {})
const promptPage = ref(0)
const creating = ref(false)
const roleOptions = computed(() => officialRoles.map(item => ({
  value: item.id, label: item.name,
  description: [remoteRoles.value[item.id]?.scope || item.specialty,
    remoteRoles.value[item.id]?.model_available === false ? '模型暂不可用' : ''].filter(Boolean).join(' · '),
})))
const referenceChoices = ref<Reading[]>([])
const referenceLoading = ref(false)
const referenceError = ref('')
const detachingReference = ref(false)
function selectRole(id: string) {
  if (view.value === 'chat') void go(destination('ai', 'new', { role: id, from: themedComposer.value ? 'concern' : undefined,
    topic: themedComposer.value ? query.value.topic : undefined }))
  else roleId.value = id
}
async function openReferences() {
  const current = session.value
  if (!current) return
  referenceChoices.value = []
  referenceError.value = ''
  referenceLoading.value = true
  try {
    const found = await loadReadingSummaries({ limit: 100 })
    if (session.value?.id === current.id) {
      const allowed = roleKinds(current.roleSnapshot?.domain || current.roleId).filter(kind => kind !== 'dream')
      referenceChoices.value = found.items.filter(item => item.id !== current.readingId && allowed.includes(item.kind))
    }
  } catch (cause) { if (session.value?.id === current.id) referenceError.value = apiMessage(cause) }
  finally { referenceLoading.value = false }
}
async function detachReference() {
  const current = session.value
  if (!(current?.readingId || current?.reportId) || chatBusy.value || detachingReference.value) return
  detachingReference.value = true
  status.value = ''
  try {
    await updateRemoteSession(current, { reading_id: null })
    if (session.value?.id === current.id) status.value = '已移除引用。已发送消息保留当时的资料。'
  } catch (cause) { if (session.value?.id === current.id) error.value = apiMessage(cause) }
  finally { detachingReference.value = false }
}
function attachedTarget(context: NonNullable<Session['context']>) {
  return session.value?.online && context.kind === 'reading'
    ? destination('account', 'result', { id: context.id, from: 'ai-chat', chat: session.value.id })
    : context.to
}
const rename = ref('')
const renaming = ref(false)
const pending = ref(false)
const loadingHistory = ref(false)
const error = ref('')
const status = ref('')
const localCredit = computed(() => remaining.value.ai)
const role = computed(() => officialRoles.find((item) => item.id === (query.value.id || roleId.value)))
const roleParticipation = ref<Partial<Record<string, number>>>({})
const cachedSession = computed(() => sessions.state.value.find((item) => item.id === chatId.value))
const verifiedChat = ref<{ id: string; owner: string }>()
const earlierQuestion = ref<Message>()
const chatOffline = ref(false)
const session = computed(() => {
  const item = cachedSession.value
  if (!item?.online || (verifiedChat.value?.id === item.id && verifiedChat.value.owner === identity.value?.id)) return item
})
const displayedMessages = computed(() => {
  const messages = session.value?.messages || []
  const earlier = earlierQuestion.value
  return earlier && !messages.some(item => item.id === earlier.id) ? [earlier, ...messages] : messages
})
const allowanceTarget = computed(() => {
  const current = session.value
  return benefitDestination('chat', current?.id, undefined, {
    message: activeTurn.value?.id || query.value.message || current?.messages.at(-1)?.id,
  })
})
const draftKey = computed(() => themedComposer.value ? '' : session.value?.id || (requestedView.value === 'new'
  ? 'role:' + roleId.value + (query.value.source ? ':source:' + query.value.source : '') : ''))
function readDraft() {
  const key = draftKey.value
  input.value = themedComposer.value ? concernQuestion(query.value.topic) || '' : key ? chatDrafts.state.value[key] || '' : ''
}
watch(draftKey, readDraft)
watch(input, value => {
  const id = draftKey.value
  if (!id || (chatDrafts.state.value[id] || '') === value) return
  const next = { ...chatDrafts.state.value }
  if (value.trim()) next[id] = value
  else delete next[id]
  chatDrafts.write(next)
})
const visibleCitation = ref<Citation>()
const citationMessage = ref('')
const activation = ref(0)
const citationError = ref('')
const citationLoading = ref(false)
const citationAuthorized = ref(false)
let citationRequest = 0
const selectedDomain = computed(() => roleId.value)
const selectedRole = computed(() => remoteRoles.value[selectedDomain.value])
const rosterUnavailable = computed(() => Object.keys(remoteRoles.value).length > 0
  && Object.values(remoteRoles.value).every(item => !item.model_available))
const chatRole = computed(() => remoteRoles.value[session.value?.roleSnapshot?.domain || session.value?.roleId || ''])
const citationTarget = computed(() => {
  const ids = visibleCitation.value
  if (ids?.report_id) return destination('ai', 'report', { id: ids.report_id })
  const id = ids?.reading_id || (ids?.id.match(/^[0-9a-f-]{36}$/i) ? ids.id : undefined)
  return id ? destination('account', 'result', { id, fact: ids?.pointer || undefined,
    from: 'ai-chat', chat: chatId.value, message: citationMessage.value || undefined }) : undefined
})
function unlinkedCitations(message: Message) {
  const used = new Set(message.points?.flatMap(point => point.source_ids))
  return message.citations?.filter(cite => !used.has(cite.id)) || []
}
const chatOptionsOpen = ref(false)
const isMember = computed(() => !!identity.value && !identity.value.is_guest)
const activeTurn = computed(() => session.value?.messages.find(item => item.status === 'running' || item.status === 'sending'))
const stopping = ref(false)
const chatBusy = computed(() => pending.value || stopping.value || detachingReference.value || !!activeTurn.value)
const canStopReply = computed(() => !!activeTurn.value?.attempt || (!!session.value && !session.value.online && pending.value))

function submitComposer() {
  if (canStopReply.value) void stopRun()
  else begin(input.value)
}
const archive = ref(historyFilters.state.value.archived)
const historyIds = ref<string[]>()
const moreHistory = ref(false)
const historyLoading = ref(false)
let historyRequest = 0
let historyDelay: ReturnType<typeof setTimeout> | undefined
const historyPageSize = 30
let active = true
let recoveryTimer: ReturnType<typeof setTimeout> | undefined
let recoveryGeneration = 0
let loadGeneration = 0

const reduced = useReducedMotion()
const draft = useAnswerDraft(() => reduced.value)
const { id: draftId, visible: draftText, announcement } = draft
const followLatest = ref(!query.value.message)
const newReply = ref(false)
const loadingOlder = ref(false)
const scrollTarget = ref('')
const transcriptTop = ref<number>()
let previousScroll = 0
let transcriptBeforeHide: number | undefined
let historyPageTop: number | undefined
let rosterPageTop: number | undefined
let questionAlignment = 0
let anchoringQuestion = Boolean(query.value.message)
// #ifdef MP-WEIXIN
const nativePage = getCurrentInstance()?.proxy

function measureQuestionOffset(message: string) {
  return new Promise<number | undefined>(resolve => {
    if (!nativePage) { resolve(undefined); return }
    const query = uni.createSelectorQuery().in(nativePage)
    const transcript = '#chat-transcript'
    query.select(transcript).boundingClientRect()
    query.select('#turn-' + message).boundingClientRect()
    query.select(transcript).scrollOffset(() => undefined)
    query.exec(([viewport, turn, offset]) => {
      if (!viewport?.height || typeof turn?.top !== 'number' || typeof offset?.scrollTop !== 'number') {
        resolve(undefined)
        return
      }
      resolve(Math.max(0, Math.round(turn.top - viewport.top + offset.scrollTop)))
    })
  })
}
// #endif

async function alignQuestion(message: string) {
  const stamp = ++questionAlignment
  const current = session.value?.id
  const valid = () => active && stamp === questionAlignment && current === session.value?.id
  anchoringQuestion = true
  followLatest.value = false
  scrollTarget.value = ''
  transcriptTop.value = undefined
  await nextTick()
  if (!valid()) return
  // #ifdef MP-WEIXIN
  // Vue may flush before WeChat lays out the new message list. Query the
  // native scroll-view, so its saved offset cannot override the message anchor.
  for (let retry = 0; retry < 3 && valid(); retry++) {
    const offset = await measureQuestionOffset(message)
    if (!valid()) return
    if (offset !== undefined) {
      transcriptTop.value = offset
      anchoringQuestion = false
      return
    }
    await new Promise(resolve => setTimeout(resolve, 40))
  }
  // #endif
  if (!valid()) return
  scrollTarget.value = 'turn-' + message
  anchoringQuestion = false
}

function jumpToLatest() {
  questionAlignment++
  anchoringQuestion = false
  transcriptTop.value = undefined
  followLatest.value = true
  newReply.value = false
  scrollTarget.value = scrollTarget.value === 'chat-end-a' ? 'chat-end-b' : 'chat-end-a'
}
function reachedLatest() {
  if (anchoringQuestion) return
  followLatest.value = true
  newReply.value = false
}
function onMessagesScroll(event: { detail: { scrollTop: number } }) {
  const top = event.detail.scrollTop
  if (top < previousScroll - 2) followLatest.value = false
  previousScroll = top
}
async function loadOlder() {
  const current = session.value
  const first = current?.messages[0]
  const owner = identity.value?.id
  if (!current || !first?.serverId || loadingOlder.value) return
  loadingOlder.value = true
  try {
    const older = await olderRemoteTurns(current.id, first.serverId)
    const latest = session.value
    if (identity.value?.id !== owner || latest?.id !== current.id) return
    followLatest.value = false
    const merged = new Map([...older, ...latest.messages].map(item => [item.id, item]))
    updateSession(current.id, { messages: [...merged.values()], hasOlder: older.length === 30, updated: latest.updated })
    scrollTarget.value = ''
    await nextTick()
    scrollTarget.value = 'turn-' + first.id
  } catch (cause) { if (identity.value?.id === owner && session.value?.id === current.id) error.value = apiMessage(cause) }
  finally { loadingOlder.value = false }
}
watch(() => session.value?.messages.at(-1), async () => {
  await nextTick()
  if (followLatest.value) jumpToLatest()
}, { flush: 'post' })
let scrollFollowTimer: ReturnType<typeof setTimeout> | undefined
watch(draftText, text => {
  if (!text || !active) return
  if (!followLatest.value) {
    newReply.value = true
    return
  }
  if (scrollFollowTimer !== undefined) return
  scrollFollowTimer = setTimeout(() => {
    scrollFollowTimer = undefined
    if (active && followLatest.value) jumpToLatest()
  }, 85)
})
onUnmounted(() => clearTimeout(scrollFollowTimer))
onMounted(() => { if (view.value === 'chat' && !query.value.message) jumpToLatest() })
const resultHistory = computed(() => Boolean(session.value?.roleSnapshot ||
  session.value?.roleId === 'dream' && (session.value.readingId || session.value.dreamSourceRemoved ||
    session.value.messages.some(item => item.task === 'reading'))))
function canRetry(message: Message) {
  if (message.task === 'reading' && (message.referenceReportId || session.value?.reportId)) {
    return message.referenceReportId === session.value?.reportId
  }
  return message.task !== 'reading' || ((message.referenceId ?? message.context?.id) || '') === (session.value?.readingId || '')
}
const sessionRoleAvailable = computed(() => roles.value.some(item => item.id === session.value?.roleId))
const sessionRole = computed(() => session.value?.roleSnapshot || roles.value.find((item) => item.id === session.value?.roleId))
function lastActivity(item: Session) {
  const last = item.messages.filter(message => message.remote || !item.online).at(-1)
  return item.latestMessage || last?.answer || last?.question || ''
}
const history = computed(() =>
  [...sessions.state.value]
    .sort((a, b) => b.updated.localeCompare(a.updated) || b.id.localeCompare(a.id))
    .filter(item => Boolean(item.archived) === archive.value
      && (item.online && historyIds.value ? historyIds.value.includes(item.id)
        : (item.title + ' ' + item.roleName + ' ' + lastActivity(item)).toLowerCase().includes(search.value.trim().toLowerCase()))),
)
const promptRole = computed(() => view.value === 'chat' ? sessionRole.value : officialRoles.find(item => item.id === roleId.value))
const firstOpening = computed(() => (promptRole.value?.privateRole ? promptRole.value.opening
  : selectedRole.value?.opening || promptRole.value?.opening))
const examplePrompts = computed(() => {
  const current = promptRole.value
  if (!current) return []
  const primary = current.privateRole ? current.questions : [
    ...current.questions, (view.value === 'chat' ? chatRole.value : selectedRole.value)?.example,
  ].filter((item): item is string => Boolean(item))
  const alternatives = current.privateRole ? [] : [
    '刚接触' + current.specialty.split('、')[0] + '，可以从哪里开始？',
    '如果现有资料有限，你会先请我补充哪一项？',
  ]
  const examples = [...new Set([...primary, ...alternatives])]
  const size = 2
  const step = promptPage.value % Math.ceil(examples.length / size)
  return examples.slice(step * size, step * size + size)
})
watch(() => promptRole.value?.id, () => { promptPage.value = 0 })
watch(roleId, (_value, old) => {
  if (!old || requestedView.value !== 'new' || loadingHistory.value || creating.value) return
  roomId.value = ''; archivedRoomId.value = ''
  if (!themedComposer.value) readDraft()
  void loadOnlineData()
})
const hasMoreExamples = computed(() => !promptRole.value?.privateRole || (promptRole.value?.questions.length || 0) > 2)
const canStartChat = computed(() => !!input.value.trim() && !creating.value && !loadingHistory.value
  && (!!promptRole.value || (!isMember.value && live)) && !(isMember.value && selectedRole.value?.model_available === false)
  && (!requestedContext.value || !isMember.value || (!!pendingContext.value && pendingRoleCompatible.value)))
function portrait(item: Role) {
  return rolePortrait(item.portrait || item.id)
}
function sendSuggestion(question: string) {
  input.value = question
  void openNew()
}

let onlineRun: StreamHandle | undefined
let timer: ReturnType<typeof setTimeout> | undefined
let run: { sessionId: string; message: Message; history: Message[]; role?: Role } | undefined

onBeforeMount(() => {
  roleId.value = officialRoles.some(item => item.id === query.value.role) ? query.value.role! : 'astrologer'
  readDraft()
  if (view.value === 'new') {
    const draft = takeLoginDraft(query.value.resume)
    if (draft?.kind === 'ai-first') input.value = draft.text
  }
  if (view.value === 'new') {
    const { source, profile, report, chapter } = query.value
    const target = source ? undefined : report ? destination('ai', 'report', { id: report, chapter })
      : profile ? destination('account', 'profile', { id: profile }) : undefined
    if (target) { void go(target, 'replace'); return }
  }
  void loadOnlineData()
})
defineExpose({ detachChat, resumeChat })
onUnmounted(() => {
  detachChat()
  loadGeneration++
  historyRequest++
  citationRequest++
  clearTimeout(historyDelay)
})

watch(() => identity.value?.id, (owner, previous) => {
  if (!previous || previous === owner) return
  verifiedChat.value = undefined
  roomId.value = ''; archivedRoomId.value = ''
  linkedReading.value = undefined
  sourceRemoved.value = false
  readDraft()
  creating.value = false
  chatOffline.value = false
  citationRequest++
  visibleCitation.value = undefined
  closeStream()
  stopping.value = false
  anchoringQuestion = Boolean(query.value.message)
  followLatest.value = !anchoringQuestion
  newReply.value = false
  error.value = ''
  status.value = ''
  historyRequest++
  historyIds.value = undefined
  moreHistory.value = false
  historyMenu.value = undefined
  search.value = historyFilters.state.value.search
  archive.value = historyFilters.state.value.archived
  if (active) void loadOnlineData()
})

async function loadChat(id: string, generation: number) {
  const owner = identity.value?.id
  const message = query.value.message
  if (message) {
    anchoringQuestion = true
    followLatest.value = false
  }
  earlierQuestion.value = undefined
  chatOffline.value = false
  const loaded = await hydrateConversation(id).catch(cause => {
    const transportFailure = !(cause instanceof ApiError) || cause.status === 0 || cause.status >= 500
    if (transportFailure && owner && identity.value?.id === owner && generation === loadGeneration
      && cachedSession.value?.id === id && cachedSession.value.online) {
      chatOffline.value = true
      return cachedSession.value
    }
    throw cause
  })
  if (generation !== loadGeneration || chatId.value !== id || identity.value?.id !== owner) return
  if (loaded && owner) verifiedChat.value = { id, owner }
  if (loaded?.online && message && /^[0-9a-f-]{36}$/i.test(message) && !loaded.messages.some(turn => turn.id === message)) {
    const earlier = await getRemoteTurn(id, message).catch(() => undefined)
    if (generation !== loadGeneration || chatId.value !== id || identity.value?.id !== owner) return
    earlierQuestion.value = earlier
  }
  if (message && displayedMessages.value.some(turn => turn.id === message)) {
    await alignQuestion(message)
  } else if (message) jumpToLatest()
}

async function loadOnlineData() {
  const generation = ++loadGeneration
  loadingHistory.value = true
  void refreshAgentRoles().catch(() => undefined)
  if (live && (view.value === 'index' || view.value === 'role')) {
    void api<typeof roleParticipation.value>('/ai/roles/participation')
      .then(value => { roleParticipation.value = value })
      .catch(() => { roleParticipation.value = {} })
  }
  try {
    if (['reports', 'preview', 'report', 'my-reports'].includes(view.value)) return
    await restoreIdentity()
    if (generation !== loadGeneration) return
    if (view.value === 'chat' || view.value === 'new') refreshBenefits()
    if (requestedView.value === 'new' && isMember.value && requestedContext.value) await readSource()
    if (generation !== loadGeneration) return
    if (requestedView.value === 'new' && !query.value.source && isMember.value && cloudRole(roleId.value) && !roomId.value) {
      const room = await locateOfficialRoom(roleId.value)
      if (generation !== loadGeneration) return
      roomId.value = room.conversation_id || ''
      archivedRoomId.value = room.archived_id || ''
    }
    if (view.value === 'chat' && chatId.value) await loadChat(chatId.value, generation)
    else if (view.value === 'history') await loadHistory()
  } catch (cause) {
    if (generation === loadGeneration) error.value = apiMessage(cause)
  } finally {
    if (generation !== loadGeneration) return
    loadingHistory.value = false
    if (view.value === 'chat') {
      sendStagedFirstTurn()
      scheduleRecovery(0)
    }
  }
}

function sendStagedFirstTurn() {
  const current = session.value
  const staged = firstConversation.state.value
  if (!active || !current || !staged || staged.conversationId !== current.id) return
  if (current.messages.length) firstConversation.write(null)
  else begin(staged.question, undefined, staged.key)
}

async function loadHistory(append = false) {
  const stamp = ++historyRequest
  const owner = identity.value?.id
  historyLoading.value = true
  const before = append ? sessions.state.value.find(item => item.id === historyIds.value?.at(-1)) : undefined
  try {
    const found = await searchConversations(archive.value, search.value.trim(), 0, historyPageSize, before)
    if (stamp !== historyRequest || identity.value?.id !== owner || !found) return
    historyIds.value = append ? [...new Set([...(historyIds.value || []), ...found])] : found
    moreHistory.value = found.length === historyPageSize
    error.value = ''
  } catch (cause) {
    if (stamp === historyRequest) error.value = apiMessage(cause)
  } finally {
    if (stamp === historyRequest) historyLoading.value = false
  }
}
watch([archive, search], () => {
  if (view.value !== 'history') return
  historyFilters.write({ search: search.value, archived: archive.value })
  historyRequest++
  historyIds.value = undefined
  moreHistory.value = false
  clearTimeout(historyDelay)
  historyDelay = setTimeout(() => { void loadHistory() }, 220)
})

async function openNew() {
  if (!canStartChat.value) return
  const question = input.value.trim()
  const selected = officialRoles.find((item) => item.id === roleId.value)
  if (live ? !isMember.value : !account.state.value) {
    go(
      destination('login', undefined, {
        next: 'ai',
        nextView: 'new',
        resume: holdLoginDraft({ kind: 'ai-first', text: question }),
        role: roleId.value,
        from: themedComposer.value ? 'concern' : undefined,
        topic: themedComposer.value ? query.value.topic : undefined,
        source: requestedContext.value ? query.value.source : undefined,
      }),
      'replace',
    )
    return
  }
  if (!selected) return
  error.value = ''
  creating.value = true
  const owner = identity.value?.id
  try {
    const online = cloudRole(selected.domain || selected.id)
    if (!online && !remaining.value.ai) {
      error.value = '今日体验次数已用完。明天可以继续。'
      return
    }
    const intent = { role: selected.id, question, source: pendingContext.value?.id }
    const prior = firstConversation.state.value
    const attempt = prior && prior.role === intent.role && prior.source === intent.source && !prior.profile && !prior.report && prior.question === question ? prior : { ...intent, key: requestId() }
    if (!firstConversation.write(attempt)) {
      error.value = '首句保存失败，请检查本机存储。'
      return
    }
    if (online && query.value.source) {
      const item = await newRemoteSession(selected, intent.source, undefined, attempt.key)
      if (identity.value?.id !== owner || !active) return
      if (!firstConversation.write({ ...attempt, conversationId: item.id })) {
        error.value = '首句续接信息保存失败，请检查本机存储后重试。'
        return
      }
      const remainingDrafts = { ...chatDrafts.state.value }
      delete remainingDrafts[draftKey.value]
      chatDrafts.write(remainingDrafts)
      await go(destination('ai', 'chat', { id: item.id, from: 'reading', source: query.value.source }), 'replace')
      return
    }
    if (online) {
      await sendFirstOfficialTurn(selected, question, attempt.key)
      return
    }
    const item = sessions.state.value.find(session => session.id === attempt.conversationId) || newSession(selected)
    if (identity.value?.id !== owner || !item) return
    if (!firstConversation.write({ ...attempt, conversationId: item.id })) {
      error.value = '对话续接信息保存失败，请检查本机存储后重试。'
      return
    }
    if (active) await go(destination('ai', 'chat', { id: item.id }), 'replace')
  } catch (cause) {
    if (identity.value?.id === owner) {
      error.value = apiMessage(cause)
    }
  } finally {
    creating.value = false
  }
}

async function sendFirstOfficialTurn(selected: Role, question: string, key: string) {
  const owner = identity.value?.id
  const draftId = 'role:' + selected.id
  pending.value = true
  draft.start(key)
  let handle: StreamHandle | undefined
  try {
    handle = sendRemoteTurn({ officialRole: selected.id }, { id: key, question, status: 'sending' }, (event, reply, id) => {
      if (!id || onlineRun !== handle || !owner || owner !== identity.value?.id) return
      acceptOfficialRoom(id, selected, reply)
      verifiedChat.value = { id, owner }
      const firstReply = !roomId.value
      roomId.value = id
      storeMessage(id, reply)
      if (firstConversation.state.value?.key === key) firstConversation.write(null)
      if (themedComposer.value) { if (firstReply) input.value = '' }
      else if (firstReply) {
        const remainingDrafts = { ...chatDrafts.state.value }
        delete remainingDrafts[draftId]
        chatDrafts.write(remainingDrafts)
      }
      if (event === 'result') { draft.clear(); refreshBenefits() }
    }, text => { if (onlineRun === handle && !stopping.value) draft.append(text) })
    onlineRun = handle
    await handle.done
  } catch (cause) {
    if (onlineRun === handle && identity.value?.id === owner) error.value = apiMessage(cause)
  } finally {
    if (onlineRun === handle) {
      onlineRun = undefined
      pending.value = false
      scheduleRecovery(0)
    }
  }
}

const turnErrors: Record<string, string> = {
  model_timeout: '这次查阅超时了，可以重试。',
  model_unverified: '这次还没找到足够的依据。可以问得更具体，或回到原结果查看。',
  model_limit: '这次解读还没完成。可以重试，或先问最关心的一点。',
  quota_exhausted: '今日额度已用完，恢复后可重试。',
  quota_all_reserved: '额度暂被正在生成的请求占用，稍后可重试。',
  model_not_configured: '模型暂不可用，仍可回看已完成的消息。',
  model_failed: '模型连接中断，可以重试这条问题。',
  interrupted: '已停止生成。保留已收到的片段，重试会沿用这条问题。',
  turn_source_changed: '关联资料已更新，可以按当前资料发送一条新消息。',
}
function storeMessage(conversation: string, value: Message) {
  const existing = sessions.state.value.find(item => item.id === conversation)
  if (!existing) return false
  const previous = existing.messages.find(item => item.id === value.id)
  if (previous?.status === 'complete' && value.status !== 'complete') return true
  if (previous?.attempt && previous.attempt === value.attempt
    && (previous.status === 'stopped' || previous.status === 'failed') && value.status === 'running') return true
  if (value.answer && !previous?.answer && session.value?.id === conversation && !followLatest.value) newReply.value = true
  const messages = previous ? existing.messages.map(item => item.id === value.id ? value : item) : [...existing.messages, value]
  const latest = messages.filter(item => item.remote).at(-1)
  const updated = value.updated && Date.parse(value.updated) > Date.parse(existing.updated) ? value.updated : existing.updated
  return updateSession(conversation, { messages, updated, latestMessage: latest?.answer || latest?.question || existing.latestMessage })
}
function scheduleRecovery(delay = 1400) {
  clearTimeout(recoveryTimer)
  if (active && !onlineRun && session.value?.online && activeTurn.value)
    recoveryTimer = setTimeout(() => { void reconcile() }, delay)
}
async function reconcile() {
  const current = session.value
  const message = activeTurn.value
  if (!active || !current?.online || !message || onlineRun) return
  const generation = recoveryGeneration
  const owner = identity.value?.id
  const valid = () => active && !onlineRun && generation === recoveryGeneration && identity.value?.id === owner
    && session.value?.id === current.id && activeTurn.value?.id === message.id
  try {
    const result = await getRemoteTurn(current.id, message.id)
    if (!valid()) return
    storeMessage(current.id, result)
    if (result.status === 'running' && result.attempt) {
      void beginRemote(current, result.question, result.id, undefined, result)
    } else { draft.clear(); refreshBenefits() }
    status.value = ''
  } catch (cause) {
    if (!valid()) return
    if (cause instanceof ApiError && cause.code === 'turn_not_found') {
      storeMessage(current.id, { ...message, status: 'unconfirmed', remote: false })
      status.value = ''
    } else status.value = '连接中断，等待同步消息状态。'
  } finally {
    if (active && generation === recoveryGeneration && identity.value?.id === owner) scheduleRecovery()
  }
}

async function beginRemote(current: Session, question: string, retryId?: string, firstKey?: string, resume?: Message) {
  const previous = current.messages.find(item => item.id === retryId)
  const message: Message = resume || {
    id: previous?.id || firstKey || requestId(), question, status: 'sending',
    remote: previous?.remote,
    task: previous?.task || (current.readingId || current.reportId ? 'reading' : 'general'),
    referenceId: previous?.referenceId ?? current.readingId ?? null,
    referenceReportId: previous?.referenceReportId ?? current.reportId ?? null,
  }
  if (!resume && !storeMessage(current.id, message)) { error.value = '消息保存失败，请检查本机存储。'; return }
  if (firstKey && firstConversation.state.value?.key === firstKey) firstConversation.write(null)
  pending.value = true
  if (!resume) input.value = ''
  draft.start(message.id, resume?.partial)
  error.value = ''
  status.value = resume ? '正在续接回答…' : '正在提交消息…'
  let handle: StreamHandle | undefined
  const owner = identity.value?.id
  try {
    handle = sendRemoteTurn(current, message, (event, reply) => {
      if (onlineRun !== handle) return
      if (event === 'result') draft.clear()
      refreshBenefits()
      if (!resume || event === 'result') storeMessage(current.id, reply)
      status.value = ''
    }, text => {
      if (onlineRun === handle && !stopping.value) draft.append(text)
    }, resume?.attempt ? { attempt: resume.attempt, seq: resume.lastSeq || 0 } : undefined)
    onlineRun = handle
    await handle.done
    if (onlineRun === handle && activeTurn.value?.id === message.id) status.value = '连接中断，正在核对该消息。'
  } catch (cause) {
    if (onlineRun !== handle || identity.value?.id !== owner) return
    if (resume) { status.value = '连接中断，正在同步服务器状态。'; return }
    if (cause instanceof ApiError && ((cause.status >= 400 && cause.status < 500 && cause.code !== 'turn_running')
      || cause.code === 'model_not_configured')) {
      error.value = apiMessage(cause)
      status.value = ''
      storeMessage(current.id, { ...message, status: cause.code === 'turn_not_found' ? 'unconfirmed' : 'failed',
        errorCode: cause.code, remote: cause.code === 'turn_not_found' ? false : message.remote })
      refreshBenefits()
    } else status.value = '连接中断，正在核对该消息。'
  } finally {
    if (onlineRun === handle) {
      onlineRun = undefined
      pending.value = false
      scheduleRecovery(0)
    }
  }
}
function begin(question: string, retryId?: string, firstKey?: string) {
  const current = session.value
  const text = question.trim()
  if (!current || !text || chatBusy.value || current.archived || resultHistory.value) return
  const previous = retryId ? current.messages.find(item => item.id === retryId) : undefined
  if (previous && !canRetry(previous)) return
  followLatest.value = true
  if (current.online) {
    void beginRemote(current, text, retryId, firstKey)
    return
  }
  if (!remaining.value.ai) {
    error.value = '今日体验次数已用完。明天可以继续。'
    return
  }
  error.value = ''
  input.value = ''
  const old = retryId && current.messages.find((item) => item.id === retryId)
  const context = old ? old.context : current.context
  status.value = roleProgress(current.roleId, Boolean(context))
  const message: Message = { id: retryId || firstKey || makeId(), question: text, context, status: 'stopped' }
  const messages = old
    ? current.messages.map((item) => (item.id === retryId ? message : item))
    : [...current.messages, message]
  if (
    !updateSession(current.id, {
      messages,
      ...(current.messages.length ? {} : { title: current.context?.title || text.slice(0, 26) }),
    })
  )
    return
  if (firstKey && firstConversation.state.value?.key === firstKey) firstConversation.write(null)
  run = {
    sessionId: current.id,
    message,
    history: current.messages.filter((item) => item.id !== retryId),
    role: sessionRole.value,
  }
  pending.value = true
  timer = setTimeout(finishRun, 650)
}
function finishRun() {
  const current = run
  run = undefined
  pending.value = false
  if (!current) return
  const item = sessions.state.value.find((entry) => entry.id === current.sessionId)
  if (!item) return
  const answer = mockReply(current.role, current.message.question, current.message.context, current.history)
  if (
    updateSession(item.id, {
      messages: item.messages.map((message) =>
        message.id === current.message.id ? { ...message, answer, status: 'complete' } : message,
      ),
    })
  ) {
    credits.write({ ...remaining.value, ai: Math.max(0, remaining.value.ai - 1) })
    if (!followLatest.value) newReply.value = true
    status.value = ''
  } else {
    status.value = '回复保存失败，可以重试。'
  }
}
async function stopRun() {
  const current = session.value
  const message = activeTurn.value
  if (current?.online && message?.attempt && !stopping.value) {
    const owner = identity.value?.id
    const handle = onlineRun
    stopping.value = true
    draft.freeze()
    try {
      const result = await stopRemoteTurn(current.id, message)
      if (identity.value?.id !== owner || session.value?.id !== current.id) return
      storeMessage(current.id, result)
      refreshBenefits()
      if (onlineRun === handle) closeStream()
      status.value = ''
    } catch (cause) {
      if (identity.value?.id !== owner || session.value?.id !== current.id) return
      error.value = apiMessage(cause)
      if (cause instanceof ApiError && cause.code === 'turn_attempt_changed' && onlineRun === handle) closeStream()
      scheduleRecovery(0)
    } finally {
      if (identity.value?.id === owner) stopping.value = false
    }
  } else if (run) {
    clearTimeout(timer)
    run = undefined
    pending.value = false
    status.value = '已停止。你可以修改问题或重试。'
  }
}
function closeStream() {
  draft.clear()
  recoveryGeneration++
  clearTimeout(recoveryTimer)
  const handle = onlineRun
  onlineRun = undefined
  handle?.abort()
  pending.value = false
}
function detachChat(pageTop?: number) {
  if (view.value === 'history' && pageTop !== undefined) historyPageTop = pageTop
  if (view.value === 'index' && pageTop !== undefined) rosterPageTop = pageTop
  if (view.value === 'chat' && active) transcriptBeforeHide = previousScroll
  questionAlignment++
  active = false
  closeStream()
  clearTimeout(timer)
  run = undefined
}
function resumeChat() {
  active = true
  activation.value++
  if (view.value === 'chat' || view.value === 'new') refreshBenefits()
  if (view.value === 'chat' && !verifiedChat.value && isMember.value && !loadingHistory.value) void loadOnlineData()
  if (view.value === 'history' && historyPageTop !== undefined) {
    void restorePageViewport(historyPageTop)
    historyPageTop = undefined
  }
  if (view.value === 'index' && rosterPageTop !== undefined) {
    void restorePageViewport(rosterPageTop)
    rosterPageTop = undefined
  }
  if (view.value === 'chat' && transcriptBeforeHide !== undefined) {
    const top = transcriptBeforeHide
    transcriptBeforeHide = undefined
    // #ifdef MP-WEIXIN
    const message = query.value.message
    if (message && displayedMessages.value.some(turn => turn.id === message)) {
      void alignQuestion(message)
      sendStagedFirstTurn()
      scheduleRecovery(0)
      return
    }
    // #endif
    if (followLatest.value) void nextTick(jumpToLatest)
    else {
      scrollTarget.value = ''
      transcriptTop.value = undefined
      void nextTick(() => { transcriptTop.value = top })
    }
  }
  if (view.value === 'chat') sendStagedFirstTurn()
  scheduleRecovery(0)
}
async function archiveSession(item: Session) {
  try {
    if (item.online) await updateRemoteSession(item, { archived: !item.archived })
    else updateSession(item.id, { archived: !item.archived })
    if (view.value === 'history') void loadHistory()
  } catch (cause) { toast(apiMessage(cause)) }
}
async function openCitation(message: Message, citation: Citation) {
  const current = session.value
  if (!current) return
  const stamp = ++citationRequest
  const owner = identity.value?.id
  visibleCitation.value = citation
  citationMessage.value = message.id
  citationError.value = ''
  citationAuthorized.value = !current.online
  citationLoading.value = current.online === true
  if (!citationLoading.value) return
  const valid = () => stamp === citationRequest && identity.value?.id === owner && session.value?.id === current.id
  try {
    const saved = await getTurnCitation(current.id, message.id, citation.id)
    if (valid()) {
      visibleCitation.value = saved
      citationAuthorized.value = true
    }
  } catch (cause) {
    if (valid()) citationError.value = cause instanceof ApiError && cause.status === 404
      ? '原始记录已删除或当前不可访问。此处保留当时的引用。' : '暂时无法核对原始依据，请稍后重新打开。'
  } finally {
    if (valid()) citationLoading.value = false
  }
}
function closeCitation() {
  citationRequest++
  visibleCitation.value = undefined
}

async function openCitationSource() {
  const target = citationTarget.value
  if (!citationAuthorized.value || !target) return
  closeCitation()
  await nextTick()
  void go(target)
}

function activityTime(value: string) {
  return beijingStamp(value, true)
}
function removeSession(itemId: string) {
  const item = sessions.state.value.find((entry) => entry.id === itemId)
  confirmAction('删除对话', '删除当前会话及其中的消息。', async () => {
    try {
      if (item?.online) await removeRemoteSession(itemId)
      else sessions.write(sessions.state.value.filter((entry) => entry.id !== itemId))
      if (view.value === 'chat') go(destination('ai', 'history'), 'replace')
      else {
        historyMenu.value = undefined
        await loadHistory()
      }
    } catch (cause) {
      toast(apiMessage(cause))
    }
  })
}
function toggleRename(title: string) {
  rename.value = title
  renaming.value = !renaming.value
}

async function saveTitle(id: string) {
  const item = sessions.state.value.find((entry) => entry.id === id)
  try {
    if (item?.online) await updateRemoteSession(item, { title: rename.value.trim() })
    else updateSession(id, { title: rename.value.trim() })
    renaming.value = false
  } catch (cause) {
    toast(apiMessage(cause))
  }
}
</script>

<template>
  <AppShell
    :class="{ 'ai-conversation-shell': view === 'new' || view === 'chat' }"
    :entering="entering"
    section="ai"
    :nav-section="['chat', 'history', 'report', 'my-reports'].includes(view) ? 'account' : 'explore'"
    :back-label="query.from === 'report' && sourceTarget ? '返回原报告' : query.from === 'reading' && sourceTarget ? '返回原记录' : query.from === 'explore-reports' || previewCatalog ? '返回报告目录' : query.from === 'explore' ? '返回探索' : query.from === 'home' ? '返回首页' : sourceConcern ? '返回' + findConcern(query.topic)?.title : view === 'chat' ? '返回历史对话' : view === 'report' ? '返回我的报告' : view === 'preview' ? '返回我的报告' : '返回 AI 对话'"
    :back-to="(query.from === 'reading' || query.from === 'report') && sourceTarget ? sourceTarget : previewCatalog ? previewCatalog : query.from === 'explore-reports' ? destination('explore', 'directory', { shelf: 'reports' }) : query.from === 'explore' ? destination('explore') : query.from === 'home' ? destination('home') : sourceConcern || destination('ai', view === 'chat' && requestedView !== 'new' ? 'history' : view === 'report' ? 'my-reports' : view === 'preview' ? 'my-reports' : undefined,
      view === 'preview' ? { topic: query.topic, category: query.category } : undefined)"
    :title="view === 'chat' ? session?.roleName || '对话' : view === 'new' ? promptRole?.name : ['index', 'reports', 'preview', 'report'].includes(view) ? undefined : titles[view]"
    :heading-scene="view === 'chat' ? 'room' : undefined"
    :detail="view !== 'index'"
    :conversation="view === 'new' || (view === 'chat' && !!session)"
  >
    <template v-if="view === 'new' || (view === 'chat' && session)" #detail-actions>
      <view v-if="view === 'new'" class="mobile-role-picker"><SelectField hide-label label="更换 AI 角色" display="换角色"
        :model-value="roleId" :options="roleOptions" :disabled="creating" @update:model-value="selectRole" /></view>
      <button v-else class="btn mobile-chat-more" aria-label="更多会话操作" :aria-expanded="chatOptionsOpen" @tap="chatOptionsOpen = !chatOptionsOpen">···</button>
    </template>
    <view class="content-width stack" :class="{ 'conversation-content': view === 'new' || (view === 'chat' && session) }">
      <template v-if="view === 'index'">
        <view class="role-shortcuts"><NavLink class="link" :to="destination('ai', 'history')">历史对话</NavLink></view>
        <text v-if="rosterUnavailable" class="notice" role="status">模型暂不可用，可回看历史对话。</text>
        <view class="role-roster" ref="listViewport" @click.capture="rememberViewport">
          <view class="roster-art" aria-hidden="true"><SceneImage scene="room" priority /></view>
          <view v-for="(item, index) in officialRoles" :key="item.id" class="panel role-card">
            <NavLink class="role-portrait" :aria-label="'和' + item.name + '聊天'" :to="destination('ai', 'new', { role: item.id })">
              <ArtworkThumbnail round class="role-icon" :src="portrait(item)" :eager="index === 0"><AppIcon :glyph="item.glyph" /></ArtworkThumbnail>
            </NavLink>
            <NavLink class="role-open" :to="destination('ai', 'new', { role: item.id })">
              <view class="role-line"><text class="panel-head">{{ item.name }}</text><text v-if="item.privateRole" class="gold small">私有 AI 角色</text></view>
              <text class="muted">{{ item.specialty }}</text>
              <text class="role-opening">{{ item.opening }}</text>
              <text v-if="!item.privateRole && roleParticipation[item.id]" class="muted small">截至目前，已有 {{ roleParticipation[item.id] }} 人聊过</text>
            </NavLink>
            <NavLink class="link role-background" :to="destination('ai', 'role', { id: item.id })">角色背景</NavLink>
          </view>
        </view>
      </template>
      <view v-else-if="view === 'role'" class="panel stack role-detail">
        <template v-if="role">
          <view class="role-line">
            <ArtworkThumbnail round eager class="role-icon" :src="portrait(role)"><AppIcon :glyph="role.glyph" /></ArtworkThumbnail>
            <view><text class="panel-head block">{{ role.name }}</text><text class="gold small">{{ role.privateRole ? '私有 AI 角色' : 'AI 角色' }}</text></view>
          </view>
          <text>{{ role.persona || role.specialty }}</text>
          <text class="notice">{{ role.opening }}</text>
          <text v-if="remoteRoles[role.domain || role.id]?.reading_labels?.length" class="muted small">可读取 · {{ remoteRoles[role.domain || role.id]?.reading_labels.join('、') }}</text>
          <text v-if="remoteRoles[role.id]?.model_available === false" class="muted small" role="status">模型暂不可用，可回看历史对话。</text>
          <view class="actions">
            <NavLink class="btn primary" :to="destination('ai', 'new', { role: role.id })">和{{ role.name }}聊</NavLink>
          </view>
          <text v-if="!role.privateRole && roleParticipation[role.id]" class="muted small">截至目前，已有 {{ roleParticipation[role.id] }} 人聊过</text>
        </template>
        <text v-else-if="loadingHistory" class="muted" role="status">正在读取角色…</text>
        <template v-else>
          <text class="muted">这个角色已不可用。</text>
          <NavLink class="link" :to="destination('ai', 'history')">查看历史对话</NavLink>
        </template>
      </view>
      <template v-else-if="view === 'history'">
        <view class="actions">
          <button class="chip" :class="{ selected: !archive }" :aria-pressed="!archive" @tap="archive = false">最近对话</button>
          <button class="chip" :class="{ selected: archive }" :aria-pressed="archive" @tap="archive = true">已归档</button>
        </view>
        <input v-model="search" class="field" placeholder="搜索标题、角色或摘要" aria-label="搜索历史对话" maxlength="96" />
        <view class="panel stack desktop-list-scroll" ref="listViewport" @click.capture="rememberViewport" tabindex="0" aria-label="历史对话列表">
          <NavLink v-if="live && !isMember && !loadingHistory" class="link" :to="destination('login', undefined, { next: 'ai', nextView: 'history' })">登录查看云端历史</NavLink>
          <text v-if="error" class="muted">云端历史同步失败，仍可查看本机记录。</text>
          <view v-if="!historyLoading && !loadingHistory && !history.length" class="stack">
            <text class="muted">{{ search.trim() ? '没有符合条件的对话。' : archive ? '还没有归档对话。' : '还没有对话。' }}</text>
            <NavLink v-if="!search.trim()" class="link" :to="destination('ai')">选择一个角色</NavLink>
          </view>
          <view v-for="item in history" :key="item.id" class="history-row">
            <NavLink class="history-chat-link" :to="destination('ai', 'chat', { id: item.id })">
              <ArtworkThumbnail round class="history-avatar" :src="rolePortrait(item.roleSnapshot?.portrait || item.roleId, item.roleSnapshot?.privateRole)">
                <AppIcon :glyph="item.roleSnapshot?.glyph || officialRoles.find(role => role.id === item.roleId)?.glyph || '✦'" />
              </ArtworkThumbnail>
              <view class="history-copy">
                <text class="history-title content-title">{{ item.title }}</text>
                <text class="history-summary muted small">{{ lastActivity(item) || item.roleName }}</text>
              </view>
            </NavLink>
            <view class="history-actions">
              <text class="muted small">{{ activityTime(item.updated) }}</text>
              <button class="btn history-more" :aria-label="'更多操作 · ' + item.title" aria-haspopup="dialog" @tap="historyMenu = item">···</button>
            </view>
          </view>
          <text v-if="historyLoading" role="status" class="muted">正在同步对话…</text>
          <button v-else-if="moreHistory" class="btn" @tap="loadHistory(true)">加载更多</button>
        </view>
      </template>
      <template v-else-if="view === 'new'">
        <view class="workspace chat first-chat">
          <view class="chat-heading first-heading room-heading" :class="'room-' + (promptRole?.domain || promptRole?.id || '')"><view class="room-art"><SceneImage scene="room" /></view>
            <view class="role-line">
              <ArtworkThumbnail v-if="promptRole" round eager class="chat-role-icon role-icon" :src="portrait(promptRole)"><AppIcon :glyph="promptRole.glyph" /></ArtworkThumbnail>
              <view><text class="panel-head block">{{ promptRole?.name || '对话' }}</text><text class="gold small">{{ promptRole?.privateRole ? '私有 AI 角色' : 'AI 角色' }}</text></view>
            </view>
            <SelectField hide-label label="更换 AI 角色" display="换角色" :model-value="roleId" :options="roleOptions"
              :disabled="creating" @update:model-value="selectRole" />
          </view>
          <view class="panel chat-main">
            <image class="chat-texture" aria-hidden="true" :src="silkTexture" mode="aspectFill" />
            <scroll-view scroll-y class="chat-transcript">
              <view class="first-examples stack">
                <NavLink v-if="archivedRoomId" class="link" :to="destination('ai', 'chat', { id: archivedRoomId })">查看或恢复已归档对话</NavLink>
                <view v-if="requestedContext" class="panel stack reading-reference">
                  <template v-if="pendingContext">
                    <text class="gold small">本次引用 · {{ pendingContext.object || '本次体验' }}</text>
                    <NavLink class="link" :to="pendingContext.to">{{ pendingContext.title }}</NavLink>
                    <text class="muted small">{{ pendingContext.provenance }}</text>
                    <text v-if="!pendingRoleCompatible" class="notice">请选择能读取这类结果的角色。</text>
                  </template>
                  <text v-else role="status">{{ isMember ? readingIssue || '正在读取原记录…' : '登录后核对这份引用。' }}</text>
                  <view class="actions">
                    <button v-if="readingIssue && isMember" class="link" @tap="readSource">重试读取</button>
                    <button class="link" :disabled="creating" @tap="removePendingContext">移除引用</button>
                  </view>
                </view>
                <text v-if="firstOpening && !loadingHistory" class="bubble response">{{ firstOpening }}</text>
                <text v-else-if="loadingHistory" class="muted" role="status">正在读取角色…</text>
                <text v-else class="muted">{{ isMember ? '这个角色已不可用，请换一个角色。' : '请选择一位官方角色。' }}</text>
                <ChatReportPicker v-if="firstOpening && !loadingHistory && isMember && !requestedContext && cloudRole(roleId)"
                  :role-id="roleId" :disabled="creating || pending" inline />
                <view v-if="examplePrompts.length" class="first-suggestions">
                  <button v-for="question in examplePrompts" :key="question" class="chip" :disabled="creating" @tap="sendSuggestion(question)">{{ question }}</button>
                  <button v-if="hasMoreExamples" class="link first-action" hover-class="brand-text-press" @tap="promptPage++">换一组问题</button>
                </view>
              </view>
            </scroll-view>
            <view class="chat-compose">
              <view class="compose-meta">
                <text v-if="error" class="compose-status error small" role="alert">{{ error }}</text>
                <text v-else-if="selectedRole?.model_available === false" class="compose-status muted small" role="status">模型暂不可用，可回看历史对话。</text>
                <NavLink v-else-if="!requestedContext && questionUsesReading(input)" class="link" :to="destination('account', 'records')">到原结果解读这次体验</NavLink>
              </view>
              <view class="compose-entry">
                <textarea v-model="input" :adjust-position="false" :disabled="creating" class="field area" maxlength="1500"
                  placeholder="写下第一句话" aria-label="第一句想问什么？" />
                <button class="btn primary send-button" :disabled="!canStartChat" @tap="openNew">
                  <view class="send-mark" aria-hidden="true" />
                  <text>{{ creating ? '已发送' : live && !isMember ? '登录后发送' : '发送' }}</text>
                </button>
                <text v-if="creating" class="muted small" role="status">{{ roleProgress(roleId, !!requestedContext) }}</text>
              </view>
            </view>
          </view>
        </view>
      </template>
      <template v-else-if="view === 'chat'">
        <view v-if="!session" class="panel muted"
          >{{ loadingHistory ? '正在读取会话…' : error || '找不到这份会话。' }}<NavLink class="link" :to="destination('ai', 'history')"
            >回到历史对话</NavLink
          ></view
        >
        <NavLink v-if="!session && live && !isMember && !loadingHistory" class="btn" :to="destination('login', undefined, { next: 'ai', nextView: 'chat', id: query.id })">登录后继续此对话</NavLink>
        <view v-if="session" class="workspace chat" :class="{ 'settings-open': chatOptionsOpen }">
          <scroll-view scroll-y class="panel chat-options" :class="{ open: chatOptionsOpen }">
            <view class="stack chat-option-items">
            <ArtworkThumbnail round class="chat-role-icon role-icon" :class="'chat-role-' + (sessionRole?.domain || session.roleId)"
              :src="rolePortrait(session.roleId, sessionRole?.privateRole)">
              <AppIcon :glyph="sessionRole?.glyph || '✦'" />
            </ArtworkThumbnail>
            <text class="panel-head">{{ session.roleName }}</text
            ><text class="muted">{{ session.online ? '云端对话' : '今日体验剩余 ' + localCredit + ' 次' }}</text>
            <text v-if="session.roleSnapshot?.version" class="muted small">历史私有 AI 角色 · 第 {{ session.roleSnapshot.version }} 版</text>
            <text v-if="sessionRole?.specialty" class="muted small">{{ sessionRole.specialty }}</text>
            <view v-if="session.reportId || session.context" class="chat-reference">
              <text class="gold small">{{ session.reportId ? '已引用报告' : '已引用原记录' }}</text>
              <NavLink v-if="session.reportId" class="link" :to="destination('ai', 'report', { id: session.reportId })">查看原报告</NavLink>
              <NavLink v-else-if="session.context" class="link" :to="attachedTarget(session.context)">查看原记录</NavLink>
            </view>
            <button v-if="session.online && (session.readingId || session.reportId) && !resultHistory" class="link" :disabled="chatBusy" @tap="detachReference">移除当前引用</button>
            <ChatReportPicker v-if="session.online && !session.roleSnapshot && !resultHistory" :role-id="session.roleId"
              :report-id="session.reportId" :disabled="chatBusy" />
            <SelectField v-if="session.online && !session.reportId && !resultHistory" hide-label label="选择另一份已保存的结果" display="换一份记录开新会话"
              :options="referenceChoices.map(item => ({value: item.id, label: item.profileName || item.title, description: item.date + ' · ' + item.title}))"
              :empty-text="referenceLoading ? '正在读取你的记录…' : referenceError || '还没有其他可用于这个角色的记录。'" :disabled="chatBusy"
              @open="openReferences" @update:model-value="go(destination('ai', 'new', { source: $event, role: session?.roleId }))">
              <template #footer><text class="muted small">原会话保留在历史对话中。</text>
                <button v-if="referenceError" class="btn" @tap="openReferences">重新读取</button></template>
            </SelectField>
            <SelectField hide-label label="更换 AI 角色" display="换角色开新会话" :model-value="sessionRole?.domain || session.roleId"
              :options="roleOptions" :disabled="chatBusy" @update:model-value="selectRole" />
            <NavLink class="btn" :to="destination('ai', 'new', { role: sessionRoleAvailable ? session.roleId : session.roleSnapshot?.domain })">打开角色会话</NavLink>
            <button class="link" @tap="toggleRename(session.title)">重命名</button>
            <view v-if="renaming" class="stack"
              ><input v-model="rename" class="field" maxlength="36" /><button
                class="btn"
                :disabled="!rename.trim()"
                @tap="saveTitle(session.id)"
              >
                保存标题
              </button></view
            >
            <NavLink class="link" :to="destination('ai', 'history')">历史对话</NavLink>
            <button class="link" @tap="archiveSession(session)">{{ session.archived ? '恢复会话' : '归档会话' }}</button>
            <button class="link" @tap="removeSession(session.id)">删除会话</button>
            </view>
          </scroll-view>
          <view class="panel chat-main">
            <image class="chat-texture" :src="silkTexture" mode="aspectFill" aria-hidden="true" />
            <scroll-view id="chat-transcript" scroll-y class="chat-transcript" :scroll-into-view="scrollTarget" :scroll-top="transcriptTop"
              :lower-threshold="28" @scroll="onMessagesScroll" @scrolltolower="reachedLatest">
              <view class="stack">
            <text class="chat-announcement" aria-live="polite" aria-atomic="true">{{ announcement }}</text>
            <text v-if="!session.online" class="notice">本机示例对话</text>
            <text v-if="chatOffline" class="notice">暂时无法同步，正在显示当前账号已读取的会话。</text>
            <text v-if="session.dreamSourceRemoved" class="notice">原梦境记录已删除。已保存的对话可继续回看。</text>
            <text v-else-if="chatRole?.model_available === false" class="notice">模型暂不可用。可打开关联记录和历史依据。</text>
            <text v-if="!session.messages.length" class="muted">{{ sessionRole?.opening }}</text>
            <button v-if="session.hasOlder" class="link" :disabled="loadingOlder" @tap="loadOlder">加载更早的消息</button>
            <view v-for="message in displayedMessages" :key="message.id" :id="'turn-' + message.id" class="stack message-pair">
              <text class="bubble question">{{ message.question }}</text>
              <view v-if="message.answer" class="bubble response"
                ><text selectable>{{ message.answer }}</text>
                <view v-for="(point, index) in message.points || []" :key="index" class="agent-point">
                  <text>{{ point.text }}</text>
                  <view v-if="point.source_ids.length" class="chips">
                    <button v-for="cite in (message.citations || []).filter(item => point.source_ids.includes(item.id))" :key="cite.id"
                      class="chip agent-citation" role="button" tabindex="0" aria-haspopup="dialog"
                      @tap="openCitation(message, cite)" @keydown.enter.prevent="openCitation(message, cite)"
                      @keydown.space.prevent="openCitation(message, cite)">{{ cite.title }}</button>
                  </view>
                </view>
                <view v-if="unlinkedCitations(message).length" class="chips agent-sources">
                  <button v-for="cite in unlinkedCitations(message)" :key="cite.id" class="chip agent-citation"
                    role="button" tabindex="0" aria-haspopup="dialog" @tap="openCitation(message, cite)"
                    @keydown.enter.prevent="openCitation(message, cite)" @keydown.space.prevent="openCitation(message, cite)">{{ cite.title }}</button>
                </view>
                <button v-if="message.followUp && !resultHistory" class="link agent-follow-up" :disabled="pending" @tap="input = message.followUp || ''">{{ message.followUp }}</button>
                <NavLink v-if="message.needsInput" class="link" :to="destination('account', 'records')">回原结果继续解读</NavLink>
                <NavLink v-if="message.context && !message.citations?.length" class="link block" :to="message.context.to"
                  >依据 · {{ message.context.evidence?.title || message.context.title }}</NavLink
                ></view
              >
              <view v-else class="stack">
                <text v-if="(draftId === message.id && draftText) || message.partial" class="bubble response streaming-answer" :class="{ writing: message.status === 'running' }" selectable>{{ draftId === message.id ? draftText || message.partial : message.partial }}</text>
                <text v-if="message.status !== 'running' || !(draftId === message.id && draftText) && !message.partial" class="muted small" aria-live="polite">{{ message.status === 'running' || message.status === 'sending' ? roleProgress(sessionRole?.domain || session.roleId, message.task === 'reading')
                  : message.status === 'stopped' ? '已停止' : message.status === 'unconfirmed' ? '服务器尚未收到此消息'
                  : turnErrors[message.errorCode || ''] || '本轮未完成' }}</text>
                <button v-if="!chatBusy && !session.archived && !resultHistory && canRetry(message)" class="link"
                  @tap="begin(message.question, message.id)">重试这条问题</button>
                <text v-else-if="!canRetry(message)" class="muted small">本条使用此前的资料，可以按当前引用发新消息。</text>
                <NavLink v-if="session.online && (message.status === 'stopped' || message.status === 'failed')" class="link"
                  :to="benefitDestination('chat', session.id, undefined, { message: message.id })">查看本条额度</NavLink>
              </view>
            </view>
            <view v-if="!resultHistory && !session.messages.length" class="chips"
              ><button
                v-for="question in examplePrompts"
                :key="question"
                class="chip"
                @tap="input = question"
              >
                {{ question }}
              </button><button v-if="hasMoreExamples" class="link" @tap="promptPage++">换一组示例</button></view
            >
                <view><view id="chat-end-a" /><view id="chat-end-b" /></view>
              </view>
            </scroll-view>
            <view class="chat-compose">
              <view class="compose-meta">
                <text v-if="error || status" class="compose-status small" :class="error ? 'error' : 'muted'" role="status">{{ error || status }}</text>
                <NavLink v-else-if="!session.archived && !resultHistory && !session.roleSnapshot && !session.readingId && !session.reportId && questionUsesReading(input)"
                  class="link" :to="destination('account', 'records')">到原结果解读这次体验</NavLink>
                <NavLink v-else-if="session.online" class="link chat-allowance" :to="allowanceTarget">额度明细</NavLink>
                <button v-if="!followLatest" class="link chat-latest" aria-live="polite" @tap="jumpToLatest">{{ newReply ? '查看新回复' : '回到最新消息' }}</button>
              </view>
              <view v-if="session.archived" class="actions">
                <text class="muted small">会话已归档</text>
                <button class="btn" @tap="archiveSession(session)">恢复并继续</button>
              </view>
              <text v-else-if="session.roleSnapshot" class="notice">这段私有角色对话可以回看。</text>
              <NavLink v-else-if="resultHistory" class="btn primary" :to="destination('ai', 'new', { role: session.roleId })">打开这个角色的普通会话</NavLink>
              <view v-if="!session.archived && !resultHistory" class="compose-entry">
                <textarea v-model="input" class="field area" maxlength="1500" :adjust-position="false"
                  :placeholder="session.messages.length ? '写下想追问的内容' : '写下第一句问题'"
                  :aria-label="session.messages.length ? '写下想追问的内容' : '写下第一句问题'" />
                <button class="btn primary send-button" role="button" tabindex="0"
                  :disabled="canStopReply ? stopping : chatBusy || !input.trim()"
                  @tap="submitComposer" @keydown.enter.prevent="submitComposer" @keydown.space.prevent="submitComposer">
                  <view class="send-mark" :class="{ 'stop-mark': canStopReply }" aria-hidden="true" />
                  <text>{{ canStopReply ? (stopping ? '正在停止…' : '停止') : '发送' }}</text>
                </button>
              </view>
            </view>
          </view>
        </view>
      </template>
      <view v-else-if="view === 'custom' || view === 'role-edit'" class="panel stack">
        <text>私有角色创建和编辑已停用。你可以回看以前与私有角色的对话。</text>
        <view class="actions">
          <NavLink class="btn primary" :to="destination('ai', 'history')">查看历史对话</NavLink>
          <NavLink class="btn" :to="destination('ai')" mode="reLaunch">选官方角色</NavLink>
        </view>
      </view>
      <ReportCenter v-else-if="['reports', 'preview', 'report', 'my-reports'].includes(view)"
        :key="[view, query.id, query.source, query.topic].join(':')" :view="view" :query="reportQuery" :activation="activation" :read-scroll="readScroll" />
    </view>
    <DetailDialog v-if="historyMenu" :title="historyMenu.title" category="对话操作" return-label="返回历史" @close="historyMenu = undefined">
      <view class="actions">
        <button class="btn" @tap="archiveSession(historyMenu); historyMenu = undefined">{{ historyMenu.archived ? '恢复' : '归档' }}</button>
        <button class="btn danger" @tap="removeSession(historyMenu.id); historyMenu = undefined">删除</button>
      </view>
    </DetailDialog>
    <DetailDialog v-if="visibleCitation" :title="visibleCitation.title" :category="visibleCitation.report_id ? '报告依据' : citationTarget ? '原始快照依据' : '知识条目'"
      return-label="返回这条消息" @close="closeCitation">
      <view class="stack">
        <text v-if="visibleCitation.excerpt" class="agent-excerpt" selectable>{{ visibleCitation.excerpt }}</text>
        <text class="muted small">{{ readingSource(visibleCitation.source) }}</text>
        <text v-if="visibleCitation.method" class="muted small">{{ visibleCitation.method }}</text>
        <button v-if="citationTarget && citationAuthorized" class="btn" @tap="openCitationSource">{{ visibleCitation.report_id ? '查看原报告' : '打开原始记录' }}</button>
        <text v-if="citationLoading" class="muted small" role="status">正在核对原始依据…</text>
        <text v-if="citationError" class="muted small" role="status">{{ citationError }}</text>
      </view>
    </DetailDialog>
  </AppShell>
</template>
<style scoped>
.chat-announcement { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); white-space:nowrap; }
.streaming-answer { white-space:pre-wrap; }
.streaming-answer.writing::after { content:''; display:inline-block; width:2px; height:1em; margin-left:3px; vertical-align:text-bottom; background:var(--gold); }
.role-background { grid-column:2; justify-self:start; }
.agent-point { display:grid; gap:6px; margin-top:10px; padding-top:8px; border-top:1px solid #d6b66c35; }
.agent-follow-up.link { height: auto; white-space: normal; }
.agent-sources,.agent-follow-up { margin-top:10px; }
.agent-citation { max-width:100%; margin-inline:0; white-space:normal; text-align:left; }
.agent-excerpt { white-space:pre-line; overflow-wrap:anywhere; }
.role-icon :deep(.app-icon) { width:26px; height:26px; }
.history-row { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:8px; align-items:center; padding:6px 0; border-bottom:1px solid var(--line); }
.history-chat-link { display:grid; grid-template-columns:44px minmax(0,1fr); align-items:center; gap:8px; min-height:52px; min-width:0; }
.history-avatar { width:44px; height:44px; }
.history-copy { min-width:0; }
.history-title { display:block; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.history-summary { display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:2; overflow:hidden; overflow-wrap:anywhere; }
.history-actions { display:flex; flex-wrap:wrap; align-items:center; justify-content:flex-end; gap:4px; text-align:right; }
.history-more { min-width:44px; padding:6px; }
@media (max-width:767px) { .history-actions { display:grid; max-width:9em; justify-items:end; } }
.role-shortcuts, .role-line { display:flex; align-items:center; flex-wrap:wrap; gap:8px 16px; }
.role-shortcuts .link, .first-action { min-height: var(--control-height); display:inline-flex; align-items:center; }
.role-roster { position:relative; isolation:isolate; display:grid; gap:10px; }
.roster-art { position:absolute; z-index:-1; inset:0 0 auto auto; width:min(100%, 760px); height:166px; background:#23182f; opacity:.72; }
.role-opening { display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:2; overflow:hidden; }
.role-card {
  display:grid;
  grid-template-columns:auto minmax(0,1fr);
  align-items:stretch;
  padding:0;
  background:
    radial-gradient(ellipse at 24% 18%, #63457957, #21152f00 72%), linear-gradient(140deg, #2b1c38f2, #1d1429a6);
}
.ai-conversation-shell .conversation-content { flex:1; min-height:0; grid-template-rows:minmax(0,1fr); overflow:hidden; }
.ai-conversation-shell :deep(.page-heading.illustrated-heading) { min-height:58px; margin-bottom:8px; padding:8px 14px; }
.ai-conversation-shell :deep(.illustrated-heading .page-title) { font-size:clamp(22px,3vw,34px); }
.ai-conversation-shell :deep(.illustrated-heading .page-ornament) { display:none; }
.chat { height:100%; min-height:0; grid-template-rows:minmax(0,1fr); align-items:stretch; }
.chat-heading { grid-column: 1/-1; min-width: 0; display: flex; align-items: center; justify-content: space-between; padding: 10px 0 0; gap: 12px; }
.chat-heading .panel-head { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.role-portrait { display:grid; align-content:center; padding:10px 4px 10px 12px; }
.role-open { display:grid; align-content:center; gap:4px; padding:12px; overflow-wrap:anywhere; }
.role-opening { color:#f1dfbf; }
.chat.first-chat { grid-template-columns:minmax(0,1fr); grid-template-rows:auto minmax(0,1fr); width:100%; max-width:760px; margin-inline:auto; }
.chat-heading.first-heading { padding:3px 0 5px; }
.first-examples { gap:10px; padding:2px 0; }
.first-examples .response { justify-self:start; }
.first-suggestions { display:flex; align-items:center; flex-wrap:wrap; gap:4px 8px; }
.first-suggestions .chip { min-height: var(--control-height); text-align:left; white-space:normal; }
.first-source { display:flex; min-width:0; align-items:center; gap:8px; }
.first-source .source-caption { min-width:0; min-height:44px; overflow:hidden; white-space:nowrap; text-overflow:ellipsis; text-align:left; }
.first-source .first-action { flex:none; }
@media (min-width: 768px) {
  .ai-conversation-shell :deep(.shell-content) {
    display:flex;
    flex-direction:column;
    min-height:0;
    height:calc(100vh - var(--shell-header-height));
    height:calc(100dvh - var(--shell-header-height));
    overflow:hidden;
  }
  .ai-conversation-shell :deep(.shell-heading) { flex:none; }
  .ai-conversation-shell :deep(.site-footer) { display:none; }
}
.chat-options { height:100%; min-height:0; min-width:0; box-sizing:border-box; overflow:hidden; }
.chat-reference { display:flex; flex-wrap:wrap; align-items:center; gap:4px 10px; }
.reading-reference { overflow-wrap:anywhere; }
.chat-main { display:grid; grid-template-rows:minmax(0,1fr) auto; min-height:0; min-width:0; gap:8px; position:relative; overflow:hidden; isolation:isolate; }
.chat-texture { position:absolute; inset:0; width:100%; height:100%; opacity:.12; z-index:-1; pointer-events:none; }
.chat-role-icon { width:44px; height:44px; color:#fde0a0; background:linear-gradient(135deg,#634a64,#2d1939); }
.chat-role-diviner { background:linear-gradient(135deg,#765037,#3c223a); }
.chat-role-astrologer { background:linear-gradient(135deg,#69598a,#2f2040); }
.chat-role-report { background:linear-gradient(135deg,#776143,#35243c); }
.chat-transcript { width:100%; min-height:0; height:100%; overscroll-behavior:contain; }
/* #ifdef H5 */
.chat-transcript :deep(.uni-scroll-view) { scrollbar-gutter:stable; }
/* #endif */
.chat-compose { --compose-height:56px; --send-width:116px; display:grid; min-width:0; gap:4px; border-top:1px solid #725672; padding-top:4px; }
.compose-meta { display:flex; align-items:center; height:34px; min-width:0; gap:8px; overflow:hidden; }
.compose-meta .link { height:auto; min-height:32px; flex:none; }
.compose-status { min-width:0; display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:2; overflow:hidden; line-height:16px; }
.chat-latest { margin-left:auto; }
.compose-entry { display:grid; grid-template-columns:minmax(0,1fr) var(--send-width); align-items:stretch; gap:8px; }
.chat-compose .area, .chat-compose .send-button { box-sizing:border-box; height:var(--compose-height); min-height:var(--compose-height); }
.chat-compose .area { width:100%; padding:8px 10px; line-height:20px; }
.chat-compose .send-button { margin:0; width:100%; display:inline-flex; align-items:center; justify-content:center; gap:6px; padding:0 7px; white-space:nowrap; }
.send-mark { position:relative; flex:none; width:22px; height:22px; border:1px solid #78573c; border-radius:6px; background:linear-gradient(145deg,#5c405b,#30203a); color:#ffe6a6; box-shadow:inset 0 1px 0 #fff1,0 1px 2px #23142950; }
.send-mark::before, .send-mark::after { content:''; position:absolute; }
.send-mark::before { width:8px; height:8px; border-top:1.5px solid currentColor; border-right:1.5px solid currentColor; top:5px; right:5px; }
.send-mark::after { background:currentColor; width:12px; height:1.5px; left:4px; top:10px; transform:rotate(-45deg); }
.stop-mark::before { inset:6px; width:auto; height:auto; border:0; border-radius:1px; background:currentColor; }
.stop-mark::after { display:none; }
@media (max-width: 767px) {
  .chat { height: 100%; min-height: 0; gap: 4px; }
  .chat-options { display:none; }
  .chat-options.open { display:block; height: min(28vh, 200px); }
  .chat-main { padding: 12px; }
  .first-chat .chat-main { gap:6px; }
  .chat-compose { --send-width:108px; }
  .chat-compose .send-button { font-size:13px; }
  .keyboard-open .first-source { display:none; }
  .keyboard-open .chat-options.open,
  .keyboard-open .chat-allowance { display: none; }
  .keyboard-open .chat-main { gap: 4px; padding: 8px; }
  .keyboard-open .chat-compose { --compose-height:46px; }
}
.message-pair {
  margin: 4px 0;
}
.bubble {
  padding: 10px 13px;
  border-radius: 11px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.question {
  background: linear-gradient(140deg, #503866, #3c2a50);
  border: 1px solid #76588e85;
  justify-self: end;
  max-width: 85%;
}
.response {
  background: linear-gradient(145deg, #241930, #1a1228);
  border: 1px solid #61466d96;
  justify-self:start;
  max-width:min(100%,44em);
}
</style>

<style scoped>
.room-heading { position:relative; isolation:isolate; overflow:hidden; border-radius:12px; background:#221828; }
.chat-heading.room-heading { padding:8px 12px; }
.room-art { position:absolute; inset:0; z-index:-1; pointer-events:none; opacity:.62; }
.room-art::after { position:absolute; inset:0; content:''; background:linear-gradient(90deg,#1d1525df,transparent 90%); }
.room-diviner { box-shadow:inset 2px 0 #aa8057; }
.room-astrologer { box-shadow:inset 2px 0 #8e88b6; }
.room-dream { box-shadow:inset 2px 0 #89989c; }
.room-report { box-shadow:inset 2px 0 #ab996b; }
 .mobile-chat-more { width:44px; min-height: var(--control-height); padding:0; }
.mobile-role-picker { display:none; }
@media (max-width:767px) {
  .mobile-role-picker { display:block; }
  .chat .chat-heading { display:none; }
  .chat, .chat.first-chat { grid-template-rows:minmax(0,1fr); padding-top:3px; }
  .chat .chat-main { grid-row:1; }
  .chat.settings-open { grid-template-rows:auto minmax(0,1fr); }
  .chat.settings-open .chat-main { grid-row:2; }
  .conversation-shell.keyboard-open .chat.settings-open { grid-template-rows:minmax(0,1fr); }
  .conversation-shell.keyboard-open .chat.settings-open .chat-main { grid-row:1; }
}
</style>
