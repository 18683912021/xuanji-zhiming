<script setup lang="ts">
import { computed, ref } from 'vue'
import { onHide, onLoad, onPageScroll, onShareAppMessage, onShow } from '@dcloudio/uni-app'
import PairInvitations from './PairInvitations.vue'
import MessagesWorkspace from './MessagesWorkspace.vue'
import { matchingAvailable, refreshMatchingAvailability } from '../../features/social/availability'
import { refreshSocialStats, socialStats } from '../../features/social/remote'
import { pairViews } from './pairInvites'
import CommunityWorkspace from './CommunityWorkspace.vue'
import MatchingWorkspace from './MatchingWorkspace.vue'
import { identity, live, restoreIdentity, api } from '../../shared/api'
import AppIcon from '../../components/AppIcon.vue'
import { communityPermissions } from '../../features/social/community'
import { silkTexture } from '../../shared/artwork'
import AppShell from '../../components/AppShell.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import SectionHeading from '../../components/SectionHeading.vue'
import { account, feedback, preferences } from '../../features/account/state'
import { readings } from '../../features/divination/records'
import {
  connections,
  notices,
  people,
  rooms,
  type SocialMessage,
} from '../../features/social/state'
import { confirmAction, destination, go, toast, urlFor, type Destination, type Query } from '../../shared/navigation'
import { dateKey, makeId } from '../../shared/storage'

const titles: Record<string, string> = {
  index: '关系与社区',
  matching: '心动匹配',
  birthday: '找同生日的人',
  feed: '社区动态',
  person: '个人主页',
  publish: '发布动态',
  post: '动态详情',
  'profile-edit': '公开资料',
  reports: '我的举报',
  moderation: '社区审核',
  following: '关注与粉丝',
  messages: '消息中心',
  chat: '真人私聊',
  invite: '合盘邀请',
  'pair-invites': '合盘邀请',
  'pair-result': '合盘结果',
  'pair-share': '共享关系摘要',
  blocks: '已拉黑的用户',
}
const query = ref<Query>({})
const view = computed(() => (query.value.view && Object.prototype.hasOwnProperty.call(titles, query.value.view) ? query.value.view : 'index'))
const messagesView = computed(() => view.value === 'messages' || view.value === 'chat' || view.value === 'blocks' ? view.value : undefined)
const inbox = ref<{ resume: () => void; pause: () => void; rememberScroll: (scrollTop: number) => void }>()
const noticeCount = computed(() => Object.values(socialStats.value?.unread || {}).some(Boolean))
onHide(() => { inbox.value?.pause(); community.value?.rememberPosition(); matching.value?.rememberPosition() })
onPageScroll(({ scrollTop }) => { inbox.value?.rememberScroll(scrollTop); community.value?.rememberScroll(scrollTop); pairing.value?.rememberScroll(scrollTop); matching.value?.rememberScroll(scrollTop) })
const tab = ref('私聊')
const matching = ref<{ resume: () => void; rememberPosition: () => void; rememberScroll: (top: number) => void }>()
const matchingView = computed(() => view.value === 'matching' || view.value === 'birthday' ? view.value : undefined)
const community = ref<{ resume: () => void; rememberPosition: () => void; rememberScroll: (top: number) => void }>()
const communityView = computed(() => ['feed', 'person', 'publish', 'post', 'profile-edit', 'following', 'blocks', 'reports', 'moderation'].includes(view.value))
const pairing = ref<{ resume: () => void; rememberScroll: (top: number) => void; shareTarget: () => Destination | undefined }>()
const pairView = computed(() => pairViews.some(item => item === view.value))
const matchingReturn = computed(() => {
  const from = query.value.from
  if (from !== 'birthday' && from !== 'matching') return undefined
  if (!['chat', 'person', 'profile-edit', 'invite', 'pair-result'].includes(view.value)) return undefined
  return destination('social', from, { matchTab: query.value.matchTab === 'saved' ? 'saved' : undefined, matchPeer: query.value.matchPeer })
})
const communityReturn = computed(() => {
  const { from, scope, post, tab, author } = query.value
  if (view.value === 'blocks' && from === 'settings') return destination('account', 'settings')
  if (view.value === 'person' && from === 'following') return destination('social', 'following', { tab, anchor: query.value.id })
  if (view.value === 'chat' && from === 'person' && (query.value.peer || query.value.roomPeer)) return destination('social', 'person', { id: query.value.peer || query.value.roomPeer })
  if (from === 'chat' && ['person','invite','pair-result'].includes(view.value) && query.value.room)
    return destination('social', 'chat', { id: query.value.room })
  if (from === 'messages' && ['chat', 'post', 'person', 'invite', 'pair-result'].includes(view.value))
    return destination('social', 'messages', { category: query.value.category, messageRef: query.value.messageRef,
      inboxKind: query.value.inboxKind })
  if (view.value === 'messages' && from === 'mine') return destination('account')
  if (view.value === 'publish' && post) return destination('social', 'post', { id: post, from: 'feed', scope })
  if (view.value === 'post' && from === 'person' && author) return destination('social', 'person', { id: author })
  if (view.value === 'post' || view.value === 'publish') return destination('social', 'feed', { scope, anchor: view.value === 'post' ? query.value.id : undefined, from: query.value.entryFrom })
  if (view.value === 'feed' && from === 'explore') return destination('explore')
})
const reviewer = ref<string>()
const canReview = computed(() => Boolean(reviewer.value && reviewer.value === identity.value?.id))
const invitationOwner = ref<string>()
const nextCommunityAction = computed(() => {
  const member = identity.value && !identity.value.is_guest
  const unread = socialStats.value?.enabled ? socialStats.value.unread : {}
  if (member && unread.chat) return { title: '有 ' + unread.chat + ' 个未读私聊', to: destination('social', 'messages', { category: 'chat' }), action: '查看私聊' }
  if (member && invitationOwner.value === identity.value?.id) return { title: '有合盘邀请等你确认', to: destination('social', 'pair-invites', { direction: 'received' }), action: '查看收到的邀请' }
  if (member && socialStats.value?.enabled && noticeCount.value) {
    const category = unread.invitation ? 'invitation' : unread.interaction ? 'interaction' : 'activity'
    return { title: '有新的社区消息', to: destination('social', 'messages', { category }), action: '查看消息' }
  }
  if (member && matchingAvailable.value) return { title: '看看今天可以认识谁', to: destination('social', 'matching'), action: '打开心动匹配' }
  return { title: '看看星友公开分享的内容', to: destination('social', 'feed'), action: '浏览公开动态' }
})

