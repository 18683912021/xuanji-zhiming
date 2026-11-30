<script setup lang="ts">
import DetailDialog from '../../components/DetailDialog.vue'
import TarotCardArt from './TarotCardArt.vue'
import { cards, tarotFamilies, tarotFamily, tarotVersion } from './tarot'

defineProps<{ index: number; orientation?: string; returnLabel: string }>()
defineEmits<{ close: [] }>()
const directions = [{ id: 'upright', name: '正位', field: 1 }, { id: 'reversed', name: '逆位', field: 2 }]
</script>

<template>
  <DetailDialog v-if="cards[index]" :title="cards[index]![0]!" :category="'塔罗牌义 · ' + tarotFamilies[tarotFamily(index)]" :return-label="returnLabel" @close="$emit('close')">
    <view class="meaning-layout">
      <TarotCardArt :index="index" :reversed="orientation === 'reversed'" />
      <view class="meaning-copy">
        <view v-for="d in directions" :key="d.id" class="meaning-row" :class="{ 'drawn-direction': orientation === d.id }">
          <text class="meaning-label">{{ d.name }}{{ orientation === d.id ? ' · 本次抽到' : '' }}</text>
          <text>{{ cards[index]![d.field] }}</text>
        </view>
        <text class="muted small">玄机知命牌义库 · {{ tarotVersion }}</text>
      </view>
    </view>
  </DetailDialog>
</template>
<style scoped>
.meaning-layout { display: grid; grid-template-columns: minmax(95px, .6fr) minmax(0,1fr); gap: 22px; align-items: center; }
.meaning-copy,.meaning-row { display: grid; gap: 8px; line-height: 1.65; }
.meaning-copy { gap: 13px; }
.meaning-row { border-left: 2px solid #b2905e66; padding-left: 12px; }
.meaning-label { font-weight: 650; color: #efcd92; }
.drawn-direction { border-color: #e9bb77; }
@media (max-width: 767px) {
  .meaning-layout { grid-template-columns: minmax(80px,.46fr) minmax(0,1fr); gap: 14px; align-items: start; }
}
</style>
