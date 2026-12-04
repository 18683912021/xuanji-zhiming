<script setup lang="ts">
import { readingSource } from '../../shared/readingText'
import { timeZoneLabel } from '../../shared/beijingTime'
import CopyButton from '../../components/CopyButton.vue'
import { computed, ref, watch } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import { apiMessage, live } from '../../shared/api'
import { silkTexture } from '../../shared/artwork'
import { destination, type Destination } from '../../shared/navigation'
import { displayDate } from '../../shared/storage'
import { fetchAlmanac, type AlmanacDay } from './almanac'
import { calendarDay } from './calendar'

const props = defineProps<{
  date: string; timezone: string; summary?: boolean; preview?: boolean; rule?: string; detailsTo?: Destination
}>()
const emit = defineEmits<{ leaving: [] }>()
const almanac = ref<AlmanacDay>()
const local = computed(() => calendarDay(props.date))
const duty = computed(() => almanac.value?.duty || local.value.duty)
const error = ref('')
const pending = ref(false)
const drawer = ref<'hours' | 'directions' | 'source'>()
const hours = ref<AlmanacDay['hours']>()
const hoursError = ref('')
const hoursPending = ref(false)
let request = 0

async function load() {
  if (!live) return
  const current = ++request
  almanac.value = undefined
  error.value = ''
  hours.value = undefined
  hoursPending.value = false
  drawer.value = undefined
  pending.value = true
  try {
    const data = await fetchAlmanac(props.date, false)
    if (request === current) almanac.value = data
  } catch (cause) {
    if (request === current) error.value = apiMessage(cause)
  } finally {
    if (request === current) pending.value = false
  }
}
watch(() => props.date, load, { immediate: true })

async function openHours() {
  drawer.value = 'hours'
  if (hours.value || hoursPending.value) return
  const current = request
  hoursPending.value = true
  hoursError.value = ''
  try {
    const data = await fetchAlmanac(props.date)
    if (request !== current) return
    if (data.source.rule_version !== almanac.value?.source.rule_version) {
      hoursError.value = '规则版本已更新，请重新读取当天黄历。'
      return
    }
    hours.value = data.hours
  } catch (cause) {
    if (request === current) hoursError.value = apiMessage(cause)
  } finally {
    if (request === current) hoursPending.value = false
  }
}

function formatEntries(items: string[]) {
  return items.slice(0, 3).join('、') || '无条目'
}

</script>

