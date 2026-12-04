<script setup lang="ts">
import { timeZoneLabel } from '../../shared/beijingTime'
import InterpretationPanel from './InterpretationPanel.vue'
import { computed, ref } from 'vue'
import { situationAction } from './situation'
import ResultCardFrame from '../../components/ResultCardFrame.vue'
import BookPage from './BookPage.vue'
import DiceBoard from './DiceBoard.vue'
import LiuyaoBoard from './LiuyaoBoard.vue'
import LiuyaoEvidence from './LiuyaoEvidence.vue'
import OracleSlip from './OracleSlip.vue'
import ReadingEvidence from './ReadingEvidence.vue'
import ResultQuestion from '../ai/ResultQuestion.vue'
import { displayDate } from '../../shared/storage'
import { diceFaces } from './lightDraw'
import { basicLiuyao, castMethodLabel, yaoNames } from './liuyao'
import type { Reading } from './records'

const props = defineProps<{ reading: Reading; questionAtSide?: boolean }>()
const expanded = ref(false)
const liuyao = computed(() => props.reading.liuyao ||
  (props.reading.kind === 'liuyao' && props.reading.lines ? basicLiuyao(props.reading.lines) : undefined))
const castTime = computed(() => {
  const time = liuyao.value?.analysis?.time
  const local = time?.local || props.reading.snapshot?.configuration.cast_time
  return local ? local.slice(0, 19).replace('T', ' ') : undefined
})
const movingNames = computed(() => liuyao.value?.moving.map(position => yaoNames[position - 1]).filter(Boolean).join('、'))
const dice = computed(() => props.reading.dice ? diceFaces(props.reading.dice) : [])
const titles: Record<string, string> = { liuyao: '六爻卦象', dice: '本次星骰', oracle: '本次签文', book: '答案之书' }
const title = computed(() => titles[props.reading.kind] || props.reading.title)
</script>

<template>
  <ResultCardFrame :title="title" :date="displayDate(reading.date) + (reading.online ? '' : ' · 本机记录')" full>
    <view v-if="liuyao" class="stack">
      <text class="cast-result-name content-title">本卦 {{ liuyao.hexagram }}<text v-if="liuyao.changedHexagram"> · 变卦 {{ liuyao.changedHexagram }}</text></text>
      <text v-if="castTime" class="muted small">起卦时间 · {{ castTime }} <text v-if="liuyao.analysis?.time.timezone || reading.snapshot?.configuration.timezone">（{{ timeZoneLabel(liuyao.analysis?.time.timezone || reading.snapshot?.configuration.timezone) }}）</text></text>
      <text class="gold">{{ movingNames ? '动爻 · ' + movingNames : '静卦 · 无动爻' }}</text>
    </view>
    <DiceBoard v-else-if="reading.dice" :result="reading.dice" />
    <BookPage v-else-if="reading.kind === 'book'" :text="reading.summary" :entry-id="reading.book?.entryId"
      :version="reading.book?.contentVersion || reading.version" />
    <OracleSlip v-else-if="reading.oracle" :result="reading.oracle" :sample="!reading.online" />
    <view v-else class="stack">
      <text class="cast-result-name content-title">{{ reading.summary }}</text>
      <text v-for="part in reading.sections" :key="part.title">{{ part.content }}</text>
    </view>

    <InterpretationPanel :reading="reading" label="查看依据" :button-only="reading.kind === 'book'">
      <template #actions>
        <ResultQuestion v-if="reading.online" :reading-id="reading.id" role-id="diviner" :scope="title" />
      </template>
      <template #evidence>
        <button v-if="liuyao || dice.length" class="btn cast-evidence" :aria-expanded="expanded" @tap="expanded = !expanded">
          {{ expanded ? '收起计算细节' : liuyao ? '六爻与纳甲细节' : '三个骰面的释义' }}
        </button>
        <view v-if="expanded && liuyao" class="stack">
          <text class="muted small">{{ castMethodLabel(liuyao) }} · 从最下面的初爻向上记录</text>
          <LiuyaoBoard :lines="liuyao.lines" :coins="liuyao.coins" :result="liuyao" />
          <LiuyaoEvidence v-if="liuyao.analysis" :chart="liuyao.analysis" :coins="liuyao.coins" expanded />
        </view>
        <view v-else-if="expanded && dice.length" class="stack">
          <view v-for="part in reading.sections" :key="part.title" class="stack">
            <text class="gold content-title">{{ part.title }}</text><text>{{ part.content }}</text>
          </view>
        </view>
        <ReadingEvidence :key="reading.id" :reading="reading" />
      </template>
    </InterpretationPanel>
    <view v-if="reading.topic" class="cast-saved-question" :class="{ 'question-at-side': questionAtSide }">
      <text class="gold small">原问题</text><text>{{ reading.topic }}</text>
    </view>
    <text v-if="reading.situation" class="notice">本次采用 · {{ Object.values(reading.situation).join(' · ') }}。{{ situationAction(reading.situation) }}</text>

    <view v-if="$slots.default" class="actions"><slot /></view>
  </ResultCardFrame>
</template>

<style scoped>
.cast-result-name { color: #f4d8a2; font: 700 clamp(23px, 4vw, 34px)/1.32 var(--serif); }
.cast-saved-question { display: grid; gap: 3px; padding: 8px 0; overflow-wrap: anywhere; white-space: pre-wrap; }
.cast-evidence { justify-self: start; }
.cast-suggestion { margin: 0; }
@media (min-width: 768px) { .cast-saved-question.question-at-side { display: none; } }
</style>
