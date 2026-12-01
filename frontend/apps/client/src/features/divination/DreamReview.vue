<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import AppSwitch from '../../components/AppSwitch.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import { holdLoginDraft } from '../account/authFlow'
import NavLink from '../../components/NavLink.vue'
import { newRemoteSession, refreshAgentRoles, remoteRoles } from '../ai/remote'
import { officialRoles, roles } from '../ai/state'
import { apiMessage, identity, live, requestId } from '../../shared/api'
import { destination, go } from '../../shared/navigation'
import type { DreamContext } from './dream'
import type { Reading } from './records'

const props = defineProps<{ reading: Reading }>()
const dream = computed(() => props.reading.dream)
const fragments = computed(() => {
  const original = props.reading.topic
  const verified = dream.value?.fragments?.filter(part => part && original.includes(part)) || []
  return [...new Set(verified.length ? verified : [original.trim().slice(0, 190)].filter(Boolean))]
})
const selectableFragments = computed(() => fragments.value.map(part => part.slice(0, 190)))
const initialClues: DreamContext = {
  scenes: selectableFragments.value.join('\n'),
  people: dream.value?.people?.join('、') || '',
  feelings: dream.value?.mood || '',
  include_original: false,
  include_topic: false,
}
const clues = reactive<DreamContext>({ ...initialClues })
const dirty = computed(() => Object.keys(initialClues).some(key => {
  const field = key as keyof DreamContext
  return initialClues[field] !== clues[field]
}))
const opened = ref(false)
const evidence = ref(false)
const pending = ref(false)
const checkingModel = ref(false)
const activeField = ref('')
const error = ref('')
let firstQuestion = ''
let requestedRole: string | undefined
let attempt: { payload: string; key: string } | undefined
const missing = computed(() => !clues.scenes.trim() && !clues.people.trim() && !clues.feelings.trim()
  && !clues.include_original && !clues.include_topic)
const model = computed(() => remoteRoles.value.dream?.model_available)
const sendDisabled = computed(() => pending.value || missing.value || checkingModel.value || model.value !== true)

async function checkModel() {
  if (!live || checkingModel.value) return
  checkingModel.value = true
  error.value = ''
  try { await refreshAgentRoles() }
  catch (cause) { error.value = apiMessage(cause) }
  finally { checkingModel.value = false }
}

function preview(question = '', role?: string) {
  firstQuestion = question
  requestedRole = role
  opened.value = true
  void checkModel()
}

function includesFragment(part: string) {
  return clues.scenes.split('\n').includes(part)
}

function toggleFragment(part: string) {
  const selected = clues.scenes.split('\n').filter(Boolean)
  const next = (includesFragment(part) ? selected.filter(value => value !== part) : [...selected, part]).join('\n')
  if (next.length > 600) {
    error.value = '画面与经过最多 600 字，请先删去一段。'
    return
  }
  clues.scenes = next
  error.value = ''
}
function discard() {
  opened.value = false
  Object.assign(clues, initialClues)
}
async function start() {
  if (sendDisabled.value || !props.reading.online) return
  error.value = ''
  if (!identity.value || identity.value.is_guest) {
    const resume = holdLoginDraft({ kind: 'dream-review', clues: { ...clues } })
    opened.value = false
    await go(destination('login', undefined, { id: props.reading.id, nextView: 'result', resume }))
    return
  }
  pending.value = true
  const owner = identity.value.id
  try {
    await refreshAgentRoles()
    if (identity.value?.id !== owner) return
    if (!remoteRoles.value.dream?.model_available) {
      error.value = '解梦模型暂不可用。梦境和基础整理仍可回看。'
      return
    }
    const role = requestedRole ? roles.value.find(item => item.id === requestedRole && (item.domain || item.id) === 'dream')
      : officialRoles.find(item => item.id === 'dream')
    if (!role) { error.value = '此角色已不可用，请返回选择角色。'; return }
    const confirmed = {
      ...clues, scenes: clues.scenes.trim(), people: clues.people.trim(), feelings: clues.feelings.trim(),
    }
    const payload = JSON.stringify([owner, props.reading.id, role.id, role.version, confirmed, firstQuestion])
    if (attempt?.payload !== payload) attempt = { payload, key: requestId() }
    const chat = await newRemoteSession(role, props.reading.id, confirmed, attempt.key)
    if (identity.value?.id === owner) {
      opened.value = false
      const resume = firstQuestion ? holdLoginDraft({ kind: 'ai-first', text: firstQuestion }) : undefined
      await go(destination('ai', 'chat', { id: chat.id, firstDream: '1', resume }))
    }
  } catch (cause) { error.value = apiMessage(cause) }
  finally { pending.value = false }
}
function restoreClues(values: DreamContext) {
  Object.assign(clues, values)
  if (!opened.value) void preview()
}
defineExpose({ preview, restoreClues })
</script>

