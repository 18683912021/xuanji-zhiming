<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import NavLink from '../../components/NavLink.vue'
import { apiMessage, identity, live, requireVisitor, restoreIdentity } from '../../shared/api'
import { confirmAction, destination, go } from '../../shared/navigation'
import { useReducedMotion } from '../../shared/reducedMotion'
import { findConcern } from '../../features/catalog/concerns'
import { sample, verses } from '../../features/divination/content'
import { holdLoginDraft } from '../../features/account/authFlow'
import { divinationDrafts as drafts } from '../../features/divination/draft'
import CastReading from '../../features/divination/CastReading.vue'
import { oracleTopic, oracleTopics, type OracleTopic } from '../../features/divination/oracle'
import { createReading, updateReading, type Reading } from '../../features/divination/records'
import { prepareAttempt, readingAttempts, setAttempt, submitAttempt } from '../../features/divination/readingAttempts'
// #ifdef H5
import webCylinder from './static/oracle-cylinder.webp?url'
// #endif
let cylinder = '/pages/divination/static/oracle-cylinder.webp'
// #ifdef H5
cylinder = webCylinder
// #endif

const props = defineProps<{ concernId?: string; topic?: string; restart?: boolean }>()
const concern = findConcern(props.concernId)
const topic = ref<OracleTopic>(oracleTopic(props.topic, props.concernId))
const question = ref('')
const record = ref<Reading>()
const pending = ref(false)
const saving = ref(false)
const moving = ref(false)
const ready = ref(!live)
const artFailed = ref(false)
const error = ref('')
const reducedMotion = useReducedMotion()
const attempt = computed(() => live ? readingAttempts.state.value.oracle : undefined)
const busy = computed(() => pending.value || moving.value)
const chosenTopic = computed(() => {
  const saved = attempt.value?.payload as { topic?: string } | undefined
  return saved?.topic ? oracleTopic(saved.topic) : topic.value
})
const topicLabel = computed(() => oracleTopics.find(item => item.value === chosenTopic.value)?.label)
let timer: ReturnType<typeof setTimeout> | undefined
let finishAnimation: (() => void) | undefined
let generation = 0

function settleMotion() {
  clearTimeout(timer)
  moving.value = false
  finishAnimation?.()
  finishAnimation = undefined
}

function restoreDraft() {
  const current = drafts.state.value.oracle
  topic.value = props.topic || props.concernId ? oracleTopic(props.topic, props.concernId) : oracleTopic(current?.theme)
  question.value = current?.question || ''
}

function storeDraft() {
  const old = drafts.state.value.oracle
  if (old?.question === question.value && old.theme === topic.value) return
  drafts.write({ ...drafts.state.value, oracle: { question: question.value, theme: topic.value, lines: [], method: '', dream: '', mood: '', updatedAt: new Date().toISOString() } })
}

watch([topic, question], () => {
  if (ready.value && !attempt.value) storeDraft()
})

watch(() => identity.value?.id, (_, previous) => {
  if (!previous || !ready.value) return
  generation++
  settleMotion()
  pending.value = false
  record.value = undefined
  error.value = ''
  restoreDraft()
})

onMounted(async () => {
  if (live) await restoreIdentity()
  if (props.restart && setAttempt('oracle', undefined)) drafts.write({ ...drafts.state.value, oracle: undefined })
  restoreDraft()
  ready.value = true
  if (attempt.value?.readingId) void draw()
})
onBeforeUnmount(() => { generation++; settleMotion() })

function animate() {
  if (reducedMotion.value) return Promise.resolve()
  moving.value = true
  return new Promise<void>(resolve => {
    finishAnimation = resolve
    timer = setTimeout(settleMotion, 860)
  })
}

