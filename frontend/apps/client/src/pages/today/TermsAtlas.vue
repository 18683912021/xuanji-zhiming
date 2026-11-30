<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import NavLink from '../../components/NavLink.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import SelectField from '../../components/SelectField.vue'
import { calendarSelection, dateInZone, fetchCalendarTerms, validZone, type AstronomicalEvent } from '../../features/calendar/astronomy'
import { groups } from '../../features/calendar/terms'
import { apiMessage, live } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'

const props = defineProps<{ query: Query }>()
const requestedZone = props.query.timezone || calendarSelection.state.value.timezone
const timezone = validZone(requestedZone) ? requestedZone : 'Asia/Shanghai'
const requestedYear = props.query.date?.slice(0, 4)
const year = ref(requestedYear && /^\d{4}$/.test(requestedYear) && requestedYear >= '1901' && requestedYear <= '2099'
  ? requestedYear : dateInZone(timezone).slice(0, 4))
const years = Array.from({ length: 199 }, (_, index) => ({ value: String(2099 - index), label: String(2099 - index) + ' 年' }))
const events = shallowRef<AstronomicalEvent[]>([])
const index = computed(() => new Map(events.value.map(event => [event.name, event])))
const selected = ref(props.query.term || '')
const inspecting = ref(false)
const season = ref(groups.find(group => group.terms.some(([name]) => name === selected.value))?.season || '全部')
const current = computed(() => groups.flatMap(group => [...group.terms]).find(([name]) => name === selected.value))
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
  return destination('today', 'star', { date: event.date, timezone, event: event.id })
}

function inspect(name: string) {
  selected.value = name
  inspecting.value = true
}
</script>

<template>
  <view class="stack terms-atlas">
    <view class="panel stack">
      <SelectField v-model="year" label="节气年份" :options="years" />
      <text class="muted small">时刻按 {{ timezone }} 显示。</text>
      <text v-if="pending" class="muted" role="status">正在读取节气时刻…</text>
      <view v-if="error" class="actions"><text class="error">{{ error }}</text><button class="btn" @tap="retry++">重试节气时刻</button></view>
      <text v-if="!live" class="muted small">本机可浏览节气内容。具体时刻需连接历法服务。</text>
      <view v-if="current" class="notice stack">
        <text class="panel-head">{{ current[0] }}</text>
        <text>{{ current[1] }}</text>
        <template v-if="index.get(current[0])">
          <text class="gold">{{ index.get(current[0])!.local.slice(0, 16).replace('T', ' ') }}</text>
          <NavLink class="link" :to="toEvent(index.get(current[0])!)">查看节气发生当天</NavLink>
        </template>
      </view>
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
          <text class="gold">{{ index.get(current[0])!.local.slice(0, 16).replace('T', ' ') }} · {{ timezone }}</text>
          <NavLink class="btn" :to="toEvent(index.get(current[0])!)">查看节气发生当天</NavLink>
        </template>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.term-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
.term-tile { align-items: baseline; gap: 4px 8px; flex-wrap: wrap; }
.term-tile.selected { border-color: var(--gold); color: #f7dc94; }
</style>
