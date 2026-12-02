<script lang="ts">
interface DirectoryState { search: string; filter: string; top: number; trigger?: string }
const directoryMemory = new Map<string, DirectoryState>()
</script>

<script setup lang="ts">
import { computed, nextTick, onActivated, onMounted, ref, watch, type ComponentPublicInstance } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import NavLink from '../../components/NavLink.vue'
import SectionHeading from '../../components/SectionHeading.vue'
import { preferences } from '../../features/account/state'
import { allowsReport, loadReportTemplates, type ReportTemplate } from '../../features/ai/reports'
import ConcernGrid from '../../features/catalog/ConcernGrid.vue'
import TopicsList from '../../features/catalog/TopicsList.vue'
import { catalogWords, searchConcerns, searchTools } from '../../features/catalog/search'
import { collectionDestination, toolCollections, type Tool, type ToolCollection } from '../../features/catalog/tools'
import { matchingTopics } from '../../features/divination/lightDraw'
import { useDailyTarot } from '../../features/divination/dailyTarot'
import { readings } from '../../features/divination/records'
import { matchingAvailable, refreshMatchingAvailability } from '../../features/social/availability'
import { live } from '../../shared/api'
import { silkTexture } from '../../shared/artwork'
import { restorePageViewport } from '../../shared/listViewport'
import { destination, urlFor } from '../../shared/navigation'
import { useReducedMotion } from '../../shared/reducedMotion'

const props = defineProps<{
  view: string; title: string; collection?: ToolCollection; appearance?: number
  readScroll?: () => number; initialSearch?: string
}>()
const shortcuts: Record<string, ToolCollection['id'][]> = {
  relationships: ['bazi', 'connections'],
  divination: ['tarot', 'divination'],
}
const key = computed(() => props.view + ':' + (props.collection?.id || ''))
const stored = directoryMemory.get(key.value)
const search = ref(props.initialSearch ?? stored?.search ?? '')
const filter = ref(stored?.filter || '')
const searchFocused = ref(false)
const frame = ref<ComponentPublicInstance>()
const reducedMotion = useReducedMotion()
const { action: dailyAction } = useDailyTarot(!props.collection || props.collection.id === 'tarot')

const words = computed(() => catalogWords(search.value))
const activeCollection = computed(() => props.collection?.id || filter.value)
const collections = computed(() => {
  const allowed = props.collection ? [props.collection.id] : shortcuts[props.view]
  return toolCollections.filter(item => !allowed || allowed.includes(item.id))
})
const visibleCollections = computed(() => collections.value.filter(item => !filter.value || item.id === filter.value))

function includeTool(tool: Tool) {
  if (props.view === 'relationships' && !tool.relationship) return false
  if (tool.to.section === 'social' && ['matching', 'birthday'].includes(tool.to.view || '')) return matchingAvailable.value
  if (tool.to.section === 'social' && tool.to.view === 'invite') return live
  if (toolStatus(tool) === '暂不开放') return activeCollection.value === 'astrology'
  return true
}

const allMatches = computed(() => searchTools(words.value, collections.value.map(item => item.id), includeTool))
const matches = computed(() => allMatches.value.filter(item => !filter.value || item.collection === filter.value))
const results = computed<{ id: string; title?: string; collection?: ToolCollection; tools: Tool[] }[]>(() =>
  words.value.length || props.view === 'relationships'
    ? [{ id: 'results', title: words.value.length ? '匹配工具' : undefined, tools: matches.value }]
    : visibleCollections.value.map(item => ({
      id: item.id, title: props.collection ? undefined : item.title,
      collection: item, tools: matches.value.filter(tool => tool.collection === item.id),
    })).filter(item => item.tools.length))
const matchingConcerns = computed(() => props.view === 'index' && !filter.value ? searchConcerns(words.value).map(item => item.id) : [])
const topicScope = computed(() => {
  const selected = activeCollection.value
  return selected === 'tarot' || selected === 'divination' ? selected : undefined
})
const showTopics = computed(() => Boolean(topicScope.value) || (!filter.value && ['index', 'divination'].includes(props.view)))
const hasTopics = computed(() => showTopics.value && matchingTopics(search.value, topicScope.value).length > 0)
const suggestions = ['跳槽', '生日', '今天']
const counts = computed(() => Object.fromEntries(collections.value.map(category => [category.id, allMatches.value.filter(item => item.collection === category.id).length])))