async function draw() {
  if (!ready.value || busy.value || record.value) return
  pending.value = true
  error.value = ''
  const round = ++generation
  const inputs = { question: question.value.trim(), topic: topic.value }
  const animation = attempt.value ? Promise.resolve() : animate()
  try {
    let result: Reading | undefined
    if (live) {
      const account = await requireVisitor()
      if (round !== generation) return
      const saved = attempt.value || prepareAttempt('oracle', inputs)
      result = await submitAttempt('oracle', saved, account.id)
    } else {
      const picked = sample(verses)
      result = createReading({
        kind: 'oracle', title: '问签 · ' + picked.title, summary: picked.verse, topic: inputs.question,
        sections: [], oracle: { ...picked, source: '玄机知命原创签文 · 本机示例', reflection: '接下来我能做的一件小事是什么？' },
        source: destination('divination', 'oracle'),
      })
    }
    await animation
    if (round !== generation || !result) return
    record.value = result
    if (uni.getWindowInfo().windowWidth < 768) {
      await nextTick()
      if (round === generation) uni.pageScrollTo({ selector: '#oracle-result', duration: 0 })
    }
  } catch (cause) {
    if (round === generation) error.value = apiMessage(cause)
  } finally {
    if (round === generation) {
      settleMotion()
      pending.value = false
    }
  }
}

function restart() {
  const clear = () => {
    if (!setAttempt('oracle', undefined)) return
    record.value = undefined
    error.value = ''
    storeDraft()
  }
  if (attempt.value && !attempt.value.readingId) {
    return confirmAction('重新问签？', '上一次请求可能已经完成，已完成的签文仍可在体验记录中回看。', clear)
  }
  clear()
}

