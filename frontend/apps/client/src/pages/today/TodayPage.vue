<script setup lang="ts">
import { computed, onMounted, toRef } from 'vue'
import AppShell from '../../components/AppShell.vue'
import { refreshBirthProfiles } from '../../features/account/state'
import { concernReturn, findConcern } from '../../features/catalog/concerns'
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
const props = withDefaults(defineProps<{ query?: Query; entering?: boolean; appearance?: number; readScroll?: () => number }>(), { query: () => ({}), entering: true })
const query = toRef(props, 'query')
const view = computed(() => (query.value.view && Object.prototype.hasOwnProperty.call(titles, query.value.view) ? query.value.view : 'index'))
const periodView = computed(() => view.value === 'personal' && (!!query.value.snapshot || ['week', 'month', 'year'].includes(query.value.period || '')))
const parentView = computed(() => {
  const from = query.value.from || ''
  if (view.value === 'star' && ['terms', 'perpetual', 'almanac'].includes(from)) return from
  if (view.value === 'almanac' && ['auspicious', 'perpetual', 'star'].includes(from)) return from
  if (view.value === 'perpetual' && ['almanac', 'star'].includes(from)) return from
  if (view.value === 'terms' && from === 'star') return from
  if (['star', 'perpetual', 'almanac', 'terms'].includes(view.value)) return 'calendar'
  return view.value === 'auspicious' ? 'almanac' : undefined
})
const parentLabel = computed(() => '返回' + (parentView.value ? titles[parentView.value] : '今日'))
const parentTarget = computed(() => {
  const concern = concernReturn(query.value)
  if (concern) return concern
  if (view.value === 'personal' && query.value.snapshot) return destination('account', 'records', { kind: 'astro-period' })
  if (query.value.from === 'home' && ['personal', 'fortune', 'calendar'].includes(view.value)) return destination('home')
  if (query.value.from === 'sign' && view.value === 'fortune') return destination('explore', 'sign', { id: query.value.sign })
  if (parentView.value === 'terms') {
    return destination('today', 'terms', { date: query.value.date, timezone: query.value.timezone, term: query.value.term, year: query.value.year })
  }
  if (parentView.value === 'auspicious') {
    return destination('today', 'auspicious', { date: query.value.anchor, timezone: query.value.timezone, search: query.value.search })
  }
  return destination('today', parentView.value, parentView.value ? {
    date: query.value.date, timezone: query.value.timezone || query.value.tz,
    event: view.value === 'terms' && parentView.value === 'star' ? query.value.event : undefined,
  } : undefined)
})
const backLabel = computed(() => parentTarget.value.section === 'home' ? '返回首页'
  : parentTarget.value.view === 'concern' ? '返回' + findConcern(query.value.topic)?.title
  : parentTarget.value.section === 'explore' ? '返回星座图鉴'
    : parentTarget.value.section === 'account' ? '回体验记录' : parentLabel.value)

onMounted(async () => {
  if (view.value !== 'index') return
  await restoreIdentity()
  await refreshBirthProfiles().catch(() => undefined)
})
</script>

<template>
  <AppShell section="today" :pinned-actions="view === 'fortune'" :entering="entering" :title="periodView ? '个人行运' : titles[view]" :detail="view !== 'index'"
    :back-to="parentTarget" :back-label="backLabel">
    <view class="content-width stack">
      <TodayOverview v-if="view === 'index'" />
      <FortuneWorkspace v-else-if="view === 'fortune'" :key="[query.sign, query.period, query.date, query.revision, query.contentRevision, query.timezone].join(':')" :query="query" />
      <PersonalPeriodWorkspace v-else-if="periodView" :key="query.snapshot || [query.period, query.date, query.id, query.timezone, query.sample].join(':')" :query="query" />
      <PersonalDailyWorkspace v-else-if="view === 'personal'" :key="[query.date, query.id, query.timezone, query.event, query.sample].join(':')" :query="query" />
      <CalendarWorkspace v-else-if="view === 'calendar' || view === 'star' || view === 'perpetual' || view === 'almanac'"
        :key="[view, query.date, query.event, query.eventId, query.timezone, query.rule, query.pane].join(':')" :mode="view" :query="query" />
      <AuspiciousPanel v-else-if="view === 'auspicious'" :key="[query.date, query.timezone, query.search].join(':')"
        :query="query" :appearance="appearance" :read-scroll="readScroll" />
      <TermsAtlas v-else :key="[query.date, query.term, query.timezone, query.year].join(':')" :query="query" />
    </view>
  </AppShell>
</template>
