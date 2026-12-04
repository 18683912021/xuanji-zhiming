<script setup lang="ts">
import CopyButton from '../../components/CopyButton.vue'
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import ActionDock from '../../components/ActionDock.vue'
import AppIcon from '../../components/AppIcon.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SharePosterButton from '../../components/SharePosterButton.vue'
// #ifdef MP-WEIXIN
import WechatReportPurchase from './WechatReportPurchase.vue'
// #endif
import { apiMessage, identity, live, restoreIdentity } from '../../shared/api'
import { silkTexture } from '../../shared/artwork'
import { confirmAction, destination, toast, urlFor, type Query } from '../../shared/navigation'
import { benefitReturn, returnToBenefitTask } from '../../features/commerce/benefitFlow'
import {
  beijingTime, benefitPageSize, benefits, fetchQuotaEntries, fetchStarEntries, loadBenefits, quotaStatus,
  type QuotaEntry, type QuotaKind, type StarEntry,
} from '../../features/commerce/benefits'

const props = defineProps<{ view: string; context: Query }>()
const member = computed(() => !!identity.value && !identity.value.is_guest)
const loading = ref(true)
const changing = ref(false)
const rowsLoading = ref(false)
const error = ref('')
const rowsError = ref('')
const quotaRows = ref<QuotaEntry[]>([])
const coins = ref<StarEntry[]>([])
const filter = ref('')
const more = ref(false)
const detail = ref<QuotaEntry | StarEntry>()
const rules = ref(false)
const reset = computed(() => beijingTime(benefits.value?.reset_at))
const returnTask = computed(() => benefitReturn(props.context))
const focus = computed(() => props.context.origin === 'preview' ? 'report'
  : ['chat', 'new', 'report'].includes(props.context.origin || '') ? 'ai' : undefined)
const quotaKinds = computed<QuotaKind[]>(() => {
  const kinds: QuotaKind[] = props.view === 'index' && focus.value ? [focus.value] : ['ai', 'deep', 'report']
  return kinds.filter(key => benefits.value?.quotas[key])
})
const login = computed(() => destination('login', undefined, { next:'commerce', nextView:props.view, ...props.context }))
const benefitPage = (view: string) => destination('commerce', view, props.context)
const labels = { ai: '对话额度', report: '报告额度', deep: '深度解读' }
const states = { consumed: '已结算 · 1 次', reserved: '正在暂占 · 1 次', released: '已释放 · 0 次' }
const planName = computed(() => benefits.value?.trial.status === 'active' ? '会员试用' : '免费体验')
const historySize = computed(() => props.view === 'wallet' ? coins.value.length : quotaRows.value.length)
const pinned = computed(() => !!returnTask.value || props.view === 'member' || props.view === 'wallet')
let nextOffset = 0

function quotaLabel(kind: QuotaKind) {
  const state = quotaStatus(benefits.value, kind)
  if (state === 'all_reserved') return '剩余次数正在暂占'
  if (state === 'exhausted') return '今日额度已用完'
  return '可继续使用'
}

function starAmount(delta: number) {
  return (delta > 0 ? '+' : '') + delta + ' 星币'
}
let timer: ReturnType<typeof setTimeout> | undefined
let historyRequest = 0
let loadRequest = 0

async function load() {
  const stamp = ++loadRequest
  loading.value = true
  error.value = ''
  try {
    await restoreIdentity(false, true)
    if (stamp !== loadRequest || !live || !member.value) return
    await loadBenefits()
    if (stamp === loadRequest && ['index','wallet','member'].includes(props.view)) await readHistory()
  } catch (cause) { if (stamp === loadRequest) error.value = apiMessage(cause) }
  finally { if (stamp === loadRequest) loading.value = false }
}

