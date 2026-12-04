<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import { accountStore, ApiError, apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { silkTexture } from '../../shared/artwork'
import { confirmAction, destination, go, toast, type Query } from '../../shared/navigation'
import { beijingStamp } from '../../shared/beijingTime'
import { restorePageViewport, usePageAnchor } from '../../shared/listViewport'
import { signById } from '../../features/catalog/zodiac'
import CommunityAvatar from '../../features/social/CommunityAvatar.vue'
import PublicProfileEditor from './PublicProfileEditor.vue'
import { getMatchPerson } from './matching'
import {
  changeCommunityRelation, communityPageSize, communityPermissions, decidePublication, listPublications, getCommunityPerson, getCommunityPost, getCommunityReceipt, getCommunityReview,
  listCommunityPosts, listCommunityRelations, listCommunityReports, listCommunityReview, ownCommunity, postLabels,
  reactCommunityPost, reasonLabels, reportTypes, reviewCommunityReport, reviewLabels, saveCommunityPost, sendCommunityReport,
  withdrawCommunityPost, type CommunityPost, type OwnProfile, type ProfileCard, type PublicProfile, type ReportReceipt, type ReviewAction, type ReviewRow, type PublicationChannel, type ReviewPublication,
} from '../../features/social/community'

const props = defineProps<{ view: string; query: Query }>()
const member = computed(() => Boolean(identity.value && !identity.value.is_guest))
const administrator = ref(false)
const own = computed(() => props.view === 'person' && (!props.query.id || props.query.id === 'self' || identity.value?.id === props.query.id))
const profile = ref<OwnProfile>()
const person = ref<PublicProfile>()
const entries = ref<CommunityPost[]>([])
const single = ref<CommunityPost>()
const people = ref<ProfileCard[]>([])
const receipts = ref<ReportReceipt[]>([])
const queue = ref<ReviewRow[]>([])
const scope = ref<'all' | 'following' | 'mine'>(props.query.scope === 'following' || props.query.scope === 'mine' ? props.query.scope : 'all')
const relation = ref<'following' | 'followers' | 'mutual'>(props.query.tab === 'followers' || props.query.tab === 'mutual' ? props.query.tab : 'following')
const filter = ref('received')
const targetKind = ref('')
const receipt = ref<ReportReceipt>()
const reviewEntry = ref<ReviewRow>()
const publicationQueue = ref<ReviewPublication[]>([])
const moderationTab = ref<'reports' | PublicationChannel>('reports')
const selectedPublication = ref<ReviewPublication>()
const appendFailed = ref(false)
const scrollToAnchor = usePageAnchor()
const chosenAction = ref<ReviewAction>()
const reviewReason = ref('')
const reviewError = ref('')
const loaded = ref(false)
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const more = ref(false)
const body = ref('')
const publishReview = ref(false)
const morePost = ref<CommunityPost>()
const report = ref<{ kind:'profile' | 'post'; id:string }>()
const reason = ref('')
const detail = ref('')
const postDrafts = accountStore<Record<string, { id: string; body: string }>>('community-post-drafts', {})
const draftKey = props.query.post || 'new'
let created = requestId()
let initializedEdit = false
let generation = 0
let initialReceiptOpened = false
let pageTop = 0
let navigationPosition: { key: string; top: number } | undefined
const positions = new Map<string, number>()
const listKey = computed(() => props.view === 'feed' ? 'feed:' + scope.value : props.view === 'following' ? 'following:' + relation.value : props.view === 'moderation' ? 'moderation:' + moderationTab.value + ':' + filter.value + ':' + targetKind.value : props.view)
const login = computed(() => destination('login', undefined, {
  next: 'social', nextView: props.view, id: props.query.id, post: props.query.post, scope: props.query.scope, from: props.query.from, tab: props.query.tab, messageRef: props.query.messageRef,
  category: props.query.category, inboxKind: props.query.inboxKind, room: props.query.room,
  matchTab: props.query.matchTab, matchPeer: props.query.matchPeer,
}))
const documentId = computed(() => props.query.id || 'self')

const isProfilePublic = computed(() => profile.value?.enabled && !profile.value.suspended)
function name(profile?: ProfileCard) { return profile?.nickname || '观星人' }

const reviewActions = {
  review: { label: '开始审核', effect: '将此条标为处理中。' },
  hide: { label: '隐藏内容', effect: '访客将无法从原入口看到被举报的主页或动态。' },
  dismiss: { label: '结案', effect: '结束本次审核并更新举报进度。' },
  resolve: { label: '记录处理', effect: '更新这条私聊举报的处理进度。' },
}

function updatedAt(value: string) {
  return beijingStamp(value, true)
}

async function refresh(append = false, retain = false) {
  if (!live) { loaded.value = true; return }
  if (append && loading.value) return
  const stamp = ++generation
  appendFailed.value = false
  loading.value = true
  error.value = ''
  try {
    await restoreIdentity()
    const viewer = identity.value?.id
    const current = () => stamp === generation && viewer === identity.value?.id
    if (['profile-edit','publish'].includes(props.view) || own.value) {
      const data = member.value ? await ownCommunity() : undefined
      if (!current() || !member.value) return
      profile.value = data
      if (props.view === 'publish' && !props.query.post) loadDraft('')
    }
    if (props.view === 'person') {
      if (own.value && !isProfilePublic.value) { person.value = undefined; return }
      const id = own.value ? identity.value?.id : documentId.value
      if (!id) return
      if (props.query.from === 'matching' || props.query.from === 'birthday') {
        await getMatchPerson(id, props.query.from === 'birthday' ? 'birthday' : 'discover', props.query.matchTab === 'saved')
        if (!current()) return
      }
      const info = await getCommunityPerson(id)
      if (!current()) return
      person.value = info
      await readRows(entries, (_, cursor) => listCommunityPosts('all', id, cursor), append, retain, current)
    } else if (props.view === 'feed') {
      if (scope.value !== 'all' && !member.value) scope.value = 'all'
      await readRows(entries, (_, cursor) => listCommunityPosts(scope.value, '', cursor, props.query.anchor), append, retain, current)
      if (current() && !append && props.query.anchor && entries.value.some(item => item.id === props.query.anchor)) {
        await nextTick()
        if (current() && props.query.anchor) scrollToAnchor('#community-post-' + props.query.anchor, 96)
      }
    } else if (props.view === 'post' || (props.view === 'publish' && props.query.post)) {
      const id = props.view === 'post' ? props.query.id : props.query.post
      if (!id) { error.value = '链接缺少动态编号。可以从社区动态重新打开。'; return }
      const result = await getCommunityPost(id)
      if (!current()) return
      if (props.view === 'publish' && !result.owner) {
        error.value = '只有发布者可以编辑这条动态。'
        return
      }
      if (props.view === 'post' && props.query.from === 'messages' && result.status !== 'published') {
        throw new ApiError(404, 'community_post_unavailable', '此动态当前不可访问。')
      }
      single.value = result
      if (props.view === 'publish') loadDraft(single.value.body)
    } else if (member.value && (props.view === 'following' || props.view === 'blocks')) {
      await readRows(people, offset => listCommunityRelations(props.view === 'blocks' ? 'blocks' : relation.value, offset,
        props.query.tab === relation.value ? props.query.anchor : undefined), append, retain, current)
      if (current() && !append && props.query.anchor && people.value.some(item => item.id === props.query.anchor)) {
        await nextTick()
        if (current()) scrollToAnchor('#relation-person-' + props.query.anchor, 95)
      }
    } else if (member.value && props.view === 'reports') {
      await readRows(receipts, listCommunityReports, append, retain, current)
      if (current() && props.query.id && !initialReceiptOpened) {
        initialReceiptOpened = true
        await openReceipt(props.query.id)
      }
    } else if (member.value && props.view === 'moderation') {
      const permission = await communityPermissions()
      if (!current()) return
      administrator.value = permission.can_review
      if (!administrator.value) { reviewEntry.value = undefined; queue.value = []; return }
      const channel = moderationTab.value
      if (channel === 'reports') await readRows(queue, offset => listCommunityReview(filter.value, targetKind.value, offset), append, retain, current)
      else await readRows(publicationQueue, offset => listPublications(channel, offset), append, retain, current)
    }
  } catch (cause) {
    if (stamp !== generation) return
    error.value = apiMessage(cause)
    appendFailed.value = append
    if (append) return
    entries.value = []
    person.value = undefined
    single.value = undefined
    more.value = false
  } finally {
    if (stamp === generation) { loading.value = false; loaded.value = true }
  }
}
async function readRows<T extends { id: string }>(list: { value: T[] }, fetchPage: (offset: number, cursor?: T) => Promise<T[]>, append: boolean, retain: boolean, current: () => boolean) {
  const required = retain ? list.value.length : 0
  const rows = append ? [...list.value] : []
  let offset = rows.length
  let next: boolean
  do {
    const page = await fetchPage(offset, rows.at(-1))
    if (!current()) return
    rows.push(...page)
    offset += page.length
    next = page.length === communityPageSize
  } while (next && offset < required)
  list.value = [...new Map(rows.map(item => [item.id, item])).values()]
  more.value = next
}
function rememberScroll(top: number) { pageTop = top }
function rememberPosition() { positions.set(listKey.value, pageTop) }
function rememberLink() {
  let top = pageTop
  // #ifdef H5
  top = window.scrollY
  // #endif
  navigationPosition = { key: listKey.value, top }
}
async function resume() {
  const key = listKey.value
  const top = navigationPosition?.key === key ? navigationPosition.top : positions.get(key)
  await refresh(false, loaded.value)
  if (top === undefined || key !== listKey.value) return
  await restorePageViewport(top)
  // #ifdef H5
  requestAnimationFrame(() => requestAnimationFrame(() => {
    if (key === listKey.value && getCurrentPages().at(-1)?.route === 'pages/social/index') window.scrollTo(0, top)
  }))
  // #endif
  navigationPosition = undefined
}
async function selectScope(value: typeof scope.value) {
  if (value === scope.value) return
  rememberPosition()
  scope.value = value
  entries.value = []
  await resume()
}
async function chooseRelation(value: typeof relation.value) {
  if (relation.value === value) return
  rememberPosition()
  relation.value = value
  people.value = []
  await resume()
}

function loadDraft(defaultBody: string) {
  if (initializedEdit) return
  const draft = postDrafts.state.value[draftKey]
  created = draft?.id || requestId()
  body.value = draft?.body ?? defaultBody
  initializedEdit = true
}
watch(body, value => {
  if (props.view !== 'publish' || !initializedEdit || !member.value) return
  postDrafts.write({ ...postDrafts.state.value, [draftKey]: { id: created, body: value } })
}, { flush: 'sync' })
watch(() => identity.value?.id, (_id, previous) => {
  if (!previous) return
  generation++
  initializedEdit = false
  busy.value = false
  loaded.value = false
  profile.value = person.value = single.value = undefined
  entries.value = []; people.value = []; receipts.value = []; queue.value = []; publicationQueue.value = []; selectedPublication.value = undefined
  administrator.value = false
  body.value = ''
  publishReview.value = false
  morePost.value = undefined
  report.value = undefined
  receipt.value = reviewEntry.value = undefined
  chosenAction.value = undefined
  reviewReason.value = reviewError.value = ''
  initialReceiptOpened = false
  positions.clear()
  navigationPosition = undefined
  void refresh()
}, { flush: 'sync' })

async function run(task: () => Promise<unknown>, message?: string, reload = true) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  const actor = identity.value?.id
  try {
    await task()
    if (actor !== identity.value?.id) return
    if (message) toast(message)
    if (reload) await refresh(false, true)
  } catch (cause) { if (actor === identity.value?.id) { error.value = apiMessage(cause); toast(error.value) } }
  finally { if (actor === identity.value?.id) busy.value = false }
}

