<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import DateField from '../../components/DateField.vue'
import NavLink from '../../components/NavLink.vue'
import { apiMessage, live, restoreIdentity } from '../../shared/api'
import { confirmAction, destination, go, type Query } from '../../shared/navigation'
import { dateKey, makeId } from '../../shared/storage'
import { fetchReading, readings } from '../divination/records'
import { holdLoginDraft, takeLoginDraft } from './authFlow'
import { account, deleteJournal, fetchJournalDay, journal, searchJournal, storeJournal, type JournalEntry } from './state'

const props = defineProps<{ view: string; query: Query }>()
const editing = computed(() => props.view === 'journal-edit')
const entry = ref<JournalEntry>()
const results = ref<JournalEntry[]>([])
const loading = ref(live)
const saving = ref(false)
const error = ref('')
const loadFailed = ref(false)
const keyword = ref('')
const more = ref(false)
const date = ref(props.query.date || journal.state.value.find(item => item.id === props.query.id)?.date || props.query.id || dateKey())
const title = ref('')
const content = ref('')
const sourceId = ref('')
const detached = ref(false)
const restored = ref(false)
const source = computed(() => readings.state.value.find(item => item.id === sourceId.value))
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

function changeDate(next: string) {
  drafts.set(date.value, {
    title: title.value, content: content.value, source: sourceId.value, detached: detached.value,
  })
  date.value = next
  void loadDay()
}

onMounted(async () => {
  if (live) await restoreIdentity()
  if (props.view === 'journal') return void loadList()
  const draft = editing.value && account.state.value ? takeLoginDraft(props.query.resume) : undefined
  if (draft?.kind === 'journal') {
    date.value = draft.date
    drafts.set(draft.date, { title: draft.title, content: draft.text, source: props.query.source || '', detached: false })
  }
  await loadDay()
  if (live && props.query.source !== sourceId.value && props.query.source) await fetchReading(props.query.source).catch(() => undefined)
})

watch(keyword, () => {
  results.value = []
  more.value = false
  revision++
  loading.value = true
  clearTimeout(timer)
  timer = setTimeout(loadList, 220)
})
onBeforeUnmount(() => { clearTimeout(timer); revision++ })

async function save() {
  if (saving.value || loading.value || loadFailed.value || !content.value.trim()) return
  if (live && !account.state.value) {
    const resume = holdLoginDraft({ kind: 'journal', title: title.value, text: content.value, date: date.value })
    return void go(destination('login', undefined, { nextView: 'journal-edit', date: date.value, source: sourceId.value || undefined, resume }))
  }
  saving.value = true
  error.value = ''
  try {
    const linkedId = !live || source.value?.online || sourceId.value === entry.value?.sourceId ? sourceId.value : ''
    const saved = await storeJournal({
      id: entry.value?.id || makeId(),
      title: title.value.trim() || content.value.trim().slice(0, 18),
      content: content.value.trim(),
      updated: dateKey(),
      date: date.value,
      sourceId: linkedId || undefined,
      orphanedSource: !detached.value && entry.value?.orphanedSource,
    }, Boolean(linkedId), detached.value)
    drafts.delete(date.value)
    void go(destination('account', 'journal-entry', { id: saved.id }), 'replace')
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    saving.value = false
  }
}

function remove() {
  if (!entry.value) return
  const item = entry.value
  confirmAction('删除日记', '删除这一天的私人记录。', async () => {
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
        <NavLink class="btn primary" :to="destination('account', 'journal-edit', { date: dateKey() })">写今天的日记</NavLink>
      </view>
      <input v-model="keyword" class="field journal-search" aria-label="搜索日记" placeholder="搜索日期、标题或正文" maxlength="120" />
      <view class="panel stack">
        <text v-if="loading" class="muted" role="status">正在读取日记…</text>
        <text v-else-if="!results.length && !error" class="muted">{{ keyword ? '没有符合条件的日记。' : '还没有日记。每个日期可以写一篇私人记录。' }}</text>
        <NavLink v-for="item in results" :key="item.id" class="row-link" :to="destination('account', 'journal-entry', { id: item.id })">
          <text>{{ item.title }}</text><text class="muted">{{ item.date }}</text>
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
      <view><text class="field-label">标题</text><input v-model="title" class="field" maxlength="120" placeholder="给记录起个名字" /></view>
      <view><text class="field-label">日记正文</text><textarea v-model="content" class="field area" maxlength="8000" placeholder="今天，你观察到了什么？" /></view>
      <view v-if="sourceId || (entry?.orphanedSource && !detached)" class="row">
        <text>{{ live && source && !source.online ? '这份本机体验无法关联到在线日记' : source ? '关联体验 · ' + source.title : '原关联体验已不可用' }}</text>
        <button class="link" @tap="chooseSource('')">移除关联</button>
      </view>
      <button v-if="proposed && proposed.id !== sourceId" class="btn" @tap="chooseSource(proposed.id)">关联本次体验</button>
      <button class="btn primary" :disabled="saving || !content.trim() || loadFailed" @tap="save">
        {{ saving ? '正在保存…' : '保存日记' }}
      </button>
    </view>
    <view v-else-if="entry" class="panel stack journal-sheet">
      <AppIcon name="note" class="journal-mark" />
      <text class="panel-head">{{ entry.title }}</text>
      <text class="muted">{{ entry.date }} · 私人记录 · 更新于 {{ entry.updated.slice(0, 10) }}</text>
      <text class="journal-body">{{ entry.content }}</text>
      <NavLink v-if="source" class="link" :to="destination('account', 'result', { id: source.id })">关联体验 · {{ source.title }}</NavLink>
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
      <button class="link" @tap="view === 'journal' ? loadList() : loadDay()">重新读取</button>
    </view>
  </view>
</template>

<style scoped>
.journal-sheet { border-color: #aa906369; background: linear-gradient(145deg, #34253d, #1c1427); }
.journal-mark { width: 34px; height: 34px; }
.journal-body { white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.75; }
</style>