async function readHistory(append = false) {
  if (!member.value || (append && rowsLoading.value)) return
  const mine = ++historyRequest
  const owner = identity.value?.id
  const current = () => mine === historyRequest && owner === identity.value?.id
  rowsLoading.value = true
  rowsError.value = ''
  try {
    const offset = append ? nextOffset : 0
    if (props.view === 'index') {
      const [stars, usage] = await Promise.allSettled([fetchStarEntries(0, 3), fetchQuotaEntries(0, focus.value, 3)])
      if (!current()) return
      if (stars.status === 'fulfilled') coins.value = stars.value.slice(0, 3)
      if (usage.status === 'fulfilled') quotaRows.value = usage.value.slice(0, 3)
      if (stars.status === 'rejected' || usage.status === 'rejected') rowsError.value = '部分流水暂未同步。'
    } else if (props.view === 'wallet') {
      const next = await fetchStarEntries(offset)
      if (!current()) return
      const page = next.slice(0, benefitPageSize)
      coins.value = append ? unique([...coins.value, ...page]) : page
      nextOffset = offset + page.length
      more.value = next.length > benefitPageSize
    } else {
      const next = await fetchQuotaEntries(offset, filter.value)
      if (!current()) return
      const page = next.slice(0, benefitPageSize)
      quotaRows.value = append ? unique([...quotaRows.value, ...page]) : page
      nextOffset = offset + page.length
      more.value = next.length > benefitPageSize
    }
  } catch (cause) { if (current()) rowsError.value = apiMessage(cause) }
  finally { if (current()) rowsLoading.value = false }
}
function unique<T extends { id: string }>(rows: T[]) {
  return [...new Map(rows.map(item => [item.id, item])).values()]
}
function selectFilter(kind: string) {
  if (filter.value === kind) return
  filter.value = kind
  quotaRows.value = []
  more.value = false
  nextOffset = 0
  void readHistory()
}

async function change(action: 'trial' | 'check-in' | 'invite-code', message: string) {
  if (changing.value) return
  changing.value = true
  error.value = ''
  const owner = identity.value?.id
  try {
    await loadBenefits(action)
    if (identity.value?.id !== owner) return
    toast(message)
    if (props.view === 'wallet' || props.view === 'index') await readHistory()
  } catch (cause) { if (identity.value?.id === owner) error.value = apiMessage(cause) }
  finally { changing.value = false }
}

function tryTrial() {
  const offer = benefits.value?.trial
  if (!offer?.available || benefits.value?.unlimited) return
  confirmAction('领取免费试用？', '试用立即开始，有效期 ' + offer.duration_days + ' 天，到期自动恢复免费额度。', () =>
    change('trial', '免费试用已开始。'))
}

function signup(code: string) {
  return destination('register', undefined, { invite:code })
}

function sharePath() {
  const invite = benefits.value?.referral
  if (invite?.available && invite.code) return urlFor(signup(invite.code))
}

function backToTask() {
  if (returnTask.value) void returnToBenefitTask(returnTask.value.target)
}

onMounted(load)
watch(() => identity.value?.id, () => {
  historyRequest++
  rowsLoading.value = false
  nextOffset = 0
  more.value = false
  quotaRows.value = []
  coins.value = []
  detail.value = undefined
  rules.value = false
})
watch(benefits, (value) => {
  clearTimeout(timer)
  if (!value) return
  const end = Math.min(Date.parse(value.reset_at), value.trial.status === 'active' && value.trial.expires_at
    ? Date.parse(value.trial.expires_at) : Infinity)
  const untilReset = end - Date.parse(value.server_time)
  const watchingQuota = ['index', 'member'].includes(props.view) && Object.values(value.quotas).some(item => item.pending > 0)
  const delay = Math.min(untilReset + 500, watchingQuota ? 3500 : Infinity)
  if (Number.isFinite(delay)) timer = setTimeout(async () => {
    if (nextOffset <= benefitPageSize) await load()
    else await loadBenefits().catch(cause => { error.value = apiMessage(cause) })
  }, Math.max(500, delay))
})
onUnmounted(() => { loadRequest++; historyRequest++; clearTimeout(timer) })
defineExpose({ refresh:load, sharePath })
</script>

