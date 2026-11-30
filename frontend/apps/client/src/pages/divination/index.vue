<script setup lang="ts">
import { computed, ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import AppShell from '../../components/AppShell.vue'
import DivinationTools from '../../features/divination/DivinationTools.vue'
import TarotBackdrop from '../../features/divination/TarotBackdrop.vue'
import TarotExperience from '../../features/divination/TarotExperience.vue'
import Activities from '../../features/divination/Activities.vue'
import { collectionDestination } from '../../features/catalog/tools'
import { concernDestination, findConcern } from '../../features/catalog/concerns'
import { destination, type Query } from '../../shared/navigation'

const query = ref<Query>({})
onLoad((params) => {
  query.value = params || {}
})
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
  wishes: '许愿与接好运',
  mbti: 'MBTI 测试',
  palm: '手相文化解读',
  face: '面相文化解读',
}
const view = computed(() => (query.value.view && Object.prototype.hasOwnProperty.call(titles, query.value.view) ? query.value.view : 'tarot'))
const isTarot = computed(() => ['tarot', 'daily', 'deck', 'card'].includes(view.value))
const concern = computed(() => findConcern(query.value.topic))
const collection = computed(() => view.value==='tarot' ? destination('explore') : view.value==='card' ? destination('divination','deck') : collectionDestination(
  ['tarot', 'daily', 'deck', 'card'].includes(view.value) ? 'tarot'
    : ['liuyao', 'oracle', 'dice', 'book'].includes(view.value) ? 'divination' : 'self',
))
</script>
<template>
  <AppShell section="divination" :title="isTarot ? undefined : titles[view]" :back-to="concern ? concernDestination(concern.id) : collection" detail>
    <template v-if="isTarot" #backdrop><TarotBackdrop /></template>
    <Activities v-if="['wishes', 'mbti', 'palm', 'face'].includes(view)" :view="view" />
    <TarotExperience v-else-if="isTarot" :title="view === 'card' ? titles.deck! : titles[view]!" :key="view" :view="view" :spread="query.spread" :id="query.id" :topic="concern?.id" :orientation-hint="query.orientation" />
    <DivinationTools v-else :key="view + (concern?.id || '')" :view="view" :concern-id="concern?.id" />
  </AppShell>
</template>
