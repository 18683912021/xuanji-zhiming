<script setup lang="ts">
import CopyButton from '../../components/CopyButton.vue'
import { computed, onMounted, ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import AppSwitch from '../../components/AppSwitch.vue'
import NavLink from '../../components/NavLink.vue'
import { ApiError, api, apiMessage, identity, live, restoreIdentity } from '../../shared/api'
import { back, confirmAction, destination, go, toast, urlFor, type Query } from '../../shared/navigation'
import { beijingDay, beijingStamp } from '../../shared/beijingTime'
import { displayDate } from '../../shared/storage'
import { hydrateReport } from '../../features/ai/reports'
import { reports } from '../../features/ai/state'
import { events, refreshCalendarEvents } from '../../features/calendar/events'
import { fetchReading, readings } from '../../features/divination/records'
import { createShare, shares, type SharedItem } from '../../features/account/state'

const props = defineProps<{ view: string; query: Query; appearance?: number }>()
type Preview = { title: string; summary: string }
type ApiShare = Preview & { id: string; created_at: string; expires_at: string; state?: SharedItem['state'] }

const includeSummary = ref(true)
const confirming = ref(false)
const preview = ref<Preview>()
const fetched = ref<SharedItem>()
const error = ref('')
const preparing = ref(live)
const retryShare = ref(false)
const publishing = ref(false)
const member = computed(() => !!identity.value && !identity.value.is_guest)
const reading = computed(() => readings.state.value.find(item => item.id === props.query.id))
const report = computed(() => reports.state.value.find(item => item.id === props.query.report))
const birthday = computed(() => props.query.kind === 'event' && events.state.value.some(item => item.id === props.query.id && item.birthday))
const own = computed(() => shares.state.value.find(item => item.id === props.query.id))
const publicShare = computed(() => live ? fetched.value : own.value)
const linkStates = { active: '有效', expired: '已过期', revoked: '已撤回' }
const stateOf = (item: SharedItem) => item.state === 'revoked' ? 'revoked'
  : item.expiresAt && Date.parse(item.expiresAt) <= Date.now() ? 'expired' : item.state || 'active'
const managedShares = computed(() => {
  const order = ['active', 'expired', 'revoked']
  return [...shares.state.value].sort((a, b) => order.indexOf(stateOf(a)) - order.indexOf(stateOf(b)) || b.createdAt.localeCompare(a.createdAt))
})
const shareGroups = computed(() => [
  { title: '有效链接', links: managedShares.value.filter(item => stateOf(item) === 'active') },
  { title: '历史链接', links: managedShares.value.filter(item => stateOf(item) !== 'active') },
].filter(group => group.links.length))
const projectedExpiry = computed(() => displayDate(beijingDay(new Date(Date.now() + 7 * 86400_000))))
const source = computed(() => {
  if (birthday.value) return { birthday: true, event_id: props.query.id }
  if (report.value?.online) return { report_id: report.value.id }
  if (reading.value?.online) return { reading_id: reading.value.id }
  return undefined
})
const hasLocalPreview = computed(() => Boolean(birthday.value || report.value || reading.value))
const localPreview = computed<Preview>(() => {
  if (birthday.value) return { title: '生日祝福', summary: '愿新的日子有值得期待的发现。' }
  if (report.value) return { title: '解读报告', summary: '一份' + report.value.category + '主题报告，共 ' + report.value.sections.length + ' 个章节。' }
  const item = reading.value
  return {
    title: item?.title?.split(' · ')[0] || '体验摘要',
    summary: item?.kind === 'book' ? item.summary : item?.cards?.map(card => card.name).filter(Boolean).join('、') || '本次完成了一次体验。',
  }
})
const shareFields = computed(() => {
  const parts = preview.value || localPreview.value
  return { title: parts.title, summary: includeSummary.value ? parts.summary : '' }
})
const returnTo = computed(() => {
  if (props.query.kind === 'event') return destination('account', 'event-edit', { id: props.query.id })
  if (props.query.report) return destination('ai', 'report', { id: props.query.report })
  return destination('account', 'result', { id: props.query.id })
})

function fromApi(value: ApiShare): SharedItem {
  return { id: value.id, title: value.title, summary: value.summary, createdAt: value.created_at, expiresAt: value.expires_at, online: true, state: value.state }
}

async function refresh() {
  error.value = ''
  retryShare.value = false
  preview.value = undefined
  preparing.value = true
  if (props.view === 'share') fetched.value = undefined
  try {
    await restoreIdentity()
    if (props.view === 'share') {
      if (!props.query.id || !/^[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(props.query.id)) {
        error.value = '链接不完整，请从分享者发送的原链接打开。'
        return
      }
      fetched.value = fromApi(await api<ApiShare>('/shares/' + props.query.id))
      if (member.value) await refreshOwned().catch(() => undefined)
    } else if (props.view === 'shares' && member.value) {
      await refreshOwned()
    } else if (props.view === 'share-preview') {
      if (props.query.report) await hydrateReport(props.query.report)
      else if (props.query.kind === 'event' && member.value) await refreshCalendarEvents()
      else if (!props.query.kind && props.query.id) await fetchReading(props.query.id)
      if (source.value && member.value) {
        const owner = identity.value?.id
        const next = await api<Preview>('/shares/preview', { method: 'POST', body: source.value })
        if (identity.value?.id !== owner) return
        preview.value = next
      }
    }
  } catch (cause) {
    error.value = apiMessage(cause)
    retryShare.value = props.view === 'share' && (!(cause instanceof ApiError) || cause.status === 0 || cause.status >= 500)
  } finally {
    preparing.value = false
  }
}

async function refreshOwned() {
  const owner = identity.value?.id
  const list = await api<ApiShare[]>('/shares?include_inactive=true')
  if (identity.value?.id === owner) shares.write(list.map(fromApi))
}

onMounted(() => { if (live) void refresh() })
watch(() => props.appearance, () => {
  if (live && props.view === 'share' && !preparing.value) void refresh()
})
watch(() => identity.value?.id, (next, previous) => {
  if (live && next !== previous && !preparing.value && props.view !== 'share') void refresh()
})

async function publish() {
  if (publishing.value || preparing.value || (live && member.value && !preview.value)) return
  if (live && !member.value) {
    void go(destination('login', undefined, { ...props.query, nextView: 'share-preview' }))
    return
  }
  publishing.value = true
  const owner = identity.value?.id
  error.value = ''
  try {
    let id: string | undefined
    if (live && source.value) {
      const created = fromApi(await api<ApiShare>('/shares', { method: 'POST', body: { ...source.value, include_summary: includeSummary.value } }))
      if (owner !== identity.value?.id) return
      shares.write([created, ...shares.state.value.filter(item => item.id !== created.id)])
      id = created.id
    } else if (!live) {
      id = createShare(shareFields.value.title, shareFields.value.summary)
    }
    if (id) void go(destination('account', 'share', { id }))
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    publishing.value = false
  }
}

function revoke(item: SharedItem) {
  const owner = identity.value?.id
  confirmAction('撤回分享', '原链接将失效。', async () => {
    try {
      if (owner !== identity.value?.id) return
      if (item.online) await api('/shares/' + item.id, { method: 'DELETE' })
      if (owner !== identity.value?.id) return
      shares.write(shares.state.value.flatMap(value => value.id !== item.id ? [value] : value.online ? [{ ...value, state: 'revoked' as const }] : []))
      toast('已撤回，原链接已失效。')
      if (fetched.value?.id === item.id) {
        fetched.value = undefined
        error.value = '这份分享已撤回。'
      }
    } catch (cause) {
      error.value = apiMessage(cause)
    }
  })
}

let linkBase = ''
// #ifdef H5
linkBase = location.origin + location.pathname
// #endif
// #ifdef MP-WEIXIN
const configuredWeb = (import.meta.env.VITE_XUANJI_PUBLIC_WEB_URL || '').trim().replace(/#.*$/, '')
if (/^https:\/\/[^/\s?#]+(?:\/[^\s?#]*)?$/i.test(configuredWeb)
  || /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?(?:\/[^\s?#]*)?$/i.test(configuredWeb)) linkBase = configuredWeb
// #endif

function shareUrl(share: SharedItem) {
  if (!linkBase || !share.online || stateOf(share) !== 'active') return ''
  return linkBase + '#' + urlFor(destination('account', 'share', { id: share.id }))
}
</script>

<template>
  <view class="content-width stack">
    <text v-if="preparing" class="panel muted" role="status">正在读取分享内容…</text>
    <template v-else-if="view === 'share-preview'">
      <view v-if="hasLocalPreview" class="split share-workspace" :class="{ 'is-confirming': confirming }">
        <view class="panel stack share-card">
          <AppIcon name="seal" class="share-mark" />
          <text class="muted small">访客预览 · 对外摘要</text><text class="panel-head share-heading">{{ shareFields.title }}</text>
          <text v-if="shareFields.summary">{{ shareFields.summary }}</text>
          <button class="btn primary next-step" @tap="confirming = true">下一步：确认公开内容</button>
          <button class="link next-step" @tap="back(returnTo)">返回原内容</button>
        </view>
        <view class="panel stack share-confirm">
          <text class="panel-head">确认公开内容</text>
          <view class="confirm-fields">
            <text class="gold block">公开标题 · {{ shareFields.title }}</text>
            <text v-if="shareFields.summary" class="block small">公开摘要 · {{ shareFields.summary }}</text>
          </view>
          <view class="switch-row">
            <text>附上公开摘要</text>
            <AppSwitch label="附上公开摘要" :checked="includeSummary" @change="includeSummary = $event" />
          </view>
          <text class="muted small">发布后有效 7 天，预计 {{ projectedExpiry }} 到期，可随时撤回。</text>
          <text v-if="live && member && !source && !error" class="muted small">这份内容还没有可公开的在线记录。</text>
          <text v-if="error" role="alert" class="error">{{ error }}</text>
          <button class="btn primary" :disabled="publishing || (live && member && !preview)" @tap="publish">
            {{ publishing ? '正在生成…' : !live ? '生成本机预览' : member ? '确认并生成分享链接' : '登录后生成分享' }}
          </button>
          <CopyButton v-if="reading?.kind === 'book' && shareFields.summary" :value="shareFields.summary" label="复制公开句子" />
          <button v-if="error && !preview && live" class="btn" @tap="refresh">重新读取</button>
          <button class="link back-step" @tap="confirming = false">返回分享预览</button>
          <button class="link return-source" @tap="back(returnTo)">返回原内容</button>
          <NavLink class="link" :to="destination('account', 'shares')">管理已有分享</NavLink>
        </view>
      </view>
      <view v-else class="panel stack">
        <text>{{ error || '找不到用于分享的内容。' }}</text>
        <NavLink class="link" :to="returnTo">返回原内容</NavLink>
      </view>
    </template>
    <view v-else-if="view === 'shares'" class="panel stack">
      <text v-if="error" role="alert" class="error">{{ error }}</text>
      <button v-if="error" class="btn" @tap="refresh">重新读取</button>
      <NavLink v-if="live && !member" class="btn" :to="destination('login', undefined, { nextView: 'shares' })">登录后管理链接</NavLink>
      <text v-else-if="!shares.state.value.length" class="muted">目前没有有效分享。</text>
      <view v-for="group in shareGroups" :key="group.title" class="stack share-group">
        <text class="panel-head">{{ group.title }}</text>
        <view v-for="item in group.links" :key="item.id" class="row">
          <NavLink v-if="stateOf(item) === 'active'" :to="destination('account', 'share', { id: item.id })">
            <text class="block content-title">{{ item.title }}</text>
            <text class="muted small">{{ item.online ? '有效至 ' + displayDate(beijingStamp(item.expiresAt || '', true)) : '本机预览' }}</text>
          </NavLink>
          <view v-else class="stack"><text>{{ item.title }}</text><text class="muted small">{{ linkStates[stateOf(item)] }} · {{ displayDate(beijingStamp(item.expiresAt || '', true)) }}</text></view>
          <view v-if="stateOf(item) === 'active'" class="actions">
            <CopyButton v-if="item.online && linkBase" :value="shareUrl(item)" label="复制链接" />
            <button class="link" @tap="revoke(item)">撤回</button>
          </view>
        </view>
      </view>
    </view>
    <view v-else-if="publicShare" class="panel stack share-card">
      <AppIcon name="seal" class="share-mark" />
      <text class="muted small">对外摘要</text>
      <text class="panel-head share-heading">{{ publicShare.title }}</text>
      <text v-if="publicShare.summary">{{ publicShare.summary }}</text>
      <text class="muted small">{{ publicShare.online ? '有效至 ' + displayDate(beijingStamp(publicShare.expiresAt || '', true)) : '本机预览' }}</text>
      <text v-if="error" class="error">{{ error }}</text>
      <view class="actions">
        <CopyButton v-if="publicShare.online && linkBase" :value="shareUrl(publicShare)" variant="btn" label="复制分享链接" />
        <!-- #ifdef MP-WEIXIN -->
        <button v-if="publicShare.online" class="btn primary" open-type="share">发给微信好友</button>
        <!-- #endif -->
        <button v-if="own" class="btn" @tap="revoke(own)">撤回分享</button>
        <NavLink class="btn" :to="destination('home')" mode="reLaunch">回到首页</NavLink>
      </view>
    </view>
    <view v-else class="panel stack task-notice">
      <text class="panel-head">分享暂不可用</text>
      <text>{{ error || '这份摘要当前不可用。' }}</text>
      <button v-if="retryShare" class="btn primary" @tap="refresh">重新读取</button>
      <NavLink class="btn" :to="destination('home')" mode="reLaunch">回到首页</NavLink>
    </view>
  </view>
</template>

<style scoped>
.share-card { position: relative; min-height: 230px; align-content: start; padding: 25px; border-color: #b5936991; background: radial-gradient(ellipse at 10% 0%, #4c3554, transparent 75%), #20152a; }
.share-mark { width: 42px; height: 42px; }
.share-heading { color: #f6dda8; font-size: 26px; }
.share-workspace { align-items: start; }
.share-group + .share-group { padding-top: 14px; border-top: 1px solid var(--gilt-edge); }
.share-card .panel-head { line-height: 1.4; }
.next-step, .back-step { display: none; }
@media (max-width: 760px) {
  .next-step, .back-step, .confirm-fields { display: block; }
  .share-confirm, .is-confirming .share-card, .share-confirm .return-source { display: none; }
  .is-confirming .share-confirm { display: grid; }
  .confirm-fields { padding: 12px; border-radius: 8px; background: #211526a6; border: 1px solid #b4866a61; }
}
</style>
