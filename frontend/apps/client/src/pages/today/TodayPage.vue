<script setup lang="ts">
import { computed, onBeforeMount, onMounted, ref, toRef } from 'vue'
import AppShell from '../../components/AppShell.vue'
import NavLink from '../../components/NavLink.vue'
import { savedProfiles } from '../../features/account/state'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import ProfileRequired from '../../features/account/ProfileRequired.vue'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import FortuneWorkspace from './FortuneWorkspace.vue'
import TodayOverview from './TodayOverview.vue'
import { todayClock } from '../../features/calendar/todayClock'
import { supportedCalendarDate } from '../../features/calendar/calendar'
import CalendarWorkspace from './CalendarWorkspace.vue'
import TermsAtlas from './TermsAtlas.vue'
import AuspiciousPanel from '../../features/calendar/AuspiciousPanel.vue'
import { restoreIdentity } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'

const titles: Record<string, string> = {
  index: '今日',
  fortune: '星座运势',
  personal: '个人运势',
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
const date = computed(() => supportedCalendarDate(query.value.date) ? query.value.date : todayClock.value.day)
const parentView = computed(() => ['star', 'perpetual', 'almanac', 'terms'].includes(view.value) ? 'calendar'
  : view.value === 'auspicious' ? 'almanac' : undefined)
const parentLabel = computed(() => '返回' + (parentView.value ? titles[parentView.value] : '今日'))
const selectedOverride = ref('')
const profile = computed(() => savedProfiles.value.find((item) => item.id === selectedOverride.value) || savedProfiles.value[0])
const selected = computed({
  get: () => profile.value?.id || '',
  set: (id: string) => { selectedOverride.value = id },
})
const annualTarget = computed(() => destination('charts', 'bazi', {
  id: selected.value || undefined, chapter: 'annual', year: date.value.slice(0, 4),
}))
function addFortuneProfile() {
  return openChartProfileEditor(annualTarget.value, 'first', (id) => { selectedOverride.value = id })
}

onBeforeMount(() => {
  if (query.value.id) selected.value = query.value.id
})

onMounted(() => { void restoreIdentity() })
</script>

<template>
  <AppShell section="today" :entering="entering" :title="titles[view]" :detail="view !== 'index'"
    :back-to="destination('today', parentView, parentView ? { date: query.date, timezone: query.timezone } : undefined)" :back-label="parentLabel">
    <view class="content-width stack">
      <TodayOverview v-if="view === 'index'" />
      <FortuneWorkspace v-else-if="view === 'fortune'" :key="[query.sign, query.period, query.date].join(':')" :query="query" />
      <template v-else-if="view === 'personal'">
        <view class="workspace">
          <view class="panel stack">
            <text class="panel-head">出生档案</text>
            <BirthProfilePicker v-if="profile" v-model="selected" :items="savedProfiles" />
            <ProfileRequired v-else :add="addFortuneProfile" />
          </view>
          <view class="panel stack">
            <text class="panel-head">八字流年</text>
            <text class="muted">从所选档案查看个人年度，年界取立春。解读结合原局、大运与流年干支。</text>
            <NavLink v-if="profile" class="btn primary" :to="annualTarget">打开八字流年</NavLink>
            <view class="notice stack">
              <text class="gold">西洋星盘行运</text>
              <text class="muted">从所选档案的本命盘查看此刻相位与接下来的精确时刻。</text>
              <view v-if="profile" class="actions">
                <NavLink class="btn" :to="destination('charts', 'transit', { personal: '1', profile: selected })">查看个人行运</NavLink>
                <NavLink class="link" :to="destination('charts', 'astro', { id: selected })">排本命盘</NavLink>
              </view>
            </view>
          </view>
        </view>
      </template>
      <CalendarWorkspace v-else-if="view === 'calendar' || view === 'star' || view === 'perpetual' || view === 'almanac'"
        :key="[view, query.date, query.event, query.eventId, query.timezone].join(':')" :mode="view" :query="query" />
      <template v-else-if="view === 'auspicious'">
        <AuspiciousPanel :initial-day="date" />
      </template>
      <TermsAtlas v-else :key="[query.date, query.term, query.timezone].join(':')" :query="query" />
    </view>
  </AppShell>
</template>
