<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { miniSceneArtwork, mobileArtworkMedia, scenes, type Scene } from '../shared/artwork'

defineOptions({ options: { virtualHost: true } })
const props = defineProps<{ scene: Scene; priority?: boolean; lazy?: boolean; savedResult?: boolean }>()
const state = ref<'loading' | 'ready' | 'failed'>('loading')
watch([() => props.scene, () => props.savedResult], () => { state.value = 'loading' })
// #ifdef MP-WEIXIN
const miniSource = computed(() => miniSceneArtwork(props.scene, props.savedResult))
// #endif
</script>

<template>
  <view class="scene-image" :data-art-state="state" aria-hidden="true">
    <!-- #ifdef H5 -->
    <picture :key="scene" class="scene-image-fill">
      <source :media="mobileArtworkMedia(scene)" :srcset="scenes[scene].mobile" />
      <img class="scene-image-fill" :class="{ 'image-unavailable': state === 'failed' }" :src="scenes[scene].desktop" alt=""
        :loading="lazy ? 'lazy' : 'eager'" :fetchpriority="priority ? 'high' : 'low'" decoding="async"
        @load="state = 'ready'" @error="state = 'failed'" />
    </picture>
    <!-- #endif -->
    <!-- #ifdef MP-WEIXIN -->
    <image v-if="state !== 'failed' && miniSource" :key="miniSource" class="scene-image-fill" :src="miniSource" mode="aspectFill"
      :lazy-load="lazy" @load="state = 'ready'" @error="state = 'failed'" />
    <!-- #endif -->
  </view>
</template>

<style scoped>
.scene-image { display: block; width: 100%; height: 100%; overflow: hidden; pointer-events: none; }
.scene-image-fill { display: block; width: 100%; height: 100%; object-fit: cover; }
.image-unavailable { opacity: 0; }
</style>
