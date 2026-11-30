<script setup lang="ts">
import { ref } from 'vue'
import { mobileArtworkMedia, scenes, type Scene } from '../shared/artwork'

defineOptions({ options: { virtualHost: true } })
defineProps<{ scene: Scene }>()
const failed = ref(false)
</script>

<template>
  <view class="scene-image" aria-hidden="true">
    <!-- #ifdef H5 -->
    <picture class="scene-image-fill">
      <source :media="mobileArtworkMedia(scene)" :srcset="scenes[scene].mobile" />
      <img class="scene-image-fill" :class="{ 'image-unavailable': failed }" :src="scenes[scene].desktop" alt=""
        @load="failed = false" @error="failed = true" />
    </picture>
    <!-- #endif -->
    <!-- #ifdef MP-WEIXIN -->
    <image v-if="!failed" class="scene-image-fill" :src="scenes[scene].miniProgram" mode="aspectFill"
      :webp="scenes[scene].miniProgram.endsWith('.webp')" @error="failed = true" />
    <!-- #endif -->
  </view>
</template>

<style scoped>
.scene-image { display: block; width: 100%; height: 100%; overflow: hidden; pointer-events: none; }
.scene-image-fill { display: block; width: 100%; height: 100%; object-fit: cover; }
.image-unavailable { opacity: 0; }
</style>
