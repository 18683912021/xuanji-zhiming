<script setup lang="ts">
import { ref, watch } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import { apiMessage, live } from '../../shared/api'
import { destination } from '../../shared/navigation'
import { fetchAlmanac, type AlmanacDay } from './almanac'

const props = defineProps<{ date: string }>()
const almanac = ref<AlmanacDay>()
const error = ref('')
const pending = ref(false)
const showHours = ref(false)
const sourceOpen = ref(false)
let request = 0
async function load() {
  if (!live) return
  const current = ++request
  almanac.value = undefined
  error.value = ''
  pending.value = true
  showHours.value = false
  try {
    const data = await fetchAlmanac(props.date)
    if (request === current) almanac.value = data
  } catch (cause) {
    if (request === current) error.value = apiMessage(cause)
  } finally {
    if (request === current) pending.value = false
  }
}
watch(() => props.date, load, { immediate: true })

function copySource() {
  if (almanac.value) uni.setClipboardData({ data: almanac.value.source.url })
}
</script>

<template>
  <view class="stack almanac">
    <text class="panel-head">传统黄历</text>
    <text v-if="pending" class="muted" role="status">正在读取传统条目…</text>
    <view v-else-if="error" class="stack">
      <text class="notice error">{{ error }}</text>
      <button class="btn" @tap="load">重试读取黄历</button>
    </view>
    <text v-else-if="!live" class="muted">连接服务后可查询带版本的宜忌、冲煞和时辰。</text>
    <template v-else-if="almanac">
      <text class="gold">{{ almanac.year_pillar }}年 · {{ almanac.month_pillar }}月 · {{ almanac.day_pillar }}日</text>
      <view class="almanac-row"><text class="gold">宜</text><text>{{ almanac.yi.join('、') }}</text></view>
      <view class="almanac-row"><text class="gold">忌</text><text>{{ almanac.ji.join('、') }}</text></view>
      <view class="almanac-row"><text class="gold">冲煞</text><text>冲{{ almanac.clash }} · 煞{{ almanac.sha }}</text></view>
      <view class="almanac-row"><text class="gold">方位</text><text>{{ almanac.directions.map(item => item.name + item.value).join(' · ') }}</text></view>
      <view class="actions">
        <button class="btn" :aria-expanded="showHours" @tap="showHours = !showHours">{{ showHours ? '收起时辰' : '查看传统时辰' }}</button>
        <button class="link" aria-haspopup="dialog" @tap="sourceOpen = true">查看传统来源</button>
      </view>
      <view v-if="showHours" class="stack">
        <view v-for="slot in almanac.hours" :key="slot.start" class="hour-row stack">
          <text class="gold">{{ slot.start }}–{{ slot.end }} · {{ slot.pillar }}时</text>
          <text>宜 {{ slot.yi.join('、') }}　忌 {{ slot.ji.join('、') }}</text>
          <text class="muted small">冲{{ slot.clash }} · 煞{{ slot.sha }}</text>
        </view>
      </view>
      <DetailDialog v-if="sourceOpen" title="传统条目的来源" category="老黄历" return-label="返回黄历" @close="sourceOpen = false">
        <view class="stack">
          <text class="gold">{{ almanac.source.name }} {{ almanac.source.version }}</text>
          <text>{{ almanac.source.basis }}</text>
          <text>宜忌、冲煞和方位是传统历书条目。时辰取当天 00:00 至 23:59 的分段。</text>
          <!-- #ifdef H5 -->
          <a class="link" :href="almanac.source.url" target="_blank" rel="noopener noreferrer">查看历法库</a>
          <!-- #endif -->
          <!-- #ifdef MP-WEIXIN -->
          <button class="link" @tap="copySource">复制历法库链接</button>
          <!-- #endif -->
        </view>
      </DetailDialog>
    </template>
    <NavLink class="btn" :to="destination('today', 'auspicious', { date })">打开择吉</NavLink>
  </view>
</template>
<style scoped>
.almanac { padding: 14px 0; border-block: 1px solid #b28d515c; }
.almanac-row { display: grid; grid-template-columns: 3.1rem minmax(0, 1fr); gap: 9px; line-height: 1.6; }
.hour-row { padding: 10px 0; border-bottom: 1px solid #b28d5147; font-size: 14px; }
</style>
