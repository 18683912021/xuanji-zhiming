<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import TarotCardArt from './TarotCardArt.vue'
import { cardPractice, cards, tarotFamilies, tarotFamily, tarotVersion, type DrawnCard } from './tarot'

const props = defineProps<{
  index: number; orientation?: string; returnLabel: string; localDeck?: boolean
  drawn?: DrawnCard; version?: string; positionLabel?: string
}>()
defineEmits<{ close: [] }>()
const directions = [{ id: 'upright', name: '正位' }, { id: 'reversed', name: '逆位' }]
const selected = ref('upright')
watch(() => [props.index, props.orientation], () => {
  selected.value = props.orientation === 'reversed' ? 'reversed' : 'upright'
}, { immediate: true })
const reversed = computed(() => selected.value === 'reversed')
const fromRecord = computed(() => !!props.drawn && reversed.value === props.drawn.reversed)
const meaning = computed(() => (fromRecord.value && props.drawn?.meaning) || cards[props.index]?.[reversed.value ? 2 : 1])
const application = computed(() => cardPractice(props.index, reversed.value))
</script>

<template>
  <DetailDialog v-if="cards[index]" :title="drawn?.name || cards[index]![0]!" :category="positionLabel || '塔罗牌义 · ' + tarotFamilies[tarotFamily(index)]" :return-label="returnLabel" @close="$emit('close')">
    <view class="meaning-layout">
      <view class="meaning-art">
        <TarotCardArt :index="index" :reversed="reversed" :local-deck="localDeck" />
      </view>
      <view class="meaning-copy">
        <view class="chips" aria-label="解读方向">
          <button v-for="d in directions" :key="d.id" class="chip" :class="{ selected: selected === d.id }"
            :aria-pressed="selected === d.id" @tap="selected = d.id">{{ d.name }}{{ orientation === d.id ? ' · 本次抽到' : '' }}</button>
        </view>
        <view class="meaning-row" :class="{ 'drawn-direction': fromRecord }">
          <text v-if="fromRecord && drawn?.position_note" class="meaning-label">{{ drawn.position_note }}</text>
          <text>{{ meaning }}</text>
          <text v-if="!fromRecord" class="muted small">{{ application?.theme }} · {{ application?.action }}</text>
        </view>
        <text v-if="application" class="muted small">{{ application.limit }}</text>
        <text class="meaning-version">{{ fromRecord ? '本次抽取' : '玄机知命牌义库' }} · {{ fromRecord ? version || tarotVersion : tarotVersion }}</text>
      </view>
    </view>
  </DetailDialog>
</template>
<style scoped>
.meaning-layout {
  display: grid;
  grid-template-columns: minmax(105px, 200px) minmax(0, 1fr);
  gap: 30px;
  align-items: center;
}
.meaning-art {
  padding: 10px;
  border: 1px solid #ba925c66;
  border-radius: 8px;
  background: radial-gradient(ellipse at 40% 5%, #39253a, #18111f 82%);
  box-shadow: inset 0 2px 8px #0c0816b3, 0 1px #eac89036;
}
.meaning-copy, .meaning-row { display: grid; gap: 6px; }
.meaning-copy { gap: 12px; }
.meaning-row {
  padding: 10px 12px 11px;
  border-bottom: 1px solid #c5a17635;
  color: #efe4ef;
  line-height: 1.7;
}
.meaning-label { font: 650 19px/1.35 var(--serif); letter-spacing: .06em; color: #efcf94; }
.drawn-direction { border-bottom-color: #dfb47b88; background: linear-gradient(95deg, #ab7b5230, transparent); }
.meaning-version { padding-inline: 12px; color: #c7b7ca; font-size: 12px; }
@media (max-width: 767px) {
  .meaning-layout { grid-template-columns: minmax(74px, .46fr) minmax(0, 1fr); gap: 13px; align-items: start; }
  .meaning-art { padding: 5px; }
  .meaning-row { padding: 3px 5px 7px; }
  .meaning-label { font-size: 16px; }
  .meaning-version { padding-inline: 5px; }
}
</style>
