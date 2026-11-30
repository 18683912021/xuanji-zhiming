<script setup lang="ts">
import { ref } from 'vue'
import { onLoad, onShow } from '@dcloudio/uni-app'
import { activateToday } from '../../features/calendar/todayClock'
import TodayPage from './TodayPage.vue'
import type { Query } from '../../shared/navigation'

const query = ref<Query>()
onLoad((value) => { query.value = value || {} })
onShow(activateToday)
</script>

<template>
  <TodayPage v-if="query" :query="query" />
</template>
