<script setup lang="ts">
import SceneImage from '../../components/SceneImage.vue'
</script>

<template>
  <view class="explore-backdrop">
    <view class="explore-landscape"><SceneImage scene="explore" /></view>
    <view class="explore-horizon-fade" />
  </view>
</template>

<style scoped>
.explore-backdrop,
.explore-landscape,
.explore-horizon-fade {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}
.explore-horizon-fade {
  background:
    linear-gradient(90deg, #100b1c30, #100b1c18 43%, transparent 66%),
    linear-gradient(0deg, #100b1c61, transparent 51%);
}
@media (max-width: 767px) {
  .explore-horizon-fade {
    background:
      linear-gradient(90deg, #100b1c87, #100b1c22 66%, transparent),
      linear-gradient(0deg, #100b1c87, transparent 53%);
  }
}
</style>
