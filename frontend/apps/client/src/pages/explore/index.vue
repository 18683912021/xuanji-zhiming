<script setup lang="ts">
import { ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import ExplorePage from './ExplorePage.vue'
import type { Query } from '../../shared/navigation'
import { useExploreViewport } from './pageViewport'

const query = ref<Query>()
const { appearance, readScroll } = useExploreViewport()
onLoad((value) => { query.value = value || {} })
</script>

<template>
  <ExplorePage v-if="query" :query="query" :appearance="appearance" :read-scroll="readScroll" />
</template>
