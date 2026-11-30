<script setup lang="ts">
import { onMounted, ref } from 'vue'
import AppSwitch from '../../components/AppSwitch.vue'
import DateField from '../../components/DateField.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { api, apiMessage, live } from '../../shared/api'
import { destination } from '../../shared/navigation'
import { dateKey, displayDate, offsetDate } from '../../shared/storage'
import { fetchAuspicious, type AuspiciousOptions, type AuspiciousPage, type AuspiciousQuery } from './almanac'

const props = defineProps<{ initialDay?: string }>()
const start = ref(props.initialDay || dateKey())
const end = ref(offsetDate(start.value, 28))
const purpose = ref('出行')
const onlyWeekend = ref(false)
const result = ref<AuspiciousPage>()
const filters = ref(true)
const options = ref<AuspiciousOptions>()
const setupError = ref('')
const error = ref('')
const pending = ref(false)
let active: AuspiciousQuery | undefined

async function loadOptions() {
  if (!live) return
  setupError.value = ''
  try { options.value = await api<AuspiciousOptions>('/calendar/auspicious/options') }
  catch (cause) { setupError.value = apiMessage(cause) }
}
onMounted(loadOptions)

async function search(more = false) {
  if (pending.value) return
  if (!more) {
    active = { start: start.value, end: end.value, activity: purpose.value, weekends_only: onlyWeekend.value }
    result.value = undefined
  }
  if (!active) return
  pending.value = true
  error.value = ''
  try {
    const data = await fetchAuspicious(active, more ? result.value?.next_offset ?? 0 : 0)
    result.value = more ? { ...data, items: [...(result.value?.items || []), ...data.items] } : data
    filters.value = false
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <view class="auspicious-layout">
    <view class="panel stack auspicious-filters" :class="{ collapsed: !filters }">
      <view class="row"><text class="panel-head">查询条件</text><button class="btn small-button" @tap="filters = !filters">{{ filters ? '收起条件' : '调整条件' }}</button></view>
      <text v-if="!live" class="muted">连接服务后可以按传统宜忌查询日期。</text>
      <view v-else-if="setupError" class="stack"><text class="notice error">{{ setupError }}</text><button class="btn" @tap="loadOptions">重试读取条件</button></view>
      <view v-else-if="options" class="stack filter-body">
        <SelectField v-model="purpose" label="传统事项" :options="options.activities.map(value => ({ value, label: value }))" />
        <DateField v-model="start" label="起始日期" start="1901-01-01" />
        <DateField v-model="end" label="截止日期" start="1901-01-01" />
        <view class="switch-row"><text>仅查看周末</text><AppSwitch label="仅查看周末" :checked="onlyWeekend" @change="onlyWeekend = $event" /></view>
        <text class="muted small">每次可查询 {{ options.max_days }} 天，含首尾日期。</text>
        <button class="btn primary" :disabled="pending" @tap="search()">查询日期</button>
      </view>
      <text v-else class="muted">正在读取查询配置…</text>
    </view>
    <view class="panel stack">
      <text class="panel-head">查询结果</text>
      <text v-if="pending" role="status" class="muted">正在筛选传统日期…</text>
      <text v-if="error" class="notice error">{{ error }}</text>
      <template v-if="result">
        <text>{{ result.activity }} · {{ result.total }} 个日期{{ result.activity_key !== result.activity ? ' · 对照宜忌「' + result.activity_key + '」' : '' }}</text>
        <text class="muted small">排除 {{ result.excluded.weekday }} 个非周末、{{ result.excluded.taboo }} 个列于忌、{{ result.excluded.not_listed }} 个未列于宜的日期。</text>
        <text class="muted small">传统日期参考 · {{ result.source.name }} {{ result.source.version }}</text>
        <NavLink v-for="item in result.items" :key="item.date" class="row-link"
          :to="destination('today', 'almanac', { date: item.date })">
          <view class="stack result-copy">
            <text>{{ displayDate(item.date) }} · {{ item.lunar }} · {{ item.day_pillar }}日</text>
            <text class="muted small">{{ item.matched.join(' · ') }} · 冲{{ item.clash }} · 煞{{ item.sha }}</text>
          </view>
        </NavLink>
        <view class="actions">
          <button v-if="result.next_offset !== null" class="btn" :disabled="pending" @tap="search(true)">加载下一页</button>
          <NavLink class="btn" :to="destination('today', 'calendar', { date: active?.start })">查看日历</NavLink>
        </view>
        <text v-if="!result.total" class="muted">没有符合全部条件的日期，可调整事项、区间或周末限制。</text>
      </template>
      <text v-else-if="!pending && !error" class="muted">提交查询后会显示命中的日期与排除原因。</text>
    </view>
  </view>
</template>
<style scoped>
.auspicious-layout { display: grid; grid-template-columns: minmax(240px, .75fr) minmax(0, 1.55fr); gap: 15px; align-items: start; }
.small-button { display: none; }
.result-copy { gap: 4px; }
@media (max-width: 767px) {
  .auspicious-layout { grid-template-columns: minmax(0, 1fr); }
  .small-button { display: inline-flex; }
  .auspicious-filters.collapsed .filter-body { display: none; }
}
</style>
