<script setup lang="ts">
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import NavLink from '../../components/NavLink.vue'
import PersonalityResult from '../../features/divination/PersonalityResult.vue'
import PersonalityTypeDetail from '../../features/divination/PersonalityTypeDetail.vue'
import { fetchPersonalityCatalog, personalityCatalog, personalityDraft, previewPersonality, type Choice } from '../../features/divination/personality'
import { createReading, performReading } from '../../features/divination/records'
import { ApiError, apiMessage, identity, live, requestId, requireVisitor, restoreIdentity } from '../../shared/api'
import { confirmAction, destination, go, type Query } from '../../shared/navigation'
import { localStore } from '../../shared/storage'

const props = defineProps<{ query: Query }>()
const atlas = props.query.mode === 'atlas'
const showExample = ref(false)
const inspected = ref(props.query.type && personalityCatalog.types[props.query.type] ? props.query.type : '')
const bank = shallowRef(personalityCatalog)
const ready = ref(!live || atlas)
const pending = ref(false)
const error = ref('')
const attempt = personalityDraft.state
const oldDeviceDraft = localStore<{ answers: (number | null)[]; current: number; finished: boolean }>('mbti', { answers: [], current: 0, finished: false })
const rows = computed(() => new Map(bank.value.questions.map(item => [item.id, item])))
const order = computed(() => attempt.value?.order || bank.value.questions.map(item => item.id))
const step = computed(() => attempt.value?.step || 0)
const current = computed(() => rows.value.get(order.value[step.value] || ''))
const available = computed(() => attempt.value?.version === bank.value.version && !!current.value)
const selected = computed(() => current.value && attempt.value?.answers[current.value.id])
const unanswered = computed(() => order.value.filter(id => attempt.value?.answers[id] == null))
const result = computed(() => attempt.value && previewPersonality(bank.value, attempt.value))
const sampleResult = computed(() => {
  const questions = personalityCatalog.questions
  const leftQuestions: Record<string, number> = { energy: 7, information: 4, decision: 3, pace: 0 }
  return previewPersonality(personalityCatalog, {
    version: personalityCatalog.version,
    order: questions.map(item => item.id),
    answers: Object.fromEntries(questions.map(item => {
      const position = Number(item.id.split('-').at(-1))
      const left = position <= (leftQuestions[item.axis] ?? 0)
      return [item.id, Number(left === item.reverse) as Choice]
    })),
  })
})
const history = destination('account', 'records', { kind: 'mbti' })
let loadNumber = 0

function write(next: NonNullable<typeof attempt.value>) {
  return personalityDraft.write({ ...next, updatedAt: new Date().toISOString() })
}
function start() {
  if (pending.value) return
  showExample.value = false
  bank.value = personalityCatalog
  error.value = ''
  write({
    version: bank.value.version, order: bank.value.questions.map(item => item.id), answers: {},
    key: requestId(), phase: 'questions', step: 0, updatedAt: '',
  })
}
function restart() {
  if (attempt.value && !attempt.value.readingId && !pending.value) {
    confirmAction('重新测验', '开始一份空白答卷。之前已保存的结果可在历史查看。', start)
  } else start()
}
function restoreDevice() {
  const old = oldDeviceDraft.state.value
  start()
  if (!attempt.value) return
  const answers: NonNullable<typeof attempt.value>['answers'] = {}
  for (const question of personalityCatalog.questions) {
    const axis = personalityCatalog.axes.findIndex(item => item.id === question.axis)
    const index = Number(question.id.split('-').at(-1)) - 1
    const value = old.answers[axis * 7 + index]
    if (value === 0 || value === 1) answers[question.id] = (question.reverse ? 1 - value : value) as Choice
  }
  write({ ...attempt.value, answers, phase: 'review' })
}
function choose(value: Choice) {
  if (!current.value || !attempt.value || pending.value || selected.value === value || attempt.value.readingId) return
  write({ ...attempt.value, answers: { ...attempt.value.answers, [current.value.id]: value }, key: requestId() })
}
function jump(index: number) {
  if (!attempt.value || pending.value || attempt.value.readingId) return
  write({ ...attempt.value, step: index, phase: 'questions' })
}
function advance(skip = false) {
  if (!attempt.value || !current.value || pending.value || (!skip && selected.value == null) || attempt.value.readingId) return
  const next = { ...attempt.value }
  if (skip && selected.value != null) {
    next.answers = { ...next.answers }
    delete next.answers[current.value.id]
    next.key = requestId()
  }
  if (next.step < order.value.length - 1) next.step++
  else next.phase = 'review'
  write(next)
}
function review() {
  if (attempt.value && !pending.value && !attempt.value.readingId) write({ ...attempt.value, phase: 'review' })
}
function showResult() {
  if (attempt.value && result.value) write({ ...attempt.value, phase: 'result' })
}

