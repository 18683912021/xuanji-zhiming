<script setup lang="ts">
import { readingSource } from '../../shared/readingText'
import { BEIJING_TIME_ZONE, timeZoneLabel } from '../../shared/beijingTime'
import { computed, onActivated, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import AppSwitch from '../../components/AppSwitch.vue'
import DateField from '../../components/DateField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { api, apiMessage, live } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'
import { displayDate, makeId, offsetDate } from '../../shared/storage'
import { restorePageViewport } from '../../shared/listViewport'
import { todayClock } from './todayClock'
import AlmanacPanel from './AlmanacPanel.vue'
import {
  auspiciousSearches, fetchAuspicious, saveAuspiciousSearch,
  type AuspiciousOptions, type AuspiciousQuery, type AuspiciousSearch, type ExclusionReason,
} from './almanac'
import { calendarSelection, dateInZone, validZone } from './astronomy'
import { supportedCalendarDate } from './calendar'

const props = defineProps<{ query: Query; appearance?: number; readScroll?: () => number }>()
const cached = auspiciousSearches.state.value.find(item => item.id === props.query.search)
const calendar = calendarSelection.state.value
const requestedZone = props.query.timezone || props.query.tz || (calendar.date && calendar.timezone) || todayClock.value.timezone
const timezone = cached?.timezone || (validZone(requestedZone) ? requestedZone : BEIJING_TIME_ZONE)
const anchor = cached?.anchor || (supportedCalendarDate(props.query.date) ? props.query.date
  : supportedCalendarDate(calendar.date) ? calendar.date : dateInZone(timezone))
const latest = computed(() => auspiciousSearches.state.value.find(item => item.anchor === anchor && item.timezone === timezone))
const defaultEnd = offsetDate(anchor, 28)
const draft = ref<AuspiciousQuery>(cached ? { ...cached.page.query } : {
  start: anchor, end: defaultEnd > '2099-12-31' ? '2099-12-31' : defaultEnd,
  activity: '出行', weekends_only: false,
})
const snapshot = shallowRef(cached)
const result = computed(() => snapshot.value?.page)
const selectedDay = computed(() => snapshot.value?.selected)
const selectedItem = computed(() => result.value?.items.find(item => item.date === selectedDay.value))
const filters = ref(!cached)
const options = ref<AuspiciousOptions>()
const setupError = ref('')
const error = ref('')
const pending = ref(false)
const exclusionOpen = ref(false)
const previewOpen = ref(false)
const compact = ref(uni.getWindowInfo().windowWidth < 768)
const edited = computed(() => result.value && Object.keys(draft.value).some(key => {
  const name = key as keyof AuspiciousQuery
  return draft.value[name] !== result.value?.query[name]
}))
const labels: Record<ExclusionReason, string> = { weekday: '非周末', taboo: '事项列于日忌', not_listed: '事项未列于日宜' }
const exclusionGroups = computed(() => (Object.keys(labels) as ExclusionReason[]).map(reason => ({
  reason, label: labels[reason], entries: result.value?.exclusions.filter(row => row.reason === reason) || [],
})))
const selectedLink = computed(() => destination('today', 'almanac', {
  date: selectedDay.value, timezone, from: 'auspicious', search: snapshot.value?.id,
  anchor, rule: result.value?.source.rule_version,
}))

async function loadOptions() {
  if (!live) return
  setupError.value = ''
  try { options.value = await api<AuspiciousOptions>('/calendar/auspicious/options') }
  catch (cause) { setupError.value = apiMessage(cause) }
}
onMounted(loadOptions)

// #ifdef H5
const mobile = window.matchMedia('(max-width: 767px)')
function resize(event: MediaQueryListEvent) {
  compact.value = event.matches
  if (!event.matches) previewOpen.value = false
}
onMounted(() => mobile.addEventListener('change', resize))
onBeforeUnmount(() => mobile.removeEventListener('change', resize))
// #endif

function restoreResults() {
  const top = snapshot.value?.pageTop
  if (top !== undefined) void restorePageViewport(top)
}
onMounted(restoreResults)
onActivated(restoreResults)
watch(() => props.appearance, restoreResults)

function restoreLatest() {
  if (!latest.value) return
  snapshot.value = latest.value
  draft.value = { ...latest.value.page.query }
  error.value = ''
  filters.value = false
}

async function search(more = false) {
  const previous = snapshot.value
  if (pending.value || (more && previous?.page.next_offset == null)) return
  const query = more && previous ? previous.page.query : { ...draft.value }
  error.value = ''
  if (!more) {
    const days = (Date.parse(query.end) - Date.parse(query.start)) / 86400000 + 1
    if (!options.value || !supportedCalendarDate(query.start) || !supportedCalendarDate(query.end)
      || days < 1 || days > options.value.max_days) {
      error.value = '请选择正序且最多 ' + (options.value?.max_days ?? 366) + ' 天的查询区间。'
      return
    }
  }
  pending.value = true
  try {
    const data = await fetchAuspicious(query, more ? previous?.page.next_offset ?? 0 : 0)
    if (more && previous && data.source.rule_version !== previous.page.source.rule_version) {
      error.value = '历法规则版本已更新，请重新查询区间后再加载。'
      return
    }
    const search = more && previous
      ? { ...previous, page: { ...data, items: [...previous.page.items, ...data.items] } }
      : { id: makeId(), anchor, timezone, page: data }
    snapshot.value = search
    saveAuspiciousSearch(search)
    filters.value = false
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}

function selectCandidate(day: string) {
  if (!snapshot.value || pending.value) return
  snapshot.value = { ...snapshot.value, selected: day, pageTop: props.readScroll?.() }
  saveAuspiciousSearch(snapshot.value)
  previewOpen.value = compact.value
}

function rememberCandidate() {
  if (snapshot.value && !previewOpen.value) {
    snapshot.value = { ...snapshot.value, pageTop: props.readScroll?.() ?? snapshot.value.pageTop }
    saveAuspiciousSearch(snapshot.value)
  }
  previewOpen.value = false
}
</script>

<template>
  <view class="auspicious-layout">
    <view class="panel stack auspicious-filters" :class="{ collapsed: !filters }">
      <view class="row"><text class="panel-head">想查什么事？</text><button class="btn small-button" :aria-expanded="filters" @tap="filters = !filters">{{ filters ? '收起条件' : '调整条件' }}</button></view>
      <text v-if="!live" class="muted">连接服务后可以按传统宜忌查询日期。</text>
      <view v-else-if="setupError" class="stack"><text class="notice error">{{ setupError }}</text><button class="btn" @tap="loadOptions">重试读取条件</button></view>
      <view v-else-if="options" class="stack filter-body">
        <SelectField v-model="draft.activity" label="事项" :options="options.activities.map(value => ({ value, label: value }))" />
        <DateField v-model="draft.start" label="起始日期" start="1901-01-01" end="2099-12-31" />
        <DateField v-model="draft.end" label="截止日期" start="1901-01-01" end="2099-12-31" />
        <view class="switch-row"><text>仅查看周末</text><AppSwitch label="仅查看周末" :checked="draft.weekends_only" @change="draft.weekends_only = $event" /></view>
        <text class="muted small">每次可查询 {{ options.max_days }} 天，含首尾日期。周末按公历周六、周日筛选。</text>
        <button class="btn primary" :disabled="pending" @tap="search()">查找候选日</button>
      </view>
      <text v-else class="muted" role="status">正在读取查询配置…</text>
    </view>
    <view class="panel stack">
      <text class="panel-head">查询结果</text>
      <text v-if="pending" role="status" class="muted">正在筛选传统日期…</text>
      <text v-if="error" class="notice error" role="alert">{{ error }}</text>
      <template v-if="result">
        <view class="stack result-copy">
          <text>{{ result.activity }} · {{ result.total }} 个日期{{ result.activity_key !== result.activity ? ' · 对照宜忌「' + result.activity_key + '」' : '' }}</text>
          <text class="muted small">{{ displayDate(result.query.start) }} 至 {{ displayDate(result.query.end) }}{{ result.query.weekends_only ? ' · 仅周末' : '' }}</text>
          <text class="muted small">传统宜忌按 {{ timeZoneLabel(result.source.timezone) }}的公历日期查取</text>
          <text v-if="edited" class="muted small">条件已修改，提交后更新结果。</text>
        </view>
        <view v-if="result.status === 'empty'" class="notice stack">
          <text>没有符合全部条件的日期。</text>
          <button class="link" @tap="filters = true">调整事项或日期范围</button>
        </view>
        <view v-for="item in result.items" :key="item.date" class="candidate">
          <button class="row-link candidate-button" :class="{ 'selected-candidate': item.date === selectedDay }"
            :aria-pressed="item.date === selectedDay" :disabled="pending" role="button" tabindex="0"
            @tap="selectCandidate(item.date)" @keydown.enter.prevent="selectCandidate(item.date)" @keydown.space.prevent="selectCandidate(item.date)">
            <view class="stack result-copy">
              <text>{{ displayDate(item.date) }} · {{ item.lunar }} · {{ item.day_pillar }}日</text>
              <text class="muted small">{{ item.matched.join(' · ') }} · 冲{{ item.clash }} · 煞{{ item.sha }}</text>
            </view>
          </button>
          <AlmanacPanel v-if="item.date === selectedDay && !compact" class="candidate-preview" :date="item.date"
            :timezone="timezone" :rule="result.source.rule_version" :details-to="selectedLink" summary preview
            @leaving="rememberCandidate" />
        </view>
        <view class="actions">
          <button v-if="result.next_offset !== null" class="btn" :disabled="pending" @tap="search(true)">加载下一页</button>
          <button class="btn" aria-haspopup="dialog" @tap="exclusionOpen = true">查看排除依据</button>
          <NavLink class="btn" :to="destination('today', 'perpetual', { date: selectedDay || result.query.start, timezone })">查看万年历</NavLink>
        </view>
        <DetailDialog v-if="previewOpen && selectedItem" :title="displayDate(selectedItem.date)" category="候选日期" return-label="返回候选" @close="previewOpen = false">
          <view class="stack">
            <text>{{ selectedItem.matched.join(' · ') }}</text>
            <AlmanacPanel :date="selectedItem.date" :timezone="timezone" :rule="result.source.rule_version" :details-to="selectedLink" summary preview
            @leaving="rememberCandidate" />
          </view>
        </DetailDialog>
        <DetailDialog v-if="exclusionOpen" title="排除依据" category="择吉查询" return-label="返回结果" @close="exclusionOpen = false">
          <view class="stack">
            <text>{{ readingSource(result.source.basis) }}</text>
            <view v-for="group in exclusionGroups" :key="group.reason" class="stack exclusion-group">
              <text class="gold">{{ group.label }} · {{ result.excluded[group.reason] }} 天</text>
              <template v-if="group.entries.length">
                <text>{{ group.entries[0].evidence }}</text>
                <text class="muted small">{{ group.entries.map(row => displayDate(row.date)).join('、') }}</text>
              </template>
            </view>
          </view>
        </DetailDialog>
      </template>
      <template v-else-if="!pending">
        <text class="muted">提交查询后会显示命中的日期与排除原因。</text>
        <button v-if="latest" class="btn" @tap="restoreLatest">继续上次查询</button>
      </template>
    </view>
  </view>
</template>
<style scoped>
.auspicious-layout { display: grid; grid-template-columns: minmax(240px, .75fr) minmax(0, 1.55fr); gap: 15px; align-items: start; }
.small-button { display: none; }
.result-copy { gap: 4px; }
.candidate { min-width: 0; }
.candidate-button { display: block; width: 100%; text-align: left; }
.candidate-button::after { border: 0; }
.selected-candidate { border-color: var(--gold); }
.candidate-preview { margin-top: 8px; }
.exclusion-group { gap: 5px; overflow-wrap: anywhere; }
@media (max-width: 767px) {
  .auspicious-layout { grid-template-columns: minmax(0, 1fr); }
  .small-button { display: inline-flex; }
  .auspicious-filters.collapsed .filter-body { display: none; }
}
</style>
