<script setup lang="ts">
import { readingSource } from '../../shared/readingText'
import DetailDialog from '../../components/DetailDialog.vue'
import { publicationLabels, setWishPublication, wishWallDrafts } from './wishes'
import WishWall from './WishWall.vue'
import InterpretationPanel from '../../features/divination/InterpretationPanel.vue'
import { wishInterpretation } from '../../features/divination/privateInterpretation'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import DateField from '../../components/DateField.vue'
import NavLink from '../../components/NavLink.vue'
import ResultCardFrame from '../../components/ResultCardFrame.vue'
import SceneImage from '../../components/SceneImage.vue'
import SelectField from '../../components/SelectField.vue'
import { BEIJING_TIME_ZONE, birthTimezoneLabel } from '../../features/account/birth'
import { dateInZone } from '../../features/calendar/astronomy'
import { supportedCalendarDate } from '../../features/calendar/calendar'
import { apiMessage, identity, live, requestId, restoreIdentity } from '../../shared/api'
import { confirmAction, destination, go, toast } from '../../shared/navigation'
import { displayDate } from '../../shared/storage'
import { useTimedMotion } from '../../shared/motionInterruption'
import { holdLoginDraft, takeLoginDraft } from '../../features/account/authFlow'
import {
  canSave, deleteWish, getPrayer, getOwnWish, getWishTimes, joinPrayer, legacyWishes, listWishes, pendingWish, saveWish,
  saveWishProgress, wishColors, wishDraft, wishProgressChoices, wishStars, wishThemes, writePendingWish,
  type Wish, type WishDraft, type WishInput, type WishProgress, type WishSlot,
} from './wishes'

const props = defineProps<{ initial?: string; resume?: string; wallId?: string; wallNear?: string; readScroll?: () => number }>()
type Page = 'start' | 'write' | 'mine' | 'wall' | 'result'
const page = ref<Page>(props.initial === 'wall' || props.initial === 'mine' || props.initial === 'write' ? props.initial : 'start')
const ready = ref(false)
const loading = ref(false)
const saving = ref(false)
const deleting = ref(false)
const lighting = ref(false)
const changingProgress = ref(false)
const error = ref('')
const editing = ref<Wish>()
const result = ref<Wish>()
const confirmation = useTimedMotion(660)
const confirmed = confirmation.playing
const confirmedWish = ref('')
const prayer = ref<Awaited<ReturnType<typeof getPrayer>>>()
const rows = ref<Wish[]>([])
const historyDate = ref('')
const historyFilterOpen = ref(false)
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
let listRun = 0
let mounted = true
let prayerRun = 0
let prayerTimer: ReturnType<typeof setTimeout> | undefined
let historyScroll = 0
let historyLoaded = false
let writeReturn: 'mine' | 'start' = 'start'
let originalEdit = ''

