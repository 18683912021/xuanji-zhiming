<script setup lang="ts">
import { computed, ref } from 'vue'
import { onHide, onLoad, onShow } from '@dcloudio/uni-app'
import { activateToday } from '../../features/calendar/todayClock'
import AppShell from '../../components/AppShell.vue'
import SceneImage from '../../components/SceneImage.vue'
import NavLink from '../../components/NavLink.vue'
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
import { concernDestination, findConcern } from '../../features/catalog/concerns'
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
const atlas = ref<{ leavePhotoPage: () => void }>()
onHide(() => atlas.value?.leavePhotoPage())
const isTarot = computed(() => ['tarot', 'daily', 'deck', 'card'].includes(view.value))
const liuyaoExample = computed(() => view.value === 'liuyao' && query.value.example === '1')
const concern = computed(() => findConcern(query.value.topic))
const collection = computed(() => {
  if (view.value === 'tarot') return destination('explore')
  if (isTarot.value) return collectionDestination('tarot')
  return collectionDestination(['liuyao', 'oracle', 'dice', 'book'].includes(view.value) ? 'divination' : 'self')
})
const returnLabel = computed(() => {
  if (liuyaoExample.value) return '返回起卦'
  if (concern.value) return '返回' + concern.value.title
  if (view.value === 'tarot') return '返回探索'
  if (isTarot.value) return '返回塔罗占卜'
  return undefined
})
</script>
<template>
  <AppShell
    section="divination"
    :title="isTarot ? undefined : titles[view]"
    :back-label="returnLabel"
    :back-to="liuyaoExample ? destination('divination', 'liuyao') : concern ? concernDestination(concern.id) : collection"
    detail
  >
    <template v-if="isTarot || ['liuyao', 'oracle', 'dream', 'mbti', 'wishes'].includes(view)" #backdrop>
      <TarotBackdrop v-if="isTarot" />
      <view v-else-if="view === 'mbti'" class="preference-sky"><SceneImage scene="explore" /></view>
      <view v-else-if="view === 'wishes'" class="wish-lantern"><SceneImage scene="wishes" /></view>
      <view v-else-if="view === 'dream'" class="dream-mist" aria-hidden="true"><view class="dream-moon" /></view>
      <view v-else class="liuyao-desk"><SceneImage scene="liuyao" /></view>
    </template>
    <CultureAtlas v-if="view === 'palm' || view === 'face'" :key="view" ref="atlas" :kind="view" :entry="query.entry" />
    <WishWorkspace v-else-if="view === 'wishes'" :initial="query.tab" />
    <PersonalityWorkspace v-else-if="view === 'mbti'" :key="query.mode || query.restart || 'mbti'" :query="query" />
    <TarotExperience v-else-if="isTarot" :title="view === 'card' ? titles.deck! : titles[view]!" :key="view" :view="view" :spread="query.spread" :id="query.id" :topic="concern?.id" :orientation-hint="query.orientation" :restart="query.restart === '1'" />
    <LiuyaoExample v-else-if="liuyaoExample" />
    <LiuyaoExperience v-else-if="view === 'liuyao'" :placeholder="concern?.question" :restart="query.restart === '1'" />
    <OracleExperience v-else-if="view === 'oracle'" :key="query.oracleTopic || concern?.id || 'oracle'"
      :concern-id="concern?.id" :topic="query.oracleTopic" :restart="query.restart === '1'" />
    <DrawExperience v-else-if="view === 'dice' || view === 'book'" :key="view" :kind="view" :placeholder="concern?.question" />
    <DivinationTools v-else :key="view + (concern?.id || '')" :view="view" :concern-id="concern?.id" :restart="query.restart === '1'" />
    <view v-if="view === 'liuyao' && !liuyaoExample" class="content-width">
      <NavLink class="link" :to="destination('divination', 'liuyao', { example: '1' })">查看古籍对照例盘</NavLink>
    </view>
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
.preference-sky { position: absolute; inset: 0; }
.preference-sky::after { content: ''; position: absolute; inset: 0; background: linear-gradient(180deg,#170e2266,#160f22c9); }
.dream-mist { position: absolute; inset: 0; overflow: hidden; background: radial-gradient(ellipse at 82% 27%, #69507460, transparent 54%), linear-gradient(160deg, #20172d, #130e1d); }
.dream-moon { position: absolute; right: 15%; top: 13%; width: min(34vw, 340px); aspect-ratio: 1; border-radius: 50%; background: radial-gradient(circle at 36% 32%, #ddc6e587, #a68aae27 62%, #8a71a811 73%); box-shadow: 0 0 75px #c2a1d242; }
.dream-mist::after { content: ''; position: absolute; inset: 18% -15% 0; background: radial-gradient(ellipse at 30% 47%, #65506c70, transparent 37%), radial-gradient(ellipse at 76% 36%, #ac8bb63a, transparent 44%); }
</style>
