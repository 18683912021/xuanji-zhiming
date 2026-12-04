<script setup lang="ts">
import { beijingStamp } from '../../shared/beijingTime'
import { computed, nextTick, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import CommunityAvatar from '../../features/social/CommunityAvatar.vue'
import AppSwitch from '../../components/AppSwitch.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { changeBlock, chatOutbox, listBlocks, listNotices, listRooms, listShareCards, markNoticeRead, markRoomRead,
  notificationsEnabled, openRoom, readMessages, readShareCard, refreshSocialStats, reportChat, roomDetails,
  sendChatMessage, socialStats, type ChatMessage, type ChatPeer, type ChatRoom, type InboxCategory,
  type InboxCursor, type InboxNotice, type InteractionKind, type ShareChoice } from '../../features/social/remote'
import { accountStore, ApiError, apiMessage, identity, requestId, restoreIdentity } from '../../shared/api'
import { confirmAction, destination, go, type Query } from '../../shared/navigation'
import { usePageAnchor } from '../../shared/listViewport'
import { changeCommunityRelation } from '../../features/social/community'

const props = defineProps<{ view: 'messages' | 'chat' | 'blocks'; query: Query }>()
const tabs = [
  { id: 'chat', label: '真人私聊' }, { id: 'interaction', label: '关注互动' },
  { id: 'invitation', label: '合盘邀请' }, { id: 'activity', label: '活动与私人事件' },
] as const
const storedView = accountStore<{ category: InboxCategory; unread?: boolean; filters?: Partial<Record<InboxCategory, boolean>> }>('social-inbox-view', { category: 'chat', filters: {} })
const category = ref<InboxCategory>('chat')
const unread = ref(false)
const interaction = ref<InteractionKind>(props.query.inboxKind === 'post' ? 'post' : 'follow')
const noticeBusy = ref('')
const scrollTo = usePageAnchor()
let anchor = props.query.messageRef || ''
const roomRows = shallowRef<ChatRoom[]>([])
const noticeRows = shallowRef<InboxNotice[]>([])
const blocked = shallowRef<ChatPeer[]>([])
const cursor = shallowRef<InboxCursor>()
const room = shallowRef<ChatRoom>()
const messages = shallowRef<ChatMessage[]>([])
const input = ref('')
const username = ref('')
const ready = ref(false)
const loading = ref(false)
const olderLoading = ref(false)
const older = ref(false)
const sending = ref(false)
const following = ref(true)
const scrollTarget = ref('')
const updated = ref(false)
const peerActions = ref(false)
const settings = ref(props.query.settings === '1')
const finding = ref(false)
const findError = ref('')
const error = ref('')
const chatError = ref('')
const changing = ref(false)
const reportTarget = ref<{ id?: string }>()
const reportReason = ref('harassment')
const receivedReport = ref('')
const reportedId = ref('')
const lastSent = ref('')
const selectedShare = ref('')
const shares = shallowRef<ShareChoice[]>()
const card = shallowRef<Pick<ShareChoice,'title'|'summary'|'expires_at'>>()
const cardOpen = ref(false)
const cardError = ref('')
const owner = computed(() => identity.value && !identity.value.is_guest ? identity.value.id : undefined)
const draft = computed(() => room.value && chatOutbox.state.value[room.value.id])
const selectedCard = computed(() => shares.value?.find(item => item.id === selectedShare.value))
const loginTarget = computed(() => destination('login', undefined, {
  next: 'social', nextView: props.view, id: props.query.id, peer: props.query.peer, category: props.query.category,
  from: props.query.from, messageRef: props.query.messageRef, inboxKind: props.query.inboxKind,
  matchTab: props.query.matchTab, matchPeer: props.query.matchPeer,
}))
const reasons = [
  { value: 'harassment', label: '骚扰或攻击' }, { value: 'spam', label: '垃圾消息' },
  { value: 'inappropriate', label: '不当内容' }, { value: 'other', label: '其他' },
]
let revision = 0
let active = true
let pollTimer: ReturnType<typeof setInterval> | undefined
let polling = false
let latestScroll = 0
let listScrollTop = 0
let returnAfterReading = ''
let loadedMore = false
let entryRun = 0
let syncedThrough: number | undefined
const positions = new Map<InboxCategory, { top: number; unread: boolean; cursor?: InboxCursor; rooms: ChatRoom[]; notices: InboxNotice[]; loadedMore: boolean }>()
const recovering = ref(false)

function time(value: string) {
  return beijingStamp(value, true).slice(5)
}
function merge<T extends { id: string }>(first: T[], second: T[]) {
  const seen = new Set(first.map(item => item.id))
  return [...first, ...second.filter(item => !seen.has(item.id))]
}
function recordFilters() { storedView.write({ category: category.value, filters: { ...storedView.state.value.filters, [category.value]: unread.value } }) }

