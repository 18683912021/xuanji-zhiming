<script setup lang="ts">
import DetailDialog from '../../components/DetailDialog.vue'
import TarotCardArt from './TarotCardArt.vue'
import { cards, tarotFamilies, tarotFamily, tarotVersion } from './tarot'

defineProps<{ index: number; orientation?: string; returnLabel: string; localDeck?: boolean }>()
defineEmits<{ close: [] }>()
const directions = [{ id: 'upright', name: '正位', field: 1 }, { id: 'reversed', name: '逆位', field: 2 }]
</script>

<template>
  <DetailDialog v-if="cards[index]" :title="cards[index]![0]!" :category="'塔罗牌义 · ' + tarotFamilies[tarotFamily(index)]" :return-label="returnLabel" @close="$emit('close')">
    <view class="meaning-layout">
      <view class="meaning-art">
        <TarotCardArt :index="index" :reversed="orientation === 'reversed'" :local-deck="localDeck" />
      </view>
      <view class="meaning-copy">
        <view v-for="d in directions" :key="d.id" class="meaning-row" :class="{ 'drawn-direction': orientation === d.id }">
          <text class="meaning-label">{{ d.name }}{{ orientation === d.id ? ' · 本次抽到' : '' }}</text>
          <text>{{ cards[index]![d.field] }}</text>
        </view>
        <text class="meaning-version">玄机知命牌义库 · {{ tarotVersion }}</text>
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
