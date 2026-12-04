<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import CastReading from '../../features/divination/CastReading.vue'
import NavLink from '../../components/NavLink.vue'
import BookPage from '../../features/divination/BookPage.vue'
import DiceBoard from '../../features/divination/DiceBoard.vue'
import { divinationDrafts } from '../../features/divination/draft'
import { bookCatalog, diceCatalog, diceSections } from '../../features/divination/lightDraw'
import { createReading, readings, type Reading } from '../../features/divination/records'
import { lightToolHistory } from '../../features/divination/resultSummary'
import { prepareAttempt, readingAttempts, setAttempt, submitAttempt } from '../../features/divination/readingAttempts'
import { isFavorited, toggleFavorite } from '../../features/account/favorites'
import { accountStore, apiMessage, identity, live, requireVisitor, restoreIdentity } from '../../shared/api'
import { confirmAction, destination, go, type Query } from '../../shared/navigation'
import { useTimedMotion } from '../../shared/motionInterruption'
import { usePageAnchor } from '../../shared/listViewport'

const props = defineProps<{ kind: 'dice' | 'book'; placeholder?: string; query: Query }>()
const isDice = props.kind === 'dice'
const liveAttempt = computed(() => live ? readingAttempts.state.value[props.kind] : undefined)
const localDraws = accountStore<Partial<Record<'dice' | 'book', string>>>('local-draws', {})
const question = ref('')
const questionOpen = ref(false)
const record = ref<Reading>()
const ready = ref(false)
const pending = ref(false)
const motion = useTimedMotion(isDice ? 830 : 760)
const moving = motion.playing
const previousPage = ref('')
const scrollToAnchor = usePageAnchor()
const error = ref('')
const target = computed(() => destination('account', 'result', { id: record.value?.id }))
const resultTarget = computed(() => destination('account', 'result', {
  id: record.value?.id, from: 'light-tool', tool: props.kind, origin: props.query.from, topic: props.query.topic, mode: props.query.mode,
}))
const history = computed(() => lightToolHistory(props.kind, props.query))
const dicePrompts = ['我可以先试哪一步？', '我想怎样表达这件事？', '什么值得多花一点时间？']
const favorite = computed(() => isFavorited(target.value))
const lastBook = computed(() => record.value || readings.state.value.find(item => item.kind === 'book'))
let alive = true
let epoch = 0
let acceptingNewDrawAt = 0
onUnmounted(() => { alive = false })

function reveal() {
  motion.settle()
  if (uni.getWindowInfo().windowWidth < 768) void nextTick(() => {
    if (alive && record.value) scrollToAnchor('#draw-result-anchor')
  })
}

function storedQuestion(value: string) {
  divinationDrafts.write({ ...divinationDrafts.state.value, [props.kind]: {
    question: value, lines: [], method: '', theme: '', dream: '', mood: '', updatedAt: new Date().toISOString(),
  } })
}

function hydrate() {
  epoch++
  ready.value = false
  pending.value = false
  motion.settle()
  previousPage.value = ''
  questionOpen.value = false
  question.value = divinationDrafts.state.value[props.kind]?.question || ''
  record.value = live ? undefined : readings.state.value.find(item => item.id === localDraws.state.value[props.kind])
  error.value = ''
  ready.value = true
  if (liveAttempt.value?.readingId) void draw('restore')
}

onMounted(async () => {
  if (live) await restoreIdentity()
  if (alive) hydrate()
})
watch(() => identity.value?.id, (_, previous) => { if (ready.value && previous) hydrate() }, { flush: 'sync' })
watch(question, value => { if (ready.value) storedQuestion(value) }, { flush: 'sync' })

function sample<T>(options: readonly T[]) {
  return options[Math.floor(Math.random() * options.length)]!
}

