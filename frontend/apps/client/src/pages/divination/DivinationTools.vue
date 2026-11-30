<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import SelectField from '../../components/SelectField.vue'
import SectionHeading from '../../components/SectionHeading.vue'
import { confirmAction, destination, go } from '../../shared/navigation'
import { apiMessage, identity, live, requireVisitor, restoreIdentity } from '../../shared/api'
import { findConcern } from '../../features/catalog/concerns'
import { dreamMoods, dreamThemes } from '../../features/divination/dream'
import { dreamTopics } from '../../features/divination/content'
import { createReading } from '../../features/divination/records'
import { divinationDrafts as drafts } from '../../features/divination/draft'
import { prepareAttempt, readingAttempts, setAttempt, submitAttempt } from '../../features/divination/readingAttempts'

const props = defineProps<{ view: string; concernId?: string; restart?: boolean }>()
const kind = 'dream'
const concern = findConcern(props.concernId)
const mood = ref('平静')
const dream = ref('')
const theme = ref('')
const currentExample = ref<(typeof dreamTopics)[number]>()
const remaining = computed(() => Math.max(0, 1000 - dream.value.length))
const captured = ref(false)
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
  mood.value = current?.mood || '平静'
  theme.value = current?.theme || ''
  captured.value = false
  error.value = ''
  ready.value = true
}

if (live) {
  watch(() => identity.value?.id, (_, previous) => {
    if (ready.value && previous) hydrate()
  }, { flush: 'sync' })
  onMounted(async () => {
    await restoreIdentity()
    if (props.restart && setAttempt(kind, undefined)) drafts.write({ ...drafts.state.value, [kind]: undefined })
    hydrate()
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
    if (owner && owner !== account.id) return
    if (!owner && !attempt.value) drafts.write({ ...drafts.state.value, [kind]: inputs })
    const current = attempt.value || (payload && prepareAttempt(kind, payload))
    if (!current) return
    const item = await submitAttempt(kind, current, account.id)
    return item
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}
async function resume() {
  showRecord(await execute())
}

function startAgain() {
  const reset = () => {
    if (!setAttempt(kind, undefined)) return
    captured.value = false
    error.value = ''
  }
  if (attempt.value?.readingId) { reset(); dream.value = ''; theme.value = ''; mood.value = '平静' }
  else confirmAction('开始新的体验？', '当前请求可能已经完成，仍可在体验记录中回看。', reset)
}

function showRecord(item: ReturnType<typeof createReading>) {
  if (item) {
    captured.value = true
    go(destination('account', 'result', { id: item.id }), 'replace')
  }
}

async function saveDream() {
  if (captured.value || pending.value || !dream.value.trim()) return
  if (live) {
    showRecord(await execute({ text: dream.value.trim(), mood: mood.value, topic: theme.value || undefined }))
    return
  }
  showRecord(
    createReading(
      {
        kind: 'dream',
        title: '梦境记录',
        topic: dream.value.trim(),
        summary: '醒来的感受 · ' + mood.value,
        dream: { mood: mood.value, topic: theme.value || undefined },
        sections: [],
        source: destination('divination', 'dream'),
      },
      true,
    ),
  )
}

function selectDream(item: (typeof dreamTopics)[number]) {
  currentExample.value = item
}
</script>

<template>
  <view class="content-width stack dream-experience">
    <text v-if="error" class="notice error">{{ error }}</text>
    <view v-if="!ready" class="panel"><text class="muted">正在读取体验进度…</text></view>
    <view v-else-if="attempt" class="panel stack" aria-live="polite">
      <text class="panel-head">{{ pending ? '正在提交体验…' : attempt.readingId ? '本次体验已完成' : '本次提交待确认' }}</text>
      <text v-if="!attempt.readingId && !pending" class="muted">重试会沿用本次已提交的输入。</text>
      <view class="actions">
        <button class="btn primary" :disabled="pending" @tap="resume">
          {{ attempt.readingId ? '查看本次结果' : '重试本次提交' }}
        </button>
        <button class="btn" :disabled="pending" @tap="startAgain">
          开始新体验
        </button>
      </view>
    </view>
    <template v-else-if="view === 'dream'">
      <view class="split dream-layout"
        ><view class="panel stack">
          <view
            ><text class="field-label">梦境原文</text
            ><textarea
              v-model="dream"
              class="field area dream-original"
              aria-label="梦境原文"
              maxlength="1000"
              placeholder="记下梦里的情绪、人物或几个关键画面"
            />
          </view>
          <SelectField
            v-model="mood"
            label="醒来时的感受"
            :options="dreamMoods.map((value) => ({ value, label: value }))"
          />
          <text class="muted small">还可输入 {{ remaining }} 字</text>
          <SelectField v-model="theme" label="主题（可选）"
            :options="[{ value: '', label: '暂不选择' }, ...dreamThemes.map(value => ({ value, label: value }))]" />
          <text class="muted small">梦境原文、感受和所选主题会保存为私人记录。解梦可在回看时单独开始。</text>
          <button class="btn primary dream-save" role="button" tabindex="0" :disabled="!dream.trim() || pending"
            @tap="saveDream" @keydown.enter.prevent="saveDream" @keydown.space.prevent="saveDream">保存私人梦境</button> </view
        ><view class="panel stack"
          ><SectionHeading title="从一个画面写起" />
          <button v-for="item in dreamTopics" :key="item.name" class="row-link dream-example" role="button" tabindex="0" @tap="selectDream(item)"
            @keydown.enter.prevent="selectDream(item)" @keydown.space.prevent="selectDream(item)">
            <text>{{ item.name }}</text
            ><text class="gold">查看写法</text>
          </button>
          <view v-if="currentExample" class="notice stack">
            <text>{{ currentExample.text }}</text>
            <text class="muted small">{{ currentExample.note }}</text>
            <button v-if="!dream.trim()" class="link" @tap="dream = currentExample.text">填入示例</button>
          </view>
        </view></view
      >
    </template>
  </view>
</template>

<style scoped>
.dream-original { min-height: 220px; line-height: 1.65; }
.dream-layout { align-items: start; }
.dream-example { justify-content: space-between; min-height: 44px; padding: 8px 12px; margin: 0; width: 100%;
  font-size: 14px; color: inherit; border-radius: 8px; text-align: left; background: #ffffff08; }
.dream-example::after { border: 0; }
.dream-example text { pointer-events: none; }
.dream-layout .panel { background: linear-gradient(145deg, #34253ddd, #21172bed); }
@media (max-width: 767px) { .dream-original { min-height: 155px; } }
</style>
