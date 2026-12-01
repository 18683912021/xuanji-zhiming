<script setup lang="ts">
import { computed, toRef, watch } from 'vue'
import AppShell from '../../components/AppShell.vue'
import NavLink from '../../components/NavLink.vue'
import ToolCard from '../../components/ToolCard.vue'
import SignEntry from '../../features/catalog/SignEntry.vue'
import ZodiacAtlas from '../../features/catalog/ZodiacAtlas.vue'
import ZodiacPair from '../../features/catalog/ZodiacPair.vue'
import ExploreBackdrop from './ExploreBackdrop.vue'
import ExploreDirectory from './ExploreDirectory.vue'
import { signById } from '../../features/catalog/zodiac'
import { reportThemeTarget } from '../../features/ai/reportThemes'
import ConcernTarot from '../../features/catalog/ConcernTarot.vue'
import { findConcern } from '../../features/catalog/concerns'
import { collectionDestination, toolCollections, tools } from '../../features/catalog/tools'
import { activeTopic } from '../../features/divination/lightDraw'
import { catalogTool } from '../../features/catalog/search'
import { isFavorited, toggleFavorite } from '../../features/account/favorites'
import { destination, go, toast, type Query } from '../../shared/navigation'

const props = withDefaults(defineProps<{ query?: Query; entering?: boolean; appearance?: number; readScroll?: () => number }>(), { query: () => ({}), entering: true })
const query = toRef(props, 'query')
const collection = computed(() => query.value.view === 'collection'
  ? toolCollections.find((item) => item.id === query.value.id)
  : undefined)
const concern = computed(() => query.value.view === 'concern' ? findConcern(query.value.id) : undefined)
const concernActions = computed(() => concern.value?.actions.map(action => ({ ...catalogTool(action.to), ...action })) || [])
const otherConcernActions = computed(() => concernActions.value.filter(action => action.to.view !== 'tarot'))
const view = computed(() => {
  if (collection.value) return 'collection'
  if (concern.value) return 'concern'
  return query.value.view && Object.prototype.hasOwnProperty.call(titles, query.value.view)
    ? query.value.view : 'index'
})
const titles: Record<string, string> = {
  index: '探索',
  relationships: '关系工具',
  divination: '占卜工具',
  zodiac: '十二星座图鉴',
  sign: '星座详情',
  compatibility: '星座配对',
  topic: '专题预览',
}
const directory = computed(() => ['index', 'relationships', 'divination', 'collection'].includes(view.value))
const topic = computed(() => view.value === 'topic' ? activeTopic(query.value.id) : undefined)
const tool = computed(() => tools.find(item => item.to.section === 'divination' && item.to.view === topic.value?.id))
const topicTool = computed(() => {
  if (!tool.value || !topic.value) return
  return topic.value.id === 'tarot' ? { ...tool.value.to, query: { ...tool.value.to.query, spread: 'timeline' } } : tool.value.to
})
const topicPath = computed(() => destination('explore', 'topic', { id: topic.value?.id }))
const topicFavorite = computed(() => isFavorited(topicPath.value))
watch([view, () => query.value.id], () => {
  if (view.value === 'topic' && !topicTool.value) {
    toast('专题已结束或链接不可用。')
    void go(destination('explore'), 'root')
  }
}, { immediate: true })

function favoriteTopic() {
  if (topic.value) void toggleFavorite({ id: 'topic:' + topic.value.id, title: topic.value.title, to: topicPath.value })
}
const selected = computed(() => signById(query.value.id))
</script>

<template>
  <AppShell
    section="explore"
    :entering="entering"
    :title="directory ? undefined : (concern?.title || topic?.title || (view === 'sign' ? selected.name : titles[view]))"
    :back-to="view === 'sign' ? destination('explore', 'zodiac') : directory || concern ? destination('explore') : view === 'topic' ? collectionDestination(tool?.collection || 'divination') : collectionDestination('zodiac')"
    :detail="view !== 'index'"
  >
    <template v-if="directory || concern" #backdrop><ExploreBackdrop /></template>
    <ExploreDirectory v-if="directory" :view="view" :title="collection?.title || titles[view] || titles.index!"
      :collection="collection" :appearance="appearance" :read-scroll="readScroll" :initial-search="query.q" />
    <view v-else-if="concern" class="content-width stack">
      <ConcernTarot :id="concern.id" />
      <view class="actions"><NavLink class="btn" :to="reportThemeTarget(concern.id)">查看{{ concern.title }}主题报告</NavLink></view>
      <view class="cols-3">
        <ToolCard v-for="action in otherConcernActions" :key="action.title" :title="action.title"
          :description="action.description + (action.status ? ' · ' + action.status : '')" :glyph="action.glyph" :to="action.to" plain />
      </view>
    </view>
    <view v-else class="content-width stack">
      <ZodiacAtlas v-if="view === 'zodiac'" :initial="query.id" :initial-lookup="query.lookup === '1'"
        :initial-date="query.date" :appearance="appearance" :read-scroll="readScroll" />
      <template v-else-if="view === 'sign'">
        <view class="panel"><SignEntry :id="selected.id" @change="go(destination('explore', 'sign', { id: $event }), 'replace')" /></view>
      </template>
      <template v-else-if="view === 'compatibility'">
        <ZodiacPair :initial="query.id || query.first" :partner="query.second" :read-scroll="readScroll" />
      </template>
      <template v-else-if="view === 'topic' && topic && topicTool">
        <view class="panel stack">
          <text class="muted">{{ topic.description }}</text>
          <text class="panel-head">示例结果</text>
          <view class="cols-3">
            <view v-for="part in topic.example" :key="part" class="panel">{{ part }}</view>
          </view>
          <view class="actions">
            <NavLink class="btn primary" :to="topicTool">开始体验</NavLink>
            <button class="btn" @tap="favoriteTopic">{{ topicFavorite ? '取消收藏专题' : '收藏专题' }}</button>
          </view>
        </view>
      </template>
    </view>
  </AppShell>
</template>