function applyPosition(top: number) {
  listScrollTop = top
  void nextTick(() => { uni.pageScrollTo({ scrollTop: top, duration: 0 }) })
}

async function list(append = false, retain = false) {
  if (!owner.value || (append && (!cursor.value || loading.value))) return
  const id = owner.value
  const stamp = ++revision
  const page = props.view === 'chat' ? 'chat' : category.value
  const endpoint = append ? cursor.value : undefined
  const keep = retain && loadedMore ? (page === 'chat' ? roomRows.value.length : noticeRows.value.length) : 0
  const near = page === category.value && !append ? anchor : undefined
  loading.value = true
  error.value = ''
  try {
    let continuation = endpoint
    if (page === 'chat') {
      let rows = append ? roomRows.value : []
      do {
        const data = await listRooms(props.view !== 'chat' && unread.value, continuation, near)
        if (stamp !== revision || id !== owner.value) return
        rows = merge(rows, data.items)
        continuation = data.next || undefined
      } while (!append && continuation && rows.length < keep)
      roomRows.value = rows
    } else {
      let rows = append ? noticeRows.value : []
      do {
        const data = await listNotices(page, unread.value, continuation, interaction.value, near)
        if (stamp !== revision || id !== owner.value) return
        rows = merge(rows, data.items)
        continuation = data.next || undefined
      } while (!append && continuation && rows.length < keep)
      noticeRows.value = rows
    }
    cursor.value = continuation
    if (append) loadedMore = true
  } catch (cause) { if (stamp === revision) error.value = apiMessage(cause) }
  finally { if (stamp === revision) loading.value = false }
}

function switchInteraction(value: InteractionKind) {
  if (value === interaction.value) return
  anchor = ''
  interaction.value = value
  noticeRows.value = []
  cursor.value = undefined
  loadedMore = false
  void list()
}
function filter(next: InboxCategory, onlyUnread?: boolean) {
  if (next === category.value && (onlyUnread === undefined || onlyUnread === unread.value)) return
  anchor = ''
  const sameCategory = next === category.value
  if (!sameCategory) positions.set(category.value, { top: listScrollTop, unread: unread.value, cursor: cursor.value, rooms: roomRows.value, notices: noticeRows.value, loadedMore })
  const previous = sameCategory ? undefined : positions.get(next)
  category.value = next
  unread.value = onlyUnread ?? previous?.unread ?? storedView.state.value.filters?.[next] ?? false
  roomRows.value = previous?.rooms || []
  noticeRows.value = previous?.notices || []
  cursor.value = previous?.cursor
  loadedMore = previous?.loadedMore || false
  recordFilters()
  const actor = owner.value
  void list(false, Boolean(previous)).then(() => {
    if (actor === owner.value && next === category.value) applyPosition(previous?.top || 0)
  })
}

async function startRoom() {
  if (changing.value || !username.value.trim()) return
  findError.value = ''
  const actor = owner.value
  changing.value = true
  try {
    const item = await openRoom({ username: username.value.trim() })
    if (actor !== owner.value) return
    username.value = ''
    finding.value = false
    await nextTick()
    await go(destination('social','chat',{ id: item.id, from: 'messages', category: 'chat', messageRef: item.id }))
  } catch (cause) { if (actor === owner.value) findError.value = apiMessage(cause) }
  finally { if (actor === owner.value) changing.value = false }
}

async function mark(id: string) {
  const actor = owner.value
  const tab = category.value
  try {
    await markNoticeRead(id)
    if (actor !== owner.value || tab !== category.value) return
    noticeRows.value = unread.value ? noticeRows.value.filter(item => item.id !== id)
      : noticeRows.value.map(item => item.id === id ? { ...item, unread: false } : item)
    await refreshSocialStats()
  } catch (cause) { error.value = apiMessage(cause) }
}
function noticeLink(item: InboxNotice) {
  if (item.target_available === false) return
  const origin = { from:'messages', category:category.value, messageRef:item.id,
    inboxKind: category.value === 'interaction' ? interaction.value : undefined }
  switch (item.target_kind) {
    case 'calendar_event': return destination('account', 'event-edit', { id: item.target_id })
    case 'pair-invitation': return destination('social', 'invite', { ...origin, invite: item.target_id, direction: 'received' })
    case 'community_profile': return destination('social', 'person', { ...origin, id: item.target_id })
    case 'community_post': return destination('social', 'post', { ...origin, id: item.target_id })
  }
}
async function followBack(item: InboxNotice) {
  if (!item.actor || item.following || noticeBusy.value) return
  const actor = owner.value
  noticeBusy.value = item.id
  error.value = ''
  try {
    await changeCommunityRelation(item.actor.id, 'follow', true)
    if (actor === owner.value) await list(false, true)
  } catch (cause) { if (actor === owner.value) error.value = apiMessage(cause) }
  finally { if (actor === owner.value) noticeBusy.value = '' }
}
function keepReadItemInView(id: string) {
  if (!unread.value) return
  unread.value = false
  anchor = returnAfterReading = id
}
async function openNotice(item: InboxNotice) {
  const actor = owner.value
  const target = noticeLink(item)
  if (!target) return
  keepReadItemInView(item.id)
  if (item.unread) await mark(item.id)
  if (actor === owner.value) await go(target)
}
async function setNoticePreference(next: boolean) {
  changing.value = true
  error.value = ''
  try { await notificationsEnabled(next) } catch (cause) { error.value = apiMessage(cause) }
  finally { changing.value = false }
}
async function loadBlocks() {
  error.value = ''
  const member = owner.value
  try {
    const rows = await listBlocks()
    if (owner.value === member) blocked.value = rows
  }
  catch (cause) { error.value = apiMessage(cause) }
}
function updateBlock(peer: ChatPeer, value: boolean) {
  confirmAction(value ? '拉黑用户' : '解除拉黑', value ? '拉黑后，双方暂停发送私聊，也无法查看彼此的合盘邀请和已授权结果。' : '解除后，是否可以联系仍取决于双方的权限。', async () => {
    try {
      await changeBlock(peer.id, value)
      if (props.view === 'blocks') await loadBlocks()
      else await refreshRoom()
      await refreshSocialStats()
    } catch (cause) { chatError.value = error.value = apiMessage(cause) }
  })
}

