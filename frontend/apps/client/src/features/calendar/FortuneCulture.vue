<script setup lang="ts">
import { computed } from 'vue'
import ArtworkThumbnail from '../../components/ArtworkThumbnail.vue'
import { fortuneIcon } from '../../shared/artwork'
import type { FortuneCulture } from './fortuneReference'

const props = defineProps<{ items: FortuneCulture; zodiac?: boolean; hideCaption?: boolean }>()
const fields = computed(() => [
  { label: '幸运色', value: props.items.color, glyph: '●', color: props.items.color_hex },
  { label: '幸运花', value: props.items.flower, glyph: '❀', art: fortuneIcon('flower') },
  { label: '幸运石', value: props.items.stone, glyph: '◆', art: fortuneIcon('stone') },
  { label: '幸运数字', value: props.items.number, glyph: props.zodiac ? '№' : undefined },
].filter(item => item.value !== undefined && item.value !== ''))
</script>

<template>
  <view v-if="fields.length" class="culture" :class="{ 'culture-zodiac': zodiac }">
    <text v-if="!hideCaption" class="muted small">文化参考<text v-if="items.source"> · {{ items.source }}</text></text>
    <view class="culture-items">
      <view v-for="field in fields" :key="field.label" class="culture-item">
        <ArtworkThumbnail v-if="field.art" class="culture-art" :src="field.art" fit="contain"><text aria-hidden="true">{{ field.glyph }}</text></ArtworkThumbnail>
        <view v-else-if="zodiac && field.color" class="culture-swatch" aria-hidden="true" :style="{ backgroundColor: field.color }" />
        <text v-else-if="field.glyph" class="culture-glyph" aria-hidden="true" :style="field.color ? { color: field.color } : undefined">{{ field.glyph }}</text>
        <view><text class="muted small block">{{ field.label }}</text><text>{{ field.value }}</text></view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.culture { display:grid; gap:6px; }
.culture-items { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:6px; }
.culture-item { display:flex; align-items:center; gap:6px; min-width:0; padding:7px 9px; background:#332344; border-radius:8px; overflow-wrap:anywhere; }
.culture-art { width:26px; height:26px; flex:none; }
.culture-glyph { width:20px; flex:none; text-align:center; color:#deb77c; }
.culture-zodiac .culture-item { gap:7px; padding:8px 9px; background:linear-gradient(145deg,#3e2a47,#2b1d38); border:1px solid #a884555c; }
.culture-zodiac .culture-art { width:28px; height:28px; }
.culture-zodiac .culture-glyph { width:25px; color:#edc687; font:700 17px/1 var(--serif); }
.culture-swatch { width:22px; height:22px; flex:none; border:1px solid #e2c490a6; border-radius:50%; box-shadow:inset 0 2px 3px #ffffff5c, inset 0 -4px 8px #24162e80; }
@media (max-width:520px) { .culture-items { grid-template-columns:repeat(2,minmax(0,1fr)); } }
</style>