<template>
  <view class="stack benefits-workspace">
    <view v-if="error" class="notice stack" role="alert"><text>{{ error }}</text>
      <button v-if="!pinned" class="link benefit-left" :disabled="loading || changing" @tap="load">刷新权益</button></view>
    <text v-if="loading && !benefits" class="muted" role="status">正在同步账号权益…</text>
    <view v-else-if="!live" class="panel stack benefit-card">
      <text class="section-title">本机示例</text>
      <text>示例余额 20 星币，用于预览账本样式。</text>
    </view>
    <view v-else-if="!member" class="panel stack benefit-card">
      <text class="section-title">登录查看你的权益</text>
      <text>免费额度、试用有效期和星币流水随账号同步。</text>
      <NavLink class="btn primary" :to="login">登录</NavLink>
    </view>
    <template v-else-if="benefits">
      <view v-if="view === 'index' || view === 'member'" class="benefit-grid">
        <view class="stack">
          <view class="panel stack benefit-card benefit-hero" :class="{ 'benefit-focused': quotaKinds.length === 1 }">
            <image class="benefit-texture" :src="silkTexture" mode="aspectFill" aria-hidden="true" />
            <view class="benefit-heading"><view class="benefit-emblem"><view class="ticket-icon" aria-hidden="true" /></view>
              <view><text class="section-title block">{{ quotaKinds.length === 1 ? '今日' + labels[quotaKinds[0]!] : '今日可用额度' }}</text>
                <text class="muted small">{{ benefits.unlimited ? '管理员权益自动生效' : planName + ' · 北京时间 ' + reset + ' 恢复' }}</text></view></view>
            <text v-if="error" class="muted small">当前数字来自上次同步。</text>
            <view class="benefit-counts">
              <view v-for="key in quotaKinds" :key="key" class="benefit-counter">
                <text v-if="quotaKinds.length > 1" class="field-label">{{ labels[key] }}</text>
                <text v-if="benefits.unlimited" class="benefit-number">不限次</text>
                <template v-else><text class="benefit-number">{{ benefits.quotas[key].remaining }}<text class="muted small"> / {{ benefits.quotas[key].limit }} 次</text></text>
                <view v-if="benefits.quotas[key].limit > 0" class="quota-progress" role="progressbar" :aria-label="labels[key] + '已用'"
                  :aria-valuenow="Math.min(benefits.quotas[key].used, benefits.quotas[key].limit)" :aria-valuemin="0" :aria-valuemax="benefits.quotas[key].limit">
                  <view class="quota-used" :style="{ width: Math.min(100, 100 * benefits.quotas[key].used / benefits.quotas[key].limit) + '%' }" />
                </view>
                <text class="gold small quota-state" role="status">{{ quotaLabel(key) }}</text>
                <text class="muted small">已用 {{ benefits.quotas[key].used }} 次 · 暂占 {{ benefits.quotas[key].pending }} 次</text>
                </template>
              </view>
            </view>
            <text v-if="!benefits.unlimited" class="muted small">结果保存后扣除次数。停止或失败会释放暂占的额度。</text>
            <text v-if="!benefits.unlimited && benefits.polish_credits" class="gold small">已购报告精修可用 {{ benefits.polish_credits }} 次</text>
            <text v-if="!benefits.ai_available" class="muted small">模型服务暂不可用，可继续阅读历史和基础报告。</text>
            <view v-if="!returnTask" class="actions">
              <NavLink class="btn" :to="destination('ai')">AI 对话</NavLink>
              <NavLink class="btn" :to="destination('ai','my-reports')">生成报告</NavLink>
            </view>
          </view>
          <!-- #ifdef MP-WEIXIN -->
          <WechatReportPurchase v-if="!benefits.unlimited" :offer="benefits.wechat_report_offer" />
          <!-- #endif -->
          <view v-if="!benefits.unlimited" class="panel stack benefit-card">
            <view class="section-heading"><text class="section-title">会员试用</text>
              <text class="gold small">{{ {unused:'未领取',active:'试用中',expired:'已到期'}[benefits.trial.status] }}</text></view>
            <text>有效期 {{ benefits.trial.duration_days }} 天。试用期间每日 {{ benefits.trial.trial_limits.ai }} 次 AI、{{ benefits.trial.trial_limits.report }} 次报告。</text>
            <text v-if="benefits.trial.expires_at" class="muted">到期时间 {{ beijingTime(benefits.trial.expires_at) }}（北京时间）</text>
            <text class="muted small">到期后恢复每日 {{ benefits.trial.free_limits.ai }} 次 AI、{{ benefits.trial.free_limits.report }} 次报告。</text>
            <button v-if="benefits.trial.available && benefits.trial.status === 'unused'" class="btn primary benefit-left"
              :disabled="changing" @tap="tryTrial">领取免费试用</button>
            <text v-else-if="!benefits.trial.available && benefits.trial.status === 'unused'" class="muted small">当前暂停领取。</text>
            <text v-else-if="benefits.trial.status === 'expired'" class="muted small">此账号已领取过一次试用，当前使用免费权益。</text>
          </view>
        </view>
        <view v-if="view === 'index'" class="stack">
          <view class="panel stack benefit-card">
            <view class="benefit-heading"><view class="benefit-emblem"><view class="coin-icon" aria-hidden="true"><text>✦</text></view></view>
              <view><text class="section-title block">星币余额</text><text class="gold">{{ benefits.balance }} 星币</text></view></view>
            <view class="actions">
              <button v-if="benefits.checkin.available && !benefits.checkin.completed" class="btn" :disabled="changing" @tap="change('check-in','签到成功。')">签到领 {{ benefits.checkin.reward }} 星币</button>
              <text v-else class="muted small">{{ benefits.checkin.completed ? '今日已签到' : '签到活动已暂停' }}</text>
              <NavLink class="link" :to="benefitPage('referral')">邀请奖励</NavLink>
            </view>
          </view>
          <view class="panel stack benefit-card">
            <view class="benefit-heading"><view class="benefit-emblem small-emblem"><AppIcon name="note" /></view><text class="section-title">近期流水</text></view>
            <view v-for="item in coins" :key="item.id" class="row"><text>{{ item.reason }} · {{ item.day }}</text><text class="gold">{{ starAmount(item.delta) }}</text></view>
            <button v-for="item in quotaRows" :key="item.id" class="benefit-row" role="button" tabindex="0" @tap="detail = item"
              @keydown.enter.prevent="detail = item" @keydown.space.prevent="detail = item"><text>{{ item.reason }} · {{ item.day }}</text><text class="gold">{{ states[item.state] }}</text></button>
            <text v-if="rowsLoading" class="muted">正在读取流水…</text>
            <button v-else-if="rowsError" class="link benefit-left" @tap="readHistory()">{{ rowsError }} 重试</button>
            <text v-else-if="!coins.length && !quotaRows.length" class="muted">还没有流水。</text>
            <view class="actions"><NavLink class="btn" :to="benefitPage('wallet')">星币流水</NavLink>
              <NavLink class="btn" :to="benefitPage('member')">额度流水</NavLink></view>
          </view>
        </view>
        <view v-else class="panel stack benefit-card">
          <view class="benefit-heading"><view class="benefit-emblem small-emblem"><AppIcon name="note" /></view>
            <text class="section-title">额度流水</text></view>
          <view class="chips" aria-label="筛选额度流水">
            <button v-for="item in [{k:'',t:'全部'},{k:'ai',t:'对话'},{k:'deep',t:'深度解读'},{k:'report',t:'报告'}]" :key="item.k" class="chip"
              :class="{selected:filter === item.k}" :aria-pressed="filter === item.k" @tap="selectFilter(item.k)">{{ item.t }}</button>
          </view>
          <button v-for="item in quotaRows" :key="item.id" class="benefit-row" @tap="detail = item">
            <view><text class="block">{{ item.reason }}</text><text class="muted small">{{ item.result?.title || item.outcome || beijingTime(item.updated_at) }}</text></view>
            <text class="gold small">{{ states[item.state] }}</text>
          </button>
          <text v-if="!quotaRows.length && !rowsLoading && !rowsError" class="muted">暂无额度记录。</text>
          <text v-if="rowsLoading" class="muted">正在读取流水…</text>
          <text v-if="rowsError" class="muted">{{ rowsError }}</text>
          <button v-if="rowsError" class="link benefit-left" @tap="readHistory()">重试读取流水</button>
          <button v-else-if="more" class="btn" :disabled="rowsLoading" @tap="readHistory(true)">加载更多</button>
          <text v-else-if="!rowsLoading && historySize" class="muted small ledger-end">已显示 {{ historySize }} 条记录</text>
        </view>
      </view>

      <view v-else-if="view === 'wallet'" class="benefit-grid">
        <view class="panel stack benefit-card benefit-hero">
          <image class="benefit-texture" :src="silkTexture" mode="aspectFill" aria-hidden="true" />
          <view class="benefit-heading"><view class="benefit-emblem"><view class="coin-icon" aria-hidden="true"><text>✦</text></view></view>
            <view><text class="section-title block">星币余额</text><text class="benefit-number">{{ benefits.balance }}</text></view></view>
          <text class="muted small">{{ benefits.balance <= 0 ? '当前无可用星币。开放的签到和邀请活动可获得星币。' : '星币来自签到和邀请，用于记录活动参与。' }}</text>
          <text v-if="!benefits.payment_enabled" class="muted small">星币充值与抵扣暂未开放。AI 和报告按各自的每日次数结算。</text>
          <view class="task-row stack">
            <view class="section-heading"><text class="panel-head">每日签到</text>
              <text class="muted small">{{ benefits.checkin.available ? '北京时间 00:00 刷新' : '活动已暂停' }}</text></view>
            <text v-if="benefits.checkin.completed || !benefits.checkin.available" class="checkin-status" role="status">
              {{ benefits.checkin.completed ? '今日已签到' : '签到暂不可用' }}
            </text>
            <button v-else class="btn primary" :disabled="changing" @tap="change('check-in','签到成功。')">
              签到领取 {{ benefits.checkin.reward }} 星币
            </button>
          </view>
          <NavLink class="btn" :to="benefitPage('referral')">邀请奖励</NavLink>
        </view>
        <view class="panel stack benefit-card">
          <view class="benefit-heading"><view class="benefit-emblem small-emblem"><AppIcon name="note" /></view>
            <text class="section-title">星币流水</text></view>
          <button v-for="item in coins" :key="item.id" class="benefit-row" @tap="detail = item">
            <view><text class="block">{{ item.reason }}</text><text class="muted small">{{ beijingTime(item.created_at) }}</text></view>
            <text class="gold">{{ starAmount(item.delta) }}</text>
          </button>
          <text v-if="!coins.length && !rowsLoading && !rowsError" class="muted">还没有星币记录。</text>
          <text v-if="rowsLoading" class="muted">正在读取流水…</text>
          <text v-if="rowsError" class="muted">{{ rowsError }}</text>
          <button v-if="rowsError" class="link benefit-left" @tap="readHistory()">重试读取流水</button>
          <button v-else-if="more" class="btn" :disabled="rowsLoading" @tap="readHistory(true)">加载更多</button>
          <text v-else-if="!rowsLoading && historySize" class="muted small ledger-end">已显示 {{ historySize }} 条记录</text>
        </view>
      </view>

      <view v-else class="benefit-grid">
        <view class="panel stack benefit-card benefit-hero">
          <image class="benefit-texture" :src="silkTexture" mode="aspectFill" aria-hidden="true" />
          <view class="benefit-heading"><view class="benefit-emblem"><AppIcon name="seal" /></view>
            <view><text class="section-title block">好友邀请</text><text class="gold small">已奖励 {{ benefits.referral.credited_count }} 次</text></view></view>
          <text v-if="!benefits.referral.available" class="notice">邀请活动已暂停。已获得的星币可在流水回看。</text>
          <template v-else-if="benefits.referral.code">
            <text class="field-label">我的邀请码</text>
            <text class="referral-code" selectable>{{ benefits.referral.code }}</text>
            <view class="actions">
              <SharePosterButton :target="signup(benefits.referral.code)" title="邀请你体验命盘说" summary="扫码打开好友邀请的注册页面。" primary />
              <CopyButton variant="btn" :value="benefits.referral.code" label="复制邀请码" />
            </view>
          </template>
          <button v-else class="btn primary benefit-left" :disabled="changing"
            @tap="change('invite-code','邀请码已生成。')">生成我的邀请码</button>
        </view>
        <view class="panel stack benefit-card">
          <button class="btn benefit-left" role="button" tabindex="0" @tap="rules = true" @keydown.enter.prevent="rules = true" @keydown.space.prevent="rules = true">查看邀请奖励规则</button>
          <NavLink class="btn" :to="benefitPage('wallet')">查看星币流水</NavLink>
        </view>
      </view>
    </template>

    <ActionDock v-if="pinned && (returnTask || (member && live))" label="权益操作">
      <button v-if="member && live" class="btn" :disabled="loading || changing" @tap="load">刷新权益</button>
      <button v-if="returnTask" class="btn primary" @tap="backToTask">{{ returnTask.label }}</button>
    </ActionDock>

    <DetailDialog v-if="detail" :title="detail.reason" :category="'delta' in detail ? '星币流水' : '额度流水'"
      return-label="返回流水" @close="detail = undefined">
      <view class="stack">
        <text class="small muted">归属日 {{ detail.day }} · 北京时间</text>
        <template v-if="'delta' in detail">
          <text class="gold">{{ starAmount(detail.delta) }}</text>
          <text>入账时间 {{ beijingTime(detail.created_at) }}</text>
        </template>
        <template v-else>
          <text class="gold">{{ labels[detail.kind] }} · {{ states[detail.state] }}</text>
          <text>受理时间 {{ beijingTime(detail.accepted_at) }}</text>
          <text>更新时间 {{ beijingTime(detail.updated_at) }}</text>
          <text v-if="detail.outcome">{{ detail.outcome }}</text>
          <NavLink v-if="detail.result" class="btn benefit-left"
            :to="destination('ai', detail.result.view, { id: detail.result.id, message: detail.result.message_id })">打开{{ detail.result.view === 'chat' ? '对应对话' : '对应报告' }}</NavLink>
        </template>
        <text class="muted small entry-id" selectable>流水编号 {{ detail.id }}</text>
      </view>
    </DetailDialog>
    <DetailDialog v-if="rules && benefits" title="邀请奖励规则" return-label="返回邀请" @close="rules = false">
      <view class="stack">
        <text>好友通过你的邀请码创建新账号后，你获得 {{ benefits.referral.reward }} 星币。</text>
        <text>每个新账号只归属一次邀请。已有账号登录、重复提交和自邀均无奖励。</text>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.benefit-grid { display:grid; align-items:start; gap:18px; }
