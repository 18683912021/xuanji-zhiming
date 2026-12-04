<script setup lang="ts">
import { readingSource } from '../../shared/readingText'
import { BEIJING_TIME_ZONE, timeZoneLabel } from '../../shared/beijingTime'
import { seasonArtwork } from '../../shared/artwork'
import { computed, ref, shallowRef, watch } from 'vue'
import NavLink from '../../components/NavLink.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import SelectField from '../../components/SelectField.vue'
import { calendarSelection, dateInZone, fetchCalendarTerms, validZone, type AstronomicalEvent } from '../../features/calendar/astronomy'
import { groups } from '../../features/calendar/terms'
import { todayClock } from '../../features/calendar/todayClock'
import { displayDate } from '../../shared/storage'
import { apiMessage, live } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'

const props = defineProps<{ query: Query }>()
const calendar = calendarSelection.state.value
const requestedZone = props.query.timezone || (calendar.date && calendar.timezone) || todayClock.value.timezone
const timezone = validZone(requestedZone) ? requestedZone : BEIJING_TIME_ZONE
const requestedYear = props.query.year || props.query.date?.slice(0, 4)
const year = ref(requestedYear && /^\d{4}$/.test(requestedYear) && requestedYear >= '1901' && requestedYear <= '2099'
  ? requestedYear : dateInZone(timezone).slice(0, 4))
const years = Array.from({ length: 199 }, (_, index) => ({ value: String(2099 - index), label: String(2099 - index) + ' 年' }))
const events = shallowRef<AstronomicalEvent[]>([])
const index = computed(() => new Map(events.value.map(event => [event.name, event])))
const catalog = groups.flatMap(group => [...group.terms])
const nearest = computed(() => {
  // For a browsed year, compare the term dates with the same month and day.
  const day = year.value + dateInZone(timezone).slice(4)
  const pivot = Date.parse(day)
  return events.value.reduce<AstronomicalEvent | undefined>((closest, event) =>
    !closest || Math.abs(Date.parse(event.date) - pivot) < Math.abs(Date.parse(closest.date) - pivot) ? event : closest, undefined)
})
const selected = ref(props.query.term || '')
const inspecting = ref(false)
const season = ref(groups.find(group => group.terms.some(([name]) => name === selected.value))?.season || '全部')
const current = computed(() => catalog.find(([name]) => name === selected.value))
const featured = computed(() => current.value ? index.value.get(current.value[0]) : nearest.value)
const observation = computed(() => current.value?.[1] || catalog.find(([name]) => name === featured.value?.name)?.[1])
const featuredTitle = computed(() => current.value?.[0] || featured.value?.name)
const matching = computed(() => groups.filter(group => season.value === '全部' || group.season === season.value))
const pending = ref(false)
const error = ref('')
const retry = ref(0)

watch([year, retry], ([value], _old, onCleanup) => {
  events.value = []
  error.value = ''
  if (!live) return
  let active = true
  pending.value = true
  onCleanup(() => { active = false })
  void fetchCalendarTerms(value, timezone)
    .then(data => { if (active) events.value = data.events })
    .catch(cause => { if (active) error.value = apiMessage(cause) })
    .finally(() => { if (active) pending.value = false })
}, { immediate: true })

function toEvent(event: AstronomicalEvent) {
  return destination('today', 'star', { date: event.date, timezone, event: event.id, from: 'terms', term: event.name, year: year.value })
}

const featuredSeason = computed(() => season.value !== '全部' ? season.value
  : groups.find(group => group.terms.some(([name]) => name === featuredTitle.value))?.season || '')

function inspect(name: string) {
  selected.value = name
  inspecting.value = true
}
</script>

<template>
  <view class="stack terms-atlas">
    <view class="panel stack">
      <view v-if="featuredTitle" class="notice stack term-feature">
        <image v-if="featuredSeason" class="season-art" :src="seasonArtwork(featuredSeason)" mode="aspectFill" aria-hidden="true" />
        <text v-if="!current" class="muted small">最近的节气</text>
        <view class="term-feature-line">
          <text class="panel-head">{{ featuredTitle }}</text>
          <text v-if="featured" class="gold">{{ displayDate(featured.date) }} · {{ featured.local.slice(11, 16) }}</text>
        </view>
        <text>{{ observation }}</text>
        <NavLink v-if="featured" class="link" :to="toEvent(featured)">看当天</NavLink>
      </view>
      <text v-if="pending" class="muted" role="status">正在读取节气时刻…</text>
      <view v-if="error" class="actions"><text class="error">{{ error }}</text><button class="btn" @tap="retry++">重试节气时刻</button></view>
      <text v-if="!live" class="muted small">本机可浏览节气内容。具体时刻需连接历法服务。</text>
      <SelectField v-model="year" label="节气年份" :options="years" />
      <text class="muted small">时刻按 {{ timeZoneLabel(timezone) }} 显示。</text>
      <view class="chips" aria-label="按季节筛选">
        <button v-for="name in ['全部', '春', '夏', '秋', '冬'] as const" :key="name" class="chip"
          :class="{ selected: season === name }" :aria-pressed="season === name" @tap="season = name">{{ name }}</button>
      </view>
    </view>
    <view v-for="group in matching" :key="group.season" class="panel stack">
      <text class="panel-head">{{ group.season }}</text>
      <view class="term-grid">
        <button v-for="[name] in group.terms" :key="name" class="btn term-tile" :class="{ selected: selected === name }"
          role="button" tabindex="0" aria-haspopup="dialog" :aria-pressed="selected === name" @tap="inspect(name)"
          @keydown.enter.prevent="inspect(name)" @keydown.space.prevent="inspect(name)">
          <text>{{ name }}</text><text v-if="index.get(name)" class="muted small">{{ index.get(name)!.local.slice(5, 10) }}</text>
        </button>
      </view>
    </view>
    <DetailDialog v-if="inspecting && current" :title="current[0]" category="二十四节气"
      return-label="返回节气图鉴" @close="inspecting = false">
      <view class="stack">
        <text>{{ current[1] }}</text>
        <template v-if="index.get(current[0])">
          <text class="gold">{{ index.get(current[0])!.local.slice(0, 16).replace('T', ' ') }} · {{ timeZoneLabel(timezone) }}</text>
          <text class="muted small">{{ readingSource(index.get(current[0])!.source.name) }}</text>
          <NavLink class="btn" :to="toEvent(index.get(current[0])!)"
            @tap="inspecting = false" @click="inspecting = false">看当天</NavLink>
        </template>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.term-feature { gap: 6px; }
.term-feature-line { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 12px; }
.term-feature .link { justify-self: start; }
.term-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
.term-tile { align-items: baseline; gap: 4px 8px; flex-wrap: wrap; }
.term-tile.selected { border-color: var(--gold); color: #f7dc94; }
</style>

<style scoped>
.term-feature { position:relative; overflow:hidden; isolation:isolate; background:#251b30; }
.season-art { position:absolute; right:0; inset-block:0; width:52%; height:100%; z-index:-2; opacity:.8; }
.term-feature::after { content:''; position:absolute; inset:0; z-index:-1; background:linear-gradient(90deg,#241a2ff2 32%,#241a2fb0 72%,#241a2f35); }
</style>
