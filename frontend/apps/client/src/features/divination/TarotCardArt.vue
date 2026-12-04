<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { cards, tarotImage } from './tarot'
// #ifdef MP-WEIXIN
import { useMiniArtwork } from '../../shared/miniArtwork'
// #endif

defineOptions({ options: { virtualHost: true } })

const props = defineProps<{ index?: number; reversed?: boolean; lazy?: boolean; decorative?: boolean; localDeck?: boolean }>()
const emit = defineEmits<{ ready: [] }>()
const originalSrc = computed(() => tarotImage(props.index, props.localDeck))
let src = originalSrc
// #ifdef MP-WEIXIN
const tryLocalDeck = ref(false)
const useLocalDeck = computed(() => !props.localDeck && props.index !== undefined && (tryLocalDeck.value || !originalSrc.value))
const localArt = useMiniArtwork(() => useLocalDeck.value ? tarotImage(props.index, true) : '')
src = computed(() => useLocalDeck.value ? localArt.value : originalSrc.value)
// #endif
const label = computed(() => props.index === undefined
  ? '塔罗牌背'
  : (cards[props.index]?.[0] || '塔罗牌面') + ' · ' + (props.reversed ? '逆位' : '正位'))
const failed = ref(false)
watch(() => [props.index, props.localDeck], () => {
  failed.value = false
  // #ifdef MP-WEIXIN
  tryLocalDeck.value = false
  // #endif
})

function imageFailed() {
  // #ifdef MP-WEIXIN
  if (!props.localDeck && !useLocalDeck.value && props.index !== undefined && cards[props.index]) {
    tryLocalDeck.value = true
    emit('ready')
    return
  }
  // #endif
  failed.value = true
  emit('ready')
}
</script>

<template>
  <view class="tarot-card-art" :aria-hidden="decorative" :role="decorative ? undefined : 'img'" :aria-label="decorative ? undefined : label">
    <!-- #ifdef H5 -->
    <img
      v-if="src && !failed"
      :key="src"
      class="tarot-card-image" :class="{ 'is-reversed': reversed }"
      :src="src" :loading="lazy ? 'lazy' : 'eager'" decoding="async"
      alt="" aria-hidden="true" @load="emit('ready')" @error="imageFailed"
    />
    <!-- #endif -->
    <!-- #ifdef MP-WEIXIN -->
    <image
      v-if="src && !failed"
      :key="src"
      class="tarot-card-image"
      :class="{ 'is-reversed': reversed }"
      :src="src"
      alt="" aria-hidden="true"
      :lazy-load="lazy"
      :webp="src.endsWith('.webp')"
      mode="aspectFit"
      @load="emit('ready')"
      @error="imageFailed"
    />
    <!-- #endif -->
    <view v-if="!src || failed" class="tarot-card-fallback" aria-hidden="true">✧</view>
  </view>
</template>

<style scoped>
.tarot-card-art {
  position: relative;
  display: block;
  width: 100%;
  aspect-ratio: 2 / 3;
  overflow: hidden;
  border-radius: 5px;
  background: #100b1c;
  box-shadow: 0 6px 15px #08050cb3;
}
.tarot-card-image { display: block; width: 100%; height: 100%; object-fit: contain; }
.tarot-card-image.is-reversed { transform: rotate(180deg); }
.tarot-card-fallback {
  position: absolute; inset: 4px; display: grid; place-items: center;
  color: var(--gold); border: 1px solid #b6955f94; border-radius: 4px;
}
</style>
