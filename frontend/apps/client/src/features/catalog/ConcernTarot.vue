<script setup lang="ts">
import { computed, shallowRef, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import ArtworkThumbnail from '../../components/ArtworkThumbnail.vue'
import NavLink from '../../components/NavLink.vue'
import QuestionInput from '../../components/QuestionInput.vue'
import { refreshBirthProfiles, savedProfiles } from '../account/state'
import { todayClock } from '../calendar/todayClock'
import { comparisonDraft, defaultComparison, type ChoiceComparison } from '../divination/choiceComparison'
import { useDailyTarot } from '../divination/dailyTarot'
import { personalityDraft } from '../divination/personality'
import { loadReadingSummaries, readings, type Reading } from '../divination/records'
import { dailyTarotText } from '../divination/tarot'
import { identity, live, restoreIdentity } from '../../shared/api'
import { reportArtwork } from '../../shared/artwork'
import { destination, go, type Destination, type Query } from '../../shared/navigation'
import { displayDate, localStore } from '../../shared/storage'
import { concernQuestion, findConcern, saveConcernQuestion } from './concerns'

const props = defineProps<{ id: string; activation?: number }>()
const concern = computed(() => findConcern(props.id)!)
const question = computed({ get: () => concernQuestion(props.id) || '', set: value => saveConcernQuestion(props.id, value) })
const relationshipScenes = [{ value: '朋友', label: '朋友' }, { value: '家人', label: '家庭' }, { value: '合作', label: '合作' }]
const scene = localStore('concern-relationship-scene', '朋友')
const comparison = comparisonDraft.state
const { day, timezone: dailyTimezone, daily, record: dailyRecord, action: dailyAction, error: dailyError, reload: reloadDaily } = useDailyTarot(props.id === 'daily')
const dailyAdvice = computed(() => daily.value?.dailyText?.action
  || (daily.value?.cards?.[0] ? dailyTarotText(daily.value.cards[0]).action : ''))
const recentQuiz = shallowRef<{ owner: string; record?: Reading }>()
const quiz = computed(() => recentQuiz.value && recentQuiz.value.owner === identity.value?.id
  ? recentQuiz.value.record : readings.state.value.filter(item => item.kind === 'mbti')
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt))[0])
const workingQuiz = computed(() => personalityDraft.state.value && !personalityDraft.state.value.readingId
  ? personalityDraft.state.value : undefined)
const quizAction = computed(() => workingQuiz.value?.phase === 'result' ? '回看本次测验'
  : workingQuiz.value ? '继续性格测验' : '做一次性格测验')

watch(() => props.activation, () => { if (props.id === 'daily') reloadDaily() })
watch([() => props.activation, () => identity.value?.id], (_current, _previous, onCleanup) => {
  if (!live) return
  let active = true
  onCleanup(() => { active = false })
  void restoreIdentity().then(async () => {
    if (!active) return
    const owner = identity.value?.id
    if (!owner) return
    if (props.id !== 'choices') void refreshBirthProfiles().catch(() => undefined)
    if (props.id !== 'self') return
    const result = await loadReadingSummaries({ kind: 'mbti', limit: 1 })
    if (active && owner === identity.value?.id) recentQuiz.value = { owner, record: result.items[0] }
  }).catch(() => undefined)
}, { immediate: true })

function changeComparison(field: keyof ChoiceComparison, event: Event) {
  const value = (event as CustomEvent<{ value: string }>).detail?.value ?? (event.target as HTMLInputElement | null)?.value ?? ''
  comparisonDraft.write({ ...comparison.value, [field]: value })
}

function target(to: Destination, extra: Query = {}) {
  const clock = to.section === 'divination' && to.view === 'daily' ? { day: day.value, timezone: dailyTimezone.value } : todayClock.value
  const query: Query = {
    ...to.query, from: 'concern', topic: props.id, date: clock.day, timezone: clock.timezone, ...extra,
  }
  if (to.section === 'charts' && to.view === 'bazi') {
    if (query.chapter === 'annual') query.year = clock.day.slice(0, 4)
    if (query.chapter === 'relations' && props.id === 'relationships') query.scene = scene.state.value
  }
  if (to.section === 'charts' && ['bazi', 'astro'].includes(to.view || '')) query.id = savedProfiles.value[0]?.id
  return destination(to.section, to.view, query)
}

const primary = computed(() => {
  const action = concern.value.actions[0]!
  if (props.id === 'daily') return { ...action, title: dailyAction.value, to: target(action.to) }
  if (props.id === 'self') return quiz.value
    ? { ...action, title: '回看上次测验', description: quiz.value.summary, to: target(destination('account', 'result', { id: quiz.value.id })) }
    : { ...action, title: quizAction.value, to: target(action.to) }
  const to = target(action.to)
  return { ...action, to }
})
const more = computed(() => {
  const tools = concern.value.actions.slice(1).map(action => ({
    ...action, to: target(action.to),
  }))
  if (props.id === 'self' && quiz.value) {
    const action = concern.value.actions[0]!
    tools.unshift({ ...action, title: quizAction.value, to: target(action.to) })
  }
  return tools
})
const reportTarget = computed(() => target(destination('ai', 'preview', { id: concern.value.report })))
const primaryUsesQuestion = computed(() => primary.value.to.section === 'divination' && primary.value.to.view === 'tarot')
function ask() {
  if (!question.value.trim()) return
  void go(destination('ai', 'new', { from: 'concern', topic: props.id }))
}
</script>