async function loadBank() {
  const stamp = ++loadNumber
  error.value = ''
  const version = attempt.value?.version
  bank.value = personalityCatalog
  if (!version || version === bank.value.version) return
  try {
    const previous = await fetchPersonalityCatalog(version)
    if (stamp === loadNumber) bank.value = previous
  } catch (cause) { if (stamp === loadNumber) error.value = apiMessage(cause) }
}
onMounted(async () => {
  if (atlas) return
  await restoreIdentity()
  if (props.query.restart === '1') {
    start()
    await go(destination('divination', 'mbti'), 'replace')
  } else await loadBank()
  ready.value = true
})
watch(() => identity.value?.id, (owner, previous) => {
  if (ready.value && !atlas && previous && owner !== previous) void loadBank()
})

async function save() {
  const draft = attempt.value
  const preview = result.value
  if (!draft || !preview || pending.value) return
  if (draft.readingId) return void go(destination('account', 'result', { id: draft.readingId }))
  error.value = ''
  pending.value = true
  try {
    const owner = identity.value?.id
    let submittedOwner = owner
    let record
    if (live) {
      const visitor = await requireVisitor()
      if (owner && visitor.id !== owner) throw new ApiError(409, 'reading_account_changed', '账号已切换，请打开当前账号的答卷。')
      submittedOwner = visitor.id
      if (!owner && !write(draft)) return
      record = await performReading('mbti', {
        version: draft.version, order: draft.order, answers: draft.answers,
      }, draft.key, undefined, undefined, visitor.id)
    } else {
      record = createReading({
        kind: 'mbti', title: '四维性格测验', summary: '本次偏好 · ' + preview.pattern,
        personality: preview, topic: '', sections: [], source: destination('divination', 'mbti'),
      }, true, draft.version)
    }
    if (!record || (live && submittedOwner !== identity.value?.id)) return
    write({ ...draft, readingId: record.id })
    void go(destination('account', 'result', { id: record.id }))
  } catch (cause) { error.value = apiMessage(cause) }
  finally { pending.value = false }
}
</script>