<template>
  <view class="dream-review stack">
    <view v-if="fragments.length" class="stack">
      <text class="gold small">原文摘录</text>
      <text class="dream-line dream-first-excerpt">{{ fragments[0] }}</text>
    </view>
    <text class="notice">醒来后，哪个画面让你最想停下来想一想？它让你想到最近的哪件事？</text>
    <view class="actions">
      <button v-if="reading.online" class="btn primary dream-preview" role="button" tabindex="0" aria-haspopup="dialog" :aria-expanded="opened" @tap="preview()"
        @keydown.enter.prevent="preview()" @keydown.space.prevent="preview()">继续解读</button>
      <button class="link" aria-haspopup="dialog" @tap="evidence = true">查看整理依据</button>
      <NavLink class="link" :to="destination('account', 'journal-edit', { source: reading.id })">关联私人日记</NavLink>
    </view>
    <DetailDialog v-if="evidence" title="梦境整理依据" return-label="返回梦境整理" @close="evidence = false">
      <view class="stack">
        <text class="gold small">来自本次原文 · {{ reading.version }}</text>
        <text v-for="part in fragments" :key="part" class="dream-line">{{ part }}</text>
        <text v-if="dream?.mood">你填写的感受 · {{ dream.mood }}</text>
        <text v-if="dream?.topic">你选择的主题 · {{ dream.topic }}</text>
        <text v-if="dream?.people?.length">原文中的人物称呼 · {{ dream.people.join('、') }}</text>
      </view>
    </DetailDialog>
    <DetailDialog v-if="opened" title="选择要发送的梦境片段" return-label="返回梦境整理" :dirty="dirty" :active-field="activeField" @close="discard">
      <view class="stack">
        <text class="muted small">取消选择可移除原文片段，也可以直接编辑要发送的文字。</text>
        <button v-for="part in selectableFragments" :key="part" class="chip dream-fragment" :class="{ selected: includesFragment(part) }"
          role="checkbox" tabindex="0" :aria-checked="includesFragment(part)" @tap="toggleFragment(part)"
          @keydown.enter.prevent="toggleFragment(part)" @keydown.space.prevent="toggleFragment(part)">
          {{ includesFragment(part) ? '已选' : '未选' }} · {{ part }}
        </button>
        <view id="dream-field-scenes"><text class="field-label">画面与经过</text><textarea v-model="clues.scenes" @focus="activeField = 'dream-field-scenes'" class="field area dream-scenes" aria-label="画面与经过" maxlength="600" :adjust-position="false" /></view>
        <view id="dream-field-people"><text class="field-label">人物</text><input v-model="clues.people" @focus="activeField = 'dream-field-people'" class="field dream-people" aria-label="人物" maxlength="160" :adjust-position="false" /></view>
        <view id="dream-field-feelings"><text class="field-label">感受</text><input v-model="clues.feelings" @focus="activeField = 'dream-field-feelings'" class="field dream-feelings" aria-label="感受" maxlength="120" :adjust-position="false" /></view>
        <view class="row"><text>同时使用完整梦境原文</text><AppSwitch label="同时使用完整梦境原文" :checked="clues.include_original" @change="clues.include_original = $event" /></view>
        <text v-if="clues.include_original" class="dream-line">{{ reading.topic }}</text>
        <view v-if="dream?.topic" class="row"><text>同时使用主题「{{ dream.topic }}」</text><AppSwitch label="同时使用梦境主题" :checked="clues.include_topic" @change="clues.include_topic = $event" /></view>
        <text v-if="error" class="notice error" role="alert">{{ error }}</text>
        <button v-if="error && model === undefined" class="link" @tap="checkModel">重新检查解梦服务</button>
        <text v-else-if="checkingModel" class="muted small" role="status">正在检查解梦服务…</text>
        <text v-else-if="model === false" class="muted small" role="status">解梦模型暂不可用。基础整理与私人记录可继续查看。</text>
        <text class="muted small">进入对话后，可修改首问，再确认发送。解读以本人提供的片段和可能的联想为依据。</text>
      </view>
      <template #footer>
        <button class="btn primary dream-start" role="button" :disabled="sendDisabled" :aria-disabled="sendDisabled" @tap="start">
          {{ pending ? '正在创建…' : identity?.is_guest ? '登录后开启解梦对话' : '开启独立解梦对话' }}
        </button>
      </template>
    </DetailDialog>
  </view>
</template>

<style scoped>
.dream-review { border-top: 1px solid #b9916660; padding-top: 16px; }
.dream-line { white-space: pre-wrap; overflow-wrap: anywhere; }
.dream-first-excerpt { font-size: 18px; line-height: 1.5; }
.dream-fragment { min-height: 44px; margin: 0; padding: 6px 9px; text-align: left; white-space: normal; }
.dream-scenes { min-height: 104px; }
.dream-start { margin: 0; }
</style>
