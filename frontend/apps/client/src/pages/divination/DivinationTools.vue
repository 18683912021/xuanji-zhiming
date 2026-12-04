<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import SelectField from '../../components/SelectField.vue'
import NavLink from '../../components/NavLink.vue'
import ResultCardFrame from '../../components/ResultCardFrame.vue'
import { confirmAction, destination, type Query } from '../../shared/navigation'
import { apiMessage, identity, live, requireVisitor, restoreIdentity } from '../../shared/api'
import { dreamMoods, dreamThemes } from '../../features/divination/dream'
import DreamReview from '../../features/divination/DreamReview.vue'
import { dreamTopics } from '../../features/divination/content'
import { createReading, type Reading } from '../../features/divination/records'
import { lightToolHistory } from '../../features/divination/resultSummary'
import { divinationDrafts as drafts } from '../../features/divination/draft'
import { prepareAttempt, readingAttempts, setAttempt, submitAttempt } from '../../features/divination/readingAttempts'

const props = defineProps<{ query: Query }>()
const kind = 'dream'
type DreamIntent = 'record' | 'review'
interface DreamSubmission { text: string; mood?: string; topic?: string; intent?: DreamIntent }
const mood = ref('')
const dream = ref('')
const theme = ref('')
const currentExample = ref<(typeof dreamTopics)[number]>()
const more = ref(false)
const remaining = computed(() => Math.max(0, 1000 - dream.value.length))
const captured = ref<Reading>()
const intent = ref<DreamIntent>('record')
let alive = true
let epoch = 0
onBeforeUnmount(() => { alive = false; epoch++ })
const pending = ref(false)
const error = ref('')
const ready = ref(!live)
const attempt = computed(() => live ? readingAttempts.state.value[kind] : undefined)
const submitted = computed(() => attempt.value?.payload as DreamSubmission | undefined)
const resultTarget = computed(() => destination('account', 'result', {
  id: captured.value?.id, from: 'light-tool', tool: kind, origin: props.query.from, topic: props.query.topic, mode: props.query.mode,
}))

function draftValues() {
  return { question: '', lines: [], method: '', theme: theme.value, dream: dream.value, mood: mood.value, updatedAt: new Date().toISOString() }
}

function hydrate() {
  epoch++
  pending.value = false
  ready.value = false
  const current = drafts.state.value[kind]
  dream.value = current?.dream || ''
  mood.value = current?.mood || ''
  theme.value = current?.theme || ''
  captured.value = undefined
  currentExample.value = undefined
  more.value = Boolean(current?.mood || current?.theme)
  error.value = ''
  ready.value = true
}

if (live) {
  watch(() => identity.value?.id, (_, previous) => {
    if (ready.value && previous) hydrate()
  }, { flush: 'sync' })
  onMounted(async () => {
    await restoreIdentity()
    if (!alive) return
    hydrate()
    if (attempt.value?.readingId) void resume()
  })
} else hydrate()
watch([dream, mood, theme], () => {
  if (ready.value && !attempt.value) drafts.write({ ...drafts.state.value, [kind]: draftValues() })
}, { flush: 'sync' })

async function execute(payload?: DreamSubmission) {
  if (pending.value) return
  const run = epoch
  pending.value = true
  error.value = ''
  try {
    const owner = identity.value?.id
    const inputs = draftValues()
    const account = await requireVisitor()
    if (!alive || run !== epoch || (owner && owner !== account.id) || (!owner && !account.is_guest)) return
    if (!owner && !attempt.value) drafts.write({ ...drafts.state.value, [kind]: inputs })
    const current = attempt.value || (payload && prepareAttempt(kind, payload))
    if (!current) return
    const item = await submitAttempt(kind, current, account.id)
    if (alive && run === epoch && identity.value?.id === account.id) return item
  } catch (cause) {
    if (alive && run === epoch) error.value = apiMessage(cause)
  } finally {
    if (run === epoch) pending.value = false
  }
}
async function resume() {
  const action = submitted.value?.intent || 'record'
  showRecord(await execute(), action)
}

