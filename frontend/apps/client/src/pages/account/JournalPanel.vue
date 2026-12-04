<script setup lang="ts">
import { beijingStamp } from '../../shared/beijingTime'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import DateField from '../../components/DateField.vue'
import NavLink from '../../components/NavLink.vue'
import { accountStore, ApiError, apiMessage, identity, live, restoreIdentity } from '../../shared/api'
import { confirmAction, destination, go, type Query } from '../../shared/navigation'
import { dateKey, makeId } from '../../shared/storage'
import { useVisibleViewport } from '../../shared/visibleViewport'
import { usePageAnchor } from '../../shared/listViewport'
import { focusAccountLink } from '../../features/account/returnFocus'
import { fetchReading, readings } from '../../features/divination/records'
import { holdLoginDraft, takeLoginDraft } from '../../features/account/authFlow'
import { account, deleteJournal, fetchJournalDay, journal, searchJournal, storeJournal, type JournalEntry } from '../../features/account/state'

const props = defineProps<{ view: string; query: Query; appearance?: number }>()
const editing = computed(() => props.view === 'journal-edit')
const { keyboardBottom } = useVisibleViewport(() => editing.value)
const entry = ref<JournalEntry>()
const results = ref<JournalEntry[]>([])
const loading = ref(live)
const saving = ref(false)
const error = ref('')
const loadFailed = ref(false)
const conflict = ref(false)
const keyword = ref('')
const today = ref<JournalEntry>()
const todayKey = dateKey()
const journalReturn = accountStore('journal-search', { keyword: '', id: '' })
const highlight = ref('')
const more = ref(false)
const date = ref(props.query.date || journal.state.value.find(item => item.id === props.query.id)?.date || props.query.id || dateKey())
const title = ref('')
const content = ref('')
const sourceId = ref('')
const detached = ref(false)
const restored = ref(false)
const source = computed(() => readings.state.value.find(item => item.id === sourceId.value))
const sourceTarget = computed(() => destination('account', 'result', {
  id: sourceId.value, from: 'journal', journalDay: date.value, journalView: props.view,
}))
const scrollToLink = usePageAnchor()
const proposed = computed(() => readings.state.value.find(item => item.id === props.query.source))
const drafts = new Map<string, { title: string; content: string; source: string; detached: boolean }>()
let revision = 0
let timer: ReturnType<typeof setTimeout> | undefined

async function loadDay() {
  const round = ++revision
  loading.value = true
  loadFailed.value = false
  error.value = ''
  try {
    const found = live && account.state.value
      ? await fetchJournalDay(date.value)
      : journal.state.value.find(item => item.date === date.value)
    if (round !== revision) return
    entry.value = found
    conflict.value = false
    const draft = drafts.get(date.value)
    restored.value = !!draft
    title.value = draft?.title ?? found?.title ?? ''
    content.value = draft?.content ?? found?.content ?? ''
    sourceId.value = draft?.source ?? found?.sourceId ?? (found ? '' : props.query.source || '')
    detached.value = draft?.detached ?? false
    if (live && sourceId.value) await fetchReading(sourceId.value).catch(() => undefined)
  } catch (cause) {
    if (round === revision) { error.value = apiMessage(cause); loadFailed.value = true }
  } finally {
    if (round === revision) loading.value = false
  }
}

async function loadList(before?: string) {
  const round = ++revision
  loading.value = true
  error.value = ''
  const value = keyword.value.trim()
  try {
    const items = live && account.state.value
      ? await searchJournal(value, before)
      : journal.state.value.filter(item => (item.title + item.date + item.content).includes(value)).sort((a, b) => b.date.localeCompare(a.date))
    if (round !== revision) return
    results.value = before ? [...results.value, ...items] : items
    more.value = !!(live && account.state.value && items.length === 30)
  } catch (cause) {
    if (round === revision) error.value = apiMessage(cause)
  } finally {
    if (round === revision) loading.value = false
  }
}

async function loadToday() {
  const owner = identity.value?.id
  try {
    const current = live && account.state.value ? await fetchJournalDay(todayKey) : journal.state.value.find(item => item.date === todayKey)
    if (identity.value?.id === owner) today.value = current
  } catch { /* The list has a separate retry for network failures. */ }
}

function remember(id: string) {
  highlight.value = id
  journalReturn.write({ keyword: keyword.value, id })
}

function stashDay() {
  drafts.set(date.value, { title: title.value, content: content.value, source: sourceId.value, detached: detached.value })
}

function refreshDraft() {
  if (content.value.trim() || title.value.trim() || detached.value) stashDay()
  void loadDay()
}

function changeDate(next: string) {
  if (loading.value || saving.value || next === date.value) return
  stashDay()
  date.value = next
  void loadDay()
}

