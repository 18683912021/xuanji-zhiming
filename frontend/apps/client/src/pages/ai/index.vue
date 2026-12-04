<script setup lang="ts">
import { ref } from 'vue'
import { onHide, onLoad, onShow, onPageScroll } from '@dcloudio/uni-app'
import AiPage from './AiPage.vue'
import { decodeRouteValue, type Query } from '../../shared/navigation'
import { usePageViewport } from '../../shared/listViewport'

const query = ref<Query>()
const page = ref<{ detachChat: (top?: number) => void; resumeChat: () => void }>()
const { readScroll, trackScroll } = usePageViewport()
onPageScroll(trackScroll)
onLoad((value) => { query.value = { ...value, category: decodeRouteValue(value?.category) } })
onHide(() => page.value?.detachChat(readScroll()))
onShow(() => page.value?.resumeChat())
</script>

<template>
  <AiPage v-if="query" :key="[query.view, query.id].join(':')" ref="page" :query="query" :read-scroll="readScroll" />
</template>
