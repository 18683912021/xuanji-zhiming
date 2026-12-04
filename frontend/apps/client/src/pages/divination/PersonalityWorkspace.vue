<script setup lang="ts">
import ResultQuestion from '../../features/ai/ResultQuestion.vue'
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import NavLink from '../../components/NavLink.vue'
import PersonalityResult from '../../features/divination/PersonalityResult.vue'
import PersonalityTypeDetail from '../../features/divination/PersonalityTypeDetail.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import { account, refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import { fetchPersonalityCatalog, personalityCatalog, personalityDraft, previewPersonality, type Choice } from '../../features/divination/personality'
import { createReading, loadReadingSummaries, performReading, readings } from '../../features/divination/records'
import { ApiError, apiMessage, identity, live, requestId, requireVisitor, restoreIdentity } from '../../shared/api'
import { confirmAction, destination, go, type Query } from '../../shared/navigation'
import { localStore } from '../../shared/storage'

const props = defineProps<{ query: Query }>()
const requestedType = props.query.type?.trim().toUpperCase() || ''
const initialType = /^[EI][SN][TF][JP]$/.test(requestedType) && personalityCatalog.types[requestedType] ? requestedType : ''
const atlas = props.query.mode === 'atlas' || Boolean(initialType)
const intro = ref(true)
const lastRemote = ref('')
const lastId = computed(() => attempt.value?.readingId || lastRemote.value || readings.state.value.find(item => item.kind === 'mbti')?.id)
const member = computed(() => live ? Boolean(identity.value && !identity.value.is_guest) : Boolean(account.state.value))
const selectedProfile = computed(() => savedProfiles.value.find(item => item.id === attempt.value?.profileId))
const showExample = ref(false)
const inspected = ref(initialType)
const axisFilter = ref<Record<string, string>>({})
const visibleTypes = computed(() => Object.entries(personalityCatalog.types).filter(([code]) =>
  personalityCatalog.axes.every((axis, index) => !axisFilter.value[axis.id] || axisFilter.value[axis.id] === code[index])))
const bank = shallowRef(personalityCatalog)
const latestBank = shallowRef(personalityCatalog)
const ready = ref(!live || atlas)
const pending = ref(false)
const error = ref('')
const attempt = personalityDraft.state
const oldDeviceDraft = localStore<{ answers: (number | null)[]; current: number; finished: boolean }>('mbti', { answers: [], current: 0, finished: false })
const rows = computed(() => new Map(bank.value.questions.map(item => [item.id, item])))
const order = computed(() => attempt.value?.order || bank.value.questions.map(item => item.id))
const step = computed(() => attempt.value?.step || 0)
const current = computed(() => rows.value.get(order.value[step.value] || ''))
const available = computed(() => attempt.value?.version === bank.value.version && !!current.value
  && order.value.length === rows.value.size && new Set(order.value).size === rows.value.size
  && order.value.every(id => rows.value.has(id)))
const selected = computed(() => current.value && attempt.value?.answers[current.value.id])
const unanswered = computed(() => order.value.filter(id => ![0, 1].includes(attempt.value?.answers[id] ?? -1)))
const resumeIndex = computed(() => unanswered.value.length ? order.value.indexOf(unanswered.value[0]!) : step.value)
const resumeLabel = computed(() => {
  if (attempt.value?.phase === 'result') return '查看本次结果'
  return unanswered.value.length ? '继续第 ' + (resumeIndex.value + 1) + ' 题' : '核对本次答卷'
})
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
const origin = { from: props.query.from, topic: props.query.topic }
const resultTarget = (id: string) => destination('account', 'result', { id, from: 'mbti', origin: origin.from, topic: origin.topic })
let loadNumber = 0
let active = true
onBeforeUnmount(() => { active = false; loadNumber++ })

