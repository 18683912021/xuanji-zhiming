<script setup lang="ts">
import { computed, toRef } from 'vue'
import { readings } from '../../features/divination/records'
import TarotBackdrop from '../../features/divination/TarotBackdrop.vue'
import AppShell from '../../components/AppShell.vue'
import AccountPanel from '../../features/account/AccountPanel.vue'
import RecordsPanel from '../../features/account/RecordsPanel.vue'
import JournalPanel from '../../features/account/JournalPanel.vue'
import SharePanel from '../../features/account/SharePanel.vue'
import CalendarEventsPanel from '../../features/calendar/CalendarEventsPanel.vue'
import { chartAfterProfile } from '../../features/account/profileFlow'
import { destination, type Query } from '../../shared/navigation'

const props = withDefaults(defineProps<{ query?: Query; entering?: boolean; scrollTop?: number }>(), { query: () => ({}), entering: true })
const query = toRef(props, 'query')
const accountPages: Record<string, string> = {
  index: '我的',
  'public-edit': '编辑个人资料',
  profiles: '档案管理',
  profile: '出生档案详情',
  'profile-edit': '编辑出生档案',
  settings: '设置与隐私',
  support: '客服与反馈',
}
const recordsPages: Record<string, string> = {
  records: '体验记录',
  result: '体验详情',
  favorites: '我的收藏',
  journal: '私人日记',
  'journal-entry': '日记详情',
  'journal-edit': '写日记',
  events: '特别日期与生日',
  'event-edit': '编辑特别日期',
  'share-preview': '分享预览',
  shares: '分享管理',
  share: '体验分享',
}
const view = computed(() =>
  query.value.view && (Object.prototype.hasOwnProperty.call(accountPages, query.value.view) || Object.prototype.hasOwnProperty.call(recordsPages, query.value.view))
    ? query.value.view
    : 'index',
)
const parentViews: Record<string, string> = {
  profile: 'profiles', 'profile-edit': 'profiles', result: 'records', support: 'settings',
  'journal-entry': 'journal', 'journal-edit': 'journal', 'event-edit': 'events', share: 'shares', 'share-preview': 'shares',
}
const parentView = computed(() => view.value === 'result' && query.value.from === 'favorites' ? 'favorites' : parentViews[view.value])
const chartReturn = computed(() => view.value === 'profile-edit' ? chartAfterProfile(query.value) : undefined)
const returnLabel = computed(() => {
  if (chartReturn.value) return '返回排盘'
  const parent = parentView.value || 'index'
  return '返回' + (accountPages[parent] || recordsPages[parent])
})
const tarotResult = computed(() => view.value === 'result' && readings.state.value.some(
  item => item.id === query.value.id && (item.kind === 'tarot' || item.kind === 'daily'),
))
</script>
<template>
  <AppShell
    section="account"
    :back-label="returnLabel"
    :back-to="chartReturn || destination('account', parentView)"
    :entering="entering"
    :title="tarotResult ? '塔罗解读' : view === 'profile-edit' && !query.id ? '新增出生档案' : accountPages[view] || recordsPages[view]"
    :detail="view !== 'index'"
  >
    <template v-if="tarotResult" #backdrop><TarotBackdrop /></template>
    <AccountPanel v-if="Object.prototype.hasOwnProperty.call(accountPages, view)" :key="view + (query.id || '')" :view="view" :query="query" />
    <JournalPanel v-else-if="view.startsWith('journal')" :key="view + (query.id || '')" :view="view" :query="query" />
    <SharePanel v-else-if="['shares', 'share', 'share-preview'].includes(view)" :key="view + (query.id || query.report || '')" :view="view" :query="query" />
    <CalendarEventsPanel v-else-if="view === 'events' || view === 'event-edit'" :key="view + (query.id || '')" :view="view" :query="query" />
    <RecordsPanel v-else :key="view + (query.id || '')" :view="view" :query="query" :scroll-top="scrollTop" />
  </AppShell>
</template>
