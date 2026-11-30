<script setup lang="ts">
import SceneImage from '../../components/SceneImage.vue'
</script>

<template>
  <view class="bazi-backdrop">
    <view class="bazi-landscape"><SceneImage scene="bazi" /></view>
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
