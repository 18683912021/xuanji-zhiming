<script lang="ts">
let firstTurn: { id: string; owner?: string; question: string } | undefined
</script>

<script setup lang="ts">
import { useListViewport } from '../../shared/listViewport'
import { refreshBenefits } from '../../features/commerce/benefits'
import { benefitDestination } from '../../features/commerce/benefitFlow'
import AllowanceNotice from '../../features/commerce/AllowanceNotice.vue'
import { computed, nextTick, onBeforeMount, onMounted, onUnmounted, ref, toRef, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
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
import { ApiError, apiMessage, identity, live, requestId, restoreIdentity, type StreamHandle } from '../../shared/api'
import { cloudRole, getRemoteTurn, hydrateConversation, newRemoteSession, olderRemoteTurns, refreshAgentRoles, remoteRoles, removeRemoteSession, roleKinds, searchConversations, sendRemoteTurn, stopRemoteTurn, updateRemoteSession } from '../../features/ai/remote'
import ReportCenter from '../../features/ai/ReportCenter.vue'
import { hydrateReport } from '../../features/ai/reports'
import { fetchReading, readings, refreshReadings } from '../../features/divination/records'
import {
  credits,
  mockReply,
  newSession,
  profileContext,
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
import { silkTexture } from '../../shared/artwork'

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
const roleId = ref('astrologer')
const sourceId = ref('')
const profileId = ref('')
const reportId = ref('')
const { listViewport, rememberViewport } = useListViewport()
const search = ref('')
const input = ref('')
const promptPage = ref(0)
const rename = ref('')
const renaming = ref(false)
const changeContext = ref(false)
const pending = ref(false)
const loadingHistory = ref(false)
const error = ref('')
const status = ref('')
const localCredit = computed(() => remaining.value.ai)
const role = computed(() => roles.value.find((item) => item.id === (query.value.id || roleId.value)))
const session = computed(() => sessions.state.value.find((item) => item.id === query.value.id))
const visibleCitation = ref<Citation>()
const citationError = ref('')
watch(visibleCitation, () => { citationError.value = '' })
const selectedDomain = computed(() => roles.value.find(item => item.id === roleId.value)?.domain || roleId.value)
const selectedRole = computed(() => remoteRoles.value[selectedDomain.value])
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
const keyboardInset = ref(0)
const isMember = computed(() => !!identity.value && !identity.value.is_guest)
const activeTurn = computed(() => session.value?.messages.find(item => item.status === 'running' || item.status === 'sending'))
const chatBusy = computed(() => pending.value || !!activeTurn.value)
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

function measureViewport() {
  // #ifdef H5
  const viewport = window.visualViewport
  keyboardInset.value = viewport ? Math.max(0, window.innerHeight - viewport.height - viewport.offsetTop) : 0
  // #endif
}
function onKeyboard(event: { height: number }) { keyboardInset.value = event.height }
onMounted(() => {
  if (view.value !== 'chat') return
  // #ifdef H5
  window.visualViewport?.addEventListener('resize', measureViewport)
  window.visualViewport?.addEventListener('scroll', measureViewport)
  // #endif
  // #ifdef MP-WEIXIN
  uni.onKeyboardHeightChange(onKeyboard)
  // #endif
})
const followLatest = ref(true)
const loadingOlder = ref(false)
const scrollTarget = ref('')
let previousScroll = 0
function jumpToLatest() {
  followLatest.value = true
  scrollTarget.value = scrollTarget.value === 'chat-end-a' ? 'chat-end-b' : 'chat-end-a'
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
    updateSession(current.id, { messages: [...merged.values()], hasOlder: older.length === 30 })
    await nextTick()
    scrollTarget.value = 'turn-' + first.id
  } catch (cause) { error.value = apiMessage(cause) }
  finally { loadingOlder.value = false }
}
watch(() => session.value?.messages.at(-1), async () => {
  await nextTick()
  if (followLatest.value) jumpToLatest()
}, { flush: 'post' })
onMounted(() => { if (view.value === 'chat') jumpToLatest() })
const sessionRoleAvailable = computed(() => roles.value.some(item => item.id === session.value?.roleId))
const sessionRole = computed(() => session.value?.roleSnapshot || roles.value.find((item) => item.id === session.value?.roleId))
const history = computed(() =>
  [...sessions.state.value]
    .sort((a, b) => b.updated.localeCompare(a.updated))
    .filter(item => Boolean(item.archived) === archive.value
      && (item.online && historyIds.value ? historyIds.value.includes(item.id)
        : (item.title + item.roleName).toLowerCase().includes(search.value.trim().toLowerCase()))),
)
const selectedContext = computed(
  () => reportContext(reportId.value) || readingContext(sourceId.value) || profileContext(profileId.value),
)
const promptRole = computed(() => view.value === 'chat' ? sessionRole.value : roles.value.find(item => item.id === roleId.value))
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
  ...reports.state.value.map((item) => ({ value: item.id, label: item.title })),
])
const roleOptions = computed(() => roles.value.map((item) => ({ value: item.id, label: item.name })))
let onlineRun: StreamHandle | undefined
let timer: ReturnType<typeof setTimeout> | undefined
let run: { sessionId: string; message: Message; history: Message[]; role?: Role } | undefined

