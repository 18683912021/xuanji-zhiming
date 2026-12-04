<script setup lang="ts">
import { computed, ref } from 'vue'
import { onHide, onLoad, onPageScroll, onShow } from '@dcloudio/uni-app'
import { activateToday } from '../../features/calendar/todayClock'
import AppShell from '../../components/AppShell.vue'
import SceneImage from '../../components/SceneImage.vue'
import DivinationTools from './DivinationTools.vue'
import DrawExperience from './DrawExperience.vue'
import TarotBackdrop from '../../features/divination/TarotBackdrop.vue'
import LiuyaoExample from './LiuyaoExample.vue'
import TarotExperience from './TarotExperience.vue'
import LiuyaoExperience from './LiuyaoExperience.vue'
import OracleExperience from './OracleExperience.vue'
import WishWorkspace from './WishWorkspace.vue'
import PersonalityWorkspace from './PersonalityWorkspace.vue'
import CultureAtlas from './CultureAtlas.vue'
import { collectionDestination } from '../../features/catalog/tools'
import { reportPreviewContext, reportReturn } from '../../features/ai/reportThemes'
import { concernReturn, findConcern } from '../../features/catalog/concerns'
import { destination, type Query } from '../../shared/navigation'

const query = ref<Query>({})
onLoad((params) => {
  query.value = params || {}
})
onShow(() => { if (query.value.view === 'daily') activateToday() })
const titles: Record<string, string> = {
  tarot: '塔罗占卜',
  daily: '每日塔罗',
  deck: '塔罗牌义图鉴',
  card: '塔罗牌义',
  liuyao: '六爻问事',
  oracle: '占卜问签',
  dice: '星座骰子',
  book: '答案之书',
  dream: 'AI 解梦',
  wishes: '私人许愿',
  mbti: '四维性格测验',
  palm: '手相文化图鉴',
  face: '面相文化图鉴',
}
const view = computed(() => (query.value.view && Object.prototype.hasOwnProperty.call(titles, query.value.view) ? query.value.view : 'tarot'))
const wish = ref<InstanceType<typeof WishWorkspace>>()
onShow(() => wish.value?.resumeWall())
const atlas = ref<{ leavePhotoPage: () => void }>()
let scrollTop = 0
onPageScroll(({ scrollTop: value }) => { scrollTop = value })
onHide(() => atlas.value?.leavePhotoPage())
const isTarot = computed(() => ['tarot', 'daily', 'deck', 'card'].includes(view.value))
const liuyaoExample = computed(() => view.value === 'liuyao' && query.value.example === '1')
const concern = computed(() => findConcern(query.value.topic))
const previousReport = computed(() => reportReturn(query.value))
const reportContext = computed(() => reportPreviewContext(query.value))
const lightTool = computed(() => ['dice', 'book', 'dream'].includes(view.value))
const collection = computed(() => {
  if (query.value.from === 'tarot-topic') return destination('explore', 'topic', { id: 'tarot' })
  if (query.value.from === 'daily-tarot') return destination('divination', 'daily')
  if (view.value === 'wishes' && query.value.entry) return destination('divination', 'wishes', { tab: 'wall', near: query.value.entry })
  if (view.value === 'wishes' && query.value.from === 'mine') return destination('account')
  if (query.value.from === 'home') return destination('home')
  if (query.value.from === 'records' && lightTool.value) return destination('account', 'records', {
    mode: query.value.mode === 'drafts' ? 'drafts' : undefined,
    kind: query.value.mode === 'drafts' ? undefined : view.value,
  })
  if (query.value.from === 'favorites' && ['palm', 'face'].includes(view.value)) return destination('account', 'favorites')
  if (query.value.from === 'explore') return destination('explore')
  if (view.value === 'card') return destination('divination', 'deck')
  if (isTarot.value) return collectionDestination('tarot')
  return collectionDestination(['liuyao', 'oracle', 'dice', 'book'].includes(view.value) ? 'divination' : 'self')
})
const returnLabel = computed(() => {
  if (liuyaoExample.value) return '返回起卦'
  if (previousReport.value) return '返回报告预览'
  if (query.value.from === 'tarot-topic') return '返回专题预览'
  if (query.value.from === 'daily-tarot') return '返回今日一张'
  if (view.value === 'wishes' && query.value.entry) return '返回愿望墙'
  if (view.value === 'wishes' && query.value.from === 'mine') return '返回我的'
  if (query.value.from === 'home') return '返回首页'
  if (query.value.from === 'records' && lightTool.value) return query.value.mode === 'drafts' ? '返回未完成体验' : '返回体验记录'
  if (query.value.from === 'favorites' && ['palm', 'face'].includes(view.value)) return '返回收藏'
  if (query.value.from === 'explore') return '返回探索'
  if (concern.value && query.value.from === 'concern') return '返回' + concern.value.title
  if (view.value === 'card') return '返回塔罗牌义图鉴'
  if (isTarot.value) return '返回塔罗工具'
  return undefined
})
</script>
<template>
  <AppShell
    section="divination"
    :nav-section="query.from === 'favorites' && (view === 'face' || view === 'palm') ? 'account' : query.from === 'home' ? 'home' : 'explore'"
    :title="isTarot ? undefined : view === 'wishes' && query.tab === 'wall' ? '愿望墙' : titles[view]"
    :back-label="returnLabel"
    :back-to="liuyaoExample ? destination('divination', 'liuyao', { ...reportContext, from: query.from, topic: query.topic }) : previousReport || concernReturn(query) || collection"
    detail
  >
    <template v-if="isTarot || ['liuyao', 'oracle', 'dice', 'book', 'dream', 'mbti', 'wishes'].includes(view)" #backdrop>
      <TarotBackdrop v-if="isTarot" />
      <view v-else-if="view === 'mbti'" class="quiet-backdrop preference-backdrop"><SceneImage scene="personality" /></view>
      <view v-else-if="view === 'wishes'" class="wish-lantern"><SceneImage scene="wishes" /></view>
      <view v-else-if="view === 'dream'" class="quiet-backdrop"><SceneImage scene="dream" /></view>
      <view v-else-if="view === 'oracle' || view === 'dice' || view === 'book'" class="quiet-backdrop tool-scene"><SceneImage :scene="view" /></view>
      <view v-else class="liuyao-desk"><SceneImage scene="liuyao" /></view>
    </template>
    <CultureAtlas v-if="view === 'palm' || view === 'face'" :key="view" ref="atlas" :kind="view" :entry="query.entry" :from="query.from" :topic="query.topic" />
    <WishWorkspace v-else-if="view === 'wishes'" :key="[query.tab, query.entry, query.near].join(':')" ref="wish"
      :initial="query.tab" :resume="query.resume" :wall-id="query.entry" :wall-near="query.near" :read-scroll="() => scrollTop" />
    <PersonalityWorkspace v-else-if="view === 'mbti'" :key="[view, query.mode, query.type, query.start, query.restart].join(':')" :query="query" />
    <TarotExperience v-else-if="isTarot" :title="view === 'card' ? titles.deck! : titles[view]!" :key="[view, query.spread, concern?.id].join(':')" :view="view" :spread="query.spread" :id="query.id" :topic="concern?.id" :origin="query.from" :from-concern="query.from === 'concern' && !!concern" :orientation-hint="query.orientation" :restart="query.restart === '1'" :round="query.round" :report-context="reportContext" />
    <LiuyaoExample v-else-if="liuyaoExample" />
    <LiuyaoExperience v-else-if="view === 'liuyao'" :placeholder="concern?.question" :origin="query.from" :topic="query.topic" :restart="query.restart === '1'" :report-context="reportContext" />
    <OracleExperience v-else-if="view === 'oracle'" :key="query.oracleTopic || concern?.id || 'oracle'"
      :concern-id="concern?.id" :topic="query.oracleTopic" :origin="query.from" :restart="query.restart === '1'" />
    <DrawExperience v-else-if="view === 'dice' || view === 'book'" :key="view" :kind="view" :placeholder="concern?.question" :query="query" />
    <DivinationTools v-else :key="view + (concern?.id || '')" :query="query" />
  </AppShell>
</template>

<style scoped>
.wish-lantern { position:absolute; inset:0; background:#100b1c; }
.wish-lantern::after { content:''; position:absolute; inset:0; background:linear-gradient(0deg,#100b1cba,transparent 65%); }
/* #ifdef H5 */
@media (min-width:768px) {
  .wish-lantern { background:radial-gradient(ellipse at 75% 18%,#35233d,#100b1c 65%); }
  .wish-lantern :deep(.scene-image) { display:none; }
}
/* #endif */
.liuyao-desk { position: absolute; inset: 0; }
.liuyao-desk::after { content: ''; position: absolute; inset: 0; background: linear-gradient(0deg, #100b1cb3, transparent 58%); }
.quiet-backdrop { position: absolute; inset: 0; background: var(--night); }
.quiet-backdrop::after {
  position: absolute;
  inset: 0;
  background: linear-gradient(180deg, #100b1c32, #100b1c50 45%, #100b1ce6);
  content: '';
}
@media (max-width: 767px) {
  .preference-backdrop :deep(.scene-image) {
    position: absolute;
    top: -10px;
    right: 0;
    width: min(43vw, 190px);
    height: 185px;
  }
}
</style>
