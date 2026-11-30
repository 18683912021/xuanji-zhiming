<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

const artwork = ref('/static/mp-weixin/bazi.jpg')
// #ifdef H5
function resize() {
  artwork.value = uni.getWindowInfo().windowWidth < 768
    ? '/static/h5/bazi/mobile.webp'
    : '/static/h5/bazi/desktop.webp'
}
resize()
onMounted(() => uni.onWindowResize?.(resize))
onBeforeUnmount(() => uni.offWindowResize?.(resize))
// #endif
</script>

<template>
  <view class="bazi-backdrop">
    <image class="bazi-landscape" :src="artwork" mode="aspectFill" />
    <view class="bazi-shading" />
  </view>
</template>

<style scoped>
.bazi-backdrop,
.bazi-landscape,
.bazi-shading {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}
.bazi-shading {
  background: linear-gradient(90deg, #100b1c51, transparent 68%),
    linear-gradient(0deg, #100b1c64, transparent 65%);
}
@media (max-width: 767px) {
  .bazi-shading {
    background: linear-gradient(90deg, #100b1c78, transparent 94%),
      linear-gradient(0deg, #100b1c5c, transparent 80%);
  }
}
</style>
