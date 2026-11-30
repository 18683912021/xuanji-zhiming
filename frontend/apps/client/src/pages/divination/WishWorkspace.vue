<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import AppSwitch from '../../components/AppSwitch.vue'
import DateField from '../../components/DateField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { calendarSelection, dateInZone, validZone, zoneOptions } from '../../features/calendar/astronomy'
import { supportedCalendarDate } from '../../features/calendar/calendar'
import { apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { silkTexture } from '../../shared/artwork'
import { confirmAction, destination, toast } from '../../shared/navigation'
import { displayDate } from '../../shared/storage'
import { canSave, deleteWish, getWishTimes, legacyWishes, listWishes, saveWish, wishColors,
  wishStars, wishThemes, type Wish, type WishInput, type WishSlot } from './wishes'

const tab = ref<'write' | 'mine' | 'wall'>('write')
const ready = ref(false)
const busy = ref(false)
const saving = ref(false)
const error = ref('')
const editing = ref<Wish>()
const opened = ref<Wish>()
const share = ref<Wish>()
const rows = ref<Wish[]>([])
const more = ref(false)
const options = ref<WishSlot[]>([])
const timingOpen = ref(false)
const timingLoading = ref(false)
const timingError = ref('')
const selected = ref<WishSlot>()
const legacyId = ref('')
let creation: { data: string; id: string } | undefined
const stampIcons: Record<string, string> = {
  爱情: 'heart', 事业: 'bazi', 人际: 'user', 选择: 'dice', 自我探索: 'explore', 今日指引: 'today',
}
const palette: Record<string, string> = { 星雾紫:'#c5b6e2', 玄夜金:'#d6b66c', 紫微光:'#a780d1' }
const currentOwner = computed(() => identity.value?.id)
const older = computed(() => legacyWishes.state.value.filter(item => item.own && item.body?.trim().length >= 4))
const draft = ref(emptyWish())
const optionsForZone = computed(() => zoneOptions.some(item => item.value === draft.value.timing.timezone)
  ? zoneOptions : [...zoneOptions, { value: draft.value.timing.timezone, label: draft.value.timing.timezone }])

function emptyWish(): WishInput {
  const calendar = calendarSelection.state.value
  const timezone = validZone(calendar.timezone) ? calendar.timezone : 'Asia/Shanghai'
  return { body: '', theme: '自我探索', star: '月亮', color: '星雾紫', slot_id: null, visibility_preference: 'private',
    timing: { timezone, day: supportedCalendarDate(calendar.date) ? calendar.date : dateInZone(timezone), clock: '20:00' } }
}

function localClock(slot: WishSlot) {
  return slot.local.slice(0,16).replace('T',' ')
}
function changeStar(star: string) {
  if (!wishStars.includes(star as WishInput['star']) || draft.value.star === star) return
  draft.value.star = star as WishInput['star']
  selected.value = undefined
}
function changeTime(field: keyof WishInput['timing'], value: string) {
  if (draft.value.timing[field] === value) return
  calendarSelection.write({ date: field === 'day' ? value : draft.value.timing.day,
    timezone: field === 'timezone' ? value : draft.value.timing.timezone })
  draft.value.timing[field] = value
  selected.value = undefined
}

async function load(append = false) {
  if (busy.value || !canSave()) return
  const owner = currentOwner.value
  busy.value = true
  error.value = ''
  try {
    const page = await listWishes(append ? rows.value.length : 0)
    if (owner !== currentOwner.value) return
    const combined = append ? [...rows.value, ...page.items] : page.items
    rows.value = [...new Map(combined.map(item => [item.id, item])).values()]
    more.value = page.more
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    busy.value = false
  }
}

function activate(value: typeof tab.value) {
  tab.value = value
  if (value === 'mine') void load()
}
onMounted(async () => {
  try { await restoreIdentity() } catch (cause) { error.value = apiMessage(cause) }
  finally { ready.value = true }
})
watch(currentOwner, () => {
  rows.value = []
  more.value = false
  opened.value = undefined
  share.value = undefined
  reset()
})
watch(() => [timingOpen.value, tab.value, draft.value.star, draft.value.timing.day,
  draft.value.timing.timezone, draft.value.timing.clock] as const,
async ([open, view, star, day, timezone, clock], _, onCleanup) => {
  options.value = []
  timingLoading.value = false
  timingError.value = ''
  if (!open || view !== 'write' || !live) return
  let current = true
  onCleanup(() => { current = false })
  timingLoading.value = true
  try {
    const value = await getWishTimes(star, { day, timezone, clock: clock.slice(0,5) })
    if (current) options.value = value
  } catch (cause) {
    if (current) timingError.value = apiMessage(cause)
  } finally {
    if (current) timingLoading.value = false
  }
})

function reset() {
  editing.value = undefined
  selected.value = undefined
  timingOpen.value = false
  draft.value = emptyWish()
  creation = undefined
  legacyId.value = ''
}

function edit(item: Wish) {
  reset()
  opened.value = undefined
  editing.value = item
  draft.value = {
    body: item.body, theme: item.theme, star: item.star, color: item.color, timing: { ...item.timing, clock: item.timing.clock.slice(0,5) },
    slot_id: item.slot_id, visibility_preference: item.visibility_preference,
  }
  selected.value = item.slot || undefined
  timingOpen.value = Boolean(item.slot)
  tab.value = 'write'
  uni.pageScrollTo({ scrollTop: 0, duration: 180 })
}

function openLegacy(item: (typeof older.value)[number]) {
  reset()
  draft.value.body = item.body.trim()
  if (wishStars.includes(item.star)) draft.value.star = item.star
  if (wishColors.includes(item.light)) draft.value.color = item.light
  if (supportedCalendarDate(item.date)) draft.value.timing.day = item.date
  legacyId.value = item.id
  tab.value = 'write'
  uni.pageScrollTo({ scrollTop: 0, duration: 180 })
}
async function submit() {
  if (!canSave() || saving.value || draft.value.body.trim().length < 4) return
  const owner = currentOwner.value
  const input: WishInput = { ...draft.value, body: draft.value.body.trim(),
    timing: { ...draft.value.timing, clock: draft.value.timing.clock.slice(0,5) }, slot_id: selected.value?.id || null }
  const data = JSON.stringify(input)
  if (creation?.data !== data) creation = { data, id: requestId() }
  saving.value = true
  error.value = ''
  try {
    const result = await saveWish(input, editing.value?.id || creation.id, Boolean(editing.value), selected.value || null)
    if (owner !== currentOwner.value) return
    rows.value = [result, ...rows.value.filter(item => item.id !== result.id)]
    if (legacyId.value) legacyWishes.write(legacyWishes.state.value.filter(item => item.id !== legacyId.value))
    reset()
    tab.value = 'mine'
    toast('愿望已保存')
    void load()
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    saving.value = false
  }
}

function discard(item: Wish) {
  confirmAction('删除这封愿望？', '删除后将无法回看这封愿望和关联时段。', async () => {
    try {
      const owner = currentOwner.value
      await deleteWish(item.id)
      if (owner !== currentOwner.value) return
      rows.value = rows.value.filter(value => value.id !== item.id)
      opened.value = undefined
      toast('愿望已删除')
    } catch (cause) { toast(apiMessage(cause)) }
  })
}

const shareSummary = computed(() => share.value ? [
  '玄机知命 · 心愿札记', share.value.theme + ' · ' + share.value.star + ' · ' + share.value.color,
  share.value.slot ? share.value.slot.name + ' · ' + localClock(share.value.slot) + ' ' + share.value.timing.timezone : '',
].filter(Boolean).join('\n') : '')
function copySummary() {
  if (shareSummary.value) uni.setClipboardData({ data: shareSummary.value })
}
</script>

<template>
  <view class="content-width stack wish-workspace">
    <view class="wish-intro">
      <text class="section-title">点一盏灯，写一封心愿</text>
      <text class="wish-intro-copy">选一个值得回看的时刻，留下今天想认真对待的事。</text>
    </view>
    <view class="chips">
      <button class="chip" :class="{ selected: tab === 'write' }" @tap="activate('write')">写愿望</button>
      <button class="chip" :class="{ selected: tab === 'mine' }" @tap="activate('mine')">我的愿望</button>
      <button class="chip" :class="{ selected: tab === 'wall' }" @tap="activate('wall')">愿望墙</button>
    </view>
    <text v-if="error" class="notice" role="alert">{{ error }}</text>
    <text v-if="!ready" class="muted">正在读取账号…</text>
    <view v-else-if="tab === 'wall'" class="panel stack wish-panel">
      <text class="section-title">愿望墙筹备中</text>
      <text>当前保存的愿望仅自己可见。愿望墙开放后，可以先预览公开内容，再决定是否发布。</text>
      <button class="btn" @tap="activate('mine')">查看我的愿望</button>
    </view>
    <view v-else-if="!canSave()" class="panel stack wish-panel">
      <text class="section-title">给自己留一个愿望</text>
      <text>登录后可以保存、修改和跨端回看。</text>
      <NavLink class="btn primary" :to="destination('login', undefined, { next: 'wishes' })">登录后写愿望</NavLink>
    </view>
    <template v-else-if="tab === 'write'">
      <view class="wish-grid">
        <view class="panel stack wish-panel wish-letter">
          <image class="wish-paper" :src="silkTexture" mode="aspectFill" aria-hidden="true" />
          <view class="wish-letter-head">
            <view class="wish-stamp" :style="{ color: palette[draft.color] }"><AppIcon :name="stampIcons[draft.theme]" /></view>
            <view><text class="section-title block">{{ editing ? '编辑愿望' : '写下心愿' }}</text>
              <text class="gold small">{{ live ? '仅账号本人可见' : '保存在此设备' }}</text></view>
          </view>
          <view>
            <text class="field-label">愿望正文</text>
            <textarea v-model="draft.body" class="field area wish-body" maxlength="300" placeholder="我想认真对待的是……" aria-label="愿望正文" />
            <text class="muted small wish-count">{{ draft.body.trim().length < 4 ? '至少 4 个字 · ' : '' }}{{ draft.body.trim().length }} / 300</text>
          </view>
          <view class="stack"><text class="field-label">主题</text>
            <view class="chips wish-topics"><button v-for="theme in wishThemes" :key="theme" class="chip"
              :class="{ selected: draft.theme === theme }" :aria-pressed="draft.theme === theme" @tap="draft.theme = theme">{{ theme }}</button></view>
          </view>
          <view class="cols-2 wish-selects">
            <SelectField :model-value="draft.star" label="星体" :options="wishStars.map(item => ({ value: item, label: item }))" @update:model-value="changeStar" />
            <SelectField v-model="draft.color" label="信笺色" :options="wishColors.map(item => ({ value: item, label: item }))" />
          </view>
          <view v-if="editing" class="wish-preference">
            <view><text class="field-label">保留未来公开意向</text><text class="small muted">只记录你的偏好，发布时仍需确认。</text></view>
            <AppSwitch label="保留未来公开意向" :checked="draft.visibility_preference === 'review_later'"
              @change="draft.visibility_preference = $event ? 'review_later' : 'private'" />
          </view>
        </view>
        <view class="stack wish-aside">
          <view class="panel stack wish-panel">
            <view class="section-heading"><text class="section-title">参考时段</text>
              <button class="link" :aria-expanded="timingOpen" @tap="timingOpen = !timingOpen">{{ timingOpen ? '收起' : '选择时段' }}</button></view>
            <template v-if="selected">
              <text class="gold">{{ selected.name }} · {{ localClock(selected) }}</text>
              <button class="link wish-left" @tap="selected = undefined">清除时段</button>
            </template>
            <text v-else class="small muted">{{ draft.star === '月亮' ? '可以从选定日期起查看真实月相。' : '可以约定一个回看时间。' }}</text>
            <view v-if="timingOpen" class="stack">
              <DateField :model-value="draft.timing.day" label="参考起始日期" start="1901-01-01" end="2099-12-31"
                @update:model-value="changeTime('day', $event)" />
              <SelectField :model-value="draft.timing.timezone" label="时区" :options="optionsForZone"
                @update:model-value="changeTime('timezone', $event)" />
              <DateField v-if="draft.star !== '月亮'" :model-value="draft.timing.clock" mode="time" label="计划记录时间"
                @update:model-value="changeTime('clock', $event)" />
              <text v-if="draft.star !== '月亮'" class="muted small">该时段来自你的选择，属于个人计划。</text>
              <text v-if="!live" class="muted small">连接服务后可以查询和关联参考时段。</text>
              <text v-else-if="timingError" class="muted small" role="alert">{{ timingError }}</text>
              <text v-else-if="timingLoading" class="muted small">正在查询时段…</text>
              <text v-else-if="!options.length" class="muted small">这段日期没有可选时段，可以先保存愿望。</text>
              <button v-for="slot in options" :key="slot.id" class="btn wish-slot" :class="{ selected: selected?.id === slot.id }"
                :aria-pressed="selected?.id === slot.id" @tap="selected = slot">
                <text>{{ slot.name }} · {{ localClock(slot) }}</text><text v-if="selected?.id === slot.id" class="gold small">已选</text>
              </button>
              <text v-if="selected" class="small muted">{{ selected.source.name }} · {{ selected.source.version }}</text>
              <NavLink v-if="selected?.kind === 'phase'" class="link" :to="destination('today', 'calendar', { date: selected.date, timezone: draft.timing.timezone, event: selected.id })">查看日历中的天象</NavLink>
            </view>
          </view>
          <view class="panel stack wish-panel wish-save">
            <button class="btn primary" :disabled="draft.body.trim().length < 4 || saving" @tap="submit">
              {{ saving ? '正在保存…' : editing ? '保存修改' : '保存私人愿望' }}
            </button>
            <button v-if="editing || legacyId" class="link" @tap="reset(); activate('mine')">取消编辑</button>
          </view>
        </view>
      </view>
    </template>
    <template v-else>
      <view class="section-heading">
        <text class="section-title">我的愿望</text>
        <button class="btn" @tap="reset(); activate('write')">写新愿望</button>
      </view>
      <text v-if="busy && !rows.length" class="muted">正在读取愿望…</text>
      <view v-else-if="!rows.length" class="panel wish-panel"><text>这里会保存每一封写给自己的愿望。</text></view>
      <view v-for="item in rows" :key="item.id" class="panel stack wish-panel wish-item">
        <view class="wish-letter-head">
          <view class="wish-stamp" :style="{ color: palette[item.color] }"><AppIcon :name="stampIcons[item.theme]" /></view>
          <view><text class="panel-head block">{{ item.theme }}</text>
            <text class="muted small">{{ item.star }} · {{ displayDate(item.created_at) }} · 私人</text></view>
        </view>
        <text class="wish-snippet">{{ item.body }}</text>
        <text v-if="item.slot" class="gold small">{{ item.slot.name }} · {{ localClock(item.slot) }}</text>
        <view class="actions"><button class="btn" @tap="opened = item">查看愿望</button>
          <button class="link" @tap="edit(item)">编辑</button></view>
      </view>
      <button v-if="more" class="btn" :disabled="busy" @tap="load(true)">加载更多</button>
      <view v-if="older.length" class="panel stack wish-panel">
        <text class="panel-head">此设备的旧愿望</text>
        <text class="muted small">打开后可以整理内容，再选择保存为私人愿望。</text>
        <view v-for="item in older" :key="item.id" class="row">
          <text class="wish-snippet">{{ item.body }}</text><button class="btn" @tap="openLegacy(item)">带入信笺</button>
        </view>
      </view>
    </template>

    <DetailDialog v-if="opened" :title="opened.theme + ' · 心愿札记'" category="私人愿望" return-label="返回我的愿望" @close="opened = undefined">
      <view class="stack">
        <text class="gold small">{{ opened.star }} · {{ opened.color }}</text>
        <text class="wish-text" selectable>{{ opened.body }}</text>
        <template v-if="opened.slot">
          <text class="gold">{{ opened.slot.name }} · {{ localClock(opened.slot) }}</text>
          <text class="muted small">{{ opened.timing.timezone }} · {{ opened.slot.source.name }}</text>
        </template>
        <text class="muted small">{{ opened.visibility_preference === 'review_later' ? '已保留公开意向 · 仅你可见' : '仅自己可见' }}</text>
        <view class="actions"><button class="btn primary" @tap="edit(opened)">编辑愿望</button>
          <button class="btn" @tap="share = opened; opened = undefined">预览分享摘要</button>
          <button class="link" @tap="discard(opened)">删除愿望</button></view>
      </view>
    </DetailDialog>
    <DetailDialog v-if="share" title="分享摘要" category="复制前核对" return-label="返回我的愿望" @close="share = undefined">
      <view class="stack">
        <text class="wish-text" selectable>{{ shareSummary }}</text>
        <text class="muted small">摘要包含主题、星体、色彩和选定时段。</text>
        <button class="btn primary" @tap="copySummary">复制这段摘要</button>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.wish-workspace { gap:16px; }
.wish-intro { padding:12px 0 28px; display:grid; gap:7px; color:#f4eaf9; text-shadow:0 2px 9px #0a050e,0 0 16px #100b1c; }
.wish-intro-copy { max-width:26em; color:#e9dce8; }
.wish-grid { display:grid; gap:16px; align-items:start; }
.wish-panel { position:relative; background:linear-gradient(130deg,#2d2037dc,#1a1225d4); border-color:#b2916565; box-shadow:inset 0 1px #eac69238,0 12px 26px #09060f66; }
.wish-letter { isolation:isolate; overflow:hidden; }
.wish-paper { opacity:.26; position:absolute; inset:0; width:100%; height:100%; z-index:-1; pointer-events:none; }
.wish-letter-head { display:flex; gap:12px; align-items:center; }
.wish-stamp { display:grid; flex-shrink:0; place-items:center; width:46px; height:46px; border:1px solid currentColor; border-radius:50%; background:radial-gradient(circle at 30% 25%,#5d466f,#21162d 75%); box-shadow:inset 0 0 0 3px #170d2477,0 3px 9px #100719a8; }
.wish-stamp :deep(image) { width:25px; height:25px; }
.wish-body { min-height:116px; background:#140d2090; }
.wish-count { display:block; text-align:right; margin-top:5px; }
.wish-selects { grid-template-columns:minmax(0,1fr) minmax(0,1fr); }
.wish-topics { flex-wrap:wrap; }
.wish-preference { display:flex; justify-content:space-between; align-items:center; gap:12px; padding-top:10px; border-top:1px solid #d6b66c40; }
.wish-left { justify-self:start; }
.wish-slot { display:flex; align-items:center; justify-content:space-between; text-align:left; gap:8px; }
.wish-slot.selected { color:#ffe4a0; border-color:#d6b66ca8; background:#51394dda; }
.wish-snippet { display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; overflow-wrap:anywhere; }
.wish-text { white-space:pre-wrap; overflow-wrap:anywhere; line-height:1.7; }
.wish-save .primary { width:100%; }
/* #ifdef H5 */
@media (min-width: 768px) {
  .wish-grid { grid-template-columns:minmax(0,1.25fr) minmax(290px,.85fr); }
  .wish-aside { position:sticky; top:calc(var(--shell-header-height) + 16px); }
}
@media (max-width: 767px) {
  .wish-intro-copy { max-width:15em; }
}
/* #endif */
</style>