onBeforeMount(() => {
  if (view.value === 'new') {
    const draft = takeLoginDraft(query.value.resume)
    if (draft?.kind === 'ai-first') input.value = draft.text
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
  clearTimeout(historyDelay)
  // #ifdef H5
  window.visualViewport?.removeEventListener('resize', measureViewport)
  window.visualViewport?.removeEventListener('scroll', measureViewport)
  // #endif
  // #ifdef MP-WEIXIN
  uni.offKeyboardHeightChange(onKeyboard)
  // #endif
})

async function loadOnlineData() {
  loadingHistory.value = true
  void refreshAgentRoles().catch(() => undefined)
  try {
    if (['reports', 'preview', 'report', 'my-reports'].includes(view.value)) return
    await restoreIdentity()
    if (view.value === 'chat' || view.value === 'new') refreshBenefits()
    if (['index', 'role', 'custom', 'role-edit', 'new', 'chat'].includes(view.value)) {
      await refreshPrivateRoles().catch(cause => { error.value = apiMessage(cause) })
    }
    if (view.value === 'chat' && query.value.id) {
      await hydrateConversation(query.value.id)
      const current = session.value
      if (active && query.value.firstDream === '1' && current?.roleId === 'dream' && current.readingId
        && !current.messages.length && !input.value) input.value = '请根据我核对过的片段，整理这段梦境，并给我一个可继续反思的问题。'
    }
    else if (view.value === 'history') await loadHistory()
    else if (view.value === 'new') {
      await refreshReadings()
      if (reportId.value && live && isMember.value) await hydrateReport(reportId.value)
      if (currentSourceId.value && live && identity.value) {
        const data = readings.state.value.find(item => item.id === currentSourceId.value && !item.summaryOnly)
          || await fetchReading(currentSourceId.value)
        if (data && !query.value.role) roleId.value = roleForReading(data.kind)
      }
    }
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    if (view.value === 'chat' && session.value?.context?.kind === 'reading') {
      sourceId.value = session.value.context.id
    }
    loadingHistory.value = false
    if (view.value === 'chat') {
      const staged = firstTurn
      if (active && session.value && staged?.id === session.value.id && staged.owner === identity.value?.id) {
        firstTurn = undefined
        input.value = staged.question
        if (!session.value.messages.length) begin(staged.question)
      }
      scheduleRecovery(0)
    }
  }
}

async function loadHistory(append = false) {
  const stamp = ++historyRequest
  historyLoading.value = true
  const offset = append ? historyIds.value?.length || 0 : 0
  try {
    const found = await searchConversations(archive.value, search.value.trim(), offset, historyPageSize)
    if (stamp !== historyRequest || !found) return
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
    }
  }
}
async function openNew() {
  const selected = roles.value.find((item) => item.id === roleId.value)
  if (!selected || pending.value) return
  if (selected.id === 'dream' && sourceId.value && readings.state.value.some(item => item.id === sourceId.value && item.kind === 'dream')) {
    return go(destination('account', 'result', { id: sourceId.value, resume: 'dream-review' }), 'replace')
  }
  if (!account.state.value) {
    go(
      destination('login', undefined, {
        next: 'ai',
        nextView: 'new',
        resume: input.value.trim() ? holdLoginDraft({ kind: 'ai-first', text: input.value.trim() }) : undefined,
        role: roleId.value,
        source: sourceId.value,
        profile: profileId.value,
        report: reportId.value,
      }),
      'replace',
    )
    return
  }
  error.value = ''
  pending.value = true
  try {
    const question = input.value.trim()
    if (missingContext.value) {
      error.value = '当前资料不可用。请选择可访问的资料，或清空关联后继续。'
      return
    }
    let item
    const domain = selected.domain || selected.id
    if (cloudRole(domain)) {
      const readingId = currentSourceId.value
      if (selectedContext.value && (!readingId || !readings.state.value.some(reading =>
        reading.online && reading.id === readingId && roleKinds(domain).includes(reading.kind)))) {
        error.value = '请选择此角色支持的已同步体验，或清空关联资料。'
        return
      }
      item = await newRemoteSession(selected, readingId || undefined)
    } else item = newSession(selected, selectedContext.value)
    if (item) {
      firstTurn = question ? { id: item.id, owner: identity.value?.id, question } : undefined
      void go(destination('ai', 'chat', { id: item.id }), 'replace')
    }
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}

const turnErrors: Record<string, string> = {
  model_timeout: '生成超时，可以重试。',
  model_unverified: '本轮回答的依据未通过核对。可以重试或查看原始记录。',
  model_limit: '本轮超出分析范围。可以缩小问题后再试。',
  quota_exhausted: '今日额度已用完，恢复后可重试。',
  quota_all_reserved: '额度暂被正在生成的请求占用，稍后可重试。',
}
function storeMessage(conversation: string, value: Message) {
  const existing = sessions.state.value.find(item => item.id === conversation)
  if (!existing) return false
  const previous = existing.messages.find(item => item.id === value.id)
  if (previous?.status === 'complete' && value.status !== 'complete') return true
  const messages = previous ? existing.messages.map(item => item.id === value.id ? value : item) : [...existing.messages, value]
  return updateSession(conversation, { messages })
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
  const valid = () => active && generation === recoveryGeneration && identity.value?.id === owner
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
    if (valid()) scheduleRecovery()
  }
}