async function markLatest() {
  const current = room.value
  const last = messages.value.at(-1)
  const actor = owner.value
  if (!current || !last || !active || !following.value || !current.unread || last.sequence <= current.read_through || last.sequence > (syncedThrough || 0)) return
  const result = await markRoomRead(current.id, last.sequence)
  if (room.value?.id === current.id && actor === owner.value) {
    room.value = { ...room.value, read_through: result.through, unread: room.value.received_through > result.through }
    void refreshSocialStats().catch(() => undefined)
  }
}
function end() {
  following.value = true
  updated.value = false
  scrollTarget.value = scrollTarget.value === 'dm-end-a' ? 'dm-end-b' : 'dm-end-a'
  void markLatest().catch(() => undefined)
}
function reachEnd() {
  following.value = true
  updated.value = false
  void markLatest().catch(() => undefined)
}
function scroll(event: { detail: { scrollTop: number } }) {
  if (event.detail.scrollTop + 5 < latestScroll) following.value = false
  latestScroll = event.detail.scrollTop
}

async function readOlder() {
  const current = room.value
  const first = messages.value[0]
  if (!current || !first || olderLoading.value) return
  const actor = owner.value
  olderLoading.value = true
  chatError.value = ''
  try {
    const data = await readMessages(current.id, { before: first.sequence })
    if (room.value?.id !== current.id || actor !== owner.value) return
    following.value = false
    messages.value = merge(data.items, messages.value)
    older.value = data.more
    scrollTarget.value = ''
    await nextTick()
    scrollTarget.value = 'dm-' + first.sequence
  } catch (cause) { if (actor === owner.value) chatError.value = apiMessage(cause) }
  finally { if (actor === owner.value) olderLoading.value = false }
}
async function refreshRoom(initial = false) {
  if (!owner.value) return
  const member = owner.value
  const id = room.value?.id || props.query.id
  if (!id) return
  const current = await roomDetails(id)
  const after = syncedThrough
  const data = await readMessages(id, initial || after == null ? undefined : { after })
  if (owner.value !== member) return
  syncedThrough = initial ? data.items.at(-1)?.sequence : Math.max(syncedThrough || 0, data.items.at(-1)?.sequence || 0)
  room.value = current
  if (!current.can_send) { cardOpen.value = false; card.value = undefined; shares.value = undefined }
  if (initial) { messages.value = data.items; older.value = data.more }
  else messages.value = merge(messages.value, data.items).sort((a, b) => a.sequence - b.sequence)
  if (initial || data.items.length) {
    await nextTick()
    if (following.value) end()
    else updated.value = true
  }
}
async function send(cardId?: string) {
  const current = room.value
  if (!current || !current.can_send || sending.value || (!draft.value && !input.value.trim() && !cardId)) return
  const pending = draft.value || { client_id: requestId(), ...(cardId ? { share_id: cardId } : { text: input.value.trim() }) }
  if (!chatOutbox.write({ ...chatOutbox.state.value, [current.id]: pending })) return
  const member = owner.value
  sending.value = true
  chatError.value = ''
  receivedReport.value = ''
  reportedId.value = ''
  lastSent.value = ''
  try {
    const sent = await sendChatMessage(current.id, pending)
    if (member !== owner.value) return
    chatOutbox.write({ ...chatOutbox.state.value, [current.id]: undefined })
    input.value = ''
    selectedShare.value = ''
    shares.value = undefined
    following.value = true
    lastSent.value = sent.id
    await refreshRoom().catch(() => { if (member === owner.value) recovering.value = true })
    if (member === owner.value && !messages.value.some(item => item.id === sent.id)) {
      messages.value = merge(messages.value, [sent]).sort((a, b) => a.sequence - b.sequence)
      await nextTick()
      if (member === owner.value && active) end()
    }
  } catch (cause) {
    if (member !== owner.value) return
    chatError.value = apiMessage(cause)
    if (cause instanceof ApiError && cause.code === 'social_pair_unavailable') void refreshRoom().catch(() => undefined)
  } finally { if (member === owner.value) sending.value = false }
}
function discard() {
  const current = room.value
  if (!current || sending.value) return
  const pending = draft.value
  if (pending?.text) input.value = pending.text
  chatOutbox.write({ ...chatOutbox.state.value, [current.id]: undefined })
}
async function chooseShare() {
  selectedShare.value = ''
  const member = owner.value
  try {
    const rows = await listShareCards()
    if (owner.value === member) shares.value = rows
  }
  catch (cause) { chatError.value = apiMessage(cause) }
}
function sendSelectedCard() {
  if (!selectedCard.value || !room.value?.can_send) return
  const id = selectedCard.value.id
  shares.value = undefined
  void send(id)
}
async function showCard(message: ChatMessage) {
  if (!room.value) return
  cardOpen.value = true
  card.value = undefined
  cardError.value = ''
  const member = owner.value
  try {
    const value = await readShareCard(room.value.id, message.id)
    if (owner.value === member) card.value = value
  } catch (cause) {
    if (owner.value !== member) return
    cardError.value = apiMessage(cause)
    messages.value = messages.value.map(item => item.id === message.id ? { ...item, card: { available: false } } : item)
  }
}
async function report() {
  if (!room.value || !reportTarget.value || changing.value) return
  changing.value = true
  const actor = owner.value
  try {
    const result = await reportChat(room.value.id, reportReason.value, reportTarget.value.id)
    if (actor !== owner.value) return
    reportTarget.value = undefined
    receivedReport.value = '举报已收到。'
    reportedId.value = result.id
  } catch (cause) { if (actor === owner.value) chatError.value = apiMessage(cause) }
  finally { if (actor === owner.value) changing.value = false }
}

