<script setup lang="ts">
import { onLoad, onReady, onShow } from '@dcloudio/uni-app'
import AppShell from '../../components/AppShell.vue'
import TodayOverview from '../../features/calendar/TodayOverview.vue'
import { refreshBirthProfiles } from '../../features/account/state'
import { restoreIdentity } from '../../shared/api'
import { usePageMotion } from '../../shared/pageMotion'
import { activateToday } from '../../features/calendar/todayClock'
import { decodeRouteValue, destination, go, type Query } from '../../shared/navigation'

const entering = usePageMotion()
let detail: Query | undefined
onLoad(value => {
  if (value && Object.keys(value).length) {
    detail = Object.fromEntries(Object.entries(value).map(([key, field]) => [key, decodeRouteValue(field)]))
  }
})
onReady(() => {
  if (detail) void go(destination('today', detail.view || 'fortune', detail), 'replace')
})
onShow(async () => {
  activateToday()
  await restoreIdentity()
  await refreshBirthProfiles().catch(() => undefined)
})
</script>

<template>
  <AppShell section="today" title="今日" :entering="entering">
    <view class="content-width stack"><TodayOverview /></view>
  </AppShell>
</template>
