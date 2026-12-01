<script lang="ts">
interface DirectoryState { search: string; filter: string; top: number }
const directoryMemory = new Map<string, DirectoryState>()
</script>

<script setup lang="ts">
import { computed, nextTick, onActivated, onMounted, ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import NavLink from '../../components/NavLink.vue'
import SectionHeading from '../../components/SectionHeading.vue'
import ResultLinks from '../../features/divination/ResultLinks.vue'
import ConcernGrid from '../../features/catalog/ConcernGrid.vue'
import TopicsList from '../../features/catalog/TopicsList.vue'
import { catalogWords, searchConcerns, searchTools } from '../../features/catalog/search'
import { matchingAvailable, refreshMatchingAvailability } from '../../features/social/availability'
import { toolCollections, type ToolCollection } from '../../features/catalog/tools'
import { matchingTopics } from '../../features/divination/lightDraw'
import { silkTexture } from '../../shared/artwork'
import { urlFor } from '../../shared/navigation'
import { useReducedMotion } from '../../shared/reducedMotion'

const props = defineProps<{
  view: string; title: string; collection?: ToolCollection; appearance?: number
  readScroll?: () => number; initialSearch?: string
}>()
const shortcuts: Record<string, ToolCollection['id'][]> = {
  relationships: ['zodiac', 'bazi', 'astrology', 'connections'],
  divination: ['tarot', 'divination'],
}
const key = computed(() => props.view + ':' + (props.collection?.id || ''))
const stored = directoryMemory.get(key.value)
const search = ref(props.initialSearch ?? stored?.search ?? '')
const filter = ref(stored?.filter || '')
const searchFocused = ref(false)
const reducedMotion = useReducedMotion()

const words = computed(() => catalogWords(search.value))
const collections = computed(() => {
  const allowed = props.collection ? [props.collection.id] : shortcuts[props.view]
  return toolCollections.filter(item => (!allowed || allowed.includes(item.id))
    && (item.id !== 'connections' || matchingAvailable.value))
})
const visibleCollections = computed(() => collections.value.filter(item => !filter.value || item.id === filter.value))
const allMatches = computed(() => searchTools(words.value, collections.value.map(item => item.id))
  .filter(tool => tool.status !== '暂不开放'))
const matches = computed(() => allMatches.value.filter(item => !filter.value || item.collection === filter.value))
const results = computed(() => words.value.length ? [{ id: 'results', title: '匹配工具', tools: matches.value }]
  : visibleCollections.value.map(item => ({
    id: item.id, title: item.title, tools: matches.value.filter(tool => tool.collection === item.id),
  })))
const matchingConcerns = computed(() => props.view === 'index' && !filter.value ? searchConcerns(words.value).map(item => item.id) : [])
const topicScope = computed(() => {
  const selected = props.collection?.id || filter.value
  return selected === 'tarot' || selected === 'divination' ? selected : undefined
})
const showTopics = computed(() => Boolean(topicScope.value) || (!filter.value && ['index', 'divination'].includes(props.view)))
const hasTopics = computed(() => showTopics.value && matchingTopics(search.value, topicScope.value).length > 0)
const suggestions = ['跳槽', '沟通', '生日', '农历']
const counts = computed(() => Object.fromEntries(collections.value.map(category => [category.id, allMatches.value.filter(item => item.collection === category.id).length])))

function remember() {
  directoryMemory.set(key.value, { search: search.value, filter: filter.value, top: props.readScroll?.() || 0 })
}

async function restore() {
  const previous = directoryMemory.get(key.value)
  if (!previous?.top) return
  await nextTick()
  uni.pageScrollTo({ scrollTop: previous.top, duration: 0 })
}

watch(key, () => {
  const existing = directoryMemory.get(key.value)
  search.value = props.initialSearch ?? existing?.search ?? ''
  filter.value = existing?.filter || ''
  void restore()
})
watch([search, filter], remember)
function appear() {
  void restore()
  void refreshMatchingAvailability()
}

watch(() => props.appearance, appear)
onMounted(appear)
onActivated(restore)

async function showResults() {
  // #ifdef MP-WEIXIN
  uni.hideKeyboard()
  // #endif
  await nextTick()
  uni.pageScrollTo({ selector: '#explore-results', duration: reducedMotion.value ? 0 : 250 })
}

function chooseCollection(id: string) {
  filter.value = id
  void showResults()
}

function suggest(value: string) {
  filter.value = ''
  search.value = value
  void showResults()
}
</script>

<template>
  <view class="explore-directory" :class="{ 'explore-detail': collection, 'reduce-motion': reducedMotion }">
    <view class="explore-frame content-width">
      <view class="explore-intro">
        <text class="explore-title" role="heading" aria-level="1">{{ title }}</text>
        <text v-if="collection" class="explore-description">{{ collection.id === 'connections' && !matchingAvailable
          ? '真人匹配当前暂停开放。' : collection.description }}</text>
        <view class="explore-search" :class="{ 'is-focused': searchFocused }">
          <view class="explore-search-icon" aria-hidden="true" />
          <input v-model="search" class="explore-search-input" placeholder="搜索跳槽、生日、农历等"
            placeholder-style="color: #c8b9d3" maxlength="60" aria-label="搜索主题或功能" confirm-type="search"
            @focus="searchFocused = true" @blur="searchFocused = false" @confirm="showResults" />
          <button v-if="search" class="explore-clear" role="button" tabindex="0" aria-label="清空搜索"
            @tap="search = ''" @keydown.enter.prevent="search = ''" @keydown.space.prevent="search = ''">×</button>
        </view>
      </view>

      <ResultLinks v-if="view === 'index'" class="directory-result-links" from="explore" @leaving="remember" />

      <view v-if="matchingConcerns.length" class="explore-concerns" @click="remember" @tap="remember">
        <SectionHeading title="你想了解什么？" />
        <ConcernGrid :ids="matchingConcerns" />
      </view>

      <view class="explore-results" @click="remember" @tap="remember">
        <view id="explore-results" class="page-scroll-anchor" aria-hidden="true" />
        <view class="explore-layout">
          <view class="explore-filters" aria-label="工具分类">
            <button v-if="!collection" class="chip explore-filter" :class="{ selected: !filter }"
              :aria-pressed="!filter" role="button" tabindex="0" @tap="chooseCollection('')" @keydown.enter.prevent="chooseCollection('')">全部工具</button>
            <button v-for="group in collections" :key="group.id" class="chip explore-filter"
              :class="{ selected: filter === group.id || collection }" :aria-pressed="filter === group.id || !!collection"
              role="button" tabindex="0" @tap="chooseCollection(group.id)" @keydown.enter.prevent="chooseCollection(group.id)">
              <AppIcon :glyph="group.glyph" /><text>{{ group.title }}</text><text v-if="words.length" class="small">{{ counts[group.id] }}</text>
            </button>
          </view>
          <view class="explore-body stack">
            <view v-if="matches.length" class="explore-sections">
              <view v-for="result in results" :key="result.id">
                <view class="explore-section-heading">
                  <text class="explore-section-title" role="heading" aria-level="2">{{ result.title }}</text>
                </view>
                <view class="explore-tool-grid">
                  <NavLink v-for="tool in result.tools" :key="urlFor(tool.to)" class="explore-card-link" :to="tool.to">
                    <view class="explore-tool" hover-class="explore-pressed">
                      <image class="explore-tool-texture" :src="silkTexture" mode="aspectFill" aria-hidden="true" />
                      <view class="explore-tool-icon"><AppIcon :glyph="tool.glyph" /></view>
                      <view class="explore-tool-copy">
                        <text class="explore-tool-name">{{ tool.title }}</text>
                        <text class="explore-tool-description">{{ tool.description }}</text>
                        <text class="explore-meta">{{ tool.status === '暂不开放' ? tool.status : (tool.status ? tool.status + ' · ' : '') + (tool.needs ? '需要' + tool.needs : '可直接体验') }}</text>
                      </view>
                    </view>
                  </NavLink>
                </view>
              </view>
            </view>
            <view v-else-if="!hasTopics && (filter || collection || !matchingConcerns.length)" class="explore-empty">
              <text>没有找到相关功能</text>
              <view class="chips">
                <button v-for="item in suggestions" :key="item" class="chip" @tap="suggest(item)">{{ item }}</button>
              </view>
              <button class="link" @tap="suggest('')">清空搜索</button>
            </view>
            <TopicsList v-if="showTopics" :search="search" :scope="topicScope" />
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.explore-directory {
  min-height: min(100vh, 730px);
  padding-bottom: 6px;
}
.explore-frame { position: relative; }
.explore-concerns { margin-bottom: 25px; }
.explore-intro {
  display: flex;
  min-height: clamp(285px, 26vw, 376px);
  flex-direction: column;
  align-items: flex-start;
  justify-content: center;
  gap: 15px;
  max-width: 590px;
  padding: 30px 0 35px;
}
.explore-title {
  margin-left: -.04em;
  color: #fff2e8;
  font: 700 clamp(49px, 6.2vw, 87px)/1.08 var(--serif);
  letter-spacing: .085em;
  text-shadow: 0 0 15px #0b0613d9, 0 4px 5px #0b0613dc, 0 13px 28px #0b0613d4;
}
.explore-description {
  color: #e1d5e9;
  max-width: 440px;
  font-size: 16px;
  text-shadow: 0 1px 6px #100b1c, 0 0 13px #100b1c;
}
.explore-search {
  display: flex;
  align-items: center;
  width: min(100%, 468px);
  min-height: 54px;
  margin-top: 7px;
  padding: 0 0 0 17px;
  gap: 13px;
  color: #e9c788;
  border: 1px solid #bb935d9c;
  border-radius: 11px;
  background: linear-gradient(145deg, #1b12288f, #2b1c389e);
  box-shadow: inset 0 2px 10px #08050db6, 0 10px 25px #08050c75;
  transition: border-color 170ms ease, box-shadow 170ms ease;
}
.directory-result-links { margin: 0 0 20px; }
.explore-search.is-focused {
  border-color: #e9c788;
  box-shadow: inset 0 2px 10px #08050d99, 0 0 0 3px #c5b6e235, 0 10px 25px #08050c75;
}
.explore-search-icon {
  position: relative;
  flex: 0 0 15px;
  width: 15px;
  height: 15px;
  border: 1.5px solid currentColor;
  border-radius: 50%;
}
.explore-search-icon::after {
  content: '';
  position: absolute;
  right: -5px;
  bottom: -3px;
  width: 7px;
  height: 1.5px;
  transform: rotate(45deg);
  background: currentColor;
  border-radius: 1px;
}
.explore-search-input { flex: 1; min-width: 0; height: 50px; padding-right: 12px; font-size: 15px; color: #fff5f7; }
.explore-clear {
  display: grid;
  flex-shrink: 0;
  width: 46px;
  height: 48px;
  place-items: center;
  background: transparent;
  color: #ebcd9b;
  font-size: 24px;
}
.explore-clear:active { color: #fff1c8; }
.explore-results { position: relative; }
.explore-tool-grid { display: grid; gap: 13px; }
.explore-tool-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.explore-sections { display: grid; gap: 25px; }
.explore-section-heading { margin-bottom: 11px; }
.explore-detail .explore-intro { min-height: clamp(228px, 21vw, 304px); }
.explore-section-title {
  color: #fff3eb;
  font: 700 25px/1.24 var(--serif);
  letter-spacing: .045em;
  text-shadow: 0 2px 8px #090612;
}
.explore-tool {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  color: #faedf7;
  border: 1px solid #b6937359;
  border-radius: 10px;
  background: var(--translucent-card);
  box-shadow: inset 0 1px 0 #f5c99026, inset 0 -2px 0 #0c081269, 0 7px 17px #0a06117d;
  transition: transform 170ms ease, border-color 170ms ease, box-shadow 170ms ease;
  display: grid;
  grid-template-columns: 50px minmax(0, 1fr);
  align-items: center;
  min-height: 105px;
  height: 100%;
  gap: 11px;
  padding: 13px 11px;
}
.explore-tool-texture {
  position: absolute;
  z-index: -1;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: .24;
  pointer-events: none;
}
.explore-card-link { display: block; min-width: 0; }
.explore-tool-icon {
  display: grid;
  place-items: center;
  width: 50px;
  height: 50px;
  border-radius: 10px;
  border: 1px solid #cb9f636e;
  background: radial-gradient(ellipse at 68% 15%, #be926338, #37233a7a 58%, #100b1c96);
  box-shadow: inset 0 1px #efd4a139, inset 0 -3px 6px #08050963, 0 5px 12px #10091470;
}
.explore-tool-icon .app-icon { width: 35px; height: 35px; }
.explore-tool-copy { display: grid; grid-template-columns: minmax(0, 1fr); gap: 4px; }
.explore-tool-name {
  color: #fff0e6;
  font: 700 18px/1.27 var(--serif);
  text-shadow: 0 2px 7px #08050e;
}
.explore-tool-description { color: #e4d7ec; font-size: 13px; line-height: 1.45; text-shadow: 0 1px 6px #0b0712; }
.explore-tool:active, .explore-pressed {
  transform: translateY(2px);
  border-color: #cdaa74b5;
  box-shadow: inset 0 1px 6px #0c071694, 0 3px 7px #0b0615;
}
@media (hover: hover) {
  .explore-tool:hover {
    transform: translateY(-3px);
    border-color: #e3bd7ab6;
    box-shadow: inset 0 1px #ffdab94a, 0 14px 25px #0906129e;
  }
}
.explore-card-link:focus-visible, .explore-clear:focus-visible {
  outline: 2px solid #c5b6e2;
  outline-offset: 2px;
}
.explore-empty {
  display: grid;
  justify-items: center;
  gap: 9px;
  min-height: 182px;
  align-content: center;
  border: 1px solid #ae8d6466;
  border-radius: 10px;
  color: #e2d5ea;
  background: #21152f83;
}
.reduce-motion .explore-tool { transition: none; }
.reduce-motion .explore-tool:hover { transform: none; }
@media (prefers-reduced-motion: reduce) {
  .explore-search, .explore-tool { transition: none; }
  .explore-tool:hover { transform: none; }
}
@media (max-width: 767px) {
  .explore-intro { min-height: clamp(224px, 61vw, 290px); gap: 12px; padding: 34px 0 21px; }
  .explore-title { font-size: clamp(43px, 10.6vw, 61px); }
  .explore-description { width: 100%; max-width: 276px; font-size: 14px; }
  .explore-search { width: 100%; margin-top: 10px; min-height: 49px; }
  .explore-search-input { height: 47px; font-size: 14px; }
  .explore-search-icon { flex-basis: 13px; width: 13px; height: 13px; }
  .explore-clear { height: 44px; }
  .explore-detail .explore-intro { min-height: 192px; }
  .explore-section-title { font-size: 22px; }
  .explore-tool-grid { grid-template-columns: minmax(0, 1fr); gap: 8px; }
  .explore-tool { grid-template-columns: 34px minmax(0, 1fr); gap: 7px; min-height: 94px; padding: 10px 7px; }
  .explore-tool-icon { width: 34px; height: 36px; border-radius: 6px; }
  .explore-tool-icon .app-icon { width: 26px; height: 26px; }
  .explore-tool-name { font-size: 16px; }
  .explore-tool-description { font-size: 12px; }
}
.explore-layout { display: grid; grid-template-columns: minmax(170px, 218px) minmax(0, 1fr); gap: 18px; align-items: start; }
.explore-filters {
  position: sticky; top: calc(var(--shell-header-height) + 12px); align-self: start;
  display: grid; gap: 5px; max-height: calc(100vh - var(--shell-header-height) - 32px);
  overflow: auto; padding: 7px; border: 1px solid #bd956755; border-radius: 11px; background: #21162cee;
}
.explore-filter { min-height: 39px; padding: 4px 8px; display: flex; align-items: center; gap: 8px; text-align: left; justify-content: flex-start; }
.explore-filter .app-icon { width: 23px; height: 23px; }
.explore-filter.selected { background: #533a47; border-color: #dfb575; color: #fff1ca; }
.explore-meta { color: #e8ca98; font-size: 12px; overflow-wrap: anywhere; }
.explore-results-title { margin-bottom: 9px; }
.explore-body { min-width: 0; }
@media (max-width: 767px) {
  .explore-layout { grid-template-columns: minmax(0, 1fr); gap: 10px; }
  .explore-filters { position: static; display: flex; flex-wrap: nowrap; overflow-x: auto; padding: 4px; }
  .explore-filter { flex: 0 0 auto; min-height: 44px; white-space: nowrap; }
  .explore-tool { min-height: 82px; }
}
</style>
