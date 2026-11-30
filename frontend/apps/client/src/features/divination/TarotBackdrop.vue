<script setup lang="ts">
import SceneImage from '../../components/SceneImage.vue'
</script>

<template>
  <view class="tarot-scenery">
    <view class="salon-landscape"><SceneImage scene="tarot" /></view>
  </view>
</template>

<style scoped>
.tarot-scenery, .salon-landscape { position: absolute; inset: 0; width: 100%; height: 100%; }
.tarot-scenery::after { content: ''; position: absolute; inset: 0; background: linear-gradient(180deg, #120a1c22, #120a1c04 52%, #120a1c49); }
</style>
