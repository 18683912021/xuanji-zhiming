<script setup lang="ts">
import { ref } from 'vue'
import { onHide, onLoad, onShow } from '@dcloudio/uni-app'
import AiPage from './AiPage.vue'
import type { Query } from '../../shared/navigation'

const query = ref<Query>()
const page = ref<{ detachChat: () => void; resumeChat: () => void }>()
onLoad((value) => { query.value = value || {} })
onHide(() => page.value?.detachChat())
onShow(() => page.value?.resumeChat())
</script>

<template>
  <AiPage v-if="query" ref="page" :query="query" />
</template>
