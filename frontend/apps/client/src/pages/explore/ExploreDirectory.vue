<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import NavLink from '../../components/NavLink.vue'
import SectionHeading from '../../components/SectionHeading.vue'
import { preferences } from '../../features/account/state'
import ConcernGrid from '../../features/catalog/ConcernGrid.vue'
import { concerns } from '../../features/catalog/concerns'
import { collectionDestination, toolCollections, tools, type Tool, type ToolCollection } from '../../features/catalog/tools'
import { destination } from '../../shared/navigation'

const props = defineProps<{ view: string; title: string; collection?: ToolCollection }>()
const shortcuts: Record<string, ToolCollection['id'][]> = {
  relationships: ['zodiac', 'bazi', 'astrology', 'connections'],
  divination: ['tarot', 'divination'],
}
const report = tools.find((tool) => !tool.collection)

let silk = '/static/h5/explore/silk.webp'
// #ifdef MP-WEIXIN
silk = '/static/mp-weixin/silk.jpg'
// #endif

const search = ref('')
const searchFocused = ref(false)
watch([() => props.view, () => props.collection?.id], () => { search.value = '' })

const words = computed(() => search.value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean))
const matchingConcerns = computed(() => concerns.filter((item) => matches(item.title, item.description, item.keywords)).map((item) => item.id))
const collections = computed(() => {
  if (props.collection) return [props.collection]
  const allowed = shortcuts[props.view]
  return allowed ? toolCollections.filter((item) => allowed.includes(item.id)) : toolCollections
})
const sections = computed(() => {
  const result: { id: string; title: string; tools: Tool[] }[] = collections.value.map((collection) => ({
    id: collection.id,
    title: collection.title,
    tools: tools.filter((tool) => tool.collection === collection.id &&
      matches(collection.title, tool.title, tool.description, tool.keywords)),
  })).filter((section) => section.tools.length)
  if (props.view === 'index' && words.value.length && report && matches(report.title, report.description, report.keywords)) {
    result.push({ id: 'reports', title: '报告中心', tools: [report] })
  }
  return result
})
const introduction = computed(() => props.collection?.description || (
  props.view === 'relationships' ? '从星座配对、双方合盘或交友匹配入手。'
    : props.view === 'divination' ? '选一种方式，开始解读你关心的问题。'
      : '按主题找到你感兴趣的工具。'
))

function matches(...values: (string | undefined)[]) {
  const text = values.filter(Boolean).join(' ').toLocaleLowerCase()
  return words.value.every((word) => text.includes(word))
}

function showResults() {
  // #ifdef MP-WEIXIN
  uni.hideKeyboard()
  // #endif
  uni.pageScrollTo({ selector: '#explore-results', duration: preferences.state.value.reducedMotion ? 0 : 260 })
}
</script>

<template>
  <view class="explore-directory" :class="{ 'explore-detail': collection, 'reduce-motion': preferences.state.value.reducedMotion }">
    <view class="explore-frame content-width">
      <view class="explore-intro">
        <text class="explore-title" role="heading" aria-level="1">{{ title }}</text>
        <text class="explore-description">{{ introduction }}</text>
        <view v-if="!collection" class="explore-search" :class="{ 'is-focused': searchFocused }">
          <view class="explore-search-icon" aria-hidden="true" />
          <input
            v-model="search"
            class="explore-search-input"
            placeholder="搜索主题或功能"
            placeholder-style="color: #c8b9d3"
            aria-label="搜索主题或功能"
            confirm-type="search"
            @focus="searchFocused = true"
            @blur="searchFocused = false"
            @confirm="showResults"
          />
          <button v-if="search" class="explore-clear" aria-label="清空搜索" @tap="search = ''">×</button>
        </view>
      </view>

      <view class="explore-results">
        <view id="explore-results" class="page-scroll-anchor" aria-hidden="true" />
        <view v-if="view === 'index' && matchingConcerns.length" class="explore-concerns">
          <SectionHeading title="你想了解什么？" />
          <ConcernGrid :ids="matchingConcerns" />
        </view>
        <SectionHeading v-if="view === 'index' && !words.length" title="全部工具" />
        <view v-if="!collection && !words.length" class="explore-collection-grid">
          <NavLink v-for="item in collections" :key="item.id" class="explore-card-link"
            :to="collectionDestination(item.id)"
          >
            <view class="explore-tool" hover-class="explore-pressed">
              <image class="explore-tool-texture" :src="silk" mode="aspectFill" aria-hidden="true" />
              <view class="explore-tool-icon"><AppIcon :glyph="item.glyph" /></view>
              <view class="explore-tool-copy">
                <text class="explore-tool-name">{{ item.title }}</text>
                <text class="explore-tool-description">{{ item.description }}</text>
              </view>
            </view>
          </NavLink>
        </view>

        <view v-else-if="sections.length" class="explore-sections">
          <view v-for="section in sections" :key="section.id">
            <view v-if="!collection" class="explore-section-heading">
              <text class="explore-section-title" role="heading" aria-level="2">{{ section.title }}</text>
            </view>
            <view class="explore-tool-grid">
              <NavLink v-for="tool in section.tools" :key="tool.title" class="explore-card-link" :to="tool.to">
                <view class="explore-tool" hover-class="explore-pressed">
                  <image class="explore-tool-texture" :src="silk" mode="aspectFill" aria-hidden="true" />
                  <view class="explore-tool-icon"><AppIcon :glyph="tool.glyph" /></view>
                  <view class="explore-tool-copy">
                    <text class="explore-tool-name">{{ tool.title }}</text>
                    <text class="explore-tool-description">{{ tool.description }}</text>
                  </view>
                </view>
              </NavLink>
            </view>
          </view>
        </view>

        <view v-else-if="view !== 'index' || !matchingConcerns.length" class="explore-empty">
          <AppIcon name="explore" />
          <text>没有找到相关功能</text>
          <button class="link" @tap="search = ''">查看主题</button>
        </view>

        <view v-if="view === 'index' && !words.length && report" class="explore-report">
          <NavLink class="explore-report-link" :to="report.to">深度报告</NavLink>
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
.explore-collection-grid, .explore-tool-grid { display: grid; gap: 13px; }
.explore-collection-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.explore-tool-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.explore-sections { display: grid; gap: 25px; }
.explore-section-heading { margin-bottom: 11px; }
.explore-detail .explore-intro { min-height: clamp(228px, 21vw, 304px); }
.explore-report {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}
.explore-report-link { color: #efd19a; font-size: 14px; min-height: 44px; display: inline-flex; align-items: center; }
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
@media (max-width: 1050px) {
  .explore-collection-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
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
  .explore-collection-grid, .explore-tool-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }
  .explore-tool { grid-template-columns: 34px minmax(0, 1fr); gap: 7px; min-height: 94px; padding: 10px 7px; }
  .explore-tool-icon { width: 34px; height: 36px; border-radius: 6px; }
  .explore-tool-icon .app-icon { width: 26px; height: 26px; }
  .explore-tool-name { font-size: 16px; }
  .explore-tool-description { font-size: 12px; }
}
</style>
