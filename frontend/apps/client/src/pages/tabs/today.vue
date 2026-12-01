<script setup lang="ts">
import { onShow } from '@dcloudio/uni-app'
import AppShell from '../../components/AppShell.vue'
import TodayOverview from '../../features/calendar/TodayOverview.vue'
import { refreshBirthProfiles } from '../../features/account/state'
import { restoreIdentity } from '../../shared/api'
import { usePageMotion } from '../../shared/pageMotion'
import { activateToday } from '../../features/calendar/todayClock'

const entering = usePageMotion()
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
