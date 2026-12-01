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
import { basicLiuyao, castMethodLabel, isYin, yaoLabels, yaoNames } from './liuyao'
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
  const chart = liuyao.value
  if (chart) {
    const position = chart.moving[0]
    const yao = position && chart.lines[position - 1]
    if (yao) {
      return yaoNames[position - 1] + '为' + yaoLabels[yao] + '（' + yao + '），变卦中转为' +
        (isYin(yao) ? '阳' : '阴') + '。写下一项可以核对的变化。'
    }
    return '六爻阴阳保持不变。先记下一项已经确定的条件，再想下一步。'
  }
  const [planet, sign, house] = dice.value
  if (planet && sign && house) {
    const theme = planet.meaning.split('。')[0]
    const scene = house.meaning.split('。')[0]
    return '把「' + theme + '」放在「' + scene + '」中试一次：' + sign.meaning
  }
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
    <BookPage v-else-if="reading.kind === 'book'" :text="reading.summary" :entry-id="reading.book?.entryId"
      :version="reading.book?.contentVersion || reading.version" />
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
      <text class="muted small">{{ castMethodLabel(liuyao) }} · 由初爻到上爻录入</text>
      <LiuyaoBoard :lines="liuyao.lines" :coins="liuyao.coins" :result="liuyao" />
      <LiuyaoEvidence v-if="liuyao.analysis" :chart="liuyao.analysis" :coins="liuyao.coins" expanded />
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