function changeFollow(person: PublicProfile) {
  if (!member.value) { go(login.value); return }
  void run(() => changeCommunityRelation(person.id, 'follow', !person.following),
    person.following ? '已取消关注。' : '已关注。')
}
function block(card: ProfileCard) {
  confirmAction('拉黑此用户？', '双方将互相看不到主页与动态，已有关注会解除。', () => run(async () => {
    await changeCommunityRelation(card.id, 'block', true)
    go(destination('social', 'blocks'), 'replace')
  }, '已拉黑。', false))
}
function savePost() {
  const content = body.value.trim()
  const existing = props.query.post
  if (!content || (existing && !single.value?.owner)) return
  const id = existing || created
  const owner = identity.value?.id
  void run(async () => {
    await saveCommunityPost(id, content, Boolean(existing))
    if (owner !== identity.value?.id) return
    const drafts = { ...postDrafts.state.value }
    delete drafts[draftKey]
    postDrafts.write(drafts)
    publishReview.value = false
    await nextTick()
    await go(destination('social', 'post', { id, from: 'feed', scope: 'mine' }), 'replace')
  }, '已提交审核。', false)
}
function reviewPublication(decision: 'approve' | 'reject') {
  const item = selectedPublication.value, channel = moderationTab.value
  if (!item || channel === 'reports') return
  void run(async () => {
    await decidePublication(channel, item, decision)
    selectedPublication.value = undefined
  }, decision === 'approve' ? '已审核通过。' : '已退回发布。')
}
function selectModeration(value: typeof moderationTab.value) {
  if (value === moderationTab.value) return
  moderationTab.value = value
  void refresh()
}
function withdraw(post: CommunityPost) {
  confirmAction('撤回这条动态？', '公开页面和原来的访问地址将停止展示，自己的动态列表会保留撤回状态。', () =>
    run(() => withdrawCommunityPost(post.id), '动态已撤回。'))
}
function flag(kind: 'profile' | 'post', id: string) {
  if (!member.value) { go(login.value); return }
  reason.value = ''
  detail.value = ''
  report.value = { kind, id }
}
function submitFlag() {
  const target = report.value
  if (!target || !reason.value) return
  void run(async () => {
    const owner = identity.value?.id
    const result = await sendCommunityReport(target.kind, target.id, reason.value, detail.value)
    if (owner !== identity.value?.id) return
    report.value = undefined
    await nextTick()
    await go(destination('social', 'reports', { id: result.id }))
  }, '举报已收到。', false)
}
async function openReceipt(id: string) {
  const owner = identity.value?.id
  try {
    const value = await getCommunityReceipt(id)
    if (owner === identity.value?.id) receipt.value = value
  } catch (cause) { if (owner === identity.value?.id) error.value = apiMessage(cause) }
}
async function openReview(id: string) {
  const actor = identity.value?.id
  chosenAction.value = undefined
  reviewReason.value = reviewError.value = ''
  try {
    const value = await getCommunityReview(id)
    if (actor === identity.value?.id) reviewEntry.value = value
  } catch (cause) { if (actor === identity.value?.id) error.value = apiMessage(cause) }
}
async function setReviewFilter(status: string, kind: string) {
  rememberPosition()
  filter.value = status
  targetKind.value = kind
  queue.value = []
  await resume()
}
async function review() {
  const entry = reviewEntry.value
  const action = chosenAction.value
  const note = reviewReason.value.trim()
  const owner = identity.value?.id
  if (!entry || !action || !note || busy.value) return
  busy.value = true
  reviewError.value = ''
  try {
    await reviewCommunityReport(entry.id, action, note)
    if (owner !== identity.value?.id) return
    await openReview(entry.id)
    await refresh(false, true)
  } catch (cause) {
    if (owner !== identity.value?.id) return
    const message = apiMessage(cause)
    if (cause instanceof ApiError && cause.status === 409) {
      await openReview(entry.id)
      await refresh(false, true)
    }
    if (owner === identity.value?.id) reviewError.value = message
  } finally { if (owner === identity.value?.id) busy.value = false }
}

