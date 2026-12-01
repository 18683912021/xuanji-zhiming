<script setup lang="ts">
import { ref } from 'vue'
import ExplorePage from '../explore/ExplorePage.vue'
import { usePageMotion } from '../../shared/pageMotion'
import { usePageViewport } from '../../shared/listViewport'

const entering = usePageMotion()
const page = ref<InstanceType<typeof ExplorePage>>()
const { appearance, readScroll } = usePageViewport(top => page.value?.rememberDeparture(top))
</script>

<template>
  <ExplorePage ref="page" :entering="entering" :appearance="appearance" :read-scroll="readScroll" />
</template>