onMounted(async () => {
  if (live) await restoreIdentity()
  if (props.view === 'journal') {
    keyword.value = journalReturn.state.value.keyword
    highlight.value = journalReturn.state.value.id
    void loadToday()
    return void loadList()
  }
  const draft = editing.value && account.state.value ? takeLoginDraft(props.query.resume) : undefined
  if (draft?.kind === 'journal') {
    date.value = draft.date
    drafts.set(draft.date, { title: draft.title, content: draft.text, source: props.query.source || '', detached: false })
  }
  await loadDay()
  if (props.query.anchor === 'reading' && source.value) {
    const id = 'journal-origin-' + date.value
    scrollToLink('#' + id, 112)
    void focusAccountLink(id)
  }
  if (live && props.query.source !== sourceId.value && props.query.source) await fetchReading(props.query.source).catch(() => undefined)
})

let leavingForReading = false
function rememberSource() { leavingForReading = true }
watch(() => props.appearance, () => {
  if (leavingForReading) {
    leavingForReading = false
    void focusAccountLink('journal-origin-' + date.value)
  }
  if (props.view === 'journal' && highlight.value) void focusAccountLink('journal-row-' + highlight.value)
})
watch(keyword, () => {
  results.value = []
  more.value = false
  revision++
  loading.value = true
  clearTimeout(timer)
  timer = setTimeout(loadList, 220)
})
watch(() => journal.state.value, () => {
  if (props.view === 'journal') { void loadToday(); void loadList() }
})
watch(() => identity.value?.id, (owner, before) => {
  if (!before || before === owner) return
  ++revision
  drafts.clear()
  title.value = ''
  content.value = ''
  sourceId.value = ''
  detached.value = false
  entry.value = undefined
  today.value = undefined
  if (props.view === 'journal') { keyword.value = ''; void loadList(); void loadToday() }
  else void loadDay()
})
onBeforeUnmount(() => { clearTimeout(timer); revision++ })

function save(confirmed = false) {
  if (saving.value || loading.value || loadFailed.value || conflict.value || !content.value.trim()) return
  if (live && !account.state.value) {
    const resume = holdLoginDraft({ kind: 'journal', title: title.value, text: content.value, date: date.value })
    return void go(destination('login', undefined, { nextView: 'journal-edit', date: date.value, source: sourceId.value || undefined, resume }))
  }
  if (!confirmed && entry.value && props.query.id !== date.value) {
    const day = date.value
    const owner = identity.value?.id
    return confirmAction('更新这一天的日记？', day + ' 已有「' + entry.value.title + '」。确认后用当前草稿更新。', () => {
      if (day === date.value && owner === identity.value?.id) save(true)
    })
  }
  void submit()
}

async function submit() {
  saving.value = true
  error.value = ''
  const owner = identity.value?.id
  const day = date.value
  try {
    const linkedId = !live || source.value?.online || sourceId.value === entry.value?.sourceId ? sourceId.value : ''
    const saved = await storeJournal({
      id: entry.value?.id || makeId(),
      title: title.value.trim() || content.value.trim().slice(0, 18),
      content: content.value.trim(),
      updated: dateKey(),
      date: day,
      sourceId: linkedId || undefined,
      orphanedSource: !detached.value && entry.value?.orphanedSource,
    }, Boolean(linkedId), detached.value, entry.value?.updated ?? null)
    if (identity.value?.id !== owner || date.value !== day) return
    drafts.delete(day)
    void go(destination('account', 'journal-entry', { id: saved.id }), 'replace')
  } catch (cause) {
    if (identity.value?.id === owner) {
      conflict.value = cause instanceof ApiError && cause.code === 'journal_changed'
      error.value = apiMessage(cause)
    }
  } finally {
    saving.value = false
  }
}

function remove() {
  if (!entry.value) return
  const item = entry.value
  confirmAction('删除日记「' + item.title + '」？', item.date + ' 的私人记录将被删除。', async () => {
    try {
      await deleteJournal(item)
      void go(destination('account', 'journal'), 'replace')
    } catch (cause) {
      error.value = apiMessage(cause)
    }
  })
}

function chooseSource(id: string) {
  sourceId.value = id
  detached.value = !id
}
</script>

