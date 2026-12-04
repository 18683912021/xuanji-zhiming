<script setup lang="ts">
import { ref, watch } from 'vue'

defineOptions({ options: { virtualHost: true } })
const props = defineProps<{ src?: string; eager?: boolean; round?: boolean; preview?: boolean; fill?: boolean; fit?: 'cover' | 'contain'; label?: string }>()
const state = ref<'pending' | 'ready' | 'failed'>('pending')
watch(() => props.src, () => { state.value = 'pending' })
</script>

<template>
  <view class="artwork-thumbnail" :class="{ round, preview, fill, 'contain-art': fit === 'contain' }"
    :aria-hidden="!label" :role="label ? 'img' : undefined" :aria-label="label">
    <slot v-if="state !== 'ready'" />
    <!-- #ifdef H5 -->
    <img v-if="src && state !== 'failed'" :key="src" class="thumbnail-image" :class="{ loaded: state === 'ready' }"
      :src="src" :loading="eager ? 'eager' : 'lazy'" decoding="async" fetchpriority="low" alt=""
      @load="state = 'ready'" @error="state = 'failed'" />
    <!-- #endif -->
    <!-- #ifdef MP-WEIXIN -->
    <image v-if="src && state !== 'failed'" :key="src" class="thumbnail-image" :class="{ loaded: state === 'ready' }"
      :src="src" :lazy-load="!eager" webp :mode="fit === 'contain' ? 'aspectFit' : 'aspectFill'"
      @load="state = 'ready'" @error="state = 'failed'" />
    <!-- #endif -->
  </view>
</template>

<style scoped>
.artwork-thumbnail {
  position: relative;
  display: grid;
  place-items: center;
  width: 52px;
  height: 52px;
  overflow: hidden;
  flex-shrink: 0;
  background: var(--reading-surface);
  border: 1px solid var(--gilt-edge);
  border-radius: 8px;
}
.artwork-thumbnail.round { border-radius: 50%; }
.artwork-thumbnail.fill { width:100%; height:100%; border:0; background:transparent; }
.thumbnail-image { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; opacity: 0; }
.thumbnail-image.loaded { opacity: 1; }
.contain-art .thumbnail-image { object-fit:contain; }
@media (max-width: 767px) {
  .artwork-thumbnail.preview { display: none; }
}
@media (min-width: 768px) {
  .artwork-thumbnail.preview { width: min(100%, 180px); height: auto; aspect-ratio: 1; }
}
</style>
