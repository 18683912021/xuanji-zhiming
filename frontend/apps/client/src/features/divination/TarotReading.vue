<script setup lang="ts">
import { computed, ref } from 'vue'
import { situationAction, type Situation } from './situation'
import TarotCardDialog from './TarotCardDialog.vue'
import TarotCardArt from './TarotCardArt.vue'
import { cards, choicePosition, positionNotes, type DailyTarotText, type DrawnCard, type TarotChoices } from './tarot'

const props = defineProps<{
  situation?: Situation
  drawn: DrawnCard[]
  spread?: string
  version: string
  meanings?: string[]
  spreadReading?: string
  dailyText?: DailyTarotText
  hasDeepReading?: boolean
  compact?: boolean
  localDeck?: boolean
  choices?: TarotChoices
  criterion?: string
  action?: string
}>()
const showTopics = ref(false)
const openPosition = ref<number>()
const smallAction = computed(() => props.criterion && props.choices
  ? `给「${props.choices[0]}」和「${props.choices[1]}」各安排一次同样时长的小尝试。用「${props.criterion}」分别记下一条实际观察，再比较两边。`
  : props.action)
const rows = computed(() => props.drawn.map((card, index) => {
  const entry = cards[card.index]
  const meaning = card.meaning || props.meanings?.[index] || entry?.[card.reversed ? 2 : 1] || ''
  return {
    ...card,
    name: card.name || entry?.[0],
    orientation: card.reversed ? '逆位' : '正位',
    label: choicePosition(card.position, index, props.choices),
    number: index + 1,
    meaning,
    cue: meaning.split(/[，。；！？]/)[0],
    position_note: card.position_note || positionNotes[card.position],
  }
}))
const inspected = ref<(typeof rows.value)[number]>()
const together = computed(() => {
  if (props.spreadReading !== undefined) return props.spreadReading
  const [a, b, c] = rows.value
  if (!a || !b || !c) return ''
  switch (props.spread) {
    case 'relationship':
      return `从自己的感受开始：「${a.cue}」。把「${b.cue}」当作和对方核实的线索。下次开口时，可以用「${c.cue}」来准备第一句话。`
    case 'choices':
      return `看「${props.choices?.[0] || a.position}」时，先想想「${a.cue}」；看「${props.choices?.[1] || b.position}」时，留意「${b.cue}」。用「${c.cue}」作为共同的比较角度。`
    case 'review':
      return `回顾进展时，用「${a.cue}」找一个实例。遇到阻力时，再想想「${b.cue}」。下一步可以围绕「${c.cue}」做一次小尝试。`
    case 'timeline':
      return `回头看，「${a.cue}」和哪段经历相呼应？此刻用「${b.cue}」核对眼前的处境。若沿用目前的做法，下次回顾时再观察「${c.cue}」。`
    default:
      return ''
  }
})
</script>
<template>
  <view class="reading-list">
    <text v-if="situation" class="notice">本次采用 · {{ Object.values(situation).join(' · ') }}。{{ situationAction(situation) }}</text>
    <text v-if="criterion" class="muted small">共同标准 · {{ criterion }}</text>
    <view v-if="together && !hasDeepReading" class="tarot-thread"><text class="thread-title content-title">把三张牌连起来读</text><text>{{ together }}</text></view>
    <view v-if="smallAction && !dailyText && !hasDeepReading" class="card-basis"><text class="basis-label content-title">可试的小行动</text><text>{{ smallAction }}</text></view>
    <view v-for="card in rows" :key="card.position" class="tarot-entry" :class="{ compact }">
      <button v-if="!compact" class="reading-art" hover-class="reading-art-pressed" aria-haspopup="dialog"
        :aria-label="'查看' + card.label + '的牌面与依据'"
        @tap="inspected = card" @keydown.enter.prevent="inspected = card" @keydown.space.prevent="inspected = card">
        <TarotCardArt :index="card.index" :reversed="card.reversed" :local-deck="localDeck" decorative />
      </button>
      <view class="reading-copy">
        <text class="role-name">{{ card.label }}</text><text class="card-title content-title">{{ card.name }} · {{ card.orientation }}</text>
        <button v-if="rows.length > 1" class="basis-button" :aria-expanded="openPosition === card.number"
          @tap="openPosition = openPosition === card.number ? undefined : card.number">{{ openPosition === card.number ? '收起' : '展开' }}{{ card.label }}解读</button>
        <text v-if="rows.length === 1 || openPosition === card.number">{{ dailyText?.insight || card.meaning }}</text>
        <view v-if="dailyText" class="card-basis">
          <text class="basis-label content-title">今日小行动</text><text>{{ dailyText.action }}</text>
        </view>
        <button v-if="dailyText?.topics.length" class="basis-button" :aria-expanded="showTopics" @tap="showTopics = !showTopics">
          {{ showTopics ? '收起分项' : '展开关系、工作与自我观察' }}
        </button>
        <view v-if="showTopics && dailyText" class="card-basis">
          <view v-for="item in dailyText.topics" :key="item.title" class="reading-copy">
            <text class="basis-label content-title">{{ item.title }}</text><text>{{ item.content }}</text>
          </view>
        </view>
        <button class="basis-button" aria-haspopup="dialog" :aria-label="'查看依据 · ' + card.label"
          @keydown.enter.prevent="inspected = card" @keydown.space.prevent="inspected = card" @tap="inspected = card">查看依据</button>
      </view>
    </view>
    <TarotCardDialog v-if="inspected" :index="inspected.index" :orientation="inspected.reversed ? 'reversed' : 'upright'"
      :drawn="inspected" :version="version" :position-label="'第 ' + inspected.number + ' 牌位 · ' + inspected.label"
      :local-deck="localDeck" :return-label="'返回' + inspected.label" @close="inspected = undefined" />
  </view>
</template>
<style scoped>
.reading-list,.reading-copy,.card-basis,.tarot-thread{display:grid;gap:9px;min-width:0}
.tarot-thread,.card-basis{padding:14px 16px;border-left:2px solid #bb985f;background:#271b3459;line-height:1.7}
.thread-title,.card-title{font:600 20px/1.4 var(--serif);color:#f5dfb7}
.tarot-entry{display:grid;grid-template-columns:62px minmax(0,1fr);gap:12px 16px;padding:15px 0;border-top:1px solid #b89b643c;align-items:start}
.tarot-entry.compact{grid-template-columns:1fr;text-align:left}.basis-label{color:#ecd29f;font-weight:600}.reading-copy{line-height:1.65;overflow-wrap:anywhere}.role-name{font-size:13px;color:#d3bedb}
.tarot-entry .reading-art { display:block; width:100%; aspect-ratio:2/3; margin:0; padding:0; border:0; border-radius:5px; line-height:1; background:#100b1c; }
.reading-art::after { border:0; }
.reading-art-pressed,.reading-art:active { box-shadow:0 0 0 2px #d6b66c; filter:brightness(.86); }
.reading-art:focus-visible { outline:2px solid #e0be84; outline-offset:3px; }
.basis-button{margin:0;justify-self:start;padding:4px 12px;border:1px solid #a88b565c;border-radius:16px;background:transparent;color:#edcd91;font-size:13px;line-height:1.6}
.card-basis{grid-column:1/-1}.card-basis .link{justify-self:start}
</style>