async function save() {
  const item = record.value
  if (!item || item.saved || saving.value) return
  if (live && identity.value?.is_guest) {
    const resume = holdLoginDraft({ kind: 'save-reading' })
    return void go(destination('login', undefined, { nextView: 'result', id: item.id, resume }))
  }
  saving.value = true
  error.value = ''
  try {
    if (await updateReading(item.id, { saved: true }) && record.value?.id === item.id) record.value = { ...item, saved: true }
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <view class="content-width stack oracle-page">
    <template v-if="record?.oracle">
      <view class="oracle-result-layout">
        <view class="panel stack oracle-actions">
          <text class="panel-head">问签处境</text>
          <text class="gold">{{ record.oracle.topic_label || topicLabel }}</text>
          <text v-if="record.topic" class="cast-desktop-question">原问题 · {{ record.topic }}</text>
          <button class="btn primary" :disabled="saving || record.saved" @tap="save">{{ record.saved ? '已保存' : saving ? '正在保存…' : '保存结果' }}</button>
          <text v-if="error" role="alert" class="error">{{ error }}</text>
          <NavLink class="btn" :to="destination('account', 'journal-edit', { source: record.id })">写日记</NavLink>
          <NavLink class="btn" :to="destination('account', 'share-preview', { id: record.id })">分享签文</NavLink>
          <button class="link" @tap="restart">重新问签</button>
        </view>
        <view id="oracle-result"><CastReading :key="record.id" :reading="record" question-at-side>
          <NavLink class="btn primary" :to="destination('account', 'result', { id: record.id })">查看体验记录</NavLink>
        </CastReading></view>
      </view>
    </template>
    <view v-else class="oracle-workspace">
      <view class="panel stack oracle-setup">
        <text class="panel-head">你的问题</text>
        <text class="field-label">选择处境</text>
        <view class="chips oracle-topics">
          <button v-for="item in oracleTopics" :key="item.value" class="chip" :class="{ selected: chosenTopic === item.value }"
            :aria-pressed="chosenTopic === item.value" :disabled="busy || !!attempt" @tap="topic = item.value">{{ item.label }}</button>
        </view>
        <view class="stack">
          <text class="field-label">想问的事（可选）</text>
          <textarea v-model="question" class="field area" aria-label="想问的事" maxlength="160" :disabled="busy || !!attempt"
            :placeholder="concern?.question || '也可以把问题留在心里'" />
        </view>
        <text class="muted small">签文提供一条观察线索。你的问题随私人体验记录保存。</text>
      </view>
      <view class="oracle-stage">
        <view class="stage-halo" aria-hidden="true" />
        <button class="oracle-object" :class="{ 'is-moving': moving }" :disabled="busy || !ready" aria-label="摇签筒抽签" @tap="draw">
          <image v-if="!artFailed" class="oracle-cylinder" :src="cylinder" mode="aspectFit" aria-hidden="true"
            webp @error="artFailed = true" />
          <text v-else class="oracle-cylinder-fallback">签</text>
        </button>
        <view class="stage-copy stack">
          <text v-if="busy" class="gold" role="status">{{ moving ? '正在摇签筒…' : '正在读取签文…' }}</text>
          <text v-else class="gold">{{ topicLabel }}签</text>
          <text v-if="error" class="error" role="alert">{{ error }}</text>
          <button v-if="moving" class="btn" @tap="settleMotion">跳过动画</button>
          <button v-else class="btn primary" :disabled="!ready || pending" @tap="draw">
            {{ pending ? '正在读取…' : error ? '重试本次抽签' : attempt?.readingId ? '查看上次签文' : attempt ? '继续本次抽签' : '抽一支签' }}
          </button>
          <button v-if="attempt && !busy" class="link" @tap="restart">重新问签</button>
          <text v-if="!live" class="muted small">本机示例 · 通用签</text>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.oracle-workspace, .oracle-result-layout { display: grid; grid-template-columns: minmax(0, .87fr) minmax(0, 1.13fr); gap: clamp(15px, 3vw, 32px); align-items: start; }
.oracle-result-layout { grid-template-columns: minmax(0, .62fr) minmax(0, 1.38fr); }
.oracle-setup, .oracle-actions { background: radial-gradient(ellipse at 12% 0%, #62445b51, transparent 67%), #23182ccc; border-color: #c9a37061; box-shadow: inset 0 1px #e5bc8126, 0 20px 42px #0b07149c; }
.oracle-topics { gap: 9px; }
.oracle-topics .chip { min-height: 39px; }
.oracle-stage { position: relative; isolation: isolate; display: grid; justify-items: center; gap: 16px; overflow: hidden; min-height: 386px; padding: 25px 18px; border: 1px solid #d6ba775b; border-radius: 15px; background: radial-gradient(ellipse at 50% 36%, #73516e52, #1b102871 67%); box-shadow: inset 0 0 0 4px #b88a4d14, 0 22px 48px #10091685; }
.stage-halo { position: absolute; top: 13%; left: 50%; width: min(80%, 310px); aspect-ratio: 1; border-radius: 50%; border: 1px solid #dfb47744; box-shadow: inset 0 0 0 7px #e6b57612, 0 0 26px #d9935920; transform: translateX(-50%); z-index: -1; }
.oracle-object { display: grid; justify-items: center; margin: 0; width: 164px; height: 310px; background: transparent; border: 0; transform-origin: center 72%; }
.oracle-object:not([disabled]):hover { transform: translateY(-3px); }
.oracle-cylinder { width: 100%; height: 100%; filter: drop-shadow(6px 12px 12px #110a20aa); }
.oracle-cylinder-fallback { align-self: center; padding: 16px 22px; border: 1px solid #d6b66c; border-radius: 10px; color: #ffe6aa; font-family: var(--serif); font-size: 36px; }
.oracle-object.is-moving { animation: shake-cylinder 860ms ease-in-out; }
.stage-copy { width: min(100%, 240px); text-align: center; gap: 8px; }
.stage-copy .btn { width: 100%; }
.oracle-question { overflow-wrap: anywhere; }
@keyframes shake-cylinder { 0%, 100% { transform: rotate(0) translateY(0); } 21%, 60% { transform: rotate(-8deg) translateY(-9px); } 40%, 78% { transform: rotate(8deg) translateY(-3px); } }
@media (max-width: 767px) {
  .oracle-workspace, .oracle-result-layout { grid-template-columns: 1fr; }
  .oracle-stage { min-height: 0; padding: 16px; }
  .oracle-object { height: 218px; width: 126px; }
  .stage-halo { top: 5%; width: min(64%, 210px); }
}
.cast-desktop-question { white-space: pre-wrap; overflow-wrap: anywhere; }
@media (max-width: 767px) { .cast-desktop-question { display: none; } }
</style>