const examples = [
  { category: 'bazi', label: '看例盘里的 2027 年交运', to: destination('charts', 'bazi', { sample: '1', chapter: 'annual', year: '2027' }) },
  { category: 'tarot', label: '读星星正位的朋友关系例牌', to: destination('account', 'result', { sample: 'tarot' }) },
  { category: 'divination', label: '读家人之贲的财物例卦', to: destination('divination', 'liuyao', { example: '1' }) },
  { category: 'astrology', label: '试读公开本命盘', to: destination('charts', 'astro', { sample: '1' }) },
  { category: 'eastern', label: '试读紫微子时例盘', to: destination('charts', 'ziwei', { sample: 'rat' }) },
]
const activeExample = computed(() => !words.value.length && examples.find(item => item.category === activeCollection.value))
const sampleTemplate = ref<ReportTemplate>()
const reportDirectory = computed(() => activeCollection.value === 'reports')
watch(reportDirectory, async (active, _old, onCleanup) => {
  if (!active || !live || sampleTemplate.value) return
  let current = true
  onCleanup(() => { current = false })
  try {
    const templates = await loadReportTemplates()
    if (!current) return
    const examples = templates.filter(item => item.base_available && item.sample_summary)
    sampleTemplate.value = examples.find(item => item.id === 'love-style') || examples[0]
  } catch {
    // The report center remains available with its own retry action.
  }
}, { immediate: true })
const reportSource = computed(() => {
  const template = sampleTemplate.value
  return template && readings.state.value.find(item => allowsReport(template, item))
})

function toolTarget(tool: Tool) {
  const to = tool.to
  const sign = preferences.state.value.sign
  if (!sign) return to
  if (to.section === 'today' && to.view === 'fortune') return destination('today', 'fortune', { ...to.query, sign })
  if (to.section === 'explore' && ['zodiac', 'compatibility'].includes(to.view || '') && to.query?.lookup !== '1')
    return destination('explore', to.view, { ...to.query, id: to.query?.id || sign })
  return to
}

function toolStatus(tool: Tool) {
  return !live && tool.to.view === 'advanced' ? '暂不开放' : tool.status
}

function rowAction(tool: Tool) {
  if (toolStatus(tool) === '暂不开放') return '查看说明'
  if (tool.to.view === 'daily') return dailyAction.value
  return tool.action || '打开工具'
}

function remember(trigger?: string) {
  let top = props.readScroll?.() || 0
  // #ifdef H5
  top = window.scrollY
  // #endif
  directoryMemory.set(key.value, { search: search.value, filter: filter.value, top, trigger })
}

function rememberDeparture(top?: number) {
  const trigger = directoryMemory.get(key.value)?.trigger
  if (top === undefined) remember(trigger)
  else directoryMemory.set(key.value, { search: search.value, filter: filter.value, top, trigger })
}
defineExpose({ rememberDeparture })

function rememberTap(event: Event) {
  // #ifdef H5
  const link = event.target instanceof Element ? event.target.closest('a[href^="#"]') : null
  if (link) remember(link.getAttribute('href') || undefined)
  // #endif
  // #ifndef H5
  remember()
  // #endif
}

async function restore() {
  const previous = directoryMemory.get(key.value)
  if (!previous) return
  // #ifdef H5
  await nextTick()
  requestAnimationFrame(() => requestAnimationFrame(() => {
    const root = (frame.value?.$el || frame.value) as HTMLElement | undefined
    if (!root?.isConnected) return
    window.scrollTo(0, previous.top)
    if (previous.trigger) {
      const link = Array.from(root?.querySelectorAll('a[href]') || []).find(item => item.getAttribute('href') === previous.trigger)
      if (link instanceof HTMLElement) link.focus({ preventScroll: true })
    }
  }))
  // #endif
  // #ifndef H5
  await restorePageViewport(previous.top)
  // #endif
}