async function refreshReviewAccess() {
  if (view.value !== 'index' || !live) return
  await restoreIdentity()
  const member = identity.value
  if (!member || member.is_guest) return
  reviewer.value = undefined
  const [permission, incoming] = await Promise.all([
    communityPermissions().catch(() => undefined),
    api<{ id: string; status: string }[]>('/pair-invitations?direction=received&status=pending&limit=1').catch(() => undefined),
    refreshSocialStats().catch(() => undefined),
  ])
  if (identity.value?.id !== member.id) return
  if (permission?.can_review && identity.value?.id === member.id) reviewer.value = member.id
  invitationOwner.value = incoming?.some(item => item.status === 'pending') ? member.id : undefined
}
onShow(() => { community.value?.resume(); matching.value?.resume(); pairing.value?.resume(); inbox.value?.resume(); void refreshSocialStats().catch(() => undefined); void refreshReviewAccess(); if (view.value === 'index') void refreshMatchingAvailability() })
// #ifdef MP-WEIXIN
onShareAppMessage(() => {
  const share = pairing.value?.shareTarget()
  return share
    ? { title: '命盘说-万象有解 · 八字关系摘要', path: urlFor(share) }
    : { title: '命盘说-万象有解', path: urlFor(destination('home')) }
})
// #endif
const sourceId = ref('')
const input = ref('')
const person = computed(() => people.find((item) => item.id === query.value.id))
const personAllowed = computed(() =>
  person.value && !connections.state.value.blocked.includes(person.value.id) ? person.value : undefined,
)
const room = computed(() => rooms.state.value.find((item) => item.user === query.value.id))
const unreadMessages = computed(
  () =>
    rooms.state.value.filter((item) => item.unread && !connections.state.value.blocked.includes(item.user))
      .length,
)

