<script setup lang="ts">
import QuestionSituation from '../../features/divination/QuestionSituation.vue'
import { usedSituation } from '../../features/divination/situation'
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import NavLink from '../../components/NavLink.vue'
import QuestionInput from '../../components/QuestionInput.vue'
import { concernQuestion } from '../../features/catalog/concerns'
import CastReading from '../../features/divination/CastReading.vue'
import CoinToss from '../../features/divination/CoinToss.vue'
import LiuyaoBoard from '../../features/divination/LiuyaoBoard.vue'
import SelectField from '../../components/SelectField.vue'
import { BEIJING_TIME_ZONE } from '../../features/account/birth'
import { freshLiuyaoDraft, liuyaoCast, readLiuyaoDraft, type LiuyaoDraft } from '../../features/divination/draft'
import { basicLiuyao, castCoins, castMethodLabel, liuyaoTopics, yaoLabels, yaoNames, type CastMethod, type RecordedMethod, type Yao } from '../../features/divination/liuyao'
import { prepareAttempt, readingAttempts, setAttempt, submitAttempt } from '../../features/divination/readingAttempts'
import { createReading, fetchReading, readings, type Reading } from '../../features/divination/records'
import { apiMessage, identity, live, requireVisitor, restoreIdentity } from '../../shared/api'
import { confirmAction, destination } from '../../shared/navigation'
import { useTimedMotion } from '../../shared/motionInterruption'
import { usePageAnchor } from '../../shared/listViewport'

const props = defineProps<{ placeholder?: string; restart?: boolean; origin?: string; topic?: string; reportContext?: Record<string, string | undefined> }>()
const draft = ref(readLiuyaoDraft())
const ready = ref(!live)
const pending = ref(false)
const result = ref<Reading>()
const error = ref('')
const editing = ref<number>()
const { playing: tossing, play, settle: stopAnimation } = useTimedMotion(755)
const replaying = ref(false)
const scrollToAnchor = usePageAnchor()
const showSettings = ref(false)
const defaultTimezone = BEIJING_TIME_ZONE
const castContext = computed(() => ({ from: 'cast-tool', tool: 'liuyao', origin: props.origin, topic: props.topic }))
const historyTarget = computed(() => destination('account', 'records', { ...castContext.value, kind: 'liuyao' }))
const dayBoundaries = [{ value: 'midnight', label: '当地 00:00' }, { value: 'late_zi', label: '当地 23:00' }]
const attempt = computed(() => live ? readingAttempts.state.value.liuyao : undefined)
const resultId = computed(() => attempt.value?.readingId || draft.value.resultId)
const lines = computed(() => draft.value.rounds.map(round => round.value))
const newestInFlight = computed(() => tossing.value && !replaying.value)
const visibleLines = computed(() => newestInFlight.value ? lines.value.slice(0, -1) : lines.value)
const coins = computed(() => {
  const rounds = draft.value.rounds.map(round => round.coins ?? null)
  return rounds.some(Boolean) ? rounds : undefined
})
const recordedMethod = computed<RecordedMethod>(() => !coins.value ? 'manual' :
  coins.value.every(Boolean) ? 'coins' : 'mixed')
const previous = computed(() => draft.value.rounds.at(-1))
const currentIndex = computed(() => editing.value ?? visibleLines.value.length)
const question = computed({
  get: () => draft.value.question,
  set: (question: string) => persist({ ...draft.value, question }),
})
const values = [7, 8, 9, 6] as const
let mounted = true
let nextTap = 0

function persist(value: LiuyaoDraft) {
  const next = { ...value, updatedAt: new Date().toISOString() }
  if (!liuyaoCast.write(next)) return false
  draft.value = next
  return true
}

function hydrate() {
  stopAnimation()
  result.value = undefined
  draft.value = readLiuyaoDraft()
  if (props.origin === 'concern' && !attempt.value && !draft.value.rounds.length && !draft.value.resultId) {
    draft.value = { ...draft.value, question: concernQuestion(props.topic) ?? draft.value.question }
  }
  editing.value = undefined
  error.value = ''
  nextTap = 0
}

