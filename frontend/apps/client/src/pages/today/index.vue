<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { onHide, onLoad, onShow, onPageScroll } from '@dcloudio/uni-app'
import { activateToday } from '../../features/calendar/todayClock'
import TodayPage from './TodayPage.vue'
import { decodeRouteValue, type Query } from '../../shared/navigation'
import { usePageViewport } from '../../shared/listViewport'

const query = ref<Query>()
const { appearance, readScroll, trackScroll } = usePageViewport()
onPageScroll(trackScroll)
function routeQuery(value?: Query): Query {
  return { ...value, timezone: decodeRouteValue(value?.timezone), event: decodeRouteValue(value?.event), term: decodeRouteValue(value?.term) }
}
onLoad((value) => {
  query.value = routeQuery(value)
})
onShow(activateToday)
// #ifdef H5
// The browser may reactivate an existing Today page when only the hash query changes.
let frame = 0
function syncAddress() {
  cancelAnimationFrame(frame)
  frame = requestAnimationFrame(() => {
    const address = window.location.hash.slice(1)
    const at = address.indexOf('?')
    if ((at < 0 ? address : address.slice(0, at)) !== '/pages/today/index') return
    const values = routeQuery(Object.fromEntries(new URLSearchParams(at < 0 ? '' : address.slice(at + 1))))
    const current = query.value || {}
    if (Object.keys({ ...values, ...current }).some(key => values[key] !== current[key])) query.value = values
  })
}
function stopSync() {
  cancelAnimationFrame(frame)
  window.removeEventListener('hashchange', syncAddress)
}
onShow(() => { window.addEventListener('hashchange', syncAddress); syncAddress() })
onHide(stopSync)
onBeforeUnmount(stopSync)
// #endif
</script>

<template>
  <TodayPage v-if="query" :query="query" :appearance="appearance" :read-scroll="readScroll" />
</template>