function mockResult(query: string, previous?: Reading) {
  if (isDice) {
    const planet = Math.floor(Math.random() * diceCatalog.planets.length)
    const sign = sample(diceCatalog.signs)
    const house = sample(diceCatalog.houses)
    const faces = [diceCatalog.planets[planet]!, sign, house]
    const dice = { planet, sign: sign.id, house: Number(house.id) - 1, faces, mappingVersion: diceCatalog.version }
    return createReading({ kind: 'dice', title: '星座骰子', topic: query,
      summary: faces.map(face => face.label).join(' · '), dice, sections: diceSections(dice),
      source: destination('divination', 'dice') }, false, diceCatalog.version)
  }
  const page = sample(bookCatalog.entries.filter(entry => entry.id !== previous?.book?.entryId && entry.text !== previous?.summary))
  return createReading({ kind: 'book', title: '答案之书', topic: query, summary: page.text,
    book: { entryId: page.id, contentVersion: bookCatalog.version },
    sections: [{ title: '留给自己', content: '这句话让你最先想到哪件眼下可以尝试的事？' }],
    source: destination('divination', 'book') }, false, bookCatalog.version)
}

async function draw(mode: 'new' | 'retry' | 'restore' = 'new') {
  if (!ready.value || pending.value || moving.value) return
  if (mode === 'new') {
    if ((liveAttempt.value && !record.value) || Date.now() < acceptingNewDrawAt) return
    acceptingNewDrawAt = Date.now() + 500
  }
  const run = epoch
  const motionRevision = motion.revision()
  const previous = isDice ? undefined : lastBook.value
  const savedQuestion = question.value
  const owner = identity.value?.id
  const prior = liveAttempt.value
  pending.value = true
  error.value = ''
  try {
    let item: Reading | undefined
    if (live) {
      const user = await requireVisitor()
      if (!owner && user.is_guest && identity.value?.id === user.id) storedQuestion(savedQuestion)
      if (!alive || run !== epoch || (owner && owner !== user.id) || (!owner && !user.is_guest)) return
      const payload = isDice ? { question: savedQuestion.trim() } : {
        question: savedQuestion.trim(), previous_entry_id: previous?.book?.entryId, previous_answer: previous?.summary,
      }
      const attempt = mode === 'new' ? prepareAttempt(props.kind, payload) : prior
      if (!attempt) return
      item = await submitAttempt(props.kind, attempt, user.id)
      if (!alive || run !== epoch || identity.value?.id !== user.id) return
    } else {
      item = mockResult(savedQuestion.trim(), previous)
      if (item) localDraws.write({ ...localDraws.state.value, [props.kind]: item.id })
    }
    if (!item) return
    if (!isDice) {
      const payload = prior?.payload
      const saved = payload && 'previous_answer' in payload ? payload.previous_answer : undefined
      previousPage.value = mode === 'new' ? previous?.summary || '' : typeof saved === 'string' ? saved : ''
    }
    record.value = item
    if (mode !== 'restore' && !motion.play(reveal, motionRevision) && motionRevision === motion.revision()) {
      reveal()
    }
  } catch (cause) {
    if (alive && run === epoch) error.value = apiMessage(cause)
  } finally {
    if (run === epoch) pending.value = false
  }
}

function discardAttempt() {
  confirmAction('开始新体验？', '这次请求可能已完成，已生成的内容仍可回看。', () => {
    if (!pending.value && setAttempt(props.kind, undefined)) {
      error.value = ''
      record.value = undefined
    }
  })
}

async function favoritePage() {
  if (!record.value) return
  try { await toggleFavorite({ id: record.value.id, title: '答案之书 · ' + record.value.summary, to: target.value }) }
  catch (cause) { error.value = apiMessage(cause) }
}
</script>