<template>
  <view class="stack concern-guide">
    <view class="panel stack concern-primary">
      <view class="concern-question">
        <QuestionInput v-model="question" class="concern-question-field" :placeholder="concern.question" />
        <ArtworkThumbnail :src="reportArtwork(concern.id)" eager>
          <AppIcon :glyph="concern.glyph" />
        </ArtworkThumbnail>
      </view>
      <view v-if="id === 'daily' && dailyRecord" class="stack daily-advice">
        <text class="gold">{{ displayDate(day) }} · {{ dailyRecord.summary }}</text>
        <text v-if="dailyAdvice">{{ dailyAdvice }}</text>
      </view>
      <text v-else-if="question === concern.question" class="muted small">{{ concern.guidance }}</text>

      <view v-if="id === 'relationships'" class="chips" aria-label="相处场景">
        <button v-for="item in relationshipScenes" :key="item.value" class="chip concern-scene"
          :class="{ selected: scene.state.value === item.value }" :aria-pressed="scene.state.value === item.value"
          @tap="scene.write(item.value)">{{ item.label }}</button>
      </view>

      <view v-if="id === 'choices'" class="choice-fields">
        <label class="choice-field">
          <text class="field-label">选项 A</text>
          <input class="field" aria-label="选项 A" :value="comparison.first" :placeholder="defaultComparison.first"
            maxlength="24" @input="changeComparison('first', $event)" />
        </label>
        <label class="choice-field">
          <text class="field-label">选项 B</text>
          <input class="field" aria-label="选项 B" :value="comparison.second" :placeholder="defaultComparison.second"
            maxlength="24" @input="changeComparison('second', $event)" />
        </label>
        <label class="choice-field choice-standard">
          <text class="field-label">共同标准</text>
          <input class="field" aria-label="共同标准" :value="comparison.criterion" :placeholder="defaultComparison.criterion"
            maxlength="36" @input="changeComparison('criterion', $event)" />
        </label>
      </view>

      <text v-if="id !== 'daily' || !dailyRecord" class="muted small">{{ primary.description }}</text>
      <text v-if="id === 'daily' && dailyError" class="muted small" role="status">
        {{ dailyRecord ? '当前显示 ' + displayDate(day) + ' 的日签缓存。' : '今日牌暂时无法读取。' }}
      </text>
      <view class="actions">
        <NavLink v-if="primaryUsesQuestion" class="btn primary" :to="primary.to">{{ primary.title }}</NavLink>
        <button class="btn" :class="{ primary: !primaryUsesQuestion }" :disabled="!question.trim()" @tap="ask">带着问题继续聊</button>
        <NavLink v-if="!primaryUsesQuestion" class="btn" :to="primary.to">{{ primary.title }}</NavLink>
        <button v-if="id === 'daily' && dailyError" class="link" @tap="reloadDaily">重试读取</button>
      </view>
    </view>

    <view class="panel concern-tools">
      <text class="panel-head">继续了解</text>
      <NavLink v-for="item in more" :key="item.title" class="row-link concern-tool" :to="item.to">
        <AppIcon :glyph="item.glyph" />
        <view class="stack concern-tool-copy"><text>{{ item.title }}</text><text class="muted small">{{ item.description }}</text></view>
      </NavLink>
      <NavLink class="row-link concern-tool" :to="reportTarget">
        <AppIcon name="note" />
        <view class="stack concern-tool-copy"><text>{{ concern.title }}报告</text><text class="muted small">用已保存的资料生成或继续阅读自己的报告</text></view>
      </NavLink>
    </view>
  </view>
</template>

<style scoped>
.concern-guide { max-width: 860px; }
.concern-primary, .concern-tools { border-color: var(--gilt-edge); background: var(--silk-weave), #24192e; }
.concern-question { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
.concern-question-field { flex: 1; min-width: 0; }
.daily-advice { gap: 4px; }
.concern-scene { min-height: var(--control-height); }
.choice-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }
.choice-field { display: grid; gap: 4px; min-width: 0; }
.choice-field .field { width: 100%; min-width: 0; }
.choice-standard { grid-column: 1 / -1; }
.concern-tools { display: grid; gap: 5px; }
.concern-tool.row-link { justify-content: flex-start; min-height: 48px; gap: 12px; padding: 9px 0; }
.concern-tool-copy { gap: 4px; }
</style>