<template>
  <view class="stack almanac" :style="{ '--almanac-silk': 'url(' + silkTexture + ')' }">
    <text class="panel-head">{{ summary ? '当日宜忌' : '传统黄历' }}</text>
    <view class="almanac-date">
      <text>{{ displayDate(date) }} · {{ local.weekday }}</text>
      <text class="gold">农历 {{ almanac?.lunar || local.lunar }}</text>
    </view>
    <text v-if="pending" class="muted small" role="status">正在读取传统条目…</text>
    <view v-else-if="error" class="stack">
      <text class="notice error">{{ error }}</text>
      <button class="btn" @tap="load">重试读取黄历</button>
    </view>
    <text v-else-if="!live" class="muted">连接服务后可查看传统宜忌。</text>
    <template v-else-if="almanac">
      <view class="almanac-row"><text class="entry-label">宜</text><text>{{ formatEntries(almanac.yi) }}</text></view>
      <view class="almanac-row"><text class="entry-label">忌</text><text>{{ formatEntries(almanac.ji) }}</text></view>
      <text v-if="!summary || preview" class="muted small">传统宜忌按{{ timeZoneLabel(almanac.source.timezone) }}的公历日期查取</text>
      <text v-if="rule && rule !== almanac.source.rule_version" class="notice">黄历的计算方法已更新，本页展示按现行方法查到的结果。</text>
      <view v-if="!summary" class="actions">
        <button class="btn" aria-haspopup="dialog" role="button" tabindex="0" @tap="drawer = 'source'"
          @keydown.enter.prevent="drawer = 'source'" @keydown.space.prevent="drawer = 'source'">查看传统规则</button>
        <button class="link" aria-haspopup="dialog" @tap="openHours">查看传统时辰</button>
        <button class="link" aria-haspopup="dialog" @tap="drawer = 'directions'">查看方位</button>
      </view>
      <DetailDialog v-if="drawer === 'hours'" title="传统时辰" category="老黄历" return-label="返回黄历" @close="drawer = undefined">
        <view class="stack">
          <text class="muted small">{{ displayDate(date) }} · {{ timeZoneLabel(almanac.source.timezone) }} 自然日</text>
          <text v-if="hoursPending" role="status">正在读取时辰…</text>
          <view v-else-if="hoursError" class="stack">
            <text class="notice error">{{ hoursError }}</text>
            <button class="btn" @tap="openHours">重试读取时辰</button>
          </view>
          <view v-for="slot in hours" :key="slot.start" class="hour-row stack">
            <text class="gold">{{ slot.start }}–{{ slot.end }} · {{ slot.pillar }}时</text>
            <text>宜 {{ slot.yi.join('、') || '无条目' }}</text>
            <text>忌 {{ slot.ji.join('、') || '无条目' }}</text>
            <text class="muted small">冲{{ slot.clash }} · 煞{{ slot.sha }}</text>
          </view>
        </view>
      </DetailDialog>
      <DetailDialog v-else-if="drawer === 'directions'" title="传统方位" category="老黄历" return-label="返回黄历" @close="drawer = undefined">
        <view class="stack">
          <view v-for="item in almanac.directions" :key="item.name" class="almanac-row">
            <text class="entry-label">{{ item.name }}</text><text>{{ item.value }}</text>
          </view>
        </view>
      </DetailDialog>
      <DetailDialog v-else-if="drawer === 'source'" title="传统规则与来源" category="老黄历" return-label="返回黄历" @close="drawer = undefined">
        <view class="stack">
          <text class="gold">{{ almanac.year_pillar }}年 · {{ almanac.month_pillar }}月 · {{ almanac.day_pillar }}日</text>
          <view class="almanac-row"><text class="entry-label">值神</text><text>{{ duty.name }} · {{ duty.type }} · {{ duty.fortune }}{{ almanac.duty ? '' : '（本机历表）' }}</text></view>
          <view class="almanac-row"><text class="entry-label">冲煞</text><text>冲{{ almanac.clash }} · 煞{{ almanac.sha }}</text></view>
          <view class="almanac-row"><text class="entry-label">宜</text><text>{{ almanac.yi.join('、') || '无条目' }}</text></view>
          <view class="almanac-row"><text class="entry-label">忌</text><text>{{ almanac.ji.join('、') || '无条目' }}</text></view>
          <text class="muted small">值神是传统历书对当天的分类。冲煞条目列所冲生肖与煞方。</text>
          <text class="gold">宜忌的出处</text>
          <text>{{ readingSource(almanac.source.basis) }}</text>
          <text>宜忌、冲煞和方位是传统历书条目。时辰取当天 00:00 至 23:59 的分段。</text>
          <!-- #ifdef H5 -->
          <a class="link" :href="almanac.source.url" target="_blank" rel="noopener noreferrer">查看历法库</a>
          <!-- #endif -->
          <!-- #ifdef MP-WEIXIN -->
          <CopyButton :value="almanac.source.url" label="复制历法库链接" />
          <!-- #endif -->
        </view>
      </DetailDialog>
    </template>
    <view class="actions">
      <NavLink v-if="summary" class="btn" :to="detailsTo || destination('today', 'almanac', { date, timezone, from: 'perpetual' })"
        @tap="emit('leaving')" @click="emit('leaving')">查看当日黄历</NavLink>
      <NavLink v-else class="btn" :to="destination('today', 'auspicious', { date, timezone })">按事项查询择吉</NavLink>
    </view>
  </view>
</template>
<style scoped>
.almanac {
  gap: 9px; padding: 14px; border: 1px solid #664e6b; border-radius: 12px; background-color: #2b2035;
  background-image: linear-gradient(#23172de8, #35223beb), var(--almanac-silk);
  background-size: cover, 360px auto;
}
.almanac-date { display: flex; flex-wrap: wrap; gap: 5px 12px; align-items: baseline; }
.almanac-row { display: grid; grid-template-columns: 3.45rem minmax(0, 1fr); gap: 9px; line-height: 1.55; }
.entry-label { color: var(--gold); font-weight: 600; }
.hour-row { gap: 4px; padding: 8px 0; border-bottom: 1px solid #b28d5147; font-size: 14px; }
</style>
