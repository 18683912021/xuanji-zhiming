<script setup lang="ts">
import ResultQuestion from '../../features/ai/ResultQuestion.vue'
import InterpretationPanel from '../../features/divination/InterpretationPanel.vue'
import { computed, getCurrentInstance, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
// #ifdef H5
import { defineComponent, h } from 'vue'
// #endif
import ActionDock from '../../components/ActionDock.vue'
import NavLink from '../../components/NavLink.vue'
import { recordHomeStage } from '../../features/catalog/contentOps'
import ResultCardFrame from '../../components/ResultCardFrame.vue'
import { ApiError, api, apiMessage, identity, live, requestId, requireVisitor, restoreIdentity } from '../../shared/api'
import { confirmAction, destination, go } from '../../shared/navigation'
import { useReducedMotion } from '../../shared/reducedMotion'
import { activateToday, todayActivation } from '../../features/calendar/todayClock'
import { concerns, findConcern } from '../../features/catalog/concerns'
import { comparisonDraft, defaultComparison, normalizeComparison, readComparison } from '../../features/divination/choiceComparison'
import TarotCardDialog from '../../features/divination/TarotCardDialog.vue'
import TarotReading from '../../features/divination/TarotReading.vue'
import TarotSpreadLibrary from '../../features/divination/TarotSpreadLibrary.vue'
import ModalLayer from '../../components/ModalLayer.vue'
import { createReading, fetchReading, readings, type Reading } from '../../features/divination/records'
import { dailyTarotText } from '../../features/divination/tarot'
import { useDailyTarot } from '../../features/divination/dailyTarot'
import { tarotDraft as draft } from '../../features/divination/draft'
import { prepareAttempt, readingAttempts, setAttempt, submitAttempt } from '../../features/divination/readingAttempts'
import { cards, choicePosition, deal, defaultChoices, positionNotes, spreads, tarotAction, tarotVersion, tarotFamilies, tarotFamily, tarotImage, type DrawnCard, type TarotChoices } from '../../features/divination/tarot'
import QuestionSituation from '../../features/divination/QuestionSituation.vue'
import { usedSituation, type Situation } from '../../features/divination/situation'
import { useMotionInterruption } from '../../shared/motionInterruption'
import TarotCardArt from '../../features/divination/TarotCardArt.vue'

const props = defineProps<{ view: string; title: string; spread?: string; id?: string; topic?: string; origin?: string; fromConcern?: boolean; orientationHint?: string; restart?: boolean; round?: string; reportContext?: Record<string, string | undefined> }>()
const settingsOpen = ref(false)
const spreadMenuOpen = ref(false)
const questionTopics = concerns
const chosenTopic = ref(props.topic || '')
const timelinePrompt = '这件事从过去到现在有了什么变化，下一步可以试什么？'
const exampleQuestion = computed(() => findConcern(chosenTopic.value)?.question ||
  (props.origin === 'tarot-topic' ? timelinePrompt : '眼下有什么值得我多留意一步？'))
const presetComparison = computed(() => props.fromConcern && props.topic === 'choices' && props.spread === 'choices'
  ? normalizeComparison(comparisonDraft.state.value) : undefined)
const presetChoices = computed<TarotChoices>(() => presetComparison.value ? [presetComparison.value.first, presetComparison.value.second] : ['', ''])
const tableContext = computed(() => ({
  from: props.view === 'daily' ? 'tarot-daily' : 'tarot-table',
  spread: props.spread, topic: props.topic, tableFrom: props.origin,
}))
const resultTarget = (id: string) => destination('account', 'result', { ...props.reportContext, ...tableContext.value, id })
const historyTarget = computed(() => destination('account', 'records', { ...tableContext.value, kind: props.view }))
const modes = [{id:'tarot',label:'问一个问题'}, {id:'daily',label:'今日一张'}, {id:'deck',label:'牌义图鉴'}]
function changeTopic(id: string) {
  if (settingsLocked.value) return
  chosenTopic.value = chosenTopic.value === id ? '' : id
  const target = spreads.find(s => s.id === findConcern(chosenTopic.value)?.tarotSpread)
  if (target) selectSpread(target)
}
function requestShuffle() {
  const reset = () => {
    if (live && !setAttempt('tarot', undefined)) return
    startDraw()
  }
  if (tarotAttempt.value && !tarotAttempt.value.readingId)
    confirmAction('重新洗牌？', '当前请求可能已完成，仍可在体验记录中回看。', reset)
  else if (picks.value.length && !tarotAttempt.value?.readingId)
    confirmAction('重新洗牌？', '已抽出的牌会放回牌组。', reset)
  else reset()
}
function dismissFlip() {
  if (revealComplete.value) closeReveal()
  else turnImmediately()
}
const instance = getCurrentInstance()
const { day: today, timezone: dailyTimezone, daily, record: dailyRecord, loading: checkingDaily, error: dailyError, reload: reloadDaily } = useDailyTarot(props.view === 'daily')
const dayChanged = ref(false)
const dailyCard = computed(() => daily.value?.cards?.[0])
const dailyParticipation = ref<{ day: string; timezone: string; accounts: number } | null>(null)
if (live && props.view === 'daily') {
  watch([today, dailyTimezone, todayActivation, () => daily.value?.id], ([day, timezone], _before, onCleanup) => {
    let active = true
    onCleanup(() => { active = false })
    if (dailyParticipation.value?.day !== day || dailyParticipation.value.timezone !== timezone)
      dailyParticipation.value = null
    void api<typeof dailyParticipation.value>('/readings/daily-tarot/participation?timezone=' + encodeURIComponent(timezone))
      .then(value => {
        if (active) dailyParticipation.value = value?.day === day && value.timezone === timezone ? value : null
      })
      .catch(() => { if (active) dailyParticipation.value = null })
  }, { immediate: true })
}
const reduceMotion = useReducedMotion()

const back = tarotImage()
const shuffleMs = 1380
const flipMs = 520
const fanSlots = cards.map((_, index) => {
  const offset = index / (cards.length - 1) - .5
  const angle = offset * 168
  const packet = index < cards.length / 2 ? -1 : 1
  return {
    index,
    angle,
    style: {
      '--arc-angle': angle + 'deg',
      '--stack-x': offset * 11 + 'px',
      '--stack-angle': offset * 8 + 'deg',
      '--packet-x': packet * 58 + 'px',
      '--packet-angle': packet * 17 + offset * 6 + 'deg',
      '--cross-x': packet * -16 + (index % 2 ? 3 : -3) + 'px',
    },
  }
})
type Spread = (typeof spreads)[number]
type Flight = { source: string; style: Record<string, string>; card?: DrawnCard; started: number; position: number; replay: boolean }

const question = ref('')
const questionApproval = ref<string>()
const checkingQuestion = ref(false)
const questionNotice = ref('')
watch(question, () => {
  questionApproval.value = undefined
  questionNotice.value = ''
}, { flush: 'sync' })
// #ifdef H5
const NativeQuestion = defineComponent({
  props: { modelValue: String, placeholder: String, disabled: Boolean },
  emits: ['update:modelValue'],
  setup: (field, { emit }) => () => h('textarea', {
    class: 'field area',
    'aria-label': '我的问题',
    value: field.modelValue,
    disabled: field.disabled,
    placeholder: field.placeholder,
    maxlength: 160,
    onInput: (event: Event) => emit('update:modelValue', (event.target as HTMLTextAreaElement).value),
  }),
})
// #endif

const spread = ref<Spread>(spreads[0]!)
const deck = ref(live ? [] : deal())
const picks = ref<{ slot: number; card: DrawnCard }[]>([])
const choices = ref<TarotChoices>(presetChoices.value)
const situation = ref<Situation>({})
const criterion = ref(presetComparison.value?.criterion || '')
const namedCriterion = computed(() => spread.value.id === 'choices' ? criterion.value.trim() || defaultComparison.criterion : undefined)
const namedChoices = computed<TarotChoices | undefined>(() => spread.value.id === 'choices'
  ? [choices.value[0].trim() || defaultChoices[0], choices.value[1].trim() || defaultChoices[1]] : undefined)
const started = ref(false)
const drawId = ref(requestId())
const restartKey = ref<string>()
const preset = ref<'tarot-topic'>()
const draftReady = ref(!live)
const tarotAttempt = computed(() => live ? readingAttempts.state.value.tarot : undefined)
const dailyRetry = computed(() => {
  const attempt = live ? readingAttempts.state.value.daily : undefined
  return attempt && attempt.day === today.value && attempt.timezone === dailyTimezone.value && !attempt.readingId ? attempt : undefined
})
const fanWidth = ref(Math.min(700, Math.max(1, uni.getWindowInfo().windowWidth - 58)))
const fanCardWidth = computed(() => Math.round(Math.min(92, fanWidth.value * .174)))
const fanStyle = computed(() => {
  const radius = fanWidth.value * .455
  const height = fanCardWidth.value * 1.5
  const center = Math.ceil(radius + 17)
  return {
    '--shuffle-ms': shuffleMs + 'ms',
    '--fan-card-width': fanCardWidth.value + 'px',
    '--fan-card-height': height + 'px',
    '--fan-radius': radius - height + 'px',
    '--fan-center': center + 'px',
    '--fan-height': Math.ceil(center + fanCardWidth.value / 2 + 10) + 'px',
    '--shuffle-lift': -Math.round(radius * .48) + 'px',
  }
})
const shuffling = ref(false)
const shuffleRound = ref(0)
const pending = ref(false)
const error = ref('')
const flight = ref<Flight>()
const dailyLocked = computed(() => !dailyCard.value && (checkingDaily.value || !!dailyRecord.value || pending.value || Boolean(flight.value)))
const dailyState = computed(() => dailyError.value ? 'error' : dailyCard.value ? 'success' : checkingDaily.value || pending.value ? 'loading' : undefined)
const turned = ref(false)
const revealComplete = ref(false)
const skipTurn = ref(false)
const finished = ref<Reading>()
const settingsLocked = computed(() => !draftReady.value || started.value || pending.value || !!flight.value || !!tarotAttempt.value)
const requestedSpread = computed(() => spreads.find(item => item.id === (props.spread || findConcern(props.topic)?.tarotSpread)))
const presetConflict = computed(() => draftReady.value && requestedSpread.value &&
  (requestedSpread.value.id !== spread.value.id || (props.topic && props.topic !== chosenTopic.value) ||
    (props.origin === 'tarot-topic' && preset.value !== 'tarot-topic')))
const currentPosition = computed(() => spread.value.positions[picks.value.length])
const currentPositionLabel = computed(() => currentPosition.value && choicePosition(currentPosition.value, picks.value.length, namedChoices.value))
const selectedSlots = computed(() => new Set(picks.value.map((pick) => pick.slot)))
let disposed = false
let flightEpoch = 0
let shuffleTimer: ReturnType<typeof setTimeout> | undefined
let turnTimer: ReturnType<typeof setTimeout> | undefined
let imageTimer: ReturnType<typeof setTimeout> | undefined
let revealTimer: ReturnType<typeof setTimeout> | undefined

function finishShuffle() {
  clearTimeout(shuffleTimer)
  shuffling.value = false
}

function measureFan() {
  if (!started.value || props.view !== 'tarot') return
  uni.createSelectorQuery().in(instance?.proxy).select('#tarot-fan').boundingClientRect((result) => {
    const rect = Array.isArray(result) ? result[0] : result
    if (rect?.width) fanWidth.value = rect.width
  }).exec()
}

function resetDraw(savedDeck?: typeof deck.value) {
  finishShuffle()
  error.value = ''
  started.value = false
  if (!live) deck.value = savedDeck || deal()
  picks.value = []
  finished.value = undefined
  drawId.value = requestId()
  shuffleRound.value += 1
}

async function startDraw() {
  if (!draftReady.value || pending.value || flight.value || checkingQuestion.value) return
  const text = question.value.trim()
  const previousDraw = drawId.value
  questionNotice.value = ''
  if (text && !questionApproval.value) {
    checkingQuestion.value = true
    try {
      if (!live) throw new ApiError(0, 'offline_review', '核验问题需要连接服务，也可以留空直接抽牌。')
      const owner = await requireVisitor()
      if (disposed || previousDraw !== drawId.value || text !== question.value.trim()) return
      const result = await api<{ approval: string }>('/readings/tarot/question-check', { method: 'POST', body: { question: text } })
      if (disposed || identity.value?.id !== owner.id || previousDraw !== drawId.value || text !== question.value.trim()) return
      if (!result.approval) throw new ApiError(503, 'missing_approval', '暂时无法核验问题，请重试。')
      questionApproval.value = result.approval
    } catch (cause) {
      if (!disposed && previousDraw === drawId.value && text === question.value.trim()) {
        questionNotice.value = apiMessage(cause)
        settingsOpen.value = true
      }
      return
    } finally {
      checkingQuestion.value = false
    }
  }
  const resuming = !started.value && picks.value.length > 0
  if (!resuming) resetDraw()
  started.value = true
  settingsOpen.value = false
  if (!resuming && !reduceMotion.value) {
    shuffling.value = true
    shuffleTimer = setTimeout(finishShuffle, shuffleMs)
  }
}

watch(() => props.spread, (id) => {
  spread.value = spreads.find((item) => item.id === (id || findConcern(chosenTopic.value)?.tarotSpread)) || spreads[0]!
}, { immediate: true })

watch(() => started.value && !tarotAttempt.value, visible => {
  if (visible) void nextTick(measureFan)
})

function writeDraft() {
  const previous = draft.state.value
  if (previous && previous.drawId === drawId.value && previous.restartKey === restartKey.value && previous.preset === preset.value && previous.spread === spread.value.id
    && JSON.stringify(previous.situation || {}) === JSON.stringify(situation.value)
    && previous.topic === chosenTopic.value && previous.question === question.value && previous.started === started.value
    && previous.questionVersion === 2 && previous.questionApproval === questionApproval.value
    && previous.localResultId === (!live ? finished.value?.id : undefined)
    && JSON.stringify(previous.choices) === JSON.stringify(choices.value) && previous.criterion === criterion.value
    && JSON.stringify(previous.picks) === JSON.stringify(picks.value)) return true
  return draft.write({
    drawId: drawId.value, restartKey: restartKey.value, preset: preset.value, spread: spread.value.id, topic: chosenTopic.value,
    situation: usedSituation(situation.value), question: question.value, questionVersion: 2, questionApproval: questionApproval.value,
    choices: [...choices.value], criterion: criterion.value, started: started.value,
    picks: [...picks.value], localDeck: !live && started.value ? deck.value : undefined,
    localResultId: !live ? finished.value?.id : undefined, updatedAt: new Date().toISOString(),
  })
}

function restoreFinished(item: Reading) {
  finished.value = item
  const attempt = tarotAttempt.value
  const positions = (attempt?.payload as { positions?: unknown } | undefined)?.positions
  const drawn = item.cards
  if (attempt?.key !== drawId.value || !drawn || !Array.isArray(positions) ||
      positions.length !== drawn.length || !positions.every(slot => Number.isInteger(slot) && slot >= 0 && slot < cards.length)) return
  picks.value = positions.map((slot, index) => ({ slot, card: drawn[index]! }))
  started.value = true
  writeDraft()
}

function loadDraft() {
  draftReady.value = false
  clearFlight()
  const previous = draft.state.value
  const reuseChoices = !presetComparison.value || previous?.topic !== 'choices'
  const hasEdits = previous && (previous.started || previous.picks.length || usedSituation(previous.situation) || (reuseChoices && (previous.criterion || previous.choices?.some(Boolean))) || previous.question.trim() !== (findConcern(previous.topic)?.question || ''))
  const saved = !requestedSpread.value || tarotAttempt.value || hasEdits ? previous : null
  restartKey.value = saved?.restartKey
  preset.value = saved?.preset || (props.origin === 'tarot-topic' && !saved ? 'tarot-topic' : undefined)
  situation.value = saved?.situation || {}
  chosenTopic.value = saved?.topic ?? props.topic ?? ''
  const previousComparison = saved && readComparison(saved.question)
  const oldPrefill = saved?.questionVersion !== 2 && (saved?.question === findConcern(chosenTopic.value)?.question || saved?.question === timelinePrompt)
  question.value = oldPrefill ? '' : saved?.question ?? ''
  questionApproval.value = saved?.questionApproval
  questionNotice.value = ''
  spread.value = spreads.find(item => item.id === (saved?.spread || props.spread || findConcern(chosenTopic.value)?.tarotSpread)) || spreads[0]!
  choices.value = saved?.choices || (previousComparison ? [previousComparison.first, previousComparison.second] : presetChoices.value)
  criterion.value = saved?.criterion ?? previousComparison?.criterion ?? presetComparison.value?.criterion ?? ''
  resetDraw(saved?.localDeck)
  if (saved) {
    drawId.value = saved.drawId
    picks.value = saved.picks
    const hasPromptApproval = !question.value.trim() || !!questionApproval.value
    started.value = Boolean(saved.started || saved.picks.length) && (hasPromptApproval || !!tarotAttempt.value || !!saved.localResultId)
    if (saved.started && !started.value) settingsOpen.value = true
    const savedId = live ? tarotAttempt.value?.readingId : saved.localResultId
    const item = savedId ? readings.state.value.find(row => row.id === savedId) : undefined
    if (live && savedId && !item?.cards?.length && picks.value.length < spread.value.positions.length) {
      // The server can finish after this table closes. Recover the saved cards by record ID.
      void fetchReading(savedId).then(record => {
        if (!disposed && record && drawId.value === saved.drawId && tarotAttempt.value?.readingId === savedId) restoreFinished(record)
      }).catch(cause => {
        if (!disposed && drawId.value === saved.drawId) error.value = apiMessage(cause)
      })
    } else if (item) restoreFinished(item)
  }
  draftReady.value = true
}

function usePreset() {
  const target = requestedSpread.value
  if (!target || pending.value || flight.value) return
  const change = () => {
    if (live && !setAttempt('tarot', undefined)) return
    preset.value = props.origin === 'tarot-topic' ? 'tarot-topic' : undefined
    situation.value = {}
    chosenTopic.value = props.topic || ''
    spread.value = target
    question.value = ''
    questionNotice.value = ''
    choices.value = presetChoices.value
    criterion.value = presetComparison.value?.criterion || ''
    resetDraw()
  }
  if (!tarotAttempt.value?.readingId && (tarotAttempt.value || picks.value.length || question.value.trim()))
    confirmAction('切换牌阵？', '这会清空现有牌桌草稿。已生成的解读可在记录中回看。', change)
  else change()
}

if (props.view === 'tarot') {
  watch([drawId, spread, chosenTopic, question, questionApproval, started, criterion, situation, () => choices.value.join('\u0000')], () => {
    if (draftReady.value && !tarotAttempt.value) writeDraft()
  }, { flush: 'post' })
  watch(() => identity.value?.id, (_, previous) => {
    if (draftReady.value && previous) loadDraft()
  }, { flush: 'sync' })
}

function selectSpread(item: Spread) {
  if (item.id === spread.value.id || settingsLocked.value) return
  if (picks.value.length) resetDraw()
  spread.value = item
}

function chooseLibrarySpread(item: Spread) {
  if (pending.value || flight.value) return
  if (item.id !== spread.value.id) {
    if (live && !setAttempt('tarot', undefined)) return
    resetDraw()
    spread.value = item
  }
  spreadMenuOpen.value = false
}

function newQuestion() {
  if (pending.value || flight.value || (live && !setAttempt('tarot', undefined))) return
  preset.value = props.origin === 'tarot-topic' ? 'tarot-topic' : undefined
  resetDraw()
  question.value = ''
  questionNotice.value = ''
  situation.value = {}
  chosenTopic.value = props.topic || ''
  choices.value = [...presetChoices.value]
  criterion.value = presetComparison.value?.criterion || ''
}

function cardName(index: number) {
  return cards[index]?.[0] || '塔罗牌'
}

function orientation(card: DrawnCard) {
  return card.reversed ? '逆位' : '正位'
}

function localReading(picked: DrawnCard[], isDaily: boolean) {
  return createReading({
    kind: isDaily ? 'daily' : 'tarot',
    dailyText: isDaily && picked[0] ? dailyTarotText(picked[0]) : undefined,
    title: isDaily ? '今日塔罗' : '塔罗 · ' + spread.value.name,
    topic: isDaily ? '' : question.value.trim(),
    tarotTopic: isDaily ? undefined : chosenTopic.value,
    summary: picked.map((card) => cardName(card.index) + ' · ' + orientation(card)).join(' / '),
    sections: picked.map((card) => ({
      title: card.position + ' · ' + cardName(card.index),
      content: cards[card.index]![card.reversed ? 2 : 1],
    })),
    cards: picked.map(c=>({...c, meaning:cards[c.index]![c.reversed ? 2 : 1],position_note:positionNotes[c.position]})),
    situation: isDaily ? undefined : usedSituation(situation.value),
    tarotChoices: isDaily ? undefined : namedChoices.value,
    tarotCriterion: isDaily ? undefined : namedCriterion.value,
    tarotAction: !isDaily && picked[0] ? tarotAction(spread.value.id, picked[0]) : undefined,
    source: destination('divination', isDaily ? 'daily' : 'tarot', { spread: spread.value.id }),
  }, isDaily, tarotVersion, isDaily ? today.value : undefined)
}

function flightOrigin(id: string, width: number, x: number, y: number, cardWidth?: number) {
  return new Promise<Record<string, string>>((resolve) => {
    const fallback = { '--travel-x': '0px', '--travel-y': '65px', '--travel-scale': '.32' }
    const timer = setTimeout(() => resolve(fallback), 300)
    uni.createSelectorQuery().in(instance?.proxy).select('#' + id).boundingClientRect((result) => {
      clearTimeout(timer)
      const rect = Array.isArray(result) ? result[0] : result
      const { width: startWidth = 0, height = 0, left = 0, top = 0 } = rect || {}
      resolve(startWidth > 0 ? {
        '--travel-x': left + startWidth / 2 - x + 'px',
        '--travel-y': top + height / 2 - y + 'px',
        '--travel-scale': String((cardWidth ?? startWidth) / width),
      } : fallback)
    }).exec()
  })
}

async function startFlight(id: string, position = picks.value.length, replay = false, fanSlot?: number) {
  const epoch = flightEpoch
  const { windowWidth, windowHeight } = uni.getWindowInfo()
  const sideBySide = windowHeight <= 520 && windowWidth >= 560
  const width = Math.round(Math.min(228, windowWidth * .48, windowHeight * .36))
  const centerX = windowWidth * (sideBySide ? .27 : .5)
  const centerY = windowHeight * (sideBySide ? .5 : props.view === 'daily' ? .36 : .42)
  const movement = reduceMotion.value ? {} : await flightOrigin(id, width, centerX, centerY, fanSlot === undefined ? undefined : fanCardWidth.value)
  if (disposed || epoch !== flightEpoch) return false
  flight.value = {
    source: id,
    style: { ...movement, '--travel-angle': (fanSlot === undefined ? 0 : fanSlots[fanSlot]!.angle) + 'deg', '--reveal-width': width + 'px', '--reveal-height': width * 1.5 + 'px', '--flip-ms': flipMs + 'ms' },
    started: Date.now(), position, replay,
  }
  return true
}

function clearFlight() {
  flightEpoch++
  clearTimeout(turnTimer)
  clearTimeout(imageTimer)
  clearTimeout(revealTimer)
  turnTimer = imageTimer = revealTimer = undefined
  flight.value = undefined
  turned.value = revealComplete.value = skipTurn.value = false
}

function turnImmediately() {
  skipTurn.value = true
  if (!flight.value?.card) return
  clearTimeout(turnTimer)
  clearTimeout(imageTimer)
  clearTimeout(revealTimer)
  skipTurn.value = turned.value = revealComplete.value = true
}

function settleMotion() {
  finishShuffle()
  if (pending.value || flight.value) turnImmediately()
}
useMotionInterruption(settleMotion)
watch(reduceMotion, enabled => { if (enabled) settleMotion() })

function turnWhenReady() {
  if (!flight.value?.card || turned.value || turnTimer !== undefined) return
  if (reduceMotion.value || skipTurn.value) return turnImmediately()
  clearTimeout(imageTimer)
  turnTimer = setTimeout(() => {
    turned.value = true
    revealTimer = setTimeout(() => { revealComplete.value = true }, flipMs)
  }, Math.max(0, 400 - (Date.now() - flight.value.started)))
}

function present(card: DrawnCard) {
  if (!flight.value) return
  flight.value.card = card
  if (reduceMotion.value || skipTurn.value) turnImmediately()
  else imageTimer = setTimeout(turnWhenReady, 1600)
}

async function replayCard(card: DrawnCard, index: number, id: string) {
  if (pending.value || flight.value) return
  pending.value = true
  try {
    if (await startFlight(id, index, true)) present(card)
  } finally { pending.value = false }
}

function pick(slot: number) {
  return drawSlots([slot])
}

function quickDraw() {
  const available = cards.map((_, slot) => slot).filter(slot => !selectedSlots.value.has(slot))
  const count = spread.value.positions.length - picks.value.length
  const slots: number[] = []
  for (let i = 0; i < count; i++) {
    const index = Math.floor(Math.random() * available.length)
    slots.push(available.splice(index, 1)[0]!)
  }
  return drawSlots(slots, true)
}

async function drawSlots(slots: number[], quick = false) {
  if (!started.value || !draftReady.value || tarotAttempt.value || pending.value || flight.value || !currentPosition.value) return
  if (!slots.length || slots.some(slot => selectedSlots.value.has(slot)) || (shuffling.value && !quick)) return
  if (quick) finishShuffle()
  pending.value = true
  error.value = ''
  const previousPicks = picks.value
  const positions = [...previousPicks.map(item => item.slot), ...slots]
  const lastIndex = positions.length - 1
  const complete = positions.length === spread.value.positions.length
  const input = { draw_id: drawId.value, spread_id: spread.value.id, positions,
    question: question.value.trim(), question_approval: questionApproval.value }
  try {
    if (!await startFlight(quick ? 'tarot-quick' : 'tarot-slot-' + slots[0], lastIndex, false, quick ? undefined : slots[0])) return
    let drawn: DrawnCard[]
    if (live) {
      const owner = identity.value?.id
      const account = await requireVisitor()
      if (disposed) return
      if ((owner && owner !== account.id) || (!owner && (!account.is_guest || tarotAttempt.value || draft.state.value))) {
        loadDraft()
        return
      }
      if (!writeDraft()) throw new ApiError(0, 'reading_storage', '暂时无法保存抽牌进度，请重试。')
      if (complete) {
        const attempt = prepareAttempt('tarot', {
          ...input, selection_method: quick ? (previousPicks.length ? 'mixed' : 'quick') : 'manual',
          topic: chosenTopic.value || undefined, situation: usedSituation(situation.value),
          choices: namedChoices.value, choice_criterion: namedCriterion.value,
        }, { key: input.draw_id })
        const saved = await submitAttempt('tarot', attempt, account.id)
        if (disposed || identity.value?.id !== account.id || drawId.value !== input.draw_id) return
        if (saved.cards?.length !== positions.length) throw new Error('Incomplete tarot result')
        finished.value = saved
        drawn = saved.cards
      } else {
        const card = await api<DrawnCard>('/readings/tarot/reveal', { method: 'POST', body: input })
        if (identity.value?.id !== account.id || draft.state.value?.drawId !== input.draw_id) return
        drawn = [...previousPicks.map(item => item.card), card]
      }
    } else {
      drawn = positions.map((slot, i) => ({ ...deck.value[slot]!, position: spread.value.positions[i]! }))
      if (complete) {
        const saved = localReading(drawn, false)
        if (!saved) throw new Error('Reading storage unavailable')
        finished.value = saved
      }
    }
    picks.value = positions.map((slot, i) => ({slot, card:drawn[i]!}))
    writeDraft()
    if (!disposed) {
      present(drawn[lastIndex]!)
      if (complete && props.origin === 'home') recordHomeStage('tarot', 'result')
    }
  } catch (cause) {
    if (props.origin === 'home') recordHomeStage('tarot', 'failure')
    clearFlight()
    error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}

async function resumeTarot() {
  const attempt = tarotAttempt.value
  const account = identity.value
  if (!attempt || !account || pending.value) return
  if (props.origin === 'home') recordHomeStage('tarot', 'recovery')
  pending.value = true
  error.value = ''
  try {
    const item = await submitAttempt('tarot', attempt, account.id)
    if (!disposed && identity.value?.id === account.id && tarotAttempt.value?.key === attempt.key) {
      restoreFinished(item)
      if (props.origin === 'home') recordHomeStage('tarot', 'result')
      void go(resultTarget(item.id))
    }
  } catch (cause) {
    if (!disposed) error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}

async function flipDaily() {
  if (checkingDaily.value || (dailyRecord.value && !dailyRetry.value) || pending.value || flight.value) return
  pending.value = true
  error.value = ''
  const day = today.value
  const timezone = dailyTimezone.value
  const clockChanged = () => day !== today.value || timezone !== dailyTimezone.value
  try {
    if (!await startFlight('tarot-daily', 0)) return
    if (disposed || clockChanged()) { clearFlight(); return }
    let item: Reading | undefined
    if (live) {
      const owner = identity.value?.id
      const account = await requireVisitor()
      if (disposed || clockChanged() || (owner && account.id !== owner)) { clearFlight(); return }
      const retry = dailyRetry.value
      const attempt = retry || prepareAttempt('daily', {}, { day, timezone })
      item = await submitAttempt('daily', attempt, account.id)
      if (clockChanged() || account.id !== identity.value?.id) { clearFlight(); return }
    } else item = localReading([{ ...deck.value[0]!, position: '今日' }], true)
    if (disposed) return
    const card = item?.cards?.[0]
    if (!card) throw new Error('Missing daily tarot result')
    if (reduceMotion.value) clearFlight()
    else present(card)
  } catch (cause) {
    clearFlight()
    if (cause instanceof ApiError && cause.code === 'daily_date_changed') { setAttempt('daily', undefined); activateToday() }
    error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}

function closeReveal() {
  if (!revealComplete.value) return
  const replay = flight.value?.replay
  clearFlight()
  if (!replay && finished.value) void go(resultTarget(finished.value.id))
}

function openDailyMeaning() {
  const card = dailyCard.value
  if (card && !flight.value) inspected.value = { index: card.index, orientation: card.reversed ? 'reversed' : 'upright' }
}

if (props.view === 'daily') {
  watch([today, dailyTimezone, () => identity.value?.id], ([day, zone, owner], [previousDay, previousZone, previousOwner]) => {
    if (day !== previousDay) dayChanged.value = true
    if (day !== previousDay || zone !== previousZone || (previousOwner && owner !== previousOwner)) {
      clearFlight()
      inspected.value = undefined
      error.value = ''
    }
  })
}

onMounted(() => {
  if (props.view === 'tarot') {
    uni.onWindowResize?.(measureFan)
    const restoreTable = () => {
      if (disposed) return
      const key = props.restart ? props.round || ('legacy-' + (props.spread || 'single')) : undefined
      if (key && key !== draft.state.value?.restartKey) {
        if (live && !setAttempt('tarot', undefined)) return
        if (!draft.write(null)) return
        loadDraft()
        restartKey.value = key
        writeDraft()
      } else loadDraft()
    }
    if (live) void restoreIdentity().then(restoreTable)
    else restoreTable()
  }
})

onBeforeUnmount(() => {
  disposed = true
  if (props.view === 'tarot') uni.offWindowResize?.(measureFan)
  clearTimeout(shuffleTimer)
  clearFlight()
})

const cardKeyword = ref('')
const family = ref(0)
const searchableCards = computed(() => cards
  .map(([name], index) => ({ name, index }))
  .filter((card) => (!family.value || tarotFamily(card.index) === family.value) && card.name.includes(cardKeyword.value.trim())))
const inspected = ref<{ index: number; orientation?: string }>()
watch(() => [props.view, props.id, props.orientationHint] as const, ([view, id, orientation]) => {
  if (view !== 'card' || id === undefined || !/^\d{1,2}$/.test(id)) return
  const index = Number(id)
  if (cards[index]) inspected.value = { index, orientation }
}, { immediate: true })
function closeCard() {
  inspected.value = undefined
  if (props.view === 'card') void go(destination('divination', 'deck'), 'replace')
}
</script>

<template>
  <view class="content-width stack tarot-experience" :class="{ 'reduced-motion': reduceMotion }">
    <view class="salon-heading">
      <text class="salon-title content-title">{{ title }}</text>
      <view class="tarot-nav" aria-label="塔罗指引">
        <view v-for="m in modes" :key="m.id" class="mode-cell">
          <text v-if="view === m.id || (view === 'card' && m.id === 'deck')" class="mode-link active-mode">{{ m.label }}</text>
          <NavLink v-else :to="destination('divination', m.id)"><text class="mode-link">{{ m.label }}</text></NavLink>
        </view>
      </view>
    </view>
    <text v-if="error" class="notice error" role="alert">{{ error }}</text>

    <view v-if="view === 'tarot'" class="tarot-workspace">
      <view class="panel tarot-settings">
        <button class="settings-toggle" :aria-expanded="settingsOpen" @tap="settingsOpen = !settingsOpen">
          <text class="content-title">提问与牌阵</text><text class="settings-value">{{ settingsOpen ? '收起' : '调整' }}</text>
        </button>
        <view class="settings-body" :class="{ expanded: settingsOpen }">
          <text class="panel-head settings-title">你想了解什么？</text>
          <view class="chips topic-list"><button v-for="c in questionTopics" :key="c.id" class="chip tarot-topic" :class="{selected:chosenTopic===c.id}" :aria-pressed="chosenTopic===c.id" :disabled="settingsLocked" @tap="changeTopic(c.id)">{{ c.title }}</button></view>
          <view class="question-field">
            <text class="field-label">我的问题 <text class="optional">选填</text></text>
            <!-- #ifdef H5 -->
            <NativeQuestion v-model="question" :disabled="settingsLocked" :placeholder="exampleQuestion" />
            <!-- #endif -->
            <!-- #ifdef MP-WEIXIN -->
            <textarea v-model="question" class="field area" aria-label="我的问题" :cursor-spacing="90" :disabled="settingsLocked" maxlength="160" :placeholder="exampleQuestion" />
            <!-- #endif -->
            <text v-if="questionNotice" class="notice error" role="alert">{{ questionNotice }}</text>
          </view>
          <QuestionSituation v-if="!settingsLocked" v-model="situation" />
          <view v-if="spread.id === 'choices'" class="choice-inputs">
            <label v-for="(label, index) in defaultChoices" :key="label" class="stack">
              <text class="field-label">{{ label }}</text>
              <input v-model="choices[index]" class="field" :aria-label="label" :placeholder="label"
                maxlength="24" :disabled="settingsLocked" />
            </label>
            <label class="stack choice-criterion">
              <text class="field-label">共同标准</text>
              <input v-model="criterion" class="field" aria-label="共同标准" :placeholder="defaultComparison.criterion"
                maxlength="36" :disabled="settingsLocked" />
            </label>
          </view>
          <ActionDock v-if="settingsOpen" label="塔罗提问操作" form><button class="btn primary settings-done" @tap="settingsOpen=false">回到牌桌</button></ActionDock>
        </view>
      </view>
      <view class="panel stack tarot-stage">
        <view class="tarot-stage-emblem" aria-hidden="true"></view>
        <view class="stage-heading">
          <text class="panel-head tarot-stage-title">{{ spread.name }}</text>
          <text v-if="!started" class="stage-question">{{ question.trim() || (chosenTopic || props.origin === 'tarot-topic' ? exampleQuestion : '给此刻的自己一份指引') }}</text>
          <text v-if="!started" class="muted small">{{ spread.positions.map((position, index) => choicePosition(position, index, namedChoices)).join(' · ') }}</text>
          <text v-if="!started && namedCriterion" class="muted small">共同标准 · {{ namedCriterion }}</text>
          <text v-if="!draftReady || started || tarotAttempt" class="muted small" aria-live="polite">
            {{ !draftReady ? '正在读取牌桌…' : pending ? '正在确认本次抽牌…' : tarotAttempt ? (tarotAttempt.readingId ? '已抽完本次牌阵' : '等待确认本次抽牌') : shuffling ? '正在洗牌…' : currentPosition ? '从扇面点选一张 · ' + currentPositionLabel : '已抽完本次牌阵' }}
          </text>
          <text v-if="started || spread.positions.length > 1" class="small gold" aria-live="polite">{{ picks.length }} / {{ spread.positions.length }}</text>
        <view v-if="presetConflict" class="stack preset-conflict">
          <text class="muted small">当前打开的是上次保存的牌桌。</text>
          <button class="link" :disabled="pending || !!flight" @tap="usePreset">改用{{ requestedSpread?.name }}</button>
        </view>
        </view>
        <button v-if="!started && !tarotAttempt" class="btn primary tarot-start" :aria-busy="checkingQuestion" :disabled="!draftReady || checkingQuestion" @tap="startDraw">{{ checkingQuestion ? '正在核验问题…' : picks.length ? '继续抽牌' : spread.positions.length === 1 ? '抽一张' : '开始抽牌' }}</button>
        <view class="table-tools">
          <button class="link" :disabled="!draftReady || pending || !!flight" @tap="spreadMenuOpen = true">换牌阵</button>
          <NavLink class="link" :to="historyTarget">抽牌历史</NavLink>
        </view>
        <NavLink v-if="!started && !tarotAttempt" class="link" :to="destination('account', 'result', { sample: 'tarot' })">看公开示例 · 星星正位</NavLink>
        <template v-if="started && !tarotAttempt">
          <view id="tarot-fan" :key="shuffleRound" class="tarot-deck" aria-label="待选牌背" :class="{ 'is-shuffling': shuffling }" :style="fanStyle">
            <button
              v-for="slot in fanSlots"
              :id="'tarot-slot-' + slot.index"
              :key="slot.index"
              class="tarot-slot"
              :class="{ 'is-picked': selectedSlots.has(slot.index), 'is-in-flight': flight?.source === 'tarot-slot-' + slot.index }"
              :style="slot.style"
              :aria-label="'抽取第 ' + (slot.index + 1) + ' 张牌'"
              :disabled="!draftReady || !!tarotAttempt || shuffling || pending || !!flight || !currentPosition || selectedSlots.has(slot.index)"
              tabindex="0"
              @keydown.enter.prevent="pick(slot.index)"
              @keydown.space.prevent="pick(slot.index)"
              @tap="pick(slot.index)"
            >
              <image v-if="!selectedSlots.has(slot.index)" class="tarot-slot-image" :src="back" mode="aspectFit" aria-hidden="true" />
            </button>
          </view>
          <button v-if="currentPosition && !finished" id="tarot-quick" class="btn" :disabled="pending || !!flight" @tap="quickDraw">{{ spread.positions.length - picks.length > 1 ? '快速抽取剩余 ' + (spread.positions.length - picks.length) + ' 张' : '快速抽一张' }}</button>
        </template>
        <view v-if="started" class="tarot-picks" :class="{ 'is-single': spread.positions.length === 1 }">
          <view v-for="(position, index) in spread.positions" :key="position" class="tarot-pick">
            <view v-if="picks[index]" class="tarot-pick-image">
              <TarotCardArt :index="picks[index]?.card.index" :reversed="picks[index]?.card.reversed" local-deck decorative />
            </view>
            <view v-else class="tarot-pick-empty" aria-hidden="true">✧</view>
            <text class="small">{{ choicePosition(position, index, namedChoices) }}</text>
            <text v-if="picks[index]" class="small muted">{{ cardName(picks[index]!.card.index) }} · {{ orientation(picks[index]!.card) }}</text>
            <button v-if="picks[index]" :id="'tarot-replay-' + index" class="link" :disabled="pending || !!flight"
              :aria-label="'回放' + choicePosition(position, index, namedChoices)" @tap="replayCard(picks[index]!.card, index, 'tarot-replay-' + index)">回放翻牌</button>
          </view>
        </view>
        <view class="tarot-stage-actions">
          <template v-if="finished && !flight">
            <button class="btn primary" @tap="go(resultTarget(finished.id))">查看完整解读</button>
            <button class="link" :disabled="pending" @tap="newQuestion">新问一件事</button>
          </template>
          <template v-else-if="tarotAttempt && !flight">
            <button class="btn primary" :disabled="pending" @tap="resumeTarot">{{ tarotAttempt.readingId ? '继续读这次 · ' + (tarotAttempt.createdAt || '').slice(0,10) : '重试本次抽牌' }}</button>
            <button class="link" :disabled="pending" @tap="tarotAttempt.readingId ? newQuestion() : requestShuffle()">{{ tarotAttempt.readingId ? '新问一件事' : '重新洗牌' }}</button>
          </template>
          <template v-else-if="started && !finished">
            <button v-if="shuffling" class="link" @tap="finishShuffle">跳过洗牌动画</button>
            <button v-else class="link" :disabled="!draftReady || pending || !!flight" @tap="requestShuffle">重新洗牌</button>
          </template>
        </view>
      </view>

    </view>

    <view v-else-if="view === 'daily'" class="tarot-daily">
      <ResultCardFrame title="今日牌" :date="today" :state="dailyState" :disabled="dailyLocked" :selected="!!inspected">
        <template #media>
          <button v-if="!dailyCard" id="tarot-daily" class="tarot-daily-card" :class="{ 'is-in-flight': !!flight }"
            aria-label="翻开今日塔罗" role="button" :tabindex="dailyLocked ? -1 : 0" :aria-disabled="dailyLocked" :disabled="dailyLocked"
            @tap="flipDaily" @keydown.enter.prevent="flipDaily" @keydown.space.prevent="flipDaily">
            <TarotCardArt decorative />
          </button>
          <button v-else class="tarot-daily-card" :class="{ 'is-selected': !!inspected }" aria-label="查看今日牌义" aria-haspopup="dialog" :aria-expanded="!!inspected"
            role="button" tabindex="0" @tap="openDailyMeaning" @keydown.enter.prevent="openDailyMeaning" @keydown.space.prevent="openDailyMeaning">
            <TarotCardArt :index="dailyCard.index" :reversed="dailyCard.reversed" local-deck decorative />
          </button>
        </template>

        <text v-if="dailyParticipation" class="muted small">今日有 {{ dailyParticipation.accounts }} 位登录用户翻牌</text>
        <text v-if="dayChanged" class="muted small" role="status">日签日期已切换至 {{ today }}。</text>
        <InterpretationPanel v-if="daily && dailyCard" :reading="daily" button-only label="深入看今天这张牌" />
        <TarotReading v-if="daily && dailyCard" compact local-deck :drawn="[dailyCard]" :version="daily.version" :daily-text="daily.dailyText" :meanings="daily.sections.map(s=>s.content)" />
        <text v-else-if="dailyRecord" class="gold">{{ dailyRecord.summary }}</text>
        <text v-else-if="!checkingDaily && !dailyError && !pending" class="muted">轻触牌背翻开今天的日签，当天可以回看。</text>
        <view v-if="dailyError" class="stack"><text class="muted small">{{ dailyRecord ? '当前显示 ' + today + ' 的日签缓存。' : dailyError }}</text><button class="link" @tap="reloadDaily">重新读取日签</button></view>
        <view v-if="dailyRetry || daily" class="actions">
          <button v-if="dailyRetry" class="btn" :disabled="dailyLocked" @tap="flipDaily">重试本次日签</button>
          <NavLink v-if="daily" class="btn primary" :to="resultTarget(daily.id)">回看日签记录</NavLink>
          <button v-if="dailyCard" id="daily-replay" class="btn" :disabled="pending || !!flight" @tap="replayCard(dailyCard, 0, 'daily-replay')">回放今日翻牌</button>
          <ResultQuestion v-if="daily && daily.online" :reading-id="daily.id" role-id="tarot" scope="当天的日签记录" />
          <NavLink v-if="daily" class="btn" :to="destination('account', 'journal-edit', { date: today, source: daily.id })">写入日记</NavLink>
        </view>

      </ResultCardFrame>
      <view v-if="daily" class="table-tools daily-tools">
        <NavLink class="link" :to="destination('divination', 'dice', { from: 'daily-tarot' })">星座骰子</NavLink>
        <NavLink class="link" :to="destination('divination', 'tarot', { from: 'daily-tarot' })">去普通牌桌</NavLink>
      </view>
    </view>

    <view v-else class="deck-library">
      <view class="panel stack">
        <input v-model="cardKeyword" class="field" aria-label="搜索牌名" placeholder="搜索牌名" />
        <view class="chips">
          <button v-for="(name, index) in tarotFamilies" :key="name" class="chip" :class="{ selected: index === family }" @tap="family = index">{{ name }}</button>
        </view>
        <button v-if="cardKeyword || family" class="link" @tap="cardKeyword = ''; family = 0">清除筛选</button>
      </view>
      <view :key="family + cardKeyword" class="tarot-gallery desktop-list-scroll" tabindex="0" aria-label="牌面列表">
        <button v-for="card in searchableCards" :key="card.index" class="tarot-gallery-card" role="button" tabindex="0" @keydown.enter.prevent="inspected = { index: card.index }" @keydown.space.prevent="inspected = { index: card.index }" aria-haspopup="dialog" @tap="inspected = { index: card.index }">
          <TarotCardArt :index="card.index" local-deck decorative lazy />
          <text>{{ card.name }}</text>
        </button>
        <text v-if="!searchableCards.length" class="muted">没有找到符合条件的牌。</text>
      </view>
    </view>

    <TarotSpreadLibrary v-if="spreadMenuOpen" :current="spread.id"
      :in-progress="(started && !finished && !tarotAttempt?.readingId) || !!(tarotAttempt && !tarotAttempt.readingId)"
      @choose="chooseLibrarySpread" @close="spreadMenuOpen = false" />
    <TarotCardDialog v-if="inspected" :index="inspected.index" :orientation="inspected.orientation" local-deck
      :drawn="view === 'daily' ? dailyCard : undefined" :version="view === 'daily' ? daily?.version : undefined"
      :return-label="view === 'daily' ? '返回今日一张' : '返回牌义图鉴'" @close="closeCard" />

    <ModalLayer v-if="flight" label="塔罗翻牌" skip-history @close="dismissFlip">
    <view
      class="tarot-reveal"
      :class="{ 'without-motion': reduceMotion || skipTurn, 'daily-reveal': view === 'daily' }"
      :style="flight.style"
      role="dialog"
      aria-modal="true"
      aria-label="塔罗翻牌"
      @touchmove.stop
    >
      <view class="tarot-reveal-anchor">
        <view class="tarot-flight">
          <view class="tarot-turn" :class="{ 'is-turned': turned }">
            <view class="tarot-flight-side tarot-flight-back"><TarotCardArt decorative /></view>
            <view v-if="flight.card" class="tarot-flight-side tarot-flight-face">
              <TarotCardArt :index="flight.card.index" :reversed="flight.card.reversed" local-deck decorative @ready="turnWhenReady" />
            </view>
          </view>
        </view>
      </view>
      <view class="tarot-reveal-copy">
        <template v-if="revealComplete && flight.card">
          <text class="gold small">{{ choicePosition(flight.card.position, flight.position, namedChoices) }} · {{ orientation(flight.card) }}</text>
          <text class="tarot-reveal-name content-title">{{ cardName(flight.card.index) }}</text>
          <text v-if="view === 'tarot'" class="reveal-meaning">{{ flight.card.meaning || cards[flight.card.index]?.[flight.card.reversed ? 2 : 1] }}</text>
          <view v-if="view === 'daily' && daily?.dailyText" class="reveal-daily-text">
            <text>{{ daily.dailyText.insight }}</text>
            <text class="gold">小行动 · {{ daily.dailyText.action }}</text>
          </view>
          <button class="btn primary" @tap="closeReveal">
            {{ flight.replay ? '结束回放' : finished ? '查看解读' : view === 'daily' ? '查看今日解读' : '继续抽牌' }}
          </button>
        </template>
        <template v-else>
          <text class="muted small" aria-live="polite">{{ flight.card ? '牌已选定，正在翻面…' : '正在确认所选牌…' }}</text>
          <button v-if="!skipTurn" class="link" @tap="turnImmediately">跳过动画</button>
        </template>
      </view>
    </view>
    </ModalLayer>
  </view>
</template>

<style scoped>
.tarot-experience { gap: 20px; color: #f3eaf0; }
.salon-heading { display: grid; grid-template-columns: 1fr auto; align-items: end; gap: 4px 24px; padding: 22px 0 16px; border-bottom: 1px solid #d9b47a63; }
.salon-title {
  font: 700 clamp(38px, 4.7vw, 66px)/1.14 var(--serif); letter-spacing: .065em; color: #fae6c3;

}
.tarot-nav { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); align-items: stretch; align-self: end; gap: 4px; padding: 4px; border: 1px solid #c9a06f70; border-radius: 8px; background: #1c102898; box-shadow: inset 0 1px #ecd1af25, 0 5px 15px #11081652; }
.tarot-nav .mode-link { display: block; padding: 8px 16px; text-align: center; color: #e1d1df; font-size: 15px; line-height: 1.5; }
.tarot-nav .active-mode { border-radius: 5px; color: #28192a; font-weight: 650; background: linear-gradient(115deg, #bc8e55, #f1d9a7 43%, #ceaa74 94%); box-shadow: inset 0 1px #ffedc9, inset 0 -2px #ac845b, 0 2px 5px #10091675; }
.tarot-workspace { display: grid; grid-template-columns: minmax(265px, .83fr) minmax(0, 1.82fr); align-items: start; gap: 24px; }
.tarot-experience .panel, .tarot-gallery-card {
  border: 1px solid #d4ae796e; border-radius: 14px;
  background: linear-gradient(135deg, #42294270, #21132bc4);
  box-shadow: inset 0 1px #ffe2af42, inset 0 -1px #88604344, 0 12px 30px #1007185c;
}
.tarot-settings { padding: clamp(18px, 2vw, 30px); }
.settings-body, .spread-choice, .question-field, .stage-heading { display: grid; gap: 10px; }
.settings-body { gap: 20px; }
.settings-title, .tarot-stage-title { font-family: var(--serif); color: #ffebc9; }
.settings-title { font-size: 25px; }
.settings-toggle, .settings-done { display: none; }
.topic-list { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
.topic-list .tarot-topic { padding-inline: 3px; }
.tarot-experience .chip { margin: 0; padding: 7px 13px; border: 1px solid #c59a7157; background: #25182d8c; color: #f0dfe8; border-radius: 6px; }
.tarot-experience .chip.selected { background: linear-gradient(125deg, #805b408a, #42283b9c); color: #ffe6ad; border-color: #d1aa75; box-shadow: inset 0 1px #f8dfba50; }
.field-label { margin: 0; color: #f7e9e2; }
.optional { margin-left: 4px; font-size: 12px; color: #d3bfd2; font-weight: 400; }
.tarot-experience .field { background: #1a11277d; border: 1px solid #b191777c; box-shadow: inset 0 2px 6px #120a1a45; color: #fbf2ec; }
.question-field .area { height: 82px; min-height: 0; }
.spread-choice { gap: 5px; padding-top: 15px; border-top: 1px solid #c09a6d55; }
.spread-line { display: flex; justify-content: space-between; align-items: center; }
.spread-name { font: 600 21px/1.4 var(--serif); color: #f5dba9; }
.spread-choice .chips { margin-top: 8px; }
.tarot-experience .muted { color: #dfcedd; text-shadow: 0 1px 4px #1c0b22; }
.tarot-experience .tarot-stage {
  position: relative; isolation: isolate; overflow: hidden; justify-items: center; text-align: center;
  padding: 24px clamp(14px, 3vw, 40px) 15px; gap: 9px;
  background: radial-gradient(ellipse at 50% 46%, #442b4666, #23132b80 72%), linear-gradient(150deg,#472d431f,#1710206b);
}
.stage-heading { justify-items: center; gap: 5px; }
.tarot-stage-title { font-size: clamp(24px, 2.7vw, 36px); line-height: 1.3; }
.tarot-stage-emblem {
  position: absolute; z-index: -1; pointer-events: none; top: 42%; left: 50%;
  width: min(80%, 440px); aspect-ratio: 1; transform: translate(-50%, -44%); border-radius: 50%;
  border: 1px solid #e3c18b56; box-shadow: inset 0 0 48px #c4a1a617;
}
.tarot-stage-emblem::before { content: ''; position: absolute; inset: 5px; border-radius: 50%; border: 1px solid #dbb47b33; }
.tarot-stage::before {
  content: ''; position: absolute; inset: 5px; pointer-events: none; border-radius: 9px;
  background: linear-gradient(90deg, #f8df9c, transparent) top left / 72px 1px,
    linear-gradient(180deg, #e4c185, transparent) top left / 1px 46px,
    linear-gradient(270deg, #d7ac70, transparent) bottom right / 72px 1px,
    linear-gradient(0deg, #d7ac70, transparent) bottom right / 1px 46px;
  background-repeat: no-repeat;
}
.tarot-deck {
  position: relative;
  width: 100%;
  max-width: 700px;
  height: var(--fan-height);
  isolation: isolate;
}
.tarot-slot, .tarot-daily-card {
  display: block;
  position: relative;
  width: 100%;
  margin: 0;
  padding: 0;
  border: 0;
  border-radius: 5px;
  color: #d6b66c;
  background: transparent;
  line-height: 1;
}
.tarot-slot {
  position: absolute;
  left: 50%;
  top: calc(var(--fan-center) - var(--fan-card-height));
  width: var(--fan-card-width);
  height: var(--fan-card-height);
  transform-origin: 50% 100%;
  transform: translateX(-50%) rotate(var(--arc-angle)) translateY(calc(0px - var(--fan-radius)));
  transition: transform 170ms ease, filter 170ms ease;
  background: #241532;
  box-shadow: -1px 0 0 #b6955f94, -2px 3px 5px #10071d96;
}
.tarot-slot::before {
  content: '✧'; position: absolute; inset: 2px; display: grid; place-items: center;
  border: 1px solid #b6955f94; border-radius: 4px; pointer-events: none;
}
.tarot-slot-image { position: relative; filter: brightness(1.12); display: block; width: 100%; height: 100%; border-radius: inherit; }
.reduced-motion .tarot-slot { transition: none; }
.tarot-slot::after, .tarot-daily-card::after { border: none; }
.tarot-slot:disabled { opacity: 1; }
.tarot-slot:active:not(:disabled), .tarot-slot:focus-visible {
  transform: translateX(-50%) rotate(var(--arc-angle)) translateY(calc(0px - var(--fan-radius) - 9px));
  filter: brightness(1.17);
}
.tarot-slot:focus-visible { z-index: 2; }
@media (hover: hover) {
  .tarot-slot:hover:not(:disabled) {
    transform: translateX(-50%) rotate(var(--arc-angle)) translateY(calc(0px - var(--fan-radius) - 8px));
    filter: brightness(1.18);
  }
}
.tarot-deck.is-shuffling .tarot-slot { animation: tarot-riffle var(--shuffle-ms) cubic-bezier(.23, .7, .22, 1) both; }
@keyframes tarot-riffle {
  0% {
    transform: translate(calc(-50% + var(--stack-x)), var(--shuffle-lift)) rotate(var(--stack-angle));
  }
  24% {
    transform: translate(calc(-50% + var(--packet-x)), calc(var(--shuffle-lift) - 21px)) rotate(var(--packet-angle));
  }
  48% {
    transform: translate(calc(-50% + var(--cross-x)), calc(var(--shuffle-lift) - 5px)) rotate(var(--stack-angle));
  }
  67% {
    transform: translate(calc(-50% + var(--stack-x)), var(--shuffle-lift)) rotate(var(--stack-angle));
  }
  100% {
    transform: translateX(-50%) rotate(var(--arc-angle)) translateY(calc(0px - var(--fan-radius)));
  }
}
.tarot-start { min-width: 148px; }
.table-tools { display:flex; align-items:center; justify-content:center; flex-wrap:wrap; gap:4px 22px; }
.table-tools .link { min-height: var(--control-height); display:inline-flex; align-items:center; margin:0; }
.daily-tools { padding:12px 0; }
.reveal-meaning { max-width:34em; font-size:15px; line-height:1.55; color:#f3e7da; }
.stage-question { overflow-wrap: anywhere; }
.choice-inputs { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.choice-criterion { grid-column: 1 / -1; }
.tarot-slot.is-picked, .is-in-flight { visibility: hidden; }
.tarot-picks { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; width: min(100%, 430px); }
.tarot-picks.is-single { grid-template-columns: minmax(0, 122px); justify-content: center; }
.tarot-pick { display: grid; justify-items: center; align-content: start; gap: 5px; }
.tarot-pick-image, .tarot-pick-empty { width: 42px; aspect-ratio: 2 / 3; }
.tarot-pick-empty {
  display: grid;
  place-items: center;
  border: 1px dashed #d6b66c57;
  border-radius: 4px;
  color: #d6b66ca8;
  background: #27172d75;
}
.tarot-stage-actions { display:flex; flex-wrap:wrap; align-items:center; justify-content:center; gap:10px 16px; min-height:44px; }
.tarot-daily { width: min(100%, 800px); margin: 0 auto; --result-media-width: 120px; --result-media-mobile: 65px; }
.tarot-daily-card { width: 100%; margin: 0; box-shadow: 0 0 0 1px var(--gilt-edge); }
.tarot-daily-card:active, .tarot-daily-card.is-selected { box-shadow: 0 0 0 2px var(--gilt-edge-active); }
/* #ifdef H5 */
.tarot-daily-card:focus-visible { outline: 2px solid var(--gilt-edge-active); outline-offset: 3px; }
/* #endif */
.deck-library { display: grid; gap: 16px; align-items: start; }
@media (min-width: 768px) {
  .deck-library { grid-template-columns: minmax(215px,.7fr) minmax(0,2.5fr); }
  .deck-library .tarot-gallery { max-height: max(260px, calc(100vh - var(--page-return-height, 0px) - 245px)); grid-template-columns: repeat(auto-fill,minmax(116px,1fr)); align-content: start; }
}
.tarot-gallery { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 20px 16px; }
.tarot-gallery-card {
  width: 100%; margin: 0; line-height: 1.5;
  display: grid;
  gap: 8px;
  padding: 8px 8px 10px;
  border: 1px solid #d6b66c35;
  border-radius: 9px;
  text-align: center;
  color: #f0eaf6;
  background: linear-gradient(150deg, #58364b66, #21152f99);
}
.tarot-reveal {
  position: fixed;
  inset: 0;
  z-index: 180;
  background: radial-gradient(ellipse at 50% 42%, #4d2f4ea6, #130b1bd9 75%);
  animation: tarot-veil 280ms ease both;
  touch-action:pan-y;
  overflow-y:auto;
  overscroll-behavior:contain;
}
@keyframes tarot-veil { from { background-color: transparent; opacity: 0; } to { opacity: 1; } }
.tarot-reveal-anchor {
  position: absolute;
  left: 50%;
  top: 42%;
  width: var(--reveal-width);
  height: var(--reveal-height);
  transform: translate(-50%, -50%);
  perspective: 1100px;
}
.tarot-flight {
  width: 100%;
  height: 100%;
  animation: tarot-flight 400ms cubic-bezier(.18, .73, .25, 1) both;
  transform-style: preserve-3d;
}
@keyframes tarot-flight {
  from { transform: translate(var(--travel-x), var(--travel-y)) rotate(var(--travel-angle)) scale(var(--travel-scale)); }
  to { transform: translate(0, 0) rotate(0) scale(1); }
}
.tarot-turn {
  position: relative;
  width: 100%;
  height: 100%;
  transform-style: preserve-3d;
  transition: transform var(--flip-ms) cubic-bezier(.22, .62, .32, 1);
}
.tarot-turn.is-turned { transform: rotateY(180deg); }
.tarot-flight-side {
  position: absolute;
  inset: 0;
  backface-visibility: hidden;
  -webkit-backface-visibility: hidden;
}
.tarot-flight-back { transform: rotateY(0deg); }
.tarot-flight-face { transform: rotateY(180deg); }
.tarot-reveal-copy {
  position: absolute;
  inset-inline: 12px;
  top: calc(42% + var(--reveal-height) / 2 + 14px);
  display: grid;
  justify-items: center;
  gap: 6px;
  text-align: center;
}
.tarot-reveal-name { font: 600 clamp(24px, 4vw, 37px)/1.2 var(--serif); color: #fff1dc; }
.tarot-reveal-copy .btn { margin-top: 6px; }
.daily-reveal .tarot-reveal-anchor { top: 36%; }
.daily-reveal .tarot-reveal-copy { top: calc(36% + var(--reveal-height) / 2 + 12px); }
.reveal-daily-text { display: grid; gap: 4px; max-width: 470px; font-size: 14px; line-height: 1.45; }
@media (max-height:520px) and (min-width:560px) {
  .tarot-reveal .tarot-reveal-anchor { left:27%; top:50%; }
  .tarot-reveal .tarot-reveal-copy { inset:0 20px 0 47%; align-content:center; }
}
.without-motion, .without-motion .tarot-flight { animation:none; }
.without-motion .tarot-turn { transition: none; }
@media (prefers-reduced-motion: reduce) {
  .tarot-slot, .tarot-turn { transition: none; }
  .tarot-deck.is-shuffling .tarot-slot, .tarot-flight, .tarot-reveal { animation: none; }
}
@media (max-width: 767px) {
  .tarot-workspace { grid-template-columns: 1fr; gap: 14px; }
  .salon-heading { grid-template-columns: 1fr; gap: 8px; padding: 12px 0; }
  .salon-title { font-size: 37px; }
  .tarot-nav { justify-self: stretch; margin-top: 3px; }
  .tarot-nav .mode-link { padding: 7px 4px; }
  .tarot-experience { gap: 12px; }
  .tarot-settings { padding: 0 16px; }
  .settings-toggle { display: flex; align-items: center; justify-content: space-between; width: 100%; margin: 0; padding: 13px 0; border-radius: 0; background: transparent; color: #ffebc9; font: 600 16px/1.5 var(--serif); }
  .settings-toggle::after { border: 0; }
  .settings-value { color: #f2d399; font: 400 13px/1.5 var(--sans, sans-serif); }
  .settings-body { display: none; padding: 6px 0 18px; gap: 14px; }
  .settings-body.expanded { display: grid; padding-bottom:calc(72px + env(safe-area-inset-bottom, 0px)); }
  .settings-title { font-size: 20px; }
  .settings-done { display: block; width: 100%; }
  .tarot-experience .tarot-stage { padding: 18px 12px 10px; }
  .tarot-stage { padding-inline: 10px; }
  .tarot-gallery { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px 9px; }
  .tarot-gallery-card { padding: 6px; font-size: 13px; }
}
@media (max-width:359px) { .tarot-gallery { grid-template-columns:repeat(2,minmax(0,1fr)); } }
</style>