onMounted(async () => {
  if (live) await restoreIdentity()
  if (!mounted) return
  if (props.restart && (!live || setAttempt('liuyao', undefined))) persist(freshLiuyaoDraft())
  hydrate()
  ready.value = true
  if (resultId.value) void finish()
})
watch(() => identity.value?.id, (_, previousOwner) => {
  if (ready.value && (previousOwner || !pending.value)) hydrate()
}, { flush: 'sync' })
onUnmounted(() => { mounted = false })

function chooseMethod(method: CastMethod) {
  if (method !== draft.value.method && !tossing.value && !draft.value.reviewing) {
    if (persist({ ...draft.value, method })) editing.value = undefined
  }
}

function canRecord() {
  return ready.value && !tossing.value && !draft.value.reviewing && !pending.value && !attempt.value &&
    Date.now() >= nextTap && currentIndex.value < yaoNames.length
}

function quickCast() {
  if (!canRecord() || draft.value.method !== 'coins') return
  const rounds = [...draft.value.rounds]
  while (rounds.length < yaoNames.length) rounds.push(castCoins())
  if (persist({ ...draft.value, rounds, started: draft.value.started || new Date().toISOString(), reviewing: true })) {
    editing.value = undefined
    replaying.value = false
  }
}

function recordRound(value?: Yao) {
  if (!canRecord()) return
  const round = value === undefined ? castCoins() : { value }
  const rounds = [...draft.value.rounds]
  const previousRound = rounds[currentIndex.value]
  rounds[currentIndex.value] = previousRound?.value === round.value ? previousRound : round
  if (!persist({ ...draft.value, rounds, started: draft.value.started || new Date().toISOString() })) return
  editing.value = undefined
  nextTap = Date.now() + 250
  replaying.value = false
  if (value === undefined) play()
}

function replayRound() {
  if (!previous.value?.coins || tossing.value) return
  replaying.value = true
  play()
}

function undo() {
  if (tossing.value || !lines.value.length) return
  const rounds = draft.value.rounds.slice(0, -1)
  if (persist({ ...draft.value, rounds, started: rounds.length ? draft.value.started : undefined, reviewing: false })) editing.value = undefined
}

function revise(index: number) {
  if (draft.value.method !== 'manual' || draft.value.reviewing) return
  editing.value = index
}

async function showResult(record: Reading) {
  result.value = record
  if (uni.getWindowInfo().windowWidth < 768) {
    await nextTick()
    if (mounted && result.value?.id === record.id) scrollToAnchor('#cast-result-anchor')
  }
}

