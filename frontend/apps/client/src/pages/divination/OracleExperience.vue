<script setup lang="ts">
import { entryNumber } from '../../shared/readingText'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { accountStore, apiMessage, identity, live, requireVisitor, restoreIdentity } from '../../shared/api'
import { confirmAction, destination, go } from '../../shared/navigation'
import { useMotionInterruption } from '../../shared/motionInterruption'
import { useReducedMotion } from '../../shared/reducedMotion'
import { usePageAnchor } from '../../shared/listViewport'
import { findConcern } from '../../features/catalog/concerns'
import { holdLoginDraft } from '../../features/account/authFlow'
import { divinationDrafts as drafts } from '../../features/divination/draft'
import CastReading from '../../features/divination/CastReading.vue'
import { drawLocalOracle, oracleTopic, oracleTopics, type OracleTopic } from '../../features/divination/oracle'
import { createReading, readings, updateReading, type Reading } from '../../features/divination/records'
import { prepareAttempt, readingAttempts, setAttempt, submitAttempt } from '../../features/divination/readingAttempts'
import OracleVessel from './OracleVessel.vue'

const props = defineProps<{ concernId?: string; topic?: string; restart?: boolean; origin?: string }>()
const concern = findConcern(props.concernId)
const topic = ref<OracleTopic>(oracleTopic(props.topic, props.concernId))
const question = ref('')
const detailsOpen = ref(false)
const record = ref<Reading>()
const selected = ref<Reading>()
const localId = accountStore<string>('oracle-result', '')
const landed = ref(false)
const pending = ref(false)
const saving = ref(false)
const moving = ref(false)
const ready = ref(!live)
const error = ref('')
const reducedMotion = useReducedMotion()
const attempt = computed(() => live ? readingAttempts.state.value.oracle : undefined)
const busy = computed(() => pending.value || moving.value)
const chosenTopic = computed(() => {
  const saved = attempt.value?.payload as { topic?: string } | undefined
  return saved?.topic ? oracleTopic(saved.topic) : topic.value
})
const castContext = computed(() => ({ from: 'cast-tool', tool: 'oracle', origin: props.origin, topic: props.concernId, oracleTopic: props.topic }))
const historyTarget = computed(() => destination('account', 'records', { ...castContext.value, kind: 'oracle' }))
const topicLabel = computed(() => oracleTopics.find(item => item.value === chosenTopic.value)?.label)
let timer: ReturnType<typeof setTimeout> | undefined
let finishAnimation: (() => void) | undefined
let generation = 0

const scrollToAnchor = usePageAnchor()
function settleMotion() {
  clearTimeout(timer)
  if (moving.value) landed.value = true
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
  if (ready.value && (!attempt.value || attempt.value.readingId)) storeDraft()
})

watch(() => identity.value?.id, (_, previous) => {
  if (!previous || !ready.value) return
  generation++
  settleMotion()
  pending.value = false
  record.value = selected.value = undefined
  landed.value = false
  error.value = ''
  restoreDraft()
})

onMounted(async () => {
  if (live) await restoreIdentity()
  if (props.restart && setAttempt('oracle', undefined)) {
    localId.write(''); drafts.write({ ...drafts.state.value, oracle: undefined })
  }
  restoreDraft()
  ready.value = true
  if (attempt.value?.readingId) void draw()
  if (!live && localId.state.value) {
    record.value = readings.state.value.find(item => item.id === localId.state.value)
    landed.value = !!record.value
  }
})
onBeforeUnmount(() => { generation++; settleMotion() })

useMotionInterruption(settleMotion)
watch(reducedMotion, enabled => { if (enabled) settleMotion() })

function animate() {
  landed.value = false
  if (reducedMotion.value) { landed.value = true; return Promise.resolve() }
  moving.value = true
  return new Promise<void>(resolve => {
    finishAnimation = resolve
    timer = setTimeout(settleMotion, 1400)
  })
}