onMounted(() => void refresh())
defineExpose({ refresh, resume, rememberScroll, rememberPosition })
</script>

<template>
  <view class="stack community-workspace">
    <text v-if="!live" class="panel muted">连接账号服务后可使用社区。</text>
    <template v-else>
      <view v-if="error && !['person', 'post'].includes(view) && !(appendFailed && view === 'feed')" class="notice community-error stack" role="alert">
        <text>{{ error }}</text>
        <button v-if="view !== 'publish'" class="link community-retry" :disabled="loading" @tap="refresh(appendFailed)">重试读取</button>
      </view>
      <text v-if="!loaded" class="muted" role="status">正在读取社区资料…</text>
      <template v-else-if="!member && (own || ['profile-edit','publish','following','blocks','reports','moderation'].includes(view))">
        <view class="panel stack community-panel">
          <text>登录后可以管理公开主页与社区互动。</text>
          <NavLink class="btn primary" :to="login">去登录</NavLink>
        </view>
      </template>

      <PublicProfileEditor v-else-if="view === 'profile-edit' && profile" :key="profile.account_id" :original="profile"
        :return-to="query.from === 'birthday' || query.from === 'matching'
          ? destination('social', query.from, { matchTab: query.matchTab === 'saved' ? 'saved' : undefined }) : undefined" />

      <template v-else-if="view === 'feed' || view === 'person' || view === 'post'">
        <view v-if="view === 'feed'" class="section-heading">
          <view class="chips">
            <button class="chip" :class="{selected:scope === 'all'}" @tap="selectScope('all')">全部动态</button>
            <button v-if="member" class="chip" :class="{selected:scope === 'following'}" @tap="selectScope('following')">我的关注</button>
            <button v-if="member" class="chip" :class="{selected:scope === 'mine'}" @tap="selectScope('mine')">我的动态</button>
          </view>
          <NavLink v-if="member" class="btn primary" :to="destination('social', 'publish', { from:'feed', scope })">发布动态</NavLink>
        </view>
        <view v-if="view === 'person' && own && !person && !isProfilePublic" class="panel stack community-panel">
          <text class="panel-head">我的主页未公开</text>
          <text>{{ profile?.suspended ? '主页当前由社区审核隐藏。' : '先设置愿意公开的内容，再开启主页。' }}</text>
          <view class="actions">
            <NavLink class="btn primary" :to="destination('social', 'profile-edit')">编辑公开资料</NavLink>
            <NavLink class="btn" :to="destination('social', 'reports')">我的举报</NavLink>
          </view>
        </view>
        <view v-else class="community-grid" :class="{ 'community-single': view !== 'person' }">
          <view v-if="person && view === 'person'" class="panel stack community-cover">
            <image :src="silkTexture" class="community-paper" mode="aspectFill" aria-hidden="true" />
            <CommunityAvatar :avatar="person.avatar" large />
            <text class="section-title">{{ name(person) }}</text>
            <text v-if="person.bio">{{ person.bio }}</text>
            <view class="chips community-tags">
              <text v-if="person.sign" class="gold">{{ signById(person.sign).name }}</text>
              <text v-if="person.gender" class="gold">性别 {{ person.gender }}</text>
              <text v-if="person.birthday" class="gold">生日 {{ person.birthday }}</text>
              <text v-if="person.personality" class="gold">{{ person.personality }}</text>
            </view>
            <view class="actions">
              <template v-if="person.owner">
                <NavLink class="btn" :to="destination('social', 'following')">关注 {{ person.following_count }}</NavLink>
                <NavLink class="btn" :to="destination('social', 'following', { tab:'followers' })">粉丝 {{ person.followers_count }}</NavLink>
                <NavLink class="btn" :to="destination('social', 'following', { tab:'mutual' })">互相关注</NavLink>
              </template>
              <text v-else class="small muted">关注 {{ person.following_count }} · 粉丝 {{ person.followers_count }}</text>
            </view>
            <template v-if="person.owner">
              <NavLink class="btn primary" :to="destination('social', 'profile-edit')">编辑公开资料</NavLink>
              <NavLink class="link" :to="destination('social', 'reports')">我的举报</NavLink>
            </template>
            <template v-else>
              <button class="btn primary" :disabled="busy" @tap="changeFollow(person)">{{ !member ? '登录后关注' : person.following ? '取消关注' : '关注' }}</button>
              <view v-if="member" class="actions">
                <NavLink class="link" :to="destination('social', 'chat', {
                  peer: person.id, from: query.from === 'matching' || query.from === 'birthday' ? query.from : 'person',
                  matchTab: query.matchTab, matchPeer: query.matchPeer,
                })">真人私聊</NavLink>
                <NavLink class="link" :to="destination('social', 'invite', {
                  recipient: person.id, from: query.from === 'matching' || query.from === 'birthday' ? query.from : undefined,
                  matchTab: query.matchTab, matchPeer: query.matchPeer,
                })">邀请合盘</NavLink>
                <button class="link" @tap="flag('profile', person.id)">举报主页</button>
                <button class="link" @tap="block(person)">拉黑</button>
              </view>
            </template>
          </view>
          <view class="stack community-entries">
            <view v-if="view === 'person' && person" class="section-heading">
              <text class="section-title">主页动态</text>
              <NavLink v-if="person.owner" class="link" :to="destination('social', 'publish')">发布动态</NavLink>
            </view>
            <view v-if="error && (view === 'person' || view === 'post') && !loading" class="panel stack community-panel">
              <text role="status">{{ error }}</text>
              <button v-if="query.id" class="link" @tap="refresh()">重试读取</button>
              <NavLink class="btn" :to="destination('social', 'feed', { scope: query.scope })">回到动态</NavLink>
            </view>
            <view v-for="post in (view === 'post' ? (single ? [single] : []) : entries)" :id="'community-post-' + post.id" :key="post.id" class="panel stack community-panel community-post">
              <NavLink class="community-byline" :to="destination('social', 'person', { id:post.owner ? 'self' : post.author.id })" @tap="rememberLink" @click="rememberLink">
                <CommunityAvatar :avatar="post.author.avatar" />
                <view><text class="panel-head block">{{ name(post.author) }}</text>
                  <text class="muted small">{{ updatedAt(post.created_at) }}<text v-if="post.owner"> · {{ postLabels[post.status] }}</text></text></view>
              </NavLink>
              <text class="community-body" selectable>{{ post.body }}</text>
              <view class="actions">
                <NavLink v-if="view !== 'post'" class="link" :to="destination('social','post',{ id:post.id, from: view, scope, author: person?.id, entryFrom: query.from })" @tap="rememberLink" @click="rememberLink">查看动态</NavLink>
                <button v-if="post.status === 'published'" class="link" :disabled="busy"
                  @tap="member ? run(() => reactCommunityPost(post.id, !post.liked)) : go(login)"
                >{{ post.liked ? '已赞' : '点赞' }} {{ post.likes }}</button>
                <template v-if="post.owner && post.status !== 'withdrawn'">
                  <NavLink class="link" :to="destination('social', 'publish', { post:post.id, from:view, scope })">编辑动态</NavLink>
                  <button v-if="post.status !== 'removed'" class="link" :disabled="busy" @tap="withdraw(post)">撤回动态</button>
                </template>
                <button v-else-if="!post.owner" class="link" aria-haspopup="dialog" @tap="morePost = post">更多</button>
              </view>
            </view>
            <view v-if="!loading && !entries.length && view !== 'post' && !error" class="panel stack muted community-panel">
              <text>{{ scope === 'following' ? '关注的人还没有发布动态。' : '这里还没有动态。' }}</text>
              <button v-if="view === 'feed' && scope === 'following'" class="link" @tap="selectScope('all')">浏览全部动态</button>
            </view>
            <text v-if="loading && view !== 'post'" class="muted small community-loading" role="status">{{ entries.length ? '正在加载更多动态…' : '正在读取动态…' }}</text>
            <view v-if="appendFailed && error && view !== 'post'" class="notice stack community-append-error" role="status">
              <text>{{ error }}</text>
              <button class="link community-retry" @tap="refresh(true)">重试读取</button>
            </view>
            <button v-if="more && view !== 'post' && !error" class="btn community-more" :disabled="loading" @tap="refresh(true)">加载更多动态</button>
            <text v-if="view !== 'post' && entries.length && !more && !loading && !error" class="muted small community-end">没有更多动态了</text>
          </view>
        </view>
      </template>

      <template v-else-if="view === 'publish'">
        <view v-if="!isProfilePublic && !query.post" class="panel stack community-panel">
          <text>先开放主页，再发布动态。</text>
          <NavLink class="btn" :to="destination('social', 'profile-edit')">设置公开主页</NavLink>
        </view>
        <view v-else-if="!query.post || (single?.owner && single.status !== 'withdrawn')" class="panel stack community-panel publish-form">
          <text class="field-label">动态正文</text>
          <text class="muted small">提交审核后，仅自己可见。审核通过且主页开放时，访客可读正文和公开署名。</text>
          <textarea v-model="body" class="field area community-compose" maxlength="700" placeholder="写一段想公开分享的内容" />
          <text class="muted small">{{ body.trim().length }} / 700</text>
          <button class="btn primary" :disabled="busy || !body.trim()" @tap="publishReview = true">预览公开内容</button>
        </view>
      </template>

      <template v-else-if="view === 'following' || view === 'blocks'">
        <view v-if="view === 'following'" class="chips">
          <button class="chip" :class="{selected:relation === 'following'}" @tap="chooseRelation('following')">我关注的人</button>
          <button class="chip" :class="{selected:relation === 'followers'}" @tap="chooseRelation('followers')">关注我的人</button>
          <button class="chip" :class="{selected:relation === 'mutual'}" @tap="chooseRelation('mutual')">互相关注</button>
        </view>
        <view class="panel stack community-panel">
          <view class="row relation-row" v-for="card in people" :id="'relation-person-' + card.id" :key="card.id">
            <view v-if="view === 'blocks'" class="community-byline"><CommunityAvatar :avatar="card.avatar" /><text>{{ name(card) }}</text></view>
            <NavLink v-else class="community-byline" :to="destination('social', 'person', { id:card.id, from:'following', tab:relation })" @tap="rememberLink" @click="rememberLink">
              <CommunityAvatar :avatar="card.avatar" /><text>{{ name(card) }}</text>
            </NavLink>
            <view v-if="view === 'following' && relation !== 'followers'" class="actions">
              <text class="small muted">{{ relation === 'mutual' ? '互相关注' : '已关注' }}</text>
              <button class="link" :disabled="busy" @tap="run(() => changeCommunityRelation(card.id, 'follow', false), '已取消关注。')">取消关注</button>
            </view>
            <button v-if="view === 'blocks'" class="link" :disabled="busy" @tap="run(() => changeCommunityRelation(card.id,'block',false),'已取消拉黑。')">取消拉黑</button>
          </view>
          <text v-if="!people.length && !loading" class="muted">{{ view === 'blocks' ? '还没有拉黑用户。' : '这个列表暂无用户。' }}</text>
        </view>
        <button v-if="more" class="btn" :disabled="loading" @tap="refresh(true)">加载更多</button>
      </template>

      <template v-else-if="view === 'reports'">
        <view class="section-heading"><text class="section-title">举报进度</text>
          <NavLink class="link" :to="destination('account', 'support')">客服与反馈</NavLink></view>
        <view class="panel stack community-panel">
          <button v-for="entry in receipts" :key="entry.id" class="row report-row" aria-haspopup="dialog" @tap="openReceipt(entry.id)">
            <view><text class="block">{{ reportTypes[entry.target_kind] }} · {{ entry.reason }}</text>
              <text class="muted small">最近更新 {{ updatedAt(entry.updated_at) }}</text></view>
            <text class="gold">{{ reviewLabels[entry.status] }}</text>
          </button>
          <text v-if="!receipts.length && !loading" class="muted">你还没有提交过举报。</text>
        </view>
        <button v-if="more" class="btn" :disabled="loading" @tap="refresh(true)">加载更多</button>
      </template>

      <template v-else-if="view === 'moderation'">
        <view v-if="!administrator" class="panel stack"><text>当前账号无审核权限。</text>
          <NavLink class="btn" :to="destination('social', 'reports')">查看我的举报</NavLink></view>
        <template v-else>
          <view class="chips" aria-label="审核队列">
            <button class="chip" :aria-pressed="moderationTab === 'reports'" @tap="selectModeration('reports')">举报审核</button>
            <button class="chip" :aria-pressed="moderationTab === 'wish'" @tap="selectModeration('wish')">愿望发布审核</button>
            <button class="chip" :aria-pressed="moderationTab === 'post'" @tap="selectModeration('post')">动态发布审核</button>
          </view>
          <template v-if="moderationTab !== 'reports'">
            <view v-for="item in publicationQueue" :key="item.id" class="panel stack publication-queue-row">
              <text class="gold small">待审核 · {{ updatedAt(item.created_at) }}</text>
              <text class="community-body">{{ item.body }}</text>
              <button class="btn" :disabled="busy" @tap="selectedPublication = item">查看待审内容</button>
            </view>
            <text v-if="!publicationQueue.length && !loading && !error" class="muted">没有待审核的发布。</text>
            <button v-if="more && !error" class="btn" :disabled="loading" @tap="refresh(true)">加载更多</button>
          </template>
          <template v-else>
          <view class="chips" aria-label="审核状态"><button v-for="item in [{ id:'', name:'全部状态' }, ...Object.entries(reviewLabels).map(([id,name]) => ({ id,name }))]"
            :key="item.id" class="chip" :class="{selected:filter === item.id}" :aria-pressed="filter === item.id" @tap="setReviewFilter(item.id, targetKind)">{{ item.name }}</button></view>
          <view class="chips" aria-label="举报类别"><button v-for="item in [{ id:'', name:'全部类别' }, ...Object.entries(reportTypes).map(([id,name]) => ({ id,name }))]"
            :key="item.id" class="chip" :class="{selected:targetKind === item.id}" :aria-pressed="targetKind === item.id" @tap="setReviewFilter(filter, item.id)">{{ item.name }}</button></view>
          <view v-for="entry in queue" :key="entry.id" class="panel stack community-panel">
            <text class="panel-head">{{ reportTypes[entry.target_kind] }} · {{ entry.reason }}</text>
            <text class="muted small">{{ reviewLabels[entry.status] }} · 最近更新 {{ updatedAt(entry.updated_at) }}</text>
            <button class="link" aria-haspopup="dialog" @tap="openReview(entry.id)">查看审核证据</button>
          </view>
          <text v-if="!queue.length && !loading" class="panel muted">当前没有符合条件的举报。</text>
          <button v-if="more" class="btn" :disabled="loading" @tap="refresh(true)">加载更多</button>
          </template>
        </template>
      </template>
    </template>

    <DetailDialog v-if="receipt" :title="reportTypes[receipt.target_kind]" category="我的举报进度" return-label="返回举报列表" @close="receipt = undefined">
      <view class="stack">
        <text class="gold">{{ reviewLabels[receipt.status] }}</text>
        <text>举报类别 · {{ receipt.reason }}</text>
        <text class="muted small">提交时间 {{ updatedAt(receipt.created_at) }}</text>
        <text class="muted small">最近处理 {{ updatedAt(receipt.updated_at) }}</text>
        <text v-if="receipt.decision === 'hide'">已处理相关内容。</text>
        <text v-else-if="receipt.decision === 'recorded'">已记录本次处理。</text>
        <text v-else-if="receipt.decision === 'no_action'">审核已结束。</text>
        <NavLink class="btn" :to="destination('account','support')">联系支持</NavLink>
      </view>
    </DetailDialog>
    <DetailDialog v-if="reviewEntry && administrator" :title="reportTypes[reviewEntry.target_kind]" category="社区审核证据" return-label="返回审核队列" @close="reviewEntry = undefined">
      <view class="stack">
        <text class="gold">{{ reviewEntry.reason }} · {{ reviewLabels[reviewEntry.status] }}</text>
        <text class="muted small">处理对象 · {{ reportTypes[reviewEntry.target_kind] }} {{ reviewEntry.target_id }}</text>
        <view v-if="reviewEntry.target_kind === 'profile'" class="stack">
          <view class="community-byline"><CommunityAvatar :avatar="reviewEntry.evidence.avatar" /><text>{{ reviewEntry.evidence.nickname || '观星人' }}</text></view>
          <text v-if="reviewEntry.evidence.bio" class="community-body" selectable>{{ reviewEntry.evidence.bio }}</text>
          <view class="community-tags chips">
            <text v-if="reviewEntry.evidence.sign">{{ signById(reviewEntry.evidence.sign).name }}</text>
            <text v-if="reviewEntry.evidence.birthday">生日 {{ reviewEntry.evidence.birthday }}</text>
            <text v-if="reviewEntry.evidence.personality">{{ reviewEntry.evidence.personality }}</text>
          </view>
        </view>
        <template v-else>
          <text v-if="reviewEntry.evidence.author?.nickname" class="muted small">发布人 {{ reviewEntry.evidence.author.nickname }}</text>
          <text class="community-body" selectable>{{ reviewEntry.evidence.body || (reviewEntry.evidence.message_kind === 'card' ? '一张授权卡片' : '本次没有附带正文。') }}</text>
        </template>
        <text v-if="reviewEntry.details" class="community-body muted">举报人补充 · {{ reviewEntry.details }}</text>
        <view v-for="(item, index) in reviewEntry.review_log" :key="index" class="stack review-event">
          <text>{{ item.result }} · {{ updatedAt(item.at) }}</text>
          <text class="muted small">操作者 {{ item.operator_id }}</text><text>{{ item.reason }}</text>
        </view>
        <view v-if="reviewEntry.status === 'received' || reviewEntry.status === 'reviewing'" class="stack">
          <view class="actions">
            <button v-if="reviewEntry.status === 'received'" class="btn" @tap="chosenAction = 'review'">开始审核</button>
            <button v-if="reviewEntry.target_kind === 'chat'" class="btn" @tap="chosenAction = 'resolve'">记录处理</button>
            <button v-else class="btn" @tap="chosenAction = 'hide'">隐藏内容</button>
            <button class="btn" @tap="chosenAction = 'dismiss'">结案</button>
          </view>
          <view v-if="chosenAction" class="notice stack">
            <text>{{ reviewActions[chosenAction].effect }}</text>
            <textarea v-model="reviewReason" class="field area" aria-label="处理理由" maxlength="240" placeholder="输入处理理由" :adjust-position="false" />
            <button class="btn primary" :disabled="busy || !reviewReason.trim()" @tap="review">确认{{ reviewActions[chosenAction].label }}</button>
          </view>
        </view>
        <text v-if="reviewError" class="notice" role="alert">{{ reviewError }}</text>
      </view>
    </DetailDialog>

    <DetailDialog v-if="selectedPublication && administrator" title="审核发布" return-label="返回审核队列" @close="selectedPublication = undefined">
      <view class="stack">
        <text class="community-body" selectable>{{ selectedPublication.body }}</text>
        <view class="actions">
          <button class="btn primary" :disabled="busy" @tap="reviewPublication('approve')">审核通过</button>
          <button class="btn" :disabled="busy" @tap="reviewPublication('reject')">退回发布</button>
        </view>
      </view>
    </DetailDialog>

    <DetailDialog v-if="publishReview" title="预览公开内容" category="公开动态" return-label="继续编辑" @close="publishReview = false">
      <view class="stack">
        <text class="muted small">审核通过后公开 · {{ name(single?.author || (profile ? { id: profile.account_id, nickname: profile.show_nickname ? profile.nickname : undefined } : undefined)) }}</text>
        <text class="community-body" selectable>{{ body.trim() }}</text>
        <text v-if="error" class="notice" role="alert">{{ error }}</text>
        <button class="btn primary" :disabled="busy" @tap="savePost">{{ busy ? '正在保存…' : '提交动态审核' }}</button>
        <button class="btn" :disabled="busy" @tap="publishReview = false">取消公开</button>
      </view>
    </DetailDialog>
    <DetailDialog v-if="morePost" title="动态操作" return-label="返回动态" @close="morePost = undefined">
      <button class="btn" @tap="flag('post', morePost.id); morePost = undefined">举报动态</button>
      <button v-if="member" class="btn" @tap="block(morePost.author); morePost = undefined">屏蔽作者</button>
    </DetailDialog>

    <DetailDialog v-if="report" title="提交社区举报" category="社区与安全" return-label="返回浏览" @close="report = undefined">
      <view class="stack">
        <text class="field-label">举报原因</text>
        <view class="chips"><button v-for="item in reasonLabels" :key="item" class="chip" :class="{selected: reason === item}" @tap="reason = item">{{ item }}</button></view>
        <textarea v-model="detail" class="field area" maxlength="320" :adjust-position="false" placeholder="补充情况（选填）" />
        <button class="btn primary" :disabled="!reason || busy" @tap="submitFlag">提交举报</button>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.community-grid { display:grid; gap:18px; align-items:start; }