onLoad((params) => {
  query.value = params || {}
  if (view.value === 'chat' && room.value?.unread)
    rooms.write(
      rooms.state.value.map((item) => (item.user === query.value.id ? { ...item, unread: false } : item)),
    )

})
function personName(id: string) {
  return id === 'self'
    ? account.state.value?.nickname || '观星人'
    : people.find((item) => item.id === id)?.name || '星友'
}
function toggle(key: 'following' | 'blocked' | 'liked' | 'skipped', id: string, add?: boolean) {
  const state = connections.state.value
  const next = add ?? !state[key].includes(id)
  connections.write({
    ...state,
    [key]: next ? [...new Set([...state[key], id])] : state[key].filter((item) => item !== id),
  })
}
function flag(id: string) {
  confirmAction('举报内容', '将这次举报记录到 Mock 环境。', () => {
    feedback.write([
      { id: makeId(), category: '社区举报', text: '举报目标 ' + id, createdAt: dateKey() },
      ...feedback.state.value,
    ])
    toast('举报已记录。')
  })
}
function block(id: string) {
  confirmAction('拉黑用户', '这位用户会从匹配和私聊入口隐藏。', () => {
    toggle('blocked', id, true)
    go(destination('social', 'blocks'), 'replace')
  })
}
function sendMessage(type: SocialMessage['type'] = 'text', value = input.value) {
  const target = room.value
  if (!target || !personAllowed.value || !value.trim()) return
  const message: SocialMessage = { id: makeId(), from: 'me', body: value.trim(), type, date: dateKey() }
  if (
    rooms.write(
      rooms.state.value.map((item) =>
        item.user === target.user ? { ...item, messages: [...item.messages, message] } : item,
      ),
    )
  )
    input.value = ''
}
function pickImage(callback: (path: string) => void) {
  uni.chooseImage({
    count: 1,
    sourceType: ['album'],
    sizeType: ['compressed'],
    success: ({ tempFilePaths }) => {
      const path = Array.isArray(tempFilePaths) ? tempFilePaths[0] : tempFilePaths
      if (path) callback(path)
    },
  })
}
function shareCard() {
  const selected = readings.state.value.find((item) => item.id === sourceId.value)
  if (!selected) return
  confirmAction('发送结果卡', '只分享类型和结果日期。私人问题及出生资料不会发送。', () => {
    sendMessage('card', selected.title.split(' · ')[0] + ' · ' + selected.date)
    sourceId.value = ''
  })
}
</script>