<template>
  <view class="content-width stack draw-workspace">
    <text v-if="error" role="alert" class="notice error">{{ error }}</text>
    <view v-if="!ready" class="panel" role="status">正在读取体验进度…</view>
    <view v-else class="draw-layout" :class="{ 'has-draw-result': record && !moving }">
      <view class="panel stack draw-input">
        <view v-if="pending" class="muted" role="status">{{ isDice ? '正在确定三个骰面…' : '正在抽取这一页…' }}</view>
        <button v-else-if="moving" class="btn primary" @tap="reveal">跳过动画</button>
        <template v-else-if="liveAttempt?.readingId && !record">
          <button class="btn primary" @tap="draw('restore')">重读本次结果</button>
        </template>
        <template v-else-if="liveAttempt && !liveAttempt.readingId">
          <text class="muted">重试会读取这一轮的原结果。</text>
          <button class="btn primary" @tap="draw('retry')">{{ isDice ? '重试本次投掷' : '重试本次翻页' }}</button>
          <button class="btn" @tap="discardAttempt">{{ isDice ? '另起一轮' : '重新开始' }}</button>
        </template>
        <template v-else>
          <button class="btn primary" role="button" tabindex="0" @tap="draw()" @keydown.enter.prevent="draw()" @keydown.space.prevent="draw()">
            {{ isDice ? record ? '再掷一次' : '掷星骰' : record ? '再翻一页' : '翻开一页' }}
          </button>
          <button v-if="record" class="btn" @tap="motion.play()">{{ isDice ? '回放本次投掷' : '回放本次翻页' }}</button>
        </template>
        <button hover-class="brand-text-press" class="link" :aria-expanded="questionOpen" @tap="questionOpen = !questionOpen">
          {{ questionOpen ? '收起问题' : '写下问题（可选）' }}
        </button>
        <view v-if="questionOpen || (liveAttempt && !liveAttempt.readingId && question)">
          <text class="field-label">想问的事</text>
          <textarea v-model="question" class="field area" aria-label="想问的事" maxlength="160"
            :placeholder="placeholder || '也可以先在心中默念'" :disabled="pending || moving || Boolean(liveAttempt && !liveAttempt.readingId)" />
          <view v-if="isDice && !pending && !moving && !question && !liveAttempt" class="chips">
            <button v-for="prompt in dicePrompts" :key="prompt" class="chip" @tap="question = prompt">{{ prompt }}</button>
          </view>
        </view>
        <NavLink class="link draw-history" :to="history">{{ isDice ? '星骰历史' : '答案之书历史' }}</NavLink>
      </view>
      <view class="draw-result" aria-live="polite">
        <view id="draw-result-anchor" class="page-scroll-anchor" aria-hidden="true" />
        <CastReading v-if="record && !moving" :key="record.id" :reading="record">
          <button class="btn primary" @tap="go(resultTarget)">查看本次记录</button>
          <template v-if="!isDice">
            <button class="btn" @tap="favoritePage">{{ favorite ? '取消收藏' : '收藏这一页' }}</button>
            <NavLink class="link" :to="destination('account', 'share-preview', { id: record.id })">分享这一句</NavLink>
          </template>
        </CastReading>
        <view v-else class="panel stack draw-stage">
          <DiceBoard v-if="isDice" :result="record?.dice" :moving="moving" />
          <BookPage v-else :text="record?.summary" :previous-text="previousPage" :turning="moving" :entry-id="record?.book?.entryId" :version="record?.book?.contentVersion || record?.version" />
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.draw-layout { display: grid; grid-template-columns: minmax(0, .92fr) minmax(0, 1.08fr); gap: 16px; align-items: start; }
.draw-result { position: relative; min-width: 0; }
.draw-stage { border-color: #d5ae6d60; background: repeating-linear-gradient(104deg, #271b35 0 2px, #291c37 2px 4px); }
.draw-input > .btn { justify-self:start; max-width:100%; }
@media (max-width: 767px) {
  .draw-layout { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .draw-input, .draw-stage { padding: 12px; }
  .has-draw-result .draw-result { grid-row: 1; }
  .draw-input .field.area { min-height: 69px; height: 69px; }
}
</style>
