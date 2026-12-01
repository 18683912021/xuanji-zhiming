<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import DateField from '../../components/DateField.vue'
import NavLink from '../../components/NavLink.vue'
import ResultCardFrame from '../../components/ResultCardFrame.vue'
import SceneImage from '../../components/SceneImage.vue'
import SelectField from '../../components/SelectField.vue'
import { calendarSelection, dateInZone, validZone, zoneOptions } from '../../features/calendar/astronomy'
import { supportedCalendarDate } from '../../features/calendar/calendar'
import { apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { confirmAction, destination, toast } from '../../shared/navigation'
import { displayDate } from '../../shared/storage'
import {
  canSave, deleteWish, getPrayer, getWishTimes, joinPrayer, legacyWishes, listWishes, pendingWish, saveWish,
  wishColors, wishStars, wishThemes, type Wish, type WishInput, type WishSlot,
} from './wishes'

const props = defineProps<{ initial?: string }>()
type Page = 'start' | 'write' | 'mine' | 'wall' | 'result'
const page = ref<Page>(props.initial === 'wall' ? 'wall' : props.initial === 'mine' ? 'mine' : 'start')
const ready = ref(false)
const loading = ref(false)
const saving = ref(false)
const deleting = ref(false)
const lighting = ref(false)
const error = ref('')
const editing = ref<Wish>()
const result = ref<Wish>()
const prayer = ref<Awaited<ReturnType<typeof getPrayer>>>()
const rows = ref<Wish[]>([])
const historyDate = ref('')
const more = ref(false)
const slots = ref<WishSlot[]>([])
const optionsOpen = ref(false)
const timingLoading = ref(false)
const timingError = ref('')
const selected = ref<WishSlot>()
const legacyId = ref('')
const owner = computed(() => identity.value?.id)
const pending = computed(() => editing.value ? null : pendingWish.value)
const older = computed(() => legacyWishes.state.value.filter(item => item.own && item.body?.trim().length >= 4))
const draft = ref(emptyWish())
const zones = computed(() => zoneOptions.some(item => item.value === draft.value.timing.timezone)
  ? zoneOptions : [...zoneOptions, { value: draft.value.timing.timezone, label: draft.value.timing.timezone }])
let listRun = 0
let prayerRun = 0

function emptyWish(): WishInput {
  const zone = calendarSelection.state.value.timezone
  const timezone = validZone(zone) ? zone : 'Asia/Shanghai'
  return { body: '', theme: '自我探索', star: '月亮', color: '星雾紫', slot_id: null, visibility_preference: 'private',
    timing: { timezone, day: dateInZone(timezone), clock: '20:00' } }
}

const localClock = (slot: WishSlot) => slot.local.slice(0, 16).replace('T', ' ')
const choices = (values: readonly string[]) => values.map(value => ({ value, label: value }))

function clearDraft() {
  editing.value = undefined
  selected.value = undefined
  optionsOpen.value = false
  draft.value = emptyWish()
  legacyId.value = ''
}

function goTo(value: Page) {
  error.value = ''
  page.value = value
  if (value === 'mine') void load()
  if (value !== 'result') result.value = undefined
  void nextTick(() => uni.pageScrollTo({ scrollTop: 0, duration: 0 }))
}

function write() {
  clearDraft()
  goTo('write')
}

function changeTime(field: keyof WishInput['timing'], value: string) {
  if (field === 'day' && !supportedCalendarDate(value)) return
  if (draft.value.timing[field] === value) return
  draft.value.timing[field] = value
  selected.value = undefined
}

async function load(append = false) {
  if (!canSave() || (append && loading.value)) return
  const run = ++listRun
  const account = owner.value
  loading.value = true
  error.value = ''
  if (!append) { rows.value = []; more.value = false }
  try {
    const response = await listWishes(append ? rows.value.length : 0, historyDate.value)
    if (run !== listRun || account !== owner.value) return
    const combined = append ? [...rows.value, ...response.items] : response.items
    rows.value = [...new Map(combined.map(item => [item.id, item])).values()]
    more.value = response.more
  } catch (cause) {
    if (run === listRun && account === owner.value) error.value = apiMessage(cause)
  } finally {
    if (run === listRun) loading.value = false
  }
}

onMounted(async () => {
  try { await restoreIdentity() }
  finally {
    ready.value = true
    if (page.value === 'mine') void load()
  }
})
watch(owner, (next, previous) => {
  if (ready.value && next !== previous) {
    listRun++
    loading.value = false
    rows.value = []
    more.value = false
    historyDate.value = ''
    prayer.value = undefined
    clearDraft()
    goTo('start')
  }
})
watch(historyDate, () => { if (page.value === 'mine') void load() })

watch(() => [optionsOpen.value, page.value, draft.value.star, draft.value.timing.day,
  draft.value.timing.timezone, draft.value.timing.clock] as const,
async ([visible, view, star, day, timezone, clock], _, onCleanup) => {
  slots.value = []
  timingLoading.value = false
  timingError.value = ''
  if (!visible || view !== 'write' || !live) return
  let current = true
  onCleanup(() => { current = false })
  timingLoading.value = true
  try {
    const value = await getWishTimes(star, { day, timezone, clock: clock.slice(0, 5) })
    if (current) slots.value = value
  } catch (cause) {
    if (current) timingError.value = apiMessage(cause)
  } finally {
    if (current) timingLoading.value = false
  }
})

function edit(item: Wish) {
  clearDraft()
  editing.value = item
  const { body, theme, color, star, timing, slot_id, visibility_preference } = item
  draft.value = { body, theme, color, star, timing: { ...timing, clock: timing.clock.slice(0, 5) }, slot_id, visibility_preference }
  selected.value = item.slot || undefined
  goTo('write')
}

function openLegacy(item: (typeof older.value)[number]) {
  write()
  draft.value.body = item.body.trim()
  if (wishStars.includes(item.star)) draft.value.star = item.star
  if (wishColors.includes(item.light)) draft.value.color = item.light
  if (supportedCalendarDate(item.date)) draft.value.timing.day = item.date
  legacyId.value = item.id
}

async function openWish(item: Wish) {
  goTo('result')
  result.value = item
  prayer.value = undefined
  const account = owner.value
  const run = ++prayerRun
  try {
    const status = await getPrayer()
    if (run === prayerRun && result.value?.id === item.id && account === owner.value) {
      prayer.value = status
    }
  } catch (cause) {
    if (run === prayerRun && result.value?.id === item.id && account === owner.value) error.value = apiMessage(cause)
  }
}

async function submit() {
  if (!canSave() || saving.value) return
  const account = owner.value
  const old = editing.value
  const input: WishInput = pending.value?.input || { ...draft.value,
    body: draft.value.body.trim(), timing: { ...draft.value.timing, clock: draft.value.timing.clock.slice(0, 5) },
    slot_id: selected.value?.id || null,
  }
  if (input.body.length < 4) return
  const id = old?.id || pending.value?.id || requestId()
  if (!old && !pending.value) pendingWish.value = { id, input }
  saving.value = true
  error.value = ''
  try {
    const saved = await saveWish(input, id, !!old, selected.value || null)
    if (account !== owner.value) return
    if (!old) pendingWish.value = null
    if (legacyId.value) legacyWishes.write(legacyWishes.state.value.filter(item => item.id !== legacyId.value))
    clearDraft()
    await openWish(saved)
  } catch (cause) {
    if (account === owner.value) error.value = apiMessage(cause)
  } finally { saving.value = false }
}

async function light() {
  if (lighting.value || prayer.value?.joined_at) return
  const account = owner.value
  prayerRun++
  lighting.value = true
  error.value = ''
  try {
    const status = await joinPrayer()
    if (account === owner.value) prayer.value = status
  } catch (cause) {
    if (account === owner.value) error.value = apiMessage(cause)
  } finally { lighting.value = false }
}

function discard(item: Wish) {
  const account = owner.value
  confirmAction('删除这封愿望？', '删除这封愿望和它的关联时段。当天的点灯状态仍按账号保留。', async () => {
    if (deleting.value || account !== owner.value) return
    deleting.value = true
    try {
      await deleteWish(item.id)
      if (account !== owner.value) return
      goTo('mine')
      toast('愿望已删除')
    } catch (cause) { if (account === owner.value) error.value = apiMessage(cause) }
    finally { deleting.value = false }
  })
}

function abandonPending() {
  confirmAction('关闭本次重试？', '服务端可能已经保存，可以在「我的愿望」中核对。', () => {
    if (saving.value) return
    pendingWish.value = null
    goTo('mine')
  })
}
</script>

<template>
  <view class="content-width stack wish-workspace">
    <text v-if="error" class="notice" role="alert">{{ error }}</text>
    <text v-if="!ready" class="muted" role="status">正在读取账号…</text>
    <view v-else-if="page === 'wall'" class="panel stack wish-panel">
      <text class="panel-head">愿望墙筹备中</text>
      <text>愿望仅自己可见。愿望墙开放后，可以先预览公开内容，再决定是否发布。</text>
      <button class="btn" @tap="goTo('start')">返回私人愿望</button>
    </view>
    <view v-else-if="page === 'start'" class="wish-grid">
      <view class="panel stack wish-panel wish-intro">
        <text class="wish-heading">写下你想认真对待的一件事</text>
        <text class="muted">可以是一件明天就能开始的小事，也可以是想留给以后的一句话。</text>
        <button v-if="canSave()" class="btn primary wish-start" @tap="write">{{ pending ? '继续保存愿望' : '写下愿望' }}</button>
        <NavLink v-else class="btn primary wish-start" :to="destination('login', undefined, { next: 'wishes' })">登录后写下愿望</NavLink>
        <view class="wish-links"><button v-if="canSave()" class="link" @tap="goTo('mine')">我的愿望</button>
          <button class="link" @tap="goTo('wall')">愿望墙说明</button></view>
      </view>
      <view class="wish-scene" aria-hidden="true"><SceneImage scene="wishes" /></view>
    </view>
    <view v-else-if="!canSave()" class="panel stack wish-panel">
      <text>登录后可查看账号中的私人愿望。</text>
      <NavLink class="btn primary" :to="destination('login', undefined, { next: 'wishes' })">登录后继续</NavLink>
    </view>
    <view v-else-if="page === 'write'" class="wish-grid">
      <view class="panel stack wish-panel wish-letter">
        <text class="panel-head">{{ editing ? '编辑愿望' : '写下愿望' }}</text>
        <text class="gold small">{{ live ? '仅账号本人可见' : '保存在此设备' }}</text>
        <template v-if="pending">
          <text class="notice">保存结果待确认。重试沿用原内容和编号。</text>
          <text class="wish-text">{{ pending.input.body }}</text>
        </template>
        <template v-else>
          <view>
            <text class="field-label">愿望正文</text>
            <textarea v-model="draft.body" class="field area wish-body" maxlength="300" placeholder="我想认真对待的是……" aria-label="愿望正文" :disabled="saving" />
            <text class="muted small wish-count">{{ draft.body.trim().length < 4 ? '至少 4 个字 · ' : '' }}{{ draft.body.trim().length }} / 300</text>
          </view>
          <button v-if="draft.body.trim().length >= 4" class="link wish-options" :aria-expanded="optionsOpen"
            @tap="optionsOpen = !optionsOpen">{{ optionsOpen ? '收起选填设置' : '补充颜色、星体或日期' }}</button>
          <view v-if="optionsOpen" class="stack">
            <view class="cols-2">
              <SelectField v-model="draft.theme" label="主题" :options="choices(wishThemes)" />
              <SelectField v-model="draft.color" label="信笺色" :options="choices(wishColors)" />
              <SelectField :model-value="draft.star" label="星体" :options="choices(wishStars)" @update:model-value="draft.star = $event as WishInput['star']; selected = undefined" />
              <DateField :model-value="draft.timing.day" label="愿望日期" start="1901-01-01" @update:model-value="changeTime('day', $event)" />
              <SelectField :model-value="draft.timing.timezone" label="参考时区" :options="zones" @update:model-value="changeTime('timezone', $event)" />
              <DateField v-if="draft.star !== '月亮'" :model-value="draft.timing.clock" mode="time" label="自选时间" @update:model-value="changeTime('clock', $event)" />
            </view>
            <text class="muted small">{{ draft.star === '月亮' ? '月相参考从这一天起查询。' : '参考时段使用你选择的当地日期和时刻。' }}</text>
            <text v-if="timingLoading" class="muted small" role="status">正在读取时段…</text>
            <text v-else-if="timingError" class="muted small" role="status">{{ timingError }} 可以继续保存愿望。</text>
            <text v-else-if="live && !slots.length" class="muted small">这一天暂无可选参考时段。</text>
            <button v-for="slot in slots" :key="slot.id" class="btn wish-slot" :aria-pressed="selected?.id === slot.id"
              :class="{ selected: selected?.id === slot.id }" @tap="selected = selected?.id === slot.id ? undefined : slot">
              {{ slot.name }} · {{ localClock(slot) }}{{ selected?.id === slot.id ? ' · 已选' : '' }}
            </button>
            <button v-if="selected" class="link wish-options" @tap="selected = undefined">清除已选参考时段</button>
          </view>
        </template>
        <text v-if="saving" class="gold wish-progress" role="status">正在保存…</text>
        <button v-else class="btn primary wish-save" :disabled="!pending && draft.body.trim().length < 4" @tap="submit">
          {{ pending ? '重试本次保存' : editing ? '保存修改' : '保存私人愿望' }}
        </button>
        <button v-if="pending && !saving" class="link" @tap="abandonPending">关闭本次重试</button>
        <button v-else class="link" :disabled="saving" @tap="goTo(editing ? 'mine' : 'start')">返回</button>
      </view>
      <view class="wish-scene" aria-hidden="true"><SceneImage scene="wishes" /></view>
    </view>
    <view v-else-if="page === 'result' && result" class="wish-grid">
      <ResultCardFrame title="私人愿望" :date="displayDate(result.timing.day)" full>
        <text class="gold small">{{ result.theme }} · {{ result.star }} · {{ result.color }}</text>
        <text class="wish-text" selectable>{{ result.body }}</text>
        <view v-if="result.slot" class="stack wish-reference">
          <text class="gold">{{ result.slot.name }} · {{ localClock(result.slot) }}</text>
          <text class="muted small">{{ result.timing.timezone }} · {{ result.slot.source.name }} · {{ result.slot.source.version }}</text>
          <NavLink v-if="result.slot.kind === 'phase'" class="link"
            :to="destination('today', 'calendar', { date: result.slot.date, timezone: result.timing.timezone, event: result.slot.id })">在日历核对月相</NavLink>
        </view>
        <text class="notice">接下来可以想一件十分钟内就能开始的小事。</text>
        <view class="wish-prayer">
          <AppIcon name="today" />
          <view>
            <text v-if="lighting || prayer?.joined_at" class="gold wish-progress" role="status">{{ lighting ? '正在记录点灯…' : '今天已点灯' }}</text>
            <button v-else class="btn" @tap="light">为今天点一盏灯</button>
            <text class="muted small block" role="status">{{ prayer?.day ? displayDate(prayer.day) + ' · ' : '' }}按北京时间每日记录一次</text>
          </view>
        </view>
        <view class="actions">
          <button class="btn" @tap="goTo('mine')">回看我的愿望</button>
          <button class="link" @tap="edit(result)">编辑愿望</button>
          <button class="link" :disabled="deleting" @tap="discard(result)">删除愿望</button>
        </view>
      </ResultCardFrame>
      <view class="wish-scene" aria-hidden="true"><SceneImage scene="wishes" /></view>
    </view>
    <view v-else-if="page === 'mine'" class="panel stack wish-panel wish-history">
      <view class="section-heading"><text class="panel-head">我的愿望</text><button class="btn" @tap="write">写下愿望</button></view>
      <view class="actions wish-filter">
        <DateField :model-value="historyDate" label="按愿望日期回看" start="1901-01-01" @update:model-value="historyDate = $event" />
        <button v-if="historyDate" class="link" @tap="historyDate = ''">查看全部日期</button>
      </view>
      <scroll-view scroll-y class="wish-history-list">
        <text v-if="loading && !rows.length" class="muted" role="status">正在读取愿望…</text>
        <text v-else-if="!rows.length" class="muted">{{ historyDate ? '这一天没有私人愿望。' : '还没有私人愿望。' }}</text>
        <view v-for="item in rows" :key="item.id" class="wish-history-row">
          <text class="gold small">{{ displayDate(item.timing.day) }} · {{ item.theme }}</text>
          <text class="wish-snippet">{{ item.body }}</text>
          <button class="btn" @tap="openWish(item)">查看愿望</button>
        </view>
        <button v-if="more" class="btn" :disabled="loading" @tap="load(true)">加载更多</button>
        <button v-if="error" class="link" @tap="load()">重试读取</button>
        <view v-if="!historyDate && older.length" class="stack">
          <text class="panel-head">此设备的旧愿望</text>
          <view v-for="item in older" :key="item.id" class="wish-history-row">
            <text class="wish-snippet">{{ item.body }}</text><button class="btn" @tap="openLegacy(item)">带入信笺</button>
          </view>
        </view>
      </scroll-view>
      <button class="link wish-options" @tap="goTo('start')">返回私人愿望</button>
    </view>
  </view>
</template>

<style scoped>
.wish-workspace,.wish-grid { display:grid; gap:16px; align-items:start; }
.wish-panel { background:linear-gradient(130deg,#372943ec,#1c1327ed); border-color:#b2916565; }
.wish-heading { font:650 clamp(26px,4vw,43px)/1.25 var(--serif); color:#f7e8d2; }
.wish-start { justify-self:start; }
.wish-links { display:flex; flex-wrap:wrap; gap:12px; }
.wish-scene { display:none; }
.wish-body { min-height:125px; background:#140d20aa; }
.wish-count { display:block; text-align:right; margin-top:5px; }
.wish-options { justify-self:start; text-align:left; }
.wish-slot.selected { color:#ffe4a0; border-color:#d6b66ca8; background:#51394dda; }
.wish-text { white-space:pre-wrap; overflow-wrap:anywhere; line-height:1.75; font-size:18px; }
.wish-reference { padding:9px 0; border-top:1px solid #a589654d; }
.wish-prayer { display:flex; align-items:center; gap:10px; padding:10px 0; }
.wish-progress { display:flex; align-items:center; min-height:44px; }
.wish-prayer :deep(image) { width:38px; height:38px; }
.wish-history-row { display:grid; gap:6px; padding:12px 0; border-top:1px solid #b291653a; }
.wish-history-row .btn { justify-self:start; }
.wish-snippet { overflow-wrap:anywhere; white-space:pre-wrap; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
@media (min-width:768px) {
  .wish-grid { grid-template-columns:minmax(0,1.18fr) minmax(280px,.82fr); }
  .wish-scene { display:block; height:clamp(255px,38vw,455px); overflow:hidden; border-radius:14px; border:1px solid #b2916560; }
  .wish-history-list { max-height:min(62vh,620px); }
}
</style>
