<script setup lang="ts">
import type { Zodiac } from './zodiac'

defineProps<{ sign: Zodiac; small?: boolean; contrast?: boolean }>()
const elements: Record<string, string> = { 火: 'fire', 土: 'earth', 风: 'air', 水: 'water' }
const emblems: Record<string, string> = {
  aries: 'polygon(50% 0, 93% 25%, 93% 75%, 50% 100%, 7% 75%, 7% 25%)',
  taurus: 'polygon(15% 10%, 85% 10%, 100% 42%, 83% 88%, 50% 100%, 17% 88%, 0 42%)',
  gemini: 'polygon(0 18%, 100% 18%, 100% 36%, 86% 50%, 100% 64%, 100% 82%, 0 82%, 0 64%, 14% 50%, 0 36%)',
  cancer: 'ellipse(49% 39% at 50% 50%)',
  leo: 'polygon(50% 0, 63% 15%, 82% 10%, 85% 31%, 100% 50%, 85% 69%, 82% 90%, 63% 85%, 50% 100%, 37% 85%, 18% 90%, 15% 69%, 0 50%, 15% 31%, 18% 10%, 37% 15%)',
  virgo: 'polygon(50% 0, 92% 18%, 78% 72%, 50% 100%, 22% 72%, 8% 18%)',
  libra: 'polygon(50% 0, 100% 32%, 94% 66%, 75% 94%, 25% 94%, 6% 66%, 0 32%)',
  scorpio: 'polygon(50% 0, 90% 12%, 98% 40%, 80% 79%, 50% 100%, 20% 79%, 2% 40%, 10% 12%)',
  sagittarius: 'polygon(50% 0, 100% 50%, 50% 100%, 0 50%)',
  capricorn: 'polygon(33% 3%, 67% 3%, 97% 33%, 97% 67%, 67% 97%, 33% 97%, 3% 67%, 3% 33%)',
  aquarius: 'polygon(0 28%, 25% 8%, 50% 21%, 75% 8%, 100% 28%, 100% 72%, 75% 92%, 50% 79%, 25% 92%, 0 72%)',
  pisces: 'ellipse(40% 48% at 50% 50%)',
}
</script>
<template>
  <view class="zodiac-badge" :class="[elements[sign.element], { small, contrast }]" aria-hidden="true">
    <view class="emblem" :style="{ clipPath: emblems[sign.id] }" />
    <text class="emblem-symbol">{{ sign.glyph.replace(/[\uFE0E\uFE0F]/g, '') + '\uFE0E' }}</text>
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
.emblem { position: absolute; inset: 10%; background: linear-gradient(155deg, #ebc67d76, #e6bb6a24 52%, #9b6b4936); }
.emblem-symbol { position: relative; z-index: 1; }
.zodiac-badge.small { width: 46px; height: 46px; font-size: 25px; }
.zodiac-badge.contrast { width: 35px; height: 35px; color: #fff1c9; font-size: 24px; border-color: #dcb97c; background: #291a36; }
.zodiac-badge.contrast::after { inset: 3px; }
.zodiac-badge.fire { --badge-light: #744450; }
.zodiac-badge.earth { --badge-light: #72604c; }
.zodiac-badge.air { --badge-light: #565778; }
.zodiac-badge.water { --badge-light: #445d72; }
</style>
