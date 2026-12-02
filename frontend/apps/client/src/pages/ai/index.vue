<script setup lang="ts">
import { ref } from 'vue'
import { onHide, onLoad, onShow } from '@dcloudio/uni-app'
import AiPage from './AiPage.vue'
import type { Query } from '../../shared/navigation'
import { usePageViewport } from '../../shared/listViewport'

const query = ref<Query>()
const page = ref<{ detachChat: (top?: number) => void; resumeChat: () => void }>()
const { readScroll } = usePageViewport()
onLoad((value) => { query.value = value || {} })
onHide(() => page.value?.detachChat(readScroll()))
onShow(() => page.value?.resumeChat())
</script>

<template>
  <AiPage v-if="query" :key="[query.view, query.id].join(':')" ref="page" :query="query" :read-scroll="readScroll" />
</template>
