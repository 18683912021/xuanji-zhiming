<script setup lang="ts">
import CopyButton from '../../components/CopyButton.vue'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import AppSwitch from '../../components/AppSwitch.vue'
import NavLink from '../../components/NavLink.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import BaziPairRelations from '../../features/charts/BaziPairRelations.vue'
import CommunityAvatar from '../../features/social/CommunityAvatar.vue'
import { refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { api, ApiError, apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { confirmAction, destination, go, urlFor, type Query } from '../../shared/navigation'
import { restorePageViewport, usePageAnchor } from '../../shared/listViewport'
import {
  pairDirection, pairEndpoint, pairId, pairInbox, pairShare, pairStateLabel, scopes,
  type PairInvitation, type PairResult, type PairScope, type PairSummary,
} from './pairInvites'

const props = defineProps<{ view: string; query: Query; embedded?: boolean }>()
const inviteKey = computed(() => pairId(props.query.invite))
const recipientKey = computed(() => pairId(props.query.recipient || props.query.id))
const shared = computed(() => props.view === 'pair-share')
const isResult = computed(() => props.view === 'pair-result')
const list = computed(() => props.view === 'pair-invites')
const compose = computed(() => props.view === 'invite' && props.query.invite === undefined)
const origin = computed(() => {
  const { from, room, messageRef, category, inboxKind, matchTab, matchPeer } = props.query
  return { from, room, messageRef, category, inboxKind, matchTab, matchPeer }
})
const scrollTo = usePageAnchor()
const member = computed(() => Boolean(identity.value && !identity.value.is_guest))
const login = computed(() => destination('login', undefined, {
  next: 'pair', nextView: props.query.invite !== undefined && !inviteKey.value ? 'pair-invites' : props.view,
  invite: inviteKey.value, recipient: recipientKey.value, ...origin.value, direction: props.query.direction,
}))
const loading = ref(true)
const busy = ref(false)
const error = ref('')
const actionError = ref('')
const entries = ref<PairInvitation[]>([])
const more = ref(false)
const direction = ref(pairDirection(props.query.direction))
const invitation = ref<PairInvitation>()
const result = ref<PairResult>()
const summary = ref<PairSummary>()
const preview = ref<PairSummary>()
const previewOpen = ref(false)
const previewError = ref('')
const detailsOpen = ref(false)
const current = computed(() => result.value?.invitation || invitation.value)
const username = ref('')
const purpose = ref('')
const profile = ref('')
const selectedProfile = computed(() => savedProfiles.value.find(item => item.id === profile.value))
const scope = ref<PairScope>('summary')
const publicLink = ref(false)
const editable = computed(() => compose.value || Boolean(invitation.value?.status === 'pending'))
const canShare = computed(() => Boolean(result.value?.share_token))
const resultDestination = computed(() => destination('social', 'pair-result', { invite: inviteKey.value, direction: direction.value, ...origin.value }))
const returnInbox = computed(() => destination('social', 'pair-invites', { direction: direction.value, anchor: inviteKey.value }))
const scopeOptions = computed<PairScope[]>(() => (compose.value || invitation.value?.scope === 'details') ? ['summary', 'details'] : ['summary'])
const infoTitle = computed(() => current.value ? pairStateLabel(current.value) : '确认共享范围')
const terminalNotice = {
  declined: '本次邀请已拒绝，双方可各自发起新的邀请。',
  withdrawn: '发出方已撤回邀请。',
  expired: '邀请已过期，发出方可重新发起。',
  revoked: '共享已撤销，双方的结果和匿名链接已关闭。',
} as const
const statusNotice = computed(() => {
  const status = current.value?.status
  return status && status in terminalNotice ? terminalNotice[status as keyof typeof terminalNotice] : ''
})
const profilesLink = destination('account', 'profile-edit')
const pageSize = 20
let epoch = 0
let lastCreation: { key: string; content: string } | undefined
let pageTop = 0

function dateTime(value: string) {
  const local = new Date(value)
  const pad = (part: number) => String(part).padStart(2, '0')
  return local.getFullYear() + '年' + (local.getMonth() + 1) + '月' + local.getDate() + '日 ' +
    pad(local.getHours()) + ':' + pad(local.getMinutes())
}

function setInvitation(item: PairInvitation) {
  const changed = item.revision !== invitation.value?.revision
  invitation.value = item
  if (changed) {
    scope.value = 'summary'
    publicLink.value = false
    profile.value = item.sender_profile_id || ''
  }
}

async function readList(offset: number) {
  return api<PairInvitation[]>(pairEndpoint + '?direction=' + direction.value + '&limit=' + pageSize + '&offset=' + offset
    + (props.query.anchor && pairDirection(props.query.direction) === direction.value ? '&anchor=' + encodeURIComponent(props.query.anchor) : ''))
}

async function refresh(retain = false) {
  const phase = ++epoch
  loading.value = true
  error.value = ''
  result.value = undefined
  summary.value = undefined
  preview.value = undefined
  previewOpen.value = false
  try {
    if (!live) return
    if (shared.value) {
      const token = pairId(props.query.token)
      if (!token) throw new ApiError(404, 'pair_share_unavailable', '这份共享摘要当前不可访问。')
      const value = await api<PairSummary>(pairEndpoint + '/shared/' + token)
      if (phase === epoch) summary.value = value
      return
    }
    await restoreIdentity()
    if (phase !== epoch || !member.value) return
    if (compose.value) {
      await refreshBirthProfiles()
      if (phase === epoch && !profile.value) profile.value = savedProfiles.value[0]?.id || ''
      return
    }
    if (list.value) {
      const kept = retain ? entries.value.length : 0
      const items: PairInvitation[] = []
      let next: boolean
      do {
        const data = await readList(items.length)
        if (phase !== epoch) return
        items.push(...data)
        next = data.length === pageSize
      } while (next && items.length < kept)
      entries.value = items
      more.value = next
      return
    }
    if (!inviteKey.value) throw new ApiError(404, 'pair_invitation_unavailable', '这份合盘邀请当前不可访问。')
    const endpoint = pairEndpoint + '/' + inviteKey.value
    if (isResult.value) {
      const data = await api<PairResult>(endpoint + '/result')
      if (phase === epoch) result.value = data
    } else {
      const detail = await api<PairInvitation>(endpoint)
      if (phase !== epoch) return
      setInvitation(detail)
      if (detail.status === 'pending') {
        await refreshBirthProfiles()
        if (phase === epoch && detail.direction === 'received' && !profile.value) profile.value = savedProfiles.value[0]?.id || ''
      }
    }
  } catch (cause) {
    if (phase === epoch) error.value = apiMessage(cause)
  } finally {
    if (phase === epoch) loading.value = false
  }
}

async function loadMore() {
  if (busy.value) return
  const phase = epoch
  busy.value = true
  actionError.value = ''
  try {
    const data = await readList(entries.value.length)
    if (epoch === phase) { entries.value = [...entries.value, ...data]; more.value = data.length === pageSize }
  } catch (cause) {
    if (epoch === phase) actionError.value = apiMessage(cause)
  } finally {
    busy.value = false
  }
}

function newDirection(value: typeof direction.value) {
  if (value === direction.value || busy.value) return
  direction.value = value
  pageTop = 0
  entries.value = []
  actionError.value = ''
  void refresh()
}

async function submit(action: 'send' | 'accept' | 'decline' | 'withdraw' | 'profile' | 'revoke') {
  if (busy.value) return
  busy.value = true
  const owner = identity.value?.id
  actionError.value = ''
  try {
    if (action === 'send') {
      const body = {
        ...(recipientKey.value ? { recipient_id: recipientKey.value } : { username: username.value.trim().toLowerCase() }),
        purpose: purpose.value.trim(), profile_id: profile.value, scope: scope.value, public_link: publicLink.value,
      }
      const content = JSON.stringify(body)
      if (lastCreation?.content !== content) lastCreation = { key: requestId(), content }
      const item = await api<PairInvitation>(pairEndpoint, { method: 'POST', body, key: lastCreation.key })
      if (owner === identity.value?.id) await go(destination('social', 'invite', { invite: item.id, direction: direction.value, ...origin.value }), 'replace')
      return
    }
    const item = current.value
    if (!item) return
    const body = action === 'accept'
      ? { profile_id: profile.value, revision: item.revision, scope: scope.value, public_link: publicLink.value }
      : action === 'profile' ? { profile_id: profile.value, revision: item.revision } : undefined
    const changed = await api<PairInvitation>(pairEndpoint + '/' + item.id + '/' + action, {
      method: action === 'profile' ? 'PUT' : 'POST', body,
    })
    if (owner !== identity.value?.id) return
    setInvitation(changed)
    if (action === 'profile') actionError.value = '邀请档案已确认。'
    if (action === 'revoke') {
      result.value = undefined
      if (isResult.value) await go(destination('social', 'invite', { invite: item.id, direction: direction.value, ...origin.value }), 'replace')
    }
  } catch (cause) {
    if (owner !== identity.value?.id) return
    const message = apiMessage(cause)
    if (cause instanceof ApiError && [409, 410].includes(cause.status)) await refresh()
    actionError.value = message
  } finally {
    if (owner === identity.value?.id) busy.value = false
  }
}

function confirmInvitation() {
  if (!selectedProfile.value || busy.value) return
  const link = publicLink.value ? '双方都同意后可生成匿名摘要链接。' : '结果仅供邀请双方查看。'
  confirmAction('核对后发送邀请', '你的档案为「' + selectedProfile.value.name + '」。拟共享' + scopes[scope.value] + '。' + link, () => { void submit('send') })
}

function confirmConsent() {
  if (!selectedProfile.value || !invitation.value || busy.value) return
  const name = selectedProfile.value.name
  const audience = publicLink.value ? '持链接者也可以查看匿名关系摘要。' : '结果仅供邀请双方查看。'
  confirmAction('确认共享范围', '使用档案「' + name + '」计算，双方共享' + scopes[scope.value] + '。' + audience,
    () => { void submit('accept') })
}

function confirmRevoke() {
  confirmAction('撤销共享', '双方的结果、历史结果入口和已发出的摘要链接都会关闭。', () => { void submit('revoke') })
}

function shareTarget() {
  const token = preview.value && result.value?.share_token
  return token ? pairShare(token) : undefined
}

async function previewShare() {
  const token = result.value?.share_token
  if (!token) return
  const phase = epoch
  previewOpen.value = true
  previewError.value = ''
  preview.value = undefined
  try {
    const value = await api<PairSummary>(pairEndpoint + '/shared/' + token)
    if (epoch === phase) preview.value = value
  } catch (cause) { if (epoch === phase) previewError.value = apiMessage(cause) }
}

// #ifdef H5
function shareUrl() {
  const target = shareTarget()
  return target ? window.location.origin + window.location.pathname + '#' + urlFor(target) : ''
}
// #endif

async function resume() {
  const top = pageTop
  await refresh(true)
  if (list.value && top > 0) void restorePageViewport(top)
}
function rememberScroll(top: number) { if (list.value) pageTop = top }
defineExpose({ resume, rememberScroll, shareTarget })
watch(() => invitation.value, (item, _, cleanup) => {
  if (item?.status !== 'pending') return
  const ms = Math.max(500, new Date(item.expires_at).getTime() - Date.now() + 250)
  const timer = setTimeout(() => { void refresh() }, ms)
  cleanup(() => clearTimeout(timer))
})
onMounted(async () => {
  await refresh()
  if (list.value && props.query.anchor && entries.value.some(item => item.id === props.query.anchor)) {
    await nextTick()
    scrollTo('#pair-row-' + props.query.anchor, 95)
  }
})
watch(() => identity.value?.id, (_current, before) => {
  if (!before || shared.value) return
  invitation.value = undefined
  result.value = undefined
  entries.value = []
  profile.value = ''
  purpose.value = ''
  username.value = ''
  scope.value = 'summary'
  publicLink.value = false
  busy.value = false
  lastCreation = undefined
  void refresh()
}, { flush: 'sync' })
onBeforeUnmount(() => { epoch++ })
</script>

<template>
  <view class="stack pair-workspace">
    <view v-if="loading" class="panel muted" role="status">加载中…</view>
    <view v-else-if="!live || error || (!shared && !member)" class="panel stack">
      <text class="panel-head">{{ !live ? '合盘邀请暂不可用' : error ? '当前无法查看' : '登录后查看合盘邀请' }}</text>
      <text v-if="error" class="muted">{{ error }}</text>
      <text v-else-if="!live" class="muted">合盘邀请需要连接账号服务。</text>
      <text v-else class="muted">请使用参与这次邀请的账号。</text>
      <view class="actions">
        <NavLink v-if="live && !member && !shared" class="btn primary" :to="login">登录</NavLink>
        <NavLink v-if="isResult && inviteKey" class="btn" :to="destination('social', 'invite', { invite: inviteKey })">查看邀请状态</NavLink>
        <NavLink v-if="!embedded && !list && !shared" class="btn" :to="returnInbox">返回邀请列表</NavLink>
        <NavLink v-else-if="shared" class="btn" :to="destination('social')">返回关系与社区</NavLink>
        <button v-if="error && !isResult" class="btn" @tap="refresh">重试</button>
      </view>
    </view>

    <view v-else-if="list" class="panel stack">
      <view class="pair-heading">
        <text class="panel-head">合盘邀请</text>
        <NavLink class="btn primary" :to="destination('social', 'invite')">发起邀请</NavLink>
      </view>
      <view class="chips" aria-label="邀请方向">
        <button v-for="option in (['all', 'received', 'sent'] as const)" :key="option" class="chip"
          :class="{ selected: direction === option }" :aria-pressed="direction === option" @tap="newDirection(option)">
          {{ { all: '全部', received: '收到的', sent: '发出的' }[option] }}
        </button>
      </view>
      <text v-if="!entries.length" class="muted">这里会显示你的合盘邀请和状态。</text>
      <NavLink v-for="item in entries" :id="'pair-row-' + item.id" :key="item.id" class="row-link pair-list-row" :to="destination('social', 'invite', { invite: item.id, direction })">
        <view class="pair-list-name">
          <text class="block">{{ item.direction === 'sent' ? '发给 ' + item.recipient : '来自 ' + item.sender }}</text>
          <text class="muted small">{{ dateTime(item.created_at) }}</text>
        </view>
        <text class="gold">{{ pairStateLabel(item) }}</text>
      </NavLink>
      <button v-if="more" class="btn" :disabled="busy" @tap="loadMore">加载更多</button>
      <text v-if="actionError" class="notice" role="status">{{ actionError }}</text>
    </view>

    <view v-else-if="compose" class="panel stack">
      <view class="pair-heading">
        <view class="pair-identity"><view class="pair-seal"><AppIcon name="seal" /></view><text class="panel-head">发起合盘邀请</text></view>
        <NavLink class="btn" :to="pairInbox">邀请记录</NavLink>
      </view>
      <text class="muted">双方各自选择出生档案并同意共享范围后才生成结果。邀请发出后保留 7 天，双方可查看获准的结果。</text>
      <label v-if="!recipientKey" class="stack">
        <text class="field-label">对方的账号名</text>
        <input v-model="username" class="field" maxlength="24" placeholder="输入对方登录所用的账号名" aria-label="对方的账号名" />
      </label>
      <text v-else class="small muted">邀请对象为你方才选择的社区成员。</text>
      <label class="stack">
        <text class="field-label">合盘用途</text>
        <textarea v-model="purpose" class="field area" maxlength="220" placeholder="例如，一起看看八字关系" aria-label="合盘用途" />
      </label>
      <template v-if="savedProfiles.length">
        <BirthProfilePicker v-model="profile" label="你的出生档案" :items="savedProfiles" :disabled="busy" />
      </template>
      <NavLink v-else class="btn" :to="profilesLink">新增出生档案</NavLink>
      <view class="stack">
        <text class="field-label">拟共享范围</text>
        <view class="chips">
          <button v-for="item in scopeOptions" :key="item" class="chip" :class="{ selected: scope === item }"
            :aria-pressed="scope === item" :disabled="busy" @tap="scope = item">{{ scopes[item] }}</button>
        </view>
        <text class="small muted">摘要显示各类关系的数量，明细还会显示对应的柱位和干支。出生日期、时间和地点留在档案中。</text>
        <view class="row pair-toggle">
          <text>允许双方同意后生成匿名摘要链接</text>
          <AppSwitch label="允许双方同意后生成匿名摘要链接" :checked="publicLink" :disabled="busy" @change="publicLink = $event" />
        </view>
      </view>
      <text v-if="actionError" class="notice" role="status">{{ actionError }}</text>
      <view class="actions">
        <button class="btn primary" :disabled="busy || !selectedProfile || !purpose.trim() || (!recipientKey && !username.trim())" @tap="confirmInvitation">核对并发送邀请</button>
      </view>
    </view>

    <template v-else>
      <view v-if="current" class="panel stack">
        <view class="pair-heading">
          <view class="pair-identity"><view class="pair-seal"><AppIcon name="seal" /></view><text class="panel-head">{{ infoTitle }}</text></view>
          <text v-if="current.status === 'pending' || current.status === 'expired'" class="small gold">{{ dateTime(current.expires_at) }} 到期</text>
        </view>
        <view class="pair-people">
          <view class="pair-party"><CommunityAvatar /><view><text class="small muted block">邀请方</text><text class="block pair-name content-title">{{ current.sender }}</text></view></view>
          <view class="pair-party"><CommunityAvatar /><view><text class="small muted block">被邀请方</text><text class="block pair-name content-title">{{ current.recipient }}</text></view></view>
        </view>
        <text class="pair-purpose">{{ current.purpose }}</text>
        <text class="small muted" v-if="!result">邀请方提供{{ scopes[current.scope] }}{{ current.public_link ? '，可另行确认匿名摘要链接。' : '，仅双方可查看。' }}</text>
        <template v-if="editable && invitation">
          <template v-if="savedProfiles.length">
            <BirthProfilePicker v-model="profile" label="你的出生档案" :items="savedProfiles" :disabled="busy" />
          </template>
          <NavLink v-else class="btn" :to="profilesLink">新增出生档案</NavLink>
          <template v-if="current.direction === 'received'">
            <text class="field-label">确认共享范围</text>
            <view class="chips">
              <button v-for="item in scopeOptions" :key="item" class="chip" :class="{ selected: scope === item }"
                :aria-pressed="scope === item" :disabled="busy" @tap="scope = item">{{ scopes[item] }}</button>
            </view>
            <text class="small muted">双方可查看你选择的关系结果。出生日期、时间和地点留在档案中。</text>
            <view v-if="current.public_link" class="row pair-toggle">
              <text>允许持链接者查看匿名摘要</text>
              <AppSwitch label="允许持链接者查看匿名摘要" :checked="publicLink" :disabled="busy" @change="publicLink = $event" />
            </view>
            <view class="actions">
              <button class="btn primary" :disabled="busy || !selectedProfile" @tap="confirmConsent">确认共享范围并同意</button>
              <button class="btn" :disabled="busy" @tap="submit('decline')">拒绝邀请</button>
            </view>
          </template>
          <template v-else>
            <text class="small muted">现在等对方选择档案。若你修改了出生资料，可重新确认邀请使用的档案。</text>
            <view class="actions">
              <button class="btn" :disabled="busy || !selectedProfile" @tap="submit('profile')">更新邀请档案</button>
              <button class="btn" :disabled="busy" @tap="submit('withdraw')">撤回邀请</button>
            </view>
          </template>
        </template>
        <view v-else-if="current.status === 'accepted'" class="actions">
          <NavLink v-if="!isResult" class="btn primary" :to="resultDestination">查看合盘结果</NavLink>
          <button class="btn" :disabled="busy" @tap="confirmRevoke">撤销共享</button>
        </view>
        <text v-else-if="statusNotice" class="notice" role="status">{{ statusNotice }}</text>
        <text v-if="actionError" class="notice" role="status">{{ actionError }}</text>
      </view>

      <view v-if="result || summary" class="panel stack pair-result">
        <view class="pair-heading">
          <text class="panel-head">八字关系摘要</text>
          <text class="small muted">{{ result ? scopes[result.scope] : '匿名共享摘要' }}</text>
        </view>
        <view v-if="result?.observation" class="stack pair-observation">
          <text>{{ result.observation.situation }}</text>
          <text class="gold">可以问对方「{{ result.observation.question }}」</text>
        </view>
        <button v-if="result" class="link pair-details-toggle" :aria-expanded="detailsOpen" @tap="detailsOpen = !detailsOpen">{{ detailsOpen ? '收起关系依据' : '查看关系依据' }}</button>
        <template v-if="!result || detailsOpen">
          <view class="pair-counts">
            <view v-for="item in (result || summary)?.counts" :key="item.name" class="pair-count">
              <text class="muted small">{{ item.name }}</text><text class="gold">{{ item.count }}</text>
            </view>
          </view>
          <text v-if="result?.observation?.rule" class="muted small">这条相处观察取自{{ result.observation.rule }}。</text>
          <text class="muted small">按双方可确定的柱位计算，数量表示规则匹配次数。</text>
          <view v-if="result?.coverage" class="stack pair-coverage">
            <text>发出方 {{ current?.sender }} · 可确认 {{ result.coverage.sender.length }}/4 柱 · {{ result.coverage.sender.join('、') || '待确认' }}</text>
            <text>接收方 {{ current?.recipient }} · 可确认 {{ result.coverage.recipient.length }}/4 柱 · {{ result.coverage.recipient.join('、') || '待确认' }}</text>
          </view>
          <BaziPairRelations v-if="result?.details" :relations="result.details" title="关系明细"
            :first-label="current?.sender || '邀请方'" :second-label="current?.recipient || '被邀请方'" />
        </template>
        <button v-if="canShare" class="btn pair-details-toggle" @tap="previewShare">预览匿名摘要</button>
      </view>
      <view class="actions">
        <NavLink v-if="!shared" class="btn" :to="returnInbox">返回邀请列表</NavLink>
        <NavLink v-else class="btn" :to="destination('social')">返回关系与社区</NavLink>
      </view>
    </template>
    <DetailDialog v-if="previewOpen" title="匿名摘要预览" category="持链接者可见" return-label="返回合盘" @close="previewOpen = false">
      <view class="stack">
        <text v-if="previewError" class="notice" role="alert">{{ previewError }}</text>
        <template v-else-if="preview">
          <view v-for="item in preview.counts" :key="item.name" class="pair-count"><text>{{ item.name }}</text><text>{{ item.count }}</text></view>
          <!-- #ifdef H5 -->
          <CopyButton variant="btn primary" :value="shareUrl()" label="复制匿名摘要链接" />
          <!-- #endif -->
          <!-- #ifdef MP-WEIXIN -->
          <button class="btn primary" open-type="share">分享匿名摘要</button>
          <!-- #endif -->
        </template>
        <text v-else class="muted" role="status">正在核对链接权限…</text>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.pair-heading, .pair-identity, .pair-party { display: flex; align-items: center; gap: .65rem; }
.pair-heading { flex-wrap: wrap; justify-content: space-between; }
.pair-people, .pair-counts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .6rem; }
.pair-party, .pair-count { background: rgba(49, 28, 65, .36); border-radius: .75rem; padding: .65rem; min-width: 0; }
.pair-seal { display: grid; place-items: center; color: #f2d59b; border: 1px solid #8e7248; flex: 0 0 auto; width: 2rem; height: 2rem; border-radius: .45rem; background: #543449; }
.pair-count { display: flex; justify-content: space-between; gap: .3rem; }
.pair-name, .pair-purpose { overflow-wrap: anywhere; }
.pair-list-name { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.pair-list-row > .gold { flex: 0 0 auto; }
.pair-toggle { display: flex; align-items: center; justify-content: space-between; gap: .6rem; text-align: left; }
.pair-toggle { min-height:44px; white-space:normal; }
.pair-observation { padding:12px; border-left:2px solid #bd9a62; background:#251932; }
.pair-details-toggle { justify-self:start; }
.pair-coverage { font-size:14px; color:#d6c5dd; }
@media (min-width: 680px) {
  .pair-counts { grid-template-columns: repeat(4, minmax(0, 1fr)); }
}
</style>