async function finish() {
  if (pending.value || (!attempt.value && !resultId.value && (!draft.value.reviewing || lines.value.length !== 6))) return
  pending.value = true
  error.value = ''
  const owner = identity.value?.id
  const cast = draft.value
  const values = lines.value
  const coinRounds = coins.value
  const method = recordedMethod.value
  try {
    if (resultId.value && !attempt.value) {
      const record = live ? await fetchReading(resultId.value)
        : readings.state.value.find(item => item.id === resultId.value)
      if (record && mounted && owner === identity.value?.id) await showResult(record)
      else if (mounted) error.value = '本次记录暂时无法读取。'
      return
    }
    if (live) {
      const member = await requireVisitor()
      if (!owner && member.is_guest && identity.value?.id === member.id && !liuyaoCast.write(cast)) return
      if (!mounted || (owner && owner !== member.id)) return
      if (!owner && !member.is_guest) { hydrate(); return }
      const submission = attempt.value || prepareAttempt('liuyao', {
        question: cast.question.trim(), situation: usedSituation(cast.situation), lines: values, method,
        coins: coinRounds, cast_at: cast.started, timezone: cast.timezone || defaultTimezone,
        day_boundary: cast.dayBoundary || 'midnight', topic: cast.focus || 'general',
      })
      const record = await submitAttempt('liuyao', submission, member.id)
      if (mounted && identity.value?.id === member.id) await showResult(record)
    } else {
      const result = basicLiuyao(values, method, coinRounds)
      const record = createReading({ kind: 'liuyao', castContext: { topic: cast.focus || 'general', at: cast.started, zone: cast.timezone || defaultTimezone }, situation: usedSituation(cast.situation), title: '六爻 · ' + result.hexagram, topic: cast.question.trim(),
        summary: result.hexagram + (result.changedHexagram ? ' → ' + result.changedHexagram : ' · 静卦'),
        lines: values, liuyao: result, sections: [], source: destination('divination', 'liuyao') }, false, 'liuyao-local-1')
      if (record) {
        persist({ ...cast, resultId: record.id })
        await showResult(record)
      }
    }
  } catch (cause) {
    if (mounted) error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}

function restart() {
  confirmAction('重起一卦？', '将清空当前草稿。已经生成的结果仍可从体验记录回看。', () => {
    if ((!live || setAttempt('liuyao', undefined)) && persist(freshLiuyaoDraft())) hydrate()
  })
}
</script>

<template>
  <view class="content-width stack liuyao-workspace">
    <text v-if="error" class="notice error" role="alert">{{ error }}</text>
    <view v-if="!ready" class="panel" role="status">正在读取起卦进度…</view>
    <view v-else-if="result" class="cast-layout cast-layout-result">
      <view class="panel stack cast-controls">
        <text class="panel-head">起卦资料</text>
        <text class="muted">{{ castMethodLabel(result.liuyao) }} · 初爻至上爻</text>
        <text v-if="result.topic" class="cast-desktop-question">原问题 · {{ result.topic }}</text>
        <button class="btn" @tap="restart">重起一卦</button>
      </view>
      <view class="cast-result"><view id="cast-result-anchor" class="page-scroll-anchor" aria-hidden="true" /><CastReading :key="result.id" :reading="result" question-at-side>
        <NavLink class="link" :to="destination('account', 'result', { ...reportContext, ...castContext, id: result.id })">查看本次记录</NavLink>
      </CastReading></view>
    </view>
    <view v-else-if="attempt || resultId" class="panel stack" aria-live="polite">
      <text class="panel-head">{{ pending ? '正在读取卦象…' : resultId ? '本次起卦已完成' : '本次结算待确认' }}</text>
      <text v-if="!resultId" class="muted">重试会沿用已确认的六爻和三钱明细。</text>
      <view class="actions">
        <button class="btn primary" :disabled="pending" @tap="finish">{{ resultId ? '查看本次卦象' : '重试本次结算' }}</button>
        <button class="btn" :disabled="pending" @tap="restart">重起一卦</button>
      </view>
    </view>
    <view v-else class="cast-layout">
      <view class="panel stack cast-controls">
        <view class="cast-progress" aria-live="polite">
          <text class="panel-head">{{ currentIndex < 6 ? (editing === undefined ? yaoNames[currentIndex] : '修改' + yaoNames[currentIndex]) : '六爻已录齐' }}</text>
          <text class="gold">{{ currentIndex < 6 ? '第 ' + (currentIndex + 1) + ' 爻 / 共六爻' : '已录 6 / 6 爻' }}</text>
        </view>
        <template v-if="!draft.reviewing">
          <view class="chips" aria-label="起卦方式">
            <button v-for="method in ['coins', 'manual'] as const" :key="method" class="chip"
              :class="{ selected: draft.method === method }" :aria-pressed="draft.method === method"
              :disabled="tossing" @tap="chooseMethod(method)">{{ method === 'coins' ? '三钱模拟' : '手动录入' }}</button>
          </view>
          <QuestionInput v-model="question" :disabled="tossing" :placeholder="placeholder || '可以写下当下想问的事'" />
          <text class="muted small">已录 {{ visibleLines.length }} / 6 爻 · 由初爻向上录入</text>
        </template>
        <template v-if="draft.reviewing">
          <text class="panel-head">核对本次六爻</text>
          <text class="muted">已录齐初爻至上爻。确认爻值后生成本卦和变卦。</text>
          <view class="actions">
            <button class="btn primary" :disabled="pending" @tap="finish">{{ pending ? '正在生成卦象…' : '确认并查看卦象' }}</button>
            <button class="btn" :disabled="pending" @tap="persist({ ...draft, reviewing: false })">返回修改</button>
          </view>
        </template>
        <template v-else>
          <template v-if="draft.method === 'coins'">
            <CoinToss :faces="previous?.coins" :moving="tossing" />
            <text v-if="previous?.coins && !tossing" class="round-result" aria-live="polite">
              {{ previous.coins?.join(' + ') }} = {{ previous.value }} · {{ yaoLabels[previous.value] }}
            </text>
            <view v-else class="round-result" role="status">{{ tossing ? '铜钱正在落定…' : '字面记 2，背面记 3，三枚相加得一爻。' }}</view>
            <button v-if="tossing" class="btn" @tap="stopAnimation">跳过动画</button>
            <button v-else-if="lines.length < 6" class="btn primary" role="button" tabindex="0"
              @tap="recordRound()" @keydown.enter.prevent="recordRound()" @keydown.space.prevent="recordRound()">投三枚铜钱</button>
            <view class="actions">
              <button v-if="lines.length < 6 && !tossing" class="btn" @tap="quickCast">{{ lines.length ? '快摇剩余 ' + (6 - lines.length) + ' 爻' : '快摇六爻' }}</button>
              <button v-if="previous?.coins && !tossing" class="btn" @tap="replayRound">回放本轮投钱</button>
            </view>
          </template>
          <view v-else-if="currentIndex < 6" class="yao-choices">
            <button v-for="value in values" :key="value" class="btn" role="button" tabindex="0" :aria-label="yaoLabels[value] + ' ' + value"
              @tap="recordRound(value)" @keydown.enter.prevent="recordRound(value)" @keydown.space.prevent="recordRound(value)">
              {{ yaoLabels[value] }} <text class="gold">{{ value }}</text>
            </button>
          </view>
          <view class="actions">
            <button v-if="lines.length === 6 && editing === undefined" class="btn primary" :disabled="tossing"
              @tap="persist({ ...draft, reviewing: true })">核对六爻</button>
            <button v-if="editing !== undefined" class="btn" @tap="editing = undefined">取消修改</button>
            <button v-else-if="lines.length" class="btn" :disabled="tossing" @tap="undo">撤销上一爻</button>
          </view>
        </template>
        <view v-if="!draft.reviewing" class="actions cast-options">
          <button class="btn" :aria-expanded="showSettings" @tap="showSettings = !showSettings">{{ showSettings ? '收起高级选项' : '高级选项' }}</button>
          <NavLink class="btn" :to="historyTarget">起卦历史</NavLink>
          <NavLink v-if="!identity || identity.is_guest" class="link" :to="destination('divination', 'liuyao', { example: '1', from: origin, topic })">看公开示例 · 家人之贲</NavLink>
        </view>
        <text v-if="draft.legacy" class="notice">早期草稿仅存爻值，已恢复为手录。</text>
        <view v-if="showSettings && !draft.reviewing" class="stack advanced-cast">
          <QuestionSituation :model-value="draft.situation" @update:model-value="persist({ ...draft, situation: $event })" />
          <template v-if="live">
            <SelectField label="用神观察类别" :model-value="draft.focus || 'general'" :options="[...liuyaoTopics]"
              @update:model-value="persist({ ...draft, focus: $event })" />
            <view class="cast-clock">

              <SelectField label="日界" :model-value="draft.dayBoundary || 'midnight'" :options="dayBoundaries"
                @update:model-value="persist({ ...draft, dayBoundary: $event === 'late_zi' ? 'late_zi' : 'midnight' })" />
            </view>
            <text class="muted small">排盘使用首次投钱或录爻的时刻。</text>
          </template>
        </view>
      </view>
      <view class="panel stack cast-board">
        <text class="panel-head">六爻记录</text>
        <LiuyaoBoard :lines="visibleLines" :coins="newestInFlight ? coins?.slice(0, -1) : coins" :editable="draft.method === 'manual' && !draft.reviewing"
          :editing="editing" @edit="revise" />
      </view>
    </view>
  </view>
</template>

<style scoped>
.cast-result { position: relative; min-width: 0; }
.cast-layout { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); gap: 16px; align-items: start; }
.cast-controls, .cast-board { border-color: #d6b66c52; background: linear-gradient(147deg, #2c1e39f0, #1a1225f5); }
.cast-progress { display: flex; justify-content: space-between; align-items: center; gap: 9px; }
.cast-options { gap: 8px 12px; }
.advanced-cast { border-top: 1px solid #b2926550; padding-top: 10px; }
.cast-clock { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.yao-choices { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.yao-choices .btn { gap: 7px; }
.round-result { min-height: 23px; text-align: center; color: #f4dcac; }
@media (max-width: 767px) {
  .cast-layout { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .cast-layout-result .cast-result { grid-row: 1; }
  .cast-controls, .cast-board { padding: 13px; gap: 10px; }
}
.cast-desktop-question { white-space: pre-wrap; overflow-wrap: anywhere; }
@media (max-width: 767px) { .cast-desktop-question { display: none; } }
</style>
