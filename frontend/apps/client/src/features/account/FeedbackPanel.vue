<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import AppSwitch from '../../components/AppSwitch.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { api, apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { destination, go, toast } from '../../shared/navigation'
import { dateKey, makeId } from '../../shared/storage'
import { useVisibleViewport } from '../../shared/visibleViewport'
import { holdLoginDraft, takeLoginDraft } from './authFlow'
import { account, feedback } from './state'

const props = defineProps<{ resume?: string; privacy?: boolean }>()
const { keyboardBottom } = useVisibleViewport()
const options = ['使用反馈', '资料问题', '内容纠错', '隐私请求'].map(value => ({ value, label: value }))
const subject = ref(props.privacy ? '隐私请求' : '使用反馈')
const text = ref('')
const includePlatform = ref(false)
const sending = ref(false)
const loading = ref(live)
const listError = ref('')
const submitError = ref('')
type FeedbackItem = { id: string; category: string; body: string; created_at: string; status: 'received' | 'reviewing' | 'resolved' }
const history = ref<FeedbackItem[]>([])
const receipt = ref<FeedbackItem>()
const labels = { received: '已收到', reviewing: '处理中', resolved: '已处理' }
let request = 0
let attempt: { body: string; key: string } | undefined

async function refresh() {
  const revision = ++request
  const owner = identity.value?.id
  history.value = []
  listError.value = ''
  loading.value = Boolean(live && account.state.value)
  if (!loading.value) return
  try {
    const list = await api<FeedbackItem[]>('/me/feedback')
    if (revision === request && owner === identity.value?.id) history.value = list
  } catch (cause) {
    if (revision === request) listError.value = apiMessage(cause)
  } finally {
    if (revision === request) loading.value = false
  }
}

onMounted(async () => {
  if (live) await restoreIdentity()
  const draft = account.state.value ? takeLoginDraft(props.resume) : undefined
  if (draft?.kind === 'feedback') {
    subject.value = draft.category
    text.value = draft.text
    includePlatform.value = draft.includePlatform
  }
  await refresh()
})
watch(() => identity.value?.id, (owner, previous) => {
  if (previous && owner !== previous) {
    attempt = undefined
    text.value = ''
    includePlatform.value = false
    receipt.value = undefined
    submitError.value = ''
  }
  void refresh()
})

async function submit() {
  if (!text.value.trim() || sending.value) return
  if (live && !account.state.value) {
    const resume = holdLoginDraft({ kind: 'feedback', category: subject.value, text: text.value, includePlatform: includePlatform.value })
    return void go(destination('login', undefined, { nextView: 'support', resume }))
  }
  const body = text.value.trim()
  if (!live) {
    if (feedback.write([{ id: makeId(), category: subject.value, text: body, createdAt: dateKey() }, ...feedback.state.value])) {
      text.value = ''
      toast('反馈已保存到本机。')
    }
    return
  }
  sending.value = true
  submitError.value = ''
  const owner = identity.value?.id
  let platform: 'mp-weixin' | 'web' = 'web'
  // #ifdef MP-WEIXIN
  platform = 'mp-weixin'
  // #endif
  const payload = { category: subject.value, body, platform: includePlatform.value ? platform : undefined }
  const fingerprint = JSON.stringify(payload)
  if (attempt?.body !== fingerprint) attempt = { body: fingerprint, key: requestId() }
  const key = attempt.key
  try {
    const saved = await api<FeedbackItem>('/me/feedback', {
      method: 'POST',
      body: { ...payload, request_id: key },
    })
    if (identity.value?.id !== owner) return
    receipt.value = saved
    attempt = undefined
    if (text.value.trim() === body) text.value = ''
    toast('反馈已收到。')
    await refresh()
  } catch (cause) {
    if (identity.value?.id === owner) submitError.value = apiMessage(cause)
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <view class="panel stack support-contact">
    <text class="panel-head">站内客服</text>
    <text class="muted small">{{ live ? '填写下方反馈，提交后可凭单号在「我的反馈」查看进度。' : '当前为本机体验，填写的内容会保存在这台设备。' }}</text>
  </view>
  <view class="split support-workspace">
    <view class="panel stack support-form">
      <AppIcon name="note" class="support-mark" />
      <text class="panel-head">提交反馈</text>
      <textarea v-model="text" :cursor-spacing="80" class="field area" aria-label="反馈内容" maxlength="600" placeholder="描述你遇到的情况" />
"      <text class="muted small">{{ text.length }} / 600</text>
      <button class="btn primary feedback-save" :class="{ 'above-keyboard': keyboardBottom }" :style="{ '--keyboard-bottom': keyboardBottom }" :disabled="sending || !text.trim()" @tap="submit">
        {{ sending ? '正在提交…' : !live ? '保存本机反馈' : account.state.value ? '提交反馈' : '登录后提交反馈' }}
      </button>
      <SelectField v-model="subject" label="反馈类型" :options="options" />
      <view v-if="live" class="switch-row">
        <text>附上使用端</text>
        <AppSwitch label="附上使用端" :checked="includePlatform" @change="includePlatform = $event" />
      </view>
      <text v-if="live" class="muted small">反馈仅包含所填内容和你选择附上的使用端。</text>
      <text v-if="submitError" role="alert" class="error">{{ submitError }}</text>
      <view v-if="receipt" class="stack" role="status"><text class="gold">{{ labels[receipt.status] }} · 反馈单号</text><text class="support-body" selectable>{{ receipt.id }}</text></view>
    </view>
    <view class="panel stack">
      <text class="panel-head">我的反馈</text>
      <template v-if="live">
        <text v-if="loading" role="status" class="muted">正在读取反馈…</text>
        <NavLink v-else-if="!account.state.value" class="link" :to="destination('login', undefined, { nextView: 'support' })">登录后查看进度</NavLink>
        <template v-else-if="listError">
          <text role="alert" class="error">{{ listError }}</text>
          <button class="btn" @tap="refresh">重新读取</button>
        </template>
        <text v-else-if="!history.length" class="muted">还没有反馈。</text>
        <view v-for="item in history" :key="item.id" class="stack support-entry">
          <view class="row"><text>{{ item.category }} · {{ item.created_at.slice(0, 10) }}</text><text class="gold small">{{ labels[item.status] }}</text></view>
          <text class="support-body">{{ item.body }}</text>
          <text class="muted small support-body" selectable>单号 {{ item.id }}</text>
        </view>
      </template>
      <template v-else>
        <text v-if="!feedback.state.value.length" class="muted">还没有本机反馈。</text>
        <view v-for="item in feedback.state.value" :key="item.id" class="stack support-entry">
          <text class="gold">{{ item.category }} · {{ item.createdAt }}</text>
          <text class="support-body">{{ item.text }}</text>
          <text class="muted small">本机已记录</text>
        </view>
      </template>
    </view>
  </view>
</template>

<style scoped>
.support-workspace { align-items: start; }
.support-form { border-color: #b5936970; background: radial-gradient(ellipse at 10% 0%, #4c35548f, transparent 65%), #21152fd9; }
.support-mark { width: 34px; height: 34px; }
.support-entry { border-top: 1px solid #9b739e3d; padding-top: 12px; gap: 8px; }
.support-body { white-space: pre-wrap; overflow-wrap: anywhere; }
.feedback-save.above-keyboard {
  position: fixed;
  z-index: 24;
  left: 16px;
  bottom: calc(var(--keyboard-bottom) + 8px);
}
</style>