function startAgain() {
  const completed = !!captured.value || !!attempt.value?.readingId
  const reset = () => {
    if (!setAttempt(kind, undefined)) return
    if (completed) {
      dream.value = ''
      theme.value = ''
      mood.value = ''
      currentExample.value = undefined
    }
    captured.value = undefined
    error.value = ''
  }
  if (completed) reset()
  else confirmAction('返回编辑原文？', '本次提交可能已完成。已生成的梦境可在体验记录中回看。', () => {
    const source = submitted.value
    reset()
    if (!attempt.value && source?.text) {
      dream.value = source.text
      mood.value = source.mood || ''
      theme.value = source.topic || ''
      more.value = Boolean(source.mood || source.topic)
      drafts.write({ ...drafts.state.value, [kind]: draftValues() })
    }
  })
}

function editCopy() {
  if (pending.value || !captured.value || !setAttempt(kind, undefined)) return
  const record = captured.value
  captured.value = undefined
  dream.value = record.topic
  theme.value = record.dream?.topic || ''
  mood.value = record.dream?.mood || ''
  more.value = Boolean(mood.value || theme.value)
  drafts.write({ ...drafts.state.value, [kind]: draftValues() })
}

function showRecord(item: Reading | undefined, action: DreamIntent) {
  if (!item) return
  intent.value = action
  captured.value = item
  if (uni.getWindowInfo().windowWidth < 768) {
    void nextTick(() => {
      if (alive && captured.value?.id === item.id) uni.pageScrollTo({ selector: '#dream-result', duration: 0 })
    })
  }
}

async function saveDream(action: DreamIntent) {
  if (captured.value || pending.value || !dream.value.trim()) return
  const text = dream.value.trim()
  if (live) {
    showRecord(await execute({ text, mood: mood.value || undefined, topic: theme.value || undefined, intent: action }), action)
    return
  }
  const fragments = text.split(/(?<=[。！？!?；;])|\n+/).map(line => line.trim()).filter(Boolean).slice(0, 3).map(line => line.slice(0, 200))
  const item = createReading({
    kind: 'dream', title: '梦境记录', topic: text,
    summary: mood.value ? '醒来的感受 · ' + mood.value : '私人梦境记录',
    dream: { mood: mood.value, topic: theme.value || undefined, fragments },
    sections: [], source: destination('divination', 'dream'),
  }, true, 'dream-local-v1')
  showRecord(item, action)
}

function selectDream(item: (typeof dreamTopics)[number]) {
  const fill = () => {
    currentExample.value = item
    dream.value = item.text
  }
  if (dream.value.trim() && dream.value !== currentExample.value?.text && dream.value !== item.text) {
    confirmAction('替换当前梦稿？', '将所选示例填入输入框，之后仍可修改。', fill)
  } else fill()
}
</script>