.benefit-card { border-color:#a48a6590; background:linear-gradient(148deg,#30213ddd,#171020ed); box-shadow:inset 0 1px #e8cb933b,0 12px 29px #0c071268; }
.benefit-hero { position:relative; isolation:isolate; overflow:hidden; background:radial-gradient(ellipse at 14% 8%,#644b6db3,transparent 68%),linear-gradient(140deg,#2b1c38dc,#191024ed); }
.benefit-texture { position:absolute; inset:0; width:100%; height:100%; opacity:.27; z-index:-1; pointer-events:none; }
.benefit-heading { display:flex; align-items:center; gap:12px; }
.benefit-emblem { display:grid; place-items:center; flex-shrink:0; width:53px; height:53px; border-radius:50%; border:1px solid #d6b66c9e;
  background:radial-gradient(circle at 30% 18%,#785e55,#382441 74%); box-shadow:inset 0 1px #f6df9e88, inset 0 0 0 3px #150c275c, 0 4px 12px #09060e9c; }
.benefit-emblem :deep(image) { width:34px; height:34px; }
.small-emblem { width:40px; height:40px; }
.small-emblem :deep(image) { width:24px; height:24px; }
.benefit-counts { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; }
.benefit-focused .benefit-counts { grid-template-columns:1fr; }
.ticket-icon { width:28px; height:18px; border:2px solid #efd392; border-radius:4px; position:relative; }
.ticket-icon::after { content:""; position:absolute; top:2px; bottom:2px; right:7px; border-left:1px dashed #efd392; }
.coin-icon { width:31px; height:31px; display:grid; place-items:center; border:2px solid #efd392; border-radius:50%; color:#efd392; box-shadow:inset 0 0 0 2px #3e2a3a; }
.benefit-counter { display:grid; gap:4px; min-width:0; padding:12px; background:#110b1b80; border:1px solid #b39a7159; border-radius:10px; }
.benefit-number { color:#fae4ac; font:650 32px/1.1 var(--serif); text-shadow:0 2px 6px #0b0510d0; }
.benefit-left { justify-self:start; }
.benefit-row {
  display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:8px;
  width:100%; min-height:48px; margin:0; text-align:left; padding:10px 12px; line-height:1.5;
  color:#f0eaf6; border:1px solid #a78a6554; border-radius:8px;
  background:linear-gradient(125deg,#372744bf,#21152fd9); box-shadow:inset 0 1px #d6b66c25;
}
.benefit-row:active { border-color:#d6b66c; }
.benefit-row::after { border:0; }
.ledger-end { margin-block:6px; }
.task-row { border-top:1px solid #cbad6d55; padding-top:12px; }
.checkin-status { display:block; padding:10px; text-align:center; color:#e4c78d; background:#251a33; border:1px solid #a78a6577; border-radius:8px; }
.referral-code { display:block; max-width:100%; padding:12px; text-align:center; color:#ffe5aa; letter-spacing:.11em; overflow-wrap:anywhere; background:#140d217e; border:1px solid #b99b7366; border-radius:9px; }
.entry-id { overflow-wrap:anywhere; }
/* #ifdef H5 */
@media (min-width:768px) {
  .benefit-grid { grid-template-columns:minmax(270px,1fr) minmax(320px,1.12fr); }
}
 /* #endif */
 .quota-progress { height:6px; background:#503b5e; border-radius:99px; overflow:hidden; }
.quota-used { height:100%; background:#d6b66c; }
</style>
