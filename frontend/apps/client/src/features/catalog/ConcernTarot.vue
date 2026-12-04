<script setup lang="ts">
import { computed, shallowRef, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import ArtworkThumbnail from '../../components/ArtworkThumbnail.vue'
import NavLink from '../../components/NavLink.vue'
import { refreshBirthProfiles, savedProfiles } from '../account/state'
import { todayClock } from '../calendar/todayClock'
import { sampleProfiles } from '../charts/study'
import { comparisonDraft, defaultComparison, type ChoiceComparison } from '../divination/choiceComparison'
import { useDailyTarot } from '../divination/dailyTarot'
import { personalityDraft } from '../divination/personality'
import { loadReadingSummaries, readings, type Reading } from '../divination/records'
import { dailyTarotText } from '../divination/tarot'
import { identity, live, restoreIdentity } from '../../shared/api'
import { reportArtwork } from '../../shared/artwork'
import { destination, type Destination, type Query } from '../../shared/navigation'
import { displayDate, localStore } from '../../shared/storage'
import { findConcern } from './concerns'

const props = defineProps<{ id: string; activation?: number }>()
const concern = computed(() => findConcern(props.id)!)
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
const samplePair = { sample: '1', id: sampleProfiles[0]!.id, second: sampleProfiles[1]!.id }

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
    if (query.chapter === 'relations') {
      if (props.id === 'relationships') query.scene = scene.state.value
      if (!query.sample && savedProfiles.value.length < 2) Object.assign(query, samplePair)
    } else if (!savedProfiles.value.length) query.sample = '1'
  }
  if (to.section === 'charts' && to.view === 'astro' && !savedProfiles.value.length) query.sample = '1'
  return destination(to.section, to.view, query)
}

const primary = computed(() => {
  const action = concern.value.actions[0]!
  if (props.id === 'daily') return { ...action, title: dailyAction.value, to: target(action.to) }
  if (props.id === 'self') return quiz.value
    ? { ...action, title: '回看上次测验', description: quiz.value.summary, to: target(destination('account', 'result', { id: quiz.value.id })) }
    : { ...action, title: quizAction.value, to: target(action.to) }
  const to = target(action.to)
  return {
    ...action, to, title: props.id === 'relationships' && to.query?.sample === '1' ? '看公开相处例子' : action.title,
  }
})
const more = computed(() => {
  const tools = concern.value.actions.slice(1).map(action => ({
    ...action, to: target(action.to),
    title: action.to.query?.chapter === 'relations' && savedProfiles.value.length < 2 ? '看八字合盘例子' : action.title,
  }))
  if (props.id === 'relationships' && savedProfiles.value.length >= 2) {
    tools.unshift({
      title: '看公开双人例子', description: '用合成档案看这个场景下的双向线索。', glyph: '◎',
      to: target(concern.value.actions[0]!.to, samplePair),
    })
  }
  if (props.id === 'self' && quiz.value) {
    const action = concern.value.actions[0]!
    tools.unshift({ ...action, title: quizAction.value, to: target(action.to) })
  }
  return tools
})
const reportTarget = computed(() => target(destination('ai', 'preview', { id: concern.value.report })))
</script>

<template>
  <view class="stack concern-guide">
    <view class="panel stack concern-primary">
      <view class="concern-question">
        <view class="stack concern-question-copy">
          <text class="panel-head">{{ concern.question }}</text>
          <template v-if="id === 'daily' && dailyRecord">
            <text class="gold">{{ displayDate(day) }} · {{ dailyRecord.summary }}</text>
            <text v-if="dailyAdvice">{{ dailyAdvice }}</text>
          </template>
          <text v-else>{{ concern.guidance }}</text>
        </view>
        <ArtworkThumbnail :src="reportArtwork(concern.id)" eager>
          <AppIcon :glyph="concern.glyph" />
        </ArtworkThumbnail>
      </view>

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
        <NavLink class="btn primary concern-start" :to="primary.to">{{ primary.title }}</NavLink>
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
        <view class="stack concern-tool-copy"><text>看{{ concern.title }}报告样例</text><text class="muted small">打开一份可以直接阅读的主题样例</text></view>
      </NavLink>
    </view>
  </view>
</template>

<style scoped>
.concern-guide { max-width: 860px; }
.concern-primary, .concern-tools { border-color: var(--gilt-edge); background: var(--silk-weave), #24192e; }
.concern-question { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
.concern-question-copy { min-width: 0; gap: 8px; line-height: 1.55; }
.concern-question-copy .panel-head { font: 650 clamp(20px, 2.2vw, 29px)/1.35 var(--serif); color: #fff0d7; }
.concern-scene { min-height: var(--control-height); }
.choice-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }
.choice-field { display: grid; gap: 4px; min-width: 0; }
.choice-field .field { width: 100%; min-width: 0; }
.choice-standard { grid-column: 1 / -1; }
.concern-tools { display: grid; gap: 5px; }
.concern-tool.row-link { justify-content: flex-start; min-height: 48px; gap: 12px; padding: 9px 0; }
.concern-tool-copy { gap: 4px; }
</style>