const wall = ref<InstanceType<typeof WishWall>>()
const publishing = ref(false)
const wallEditor = ref(false)
const excerpt = ref('')
const wallError = ref('')
const wallSubmission = computed(() => result.value && wishWallDrafts.state.value[result.value.id]?.submission)
const isWallActive = computed(() => ['pending', 'published'].includes(result.value?.wall_publication?.status || ''))
const statusLabel = (wish: Wish) => wish.wall_publication ? publicationLabels[wish.wall_publication.status] : '仅自己可见'
watch([page,owner], () => { wallEditor.value = false; excerpt.value = ''; wallError.value = '' })
function openPublication() {
  const id = result.value?.id
  if (!id) return
  excerpt.value = wishWallDrafts.state.value[id]?.text || ''
  wallError.value = ''
  wallEditor.value = true
}
function updateExcerpt(event: Event) {
  const value = (event as CustomEvent<{ value: string }>).detail.value
  excerpt.value = value
  const id = result.value?.id
  if (!id) return
  wishWallDrafts.write({ ...wishWallDrafts.state.value, [id]: { text: value, submission: wallSubmission.value } })
}
function clearExcerptDraft(id: string) {
  const entries = { ...wishWallDrafts.state.value }
  delete entries[id]
  wishWallDrafts.write(entries)
}
async function publish(withdraw = false) {
  const item = result.value, account = owner.value
  const text = excerpt.value.trim()
  if (!item || !account || publishing.value || (!withdraw && !text)) return
  const existing = wallSubmission.value
  const submission = existing?.text === text ? existing : { id: requestId(), text }
  if (!withdraw && !wishWallDrafts.write({ ...wishWallDrafts.state.value, [item.id]: { text, submission } })) return
  publishing.value = true
  wallError.value = ''
  try {
    const next = await setWishPublication(item.id, withdraw ? undefined : submission)
    if (account !== owner.value || item.id !== result.value?.id) return
    result.value = next
    refreshRow(next)
    clearExcerptDraft(next.id)
    wallEditor.value = false
    excerpt.value = ''
  } catch (cause) { if (account === owner.value && item.id === result.value?.id) wallError.value = apiMessage(cause) }
  finally { publishing.value = false }
}
function withdrawPublication() {
  confirmAction('撤回这条摘句？', '公开列表与原链接会停止展示这条摘句。私人愿望仍会保留。', () => publish(true))
}
defineExpose({ resumeWall: () => wall.value?.resume() })

function emptyWish(): WishInput {
  const timezone = BEIJING_TIME_ZONE
  return { body: '', action: '', theme: '自我探索', star: '月亮', color: '星雾紫', slot_id: null, visibility_preference: 'private',
    timing: { timezone, day: dateInZone(timezone), clock: '20:00' } }
}

const localClock = (slot: WishSlot) => slot.local.slice(0, 16).replace('T', ' ')
const choices = (values: readonly string[]) => values.map(value => ({ value, label: value }))
const progressLabel = (value: WishProgress) => wishProgressChoices.find(item => item.value === value)?.label || '待开始'

function letterName(item: Wish) {
  const letters = Array.from(item.body.trim().replace(/\s+/g, ' '))
  return `「${letters.slice(0, 26).join('')}${letters.length > 26 ? '…' : ''}」`
}

function clearDraft() {
  editing.value = undefined
  selected.value = undefined
  optionsOpen.value = false
  draft.value = emptyWish()
  legacyId.value = ''
}

function goTo(value: Page, resumeHistory = false) {
  confirmation.settle()
  error.value = ''
  if (page.value === 'mine' && value !== 'mine') historyScroll = props.readScroll?.() || 0
  page.value = value
  if (value === 'mine' && (!resumeHistory || !historyLoaded)) void load()
  if (value !== 'result') { result.value = undefined; clearTimeout(prayerTimer) }
  void nextTick(() => uni.pageScrollTo({ scrollTop: value === 'mine' && resumeHistory ? historyScroll : 0, duration: 0 }))
}

function restoreDraft(value = wishDraft.state.value) {
  clearDraft()
  if (!value) return
  draft.value = { ...value.input, action: value.input.action || '', timing: { ...value.input.timing } }
  selected.value = value.slot
  legacyId.value = value.legacyId || ''
}

function write() {
  writeReturn = page.value === 'mine' ? 'mine' : 'start'
  restoreDraft()
  goTo('write')
}

function readDraft(): WishDraft {
  return { input: { ...draft.value, timing: { ...draft.value.timing } }, slot: selected.value, legacyId: legacyId.value || undefined }
}

function leaveEditor() {
  if (!editing.value) { goTo(writeReturn, true); return }
  const item = editing.value
  const leave = () => { void openWish(item) }
  if (JSON.stringify(readDraft()) === originalEdit) leave()
  else confirmAction('放弃本次修改？', `将回到 ${letterName(item)} 的已保存内容。`, leave)
}

