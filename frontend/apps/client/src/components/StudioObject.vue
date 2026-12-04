<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { studioObject } from '../shared/artwork'

defineOptions({ options: { virtualHost: true } })
const props = defineProps<{ name: 'vessel' | 'die' | 'volume' }>()
const failed = ref(false)
const path = computed(() => studioObject(props.name))
watch(path, () => { failed.value = false })
</script>

<template>
  <image v-if="path && !failed" :key="path" class="studio-object" :src="path" mode="scaleToFill" aria-hidden="true" @error="failed = true" />
</template>
<style scoped>.studio-object { display:block; width:100%; height:100%; pointer-events:none; }</style>