.community-panel,.community-cover { border-color:#9a7c605c; background:linear-gradient(145deg,#2e203bdd,#181121e8); box-shadow:inset 0 1px #d6b66c29,0 10px 25px #0c071265; }
.community-cover { position:relative; isolation:isolate; overflow:hidden; background:radial-gradient(ellipse at 20% 12%,#5d436baf,transparent 80%),#1c1226e9; }
.community-paper { position:absolute; inset:0; width:100%; height:100%; opacity:.24; z-index:-1; pointer-events:none; }
.community-byline { display:flex; min-width:0; gap:10px; align-items:center; color:inherit; overflow-wrap:anywhere; }
.community-body { display:block; max-width:42em; white-space:pre-wrap; overflow-wrap:anywhere; line-height:1.75; }
.community-post { background:#211829; }
.report-row { width:100%; border:0; color:inherit; background:transparent; margin:0; text-align:left; }
.report-row::after { border:0; }
.review-event { padding:8px 10px; border-left:2px solid #ad8c60; background:#1c1327; overflow-wrap:anywhere; }
.community-tags { gap:8px 14px; }
.community-compose { min-height:220px; }
.community-workspace .actions,.community-workspace .chips { flex-wrap:wrap; }
.publish-form { max-width:760px; width:100%; }
.community-error { overflow-wrap:anywhere; }
/* #ifdef H5 */
@media (min-width: 900px) {
  .community-grid { grid-template-columns:minmax(245px,.72fr) minmax(0,1.7fr); }
  .community-grid.community-single { grid-template-columns:minmax(0,1fr); max-width:860px; }
  .community-cover { position:sticky; top:calc(var(--shell-header-height) + 16px); }
  .community-entries { grid-column:-2/-1; }
}
 /* #endif */
</style>