async function beginRemote(current: Session, question: string, retryId?: string) {
  const previous = current.messages.find(item => item.id === retryId)
  const message: Message = {
    id: previous?.id || requestId(), question, status: 'sending', context: previous ? previous.context : current.context,
    remote: previous?.remote,
    task: previous?.task || (current.readingId || current.context || /本次|当次|这[份张卦]|我的[盘命本]|这组相位/.test(question) ? 'reading' : 'general'),
  }
  if (!storeMessage(current.id, message)) { error.value = '消息保存失败，请检查本机存储。'; return }
  pending.value = true
  input.value = ''
  error.value = ''
  status.value = '正在提交消息…'
  let handle: StreamHandle | undefined
  try {
    handle = sendRemoteTurn(current, message, (event, reply) => {
      if (onlineRun !== handle) return
      storeMessage(current.id, reply)
      refreshBenefits()
      status.value = ''
    })
    onlineRun = handle
    await handle.done
  } catch (cause) {
    if (onlineRun !== handle) return
    if (cause instanceof ApiError && cause.status >= 400 && cause.code !== 'turn_running') {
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
function begin(question: string, retryId?: string) {
  const current = session.value
  const text = question.trim()
  if (!current || !text || chatBusy.value || current.archived) return
  followLatest.value = true
  if (current.online) {
    void beginRemote(current, text, retryId)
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
  const message: Message = { id: retryId || makeId(), question: text, context, status: 'stopped' }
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
    status.value = ''
  } else {
    status.value = '回复保存失败，可以重试。'
  }
}
async function stopRun() {
  const current = session.value
  const message = activeTurn.value
  if (current?.online && message?.attempt) {
    const owner = identity.value?.id
    try {
      const result = await stopRemoteTurn(current.id, message)
      if (identity.value?.id !== owner) return
      storeMessage(current.id, result)
      refreshBenefits()
      onlineRun?.abort()
      onlineRun = undefined
      pending.value = false
      status.value = ''
    } catch (cause) {
      error.value = apiMessage(cause)
      scheduleRecovery(0)
    }
  } else if (run) {
    clearTimeout(timer)
    run = undefined
    pending.value = false
    status.value = '已停止。你可以修改问题或重试。'
  }
}
function detachChat() {
  active = false
  recoveryGeneration++
  clearTimeout(recoveryTimer)
  clearTimeout(timer)
  const handle = onlineRun
  onlineRun = undefined
  handle?.abort()
  run = undefined
  pending.value = false
}
function resumeChat() {
  active = true
  if (view.value === 'chat' || view.value === 'new') refreshBenefits()
  scheduleRecovery(0)
}
async function archiveSession(item: Session) {
  try {
    if (item.online) await updateRemoteSession(item, { archived: !item.archived })
    else updateSession(item.id, { archived: !item.archived })
    if (view.value === 'history') void loadHistory()
  } catch (cause) { toast(apiMessage(cause)) }
}
async function openCitationSource() {
  const target = citationTarget.value
  const id = target?.query?.id
  if (!target || !id) return
  citationError.value = ''
  try {
    if (await fetchReading(id)) void go(target)
  } catch (cause) {
    const offline = !(cause instanceof ApiError) || cause.status === 0
    if (offline && isMember.value && readings.state.value.some(item => item.id === id && !item.summaryOnly)) {
      void go(target)
      return
    }
    citationError.value = apiMessage(cause)
  }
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
    :entering="entering"
    section="ai"
    :back-label="view === 'chat' ? '返回历史对话' : view === 'report' ? '返回我的报告' : view === 'preview' ? '返回报告目录' : '返回 AI 对话'"
    :back-to="destination('ai', view === 'chat' ? 'history' : view === 'report' ? 'my-reports' : view === 'preview' ? 'reports' : undefined,
      view === 'preview' && query.topic ? { topic: query.topic } : undefined)"
    :title="['chat', 'preview', 'report'].includes(view) ? undefined : titles[view]"
    :detail="view !== 'index'"
  >
    <view class="content-width stack">
      <template v-if="view === 'index'">
        <view class="section-heading"
          ><text class="section-title">选择专业角色</text
          ><NavLink class="link" :to="destination('ai', 'history')">历史对话</NavLink></view
        >
        <view class="cols-3">
          <NavLink
            v-for="item in roles"
            :key="item.id"
            class="panel stack role-card"
            :to="destination('ai', 'role', { id: item.id })"
          >
            <view class="avatar role-icon"><AppIcon :glyph="item.glyph" /></view
            ><text class="panel-head">{{ item.name }}</text
            ><text class="muted">{{ remoteRoles[item.id]?.scope || item.specialty || remoteRoles[item.domain || '']?.scope }}</text>
            <text v-if="remoteRoles[item.domain || item.id]?.reading_labels?.length" class="gold small">{{ remoteRoles[item.domain || item.id]?.reading_labels.join('、') }}</text>
            <text v-if="remoteRoles[item.domain || item.id]?.model_available === false" class="muted small">模型暂不可用 · 可回看记录</text>
            <text class="small">{{ remoteRoles[item.id]?.example || item.questions[0] }}</text>
          </NavLink>
        </view>
        <view class="actions"
          ><NavLink class="btn primary" :to="destination('ai', 'new')">新建对话</NavLink
          ><NavLink class="btn" :to="destination('ai', 'custom')">管理私有角色</NavLink
          ><NavLink class="btn" :to="destination('ai', 'reports')">深度报告</NavLink></view
        >
      </template>
      <view v-else-if="view === 'role'" class="panel stack">
        <template v-if="role"
          ><view class="avatar role-icon"><AppIcon :glyph="role.glyph" /></view
          ><text class="panel-head">{{ role.name }}</text
          ><text class="gold">{{ remoteRoles[role.id]?.scope || role.specialty || remoteRoles[role.domain || '']?.scope }}</text
          ><text>{{ role.opening }}</text>
          <text v-if="remoteRoles[role.domain || role.id]?.reading_labels?.length">可读取 · {{ remoteRoles[role.domain || role.id]?.reading_labels.join('、') }}</text>
          <text class="notice">{{ remoteRoles[role.id]?.example || role.questions[0] }}</text>
          <NavLink class="btn primary" :to="destination('ai', 'new', { role: role.id })"
            >新建对话</NavLink
          ></template
        >
        <text v-else class="muted">这个角色已不可用。</text>
      </view>
      <template v-else-if="view === 'history'">
        <view class="actions">
          <NavLink class="btn primary" :to="destination('ai', 'new')">新建对话</NavLink>
          <button class="chip" :class="{ selected: !archive }" :aria-pressed="!archive" @tap="archive = false">最近对话</button>
          <button class="chip" :class="{ selected: archive }" :aria-pressed="archive" @tap="archive = true">已归档</button>
        </view>
        <input v-model="search" class="field" placeholder="搜索标题或角色" maxlength="96" />
        <view class="panel stack desktop-list-scroll" ref="listViewport" @click.capture="rememberViewport" tabindex="0" aria-label="历史对话列表">
          <NavLink v-if="live && !isMember && !loadingHistory" class="link" :to="destination('login', undefined, { next: 'ai', nextView: 'history' })">登录查看云端历史</NavLink>
          <text v-if="error" class="muted">云端历史同步失败，仍可查看本机记录。</text>
          <text v-if="!historyLoading && !history.length" class="muted">没有符合条件的对话。</text>
          <view v-for="item in history" :key="item.id" class="row">
            <NavLink :to="destination('ai', 'chat', { id: item.id })"
              ><text class="block">{{ item.title }}</text
              ><text class="muted small"
                >{{ item.roleName }} · {{ displayDate(item.updated) }}</text
              ></NavLink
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
        <view class="workspace">
          <view class="panel stack">
            <SelectField v-model="roleId" label="选择角色" :options="roleOptions" />
            <view v-if="selectedContext" class="notice stack">
              <text>正在用这份资料 · {{ selectedContext.title }}</text>
              <NavLink class="link" :to="selectedContext.to">打开来源</NavLink>
              <text v-if="reportId && cloudContext" class="muted small">回答引用报告关联的原始体验。</text>
              <button v-if="reportId" class="link" @tap="chooseContext('report', '')">清空报告关联</button>
            </view>
            <view v-else-if="missingContext && !loadingHistory && isMember" class="notice stack">
              <text>暂时无法读取所选资料。</text>
              <button class="link" @tap="sourceId = ''; profileId = ''; reportId = ''; error = ''">清空关联资料</button>
            </view>
            <SelectField
              :model-value="sourceId"
              label="关联体验"
              :options="columnSource"
              @update:model-value="chooseContext('reading', $event)"
            />
            <BirthProfilePicker
              :model-value="profileId"
              v-if="!cloudContext && savedProfiles.length" label="关联档案"
              :items="savedProfiles" clearable
              @update:model-value="chooseContext('profile', $event)"
            />
            <NavLink v-else-if="!cloudContext" class="link"
              :to="destination('account', 'profile-edit')">添加出生档案后可选择关联</NavLink>
            <SelectField
              v-if="!cloudContext"
              :model-value="reportId"
              label="关联报告"
              :options="columnReport"
              @update:model-value="chooseContext('report', $event)"
            />
            <view>
              <text class="field-label">第一句想问什么？</text>
              <textarea v-model="input" class="field area" maxlength="600" placeholder="可以先写一句，资料稍后再补" aria-label="第一句想问什么？" />
            </view>
            <view v-if="examplePrompts.length" class="chips">
              <button v-for="question in examplePrompts" :key="question" class="chip" @tap="input = question">{{ question }}</button>
              <button v-if="hasMoreExamples" class="link" @tap="promptPage++">换一组示例</button>
            </view>
            <text v-if="error" class="error" role="alert">{{ error }}</text>
            <AllowanceNotice v-if="cloudContext && isMember" kind="ai" :to="benefitDestination('new', roleId, sourceId, { profile: profileId, report: reportId })"
              description="新建空会话无需额度，首次回复成功保存后计 1 次。" />
            <button class="btn primary" :disabled="pending || loadingHistory" @tap="openNew">{{ input.trim() ? '发送并新建会话' : '开启独立会话' }}</button>
          </view>
          <view class="panel stack">
            <text class="panel-head">{{ roles.find(item => item.id === roleId)?.name || '选择角色' }}</text>
            <text v-if="selectedRole" class="muted">可读取 · {{ selectedRole.reading_labels?.join('、') }}</text>
            <text class="notice">{{ selectedRole?.scope || promptRole?.specialty }}</text>
            <text v-if="selectedRole?.model_available === false" class="muted small">模型暂不可用，仍可新建会话或回看历史。</text>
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
        <view v-if="session" class="workspace chat" :class="{ 'chat-keyboard': keyboardInset > 0 }" :style="{ '--keyboard-inset': keyboardInset + 'px' }">
          <view class="chat-heading">
            <text class="panel-head">{{ session.title }}</text>
            <button class="btn chat-settings-toggle" :aria-expanded="chatOptionsOpen" @tap="chatOptionsOpen = !chatOptionsOpen">{{ chatOptionsOpen ? '收起设置' : '会话设置' }}</button>
          </view>
          <view class="panel stack chat-options" :class="{ open: chatOptionsOpen }">
            <view class="avatar chat-role-icon role-icon" :class="'chat-role-' + (sessionRole?.domain || session.roleId)" aria-hidden="true"><AppIcon :glyph="sessionRole?.glyph || '✦'" /></view>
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
            <scroll-view scroll-y class="chat-transcript" :scroll-into-view="scrollTarget" :lower-threshold="28" @scroll="onMessagesScroll" @scrolltolower="followLatest = true">
              <view class="stack">
            <text v-if="!session.online" class="notice">本机示例对话</text>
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
                      class="chip agent-citation" @tap="visibleCitation = cite">{{ cite.title }}</button>
                  </view>
                </view>
                <view v-if="unlinkedCitations(message).length" class="chips agent-sources">
                  <button v-for="cite in unlinkedCitations(message)" :key="cite.id" class="chip agent-citation"
                    @tap="visibleCitation = cite">{{ cite.title }}</button>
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
              <NavLink v-if="session.context" class="row-link chat-current-source" :to="session.context.to">
                <text>正在用这份资料 · {{ session.context.title }}</text><text class="gold small">打开来源</text>
              </NavLink>
              <AllowanceNotice v-if="session.online" kind="ai" :to="benefitDestination('chat', session.id)"
                description="回复成功保存后计 1 次，停止或失败会释放暂占次数。" />
              <button v-if="!followLatest" class="link" @tap="jumpToLatest">回到最新消息</button>
              <text v-if="status" class="muted small" role="status">{{ status }}</text>
              <text v-if="error" class="error">{{ error }}</text>
              <view v-if="session.archived" class="actions">
                <text class="muted small">会话已归档</text>
                <button class="btn" @tap="archiveSession(session)">恢复并继续</button>
              </view>
              <view v-else class="compose-entry">
                <textarea v-model="input" class="field area" maxlength="600" :adjust-position="false"
                  :placeholder="session.messages.length ? '写下想追问的内容' : '写下第一句问题'"
                  :aria-label="session.messages.length ? '写下想追问的内容' : '写下第一句问题'" />
                <button class="btn primary" :disabled="chatBusy || !input.trim()" @tap="begin(input)">发送</button>
              </view>
              <button v-if="activeTurn?.attempt || (!session.online && pending)" class="btn stop-turn" @tap="stopRun">停止生成</button>
            </view>
          </view>
        </view>
      </template>
      <PrivateRolePanel v-else-if="view === 'custom' || view === 'role-edit'" :editing="view === 'role-edit'"
        :role-id="query.id" :loading="loadingHistory" />
      <ReportCenter v-else-if="['reports', 'preview', 'report', 'my-reports'].includes(view)" :view="view" :query="query" />
    </view>
    <DetailDialog v-if="visibleCitation" :title="visibleCitation.title" :category="citationTarget ? '体验依据' : '知识条目'"
      return-label="返回对话" @close="visibleCitation = undefined">
      <view class="stack">
        <text v-if="visibleCitation.excerpt" class="agent-excerpt" selectable>{{ visibleCitation.excerpt }}</text>
        <text class="muted small">{{ visibleCitation.source }} · {{ visibleCitation.version }}</text>
        <text v-if="visibleCitation.method" class="muted small">{{ visibleCitation.method }}</text>
        <button v-if="citationTarget" class="btn" @tap="openCitationSource">打开原始记录</button>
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
.role-icon :deep(image) { width:26px; height:26px; }
.role-card {
  min-height: 186px;
  background:
    radial-gradient(ellipse at 24% 18%, #63457957, #21152f00 72%), linear-gradient(140deg, #2b1c38, #1d1429);
}
.chat { height: calc(100vh - var(--shell-header-height) - var(--shell-bottom-inset) - var(--page-return-height, 0px) - var(--keyboard-inset, 0px) - 14px); height: calc(100dvh - var(--shell-header-height) - var(--shell-bottom-inset) - var(--page-return-height, 0px) - var(--keyboard-inset, 0px) - 14px); min-height: 250px; grid-template-rows: auto minmax(0,1fr); align-items: stretch; }
.chat-heading { grid-column: 1/-1; min-width: 0; display: flex; align-items: center; justify-content: space-between; padding: 10px 0 0; gap: 12px; }
.chat-heading .panel-head { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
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
.stop-turn { justify-self: start; }
@media (max-width: 767px) {
  .chat { grid-template-rows: auto auto minmax(0,1fr); gap: 4px; }
  .chat-settings-toggle { display: block; flex-shrink: 0; }
  .chat-options { display: none; max-height: 28vh; }
  .chat-options.open { display: grid; }
  .chat-main { grid-row: 3; padding: 12px; }
  .chat.chat-keyboard { min-height:150px; }
  .chat-keyboard .chat-options.open { display:none; }
}
.message-pair {
  margin: 4px 0;
}
.bubble {
  padding: 10px 13px;
  border-radius: 11px;
  white-space: pre-wrap;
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
