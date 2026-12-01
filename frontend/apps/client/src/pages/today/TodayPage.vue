<script setup lang="ts">
import { computed, onMounted, toRef } from 'vue'
import AppShell from '../../components/AppShell.vue'
import { refreshBirthProfiles } from '../../features/account/state'
import PersonalDailyWorkspace from './PersonalDailyWorkspace.vue'
import PersonalPeriodWorkspace from './PersonalPeriodWorkspace.vue'
import FortuneWorkspace from './FortuneWorkspace.vue'
import TodayOverview from '../../features/calendar/TodayOverview.vue'
import CalendarWorkspace from './CalendarWorkspace.vue'
import TermsAtlas from './TermsAtlas.vue'
import AuspiciousPanel from '../../features/calendar/AuspiciousPanel.vue'
import { restoreIdentity } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'

const titles: Record<string, string> = {
  index: '今日',
  fortune: '星座运势',
  personal: '个人每日',
  calendar: '星象日历',
  star: '当日星象',
  perpetual: '万年历',
  almanac: '老黄历',
  auspicious: '择吉查询',
  terms: '二十四节气',
}
const props = withDefaults(defineProps<{ query?: Query; entering?: boolean }>(), { query: () => ({}), entering: true })
const query = toRef(props, 'query')
const view = computed(() => (query.value.view && Object.prototype.hasOwnProperty.call(titles, query.value.view) ? query.value.view : 'index'))
const periodView = computed(() => view.value === 'personal' && (!!query.value.snapshot || ['week', 'month', 'year'].includes(query.value.period || '')))
const parentView = computed(() => {
  if (view.value === 'almanac' && ['auspicious', 'perpetual'].includes(query.value.from || '')) return query.value.from
  if (['star', 'perpetual', 'almanac', 'terms'].includes(view.value)) return 'calendar'
  return view.value === 'auspicious' ? 'almanac' : undefined
})
const parentLabel = computed(() => '返回' + (parentView.value ? titles[parentView.value] : '今日'))
const parentTarget = computed(() => {
  if (query.value.from === 'home' && ['personal', 'fortune', 'calendar'].includes(view.value)) return destination('home')
  if (query.value.from === 'sign' && view.value === 'fortune') return destination('explore', 'sign', { id: query.value.sign })
  if (parentView.value === 'auspicious') {
    return destination('today', 'auspicious', { date: query.value.anchor, timezone: query.value.timezone, search: query.value.search })
  }
  return destination('today', parentView.value, parentView.value ? { date: query.value.date, timezone: query.value.timezone } : undefined)
})
const backLabel = computed(() => parentTarget.value.section === 'home' ? '返回首页'
  : parentTarget.value.section === 'explore' ? '返回星座图鉴' : parentLabel.value)

onMounted(async () => {
  if (view.value !== 'index') return
  await restoreIdentity()
  await refreshBirthProfiles().catch(() => undefined)
})
</script>

<template>
  <AppShell section="today" :entering="entering" :title="periodView ? '个人行运' : titles[view]" :detail="view !== 'index'"
    :back-to="parentTarget" :back-label="backLabel">
    <view class="content-width stack">
      <TodayOverview v-if="view === 'index'" />
      <FortuneWorkspace v-else-if="view === 'fortune'" :key="[query.sign, query.period, query.date, query.revision, query.timezone].join(':')" :query="query" />
      <PersonalPeriodWorkspace v-else-if="periodView" :key="query.snapshot || [query.period, query.date, query.id, query.timezone].join(':')" :query="query" />
      <PersonalDailyWorkspace v-else-if="view === 'personal'" :key="[query.date, query.id, query.timezone, query.event].join(':')" :query="query" />
      <CalendarWorkspace v-else-if="view === 'calendar' || view === 'star' || view === 'perpetual' || view === 'almanac'"
        :key="[view, query.date, query.event, query.eventId, query.timezone, query.rule].join(':')" :mode="view" :query="query" />
      <AuspiciousPanel v-else-if="view === 'auspicious'" :key="[query.date, query.timezone, query.search].join(':')" :query="query" />
      <TermsAtlas v-else :key="[query.date, query.term, query.timezone].join(':')" :query="query" />
    </view>
  </AppShell>
</template>