async function draw(quick = false) {
  if (!ready.value || busy.value || record.value) return
  pending.value = true
  error.value = ''
  const round = ++generation
  const inputs = { question: question.value.trim(), topic: topic.value }
  const animation = attempt.value || quick ? Promise.resolve() : animate()
  try {
    let result: Reading | undefined
    if (live) {
      const account = await requireVisitor()
      if (round !== generation) return
      const saved = attempt.value || prepareAttempt('oracle', inputs)
      result = await submitAttempt('oracle', saved, account.id)
    } else {
      const picked = drawLocalOracle(inputs.topic)
      result = createReading({
        kind: 'oracle', title: '问签 · ' + picked.title, summary: picked.verse, topic: inputs.question,
        sections: [], oracle: picked,
        source: destination('divination', 'oracle', { oracleTopic: inputs.topic }),
      }, false, picked.library_version)
    }
    if (round !== generation || !result) return
    selected.value = result
    if (!live) localId.write(result.id)
    await animation
    landed.value = true
    if (round !== generation || !result) return
    record.value = result
    if (uni.getWindowInfo().windowWidth < 768) {
      await nextTick()
      if (round === generation) scrollToAnchor('#oracle-result-anchor')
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
    record.value = selected.value = undefined
    landed.value = false
    if (!live) localId.write('')
    error.value = ''
    storeDraft()
    if (uni.getWindowInfo().windowWidth < 768) {
      void nextTick(() => uni.pageScrollTo({ scrollTop: 0, duration: 0 }))
    }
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
        <view class="panel stack oracle-landing">
          <OracleVessel :playing="moving" :landed="!moving" :number="entryNumber(record.oracle.id)" />
          <text class="gold small">{{ [entryNumber(record.oracle.id), record.oracle.title].filter(Boolean).join(' · ') }}</text>
          <button v-if="moving" class="btn" @tap="settleMotion">跳过动画</button>
          <button v-else class="btn" @tap="animate">回放这次出签</button>
        </view>
        <view class="panel stack oracle-actions">
          <SelectField :model-value="topic" label="下一签主题" :options="[...oracleTopics]"
            @update:model-value="topic = oracleTopic($event)" />
          <text v-if="record.topic" class="cast-desktop-question">原问题 · {{ record.topic }}</text>
          <button class="btn primary" :disabled="saving || record.saved" @tap="save">{{ record.saved ? '已保存' : saving ? '正在保存…' : '保存结果' }}</button>
          <text v-if="error" role="alert" class="error">{{ error }}</text>
          <NavLink class="btn" :to="destination('account', 'journal-edit', { source: record.id })">写日记</NavLink>
          <NavLink class="btn" :to="destination('account', 'share-preview', { id: record.id })">分享签文</NavLink>
          <button class="btn" @tap="restart">准备抽下一签</button>
        </view>
        <view class="oracle-result"><view id="oracle-result-anchor" class="page-scroll-anchor" aria-hidden="true" /><CastReading :key="record.id" :reading="record" question-at-side>
          <NavLink class="btn primary" :to="destination('account', 'result', { ...castContext, id: record.id })">查看本次记录</NavLink>
          <NavLink class="link" :to="historyTarget">问签历史</NavLink>
        </CastReading></view>
      </view>
    </template>
    <view v-else class="oracle-workspace">
      <view class="oracle-stage">
        <view class="stage-halo" aria-hidden="true" />
        <view class="oracle-object" aria-hidden="true">
          <OracleVessel :playing="moving" :landed="landed" :number="entryNumber(selected?.oracle?.id)" />
        </view>
        <view class="stage-copy stack">
          <text v-if="busy" class="gold" role="status">{{ moving ? '正在摇签筒…' : '正在读取签文…' }}</text>
          <text v-else class="gold">{{ topicLabel }}签</text>
          <text v-if="error" class="error" role="alert">{{ error }}</text>
          <button v-if="moving" class="btn" @tap="settleMotion">跳过动画</button>
          <button v-else class="btn primary" role="button" tabindex="0" :disabled="!ready || pending"
            @tap="draw()" @keydown.enter.prevent="draw()" @keydown.space.prevent="draw()">
            {{ pending ? '正在读取…' : error ? '重试本次抽签' : attempt?.readingId ? '查看上次签文' : attempt ? '继续本次抽签' : '抽一支签' }}
          </button>
          <button v-if="!attempt && !busy" class="btn" :disabled="!ready" @tap="draw(true)">快速出签</button>
          <NavLink v-if="!busy" class="link" :to="historyTarget">问签历史</NavLink>
          <button v-if="attempt && !busy" class="link" @tap="restart">另起一签</button>
          <text v-if="!live" class="muted small">本机示例</text>
        </view>
      </view>
      <view v-if="!attempt" class="panel stack oracle-setup">
        <SelectField :model-value="topic" label="抽签主题" :options="[...oracleTopics]"
          @update:model-value="!busy && (topic = oracleTopic($event))" />
        <button hover-class="brand-text-press" class="link" :aria-expanded="detailsOpen" @tap="detailsOpen = !detailsOpen">
          {{ detailsOpen ? '收起问题' : '写下问题（可选）' }}
        </button>
        <template v-if="detailsOpen">
          <view>
            <text class="field-label">想问的事（可选）</text>
            <textarea v-model="question" class="field area" aria-label="想问的事" maxlength="160" :disabled="busy"
              :placeholder="concern?.question || '也可以把问题留在心里'" />
          </view>
          <text class="muted small">问题保存在自己的体验记录里。</text>
        </template>
      </view>
    </view>
  </view>
</template>

<style scoped>
.oracle-workspace, .oracle-result-layout { display: grid; grid-template-columns: minmax(0, .87fr) minmax(0, 1.13fr); gap: clamp(15px, 3vw, 32px); align-items: start; }
.oracle-result-layout { grid-template-columns: minmax(0, .62fr) minmax(0, 1.38fr); }
.oracle-setup, .oracle-actions { background: radial-gradient(ellipse at 12% 0%, #62445b51, transparent 67%), #23182ccc; border-color: #c9a37061; box-shadow: inset 0 1px #e5bc8126, 0 20px 42px #0b07149c; }
.oracle-result { position: relative; min-width: 0; }
.oracle-setup { grid-column: 1; grid-row: 1; align-self: start; }
.oracle-stage { grid-column: 2; position: relative; isolation: isolate; display: grid; justify-items: center; gap: 16px; overflow: hidden; min-height: 386px; padding: 25px 18px; border: 1px solid #d6ba775b; border-radius: 15px; background: radial-gradient(ellipse at 50% 36%, #73516e52, #1b102871 67%); box-shadow: inset 0 0 0 4px #b88a4d14, 0 22px 48px #10091685; }
.oracle-stage:only-child { grid-column: 1 / -1; width: min(100%, 620px); justify-self: center; }
@media (max-height:520px) and (min-width:768px) { .oracle-stage { min-height:0; padding:12px; gap:8px; } }
.stage-halo { position: absolute; top: 13%; left: 50%; width: min(80%, 310px); aspect-ratio: 1; border-radius: 50%; border: 1px solid #dfb47744; box-shadow: inset 0 0 0 7px #e6b57612, 0 0 26px #d9935920; transform: translateX(-50%); z-index: -1; }
.oracle-object { display: grid; justify-items: center; margin: 0; width: min(100%, 244px); height: 258px; align-items:center; background: transparent; border: 0; transform-origin: center 72%; }
.stage-copy { width: min(100%, 240px); text-align: center; gap: 8px; }
.stage-copy .btn { width: 100%; }
@media (max-width: 767px) {
  .oracle-workspace, .oracle-result-layout { grid-template-columns: 1fr; }
  .oracle-stage { grid-column: 1; min-height: 0; padding: 12px; gap: 7px; }
  .oracle-setup { grid-column: auto; grid-row: auto; }
  .oracle-object { height:158px; width:160px; }
  .oracle-result { grid-row: auto; }
  .stage-halo { top: 5%; width: min(64%, 210px); }
}
.cast-desktop-question { white-space: pre-wrap; overflow-wrap: anywhere; }
@media (max-width: 767px) { .cast-desktop-question { display: none; } }
</style>

<style scoped>
.oracle-result-layout { grid-template-areas:"landing reading" "actions reading"; grid-template-rows:auto 1fr; }
.oracle-landing { grid-area:landing; justify-items:center; background:#2b1e2fd6; }
.oracle-actions { grid-area:actions; }
.oracle-result { grid-area:reading; }
@media(max-width:767px){.oracle-result-layout{grid-template-areas:"landing" "reading" "actions";grid-template-rows:auto;}}
</style>
