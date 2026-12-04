<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import NavLink from '../../components/NavLink.vue'
import { beijingStamp } from '../../shared/beijingTime'
import { apiMessage, identity, live } from '../../shared/api'
import { usePageAnchor } from '../../shared/listViewport'
import { confirmAction, destination } from '../../shared/navigation'
import { blessWish, blockWisher, getPublicWish, getPrayer, joinPrayer, publicWishes, type PublicWish } from './wishes'

const props = defineProps<{ id?: string; near?: string }>()
const rows = ref<PublicWish[]>([])
const entry = ref<PublicWish>()
const loading = ref(false)
const error = ref('')
const more = ref(false)
const busy = ref(false)
const prayer = ref<Awaited<ReturnType<typeof getPrayer>>>()
const prayerMessage = ref('')
const prayerLoading = ref(false)
const member = computed(() => !!identity.value && !identity.value.is_guest)
const scrollTo = usePageAnchor()
const failureMode = ref<'first' | 'append'>('first')
let generation = 0
let initialized = false
let picked = ''
const list = destination('divination', 'wishes', { tab: 'wall' })
const detail = (id: string) => destination('divination', 'wishes', { tab: 'wall', entry: id })
const login = computed(() => destination('login', undefined, { next: 'wishes', tab: 'wall', entry: props.id }))
const unavailable = ref(false)

async function load(append = false, retain = false) {
  if (!live || (loading.value && append)) return
  const run = ++generation
  const viewer = identity.value?.id
  const current = () => run === generation && viewer === identity.value?.id
  loading.value = true
  error.value = ''
  unavailable.value = false
  failureMode.value = append ? 'append' : 'first'
  if (props.id) entry.value = undefined
  try {
    if (props.id) {
      const item = await getPublicWish(props.id)
      if (current()) entry.value = item
    } else {
      const limit = retain ? rows.value.length : 0
      const collected = append ? [...rows.value] : []
      const anchor = !append ? props.near : undefined
      let moreItems = false
      do {
        const items = await publicWishes(collected.at(-1), anchor)
        if (!current()) return
        collected.push(...items)
        moreItems = items.length === 20
      } while (moreItems && collected.length < limit)
      rows.value = collected
      more.value = moreItems
      if (!append && (props.near || picked) && collected.some(item => item.id === (props.near || picked))) {
        await nextTick()
        if (current()) scrollTo('#wall-' + (props.near || picked), 96)
      }
    }
  } catch (cause) {
    if (!current()) return
    error.value = apiMessage(cause)
    unavailable.value = !!props.id && typeof cause === 'object' && cause !== null && 'status' in cause && cause.status === 404
    if (!append) { rows.value = []; more.value = false }
  } finally {
    if (current()) { initialized = true; loading.value = false }
  }
}

async function act(action: 'bless' | 'block') {
  const id = entry.value?.id
  const viewer = identity.value?.id
  if (!id || !member.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    if (action === 'bless') {
      const updated = await blessWish(id)
      if (viewer === identity.value?.id && id === props.id) entry.value = updated
    } else {
      await blockWisher(id)
      if (viewer === identity.value?.id && id === props.id) await load()
    }
  } catch (cause) {
    if (viewer !== identity.value?.id) return
    const message = apiMessage(cause)
    await load()
    if (viewer === identity.value?.id && entry.value) error.value = message
  } finally { if (viewer === identity.value?.id) busy.value = false }
}

function screenAuthor() {
  confirmAction('屏蔽这位作者？', '登录时，你们会互相看不到公开愿望、动态和主页。此操作也会撤回双方的联系许可。', () => act('block'))
}

async function prayerStatus(join = false) {
  const viewer = identity.value?.id
  if (!member.value || props.id || prayerLoading.value) return
  prayerLoading.value = true
  prayerMessage.value = ''
  try {
    const value = await (join ? joinPrayer() : getPrayer())
    if (viewer === identity.value?.id) prayer.value = value
  } catch (cause) { if (viewer === identity.value?.id) prayerMessage.value = apiMessage(cause) }
  finally { if (viewer === identity.value?.id) prayerLoading.value = false }
}

