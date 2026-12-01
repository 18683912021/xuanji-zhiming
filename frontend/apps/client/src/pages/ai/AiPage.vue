<script setup lang="ts">
import { restorePageViewport, useListViewport } from '../../shared/listViewport'
import { refreshBenefits } from '../../features/commerce/benefits'
import { benefitDestination } from '../../features/commerce/benefitFlow'
import AllowanceNotice from '../../features/commerce/AllowanceNotice.vue'
import { computed, nextTick, onBeforeMount, onMounted, onUnmounted, ref, toRef, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import ArtworkThumbnail from '../../components/ArtworkThumbnail.vue'
import PrivateRolePanel from '../../features/ai/PrivateRolePanel.vue'
import { refreshPrivateRoles } from '../../features/ai/privateRoles'
import AppShell from '../../components/AppShell.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import SectionHeading from '../../components/SectionHeading.vue'
import { holdLoginDraft, takeLoginDraft } from '../../features/account/authFlow'
import { account, savedProfiles } from '../../features/account/state'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import { ApiError, accountStore, api, apiMessage, identity, live, requestId, restoreIdentity, type StreamHandle } from '../../shared/api'
import { cloudRole, getRemoteTurn, getTurnCitation, hydrateConversation, newRemoteSession, olderRemoteTurns, refreshAgentRoles, remoteRoles, removeRemoteSession, roleKinds, searchConversations, sendRemoteTurn, stopRemoteTurn, updateRemoteSession } from '../../features/ai/remote'
import ReportCenter from '../../features/ai/ReportCenter.vue'
import { hydrateReport, refreshReports } from '../../features/ai/reports'
import { fetchReading, readings, refreshReadings } from '../../features/divination/records'
import {
  credits,
  firstConversation,
  mockReply,
  newSession,
  profileContext,
  questionUsesReading,
  readingContext,
  remaining,
  reportContext,
  reports,
  roleForReading,
  roles,
  sessions,
  updateSession,
  type Citation,
  type Context,
  type Message,
  type Role,
  type Session,
} from '../../features/ai/state'
import { confirmAction, destination, go, toast, type Query } from '../../shared/navigation'
import { displayDate, makeId } from '../../shared/storage'
import { rolePortrait, silkTexture } from '../../shared/artwork'
import { concernReturn, findConcern } from '../../features/catalog/concerns'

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
const props = withDefaults(defineProps<{ query?: Query; entering?: boolean }>(), { query: () => ({}), entering: true })
const query = toRef(props, 'query')
const view = computed(() => (query.value.view && Object.prototype.hasOwnProperty.call(titles, query.value.view) ? query.value.view : 'index'))
const sourceConcern = computed(() => concernReturn(query.value))
const roleId = ref('astrologer')
const sourceId = ref('')
const profileId = ref('')
const reportId = ref('')
const { listViewport, rememberViewport } = useListViewport()
const search = ref('')
const input = ref('')
const chatDrafts = accountStore<Record<string, string>>('chat-drafts', {})
const promptPage = ref(0)
const creating = ref(false)
const firstFocus = ref(false)
const firstSettings = ref<'role' | 'source'>()
const firstChatDraft = ref('')
const rename = ref('')
const renaming = ref(false)
const changeContext = ref(false)
const pending = ref(false)
const loadingHistory = ref(false)
const error = ref('')
const status = ref('')
const localCredit = computed(() => remaining.value.ai)
const role = computed(() => roles.value.find((item) => item.id === (query.value.id || roleId.value)))
const roleParticipation = ref<Partial<Record<string, number>>>({})
const cachedSession = computed(() => sessions.state.value.find((item) => item.id === query.value.id))
const verifiedChat = ref<{ id: string; owner: string }>()
const chatOffline = ref(false)
const session = computed(() => {
  const item = cachedSession.value
  if (!item?.online || (verifiedChat.value?.id === item.id && verifiedChat.value.owner === identity.value?.id)) return item
})
watch(() => session.value?.id, id => {
  if (view.value === 'chat') input.value = id ? chatDrafts.state.value[id] || '' : ''
})
watch(input, value => {
  const id = view.value === 'chat' && session.value?.id
  if (!id || (chatDrafts.state.value[id] || '') === value) return
  const next = { ...chatDrafts.state.value }
  if (value.trim()) next[id] = value
  else delete next[id]
  chatDrafts.write(next)
})
const visibleCitation = ref<Citation>()
const activation = ref(0)
const citationError = ref('')
const citationLoading = ref(false)
const citationAuthorized = ref(false)
let citationRequest = 0
const selectedDomain = computed(() => roles.value.find(item => item.id === roleId.value)?.domain || roleId.value)
const selectedRole = computed(() => remoteRoles.value[selectedDomain.value])
const rosterUnavailable = computed(() => Object.keys(remoteRoles.value).length > 0
  && Object.values(remoteRoles.value).every(item => !item.model_available))
const chatRole = computed(() => remoteRoles.value[session.value?.roleSnapshot?.domain || session.value?.roleId || ''])
const citationTarget = computed(() => {
  const ids = visibleCitation.value
  const id = ids?.reading_id || (ids?.id.match(/^[0-9a-f-]{36}$/i) ? ids.id : undefined)
  return id ? destination('account', 'result', { id }) : undefined
})
function unlinkedCitations(message: Message) {
  const used = new Set(message.points?.flatMap(point => point.source_ids))
  return message.citations?.filter(cite => !used.has(cite.id)) || []
}
const chatOptionsOpen = ref(false)
const isMember = computed(() => !!identity.value && !identity.value.is_guest)
const activeTurn = computed(() => session.value?.messages.find(item => item.status === 'running' || item.status === 'sending'))
const stopping = ref(false)
const chatBusy = computed(() => pending.value || stopping.value || !!activeTurn.value)
const archive = ref(false)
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

const followLatest = ref(true)
const newReply = ref(false)
const loadingOlder = ref(false)
const scrollTarget = ref('')
const transcriptTop = ref<number>()
let previousScroll = 0
let transcriptBeforeHide: number | undefined
let historyPageTop: number | undefined
let rosterPageTop: number | undefined
function jumpToLatest() {
  followLatest.value = true
  newReply.value = false
  scrollTarget.value = scrollTarget.value === 'chat-end-a' ? 'chat-end-b' : 'chat-end-a'
}
function reachedLatest() {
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
onMounted(() => { if (view.value === 'chat') jumpToLatest() })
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
const selectedContext = computed(
  () => reportContext(reportId.value) || readingContext(sourceId.value) || profileContext(profileId.value),
)
const promptRole = computed(() => view.value === 'chat' ? sessionRole.value : roles.value.find(item => item.id === roleId.value))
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
const hasMoreExamples = computed(() => !promptRole.value?.privateRole || (promptRole.value?.questions.length || 0) > 2)
const loadedReport = computed(() => reports.state.value.find(report => report.id === reportId.value))
const currentSourceId = computed(() => loadedReport.value?.source?.id || sourceId.value)
const missingContext = computed(() => Boolean((sourceId.value || reportId.value || profileId.value) && !selectedContext.value))
const cloudContext = computed(() => view.value === 'chat' ? Boolean(session.value?.online) : cloudRole(selectedDomain.value))
const columnSource = computed(() => [
  { value: '', label: '不关联体验' },
  ...readings.state.value.filter((item) => !cloudContext.value
    || item.online && roleKinds(view.value === 'chat' ? sessionRole.value?.domain || session.value?.roleId : selectedDomain.value).includes(item.kind)).map((item) => ({
    value: item.id,
    label: item.title + ' · ' + displayDate(item.date),
  })),
])
const columnReport = computed(() => [
  { value: '', label: '不关联报告' },
  ...reports.state.value.filter(item => !cloudContext.value || (item.source || item.sourceMeta)
    && roleKinds(selectedDomain.value).includes((item.source || item.sourceMeta)?.kind || ''))
    .map((item) => ({ value: item.id, label: item.title })),
])
const attachedReading = computed(() => currentSourceId.value && readingContext(currentSourceId.value))
const canStartChat = computed(() => !!input.value.trim() && !creating.value && !loadingHistory.value
  && (!!promptRole.value || (!isMember.value && live)) && !(isMember.value && selectedRole.value?.model_available === false))
const canPickSource = computed(() => !live || isMember.value)
watch(firstSettings, value => {
  if (value === 'source' && view.value === 'new' && isMember.value) void refreshReports().catch(() => undefined)
})
function portrait(item: Role) {
  return rolePortrait(item.portrait || item.id)
}
function focusFirst(question: string) {
  input.value = question
  firstFocus.value = true
}
function clearFirstContext() {
  sourceId.value = ''
  profileId.value = ''
  reportId.value = ''
  error.value = ''
}
const roleOptions = computed(() => roles.value.map((item) => ({ value: item.id, label: item.name })))
let onlineRun: StreamHandle | undefined
let timer: ReturnType<typeof setTimeout> | undefined
let run: { sessionId: string; message: Message; history: Message[]; role?: Role } | undefined

onBeforeMount(() => {
  if (view.value === 'new') {
    const draft = takeLoginDraft(query.value.resume)
    if (draft?.kind === 'ai-first') input.value = draft.text
  }
  if (view.value === 'chat' && query.value.firstDream === '1') {
    const draft = takeLoginDraft(query.value.resume)
    if (draft?.kind === 'ai-first') firstChatDraft.value = draft.text
  }
  sourceId.value = query.value.source || ''
  profileId.value = query.value.profile || ''
  reportId.value = query.value.report || ''
  roleId.value =
    query.value.role || roleForReading(readings.state.value.find((item) => item.id === sourceId.value)?.kind)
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
  chatOffline.value = false
  citationRequest++
  visibleCitation.value = undefined
  closeStream()
  stopping.value = false
  followLatest.value = true
  newReply.value = false
  changeContext.value = false
  error.value = ''
  status.value = ''
  historyRequest++
  historyIds.value = undefined
  moreHistory.value = false
  if (active) void loadOnlineData()
})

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
    if (['index', 'role', 'custom', 'role-edit', 'new', 'chat'].includes(view.value)) {
      await refreshPrivateRoles().catch(cause => { if (generation === loadGeneration) error.value = apiMessage(cause) })
    }
    if (generation !== loadGeneration) return
    if (view.value === 'chat' && query.value.id) {
      const id = query.value.id
      const owner = identity.value?.id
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
      if (generation !== loadGeneration || query.value.id !== id || identity.value?.id !== owner) return
      if (loaded && owner) verifiedChat.value = { id, owner }
      await nextTick()
      const current = session.value
      if (query.value.message && current?.messages.some(message => message.id === query.value.message)) {
        followLatest.value = false
        scrollTarget.value = 'turn-' + query.value.message
      }
      if (active && query.value.firstDream === '1' && current?.readingId
        && (current.roleSnapshot?.domain || current.roleId) === 'dream' && !current.messages.length && !input.value) {
        input.value = firstChatDraft.value || '请根据我核对过的片段，整理这段梦境，并给我一个可继续反思的问题。'
      }
    }
    else if (view.value === 'history') await loadHistory()
    else if (view.value === 'new') {
      await refreshReadings()
      if (reportId.value && live && isMember.value) await hydrateReport(reportId.value)
      if (currentSourceId.value && live && identity.value) {
        const data = readings.state.value.find(item => item.id === currentSourceId.value && !item.summaryOnly)
          || await fetchReading(currentSourceId.value)
        if (generation === loadGeneration && data && !query.value.role) {
          roleId.value = reportId.value && roleKinds('report').includes(data.kind) ? 'report' : roleForReading(data.kind)
        }
      }
    }
  } catch (cause) {
    if (generation === loadGeneration) error.value = apiMessage(cause)
  } finally {
    if (generation !== loadGeneration) return
    if (view.value === 'chat' && session.value?.context?.kind === 'reading') {
      sourceId.value = session.value.context.id
    }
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
  const offset = append ? historyIds.value?.length || 0 : 0
  try {
    const found = await searchConversations(archive.value, search.value.trim(), offset, historyPageSize)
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
  historyRequest++
  historyIds.value = undefined
  moreHistory.value = false
  clearTimeout(historyDelay)
  historyDelay = setTimeout(() => { void loadHistory() }, 220)
})

function chooseContext(kind: 'reading' | 'profile' | 'report', value: string) {
  error.value = ''
  if (kind === 'reading') {
    sourceId.value = value
    if (value) {
      profileId.value = ''
      reportId.value = ''
    }
  } else if (kind === 'profile') {
    profileId.value = value
    if (value) {
      sourceId.value = ''
      reportId.value = ''
    }
  } else {
    reportId.value = value
    if (value) {
      sourceId.value = ''
      profileId.value = ''
      if (live) void hydrateReport(value).catch(cause => { error.value = apiMessage(cause) })
    }
  }
}
async function openNew() {
  if (!canStartChat.value) return
  const question = input.value.trim()
  const selected = roles.value.find((item) => item.id === roleId.value)
  if (live ? !isMember.value : !account.state.value) {
    go(
      destination('login', undefined, {
        next: 'ai',
        nextView: 'new',
        resume: holdLoginDraft({ kind: 'ai-first', text: question }),
        role: roleId.value,
        source: sourceId.value,
        profile: profileId.value,
        report: reportId.value,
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
    if (missingContext.value) {
      error.value = '当前资料不可用。请选择可访问的资料，或清空关联后继续。'
      firstSettings.value = 'source'
      return
    }
    const domain = selected.domain || selected.id
    const readingId = currentSourceId.value
    const reading = readings.state.value.find(item => item.id === readingId)
    const online = cloudRole(domain)
    if (online && selectedContext.value && (!reading?.online || !roleKinds(domain).includes(reading.kind))) {
      error.value = '请选择此角色支持的已同步体验，或清空关联资料。'
      firstSettings.value = 'source'
      return
    }
    if (online && domain === 'dream' && reading?.kind === 'dream') {
      return void go(destination('account', 'result', {
        id: reading.id, resume: 'dream-review', role: selected.id,
        draft: holdLoginDraft({ kind: 'ai-first', text: question }),
      }))
    }
    if (!online && !remaining.value.ai) {
      error.value = '今日体验次数已用完。明天可以继续。'
      return
    }
    const intent = { role: selected.id, source: sourceId.value, profile: profileId.value, report: reportId.value, question }
    const prior = firstConversation.state.value
    const attempt = prior && prior.role === intent.role && prior.source === intent.source && prior.profile === intent.profile
      && prior.report === intent.report && prior.question === question ? prior : { ...intent, key: requestId() }
    if (!firstConversation.write(attempt)) {
      error.value = '首句保存失败，请检查本机存储。'
      return
    }
    const item = online ? await newRemoteSession(selected, readingId || undefined, undefined, attempt.key)
      : sessions.state.value.find(session => session.id === attempt.conversationId) || newSession(selected, selectedContext.value)
    if (identity.value?.id !== owner || !item) return
    if (!firstConversation.write({ ...attempt, conversationId: item.id })) {
      error.value = '对话续接信息保存失败，请检查本机存储后重试。'
      return
    }
    if (active) await go(destination('ai', 'chat', { id: item.id }), 'replace')
  } catch (cause) {
    if (identity.value?.id === owner) {
      error.value = apiMessage(cause)
      if (cause instanceof ApiError && cause.code === 'private_role_version_changed')
        await refreshPrivateRoles().catch(() => undefined)
    }
  } finally {
    creating.value = false
  }
}

const turnErrors: Record<string, string> = {
  model_timeout: '生成超时，可以重试。',
  model_unverified: '本轮回答的依据未通过核对。可以重试或查看原始记录。',
  model_limit: '本轮超出分析范围。可以缩小问题后再试。',
  quota_exhausted: '今日额度已用完，恢复后可重试。',
  quota_all_reserved: '额度暂被正在生成的请求占用，稍后可重试。',
  model_not_configured: '模型暂不可用，仍可回看已完成的消息。',
  model_failed: '模型连接中断，可以重试这条问题。',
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
    if (result.status !== 'running') refreshBenefits()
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

async function beginRemote(current: Session, question: string, retryId?: string, firstKey?: string) {
  const previous = current.messages.find(item => item.id === retryId)
  const message: Message = {
    id: previous?.id || firstKey || requestId(), question, status: 'sending', context: previous ? previous.context : current.context,
    remote: previous?.remote,
    task: previous?.task || (current.readingId || current.context || questionUsesReading(question) ? 'reading' : 'general'),
  }
  if (!storeMessage(current.id, message)) { error.value = '消息保存失败，请检查本机存储。'; return }
  if (firstKey && firstConversation.state.value?.key === firstKey) firstConversation.write(null)
  pending.value = true
  input.value = ''
  error.value = ''
  status.value = '正在提交消息…'
  let handle: StreamHandle | undefined
  const owner = identity.value?.id
  try {
    handle = sendRemoteTurn(current, message, (_event, reply) => {
      if (onlineRun !== handle) return
      storeMessage(current.id, reply)
      refreshBenefits()
      status.value = ''
    })
    onlineRun = handle
    await handle.done
  } catch (cause) {
    if (onlineRun !== handle || identity.value?.id !== owner) return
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
  if (!current || !text || chatBusy.value || current.archived) return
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
  status.value = '正在读取当前资料并整理示例解读…'
  input.value = ''
  const old = retryId && current.messages.find((item) => item.id === retryId)
  const context = old ? old.context : current.context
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
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return displayDate(value)
  return displayDate(value) + ' ' + String(date.getHours()).padStart(2, '0') + ':' + String(date.getMinutes()).padStart(2, '0')
}
function attachContext() {
  const current = session.value
  if (!current || chatBusy.value) return
  const next = selectedContext.value
  confirmAction('更新关联资料', '新消息将使用选中的资料，历史回答保留原来的引用。', async () => {
    try {
      if (current.online) await updateRemoteSession(current, { reading_id: sourceId.value || null })
      else updateSession(current.id, { context: next })
      changeContext.value = false
    } catch (cause) {
      error.value = apiMessage(cause)
    }
  })
}
function removeSession(itemId: string) {
  const item = sessions.state.value.find((entry) => entry.id === itemId)
  confirmAction('删除对话', '删除当前会话及其中的消息。', async () => {
    try {
      if (item?.online) await removeRemoteSession(itemId)
      else sessions.write(sessions.state.value.filter((entry) => entry.id !== itemId))
      if (view.value === 'chat') go(destination('ai', 'history'), 'replace')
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
    :class="{ 'ai-first-shell': view === 'new' }"
    :entering="entering"
    section="ai"
    :back-label="sourceConcern ? '返回' + findConcern(query.topic)?.title : view === 'chat' ? '返回历史对话' : view === 'report' ? '返回我的报告' : view === 'preview' ? '返回报告目录' : '返回 AI 对话'"
    :back-to="sourceConcern || destination('ai', view === 'chat' ? 'history' : view === 'report' ? 'my-reports' : view === 'preview' ? 'reports' : undefined,
      view === 'preview' ? { topic: query.topic, category: query.category } : undefined)"
    :title="['chat', 'reports', 'preview', 'report'].includes(view) ? undefined : titles[view]"
    :detail="view !== 'index'"
    :conversation="view === 'new' || (view === 'chat' && !!session)"
  >
    <view class="content-width stack" :class="{ 'conversation-content': view === 'new' || (view === 'chat' && session) }">
      <template v-if="view === 'index'">
        <view class="section-heading"><text class="section-title">选择 AI 角色</text></view>
        <view class="role-shortcuts">
          <NavLink class="link" :to="destination('ai', 'history')">历史对话</NavLink>
          <NavLink class="link" :to="destination('ai', 'custom')">私有角色</NavLink>
          <NavLink class="link" :to="destination('ai', 'reports')">深度报告</NavLink>
          <NavLink class="link" :to="destination('social', 'messages')">真人私聊</NavLink>
        </view>
        <text v-if="rosterUnavailable" class="notice" role="status">模型暂不可用，可回看历史对话。</text>
        <view class="role-roster" ref="listViewport" @click.capture="rememberViewport">
          <view v-for="(item, index) in roles" :key="item.id" class="panel role-card">
            <NavLink class="role-portrait" :aria-label="'查看' + item.name + '的角色背景'" :to="destination('ai', 'role', { id: item.id })">
              <ArtworkThumbnail round class="role-icon" :src="portrait(item)" :eager="index === 0"><AppIcon :glyph="item.glyph" /></ArtworkThumbnail>
            </NavLink>
            <NavLink class="role-open" :to="destination('ai', 'new', { role: item.id })">
              <view class="role-line"><text class="panel-head">{{ item.name }}</text><text v-if="item.privateRole" class="gold small">私有 AI 角色</text></view>
              <text class="muted">{{ item.specialty }}</text>
              <text class="role-opening">{{ item.opening }}</text>
              <text v-if="!item.privateRole && roleParticipation[item.id]" class="muted small">截至目前，已有 {{ roleParticipation[item.id] }} 人聊过</text>
            </NavLink>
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
          <view class="actions">
            <NavLink class="btn primary" :to="destination('ai', 'new', { role: role.id })">开始对话</NavLink>
            <NavLink v-if="role.privateRole" class="btn" :to="destination('ai', 'role-edit', { id: role.id })">编辑私有角色</NavLink>
          </view>
          <text v-if="!role.privateRole && roleParticipation[role.id]" class="muted small">截至目前，已有 {{ roleParticipation[role.id] }} 人聊过</text>
        </template>
        <text v-else-if="loadingHistory" class="muted" role="status">正在读取角色…</text>
        <template v-else>
          <text class="muted">这个角色已不可用。</text>
          <NavLink v-if="live && !isMember" class="link" :to="destination('login', undefined, { next: 'ai', nextView: 'role', id: query.id })">登录查看自己的角色</NavLink>
        </template>
      </view>
      <template v-else-if="view === 'history'">
        <view class="actions">
          <NavLink class="btn primary" :to="destination('ai', 'new')">新建对话</NavLink>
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
          <view v-for="item in history" :key="item.id" class="row">
            <NavLink class="history-chat-link" :to="destination('ai', 'chat', { id: item.id })"
              ><text class="block">{{ item.title }}</text
              ><text class="history-activity muted small"><text>{{ item.roleName }}</text>
                <text v-if="lastActivity(item)" class="history-summary">{{ lastActivity(item) }}</text>
                <text>{{ activityTime(item.updated) }}</text></text></NavLink
            >
            <view class="chips">
              <button class="link" @tap="archiveSession(item)">{{ item.archived ? '恢复' : '归档' }}</button>
              <button class="link" @tap="removeSession(item.id)">删除</button>
            </view>
          </view>
          <text v-if="historyLoading" role="status" class="muted">正在同步对话…</text>
          <button v-else-if="moreHistory" class="btn" @tap="loadHistory(true)">加载更多</button>
        </view>
      </template>
      <template v-else-if="view === 'new'">
        <view class="workspace chat first-chat">
          <view class="chat-heading first-heading">
            <view class="role-line">
              <ArtworkThumbnail v-if="promptRole" round eager class="chat-role-icon role-icon" :src="portrait(promptRole)"><AppIcon :glyph="promptRole.glyph" /></ArtworkThumbnail>
              <view><text class="panel-head block">{{ promptRole?.name || '对话' }}</text><text class="gold small">{{ promptRole?.privateRole ? '私有 AI 角色' : 'AI 角色' }}</text></view>
            </view>
            <button class="btn first-action" :disabled="creating" @tap="firstSettings = 'role'">换角色</button>
          </view>
          <view class="panel chat-main">
            <image class="chat-texture" aria-hidden="true" :src="silkTexture" mode="aspectFill" />
            <view v-if="sourceId || profileId || reportId" class="first-source">
              <button class="chip source-caption" :disabled="creating" @tap="firstSettings = 'source'">
                {{ selectedContext ? '来源 · ' + selectedContext.title : !canPickSource ? '登录后核对所带资料' : loadingHistory ? '正在读取来源…' : '所带资料暂不可读取' }}
              </button>
              <button class="link first-action" :disabled="creating" @tap="firstSettings = 'source'">更换</button>
            </view>
            <scroll-view scroll-y class="chat-transcript">
              <view class="first-examples stack">
                <text v-if="firstOpening" class="bubble response">{{ firstOpening }}</text>
                <text v-else-if="loadingHistory" class="muted" role="status">正在读取角色…</text>
                <text v-else class="muted">{{ isMember ? '这个角色已不可用，请换一个角色。' : '登录后可查看自己的私有角色。' }}</text>
                <view v-if="examplePrompts.length" class="first-suggestions">
                  <button v-for="question in examplePrompts" :key="question" class="chip" :disabled="creating" @tap="focusFirst(question)">{{ question }}</button>
                  <button v-if="hasMoreExamples" class="link first-action" @tap="promptPage++">换一组问题</button>
                </view>
              </view>
            </scroll-view>
            <view class="chat-compose">
              <NavLink v-if="cloudContext" class="link first-action" :to="benefitDestination('new', roleId, sourceId || undefined, { profile: profileId || undefined, report: reportId || undefined })">查看 AI 额度</NavLink>
              <text v-if="selectedRole?.model_available === false" class="muted small" role="status">模型暂不可用，可回看历史对话。</text>
              <view v-if="!sourceId && !profileId && !reportId" class="first-source">
                <button class="link first-action" :disabled="creating" @tap="firstSettings = 'source'">{{ questionUsesReading(input) ? '选择这次要用的资料' : '关联资料' }}</button>
              </view>
              <text v-if="error && firstSettings !== 'source'" class="error small" role="alert">{{ error }}</text>
              <view class="compose-entry">
                <textarea v-model="input" :focus="firstFocus" :adjust-position="false" :disabled="creating" class="field area" maxlength="1500"
                  placeholder="写下第一句话" aria-label="第一句想问什么？" @blur="firstFocus = false" />
                <button class="btn primary" :disabled="!canStartChat" @tap="openNew">{{ creating ? '正在开聊…' : live && !isMember ? '登录后发送' : '发送' }}</button>
              </view>
            </view>
          </view>
        </view>
        <DetailDialog v-if="firstSettings === 'role'" title="选择 AI 角色" return-label="返回对话" @close="firstSettings = undefined">
          <SelectField v-model="roleId" label="角色" :options="roleOptions" />
          <button class="btn primary" @tap="firstSettings = undefined">确认角色</button>
        </DetailDialog>
        <DetailDialog v-if="firstSettings === 'source'" title="本轮关联资料" return-label="返回对话" @close="firstSettings = undefined">
          <view class="stack">
            <view v-if="selectedContext" class="notice stack">
              <text>{{ selectedContext.title }}</text>
              <NavLink class="link" :to="selectedContext.to">打开{{ selectedContext.kind === 'report' ? '报告' : '来源' }}</NavLink>
              <NavLink v-if="reportId && attachedReading" class="link" :to="attachedReading.to">核对报告的原始体验</NavLink>
              <text v-if="reportId && cloudContext" class="muted small">请指出想核对的章节或原句，回答会引用所带体验。</text>
            </view>
            <text v-if="!canPickSource" class="muted">登录后可以选择自己的资料。首句和已选来源会一起保留。</text>
            <template v-else>
              <SelectField :model-value="sourceId" label="关联体验" :options="columnSource" @update:model-value="chooseContext('reading', $event)" />
              <BirthProfilePicker v-if="!cloudContext && savedProfiles.length" :model-value="profileId" label="关联档案"
                :items="savedProfiles" clearable @update:model-value="chooseContext('profile', $event)" />
              <SelectField v-if="columnReport.length > 1" :model-value="reportId" label="关联报告" :options="columnReport" @update:model-value="chooseContext('report', $event)" />
              <text v-if="columnSource.length === 1 && columnReport.length === 1" class="muted small">找不到该角色可读取的体验。可以先发一句，也可以从已有体验结果进入。</text>
              <button v-if="sourceId || profileId || reportId" class="link first-action" @tap="clearFirstContext">清空关联资料</button>
            </template>
            <text v-if="error" class="error small" role="alert">{{ error }}</text>
            <button class="btn primary" @tap="firstSettings = undefined">返回输入</button>
          </view>
        </DetailDialog>
      </template>
      <template v-else-if="view === 'chat'">
        <view v-if="!session" class="panel muted"
          >{{ loadingHistory ? '正在读取会话…' : error || '找不到这份会话。' }}<NavLink class="link" :to="destination('ai', 'history')"
            >回到历史对话</NavLink
          ></view
        >
        <NavLink v-if="!session && live && !isMember && !loadingHistory" class="btn" :to="destination('login', undefined, { next: 'ai', nextView: 'chat', id: query.id })">登录后继续此对话</NavLink>
        <view v-if="session" class="workspace chat">
          <view class="chat-heading">
            <view class="chat-identity">
              <text class="panel-head">{{ session.title }}</text>
              <view class="chat-origin small muted"><text class="chat-origin-role">{{ session.roleName }}</text>
                <NavLink v-if="session.context" class="link chat-source-name" :to="session.context.to">{{ session.context.title }}</NavLink>
                <text v-else-if="session.readingId || session.dreamSourceRemoved">关联资料暂不可读取</text>
              </view>
            </view>
            <button class="btn chat-settings-toggle" :aria-expanded="chatOptionsOpen" @tap="chatOptionsOpen = !chatOptionsOpen">{{ chatOptionsOpen ? '收起设置' : '会话设置' }}</button>
          </view>
          <view class="panel stack chat-options" :class="{ open: chatOptionsOpen }">
            <ArtworkThumbnail round class="chat-role-icon role-icon" :class="'chat-role-' + (sessionRole?.domain || session.roleId)"
              :src="rolePortrait(session.roleId, sessionRole?.privateRole)">
              <AppIcon :glyph="sessionRole?.glyph || '✦'" />
            </ArtworkThumbnail>
            <text class="panel-head">{{ session.roleName }}</text
            ><text class="muted">{{ session.online ? '云端对话' : '今日体验剩余 ' + localCredit + ' 次' }}</text>
            <text v-if="session.roleSnapshot?.version" class="muted small">会话角色 · 第 {{ session.roleSnapshot.version }} 版</text>
            <NavLink v-if="session.context" class="row-link" :to="session.context.to"
              ><text>{{ session.context.title }}</text
              ><text class="gold">来源</text></NavLink
            >
            <button class="btn" :disabled="chatBusy" @tap="changeContext = !changeContext">关联资料</button>
            <view v-if="changeContext" class="stack">
              <text class="muted small">更新后，新问题将使用新资料。历史回答保留原引用。</text>
              <SelectField
                :model-value="sourceId"
                label="选择体验"
                :options="columnSource"
                @update:model-value="chooseContext('reading', $event)"
              />
              <BirthProfilePicker
                :model-value="profileId"
                v-if="!cloudContext && savedProfiles.length" label="选择档案"
                :items="savedProfiles" clearable
                @update:model-value="chooseContext('profile', $event)"
              />
              <SelectField
                :model-value="reportId"
                v-if="!cloudContext" label="选择报告"
                :options="columnReport"
                @update:model-value="chooseContext('report', $event)"
              />
              <button class="btn primary" @tap="attachContext">确认更新</button></view
            >
            <NavLink
              class="btn"
              :to="
                session.roleId === 'dream' && session.context?.kind === 'reading'
                  ? destination('account', 'result', { id: session.context.id, resume: 'dream-review' })
                  : destination('ai', 'new', {
                  role: sessionRoleAvailable ? session.roleId : session.roleSnapshot?.domain,
                  source: session.context?.kind === 'reading' ? session.context.id : undefined,
                  profile: session.context?.kind === 'profile' ? session.context.id : undefined,
                  report: session.context?.kind === 'report' ? session.context.id : undefined,
                })
              "
              >{{ session.roleId === 'dream' && session.context ? '调整线索并新开对话'
                : session.roleSnapshot && !sessionRoleAvailable ? '用同领域的系统角色新开' : '开启独立会话' }}</NavLink
            >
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
          <view class="panel chat-main">
            <image class="chat-texture" :src="silkTexture" mode="aspectFill" aria-hidden="true" />
            <scroll-view scroll-y class="chat-transcript" :scroll-into-view="scrollTarget" :scroll-top="transcriptTop"
              :lower-threshold="28" @scroll="onMessagesScroll" @scrolltolower="reachedLatest">
              <view class="stack">
            <text v-if="!session.online" class="notice">本机示例对话</text>
            <text v-if="chatOffline" class="notice">暂时无法同步，正在显示当前账号已读取的会话。</text>
            <text v-if="session.dreamSourceRemoved" class="notice">原梦境记录已删除。已保存的对话可继续回看。</text>
            <text v-else-if="chatRole?.model_available === false" class="notice">模型暂不可用。可打开关联记录和历史依据。</text>
            <text v-if="!session.messages.length" class="muted">{{ sessionRole?.opening }}</text>
            <button v-if="session.hasOlder" class="link" :disabled="loadingOlder" @tap="loadOlder">加载更早的消息</button>
            <view v-for="message in session.messages" :key="message.id" :id="'turn-' + message.id" class="stack message-pair">
              <text class="bubble question">{{ message.question }}</text>
              <view v-if="message.answer" class="bubble response"
                ><text>{{ message.answer }}</text>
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
                <button v-if="message.followUp" class="link agent-follow-up" :disabled="pending" @tap="input = message.followUp || ''">{{ message.followUp }}</button>
                <button v-if="message.needsInput" class="link" @tap="chatOptionsOpen = true; changeContext = true">选择作为依据的体验</button>
                <NavLink v-if="message.context && !message.citations?.length" class="link block" :to="message.context.to"
                  >依据 · {{ message.context.evidence?.title || message.context.title }}</NavLink
                ></view
              >
              <view v-else class="stack">
                <text class="muted small" aria-live="polite">{{ message.status === 'running' ? '正在生成' : message.status === 'sending' ? '等待服务器确认'
                  : message.status === 'stopped' ? '已停止' : message.status === 'unconfirmed' ? '服务器尚未收到此消息'
                  : turnErrors[message.errorCode || ''] || '本轮未完成' }}</text>
                <button v-if="!chatBusy && !session.archived" class="link" @tap="begin(message.question, message.id)">重试这条问题</button>
              </view>
            </view>
            <view v-if="!session.messages.length" class="chips"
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
              <AllowanceNotice v-if="session.online" class="chat-allowance" kind="ai" :to="benefitDestination('chat', session.id)"
                description="回复成功保存后计 1 次，停止或失败会释放暂占次数。" />
              <button v-if="!followLatest" class="link chat-latest" aria-live="polite" @tap="jumpToLatest">{{ newReply ? '有新回复，查看最新消息' : '回到最新消息' }}</button>
              <text v-if="status" class="muted small" role="status">{{ status }}</text>
              <text v-if="error" class="error">{{ error }}</text>
              <view v-if="session.archived" class="actions">
                <text class="muted small">会话已归档</text>
                <button class="btn" @tap="archiveSession(session)">恢复并继续</button>
              </view>
              <view v-else class="compose-entry">
                <textarea v-model="input" class="field area" maxlength="1500" :adjust-position="false"
                  :placeholder="session.messages.length ? '写下想追问的内容' : '写下第一句问题'"
                  :aria-label="session.messages.length ? '写下想追问的内容' : '写下第一句问题'" />
                <button class="btn primary" role="button" tabindex="0" :disabled="chatBusy || !input.trim()"
                  @tap="begin(input)" @keydown.enter.prevent="begin(input)" @keydown.space.prevent="begin(input)">发送</button>
              </view>
              <button v-if="activeTurn?.attempt || (!session.online && pending)" class="btn stop-turn" :disabled="stopping" @tap="stopRun">{{ stopping ? '正在停止…' : '停止生成' }}</button>
            </view>
          </view>
        </view>
      </template>
      <PrivateRolePanel v-else-if="view === 'custom' || view === 'role-edit'" :editing="view === 'role-edit'"
        :role-id="query.id" :loading="loadingHistory" />
      <ReportCenter v-else-if="['reports', 'preview', 'report', 'my-reports'].includes(view)"
        :key="[view, query.id, query.source, query.topic].join(':')" :view="view" :query="query" :activation="activation" />
    </view>
    <DetailDialog v-if="visibleCitation" :title="visibleCitation.title" :category="citationTarget ? '原始快照依据' : '知识条目'"
      return-label="返回这条消息" @close="closeCitation">
      <view class="stack">
        <text v-if="visibleCitation.excerpt" class="agent-excerpt" selectable>{{ visibleCitation.excerpt }}</text>
        <text class="muted small">{{ visibleCitation.source }} · {{ visibleCitation.version }}</text>
        <text v-if="visibleCitation.method" class="muted small">{{ visibleCitation.method }}</text>
        <button v-if="citationTarget && citationAuthorized" class="btn" @tap="openCitationSource">打开原始记录</button>
        <text v-if="citationLoading" class="muted small" role="status">正在核对原始依据…</text>
        <text v-if="citationError" class="muted small" role="status">{{ citationError }}</text>
      </view>
    </DetailDialog>
  </AppShell>
</template>
<style scoped>
.agent-point { display:grid; gap:6px; margin-top:10px; padding-top:8px; border-top:1px solid #d6b66c35; }
.agent-sources,.agent-follow-up { margin-top:10px; }
.agent-citation { max-width:100%; margin-inline:0; white-space:normal; text-align:left; }
.agent-excerpt { white-space:pre-line; overflow-wrap:anywhere; }
.role-icon :deep(.app-icon) { width:26px; height:26px; }
.history-chat-link { min-width:0; flex:1; }
.history-activity { display:flex; flex-wrap:wrap; align-items:baseline; gap:4px 8px; }
.history-summary { flex:1; min-width:60px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.role-shortcuts, .role-line { display:flex; align-items:center; flex-wrap:wrap; gap:8px 16px; }
.role-shortcuts .link, .first-action { min-height:44px; display:inline-flex; align-items:center; }
.role-roster { display:grid; gap:10px; }
.role-card {
  display:grid;
  grid-template-columns:auto minmax(0,1fr);
  align-items:stretch;
  padding:0;
  background:
    radial-gradient(ellipse at 24% 18%, #63457957, #21152f00 72%), linear-gradient(140deg, #2b1c38, #1d1429);
}
.chat { height: calc(100vh - var(--shell-header-height) - var(--shell-bottom-inset) - var(--page-return-height, 0px) - 14px); height: calc(100dvh - var(--shell-header-height) - var(--shell-bottom-inset) - var(--page-return-height, 0px) - 14px); min-height: 250px; grid-template-rows: auto minmax(0,1fr); align-items: stretch; }
.chat-heading { grid-column: 1/-1; min-width: 0; display: flex; align-items: center; justify-content: space-between; padding: 10px 0 0; gap: 12px; }
.chat-heading .panel-head { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.role-portrait { display:grid; align-content:center; padding:10px 4px 10px 12px; }
.role-open { display:grid; align-content:center; gap:4px; padding:12px; overflow-wrap:anywhere; }
.role-opening { color:#f1dfbf; }
.chat.first-chat { grid-template-columns:minmax(0,1fr); width:100%; max-width:760px; margin-inline:auto; }
.chat-heading.first-heading { padding:3px 0 5px; }
.first-examples { gap:10px; padding:2px 0; }
.first-examples .response { justify-self:start; }
.first-suggestions { display:flex; align-items:center; flex-wrap:wrap; gap:4px 8px; }
.first-suggestions .chip { min-height:44px; text-align:left; white-space:normal; }
.first-source { display:flex; min-width:0; align-items:center; gap:8px; }
.first-source .source-caption { min-width:0; min-height:44px; overflow:hidden; white-space:nowrap; text-overflow:ellipsis; text-align:left; }
.first-source .first-action { flex:none; }
@media (min-width: 768px) {
  .ai-first-shell :deep(.shell-content) {
    display:flex;
    flex-direction:column;
    min-height:0;
    height:calc(100vh - var(--shell-header-height));
    height:calc(100dvh - var(--shell-header-height));
  }
  .ai-first-shell :deep(.shell-heading) { flex:none; }
  .ai-first-shell :deep(.site-footer) { display:none; }
  .ai-first-shell .conversation-content { flex:1; min-height:0; }
  .chat.first-chat { height:100%; }
}
.chat-identity { display:grid; min-width:0; gap:2px; }
.chat-origin { display:flex; align-items:center; gap:8px; min-width:0; }
.chat-origin-role { flex:none; }
.chat-source-name { min-width:0; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.chat-options { min-height: 0; overflow: auto; align-content: start; }
.chat-settings-toggle { display: none; }
.chat-main { display: flex; flex-direction: column; min-height: 0; min-width: 0; gap: 12px; position: relative; overflow: hidden; isolation: isolate; }
.chat-texture { position:absolute; inset:0; width:100%; height:100%; opacity:.12; z-index:-1; pointer-events:none; }
.chat-role-icon { width:44px; height:44px; color:#fde0a0; background:linear-gradient(135deg,#634a64,#2d1939); }
.chat-role-diviner { background:linear-gradient(135deg,#765037,#3c223a); }
.chat-role-astrologer { background:linear-gradient(135deg,#69598a,#2f2040); }
.chat-role-report { background:linear-gradient(135deg,#776143,#35243c); }
.chat-transcript { flex: 1; min-height: 0; height: 0; overscroll-behavior: contain; }
.chat-compose { display: grid; gap: 6px; border-top: 1px solid #725672; padding-top: 8px; }
.compose-entry { display:grid; grid-template-columns:minmax(0,1fr) auto; align-items:end; gap:8px; }
.chat-compose .area { min-height: 0; height: 58px; }
.chat-latest { justify-self:end; }
.stop-turn { justify-self: start; }
@media (max-width: 767px) {
  .chat { height: 100%; min-height: 0; grid-template-rows: auto auto minmax(0,1fr); gap: 4px; }
  .chat-settings-toggle { display: block; flex-shrink: 0; }
  .chat-options { display: none; max-height: 28vh; }
  .chat-options.open { display: grid; }
  .chat-main { grid-row: 3; padding: 12px; }
  .chat.first-chat { grid-template-rows:auto minmax(0,1fr); }
  .first-chat .chat-main { grid-row:2; gap:6px; }
  .keyboard-open .first-source { display:none; }
  .keyboard-open .chat-options.open,
  .keyboard-open .chat-allowance { display: none; }
  .keyboard-open .chat-main { gap: 4px; padding: 8px; }
  .keyboard-open .chat-compose .area { height: 46px; }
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
}
</style>