watch([key, () => props.initialSearch], () => {
  const existing = directoryMemory.get(key.value)
  search.value = props.initialSearch ?? existing?.search ?? ''
  filter.value = existing?.filter || ''
  void restore()
})
watch([search, filter], () => remember())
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
    <view ref="frame" class="explore-frame content-width" @click.capture="rememberTap" @tap="rememberTap">
      <view class="explore-intro">
        <text class="explore-title" role="heading" aria-level="1">{{ title }}</text>
        <text v-if="collection" class="explore-description">{{ collection.description }}</text>
        <view class="explore-search" :class="{ 'is-focused': searchFocused }">
          <view class="explore-search-icon" aria-hidden="true" />
          <input v-model="search" class="explore-search-input" placeholder="搜索跳槽、生日、农历等"
            placeholder-style="color: #c8b9d3" maxlength="60" aria-label="搜索主题或功能" confirm-type="search"
            @focus="searchFocused = true" @blur="searchFocused = false" @confirm="showResults" />
          <button v-if="search" class="explore-clear" role="button" tabindex="0" aria-label="清空搜索"
            @tap="search = ''" @keydown.enter.prevent="search = ''" @keydown.space.prevent="search = ''">×</button>
        </view>
      </view>

      <view v-if="matchingConcerns.length" class="explore-concerns">
        <SectionHeading title="你想了解什么？" />
        <ConcernGrid :ids="matchingConcerns" compact />
      </view>

      <view v-if="view === 'index' && !words.length" class="chips explore-shortcuts">
        <NavLink class="chip" :to="destination('explore', 'relationships')">关系工具</NavLink>
        <NavLink class="chip" :to="destination('explore', 'divination')">占卜工具</NavLink>
      </view>

      <view class="explore-results">
        <view id="explore-results" class="page-scroll-anchor" aria-hidden="true" />
        <view class="explore-layout" :class="{ 'without-filters': collection || view === 'relationships' }">
          <view v-if="!collection && view !== 'relationships'" class="explore-filters" aria-label="工具分类">
            <button class="chip explore-filter" :class="{ selected: !filter }"
              :aria-pressed="!filter" role="button" tabindex="0" @tap="chooseCollection('')" @keydown.enter.prevent="chooseCollection('')">全部工具</button>
            <button v-for="group in collections" :key="group.id" class="chip explore-filter"
              :class="{ selected: filter === group.id || collection }" :aria-pressed="filter === group.id || !!collection"
              role="button" tabindex="0" @tap="chooseCollection(group.id)" @keydown.enter.prevent="chooseCollection(group.id)">
              <AppIcon :glyph="group.glyph" /><text>{{ group.title }}</text><text v-if="words.length" class="small">{{ counts[group.id] }}</text>
            </button>
          </view>
          <view class="explore-body stack">
            <text v-if="!matchingAvailable && (view === 'relationships' || (collection?.id || filter) === 'connections')" class="notice">心动和同生日匹配当前暂停开放。</text>
            <NavLink v-if="activeExample" class="link" :to="activeExample.to"
              @tap="remember('#' + urlFor(activeExample.to))">{{ activeExample.label }}</NavLink>
            <NavLink v-if="reportDirectory && !words.length && sampleTemplate" class="panel stack explore-report" :to="destination('ai', 'preview', { id: sampleTemplate.id, source: reportSource?.id, topic: sampleTemplate.topic || undefined })">
              <text class="explore-tool-name">{{ sampleTemplate.name }}</text>
              <text>样例 · {{ sampleTemplate.sample_summary }}</text>
              <text class="explore-meta">所需资料 · {{ sampleTemplate.requires }}。生成前可查看所需额度。</text>
              <text class="explore-row-action">{{ reportSource ? '使用已有记录预览' : '查看完整样例' }}</text>
            </NavLink>
            <view v-if="matches.length" class="explore-sections">
              <view v-for="result in results" :key="result.id">
                <view v-if="result.title" class="explore-section-heading">
                  <text class="explore-section-title" role="heading" aria-level="2">{{ result.title }}</text>
                  <text v-if="result.collection" class="explore-category-purpose">{{ result.collection.description }}</text>
                  <NavLink v-if="result.collection" class="link" :to="collectionDestination(result.collection.id)">打开目录</NavLink>
                </view>
                <view class="explore-tool-grid">
                  <NavLink v-for="tool in result.tools" :key="urlFor(tool.to)" class="explore-card-link" :to="toolTarget(tool)"
                    @click="remember('#' + urlFor(toolTarget(tool)))" @tap="remember('#' + urlFor(toolTarget(tool)))">
                    <view class="explore-tool" hover-class="explore-pressed">
                      <image class="explore-tool-texture" :src="silkTexture" mode="aspectFill" aria-hidden="true" />
                      <view class="explore-tool-icon"><AppIcon :glyph="tool.glyph" /></view>
                      <view class="explore-tool-copy">
                        <text class="explore-tool-name">{{ tool.title }}</text>
                        <text v-if="tool.subtitle" class="explore-tool-subtitle">{{ tool.subtitle }}</text>
                        <text class="explore-tool-description">{{ tool.description }}</text>
                        <text class="explore-meta">{{ [toolStatus(tool), tool.needs || (!toolStatus(tool) ? '可直接体验' : '')].filter(Boolean).join(' · ') }}</text>
                      </view>
                      <text class="explore-row-action">{{ rowAction(tool) }}</text>
                    </view>
                  </NavLink>
                </view>
              </view>
            </view>
            <view v-else-if="!hasTopics && !matchingConcerns.length && words.length" class="explore-empty" role="status">
              <text>没有找到与「{{ search.trim() }}」匹配的功能</text>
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
.explore-concerns { margin-bottom: 12px; }
.explore-shortcuts { margin: 0 0 12px; }
.explore-intro {
  display: flex;
  min-height: clamp(160px, 17vw, 236px);
  flex-direction: column;
  align-items: flex-start;
  justify-content: center;
  gap: 15px;
  max-width: 590px;
  padding: 15px 0 17px;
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
.explore-tool-grid { grid-template-columns: minmax(0, 1fr); }
.explore-sections { display: grid; gap: 25px; }
.explore-section-heading { margin-bottom: 11px; display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 12px; }
.explore-detail .explore-intro { min-height: 0; }
.explore-category-purpose { color: #e4d7ec; font-size: 13px; }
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
  background: #21172deb;
  box-shadow: inset 0 1px 0 #f5c99026, inset 0 -2px 0 #0c081269, 0 7px 17px #0a06117d;
  transition: transform 170ms ease, border-color 170ms ease, box-shadow 170ms ease;
  display: grid;
  grid-template-columns: 50px minmax(0, 1fr) auto;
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
.explore-tool-subtitle { color: #e4d7ec; font-size: 12px; }
.explore-row-action { color: #f0d19a; font-weight: 650; font-size: 13px; text-decoration: underline; text-underline-offset: 3px; }
.explore-report { background: #21172df5; }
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
  .explore-intro { min-height: 0; gap: 7px; padding: 3px 0 12px; }
  .explore-title { font-size: clamp(34px, 9vw, 48px); }
  .explore-description { width: 100%; max-width: 276px; font-size: 14px; }
  .explore-search { width: 100%; margin-top: 2px; min-height: 49px; }
  .explore-search-input { height: 47px; font-size: 14px; }
  .explore-search-icon { flex-basis: 13px; width: 13px; height: 13px; }
  .explore-clear { height: 44px; }
  .explore-section-title { font-size: 22px; }
  .explore-tool-grid { grid-template-columns: minmax(0, 1fr); gap: 8px; }
  .explore-tool { grid-template-columns: 34px minmax(0, 1fr); gap: 5px 8px; min-height: 94px; padding: 8px; }
  .explore-tool > .explore-row-action { grid-column: 2; }
  .explore-tool-icon { grid-row: 1 / span 2; align-self: start; }
  .explore-tool-icon { width: 34px; height: 36px; border-radius: 6px; }
  .explore-tool-icon .app-icon { width: 26px; height: 26px; }
  .explore-tool-name { font-size: 16px; }
  .explore-tool-description { font-size: 12px; }
}
.explore-layout { display: grid; grid-template-columns: minmax(170px, 218px) minmax(0, 1fr); gap: 18px; align-items: start; }
.explore-layout.without-filters { grid-template-columns: minmax(0, 1fr); }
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
