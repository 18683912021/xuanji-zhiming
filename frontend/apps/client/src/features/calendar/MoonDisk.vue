<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ illumination: number; elongation: number }>()
const waxing = computed(() => props.elongation < 180)
const bright = computed(() => props.illumination >= .5)
const width = computed(() => Math.abs(2 * props.illumination - 1) * 100 + '%')
</script>

<template>
  <view class="moon-disk" aria-hidden="true" :class="{ waning: !waxing }">
    <view class="moon-ellipse" :class="{ bright }" :style="{ width }" />
  </view>
</template>

<style scoped>
.moon-disk {
  --lit: #f3d998; --dark: #2c2240;
  position: relative; width: 64px; aspect-ratio: 1; flex: none; overflow: hidden; border-radius: 50%;
  background: linear-gradient(90deg, var(--dark) 50%, var(--lit) 50%);
  border: 1px solid #e5cb935e; box-shadow: 0 0 20px #d6b66c23;
}
.moon-disk.waning { transform: scaleX(-1); }
.moon-ellipse { position: absolute; height: 100%; left: 50%; transform: translateX(-50%); border-radius: 50%; background: var(--dark); }
.moon-ellipse.bright { background: var(--lit); }
</style>