async function poll() {
  if (!active || !owner.value || polling) return
  polling = true
  try {
    if (props.view === 'chat' && room.value) {
      await refreshRoom()
      recovering.value = false
    }
    if (props.view === 'messages' && !loading.value) await list(false, true)
    await refreshSocialStats()
  } catch { if (props.view === 'chat') recovering.value = true }
  finally { polling = false }
}
async function initialize() {
  const run = ++entryRun
  ready.value = false
  error.value = ''
  try {
    await restoreIdentity()
    const actor = owner.value
    if (run !== entryRun || !actor) return
    if (props.view === 'blocks') await loadBlocks()
    else if (props.view === 'chat') {
      if (!props.query.id && props.query.peer) {
        const opened = await openRoom({ peer_id: props.query.peer, via: props.query.from === 'matching' || props.query.from === 'birthday' ? 'matching' : undefined })
        if (run === entryRun && actor === owner.value) await go(destination('social', 'chat', { ...props.query, id: opened.id, peer: undefined, roomPeer: opened.peer.id }), 'replace')
        return
      }
      await refreshRoom(true)
      void list()
    } else {
      category.value = tabs.find(tab => tab.id === props.query.category)?.id || storedView.state.value.category
      anchor = props.query.messageRef || ''
      interaction.value = props.query.inboxKind === 'post' ? 'post' : 'follow'
      unread.value = !anchor && (storedView.state.value.filters?.[category.value]
        ?? (storedView.state.value.category === category.value && Boolean(storedView.state.value.unread)))
      await list()
      if (anchor && actor === owner.value) {
        await nextTick()
        scrollTo('#inbox-' + anchor, 90)
      }
    }
    void refreshSocialStats().catch(() => undefined)
  } catch (cause) { if (run === entryRun) error.value = apiMessage(cause) }
  finally { if (run === entryRun) ready.value = true }
}
function resume() {
  const scrollTop = listScrollTop
  active = true
  if (props.view === 'messages' && returnAfterReading) {
    const item = returnAfterReading
    returnAfterReading = ''
    const actor = owner.value
    void list().then(async () => {
      await nextTick()
      if (active && actor === owner.value && anchor === item) scrollTo('#inbox-' + item, 90)
    })
    return
  }
  if (props.view === 'messages' && scrollTop > 0) void nextTick(() => { uni.pageScrollTo({ scrollTop, duration: 0 }) })
  void poll()
}
function pause() { active = false }
function rememberScroll(scrollTop: number) {
  if (active && props.view === 'messages') listScrollTop = scrollTop
}
defineExpose({ resume, pause, rememberScroll })
onMounted(() => { void initialize(); pollTimer = setInterval(() => { void poll() }, 6000) })
watch(owner, (current, previous) => {
  if (current === previous || !previous && !ready.value) return
  entryRun++
  revision++
  room.value = undefined
  messages.value = []
  syncedThrough = undefined
  roomRows.value = []
  noticeRows.value = []
  blocked.value = []
  noticeBusy.value = ''
  cursor.value = undefined
  loadedMore = false
  positions.clear()
  listScrollTop = 0
  returnAfterReading = ''
  input.value = ''
  username.value = ''
  finding.value = false
  settings.value = props.query.settings === '1'
  changing.value = sending.value = olderLoading.value = false
  card.value = undefined
  cardOpen.value = false
  shares.value = undefined
  reportTarget.value = undefined
  chatError.value = ''
  receivedReport.value = ''
  reportedId.value = ''
  lastSent.value = ''
  if (current) void initialize()
  else ready.value = true
}, { flush: 'sync' })
onUnmounted(() => { pause(); clearInterval(pollTimer); revision++; entryRun++ })
</script>