function loginToSave() {
  go(destination('login', undefined, { next: 'wishes', tab: 'write', resume: holdLoginDraft({ kind: 'private-wish', wish: readDraft() }) }))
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
  if (!append) { rows.value = []; more.value = false; historyLoaded = false }
  try {
    const response = await listWishes(append ? rows.value.length : 0, historyDate.value)
    if (run !== listRun || account !== owner.value) return
    const combined = append ? [...rows.value, ...response.items] : response.items
    rows.value = [...new Map(combined.map(item => [item.id, item])).values()]
    more.value = response.more
    historyLoaded = true
  } catch (cause) {
    if (run === listRun && account === owner.value) error.value = apiMessage(cause)
  } finally {
    if (run === listRun) loading.value = false
  }
}

onMounted(async () => {
  try { await restoreIdentity() }
  finally {
    if (page.value === 'write') {
      const resume = takeLoginDraft(props.resume)
      restoreDraft(resume?.kind === 'private-wish' ? resume.wish : wishDraft.state.value)
    }
    ready.value = true
    if (page.value === 'mine') void load()
  }
})
onBeforeUnmount(() => { mounted = false; listRun++; prayerRun++; clearTimeout(prayerTimer) })
watch(owner, (next, previous) => {
  if (ready.value && next !== previous) {
    listRun++
    loading.value = false
    rows.value = []
    more.value = false
    historyLoaded = false
    historyScroll = 0
    historyDate.value = ''
    prayer.value = undefined
    clearDraft()
    goTo('start')
  }
})
watch(historyDate, () => { historyScroll = 0; if (page.value === 'mine') void load() })
watch([draft, selected, page, ready], () => {
  if (ready.value && page.value === 'write' && !editing.value && !pending.value
    && (draft.value.body.trim() || draft.value.action.trim() || wishDraft.state.value)) {
    wishDraft.write(draft.value.body.trim() || draft.value.action.trim() ? readDraft() : null)
  }
}, { deep: true })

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
  const { body, action, theme, color, star, timing, slot_id, visibility_preference } = item
  draft.value = { body, action, review_on: item.review_on, theme, color, star, timing: { ...timing, clock: timing.clock.slice(0, 5) }, slot_id, visibility_preference }
  selected.value = item.slot || undefined
  originalEdit = JSON.stringify(readDraft())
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
  const viewer = owner.value
  void refreshPrayer(item)
  if (!live) return
  try {
    const fresh = await getOwnWish(item.id)
    if (owner.value === viewer && result.value?.id === fresh.id) { result.value = fresh; refreshRow(fresh) }
  } catch (cause) { if (owner.value === viewer && result.value?.id === item.id) error.value = apiMessage(cause) }
}

async function refreshPrayer(item: Wish) {
  clearTimeout(prayerTimer)
  prayer.value = undefined
  const account = owner.value
  const run = ++prayerRun
  try {
    const status = await getPrayer()
    if (run === prayerRun && result.value?.id === item.id && account === owner.value) {
      prayer.value = status
      const dayMs = 86_400_000
      const untilTomorrow = dayMs - (Date.now() + 28_800_000) % dayMs
      prayerTimer = setTimeout(() => { if (result.value?.id === item.id) void refreshPrayer(result.value) }, untilTomorrow + 100)
    }
  } catch (cause) {
    if (run === prayerRun && result.value?.id === item.id && account === owner.value) error.value = apiMessage(cause)
  }
}

async function submit() {
  if (saving.value) return
  if (!canSave()) { loginToSave(); return }
  const account = owner.value
  const old = editing.value
  const motionRevision = confirmation.revision()
  const input: WishInput = pending.value?.input || { ...draft.value,
    body: draft.value.body.trim(), action: draft.value.action.trim(), timing: { ...draft.value.timing, clock: draft.value.timing.clock.slice(0, 5) },
    slot_id: selected.value?.id || null,
  }
  if (input.body.length < 4) return
  const id = old?.id || pending.value?.id || requestId()
  if (!old && !pending.value && !writePendingWish({ id, input })) return
  saving.value = true
  error.value = ''
  try {
    const saved = await saveWish(input, id, !!old, selected.value || null)
    if (account !== owner.value) return
    if (!old) { writePendingWish(null); wishDraft.write(null) }
    if (legacyId.value) legacyWishes.write(legacyWishes.state.value.filter(item => item.id !== legacyId.value))
    if (!mounted) return
    refreshRow(saved)
    clearDraft()
    const opened = openWish(saved)
    if (!old) {
      confirmedWish.value = saved.id
      confirmation.play(undefined, motionRevision)
    }
    await opened
  } catch (cause) {
    if (account === owner.value) error.value = apiMessage(cause)
  } finally { saving.value = false }
}