function resume() {
  if (initialized && !loading.value) void load(false, true)
}
onMounted(() => { void load(); void prayerStatus() })
watch(() => identity.value?.id, () => {
  rows.value = []; entry.value = undefined; prayer.value = undefined
  busy.value = prayerLoading.value = false; picked = ''
  void load(); void prayerStatus()
})
defineExpose({ resume })
</script>

<template>
  <view class="stack wall-space">
    <text v-if="!live" class="notice">连接服务后可以浏览公开愿望。</text>
    <text v-if="loading" class="muted small wall-loading" role="status">{{ rows.length ? '正在加载更多愿望…' : '正在读取愿望…' }}</text>
    <view v-if="error && failureMode !== 'append'" class="notice stack wall-error" role="status">
      <text>{{ error }}</text>
      <button v-if="!unavailable" class="link" @tap="load()">重试读取愿望墙</button>
      <NavLink v-else class="btn" :to="list">浏览愿望墙</NavLink>
    </view>
    <template v-if="id">
      <view v-if="entry" class="panel stack wish-wall-card">
        <text class="gold small">匿名星友 · {{ beijingStamp(entry.created_at, true) }}</text>
        <text class="wall-excerpt" selectable>{{ entry.excerpt }}</text>
        <text class="muted small">公开摘句</text>
        <view class="actions">
          <button v-if="member && !entry.owner" class="btn primary wall-bless" :disabled="busy || entry.blessed" @tap="act('bless')">
            {{ entry.blessed ? '已送祝福' : '送一个祝福' }} · {{ entry.blessing_count }}
          </button>
          <NavLink v-else-if="!member" class="btn" :to="login">登录送祝福 · {{ entry.blessing_count }}</NavLink>
          <text v-else class="gold">收到 {{ entry.blessing_count }} 个祝福</text>
          <button v-if="member && !entry.owner" class="link wall-block" :disabled="busy" @tap="screenAuthor">屏蔽作者</button>
        </view>
      </view>
    </template>
    <template v-else-if="live">
      <view class="stack">
        <text class="panel-head">公开愿望墙</text>
        <text class="muted small">公开可读 · 匿名署名</text>
        <view v-if="member" class="actions wall-prayer">
          <text v-if="prayer?.joined_at" class="gold small">今日已点灯 · {{ prayer.day }}</text>
          <button v-else class="link" :disabled="prayerLoading" @tap="prayerStatus(true)">{{ prayerLoading ? '正在读取点灯…' : '为今天点一盏灯' }}</button>
          <text v-if="prayerMessage" class="muted small" role="status">{{ prayerMessage }}</text>
        </view>
      </view>
      <view v-for="item in rows" :key="item.id" :id="'wall-' + item.id" class="panel stack wish-wall-card">
        <text class="muted small">匿名星友 · {{ beijingStamp(item.created_at, true) }}</text>
        <text class="wall-excerpt">{{ item.excerpt }}</text>
        <view class="actions">
          <NavLink class="link wall-open" :to="detail(item.id)" @tap="picked = item.id" @click="picked = item.id">查看愿望</NavLink>
          <text class="gold small">{{ item.blessed ? '已送祝福' : '祝福' }} · {{ item.blessing_count }}</text>
        </view>
      </view>
      <text v-if="!rows.length && !loading && !error" class="muted">目前还没有公开愿望。</text>
      <view v-if="error && failureMode === 'append'" class="notice stack wall-append-error" role="status">
        <text>{{ error }}</text>
        <button class="link" @tap="load(true)">重试读取愿望墙</button>
      </view>
      <button v-if="more && !error" class="btn wall-more" :disabled="loading" @tap="load(true)">加载更多愿望</button>
      <text v-else-if="rows.length && !loading && !error" class="muted small wall-end">没有更多愿望了</text>
      <button v-if="!loading && !error" class="link" @tap="load()">刷新愿望墙</button>
    </template>
  </view>
</template>

<style scoped>
.wall-space { width:min(100%, 740px); margin-inline:auto; }
.wish-wall-card { background:linear-gradient(125deg,#38283fe9,#201629f0); border-color:#b291654f; }
.wall-excerpt { font:500 18px/1.65 var(--serif); overflow-wrap:anywhere; white-space:pre-wrap; }
.wall-more { justify-self:start; }
</style>