<template>
  <view class="content-width preference-page">
    <template v-if="atlas">
      <view class="panel stack preference-card">
        <view class="preference-top">
          <text class="panel-head">16 型图鉴</text>
          <NavLink class="link" :to="destination('divination','mbti')">四维测验</NavLink>
        </view>
        <view class="type-index">
          <button v-for="(guide, code) in personalityCatalog.types" :key="code" class="type-cell" role="button" tabindex="0"
            @tap="inspected = code" @keydown.enter.prevent="inspected = code" @keydown.space.prevent="inspected = code">
            <text class="gold">{{ code }}</text><text>{{ guide.title }}</text>
          </button>
        </view>
      </view>
      <PersonalityTypeDetail v-if="inspected" :code="inspected" @close="inspected = ''" />
    </template>
    <view v-else class="panel stack preference-card">
      <view class="preference-top">
        <NavLink class="link preference-history" :to="history">测验历史</NavLink>
      </view>
      <text v-if="error" class="notice error" role="alert">{{ error }}</text>
      <text v-if="!ready" class="muted" role="status">正在读取答题进度…</text>
      <template v-else-if="!attempt">
        <text class="panel-head">{{ personalityCatalog.questions.length }} 道情境题 · 约 2–4 分钟</text>
        <text>选出更符合你平时做法的一项。可以跳过、回退修改，答完四维后查看结果。</text>
        <text class="muted small">答案用于观察偏好，会随答题情境变化。保存测验与同步个人资料是两项操作。</text>
        <view class="actions">
          <button class="btn primary preference-start" role="button" tabindex="0" @tap="start" @keydown.enter.prevent="start">开始测验</button>
          <button class="btn preference-example" :aria-expanded="showExample" role="button" tabindex="0"
            @tap="showExample = !showExample" @keydown.enter.prevent="showExample = !showExample">{{ showExample ? '收起示例' : '查看示例结果' }}</button>
          <NavLink class="btn" :to="destination('divination','mbti',{mode:'atlas'})">16 型图鉴</NavLink>
          <button v-if="oldDeviceDraft.state.value.answers.length" class="btn" @tap="restoreDevice">导入本设备的旧答卷</button>
        </view>
        <text v-if="oldDeviceDraft.state.value.answers.length" class="muted small">旧答卷可以继续作答，并按新版权重计算。</text>
        <view v-if="showExample && sampleResult" class="preference-example-result">
          <PersonalityResult :value="sampleResult" example />
        </view>
      </template>

      <template v-else-if="!available">
        <text class="muted">暂时无法读取这份答卷使用的题库。</text>
        <view class="actions"><button class="btn" @tap="loadBank">重试</button><button class="btn" @tap="restart">开始新版测验</button></view>
      </template>

      <template v-else-if="attempt?.phase === 'questions' && current">
        <text class="muted small preference-position">第 {{ step + 1 }} / {{ order.length }} 题</text>
        <text class="panel-head preference-question">{{ current.prompt }}</text>
        <view class="stack">
          <button v-for="(option, index) in current.options" :key="current.id + index" class="preference-option"
            :class="{ selected: selected === index }" role="button" tabindex="0" :aria-pressed="selected === index"
            @tap="choose(index as Choice)" @keydown.enter.prevent="choose(index as Choice)" @keydown.space.prevent="choose(index as Choice)">
            <text class="choice-marker">{{ selected === index ? '●' : '○' }}</text><text>{{ option }}</text>
          </button>
        </view>
        <view class="stack preference-question-footer">
          <view class="preference-top muted small"><text>已答 {{ order.length - unanswered.length }} / {{ order.length }} 题</text><button class="link" @tap="review">核对进度</button></view>
          <view class="preference-progress" :aria-valuenow="order.length - unanswered.length" :aria-valuemax="order.length" role="progressbar" aria-label="答题进度">
            <view :style="{ width: (order.length - unanswered.length) / order.length * 100 + '%' }" />
          </view>
          <view class="actions preference-nav">
            <button class="btn preference-previous" :disabled="step === 0" @tap="jump(step - 1)">上一题</button>
            <button class="btn preference-skip" @tap="advance(true)">跳过</button>
            <button class="btn primary preference-next" :disabled="selected == null" @tap="advance()">{{ step === order.length - 1 ? '核对答案' : '下一题' }}</button>
          </view>
        </view>
      </template>

      <template v-else-if="attempt?.phase === 'review'">
        <text class="panel-head">核对答卷</text>
        <text class="muted">{{ unanswered.length ? '还有 ' + unanswered.length + ' 题未答，点击题号继续。' : order.length + ' 题均已回答，可以回退修改或查看结果。' }}</text>
        <view class="type-index review-index">
          <button v-for="(id, index) in order" :key="id" class="type-cell preference-review-item" :class="{ unanswered: attempt.answers[id] == null }"
            role="button" tabindex="0" @tap="jump(index)" @keydown.enter.prevent="jump(index)">
            <text>第 {{ index + 1 }} 题</text><text class="small">{{ attempt.answers[id] == null ? '未答' : '已答' }}</text>
          </button>
        </view>
        <view class="actions">
          <button class="btn preference-return-question" @tap="jump(unanswered.length ? order.indexOf(unanswered[0]!) : step)">{{ unanswered.length ? '去答第一道未答题' : '返回修改' }}</button>
          <button class="btn primary preference-show-result" :disabled="!result" @tap="showResult">查看结果</button>
        </view>
      </template>

      <template v-else-if="result">
        <PersonalityResult :value="result" />
        <view class="actions">
          <button class="btn primary preference-save" :disabled="pending" @tap="save">{{ pending ? '正在保存…' : attempt.readingId ? '打开已保存记录' : '保存测验结果' }}</button>
          <button v-if="!attempt.readingId" class="btn" :disabled="pending" @tap="review">返回核对</button>
          <button class="btn preference-restart" :disabled="pending" @tap="restart">重新测验</button>
        </view>
      </template>
    </view>
  </view>
</template>

<style scoped>
.preference-page { padding-bottom: 30px; }
.preference-card { width: 100%; max-width: 750px; margin: 0 auto; background: linear-gradient(135deg, #39284b, #21172b); }
.preference-top { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.preference-history { margin-left: auto; }
.preference-example-result { border-top: 1px solid #c49c6344; padding-top: 16px; }
.preference-progress { background: #ffffff17; height: 6px; overflow: hidden; border-radius: 20px; }
.preference-progress view { height: 100%; background: #e9bd85; }
.preference-option, .type-cell { color: inherit; background: #ffffff08; border: 1px solid #957d9f91; border-radius: 10px; margin: 0; min-height: 48px; line-height: 1.45; font-size: 15px; }
.preference-option { display: flex; text-align: left; align-items: center; gap: 10px; padding: 12px; width: 100%; }
.preference-option::after, .type-cell::after { border: 0; }
.preference-option text, .type-cell text { pointer-events: none; }
.preference-option.selected { color: #f1d6a8; border-color: #d4a86f; background: #bd90562b; }
.choice-marker { flex-shrink: 0; color: #e3bb8b; }
.type-index { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
.type-cell { display: grid; justify-content: center; align-content: center; gap: 2px; padding: 6px; }
.type-cell.unanswered { color: #efc68d; border-style: dashed; }
.preference-question-footer { gap: 8px; }
.preference-nav .preference-next { margin-left: auto; }
.preference-nav .btn[disabled] { color: #c4b0ca; background: #ffffff09; opacity: .75; }
@media (max-width: 767px) {
  .preference-question-footer { position: sticky; bottom: var(--shell-bottom-inset, 0px); z-index: 1; padding: 8px 0; background: #30223d; }
}
@media (max-width: 500px) { .type-index { grid-template-columns: repeat(3, minmax(0, 1fr)); } .preference-nav .preference-next { margin-left: 0; } }
</style>
