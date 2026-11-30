<script setup lang="ts">
import { computed, ref, toRef, watch } from 'vue'
import AppShell from '../../components/AppShell.vue'
import NavLink from '../../components/NavLink.vue'
import ToolCard from '../../components/ToolCard.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import SignEntry from '../../features/catalog/SignEntry.vue'
import ZodiacBadge from '../../features/catalog/ZodiacBadge.vue'
import ZodiacBirthLookup from '../../features/catalog/ZodiacBirthLookup.vue'
import ZodiacPair from '../../features/catalog/ZodiacPair.vue'
import ExploreBackdrop from './ExploreBackdrop.vue'
import ExploreDirectory from './ExploreDirectory.vue'
import { signById, signs } from '../../features/catalog/zodiac'
import { findConcern } from '../../features/catalog/concerns'
import { collectionDestination, toolCollections, tools } from '../../features/catalog/tools'
import { activeTopic } from '../../features/divination/lightDraw'
import { catalogTool } from '../../features/catalog/search'
import { isFavorited, toggleFavorite } from '../../features/account/favorites'
import { destination, go, toast, type Query } from '../../shared/navigation'

const props = withDefaults(defineProps<{ query?: Query; entering?: boolean; appearance?: number; readScroll?: () => number }>(), { query: () => ({}), entering: true })
const query = toRef(props, 'query')
const search = ref('')
const element = ref('全部')
const collection = computed(() => query.value.view === 'collection'
  ? toolCollections.find((item) => item.id === query.value.id)
  : undefined)
const concern = computed(() => query.value.view === 'concern' ? findConcern(query.value.id) : undefined)
const concernActions = computed(() => concern.value?.actions.map(action => ({ ...catalogTool(action.to), ...action })) || [])
const primaryConcern = computed(() => concernActions.value[0])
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
const inspectedSign = ref<string>()
const selected = computed(() => signById(query.value.id))
const filteredSigns = computed(() =>
  signs.filter(
    (sign) =>
      (element.value === '全部' || element.value === sign.element) &&
      (sign.name + ' ' + sign.id).includes(search.value.trim().toLowerCase()),
  ),
)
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
      <text class="sub-title">{{ concern.description }}</text>
      <view v-if="primaryConcern" class="panel stack concern-primary">
        <text class="panel-head">{{ primaryConcern.title }}</text>
        <text>{{ primaryConcern.description }}</text>
        <text class="muted small">{{ primaryConcern.needs ? '需要' + primaryConcern.needs : '可直接体验' }}</text>
        <view class="actions"><NavLink class="btn primary" :to="primaryConcern.to">开始{{ primaryConcern.title }}</NavLink></view>
      </view>
      <view class="cols-3">
        <ToolCard v-for="action in concernActions.slice(1)" :key="action.title" :title="action.title"
          :description="action.description + (action.status ? ' · ' + action.status : '')" :glyph="action.glyph" :to="action.to" plain />
      </view>
    </view>
    <view v-else class="content-width stack">
      <template v-if="view === 'zodiac'">
        <view class="panel stack">
          <input v-model="search" class="field" placeholder="搜索星座名称" aria-label="搜索星座" />
          <view class="chips"
            ><button
              v-for="item in ['全部', '火', '土', '风', '水']"
              :key="item"
              class="chip"
              :class="{ selected: element === item }"
              @tap="element = item"
            >
              {{ item === '全部' ? item : item + '象' }}
            </button></view
          >
          <ZodiacBirthLookup :initial-open="query.lookup === '1'" :initial-date="query.date" @inspect="inspectedSign = $event" />
        </view>
        <view class="sign-grid">
          <button v-for="sign in filteredSigns" :key="sign.id" class="tool-card sign-choice" role="button" tabindex="0" @keydown.enter.prevent="inspectedSign = sign.id" @keydown.space.prevent="inspectedSign = sign.id" aria-haspopup="dialog" @tap="inspectedSign = sign.id">
            <ZodiacBadge :sign="sign" />
            <view class="tool-copy"><text class="tool-title">{{ sign.name }}</text><text class="muted">{{ sign.range }} · {{ sign.element }}象</text></view>
          </button>
        </view>
        <DetailDialog v-if="inspectedSign" :title="signById(inspectedSign).name" category="十二星座图鉴" return-label="返回星座图鉴" @close="inspectedSign = undefined">
          <SignEntry :id="inspectedSign" in-dialog @change="inspectedSign = $event" @leave="inspectedSign = undefined" />
        </DetailDialog>
        <text v-if="!filteredSigns.length" class="muted">没有符合条件的星座。</text>
      </template>
      <template v-else-if="view === 'sign'">
        <view class="panel"><SignEntry :id="selected.id" @change="go(destination('explore', 'sign', { id: $event }), 'replace')" /></view>
      </template>
      <template v-else-if="view === 'compatibility'">
        <ZodiacPair :initial="query.id" />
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
<style scoped>
.concern-primary { max-width: 690px; border-color: #c7a06c8c; }
.sign-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.sign-choice { width: 100%; margin: 0; padding: 16px 10px; text-align: center; line-height: 1.5; display: grid; gap: 10px; justify-items: center; }
.sign-choice .tool-copy { position: static; }
@media (max-width: 767px) {
  .sign-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
  .sign-choice { padding: 12px 5px; }
}
</style>
