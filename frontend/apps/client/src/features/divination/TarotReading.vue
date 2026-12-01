<script setup lang="ts">
import { computed, ref } from 'vue'
import TarotCardDialog from './TarotCardDialog.vue'
import TarotCardArt from './TarotCardArt.vue'
import { cards, positionNotes, tarotFamilies, tarotFamily, type DailyTarotText, type DrawnCard } from './tarot'

const props = defineProps<{
  drawn: DrawnCard[]
  spread?: string
  version: string
  meanings?: string[]
  spreadReading?: string
  dailyText?: DailyTarotText
  compact?: boolean
  localDeck?: boolean
}>()
const showTopics = ref(false)
const expanded = ref<number>()
const inspected = ref<DrawnCard>()
const rows = computed(() => props.drawn.map((card, index) => {
  const entry = cards[card.index]
  const meaning = card.meaning || props.meanings?.[index] || entry?.[card.reversed ? 2 : 1] || ''
  return {
    ...card,
    name: card.name || entry?.[0],
    orientation: card.reversed ? '逆位' : '正位',
    meaning,
    cue: meaning.split(/[，。；！？]/)[0],
    role: card.position_note || positionNotes[card.position],
    family: tarotFamilies[tarotFamily(card.index)],
    alternate: entry?.[card.reversed ? 1 : 2],
  }
}))
const together = computed(() => {
  if (props.spreadReading !== undefined) return props.spreadReading
  const [a, b, c] = rows.value
  if (!a || !b || !c) return ''
  switch (props.spread) {
    case 'relationship':
      return `从自己的感受开始：「${a.cue}」。把「${b.cue}」当作和对方核实的线索。下次开口时，可以用「${c.cue}」来准备第一句话。`
    case 'choices':
      return `看选项 A 时，先想想「${a.cue}」；看选项 B 时，留意「${b.cue}」。最后用「${c.cue}」作为共同的比较角度，给两个选项各写一个现实例子。`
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
    <view v-if="together" class="tarot-thread"><text class="thread-title">把三张牌连起来读</text><text>{{ together }}</text></view>
    <view v-for="(card,i) in rows" :key="card.position" class="tarot-entry" :class="{ compact }">
      <view v-if="!compact" class="reading-art"><TarotCardArt :index="card.index" :reversed="card.reversed" :local-deck="localDeck" decorative /></view>
      <view class="reading-copy">
        <text class="role-name">{{ card.position }}</text><text class="card-title">{{ card.name }} · {{ card.orientation }}</text>
        <text>{{ dailyText?.insight || card.meaning }}</text>
        <view v-if="dailyText" class="card-basis">
          <text class="basis-label">今日小行动</text><text>{{ dailyText.action }}</text>
        </view>
        <button v-if="dailyText?.topics.length" class="basis-button" :aria-expanded="showTopics" @tap="showTopics = !showTopics">
          {{ showTopics ? '收起分项' : '展开关系、工作与自我观察' }}
        </button>
        <view v-if="showTopics && dailyText" class="card-basis">
          <view v-for="item in dailyText.topics" :key="item.title" class="reading-copy">
            <text class="basis-label">{{ item.title }}</text><text>{{ item.content }}</text>
          </view>
          <text class="muted small">{{ dailyText.version }}</text>
        </view>
        <button class="basis-button" :aria-expanded="expanded===i" @tap="expanded=expanded===i ? undefined : i">{{ expanded===i ? '收起依据' : '查看解读依据' }}</button>
      </view>
      <view v-if="expanded===i" class="card-basis">
        <text><text class="basis-label">牌位</text>　{{ card.position }}。{{ card.role }}</text>
        <text><text class="basis-label">取义</text>　{{ card.family }} · {{ card.name }} · {{ card.orientation }}。{{ card.meaning }}</text>
        <text v-if="card.alternate"><text class="basis-label">图鉴对照</text>　同一张牌的{{ card.reversed ? '正位' : '逆位' }}关注的是「{{ card.alternate }}」</text>
        <text class="muted small">本次记录 · {{ version }}</text>
        <button class="link" aria-haspopup="dialog" role="button" tabindex="0" @keydown.enter.prevent="inspected = card" @keydown.space.prevent="inspected = card" @tap="inspected = card">对照这张牌的正逆位</button>
      </view>
    </view>
    <TarotCardDialog v-if="inspected" :index="inspected.index" :orientation="inspected.reversed ? 'reversed' : 'upright'" :local-deck="localDeck" return-label="返回解读" @close="inspected = undefined" />
  </view>
</template>
<style scoped>
.reading-list,.reading-copy,.card-basis,.tarot-thread{display:grid;gap:9px;min-width:0}
.tarot-thread,.card-basis{padding:14px 16px;border-left:2px solid #bb985f;background:#271b3459;line-height:1.7}
.thread-title,.card-title{font:600 20px/1.4 var(--serif);color:#f5dfb7}
.tarot-entry{display:grid;grid-template-columns:62px minmax(0,1fr);gap:12px 16px;padding:15px 0;border-top:1px solid #b89b643c;align-items:start}
.tarot-entry.compact{grid-template-columns:1fr;text-align:left}.basis-label{color:#ecd29f;font-weight:600}.reading-art{width:100%;aspect-ratio:2/3}.reading-copy{line-height:1.65}.role-name{font-size:13px;color:#d3bedb}
.basis-button{margin:0;justify-self:start;padding:4px 12px;border:1px solid #a88b565c;border-radius:16px;background:transparent;color:#edcd91;font-size:13px;line-height:1.6}
.card-basis{grid-column:1/-1}.card-basis .link{justify-self:start}
</style>
