<script setup lang="ts">
import type { Zodiac } from './zodiac'

defineProps<{ sign: Zodiac; small?: boolean; contrast?: boolean }>()
const elements: Record<string, string> = { 火: 'fire', 土: 'earth', 风: 'air', 水: 'water' }
</script>
<template>
  <view class="zodiac-badge" :class="[elements[sign.element], { small, contrast }]" aria-hidden="true">
    <text>{{ sign.glyph.replace(/[\uFE0E\uFE0F]/g, '') + '\uFE0E' }}</text>
  </view>
</template>
<style scoped>
.zodiac-badge {
  place-items: center; display: grid; flex: 0 0 auto; position: relative;
  width: 70px; height: 70px; border-radius: 50%; color: #f8deb0;
  border: 1px solid #c99c5fb0; font: 400 36px/1 "Times New Roman", serif;
  background: radial-gradient(circle at 35% 26%, var(--badge-light, #674452), #271a32 71%);
  box-shadow: inset 0 1px #f9d69882, 0 4px 10px #0c061778; text-shadow: 0 2px 2px #120a1e;
}
.zodiac-badge::after { position: absolute; inset: 5px; border: 1px solid #e2bd7642; border-radius: 50%; content: ''; }
.zodiac-badge.small { width: 46px; height: 46px; font-size: 25px; }
.zodiac-badge.contrast { width: 35px; height: 35px; color: #fff1c9; font-size: 24px; border-color: #dcb97c; background: #291a36; }
.zodiac-badge.contrast::after { inset: 3px; }
.zodiac-badge.fire { --badge-light: #744450; }
.zodiac-badge.earth { --badge-light: #72604c; }
.zodiac-badge.air { --badge-light: #565778; }
.zodiac-badge.water { --badge-light: #445d72; }
</style>
