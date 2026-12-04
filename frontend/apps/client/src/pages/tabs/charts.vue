<script setup lang="ts">
import { computed, ref } from 'vue'
import { onHide, onShow } from '@dcloudio/uni-app'
import AppShell from '../../components/AppShell.vue'
import NavLink from '../../components/NavLink.vue'
import { refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { apiMessage, restoreIdentity } from '../../shared/api'
import { chartTabTarget, chartTypes, destination, go, takeChartTabEntry } from '../../shared/navigation'

const profile = computed(() => savedProfiles.value[0])
const loading = ref(true)
const issue = ref('')
let visit = 0
async function load(openDefaultChart: boolean) {
  const current = ++visit
  loading.value = true
  issue.value = ''
  try {
    await restoreIdentity(false, true)
    await refreshBirthProfiles()
    if (current === visit && openDefaultChart) await go(chartTabTarget(chartTypes[0], profile.value?.id))
  } catch (error) {
    if (current === visit) issue.value = apiMessage(error)
  } finally {
    if (current === visit) loading.value = false
  }
}
onShow(() => {
  void load(takeChartTabEntry())
})
onHide(() => { visit++ })
</script>

<template>
  <AppShell section="charts" title="命盘">
    <view class="content-width panel stack">
      <text v-if="loading" role="status">正在读取出生档案…</text>
      <template v-else-if="issue">
        <text role="alert">{{ issue }}</text>
        <button class="btn" @tap="load(true)">重新读取</button>
        <NavLink class="link" :to="destination('charts', 'astro', { sample: '1', from: 'chart-tab' })">试读公开本命盘</NavLink>
      </template>
      <template v-else>
        <text class="panel-head">{{ profile?.name || '公开例盘' }}</text>
        <NavLink v-for="chart in chartTypes" :key="chart.view" class="row-link" :to="chartTabTarget(chart, profile?.id)">{{ chart.title }}</NavLink>
      </template>
    </view>
  </AppShell>
</template>