function refreshRow(item: Wish) {
  if (!historyLoaded) return
  const visible = rows.value.filter(row => row.id !== item.id)
  if (!historyDate.value || historyDate.value === item.timing.day) visible.push(item)
  rows.value = visible.sort((a, b) => b.updated_at.localeCompare(a.updated_at) || a.id.localeCompare(b.id))
}

async function changeProgress(item: Wish, progress: WishProgress) {
  if (changingProgress.value || progress === item.progress) return
  const account = owner.value
  changingProgress.value = true
  error.value = ''
  try {
    const saved = await saveWishProgress(item.id, progress)
    if (owner.value !== account) return
    refreshRow(saved)
    if (result.value?.id === item.id) result.value = saved
  } catch (cause) {
    if (owner.value === account && result.value?.id === item.id) error.value = apiMessage(cause)
  } finally { changingProgress.value = false }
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
  confirmAction('删除这封愿望？', `${displayDate(item.timing.day)} ${letterName(item)}`, async () => {
    if (deleting.value || account !== owner.value) return
    deleting.value = true
    try {
      await deleteWish(item.id)
      if (account !== owner.value) return
      clearExcerptDraft(item.id)
      rows.value = rows.value.filter(row => row.id !== item.id)
      goTo('mine', true)
      toast('愿望已删除')
    } catch (cause) { if (account === owner.value) error.value = apiMessage(cause) }
    finally { deleting.value = false }
  })
}

function abandonPending() {
  confirmAction('关闭本次重试？', '服务端可能已经保存，可以在「我的愿望」中核对。', () => {
    if (saving.value) return
    writePendingWish(null)
    goTo('mine')
  })
}
</script>