function write(next: NonNullable<typeof attempt.value>) {
  return personalityDraft.write({ ...next, updatedAt: new Date().toISOString() })
}
function start(catalog = latestBank.value) {
  if (pending.value) return
  showExample.value = false
  bank.value = catalog
  error.value = ''
  if (write({
    version: bank.value.version, order: bank.value.questions.map(item => item.id), answers: {},
    key: requestId(), phase: 'questions', step: 0, updatedAt: '',
  })) intro.value = false
}
function resume() {
  const draft = attempt.value
  if (!draft || !available.value) return
  intro.value = false
  if (draft.phase === 'result' && result.value) return
  if (unanswered.value.length) jump(resumeIndex.value)
  else review()
}
function pickProfile(id: string) {
  const draft = attempt.value
  if (draft && !draft.readingId && draft.profileId !== (id || undefined))
    write({ ...draft, profileId: id || undefined, key: requestId() })
}
function addProfile() {
  void openChartProfileEditor(destination('divination', 'mbti', { ...origin, id: attempt.value?.profileId }),
    'first', id => { pickProfile(id); void refreshBirthProfiles().catch(cause => { error.value = apiMessage(cause) }) })
}
async function loadHistory() {
  const owner = identity.value?.id
  lastRemote.value = ''
  if (!live || !owner) return
  try {
    const page = await loadReadingSummaries({ kind: 'mbti', limit: 1 })
    if (active && identity.value?.id === owner) lastRemote.value = page.items[0]?.id || ''
  } catch { /* Local history and the full history page remain available. */ }
}
function restart() {
  if (attempt.value && !attempt.value.readingId && !pending.value) {
    confirmAction('重新测验', '开始一份空白答卷。之前已保存的结果可在历史查看。', () => start())
  } else start()
}
function restoreDevice() {
  const old = oldDeviceDraft.state.value
  start(personalityCatalog)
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
  bank.value = latestBank.value
  if (!live) return
  let latest
  try {
    latest = await fetchPersonalityCatalog()
    if (stamp !== loadNumber) return
    latestBank.value = latest
    bank.value = latest
  } catch (cause) { if (stamp === loadNumber) error.value = apiMessage(cause) }
  if (stamp !== loadNumber || !version || version === bank.value.version) return
  if (!latest && version === personalityCatalog.version) { bank.value = personalityCatalog; return }
  try {
    const previous = await fetchPersonalityCatalog(version)
    if (stamp === loadNumber) bank.value = previous
  } catch (cause) { if (stamp === loadNumber) error.value = apiMessage(cause) }
}
onMounted(async () => {
  if (atlas) return
  await restoreIdentity()
  if (!active) return
  await loadBank()
  if (!active) return
  if (props.query.restart === '1') {
    start()
    await go(destination('divination', 'mbti', { ...origin, resume: '1' }), 'replace')
  } else if (props.query.start === '1' && (!attempt.value || attempt.value.readingId)) start()
  else if (props.query.resume === '1' || props.query.start === '1') {
    if (props.query.id && member.value) pickProfile(props.query.id)
    resume()
  }
  if (member.value) void refreshBirthProfiles().catch(cause => { error.value = apiMessage(cause) })
  void loadHistory()
  ready.value = true
})
watch(() => identity.value?.id, (owner, previous) => {
  if (!ready.value || atlas || owner === previous) return
  void loadHistory()
  if (previous) { intro.value = true; void loadBank() }
})

async function save(visit = true) {
  const draft = attempt.value
  const preview = result.value
  if (!draft || !preview || pending.value) return
  if (draft.readingId) {
    if (visit) void go(resultTarget(draft.readingId))
    return draft.readingId
  }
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
        version: draft.version, order: draft.order, answers: draft.answers, profile_id: draft.profileId,
      }, draft.key, undefined, undefined, visitor.id)
    } else {
      record = createReading({
        kind: 'mbti', title: '四维性格测验', summary: '本次偏好 · ' + preview.pattern,
        personality: { ...preview, profileName: selectedProfile.value?.name, profileRelation: selectedProfile.value?.relation }, topic: '', sections: [], source: destination('divination', 'mbti'),
      }, true, draft.version)
    }
    if (!record || (live && submittedOwner !== identity.value?.id)) return
    lastRemote.value = record.id
    write({ ...draft, readingId: record.id })
    if (active && visit) void go(resultTarget(record.id))
    return record.id
  } catch (cause) {
    if (!visit) throw cause
    error.value = apiMessage(cause)
  }
  finally { pending.value = false }
}
</script>

