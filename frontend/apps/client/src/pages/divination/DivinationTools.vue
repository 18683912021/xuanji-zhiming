<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import SelectField from '../../components/SelectField.vue'
import NavLink from '../../components/NavLink.vue'
import ResultCardFrame from '../../components/ResultCardFrame.vue'
import { confirmAction, destination } from '../../shared/navigation'
import { apiMessage, identity, live, requireVisitor, restoreIdentity } from '../../shared/api'
import { dreamMoods, dreamThemes } from '../../features/divination/dream'
import DreamReview from '../../features/divination/DreamReview.vue'
import { dreamTopics } from '../../features/divination/content'
import { createReading, type Reading } from '../../features/divination/records'
import { divinationDrafts as drafts } from '../../features/divination/draft'
import { prepareAttempt, readingAttempts, setAttempt, submitAttempt } from '../../features/divination/readingAttempts'

const props = defineProps<{ view: string; concernId?: string; restart?: boolean }>()
const kind = 'dream'
type DreamIntent = 'record' | 'review'
const mood = ref('')
const dream = ref('')
const theme = ref('')
const currentExample = ref<(typeof dreamTopics)[number]>()
const more = ref(false)
const remaining = computed(() => Math.max(0, 1000 - dream.value.length))
const captured = ref<Reading>()
const intent = ref<DreamIntent>('record')
let alive = true
onBeforeUnmount(() => { alive = false })
const pending = ref(false)
const error = ref('')
const ready = ref(!live)
const attempt = computed(() => live ? readingAttempts.state.value[kind] : undefined)

function draftValues() {
  return { question: '', lines: [], method: '', theme: theme.value, dream: dream.value, mood: mood.value, updatedAt: new Date().toISOString() }
}

function hydrate() {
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
    if (props.restart && setAttempt(kind, undefined)) drafts.write({ ...drafts.state.value, [kind]: undefined })
    hydrate()
    if (attempt.value?.readingId) void resume()

  })
} else hydrate()
watch([dream, mood, theme], () => {
  if (ready.value && !attempt.value) drafts.write({ ...drafts.state.value, [kind]: draftValues() })
}, { flush: 'sync' })

async function execute(payload?: object) {
  if (pending.value) return
  pending.value = true
  error.value = ''
  try {
    const owner = identity.value?.id
    const inputs = draftValues()
    const account = await requireVisitor()
    if (!alive || (owner && owner !== account.id) || (!owner && !account.is_guest)) return
    if (!owner && !attempt.value) drafts.write({ ...drafts.state.value, [kind]: inputs })
    const current = attempt.value || (payload && prepareAttempt(kind, payload))
    if (!current) return
    const item = await submitAttempt(kind, current, account.id)
    if (alive && identity.value?.id === account.id) return item
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}
async function resume() {
  const previous = attempt.value?.payload as { intent?: DreamIntent } | undefined
  showRecord(await execute(), previous?.intent || 'record')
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
  else confirmAction('开始新的体验？', '当前请求可能已经完成，仍可在体验记录中回看。', reset)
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
          <NavLink class="btn" :to="destination('account', 'result', { id: captured.id })">回看这份记录</NavLink>
          <button class="link" @tap="editCopy">修改后另存</button>
          <button class="link" @tap="startAgain">记录另一个梦</button>
        </view>
      </ResultCardFrame>
    </view>
    <view v-else-if="attempt" class="panel stack" aria-live="polite">
      <text class="panel-head">{{ pending ? '正在保存私人梦境…' : attempt.readingId ? '可回看本次梦境' : '本次保存待确认' }}</text>
      <text v-if="!attempt.readingId && !pending" class="muted">重试会沿用同一份原文和所选操作。</text>
      <view class="actions">
        <button class="btn primary" :disabled="pending" @tap="resume">{{ attempt.readingId ? '读取同一份记录' : '重试本次保存' }}</button>
        <button class="btn" :disabled="pending" @tap="startAgain">开始新记录</button>
      </view>
    </view>
    <view v-else class="dream-layout">
      <view class="panel reading-panel stack">
        <view>
          <text class="field-label">梦境原文</text>
          <textarea v-model="dream" class="field area dream-original" aria-label="梦境原文" maxlength="1000"
            placeholder="记下梦里最清楚的一个画面" :disabled="pending" />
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
          <text v-if="dream" class="muted small">还可输入 {{ remaining }} 字</text>
        </view>
        <view v-if="more" class="cols-2">
          <SelectField v-model="mood" label="醒来时的感受（可选）"
            :options="[{ value: '', label: '暂不补充' }, ...dreamMoods.map(value => ({ value, label: value }))]" />
          <SelectField v-model="theme" label="主题（可选）"
            :options="[{ value: '', label: '暂不选择' }, ...dreamThemes.map(value => ({ value, label: value }))]" />
        </view>
        <NavLink class="link" :to="destination('account', 'records', { kind: 'dream' })">我的梦境记录</NavLink>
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
@media (max-width: 767px) { .dream-original { min-height: 105px; } }
</style>
