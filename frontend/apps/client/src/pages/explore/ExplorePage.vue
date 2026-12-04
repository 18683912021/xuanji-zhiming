<script setup lang="ts">
import { computed, ref, toRef } from 'vue'
import AppShell from '../../components/AppShell.vue'
import NavLink from '../../components/NavLink.vue'
import SignEntry from '../../features/catalog/SignEntry.vue'
import ZodiacAtlas from '../../features/catalog/ZodiacAtlas.vue'
import ZodiacPair from '../../features/catalog/ZodiacPair.vue'
import ExploreBackdrop from './ExploreBackdrop.vue'
import ExploreDirectory from './ExploreDirectory.vue'
import { signById, signs } from '../../features/catalog/zodiac'
import ConcernTarot from '../../features/catalog/ConcernTarot.vue'
import { concernReturn, findConcern } from '../../features/catalog/concerns'
import { collectionDestination, toolCollections } from '../../features/catalog/tools'
import { activeTopic, topicActions } from '../../features/divination/lightDraw'
import { isFavorited, toggleFavorite } from '../../features/account/favorites'
import { back, decodeRouteValue, destination, go, type Query } from '../../shared/navigation'

const props = withDefaults(defineProps<{ query?: Query; entering?: boolean; appearance?: number; readScroll?: () => number }>(), { query: () => ({}), entering: true })
const query = toRef(props, 'query')
const collection = computed(() => query.value.view === 'collection'
  ? toolCollections.find((item) => item.id === query.value.id)
  : undefined)
const concern = computed(() => query.value.view === 'concern' ? findConcern(query.value.id) : undefined)
const view = computed(() => {
  if (query.value.view === 'collection') return 'collection'
  if (concern.value) return 'concern'
  return query.value.view && Object.prototype.hasOwnProperty.call(titles, query.value.view)
    ? query.value.view : 'index'
})
const titles: Record<string, string> = {
  index: '探索',
  directory: '探索目录',
  relationships: '关系工具',
  divination: '占卜工具',
  zodiac: '十二星座图鉴',
  sign: '星座详情',
  compatibility: '星座配对',
  topic: '专题预览',
  collection: '工具目录',
}
const directory = computed(() => ['index', 'directory', 'relationships', 'divination'].includes(view.value) || !!collection.value)
const exploreDirectory = ref<InstanceType<typeof ExploreDirectory>>()
function rememberDeparture(top?: number) {
  exploreDirectory.value?.rememberDeparture(top)
}
defineExpose({ rememberDeparture })

function rememberShellNavigation(event: Event) {
  // #ifdef H5
  const link = event.target instanceof Element ? event.target.closest('a.nav-link[href^="/"]') : null
  if (link && !link.closest('.explore-frame')) rememberDeparture()
  // #endif
}
const topic = computed(() => view.value === 'topic' ? activeTopic(query.value.id) : undefined)
const topicTool = computed(() => topic.value && topicActions[topic.value.id])
const topicParent = computed(() => topic.value
  ? collectionDestination(topic.value.id === 'tarot' ? 'tarot' : 'divination') : destination('explore'))
const topicPath = computed(() => destination('explore', 'topic', { id: topic.value?.id }))
const topicFavorite = computed(() => isFavorited(topicPath.value))

function favoriteTopic() {
  if (topic.value) void toggleFavorite({ id: 'topic:' + topic.value.id, title: topic.value.title, to: topicPath.value })
}
const selected = computed(() => signById(query.value.id))
const validSign = computed(() => signs.some(item => item.id === query.value.id))
const pairFirst = computed(() => query.value.first || query.value.id)
const parent = computed(() => {
  if (view.value === 'sign') return destination('explore', 'zodiac', { id: selected.value.id })
  if (view.value === 'compatibility') return concernReturn(query.value)
    || (query.value.from === 'sign' ? destination('explore', 'sign', { id: pairFirst.value }) : collectionDestination('zodiac'))
  if (view.value === 'directory' && query.value.from === 'home') return destination('home')
  if (directory.value || concern.value) return destination('explore')
  return view.value === 'topic' ? topicParent.value : collectionDestination('zodiac')
})
</script>

<template>
  <AppShell
    section="explore"
    :entering="entering"
    :title="directory ? undefined : (concern?.title || topic?.title || (view === 'sign' && validSign ? selected.name : titles[view]))"
    :back-to="parent"
    :back-label="view === 'sign' ? '返回十二星座图鉴' : undefined"
    :detail="view !== 'index'"
    @click.capture="rememberShellNavigation"
  >
    <template v-if="directory || concern" #backdrop><ExploreBackdrop /></template>
    <ExploreDirectory v-if="directory" ref="exploreDirectory" :view="view" :title="collection?.title || titles[view] || titles.index!"
      :collection="collection" :appearance="appearance" :read-scroll="readScroll" :initial-search="decodeRouteValue(query.q)" :initial-shelf="query.shelf" />
    <view v-else-if="concern" class="content-width stack">
      <ConcernTarot :key="concern.id" :id="concern.id" :activation="appearance" />
    </view>
    <view v-else class="content-width stack">
      <ZodiacAtlas v-if="view === 'zodiac'" :initial="query.id" :initial-lookup="query.lookup === '1'"
        :initial-date="query.date" :appearance="appearance" :read-scroll="readScroll" />
      <template v-else-if="view === 'sign'">
        <view v-if="!validSign" class="panel stack"><text>链接缺少有效星座，请从图鉴选择。</text><NavLink class="btn" :to="destination('explore', 'zodiac')">打开十二星座图鉴</NavLink></view>
        <view v-else class="panel reading-panel"><SignEntry :id="selected.id" @change="go(destination('explore', 'sign', { id: $event }), 'replace')" /></view>
      </template>
      <template v-else-if="view === 'compatibility'">
        <ZodiacPair :key="[pairFirst, query.second].join(':')" :initial="pairFirst" :partner="query.second" :initial-mode="query.mode" :initial-group="query.group"
          :candidate-sign="query.candidateSign" :read-scroll="readScroll" />
      </template>
      <template v-else-if="view === 'topic' && topic && topicTool">
        <view class="panel stack topic-example">
          <text class="muted">{{ topic.description }}</text>
          <text v-if="topicTool.takeaway" class="topic-takeaway">{{ topicTool.takeaway }}</text>
          <view class="actions">
            <NavLink class="btn primary" :to="topicTool.to">{{ topicTool.label }}</NavLink>
            <button class="link" @tap="favoriteTopic">{{ topicFavorite ? '取消收藏专题' : '收藏专题' }}</button>
          </view>
          <text class="gold small">公开示例</text>
          <text v-for="part in topic.example" :key="part">{{ part }}</text>
        </view>
      </template>
      <view v-else-if="view === 'collection'" class="panel stack">
        <text>这个工具集合已不可用。可以从探索继续找工具。</text>
        <NavLink class="btn primary" :to="destination('explore')" mode="reLaunch">返回探索</NavLink>
      </view>
      <view v-else-if="view === 'topic'" class="panel stack">
        <text role="status">专题已结束或链接不可用。</text>
        <button class="btn" @tap="back(topicParent)">返回探索目录</button>
      </view>
    </view>
  </AppShell>
</template>

<style scoped>
.topic-example { background: #21172df5; }
.topic-takeaway { font-size: 17px; line-height: 1.55; }
</style>