<template>
  <view class="content-width preference-page">
    <template v-if="atlas">
      <view class="panel reading-panel stack preference-card">
        <view class="preference-top">
          <text class="panel-head">16 型图鉴</text>
          <NavLink class="link" :to="destination('divination','mbti')">四维测验</NavLink>
        </view>
        <view class="stack atlas-filters">
          <view v-for="axis in personalityCatalog.axes" :key="axis.id" class="atlas-axis-filter">
            <text class="field-label">{{ axis.name }}</text>
            <view class="chips" :aria-label="'筛选' + axis.name">
              <button v-for="option in [{ value: '', label: '不限' }, { value: axis.left, label: axis.left_label }, { value: axis.right, label: axis.right_label }]"
                :key="option.value" class="chip" :class="{ selected: (axisFilter[axis.id] || '') === option.value }"
                :aria-pressed="(axisFilter[axis.id] || '') === option.value" role="button" tabindex="0"
                @tap="axisFilter[axis.id] = option.value" @keydown.enter.prevent="axisFilter[axis.id] = option.value">{{ option.label }}</button>
            </view>
          </view>
        </view>
        <text class="muted small" role="status">{{ visibleTypes.length }} 种类型</text>
        <view class="type-index">
          <button v-for="[code, guide] in visibleTypes" :key="code" class="type-cell" role="button" tabindex="0"
            @tap="inspected = code" @keydown.enter.prevent="inspected = code" @keydown.space.prevent="inspected = code">
            <text class="gold">{{ code }}</text><text class="content-title">{{ guide.title }}</text>
          </button>
        </view>
      </view>
      <PersonalityTypeDetail v-if="inspected" :code="inspected" @close="inspected = ''" />
    </template>
    <view v-else class="panel reading-panel stack preference-card">
      <view class="preference-top">
        <NavLink class="link preference-history" :to="history">测验历史</NavLink>
      </view>
      <text v-if="error" class="notice error" role="alert">{{ error }}</text>
      <text v-if="!ready" class="muted" role="status">正在读取答题进度…</text>
      <template v-else-if="!attempt || (intro && (available || attempt.readingId))">
        <text class="panel-head">{{ latestBank.questions.length }} 道情境题 · 约 2–4 分钟</text>
        <text>从精力、信息、判断和行动四方面观察日常偏好。选出更符合平时做法的一项，可随时回来继续。</text>
        <text v-if="attempt && !attempt.readingId" class="gold small">本机已答 {{ order.length - unanswered.length }} / {{ order.length }} 题</text>
        <view class="actions">
          <button v-if="attempt && !attempt.readingId" class="btn primary preference-resume" @tap="resume">{{ resumeLabel }}</button>
          <button v-else class="btn primary preference-start" role="button" tabindex="0" @tap="start()" @keydown.enter.prevent="start()">{{ attempt?.readingId ? '重新测验' : '开始测验' }}</button>
          <NavLink v-if="lastId" class="btn preference-last" :to="resultTarget(lastId)">看上次结果</NavLink>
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
        <view class="actions">
          <NavLink v-if="attempt.readingId" class="btn primary" :to="resultTarget(attempt.readingId)">打开已保存记录</NavLink>
          <button class="btn" @tap="loadBank">重试</button><button class="btn" @tap="restart">开始新版测验</button>
        </view>
      </template>

      <template v-else-if="attempt?.phase === 'questions' && current">
        <text class="muted small preference-position">第 {{ step + 1 }} / {{ order.length }} 题</text>
        <text class="panel-head preference-question">{{ current.prompt }}</text>
        <view class="stack">
          <button v-for="(option, index) in current.options" :key="current.id + index" class="preference-option"
            :class="{ selected: selected === index }" role="button" tabindex="0" :aria-pressed="selected === index"
            @tap="choose(index as Choice)" @keydown.enter.prevent="choose(index as Choice)" @keydown.space.prevent="choose(index as Choice)">
            <text class="choice-marker">{{ selected === index ? '✓' : '○' }}</text><text>{{ option }}</text>
          </button>
        </view>
        <view class="stack preference-question-footer">
          <view class="preference-top muted small"><text>已答 {{ order.length - unanswered.length }} / {{ order.length }} 题</text><button class="link" @tap="review">核对进度</button></view>
          <view class="preference-progress" :aria-valuenow="order.length - unanswered.length" :aria-valuemax="order.length" role="progressbar" aria-label="答题进度">
            <view class="preference-meter" :style="{ width: (order.length - unanswered.length) / order.length * 100 + '%' }" />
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
          <button class="btn primary preference-show-result" role="button" :disabled="!result" :aria-disabled="!result" @tap="showResult">查看结果</button>
        </view>
      </template>

      <template v-else-if="result">
        <PersonalityResult :value="result" />
        <BirthProfilePicker v-if="member && !attempt.readingId" label="作答档案（选填）" clearable allow-add compact
          :show-manage="false" :items="savedProfiles" :model-value="attempt.profileId || ''" :disabled="pending"
          @update:model-value="pickProfile" @add="addProfile" />
        <view class="actions">
          <ResultQuestion v-if="live" :key="attempt.key" :prepare="() => save(false)" role-id="report" scope="本次答卷与四维偏好" />
          <button class="btn preference-save" :disabled="pending" @tap="save()">{{ pending ? '正在保存…' : attempt.readingId ? '打开已保存记录' : '保存测验结果' }}</button>
          <button v-if="!attempt.readingId" class="btn" :disabled="pending" @tap="review">返回核对</button>
          <button class="btn preference-restart" :disabled="pending" @tap="restart">重新测验</button>
        </view>
      </template>
    </view>
  </view>
