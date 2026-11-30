<script setup lang="ts">
import { computed, onBeforeMount, ref, toRef } from 'vue'
import AppShell from '../../components/AppShell.vue'
import NavLink from '../../components/NavLink.vue'
import ToolCard from '../../components/ToolCard.vue'
import SelectField from '../../components/SelectField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import AppIcon from '../../components/AppIcon.vue'
import SignEntry from '../../features/catalog/SignEntry.vue'
import DateField from '../../components/DateField.vue'
import ExploreBackdrop from './ExploreBackdrop.vue'
import ExploreDirectory from './ExploreDirectory.vue'
import { birthdaySign, compatibility, signById, signs } from '../../features/catalog/zodiac'
import { findConcern } from '../../features/catalog/concerns'
import { collectionDestination, toolCollections } from '../../features/catalog/tools'
import { destination, go, type Query } from '../../shared/navigation'

const props = withDefaults(defineProps<{ query?: Query; entering?: boolean }>(), { query: () => ({}), entering: true })
const query = toRef(props, 'query')
const search = ref('')
const element = ref('全部')
const birth = ref('')
const first = ref('aries')
const second = ref('libra')
const ranking = ref(false)
const compared = ref(false)

onBeforeMount(() => {
  first.value = query.value.id || 'aries'
})
const collection = computed(() => query.value.view === 'collection'
  ? toolCollections.find((item) => item.id === query.value.id)
  : undefined)
const concern = computed(() => query.value.view === 'concern' ? findConcern(query.value.id) : undefined)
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
  compatibility: '星座配对与排行',
  topic: '专题预览',
}
const directory = computed(() => ['index', 'relationships', 'divination', 'collection'].includes(view.value))
const inspectedSign = ref<string>()
const selected = computed(() => signById(query.value.id))
const signOptions = signs.map(({ id, name }) => ({ value: id, label: name }))
const filteredSigns = computed(() =>
  signs.filter(
    (sign) =>
      (element.value === '全部' || element.value === sign.element) && sign.name.includes(search.value.trim()),
  ),
)
const pair = computed(() => compatibility(signById(first.value), signById(second.value)))
const ranked = computed(() =>
  signs
    .map((sign) => ({ sign, score: compatibility(signById(first.value), sign).score }))
    .sort((a, b) => b.score - a.score),
)
function showPair(id?: string) {
  if (id) second.value = id
  compared.value = true
  ranking.value = false
}
</script>