<template>
  <AppShell
    section="social"
    :title="titles[view]"
    :conversation="live && view === 'chat'"
    :back-to="matchingReturn || communityReturn || destination('social', pairView && view !== 'pair-share' && view !== 'pair-invites'
      ? 'pair-invites' : view === 'chat' || view === 'blocks' ? 'messages' : view === 'post' || view === 'publish' ? 'feed' : undefined,
      pairView ? { direction: query.direction, anchor: query.invite } : undefined)"
    :back-label="matchingReturn ? '返回匹配' : communityReturn?.view === 'messages' ? '返回消息中心' : communityReturn?.view === 'chat' ? '返回真人私聊' : pairView && view !== 'pair-share' && view !== 'pair-invites' ? '返回邀请列表'
      : view === 'blocks' && query.from === 'settings' ? '返回设置与隐私' : view === 'chat' || view === 'blocks' ? '返回消息中心' : undefined"
    :detail="view !== 'index'"
  >
    <template v-if="communityView || matchingView" #backdrop><view class="community-mist">
      <image :src="silkTexture" class="community-silk" mode="aspectFill" aria-hidden="true" />
    </view></template>
    <view class="content-width stack" :class="{ 'conversation-content': live && view === 'chat' }">
      <MessagesWorkspace v-if="live && messagesView" :key="messagesView + (query.id || query.peer || '')" ref="inbox" :view="messagesView" :query="query" />
      <CommunityWorkspace v-else-if="communityView" :key="view + (query.id || '') + (query.post || '')" ref="community" :view="view" :query="query" />

      <PairInvitations v-else-if="pairView" :key="view + (query.invite || query.token || '')" ref="pairing" :view="view" :query="query" />

      <template v-else-if="view === 'index'">
        <view class="panel stack community-start">
          <view class="community-start-title"><AppIcon name="match" /><text class="panel-head">{{ nextCommunityAction.title }}</text></view>
          <NavLink class="btn primary" :to="nextCommunityAction.to">{{ nextCommunityAction.action }}</NavLink>
        </view>
        <view class="cols-3">
          <template v-if="matchingAvailable">
            <NavLink class="panel" :to="destination('social', 'matching')">心动匹配</NavLink>
            <NavLink class="panel" :to="destination('social', 'birthday')">找同生日的人</NavLink>
          </template>
          <NavLink class="panel" :to="destination('social', 'feed')">社区动态</NavLink
          ><NavLink class="panel" :to="destination('social', 'messages')">
            <text>消息中心</text>
            <text v-if="(live && socialStats?.enabled && noticeCount) || (!live && preferences.state.value.messages && notices.state.value.some(item => item.unread))" class="gold small"> · 有未读消息</text>
          </NavLink>
          <NavLink v-if="!live || identity && !identity.is_guest" class="panel" :to="destination('social', 'person', { id: 'self' })"
            >我的公开主页</NavLink>
          <NavLink class="panel" :to="destination('social', 'pair-invites')">合盘邀请</NavLink>
          <NavLink v-if="!live || identity && !identity.is_guest" class="panel" :to="destination('social', 'reports')">我的举报</NavLink>
          <NavLink v-if="canReview" class="panel" :to="destination('social', 'moderation')">社区审核</NavLink>
        </view>
      </template>
      <MatchingWorkspace v-else-if="matchingView" :key="matchingView" ref="matching" :view="matchingView" :initial-tab="query.matchTab" :initial-peer="query.matchPeer" />
      <template v-else-if="view === 'messages'">
        <view class="chips"
          ><button
            v-for="name in ['私聊', '关注与互动', '合盘邀请', '活动与提醒']"
            :key="name"
            class="chip"
            :class="{ selected: tab === name }"
            @tap="tab = name"
          >
            {{ name }}{{ name === '私聊' && unreadMessages ? ' ' + unreadMessages : '' }}
          </button></view
        >
        <view class="panel stack">
          <template v-if="tab === '私聊'">
            <NavLink
              v-for="item in rooms.state.value.filter(
                (item) => !connections.state.value.blocked.includes(item.user),
              )"
              :key="item.user"
              class="row-link"
              :to="destination('social', 'chat', { id: item.user })"
              ><view
                ><text class="block">{{ personName(item.user) }}</text
                ><text class="muted small">{{
                  item.messages.at(-1)?.type === 'text' ? item.messages.at(-1)?.body : '会话记录'
                }}</text></view
              ><text v-if="item.unread" class="gold">未读</text></NavLink
            >
          </template>
          <PairInvitations v-else-if="tab === '合盘邀请'" ref="pairing" view="pair-invites" :query="query" embedded />
          <template v-else>
            <button
              v-for="notice in notices.state.value.filter((item) => item.category === tab)"
              :key="notice.id"
              class="row"
              @tap="
                notices.write(
                  notices.state.value.map((item) =>
                    item.id === notice.id ? { ...item, unread: false } : item,
                  ),
                )
              "
            >
              <view
                ><text class="block content-title">{{ notice.title }}</text
                ><text class="muted small">{{ notice.copy }}</text></view
              ><text class="gold">{{ notice.unread ? '标记已读' : '已读' }}</text>
            </button>
          </template>
        </view>
      </template>
      <template v-else-if="view === 'chat'">
        <view v-if="!room || !personAllowed" class="panel muted">当前无法访问这条会话。</view>
        <view v-else class="workspace">
          <view class="panel stack"
            ><text class="panel-head">{{ personName(room.user) }}</text>
            <NavLink class="link" :to="destination('social', 'person', { id: room.user })">查看主页</NavLink
            ><button class="link" @tap="flag(room.user)">举报</button
            ><button class="link" @tap="block(room.user)">拉黑</button>
          </view>
          <view class="panel stack"
            ><text class="notice">Mock 真人私聊 · 消息只写入当前设备。</text>
            <view
              v-for="message in room.messages"
              :key="message.id"
              class="dm"
              :class="{ own: message.from === 'me' }"
            >
              <image
                v-if="message.type === 'image'"
                class="image-preview"
                :src="message.body"
                mode="aspectFit"
              />
              <text v-else>{{ message.type === 'card' ? '结果卡 · ' : '' }}{{ message.body }}</text>
            </view>
            <textarea v-model="input" class="field area" maxlength="500" placeholder="写一条消息" />
            <view class="actions"
              ><button class="btn primary" :disabled="!input.trim()" @tap="sendMessage()">发送</button>
              <button class="btn" @tap="input += ' ✨'">表情 ✨</button
              ><button class="btn" @tap="pickImage((path) => sendMessage('image', path))">图片</button></view
            >
            <view class="actions"
              ><SelectField
                v-model="sourceId"
                label="分享结果卡"
                :options="
                  readings.state.value
                    .filter((item) => item.saved)
                    .map((item) => ({ value: item.id, label: item.title }))
                "
              />
              <button class="btn" :disabled="!sourceId" @tap="shareCard">确认发送卡片</button></view
            >
          </view>
        </view>
      </template>

    </view>
  </AppShell>
</template>
<style scoped>
.community-start { align-items:start; border-color:#a6825f70; background:linear-gradient(135deg,#362343,#1b1229); }
.community-start-title { display:flex; align-items:center; gap:10px; }
.community-start-title :deep(.app-icon) { width:32px; height:32px; }
.community-mist { position:absolute; inset:0; overflow:hidden; background:radial-gradient(ellipse at 74% 20%,#4b32566a,#140d20 76%); }
.community-silk { position:absolute; inset:0; width:100%; height:100%; opacity:.19; }

.dm {
  justify-self: start;
  padding: 9px 12px;
  border-radius: 10px;
  color: var(--text);
  background: #2b1e38;
  max-width: 85%;
  overflow-wrap: anywhere;
}
.dm.own {
  justify-self: end;
  background: #4b345f;
}
</style>
