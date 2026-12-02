<script setup lang="ts">
import { computed, ref } from 'vue'
import { studioObject } from '../shared/artwork'
// #ifdef MP-WEIXIN
import { useMiniArtwork } from '../shared/miniArtwork'
// #endif

defineOptions({ options: { virtualHost: true } })
const props = defineProps<{ name: 'vessel' | 'die' | 'volume' }>()
const failed = ref(false)
let path = computed(() => studioObject(props.name)) as Readonly<{ value: string }>
// #ifdef MP-WEIXIN
path = useMiniArtwork(() => studioObject(props.name))
// #endif
</script>

<template>
  <image v-if="path && !failed" class="studio-object" :src="path" mode="scaleToFill" webp aria-hidden="true" @error="failed = true" />
</template>
<style scoped>.studio-object { display:block; width:100%; height:100%; pointer-events:none; }</style>
