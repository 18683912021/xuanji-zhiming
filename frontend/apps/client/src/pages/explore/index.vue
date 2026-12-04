<script setup lang="ts">
import { ref } from 'vue'
import { onLoad, onPageScroll } from '@dcloudio/uni-app'
import ExplorePage from './ExplorePage.vue'
import type { Query } from '../../shared/navigation'
import { usePageViewport } from '../../shared/listViewport'

const query = ref<Query>()
const page = ref<InstanceType<typeof ExplorePage>>()
const { appearance, readScroll, trackScroll } = usePageViewport(top => {
  // #ifdef MP-WEIXIN
  page.value?.rememberDeparture(top)
  // #endif
})
onPageScroll(trackScroll)
onLoad((value) => { query.value = value || {} })
</script>

<template>
  <ExplorePage v-if="query" ref="page" :query="query" :appearance="appearance" :read-scroll="readScroll" />
</template>
