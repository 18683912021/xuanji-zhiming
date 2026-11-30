<script setup lang="ts">
import ExplorePage from '../explore/ExplorePage.vue'
import { usePageMotion } from '../../shared/pageMotion'
import { useExploreViewport } from '../explore/pageViewport'

const entering = usePageMotion()
const { appearance, readScroll } = useExploreViewport()
</script>

<template>
  <ExplorePage :entering="entering" :appearance="appearance" :read-scroll="readScroll" />
</template>
