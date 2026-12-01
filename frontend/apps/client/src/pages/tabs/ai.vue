<script setup lang="ts">
import { ref } from 'vue'
import { onHide, onShow } from '@dcloudio/uni-app'
import AiPage from '../ai/AiPage.vue'
import { usePageViewport } from '../../shared/listViewport'
import { usePageMotion } from '../../shared/pageMotion'

const entering = usePageMotion()
const page = ref<InstanceType<typeof AiPage>>()
const { readScroll } = usePageViewport()
onHide(() => page.value?.detachChat(readScroll()))
onShow(() => page.value?.resumeChat())
</script>

<template>
  <AiPage ref="page" :entering="entering" />
</template>