<template>
  <AppShell
    section="explore"
    :entering="entering"
    :title="directory ? undefined : (concern?.title || (view === 'sign' ? selected.name : titles[view]))"
    :back-to="view === 'sign' ? destination('explore', 'zodiac') : directory || concern ? destination('explore') : view === 'topic' ? collectionDestination(query.id === 'dice' ? 'divination' : 'tarot') : collectionDestination('zodiac')"
    :detail="view !== 'index'"
  >
    <template v-if="directory || concern" #backdrop><ExploreBackdrop /></template>
    <ExploreDirectory v-if="directory" :view="view" :title="collection?.title || titles[view] || titles.index!"
      :collection="collection" />
    <view v-else-if="concern" class="content-width stack">
      <text class="sub-title">{{ concern.description }}</text>
      <view class="cols-3">
        <ToolCard v-for="action in concern.actions" :key="action.title" v-bind="action" plain />
      </view>
    </view>
    <view v-else class="content-width stack">
      <template v-if="view === 'zodiac'">
        <view class="panel stack">
          <view class="cols-2"
            ><input v-model="search" class="field" placeholder="搜索星座" aria-label="搜索星座" />
            <DateField
              v-model="birth"
              label="按生日定位"
              @update:model-value="inspectedSign = birthdaySign($event).id"
          /></view>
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
        </view>
        <view class="cols-4">
          <button v-for="sign in filteredSigns" :key="sign.id" class="tool-card sign-choice" role="button" tabindex="0" @keydown.enter.prevent="inspectedSign = sign.id" @keydown.space.prevent="inspectedSign = sign.id" aria-haspopup="dialog" @tap="inspectedSign = sign.id">
            <AppIcon :glyph="sign.glyph" class="tool-art" />
            <view class="tool-copy"><text class="tool-title">{{ sign.name }}</text><text class="muted">{{ sign.range }} · {{ sign.element }}象</text></view>
          </button>
        </view>
        <DetailDialog v-if="inspectedSign" :title="signById(inspectedSign).name" category="十二星座图鉴" return-label="返回星座图鉴" @close="inspectedSign = undefined">
          <SignEntry :id="inspectedSign" @change="inspectedSign = $event" @leave="inspectedSign = undefined" />
        </DetailDialog>
        <text v-if="!filteredSigns.length" class="muted">没有符合条件的星座。</text>
      </template>
      <template v-else-if="view === 'sign'">
        <view class="panel"><SignEntry :id="selected.id" @change="go(destination('explore', 'sign', { id: $event }), 'replace')" /></view>
      </template>
      <template v-else-if="view === 'compatibility'">
        <view class="split"
          ><view class="panel stack"
            ><SelectField v-model="first" label="第一个星座" :options="signOptions" /><SelectField
              v-model="second"
              label="第二个星座"
              :options="signOptions"
            />
            <view class="actions"
              ><button
                class="btn primary"
                @tap="showPair()"
              >
                查看配对</button
              ><button class="btn" @tap="ranking = true">查看排行</button></view
            ></view
          >
          <view v-if="ranking" class="panel stack"
            ><text class="panel-head">{{ signById(first).name }}配对排行</text>
            <button
              v-for="item in ranked"
              :key="item.sign.id"
              class="row"
              @tap="showPair(item.sign.id)"
            >
              <text>{{ item.sign.name }}</text
              ><text class="gold">{{ item.score }} 分</text>
            </button>
          </view>
          <view v-else class="panel stack"
            ><text class="panel-head">{{
              compared ? signById(first).name + ' × ' + signById(second).name : '选择两个星座'
            }}</text>
            <template v-if="compared"
              ><text class="match-score">{{ pair.score }} 分</text
              ><text>交流 {{ pair.ease }} · 节奏 {{ pair.rhythm }} · 空间 {{ pair.space }}</text>
              <text>{{ signById(first).relationship }} {{ signById(second).relationship }}</text
              ><text class="notice">体验分来自示例的元素与宫位关系，用于演示版面。</text></template
            >
            <text v-else class="muted">查看相处维度、沟通建议和对应排行。</text>
          </view>
        </view>
      </template>
      <template v-else-if="view === 'topic'">
        <view class="panel stack"
          ><text class="panel-head">{{ query.id === 'dice' ? '行星、星座与宫位' : '过去、现在与未来' }}</text>
          <text class="muted">{{
            query.id === 'dice'
              ? '用三颗星骰把一件事拆成动力、表达方式和生活场景。'
              : '用三张牌分别回顾既有条件、眼前感受和可尝试的下一步。'
          }}</text>
          <view class="cols-3"
            ><view
              v-for="part in query.id === 'dice'
                ? ['行星', '星座', '宫位']
                : ['过去 · 隐者', '现在 · 节制', '未来 · 星星']"
              :key="part"
              class="panel"
              >{{ part }}</view
            ></view
          >
          <view class="actions"
            ><NavLink
              class="btn primary"
              :to="destination('divination', query.id === 'dice' ? 'dice' : 'tarot', { spread: 'timeline' })"
              >开始体验</NavLink
            ></view
          >
        </view>
      </template>
    </view>
  </AppShell>
</template>
<style scoped>
.sign-choice { width: 100%; margin: 0; text-align: left; line-height: 1.5; }
.sign-glyph {
  color: var(--gold);
  font-size: 68px;
}
.match-score {
  color: var(--gold);
  font-size: 36px;
  font-weight: 700;
}
</style>
