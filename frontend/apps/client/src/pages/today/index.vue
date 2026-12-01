<script setup lang="ts">
import { ref } from 'vue'
import { onLoad, onShow } from '@dcloudio/uni-app'
import { activateToday } from '../../features/calendar/todayClock'
import TodayPage from './TodayPage.vue'
import { decodeRouteValue, type Query } from '../../shared/navigation'
import { usePageViewport } from '../../shared/listViewport'

const query = ref<Query>()
const { appearance, readScroll } = usePageViewport()
onLoad((value) => {
  query.value = { ...value, timezone: decodeRouteValue(value?.timezone), event: decodeRouteValue(value?.event), term: decodeRouteValue(value?.term) }
})
onShow(activateToday)
</script>

<template>
  <TodayPage v-if="query" :query="query" :appearance="appearance" :read-scroll="readScroll" />
</template>
