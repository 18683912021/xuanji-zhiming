<script setup lang="ts">
import { ref } from 'vue'
import { onHide, onLoad, onShow, onPageScroll } from '@dcloudio/uni-app'
import AiPage from '../ai/AiPage.vue'
import { usePageViewport } from '../../shared/listViewport'
import { usePageMotion } from '../../shared/pageMotion'
import type { Query } from '../../shared/navigation'

const entering = usePageMotion()
const page = ref<InstanceType<typeof AiPage>>()
const query = ref<Query>()
onLoad(value => { query.value = value || {} })
const { readScroll, trackScroll } = usePageViewport()
onPageScroll(trackScroll)
onHide(() => page.value?.detachChat(readScroll()))
onShow(() => page.value?.resumeChat())
</script>

<template>
  <AiPage v-if="query" ref="page" :query="query" :entering="entering" :read-scroll="readScroll" />
</template>