<template>
  <view class="content-width stack dream-experience">
    <text v-if="error" class="notice error" role="alert">{{ error }}</text>
    <view v-if="!ready" class="panel" role="status">正在读取体验进度…</view>
    <view v-else-if="captured" id="dream-result">
      <ResultCardFrame title="私人梦境已保存" full>
        <DreamReview v-if="intent === 'review'" :key="captured.id" :reading="captured" />
        <template v-else>
          <text v-if="captured.dream?.mood" class="gold">醒来时的感受 · {{ captured.dream.mood }}</text>
          <text class="dream-excerpt">{{ captured.topic }}</text>
          <button class="btn primary" @tap="intent = 'review'">查看简短整理</button>
        </template>
        <view class="actions">
          <NavLink class="btn" :to="resultTarget">回看这份记录</NavLink>
          <button class="link" @tap="editCopy">修改后另存</button>
          <button class="link" @tap="startAgain">记录另一个梦</button>
        </view>
      </ResultCardFrame>
    </view>
    <view v-else-if="attempt" class="panel stack" aria-live="polite">
      <text class="panel-head">{{ pending ? '正在保存私人梦境…' : attempt.readingId ? '可回看本次梦境' : '本次保存待确认' }}</text>
      <text v-if="!attempt.readingId && !pending" class="muted">原文保留在本机。可稍后回来，重试会沿用这一份记录。</text>
      <view v-if="submitted?.text" class="notice stack">
        <text class="field-label">这次提交的梦境</text>
        <text class="dream-excerpt dream-pending-excerpt">{{ submitted.text }}</text>
        <text v-if="submitted.mood" class="muted small">醒来时的感受 · {{ submitted.mood }}</text>
        <text v-if="submitted.topic" class="muted small">主题 · {{ submitted.topic }}</text>
      </view>
      <view class="actions">
        <button class="btn primary" :disabled="pending" @tap="resume">{{ attempt.readingId ? '读取同一份记录' : '重试本次保存' }}</button>
        <button class="btn" :disabled="pending" @tap="startAgain">{{ attempt.readingId ? '记录另一个梦' : '返回编辑原文' }}</button>
        <NavLink class="link" :to="lightToolHistory(kind, query, 'drafts')">稍后从未完成体验继续</NavLink>
      </view>
    </view>
    <view v-else class="dream-layout">
      <view class="panel reading-panel stack">
        <view>
          <text class="field-label">梦境原文</text>
          <textarea v-model="dream" class="field area dream-original" aria-label="梦境原文" maxlength="1000"
            placeholder="记下梦里最清楚的一个画面" :disabled="pending" aria-describedby="dream-count" />
          <text id="dream-count" v-if="dream" class="muted small block dream-count">还可输入 {{ remaining }} 字</text>
        </view>
        <view class="dream-examples stack">
          <text class="muted small">点一个场景填入示例，文字可以修改。</text>
          <view class="chips">
            <button v-for="item in dreamTopics" :key="item.name" class="chip" :class="{ selected: currentExample?.name === item.name }"
              :aria-pressed="currentExample?.name === item.name" role="button" tabindex="0"
              @tap="selectDream(item)" @keydown.enter.prevent="selectDream(item)">{{ item.name }}</button>
          </view>
        </view>
        <view class="actions">
          <button class="btn primary dream-review-action" :disabled="!dream.trim() || pending" @tap="saveDream('review')">整理这段梦</button>
          <button class="link dream-save" :disabled="!dream.trim() || pending" @tap="saveDream('record')">仅记下来</button>
        </view>
        <text class="muted small">保存为私人记录。继续用 AI 时，可以核对拟送出的片段。</text>
        <view class="actions dream-extras">
          <button class="link" :aria-expanded="more" @tap="more = !more">{{ more ? '收起感受与主题' : '补充感受与主题' }}</button>
        </view>
        <view v-if="more" class="cols-2">
          <SelectField v-model="mood" label="醒来时的感受（可选）"
            :options="[{ value: '', label: '暂不补充' }, ...dreamMoods.map(value => ({ value, label: value }))]" />
          <SelectField v-model="theme" label="主题（可选）"
            :options="[{ value: '', label: '暂不选择' }, ...dreamThemes.map(value => ({ value, label: value }))]" />
        </view>
        <NavLink class="link" :to="lightToolHistory(kind, query)">我的梦境记录</NavLink>
      </view>
    </view>
  </view>
</template>

<style scoped>
.dream-original { min-height: 180px; line-height: 1.65; background: #1b1527; color: #f6edf9; }
.dream-layout { width: min(100%, 760px); margin: 0 auto; }
.dream-examples { gap: 5px; }
.dream-extras { justify-content: space-between; }
.dream-excerpt { white-space: pre-wrap; overflow-wrap: anywhere; }
.dream-pending-excerpt { overflow-wrap: anywhere; }
.dream-count { margin-top:4px; text-align:right; }
.dream-review-action,.dream-save { min-height: var(--control-height); }
@media (max-width: 767px) { .dream-original { min-height: 105px; } }
</style>