<template>
  <view class="content-width stack wish-workspace">
    <text v-if="error" class="notice" role="alert">{{ error }}</text>
    <text v-if="!ready" class="muted" role="status">正在读取账号…</text>
    <view v-else-if="page === 'wall'" class="stack">
      <WishWall ref="wall" :id="wallId" :near="wallNear" />
      <view v-if="!wallId" class="actions">
        <button class="btn primary" @tap="write">写下私人愿望</button>
        <button class="link" @tap="goTo('mine', true)">我的愿望</button>
      </view>
    </view>
    <view v-else-if="page === 'start'" class="wish-grid">
      <view class="panel stack wish-panel wish-intro wish-stationery">
        <text class="wish-heading content-title">写下你想认真对待的一件事</text>
        <text class="muted">可以是一件明天就能开始的小事，也可以是想留给以后的一句话。</text>
        <view class="wish-lines" aria-hidden="true" />
        <button class="btn primary wish-start" @tap="write">{{ pending ? '继续保存愿望' : wishDraft.state.value ? '继续写愿望' : '写下愿望' }}</button>
        <view class="wish-links"><button class="link" @tap="goTo('mine')">我的愿望</button>
          <button class="link" @tap="goTo('wall')">愿望墙</button></view>
      </view>
      <view class="wish-scene" aria-hidden="true"><SceneImage scene="wishes" /></view>
    </view>
    <view v-else-if="page === 'mine' && !canSave()" class="panel stack wish-panel">
      <text>登录后可查看账号中的私人愿望。</text>
      <NavLink class="btn primary" :to="destination('login', undefined, { next: 'wishes', tab: 'mine' })">登录看我的愿望</NavLink>
      <button class="link" @tap="goTo('start')">返回私人信笺</button>
    </view>
    <view v-else-if="page === 'write'" class="wish-grid">
      <view class="panel stack wish-panel wish-letter wish-stationery">
        <text class="panel-head">{{ editing ? '编辑愿望' : '写下愿望' }}</text>
        <text v-if="editing" class="muted small">{{ displayDate(editing.timing.day) }} · {{ letterName(editing) }}</text>
        <text class="gold small">{{ live && canSave() ? '仅账号本人可见' : '草稿留在此设备' }}</text>
        <template v-if="pending">
          <text class="notice">保存结果待确认。重试沿用原内容和编号。</text>
          <text class="wish-text">{{ pending.input.body }}</text>
        </template>
        <template v-else>
          <view>
            <text class="field-label">愿望正文</text>
            <textarea v-model="draft.body" class="field area wish-body" maxlength="300" placeholder="我想认真对待的是……"
              aria-label="愿望正文" aria-describedby="wish-count" :disabled="saving" />
            <text id="wish-count" class="muted small wish-count">{{ draft.body.trim().length < 4 ? '至少 4 个字 · ' : '' }}{{ draft.body.length }} / 300</text>
          </view>
          <view v-if="draft.body.trim().length >= 4 || draft.action">
            <text class="field-label">我能做的一小步 <text class="muted small">选填</text></text>
            <input v-model="draft.action" class="field" maxlength="120" placeholder="例如周六先留十分钟列个清单"
              aria-label="我能做的一小步" :disabled="saving" />
          </view>
          <button v-if="draft.body.trim().length >= 4" class="link wish-options" :aria-expanded="optionsOpen"
            @tap="optionsOpen = !optionsOpen">{{ optionsOpen ? '收起选填设置' : '补充颜色、星体或日期' }}</button>
          <view v-if="optionsOpen" class="stack">
            <view class="cols-2">
              <SelectField v-model="draft.theme" label="主题" :options="choices(wishThemes)" />
              <SelectField v-model="draft.color" label="信笺色" :options="choices(wishColors)" />
              <SelectField :model-value="draft.star" label="星体" :options="choices(wishStars)" @update:model-value="draft.star = $event as WishInput['star']; selected = undefined" />
              <DateField label="自己回看这封愿望的日期（可选）" :model-value="draft.review_on || ''" @update:model-value="draft.review_on = $event || null" />
              <button v-if="draft.review_on" class="link" @tap="draft.review_on = null">清除回看日</button>
              <DateField :model-value="draft.timing.day" label="愿望日期" start="1901-01-01" @update:model-value="changeTime('day', $event)" />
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
          {{ pending ? '重试本次保存' : editing ? '保存修改' : canSave() ? '保存私人愿望' : '登录保存这封愿望' }}
        </button>
        <button v-if="pending && !saving" class="link" @tap="abandonPending">关闭本次重试</button>
        <button v-else class="link" :disabled="saving" @tap="leaveEditor">{{ editing ? '返回本封愿望' : '返回' }}</button>
      </view>
      <view class="wish-scene" aria-hidden="true"><SceneImage scene="wishes" /></view>
    </view>
    <view v-else-if="page === 'result' && result" class="wish-grid">
      <ResultCardFrame title="私人愿望" :date="displayDate(result.timing.day)" full>
        <text class="wish-text" :class="{ 'wish-confirmed': confirmed && confirmedWish === result.id }" selectable>{{ result.body }}</text>
        <InterpretationPanel :document="wishInterpretation(result)" button-only label="把这封愿望拆成一步" />
        <text v-if="result.review_on" class="notice">我的回看日 · {{ displayDate(result.review_on) }}</text>
        <view v-if="result.action" class="stack wish-reference"><text class="gold">我能做的一小步</text><text selectable>{{ result.action }}</text></view>
        <button v-else class="link wish-options" @tap="edit(result)">加一件我能做的小事</button>
        <view class="stack wish-reference">
          <text class="gold">进展 · {{ progressLabel(result.progress) }}</text>
          <view class="chips" aria-label="标记愿望进展">
            <button v-for="item in wishProgressChoices" :key="item.value" class="chip wish-progress-option"
              :class="{ selected: result.progress === item.value }" :aria-pressed="result.progress === item.value"
              :disabled="changingProgress || deleting" @tap="changeProgress(result, item.value)">{{ item.label }}</button>
          </view>
        </view>
        <view v-if="result.slot" class="stack wish-reference">
          <text class="gold">{{ result.slot.name }} · {{ localClock(result.slot) }}</text>
          <text class="muted small">{{ birthTimezoneLabel(result.timing.timezone) }} · {{ readingSource(result.slot.source.name) }}</text>
          <NavLink v-if="result.slot.kind === 'phase'" class="link"
            :to="destination('today', 'calendar', { date: result.slot.date, timezone: result.timing.timezone, event: result.slot.id })">在日历核对月相</NavLink>
        </view>
        <text v-if="result.slot || result.theme !== '自我探索' || result.star !== '月亮' || result.color !== '星雾紫'"
          class="muted small">{{ result.theme }} · {{ result.star }} · {{ result.color }}</text>
        <view class="wish-prayer">
          <view class="wish-lamp" aria-hidden="true"><SceneImage scene="wishes" /></view>
          <view>
            <text v-if="lighting || prayer?.joined_at" class="gold wish-progress" role="status">{{ lighting ? '正在记录点灯…' : '今天已点灯' }}</text>
            <button v-else class="btn" @tap="light">为今天点一盏灯</button>
            <text class="muted small block" role="status">{{ prayer?.day ? displayDate(prayer.day) + ' · ' : '' }}按北京时间每日记录一次</text>
          </view>
        </view>
        <view class="actions">
          <button class="btn" @tap="goTo('mine', true)">回看我的愿望</button>
          <button class="link" :disabled="changingProgress || deleting" @tap="edit(result)">编辑愿望</button>
          <button v-if="live && !isWallActive" class="link wish-publish-open" @tap="openPublication">预览愿望墙摘句</button>
          <button v-if="live && isWallActive" class="link wish-withdraw" :disabled="publishing" @tap="withdrawPublication">撤回公开摘句</button>
          <button class="link" :disabled="deleting || changingProgress" @tap="discard(result)">删除愿望</button>
        </view>
        <view class="stack wish-scope">
          <text class="muted small">私人愿望 · 仅自己可见</text>
          <text v-if="result.wall_publication" class="gold wish-wall-status">公开摘句 · {{ statusLabel(result) }}</text>
          <text v-if="isWallActive">{{ result.wall_publication?.excerpt }}</text>
          <NavLink v-if="result.wall_publication?.status === 'published'" class="link"
            :to="destination('divination', 'wishes', { tab: 'wall', entry: result.wall_publication.id })">打开公开摘句 · {{ result.blessing_count || 0 }} 个祝福</NavLink>
          <text v-if="wallError && !wallEditor" role="alert" class="notice">{{ wallError }}</text>
        </view>
      </ResultCardFrame>
      <DetailDialog v-if="wallEditor && result" title="预览愿望墙摘句" :dirty="publishing" return-label="返回私人愿望" @close="wallEditor = false">
        <view class="stack"><text>审核通过后，任何访客可读下方摘句。署名为「匿名星友」。</text>
          <text class="muted small">私人愿望、行动和回看日仍仅自己可见。</text>
          <textarea :value="excerpt" class="field area wall-excerpt-input" maxlength="120" placeholder="愿意公开的摘句" :disabled="publishing" @input="updateExcerpt" />
          <text v-if="excerpt.trim()" class="notice">匿名星友 · {{ excerpt.trim() }}</text>
          <text v-if="wallError" class="notice" role="alert">{{ wallError }}</text>
          <view class="actions">
            <button class="btn primary wall-submit" :disabled="publishing || !excerpt.trim()" @tap="publish()">{{ publishing ? '正在提交…' : '提交公开审核' }}</button>
            <button class="btn wall-cancel" :disabled="publishing" @tap="wallEditor = false">取消公开</button>
          </view>
        </view>
      </DetailDialog>
      <view class="wish-scene" aria-hidden="true"><SceneImage scene="wishes" /></view>
    </view>
    <view v-else-if="page === 'mine'" class="panel stack wish-panel wish-history">
      <view class="section-heading"><text class="panel-head">我的愿望</text><button class="btn" @tap="write">写下愿望</button></view>
      <view class="actions wish-filter">
        <button class="btn" :aria-expanded="historyFilterOpen" @tap="historyFilterOpen = !historyFilterOpen">
          {{ historyDate ? '日期 · ' + displayDate(historyDate) : '按日期筛选' }}
        </button>
        <button v-if="historyDate" class="link" @tap="historyDate = ''">查看全部日期</button>
      </view>
      <DateField v-show="historyFilterOpen" :model-value="historyDate" label="愿望日期" start="1901-01-01" @update:model-value="historyDate = $event; historyFilterOpen = false" />
      <view class="wish-history-list">
        <text v-if="loading && !rows.length" class="muted" role="status">正在读取愿望…</text>
        <text v-else-if="!rows.length" class="muted">{{ historyDate ? '这一天没有私人愿望。' : '还没有私人愿望。' }}</text>
        <view v-for="item in rows" :key="item.id" class="wish-history-row">
          <text class="gold small">{{ displayDate(item.timing.day) }} · {{ progressLabel(item.progress) }} · {{ statusLabel(item) }}</text>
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
      </view>
      <view class="actions"><button class="link" @tap="goTo('start')">返回私人信笺</button><button class="link" @tap="goTo('wall')">愿望墙</button></view>
    </view>
  </view>