<template>
  <view class="content-width stack">
    <template v-if="view === 'journal'">
      <view class="actions">
        <NavLink v-if="today" class="btn primary" :to="destination('account', 'journal-entry', { id: today.id })" @tap="remember(today.id)" @click="remember(today.id)">回看今天</NavLink>
        <NavLink v-else class="btn primary" :to="destination('account', 'journal-edit', { date: todayKey })">写今天的日记</NavLink>
      </view>
      <input v-model="keyword" class="field journal-search" aria-label="搜索日记" placeholder="搜索日期、标题或正文" maxlength="120" />
      <view class="panel stack">
        <text v-if="loading" class="muted" role="status">正在读取日记…</text>
        <text v-else-if="!results.length && !error" class="muted">{{ keyword ? '没有符合条件的日记。' : '还没有日记。每个日期可以写一篇私人记录。' }}</text>
        <NavLink v-for="item in results" :key="item.id" class="row-link journal-row" :class="{ highlighted: highlight === item.id }"
          :id="'journal-row-' + item.id" :to="destination('account', 'journal-entry', { id: item.id })" @tap="remember(item.id)" @click="remember(item.id)">
          <text>{{ item.title }}</text><text class="muted small">{{ item.date }} · {{ item.content.slice(0, 72) }}</text>
        </NavLink>
        <button v-if="more" class="btn" :disabled="loading" @tap="loadList(results[results.length - 1]?.date)">查看更多</button>
      </view>
    </template>
    <text v-else-if="loading" class="panel muted" role="status">正在读取日记…</text>
    <view v-else-if="editing" class="panel stack journal-sheet">
      <DateField :model-value="date" label="日期" @update:model-value="changeDate" />
      <text class="muted small">每个日期一篇。切换时保留当前页的草稿。</text>
      <text v-if="restored" class="gold small">已恢复这一天的草稿。</text>
      <text v-if="entry" class="gold small">这一天已有日记，保存时会更新原记录。</text>
      <view><text class="field-label">日记正文</text><textarea v-model="content" :cursor-spacing="80" class="field area" aria-label="日记正文" maxlength="8000" placeholder="今天，你观察到了什么？" /></view>
      <button class="btn primary journal-save" :class="{ 'above-keyboard': keyboardBottom }" :style="{ '--keyboard-bottom': keyboardBottom }" :disabled="saving || !content.trim() || loadFailed || conflict" @tap="save()">
        {{ saving ? '正在保存…' : '保存日记' }}
      </button>
      <view><text class="field-label">标题（可选）</text><input v-model="title" class="field" maxlength="120" placeholder="给记录起个名字" /></view>
      <view v-if="sourceId || (entry?.orphanedSource && !detached)" class="row">
        <NavLink v-if="source?.online || (!live && source)" class="link" :id="'journal-origin-' + date" :to="sourceTarget" @click="rememberSource" @tap="rememberSource">关联体验 · {{ source?.title }}</NavLink>
        <text v-else>{{ source ? '这份本机体验无法关联到在线日记' : '原关联体验已不可用' }}</text>
        <button class="link" @tap="chooseSource('')">移除关联</button>
      </view>
      <button v-if="proposed && proposed.id !== sourceId" class="btn" @tap="chooseSource(proposed.id)">关联本次体验</button>
    </view>
    <view v-else-if="entry" class="panel stack journal-sheet">
      <AppIcon name="note" class="journal-mark" />
      <text class="panel-head">{{ entry.title }}</text>
      <text class="muted">{{ entry.date }} · 私人记录 · 更新于 {{ beijingStamp(entry.updated, true).slice(0, 10) }}</text>
      <text class="journal-body">{{ entry.content }}</text>
      <NavLink v-if="source" class="link" :id="'journal-origin-' + date" :to="sourceTarget" @click="rememberSource" @tap="rememberSource">关联体验 · {{ source.title }}</NavLink>
      <text v-else-if="sourceId || entry.orphanedSource" class="muted small">原关联体验已不可用。</text>
      <view class="actions">
        <NavLink class="btn primary" :to="destination('account', 'journal-edit', { id: entry.id })">编辑日记</NavLink>
        <button class="btn" @tap="remove">删除日记</button>
      </view>
    </view>
    <view v-else class="panel stack">
      <text>{{ error || '这条日记已不存在。' }}</text>
      <NavLink class="link" :to="destination('account', 'journal')">返回日记列表</NavLink>
    </view>
    <view v-if="error && (editing || view === 'journal')" class="notice">
      <text role="alert" class="error">{{ error }}</text>
      <button class="link" @tap="view === 'journal' ? loadList() : refreshDraft()">{{ editing ? '保留草稿，读取最新日记' : '重新读取' }}</button>
    </view>
  </view>
</template>

<style scoped>
.journal-sheet { border-color: #aa906369; background: linear-gradient(145deg, #34253d, #1c1427); }
.journal-mark { width: 34px; height: 34px; }
.journal-body { white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.75; }
.journal-row { display:grid; gap:4px; }
.journal-row.highlighted { outline:1px solid #bd986b; }
.journal-save { justify-self:start; }
.journal-save.above-keyboard {
  position: fixed;
  z-index: 24;
  left: 16px;
  bottom: calc(var(--keyboard-bottom) + 8px);
}
</style>
