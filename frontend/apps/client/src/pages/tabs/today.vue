<script setup lang="ts">
import { onShow } from '@dcloudio/uni-app'
import TodayPage from '../today/TodayPage.vue'
import { usePageMotion } from '../../shared/pageMotion'
import { activateToday } from '../../features/calendar/todayClock'

const entering = usePageMotion()
onShow(activateToday)
</script>

<template>
  <TodayPage :entering="entering" />
</template>
