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
  watch([dream, mood, theme], () => {
    if (ready.value && !attempt.value) drafts.write({ ...drafts.state.value, [kind]: draftValues() })
  }, { flush: 'sync' })
}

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
  currentExample.value = item
  if (!dream.value.trim()) dream.value = item.text
}

function useExample() {
  const example = currentExample.value
  if (!example) return
  if (dream.value.trim() && dream.value !== example.text) {
    confirmAction('替换当前文字？', '示例填入后仍可修改。', () => { dream.value = example.text })
  } else dream.value = example.text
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
    <view v-else class="split dream-layout">
      <view class="panel stack">
        <view>
          <text class="field-label">梦境原文</text>
          <textarea v-model="dream" class="field area dream-original" aria-label="梦境原文" maxlength="1000"
            placeholder="记下梦里最清楚的一个画面" :disabled="pending" />
        </view>
        <text class="muted small">还可输入 {{ remaining }} 字</text>
        <view class="cols-2">
          <SelectField v-model="mood" label="醒来时的感受（可选）"
            :options="[{ value: '', label: '暂不补充' }, ...dreamMoods.map(value => ({ value, label: value }))]" />
          <SelectField v-model="theme" label="主题（可选）"
            :options="[{ value: '', label: '暂不选择' }, ...dreamThemes.map(value => ({ value, label: value }))]" />
        </view>
        <view class="actions">
          <button class="btn primary dream-review-action" :disabled="!dream.trim() || pending" @tap="saveDream('review')">直接解读</button>
          <button class="btn dream-save" :disabled="!dream.trim() || pending" @tap="saveDream('record')">仅记下来</button>
        </view>
        <text class="muted small">原文保存为私人记录。直接解读先展示原文摘录和反思提示。AI 追问需另行核对并发送。</text>
      </view>
      <view class="panel stack">
        <text class="panel-head">常见梦境</text>
        <view class="chips">
          <button v-for="item in dreamTopics" :key="item.name" class="chip" :class="{ selected: currentExample?.name === item.name }"
            :aria-pressed="currentExample?.name === item.name" @tap="selectDream(item)">{{ item.name }}</button>
        </view>
        <view v-if="currentExample" class="notice stack">
          <text>{{ currentExample.text }}</text>
          <text class="muted small">{{ currentExample.note }}</text>
          <button v-if="dream !== currentExample.text" class="link" @tap="useExample">填入这句示例</button>
        </view>
        <NavLink class="link" :to="destination('account', 'records', { kind: 'dream' })">我的梦境记录</NavLink>
      </view>
    </view>
  </view>
</template>

<style scoped>
.dream-original { min-height: 220px; line-height: 1.65; }
.dream-layout { align-items: start; }
.dream-excerpt { white-space: pre-wrap; overflow-wrap: anywhere; }
.dream-layout .panel { background: linear-gradient(145deg, #34253ddd, #21172bed); }
@media (max-width: 767px) { .dream-original { min-height: 155px; } }
</style>
