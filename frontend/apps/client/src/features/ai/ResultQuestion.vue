<script setup lang="ts">
import { readingSource } from '../../shared/readingText'
import { computed, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useReducedMotion } from '../../shared/reducedMotion'
import { useAnswerDraft } from './answerDraft'
import { roleProgress } from './progress'
import NavLink from '../../components/NavLink.vue'
import { destination } from '../../shared/navigation'
import DetailDialog from '../../components/DetailDialog.vue'
import QuestionInput from '../../components/QuestionInput.vue'
import { apiMessage, identity, requestId, type StreamHandle } from '../../shared/api'
import type { DreamContext } from '../divination/dream'
import { beijingTime, benefits, quotaStatus, refreshBenefits } from '../commerce/benefits'
import { getRemoteTurn, newRemoteSession, refreshAgentRoles, remoteRoles, sendRemoteTurn, stopRemoteTurn } from './remote'
import { roles, type Message, type Session } from './state'

const props = defineProps<{ readingId?: string; reportId?: string; roleId: string; scope: string; clues?: DreamContext; initial?: string;
  prepare?: () => Promise<string | undefined>; secondary?: boolean; contextKey?: string; summary?: string; suggestion?: string }>()
const opened = ref(false), busy = ref(false), error = ref(''), question = ref('')
const session = shallowRef<Session>(), message = shallowRef<Message>()
const role = computed(() => roles.value.find(r => r.id === props.roleId))
const available = computed(() => remoteRoles.value[role.value?.domain || props.roleId]?.model_available)
const member = computed(() => !!identity.value && !identity.value.is_guest)
const quota = computed(() => benefits.value?.quotas.deep)
const allowance = computed(() => quotaStatus(benefits.value, 'deep'))
const blocked = computed(() => allowance.value === 'exhausted' || allowance.value === 'all_reserved')
const allowanceText = computed(() => {
  if (benefits.value?.unlimited) return '管理员权益 · 不限次'
  if (allowance.value === 'exhausted') return `今日 5 次已用完，北京时间 ${beijingTime(benefits.value?.reset_at)} 恢复。`
  if (allowance.value === 'all_reserved') return '剩余次数正在其他解读中使用。'
  return quota.value ? `今日剩余 ${quota.value.remaining} / ${quota.value.limit} 次` : '每日 5 次'
})
const reduced = useReducedMotion()
const draft = useAnswerDraft(() => reduced.value)
const { visible, announcement } = draft
let connection: StreamHandle | undefined
let key = requestId()
let generation = 0
function reset() {
  generation++
  draft.clear()
  connection?.abort()
  connection = undefined
  key = requestId()
  opened.value = busy.value = false
  session.value = message.value = undefined
  error.value = question.value = ''
}
watch([() => identity.value?.id, () => props.readingId, () => props.reportId, () => props.roleId, () => props.contextKey, () => JSON.stringify(props.clues)], reset)
onUnmounted(reset)
const loginTarget = computed(() => props.readingId ? destination('login', undefined, { nextView: 'result', id: props.readingId }) : destination('login'))
function open() {
  opened.value = true
  if (!question.value) question.value = props.initial || ''
  if (member.value) {
    refreshBenefits()
    void refreshAgentRoles().catch(cause => { error.value = apiMessage(cause) })
  }
}
async function send() {
  const extra = question.value.trim()
  const text = '请就这份结果做深度解读。结合原问题和已知情境，用日常语言解释与我有关的提示，给出一个现在能做或核实的行动。' + (extra ? '\n我的补充：' + extra : '')
  if (!member.value || busy.value || blocked.value || !role.value || available.value !== true) return
  const stamp = ++generation
  busy.value = true
  error.value = ''
  try {
    let current = session.value
    if (!current) {
      const readingId = props.readingId || await props.prepare?.()
      if (stamp !== generation) return
      if (!readingId && !props.reportId) { error.value = '当前结果不可用，请重新读取后再试。'; return }
      current = await newRemoteSession(role.value, readingId, props.clues, key, props.reportId)
    }
    if (stamp !== generation) return
    session.value = current
    const prior = message.value
    const next: Message = prior?.question === text && prior.status !== 'complete' ? prior
      : { id: requestId(), question: text, status: 'sending', task: 'reading' }
    message.value = next
    draft.start(next.id)
    connection = sendRemoteTurn(current, next, (event, turn) => {
      if (stamp !== generation) return
      message.value = turn
      if (event === 'result') draft.clear()
    }, text => { if (stamp === generation) draft.append(text) })
    await connection.done
    if (stamp === generation && message.value?.status !== 'complete')
      error.value = message.value?.status === 'stopped' ? '本次已停止。' : '本次解读未完成，可以再试。'
  } catch (cause) {
    if (stamp !== generation) return
    error.value = apiMessage(cause)
    if (session.value && message.value) {
      const saved = await getRemoteTurn(session.value.id, message.value.id).catch(() => undefined)
      if (saved && stamp === generation) { message.value = saved; if (saved.status === 'complete') error.value = '' }
    }
  } finally { if (stamp === generation) { busy.value = false; connection = undefined; refreshBenefits() } }
}
async function stop() {
  if (!session.value || !message.value?.attempt) return
  const stamp = generation
  try {
    const saved = await stopRemoteTurn(session.value.id, message.value)
    if (stamp === generation) { generation++; draft.clear(); message.value = saved; connection?.abort(); busy.value = false; refreshBenefits() }
  } catch (cause) { if (stamp === generation) error.value = apiMessage(cause) }
}
</script>
<template>
  <view>
    <button class="btn" :class="{ primary: !secondary }" aria-haspopup="dialog" @tap="open">深度解读</button>
    <DetailDialog v-if="opened" title="深度解读" return-label="返回原结果" @close="opened = false">
      <view class="stack">
        <text class="gold small">{{ scope }}</text>
        <template v-if="summary && !visible && !message?.answer && !message?.partial">
          <text class="content-title">{{ summary }}</text>
          <text v-if="suggestion">{{ suggestion }}</text>
        </template>
        <template v-if="member">
          <QuestionInput v-model="question" label="补充问题或情境" placeholder="留空即可按原问题和本次结果解读" :disabled="busy" />
          <text v-if="available === false" class="notice">深度解读暂不可用，可以先回看本次结果。</text>
          <text v-if="error" class="notice" role="status">{{ error }}</text>
          <view class="actions"><text class="muted small" role="status">{{ allowanceText }}</text>
            <button v-if="blocked" class="link" @tap="refreshBenefits">刷新次数</button>
          </view>
          <view class="actions">
            <button class="btn primary" :disabled="busy || blocked || available !== true" @tap="send">{{ message?.status === 'complete' ? '按当前问题再解读' : '开始解读' }}</button>
            <button v-if="busy && message?.attempt" class="btn" @tap="stop">停止</button>
          </view>
        </template>
        <NavLink v-else class="btn primary" :to="loginTarget">登录后解读</NavLink>
        <text v-if="busy && !visible && !message?.answer && !message?.partial" role="status">{{ roleProgress(role?.domain || roleId, true) }}</text>
        <text v-if="visible || message?.answer || message?.partial" class="plain-answer" selectable>{{ message?.answer || visible || message?.partial }}</text>
        <text v-if="announcement" class="reader-only" aria-live="polite">{{ announcement }}</text>
        <text v-for="point in message?.points || []" :key="point.text">{{ point.text }}</text>
        <view v-for="item in message?.citations || []" :key="item.id" class="stack"><text class="gold">{{ item.title }}</text><text selectable>{{ item.excerpt || readingSource(item.source) }}</text></view>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.reader-only { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); }
.plain-answer { white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.65; }
</style>