<template>
  <view class="stack messages-workspace" :class="{ 'messages-chat': view === 'chat' }">
    <text v-if="!ready" class="panel muted" role="status">正在读取消息…</text>
    <view v-else-if="!owner" class="panel stack task-notice">
      <text>登录后可查看真人私聊、关注互动和邀请。</text>
      <NavLink class="btn primary" :to="loginTarget">登录消息中心</NavLink>
    </view>
    <template v-else>
      <view v-if="error" class="notice error" role="alert"><text>{{ error }}</text> <button class="link" @tap="initialize">重试</button></view>

      <view v-if="view === 'blocks'" class="panel stack">
        <text class="panel-head">已拉黑的用户</text>
        <view v-for="peer in blocked" :key="peer.id" class="row">
          <view class="inbox-room"><CommunityAvatar :avatar="peer.avatar" /><text>{{ peer.name }}</text></view><button class="btn" @tap="updateBlock(peer,false)">解除拉黑</button>
        </view>
        <text v-if="!blocked.length" class="muted">还没有拉黑用户。</text>
        <NavLink v-if="query.from === 'settings'" class="link" :to="destination('account','settings')">返回设置与隐私</NavLink>
        <NavLink v-else class="link" :to="destination('social','messages')">返回消息中心</NavLink>
      </view>

      <template v-else-if="view === 'messages'">
        <view class="panel stack">
          <view class="inbox-heading"><text class="panel-head">真人与社区消息</text>
            <button class="link" aria-haspopup="dialog" @tap="settings = true">更多</button>
          </view>
          <view class="chips" aria-label="消息分类">
            <button v-for="tab in tabs" :key="tab.id" class="chip inbox-category" :class="{ selected: category === tab.id }"
              role="button" tabindex="0" :aria-pressed="category === tab.id" @tap="filter(tab.id)" @keydown.enter.prevent="filter(tab.id)">
              {{ tab.label }}{{ socialStats?.unread[tab.id] ? ' · ' + socialStats.unread[tab.id] + (tab.id === 'chat' ? ' 个未读会话' : ' 条未读') : '' }}
            </button>
          </view>
          <NavLink class="link inbox-ai" :to="destination('ai','history')">查看 AI 对话历史</NavLink>
        </view>
        <view class="panel stack">
          <view class="inbox-heading"><text class="panel-head">{{ tabs.find(item => item.id === category)?.label }}</text>
            <button v-if="category === 'chat'" class="link" aria-haspopup="dialog" @tap="findError = ''; finding = true">新建会话</button>
            <NavLink v-if="category === 'invitation'" class="link" :to="destination('social','pair-invites')">查看邀请记录</NavLink>
            <button class="chip unread-filter" :class="{ selected: unread }" role="button" tabindex="0" :aria-pressed="unread"
              @tap="filter(category,!unread)" @keydown.enter.prevent="filter(category,!unread)">仅看未读</button>
          </view>
          <template v-if="category === 'chat'">
            <NavLink v-for="item in roomRows" :id="'inbox-' + item.id" :key="item.id" class="row-link inbox-room" :to="destination('social','chat',{ id: item.id, from: 'messages', category: 'chat', messageRef: item.id })"
              @tap="keepReadItemInView(item.id)" @click="keepReadItemInView(item.id)">
              <CommunityAvatar :avatar="item.peer.avatar" />
              <view class="inbox-copy"><text>{{ item.peer.name }}</text><text class="muted small">{{ item.latest }}</text></view>
              <view class="inbox-meta"><text v-if="item.unread" class="gold">未读</text><text class="muted small">{{ time(item.updated_at) }}</text></view>
            </NavLink>
          </template>
          <template v-else>
            <view v-if="category === 'interaction'" class="chips" aria-label="关注互动分类">
              <button class="chip" :class="{ selected: interaction === 'follow' }" :aria-pressed="interaction === 'follow'" @tap="switchInteraction('follow')">新关注</button>
              <button class="chip" :class="{ selected: interaction === 'post' }" :aria-pressed="interaction === 'post'" @tap="switchInteraction('post')">动态互动</button>
            </view>
            <view v-for="notice in noticeRows" :id="'inbox-' + notice.id" :key="notice.id" class="row inbox-notice">
              <button v-if="notice.actor && notice.target_kind === 'community_profile' && notice.target_available !== false"
                class="notice-avatar" :aria-label="'查看' + notice.actor.name + '的公开主页'" @tap="openNotice(notice)">
                <CommunityAvatar :avatar="notice.actor.avatar" />
              </button>
              <CommunityAvatar v-else-if="notice.actor" :avatar="notice.actor.avatar" />
              <view class="inbox-copy">
                <button v-if="notice.target_available !== false" class="link inbox-open" @tap="openNotice(notice)">{{ notice.actor?.name ? notice.actor.name + ' · ' : '' }}{{ notice.title }}</button>
                <text v-else class="inbox-unavailable">{{ notice.title }} · 原内容已不可访问</text>
                <text class="small muted">{{ notice.preview || notice.summary }}</text>
                <text class="small muted">{{ time(notice.created_at) }}</text>
              </view>
              <view class="actions inbox-notice-actions">
                <button v-if="notice.actor && notice.target_kind === 'community_profile' && !notice.following" class="btn notice-follow"
                  :disabled="!!noticeBusy" @tap="followBack(notice)">回关</button>
                <text v-else-if="notice.following" class="small gold">互相关注</text>
                <button v-if="notice.unread" class="btn notice-read" @tap="mark(notice.id)">标记已读</button>
                <text v-else class="muted small">已读</text>
              </view>
            </view>
          </template>
          <text v-if="loading" class="muted" role="status">正在读取…</text>
          <text v-else-if="!(category === 'chat' ? roomRows.length : noticeRows.length)" class="muted">{{ unread ? '没有未读消息。' : '这个分类暂时没有消息。' }}</text>
          <button v-if="cursor" class="btn inbox-more" :disabled="loading" @tap="list(true)">加载更多</button>
        </view>
      </template>

      <view v-else-if="room" class="live-chat-layout">
        <view class="panel stack conversation-nav">
          <NavLink class="link" :to="destination('social','messages')">消息中心</NavLink>
          <NavLink v-for="item in roomRows" :key="item.id" class="row-link" :to="destination('social','chat',{id:item.id})" mode="redirect">
            <text>{{ item.peer.name }}</text><text v-if="item.id === room.id ? room.unread : item.unread" class="gold small">未读</text>
          </NavLink>
        </view>
        <view class="panel private-chat">
          <view class="inbox-heading chat-heading">
            <CommunityAvatar :avatar="room.peer.avatar" />
            <view class="inbox-copy"><text class="panel-head">{{ room.peer.name }}</text><text class="muted small">真人私聊</text></view>
            <button class="btn mobile-peer" :aria-expanded="peerActions" @tap="peerActions = !peerActions">会话操作</button>
          </view>
          <scroll-view class="private-transcript" scroll-y :scroll-into-view="scrollTarget" :lower-threshold="38" @scroll="scroll" @scrolltolower="reachEnd">
            <view class="stack private-transcript-content">
              <button v-if="older" class="link" :disabled="olderLoading" @tap="readOlder">加载更早消息</button>
              <text v-if="!messages.length" class="muted small">还没有消息。</text>
              <view v-for="entry in messages" :id="'dm-' + entry.sequence" :key="entry.id" class="chat-message" :class="{ own: entry.mine }">
                <view class="chat-bubble">
                  <text v-if="entry.kind==='text'" selectable>{{ entry.text }}</text>
                  <button v-else class="link message-card" @tap="showCard(entry)">
                    {{ entry.card?.available && room.can_send ? (entry.card.title || '授权卡片') + ' · 查看摘要' : '卡片已失效' }}
                  </button>
                </view>
                <view class="chat-meta"><text>{{ time(entry.sent_at) }}</text><text v-if="lastSent === entry.id">已发送</text><button v-if="!entry.mine" class="link report-entry"
                  @tap="reportTarget = { id: entry.id }">举报消息</button></view>
              </view>
              <view id="dm-end-a" /><view id="dm-end-b" />
            </view>
          </scroll-view>
          <view class="private-compose stack">
            <button v-if="updated" class="link" @tap="end">回到最新消息</button>
            <text v-if="recovering" class="muted small" role="status">连接暂时中断，恢复后会补读消息。</text>
            <text v-if="chatError" class="error" role="alert">{{ chatError }}</text>
            <view v-if="receivedReport" class="actions" role="status"><text class="muted small">{{ receivedReport }}</text>
              <NavLink v-if="reportedId" class="link" :to="destination('social', 'reports', { id: reportedId })">查看举报进度</NavLink></view>
            <text v-if="!room.can_send" class="notice" role="status">当前关系状态下已暂停发送。</text>
            <template v-else>
              <view v-if="draft" class="notice stack">
                <text class="small">{{ sending ? '正在发送…' : '消息待确认，可沿用原编号重试。' }}</text>
                <view v-if="!sending" class="actions"><button class="btn primary" @tap="send()">重试发送</button><button class="btn" @tap="discard">取消重试</button></view>
              </view>
              <view v-else class="dm-entry">
                <textarea v-model="input" class="field area dm-input" aria-label="私聊消息" placeholder="写一条文字消息…" maxlength="1200" :adjust-position="false" />
                <view class="actions">
                  <button class="btn primary dm-send" role="button" tabindex="0" :disabled="sending || !input.trim()"
                    @tap="send()" @keydown.enter.prevent="send()" @keydown.space.prevent="send()">发送</button>
                  <button class="btn dm-share" @tap="chooseShare">授权卡片</button>
                </view>
              </view>
            </template>
          </view>
        </view>
        <view class="panel stack chat-person" :class="{ 'mobile-open': peerActions }">
          <text class="panel-head">会话与隐私</text>
          <NavLink class="link" :to="destination('social','person',{id:room.peer.id, from:'chat', room:room.id})">查看对方主页</NavLink>
          <NavLink v-if="room.can_send" class="link chat-invite"
            :to="destination('social', 'invite', { recipient: room.peer.id, from: 'chat', room: room.id })">发起合盘邀请</NavLink>
          <button class="btn" @tap="updateBlock(room.peer,true)">拉黑用户</button>
          <button class="btn" @tap="reportTarget = {}">举报此会话</button>
          <NavLink class="link" :to="destination('social','blocks')">管理拉黑名单</NavLink>
        </view>
      </view>
      <text v-else-if="view === 'chat' && !error" class="panel muted">这条会话当前不可访问。</text>
    </template>

    <DetailDialog v-if="finding" title="发起真人私聊" category="消息中心" return-label="返回消息" @close="finding = false">
      <view class="stack">
        <input v-model="username" class="field" maxlength="24" placeholder="输入对方的完整用户名" aria-label="对方用户名" @confirm="startRoom" />
        <text v-if="findError" class="notice" role="alert">{{ findError }}</text>
        <button class="btn primary chat-open" :disabled="changing || !username.trim()" @tap="startRoom">打开会话</button>
      </view>
    </DetailDialog>
    <DetailDialog v-if="view === 'messages' && settings && owner" title="消息设置" return-label="返回消息" @close="settings = false">
      <view class="stack">
        <view class="row"><text>站内未读提醒</text>
          <AppSwitch label="站内未读提醒" :checked="socialStats?.enabled !== false" :disabled="changing || !socialStats" @change="setNoticePreference" /></view>
        <text class="muted small">设置导航入口是否显示提醒。消息中心仍可读消息、标已读。</text>
        <NavLink class="btn" :to="destination('social','blocks')">查看拉黑列表</NavLink>
      </view>
    </DetailDialog>

    <DetailDialog v-if="shares" title="选择授权卡片" category="真人私聊" return-label="返回会话" @close="shares = undefined">
      <view class="stack">
        <text v-if="!shares.length" class="muted">暂无有效的报告或星盘分享摘要。</text>
        <button v-for="item in shares" :key="item.id" class="chat-share-option" :class="{ selected: selectedShare === item.id }"
          role="button" tabindex="0" :aria-pressed="selectedShare === item.id" @tap="selectedShare = item.id"
          @keydown.enter.prevent="selectedShare = item.id" @keydown.space.prevent="selectedShare = item.id">
          <text>{{ item.title }}</text><text class="muted small">{{ time(item.expires_at) }} 到期</text>
        </button>
        <text v-if="selectedCard" class="notice">{{ selectedCard.summary || selectedCard.title }}</text>
        <view class="actions">
          <NavLink class="link" :to="destination('account','shares')">管理分享</NavLink>
          <button v-if="selectedCard" class="btn primary chat-share-send" @tap="sendSelectedCard">发送这张卡片</button>
        </view>
      </view>
    </DetailDialog>
    <DetailDialog v-if="reportTarget" title="提交真人私聊举报" category="消息中心" return-label="返回会话" @close="reportTarget = undefined">
      <view class="stack">
        <text>举报只关联所选消息或会话、被举报账号与原因。</text>
        <SelectField v-model="reportReason" label="选择原因" :options="reasons" />
        <button class="btn primary chat-report-submit" :disabled="changing" @tap="report">提交举报</button>
      </view>
    </DetailDialog>
    <DetailDialog v-if="cardOpen" :title="card?.title || '授权卡片'" category="真人私聊" return-label="返回会话" @close="cardOpen = false">
      <view class="stack">
        <text v-if="cardError" class="notice">{{ cardError }}</text>
        <template v-else-if="card"><text>{{ card.summary || '分享方仅公开标题。' }}</text><text class="muted small">有效期至 {{ time(card.expires_at) }}</text></template>
        <text v-else class="muted" role="status">正在核对卡片权限…</text>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.messages-workspace { gap: 14px; }
