<script setup lang="ts">
import { readingSource } from '../../shared/readingText'
import { computed, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useReducedMotion } from '../../shared/reducedMotion'
import { useAnswerDraft } from './answerDraft'
import NavLink from '../../components/NavLink.vue'
import { destination } from '../../shared/navigation'
import DetailDialog from '../../components/DetailDialog.vue'
import { apiMessage, identity, requestId, type StreamHandle } from '../../shared/api'
import type { DreamContext } from '../divination/dream'
import { getRemoteTurn, newRemoteSession, refreshAgentRoles, remoteRoles, sendRemoteTurn, stopRemoteTurn } from './remote'
import { roles, type Message, type Session } from './state'

const props = defineProps<{ readingId: string; roleId: string; scope: string; clues?: DreamContext; initial?: string }>()
const opened = ref(false), busy = ref(false), error = ref(''), question = ref('')
const session = shallowRef<Session>(), message = shallowRef<Message>()
const role = computed(() => roles.value.find(r => r.id === props.roleId))
const available = computed(() => remoteRoles.value[role.value?.domain || props.roleId]?.model_available)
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
watch([() => identity.value?.id, () => props.readingId, () => props.roleId, () => JSON.stringify(props.clues)], reset)
onUnmounted(reset)
const conversationTarget = computed(() => destination('ai', 'new', {
  from: 'reading', source: props.readingId, role: props.roleId,
}))
const questionLabel = computed(() => props.roleId === 'astrologer' ? '让 AI 核对这份盘面' : '就这份结果向 AI 提问')
function open() {
  opened.value = true
  if (!question.value) question.value = props.initial || ''
  void refreshAgentRoles().catch(cause => { error.value = apiMessage(cause) })
}
async function send() {
  const text = question.value.trim()
  if (!text || busy.value || !role.value || available.value !== true) return
  const stamp = ++generation
  busy.value = true
  error.value = ''
  try {
    const current = session.value || await newRemoteSession(role.value, props.readingId, props.clues, key)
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
  } finally { if (stamp === generation) { busy.value = false; connection = undefined } }
}
async function stop() {
  if (!session.value || !message.value?.attempt) return
  const stamp = generation
  try {
    const saved = await stopRemoteTurn(session.value.id, message.value)
    if (stamp === generation) { generation++; draft.clear(); message.value = saved; connection?.abort(); busy.value = false }
  } catch (cause) { if (stamp === generation) error.value = apiMessage(cause) }
}
</script>
<template>
  <view>
    <NavLink v-if="roleId !== 'dream'" class="btn" :to="conversationTarget">{{ questionLabel }}</NavLink>
    <button v-else class="btn" aria-haspopup="dialog" @tap="open">就这份结果向 AI 提问</button>
    <DetailDialog v-if="opened" title="就这份结果提问" :category="role?.name" return-label="回到这份结果" @close="opened = false">
      <view class="stack">
        <text class="gold">本次授权范围 · {{ scope }}</text>
        <textarea v-model="question" class="field area" aria-label="关于这份结果的问题" placeholder="写下你想核对的地方" :disabled="busy" maxlength="1500" />
        <text v-if="available === false" class="notice">模型暂不可用，仍可回看这份结果的规则解读。</text>
        <text v-if="error" class="notice" role="status">{{ error }}</text>
        <button class="btn primary" :disabled="!question.trim() || busy || available !== true" @tap="send">确认使用以上资料并发送</button>
        <button v-if="busy && message?.attempt" class="btn" @tap="stop">停止生成</button>
        <text v-if="busy" role="status">正在解读这份结果…</text>
        <text v-if="visible || message?.answer || message?.partial" selectable>{{ message?.answer || visible || message?.partial }}</text>
        <text v-if="announcement" class="reader-only" aria-live="polite">{{ announcement }}</text>
        <text v-for="point in message?.points || []" :key="point.text">{{ point.text }}</text>
        <view v-for="item in message?.citations || []" :key="item.id" class="stack"><text class="gold">{{ item.title }}</text><text selectable>{{ item.excerpt || readingSource(item.source) }}</text></view>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.reader-only { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); }
</style>