</template>

<style scoped>
.preference-page { padding-bottom: 30px; }
.preference-card { width: 100%; max-width: 750px; margin: 0 auto; }
.preference-top { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.preference-history { margin-left: auto; }
.preference-example-result { border-top: 1px solid #c49c6344; padding-top: 16px; }
.preference-progress { background: #ffffff17; height: 6px; overflow: hidden; border-radius: 20px; }
.preference-meter { height: 100%; background: #e9bd85; }
.preference-option, .type-cell { color: inherit; background: #ffffff08; border: 1px solid #957d9f91; border-radius: 10px; margin: 0; min-height: 48px; line-height: 1.45; font-size: 15px; }
.preference-option { display:flex; text-align:left; align-items:flex-start; gap:10px; padding:12px; width:100%; white-space:normal; overflow-wrap:anywhere; }
.preference-option::after, .type-cell::after { border: 0; }
/* #ifdef H5 */
.preference-option text, .type-cell text { pointer-events: none; }
/* #endif */
.preference-option.selected { color: #f1d6a8; border-color: #d4a86f; background: #bd90562b; }
.choice-marker { flex-shrink: 0; color: #e3bb8b; }
.type-index { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
.type-cell { display: grid; justify-content: center; align-content: center; gap: 2px; padding: 6px; }
.type-cell.unanswered { color: #efc68d; border-style: dashed; }
.atlas-filters { gap: 8px; }
.atlas-axis-filter { display: grid; grid-template-columns: minmax(75px, .55fr) 1fr; align-items: center; gap: 4px 10px; }
.atlas-axis-filter .field-label { margin: 0; }
.atlas-axis-filter .chip { min-height: var(--control-height); margin: 0; padding-inline: 7px; }
.preference-question-footer { gap: 8px; }
.preference-nav .preference-next { margin-left: auto; }
.preference-nav .btn[disabled] { color: #c4b0ca; background: #ffffff09; opacity: .75; }
@media (max-width: 767px) {
  .atlas-axis-filter { grid-template-columns: 1fr; }
  .preference-question-footer { position: sticky; bottom: var(--shell-bottom-inset, 0px); z-index: 1; padding: 8px 0; background: #30223d; }
}
@media (max-width: 500px) { .type-index { grid-template-columns: repeat(3, minmax(0, 1fr)); } .preference-nav .preference-next { margin-left: 0; } }
</style>
