<script setup lang="ts">
import { computed, ref } from 'vue'
import ResultCardFrame from '../../components/ResultCardFrame.vue'
import BookPage from './BookPage.vue'
import DiceBoard from './DiceBoard.vue'
import LiuyaoBoard from './LiuyaoBoard.vue'
import LiuyaoEvidence from './LiuyaoEvidence.vue'
import OracleSlip from './OracleSlip.vue'
import ReadingEvidence from './ReadingEvidence.vue'
import { displayDate } from '../../shared/storage'
import { diceFaces } from './lightDraw'
import { basicLiuyao, yaoNames } from './liuyao'
import type { Reading } from './records'

const props = defineProps<{ reading: Reading; questionAtSide?: boolean }>()
const expanded = ref(false)
const liuyao = computed(() => props.reading.liuyao ||
  (props.reading.kind === 'liuyao' && props.reading.lines ? basicLiuyao(props.reading.lines) : undefined))
const movingNames = computed(() => liuyao.value?.moving.map(position => yaoNames[position - 1]).filter(Boolean).join('、'))
const dice = computed(() => props.reading.dice ? diceFaces(props.reading.dice) : [])
const titles: Record<string, string> = { liuyao: '六爻卦象', dice: '本次星骰', oracle: '本次签文', book: '答案之书' }
const title = computed(() => titles[props.reading.kind] || props.reading.title)
const suggestion = computed(() => {
  if (liuyao.value) return movingNames.value ? '可以从动爻入手，写下一项你能核实的变化。' : '可以先核实眼前已知条件，再决定下一步。'
  if (dice.value.length === 3) return '从' + dice.value[2]?.label + '所对应的生活场景里，找一件可以回应原问题的小事。'
  if (props.reading.kind === 'book') return props.reading.sections[0]?.content || '想一想这句话让你想到的第一件可尝试的事。'
  return ''
})
</script>

<template>
  <ResultCardFrame :title="title" :date="displayDate(reading.date) + (reading.online ? '' : ' · 本机记录')" full>
    <view v-if="liuyao" class="stack">
      <text class="cast-result-name">本卦 {{ liuyao.hexagram }}<text v-if="liuyao.changedHexagram"> · 变卦 {{ liuyao.changedHexagram }}</text></text>
      <text class="gold">{{ movingNames ? '动爻 · ' + movingNames : '静卦 · 无动爻' }}</text>
    </view>
    <DiceBoard v-else-if="reading.dice" :result="reading.dice" />
    <BookPage v-else-if="reading.kind === 'book'" :text="reading.summary" :entry-id="reading.book?.entryId" />
    <OracleSlip v-else-if="reading.oracle" :result="reading.oracle" :sample="!reading.online" />
    <view v-else class="stack">
      <text class="cast-result-name">{{ reading.summary }}</text>
      <text v-for="part in reading.sections" :key="part.title">{{ part.content }}</text>
    </view>

    <view v-if="reading.topic" class="cast-saved-question" :class="{ 'question-at-side': questionAtSide }">
      <text class="gold small">原问题</text><text>{{ reading.topic }}</text>
    </view>
    <text v-if="suggestion" class="notice cast-suggestion">{{ suggestion }}</text>

    <button v-if="liuyao || dice.length" class="btn cast-evidence" :aria-expanded="expanded" @tap="expanded = !expanded">
      {{ expanded ? '收起依据' : liuyao ? '展开六爻与纳甲依据' : '查看三面解读' }}
    </button>
    <view v-if="expanded && liuyao" class="stack">
      <text class="muted small">{{ liuyao.method === 'manual' ? '手动录入' : liuyao.coins?.length ? '三钱模拟' : '按原记录回看' }} · 由初爻到上爻录入</text>
      <LiuyaoBoard :lines="liuyao.lines" :coins="liuyao.coins" :result="liuyao" />
      <LiuyaoEvidence v-if="liuyao.analysis" :chart="liuyao.analysis" :coins="liuyao.coins" />
      <text v-else class="muted small">当前记录保留本卦、变卦和动爻。服务端新卦可查纳甲与排盘口径。</text>
    </view>
    <view v-else-if="expanded && dice.length" class="stack">
      <view v-for="part in reading.sections" :key="part.title" class="stack">
        <text class="gold">{{ part.title }}</text><text>{{ part.content }}</text>
      </view>
    </view>

    <view class="actions"><ReadingEvidence :key="reading.id" :reading="reading" /><slot /></view>
  </ResultCardFrame>
</template>

<style scoped>
.cast-result-name { color: #f4d8a2; font: 700 clamp(23px, 4vw, 34px)/1.32 var(--serif); }
.cast-saved-question { display: grid; gap: 3px; padding: 8px 0; overflow-wrap: anywhere; white-space: pre-wrap; }
.cast-evidence { justify-self: start; }
.cast-suggestion { margin: 0; }
@media (min-width: 768px) { .cast-saved-question.question-at-side { display: none; } }
</style>
