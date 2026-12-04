<script setup lang="ts">
import { ref } from 'vue'
import { onHide, onLoad, onShow, onPageScroll } from '@dcloudio/uni-app'
import { decodeRouteValue, destination, go, type Query } from '../../shared/navigation'
// #ifdef XUANJI_LEGACY_TABS
import AiPage from '../ai/AiPage.vue'
import { usePageViewport } from '../../shared/listViewport'
import { usePageMotion } from '../../shared/pageMotion'

const entering = usePageMotion()
const page = ref<InstanceType<typeof AiPage>>()
const query = ref<Query>()
onLoad(value => { query.value = value || {} })
const { readScroll, trackScroll } = usePageViewport()
onPageScroll(trackScroll)
onHide(() => page.value?.detachChat(readScroll()))
onShow(() => page.value?.resumeChat())
// #endif

// #ifndef XUANJI_LEGACY_TABS
onLoad(value => {
  const { view, ...options } = (value || {}) as Query
  const query = Object.fromEntries(Object.entries(options).map(([key, field]) => [key, decodeRouteValue(field)]))
  void go(destination('ai', decodeRouteValue(view), query), 'replace')
})
// #endif
</script>

<template>
  <!-- #ifdef XUANJI_LEGACY_TABS -->
  <AiPage v-if="query" ref="page" :query="query" :entering="entering" :read-scroll="readScroll" />
  <!-- #endif -->
  <!-- #ifndef XUANJI_LEGACY_TABS -->
  <view />
  <!-- #endif -->
</template>
