<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import AppSwitch from '../../components/AppSwitch.vue'
import { holdLoginDraft } from '../account/authFlow'
import NavLink from '../../components/NavLink.vue'
import { newRemoteSession, refreshAgentRoles, remoteRoles } from '../ai/remote'
import { officialRoles } from '../ai/state'
import { apiMessage, identity, live } from '../../shared/api'
import { destination, go } from '../../shared/navigation'
import type { DreamContext } from './dream'
import type { Reading } from './records'

const props = defineProps<{ reading: Reading }>()
const dream = computed(() => props.reading.dream)
const clues = reactive<DreamContext>({
  scenes: dream.value?.fragments?.join('\n') || props.reading.topic.slice(0, 300),
  people: dream.value?.people?.join('、') || '',
  feelings: dream.value?.mood || '',
  include_original: false,
  include_topic: false,
})
const opened = ref(false)
const pending = ref(false)
const error = ref('')
const missing = computed(() => !clues.scenes.trim() && !clues.people.trim() && !clues.feelings.trim()
  && !clues.include_original && !clues.include_topic)
const model = computed(() => remoteRoles.value.dream?.model_available)
async function preview() {
  opened.value = !opened.value
  if (opened.value && live) {
    error.value = ''
    await refreshAgentRoles().catch(cause => { error.value = apiMessage(cause) })
  }
}
async function start() {
  if (pending.value || missing.value || !props.reading.online) return
  error.value = ''
  if (!identity.value || identity.value.is_guest) {
    const resume = holdLoginDraft({ kind: 'dream-review', clues: { ...clues } })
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
    const role = officialRoles.find(item => item.id === 'dream')!
    const chat = await newRemoteSession(role, props.reading.id, { ...clues })
    if (identity.value?.id === owner) await go(destination('ai', 'chat', { id: chat.id, firstDream: '1' }))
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
    <text class="panel-head">基础整理</text>
    <text v-if="dream?.mood" class="muted small">本人填写的醒后感受 · {{ dream.mood }}</text>
    <text v-if="dream?.topic" class="muted small">本人所选主题 · {{ dream.topic }}</text>
    <view v-if="dream?.fragments?.length" class="stack">
      <text class="field-label">梦境片段 · 原文摘录</text>
      <text v-for="(part, index) in dream.fragments" :key="index" class="dream-line">{{ part }}</text>
    </view>
    <text v-if="dream?.people?.length" class="muted small">可核对的人物称呼 · {{ dream.people.join('、') }}</text>
    <text v-else class="muted small">可补记梦里出现的人物，以及哪个画面让你印象最深。</text>
    <text class="notice">反思提示 · 哪个画面醒来后最清楚？可以记下那一刻的感受，以及它让你联想到的日常经历。</text>
    <view class="actions">
      <button v-if="reading.online" class="btn primary dream-preview" role="button" tabindex="0" :aria-expanded="opened" @tap="preview"
        @keydown.enter.prevent="preview" @keydown.space.prevent="preview">{{ opened ? '收起解梦线索' : '核对线索并解梦' }}</button>
      <NavLink class="btn" :to="destination('account', 'journal-edit', { source: reading.id })">关联私人日记</NavLink>
    </view>
    <view v-if="opened" class="dream-request stack">
      <text class="panel-head">将用于解梦的资料</text>
      <text class="muted small">请核对或删去要发送的线索。私人记录保留原文，完整原文可单独选择。</text>
      <view><text class="field-label">画面与经过</text><textarea v-model="clues.scenes" class="field area dream-scenes" aria-label="画面与经过" maxlength="600" /></view>
      <view><text class="field-label">人物</text><input v-model="clues.people" class="field dream-people" aria-label="人物" maxlength="160" /></view>
      <view><text class="field-label">感受</text><input v-model="clues.feelings" class="field dream-feelings" aria-label="感受" maxlength="120" /></view>
      <view class="row"><text>同时使用完整梦境原文</text><AppSwitch label="同时使用完整梦境原文" :checked="clues.include_original" @change="clues.include_original = $event" /></view>
      <text v-if="clues.include_original" class="dream-line">{{ reading.topic }}</text>
      <view v-if="dream?.topic" class="row"><text>同时使用主题「{{ dream.topic }}」</text><AppSwitch label="同时使用梦境主题" :checked="clues.include_topic" @change="clues.include_topic = $event" /></view>
      <text v-if="error" class="notice error" role="alert">{{ error }}</text>
      <text v-else-if="model === false" class="muted small" role="status">解梦模型暂不可用。基础整理与私人记录可继续查看。</text>
      <view class="actions"><button class="btn primary dream-start" :disabled="pending || missing" @tap="start">
        {{ pending ? '正在创建…' : identity?.is_guest ? '登录后开启解梦对话' : '开启独立解梦对话' }}
      </button></view>
      <text class="muted small">进入对话后，可修改首问，再确认发送。解读以本人提供的片段和可能的联想为依据。</text>
    </view>
  </view>
</template>

<style scoped>
.dream-review { border-top: 1px solid #b9916660; padding-top: 16px; }
.dream-request { border: 1px solid #9b79a86b; border-radius: 12px; padding: 14px; background: #321e3f56; }
.dream-line { white-space: pre-wrap; overflow-wrap: anywhere; }
.dream-scenes { min-height: 104px; }
</style>
