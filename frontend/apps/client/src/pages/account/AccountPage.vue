<script setup lang="ts">
import { computed, toRef } from 'vue'
import { readings } from '../../features/divination/records'
import TarotBackdrop from '../../features/divination/TarotBackdrop.vue'
import SceneImage from '../../components/SceneImage.vue'
import AppShell from '../../components/AppShell.vue'
import { findConcern } from '../../features/catalog/concerns'
import AccountPanel from '../../features/account/AccountPanel.vue'
import { account } from '../../features/account/state'
import { identity } from '../../shared/api'
import RecordsPanel from './RecordsPanel.vue'
import JournalPanel from './JournalPanel.vue'
import SharePanel from './SharePanel.vue'
import CalendarEventsPanel from './CalendarEventsPanel.vue'
import { calendarEventReturn } from '../../features/calendar/events'
import { accountProfileOrigin, chartAfterProfile, returnFromProfileEditor, returnToAccountProfiles } from '../../features/account/profileFlow'
import { destination, type Query } from '../../shared/navigation'
import { resultExample, resultReturn } from '../../features/divination/resultSummary'

const props = withDefaults(defineProps<{ query?: Query; entering?: boolean; scrollTop?: number; appearance?: number }>(), { query: () => ({}), entering: true })
const query = toRef(props, 'query')
const accountPages: Record<string, string> = {
  index: '我的',
  'public-edit': '编辑个人资料',
  help: '使用帮助',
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
  profile: 'profiles', 'profile-edit': 'profiles', result: 'records', support: 'settings', help: 'settings',
  'journal-entry': 'journal', 'journal-edit': 'journal', 'event-edit': 'events', 'share-preview': 'shares',
}
const parentView = computed(() => view.value === 'result' && query.value.from === 'favorites' ? 'favorites' : parentViews[view.value])
const example = computed(() => resultExample(query.value))
const resultParent = computed(() => view.value === 'result' || view.value === 'records' && (
  query.value.reportTemplate || ['tarot-table', 'tarot-daily', 'cast-tool', 'light-tool'].includes(query.value.from || '')
) ? resultReturn(query.value) : undefined)
const chartReturn = computed(() => view.value === 'profile-edit' ? chartAfterProfile(query.value) : undefined)
const managedReturn = computed(() => view.value === 'profile-edit' ? accountProfileOrigin(query.value) : undefined)
const eventReturn = computed(() => view.value === 'event-edit' ? calendarEventReturn(query.value) : undefined)
const returnLabel = computed(() => {
  if (chartReturn.value) return '返回排盘'
  if (eventReturn.value) return '返回选中日期'
  if (resultParent.value?.view === 'preview') return '返回报告预览'
  if (resultParent.value?.view === 'chat') return '返回原对话'
  if (resultParent.value?.view === 'report') return '返回报告正文'
  if (resultParent.value?.view === 'journal-entry' || resultParent.value?.view === 'journal-edit') return '返回原日记'
  if (resultParent.value?.section === 'divination' && resultParent.value.view === 'tarot') return '返回牌桌'
  if (resultParent.value?.section === 'divination' && resultParent.value.view === 'daily') return '返回今日一张'
  if (resultParent.value?.section === 'divination' && resultParent.value.view === 'liuyao') return '返回起卦'
  if (resultParent.value?.section === 'divination' && resultParent.value.view === 'oracle') return '返回问签'
  if (resultParent.value?.section === 'divination') {
    if (resultParent.value.view === 'mbti') return '返回测验'
    if (resultParent.value.view === 'dice') return '返回星骰'
    if (resultParent.value.view === 'book') return '返回答案之书'
    if (resultParent.value.view === 'dream') return '返回解梦'
  }
  if (resultParent.value?.section === 'home') return '返回首页'
  if (view.value === 'support' && query.value.from === 'mine') return '返回我的'
  if (view.value === 'share') return '返回首页'
  if (resultParent.value?.view === 'concern') return '返回' + findConcern(query.value.topic)?.title
  if (resultParent.value?.section === 'explore') return '返回探索'
  if (resultParent.value?.view === 'records' && query.value.chapter === 'relations') return '返回合盘记录'
  const parent = parentView.value || 'index'
  return '返回' + (accountPages[parent] || recordsPages[parent])
})
const tarotResult = computed(() => view.value === 'result' && (example.value === 'tarot' || readings.state.value.some(
  item => item.id === query.value.id && (item.kind === 'tarot' || item.kind === 'daily'),
)))
const resultScene = computed(() => {
  if (view.value !== 'result') return
  const kind = readings.state.value.find(item => item.id === query.value.id)?.kind
  if (kind === 'oracle' || kind === 'book' || kind === 'dice' || kind === 'liuyao' || kind === 'bazi' || kind === 'ziwei') return kind
  if (kind === 'astro') return 'natal'
})
</script>
<template>
  <AppShell
    section="account" :pinned-actions="view === 'profile-edit'"
    :class="{ 'settings-shell': view === 'settings' }"
    :back-label="returnLabel" :back-action="chartReturn ? () => returnFromProfileEditor(query) : managedReturn ? () => returnToAccountProfiles(query) : undefined"
    :back-to="chartReturn || managedReturn || eventReturn || resultParent || (view === 'share' ? destination('home') : destination('account', view === 'support' && query.from === 'mine' ? undefined : parentView))"
    :heading-scene="['profiles','public-edit','records','favorites','journal','journal-entry','journal-edit'].includes(view) ? 'paper' : undefined"
    :entering="entering"
    :title="view === 'index' ? undefined : view === 'records' && query.kind === 'bazi-study' && query.chapter === 'relations' ? '八字合盘记录' : view === 'result' && example ? '公开示例' : tarotResult ? '塔罗解读' : view === 'profile-edit' && !query.id ? '新增出生档案' : accountPages[view] || recordsPages[view]"
    :detail="view !== 'index'"
  >
    <template v-if="tarotResult || resultScene" #backdrop><TarotBackdrop v-if="tarotResult" /><view v-else-if="resultScene" class="saved-scene"><SceneImage :scene="resultScene" saved-result /></view></template>
    <AccountPanel v-if="Object.prototype.hasOwnProperty.call(accountPages, view)" :key="[view, query.id, identity?.id || account.state.value?.identity].join('/')" :view="view" :query="query" :entering="entering" :appearance="appearance" />
    <JournalPanel v-else-if="view.startsWith('journal')" :key="view + (query.id || '')" :view="view" :query="query" :appearance="appearance" />
    <SharePanel :appearance="appearance" v-else-if="['shares', 'share', 'share-preview'].includes(view)" :key="view + (query.id || query.report || '')" :view="view" :query="query" />
    <CalendarEventsPanel v-else-if="view === 'events' || view === 'event-edit'" :key="view + (query.id || '')" :view="view" :query="query" />
    <RecordsPanel v-else :key="[view, query.id, example, query.evidence, query.chapter, query.fact].join(':')" :view="view" :query="query" :scroll-top="scrollTop" :appearance="appearance" />
  </AppShell>
</template>

<style scoped>
.saved-scene { height:100%; background:#160f20; opacity:.42; }
.settings-shell :deep(.shell-heading), .settings-shell :deep(.site-footer) { max-width: 820px; }
@media (min-width: 768px) {
  .settings-shell :deep(.page-heading) { min-height: 0; padding: 11px 0 18px; }
  .settings-shell :deep(.page-ornament) { width: 54px; height: 54px; }
}
</style>