</template>

<style scoped>
.wish-workspace,.wish-grid { display:grid; gap:16px; align-items:start; }
.wish-panel { background:linear-gradient(130deg,#372943ec,#1c1327ed); border-color:#b2916565; }
.wish-stationery { background:var(--silk-weave), linear-gradient(145deg,#3a293f,#25192d); }
.wish-lines { height:53px; background:repeating-linear-gradient(transparent 0 16px,#d7b9884d 16px 17px); }
.wish-heading { font:650 clamp(26px,4vw,43px)/1.25 var(--serif); color:#f7e8d2; }
.wish-start { justify-self:start; }
.wish-links { display:flex; flex-wrap:wrap; gap:12px; }
.wish-scene { display:none; }
.wish-body { min-height:125px; background:#140d20aa; }
.wish-count { display:block; text-align:right; margin-top:5px; }
.wish-options { justify-self:start; text-align:left; }
.wish-slot.selected { color:#ffe4a0; border-color:#d6b66ca8; background:#51394dda; }
.wish-text { white-space:pre-wrap; overflow-wrap:anywhere; line-height:1.75; font-size:18px; }
.wish-confirmed { animation:wish-ink 620ms ease-out; }
@keyframes wish-ink { 0%,100% { text-shadow:none; } 36% { color:#ffebbe; text-shadow:0 0 8px #e8b96388; } }
.wish-reference { padding:9px 0; border-top:1px solid #a589654d; }
.wish-prayer { display:flex; align-items:center; gap:10px; padding:10px 0; }
.wish-progress { display:flex; align-items:center; min-height:44px; }
.wish-lamp { width:52px; height:52px; overflow:hidden; border-radius:8px; border:1px solid var(--gilt-edge); }
.wish-progress-option { min-height: var(--control-height); }
.wish-history-row { display:grid; gap:6px; padding:12px 0; border-top:1px solid #b291653a; }
.wish-history-row .btn { justify-self:start; }
.wish-snippet { overflow-wrap:anywhere; white-space:pre-wrap; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
@media (min-width:768px) {
  .wish-grid { grid-template-columns:minmax(0,1.18fr) minmax(280px,.82fr); }
  .wish-scene { display:block; height:clamp(255px,38vw,455px); overflow:hidden; border-radius:14px; border:1px solid #b2916560; }
  .wish-history-list { max-height:min(62vh,620px); overflow-y:auto; overscroll-behavior:contain; }
}
</style>