.inbox-heading { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.inbox-heading .panel-head { margin-right: auto; }
.inbox-room { display: flex; min-height: 62px; justify-content: flex-start; align-items: center; gap: 12px; }
.inbox-copy { display: grid; flex: 1; gap: 4px; min-width: 0; overflow-wrap: anywhere; text-align: left; }
.inbox-meta, .chat-meta { display: flex; gap: 7px; align-items: center; flex-wrap: wrap; }
.inbox-meta { min-width:0; justify-content:flex-end; text-align:right; }
.chat-heading .inbox-copy { min-width:7em; }
.notice-avatar { display:grid; place-items:center; flex:none; min-width:44px; min-height:44px; padding:0; margin:0; background:transparent; }
.inbox-notice .inbox-copy { justify-items: start; }
.inbox-notice .inbox-copy text { pointer-events: none; }
.live-chat-layout { display: grid; grid-template-columns: minmax(135px,.65fr) minmax(0,2fr) minmax(140px,.63fr); align-items: start; gap: 12px; }
.private-chat { display: grid; grid-template-rows: auto minmax(100px,1fr) auto; min-width: 0; height: min(70vh,720px); padding: 0; overflow: hidden; }
.chat-heading { padding: 12px 14px; border-bottom: 1px solid #ae8a5c42; }
.private-transcript { height: 100%; min-height: 0; overscroll-behavior: contain; }
.private-transcript-content { padding: 12px 14px; gap: 10px; }
.chat-message { max-width: min(84%, 510px); justify-self: start; min-width: 0; }
.chat-message.own { justify-self: end; }
.chat-bubble { padding: 10px 12px; background: #412b51; border: 1px solid #86619872; border-radius: 11px; white-space: pre-wrap; overflow-wrap: anywhere; }
.own .chat-bubble { background: #49364c; border-color: #bd936f77; }
.chat-meta { margin-top: 4px; color: #c7b3ce; font-size: 12px; }
.own .chat-meta { justify-content: flex-end; }
.private-compose { padding: 10px 14px; border-top: 1px solid #ae8a5c42; gap: 7px; background: #24182e; }
.dm-entry { display: grid; gap: 7px; }
.dm-input { min-height: 62px; height: 70px; }
.chat-share-option { display: flex; justify-content: space-between; gap: 10px; margin: 0; padding: 10px 12px;
  text-align: left; color: inherit; background: #32243f; border: 1px solid #bb97ce68; border-radius: 8px; font-size: 14px; }
.chat-share-option.selected { border-color: #e2bb7f; }
.chat-share-option text { pointer-events: none; }
.chat-share-option::after { border: 0; }
.mobile-peer { display: none; }
@media (max-width: 900px) {
  .live-chat-layout { grid-template-columns: minmax(0,1fr); }
  .conversation-nav, .chat-person:not(.mobile-open) { display: none; }
  .chat-person { grid-row: 2; }.mobile-peer { display: inline-flex; }
  .private-chat { height: min(67vh, 610px); height: min(67dvh, 610px); min-height: 310px; }
}
@media (max-width: 767px) {
  .inbox-room { gap:8px; }
  .inbox-meta { display:grid; justify-items:end; max-width:8.5em; gap:1px; }
  .messages-chat { display: flex; flex-direction: column; height: 100%; min-height: 0; gap: 4px; }
  .live-chat-layout { flex: 1; min-height: 0; position: relative; }
  .private-chat { height: 100%; min-height: 0; grid-template-rows: auto minmax(0, 1fr) auto; }
  .chat-person.mobile-open {
    position: absolute;
    top: 60px;
    right: 10px;
    z-index: 1;
    max-height: calc(100% - 65px);
    overflow: auto;
  }
  .dm-entry { grid-template-columns: minmax(0, 1fr) auto; align-items: end; }
  .dm-entry .actions { gap: 4px; }
  .private-compose { padding: 8px; }
  .dm-input { height: 48px; min-height: 44px; }
  .keyboard-open .dm-share, .keyboard-open .chat-person.mobile-open { display: none; }
  .keyboard-open .chat-heading { padding: 4px 8px; }
  .keyboard-open .chat-heading .mobile-peer { display:none; }
}
</style>
