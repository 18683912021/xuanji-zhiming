<script setup lang="ts">
import { readingSource, readableFacts } from '../../shared/readingText'
import { timeZoneLabel } from '../../shared/beijingTime'
import { ref } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import type { Reading, ReadingSnapshot } from './records'

defineProps<{ reading: Reading }>()
const open = ref(false)
const labels = { calculation: '可复核计算', traditional: '传统规则', editorial: '编辑内容', random: '随机取样', user: '本人录入' }
const precision: Record<string, string> = { day: '自然日', minute: '分钟', second: '秒', approximate: '大致时辰', unknown: '时辰不详', unspecified: '未记录精度' }
const houses: Record<string, string> = { placidus: '普拉西德制', equal: '等宫制', whole_sign: '整宫制' }
function birthLabel(birth: NonNullable<ReadingSnapshot['configuration']['birth']>) {
  return (birth.calendar === 'lunar' ? '农历' : '公历') + ' ' + birth.year + '年'
    + (birth.leap_month ? '闰' : '') + birth.month + '月' + birth.day + '日'
    + (birth.birth_time ? ' · ' + birth.birth_time : ' · 时辰不详')
}
</script>

<template>
  <view>
    <button class="btn" aria-haspopup="dialog" @tap="open = true">查看输入与结果依据</button>
    <DetailDialog v-if="open" title="输入与结果依据" category="本次记录" return-label="返回结果" @close="open = false">
      <view class="stack">
        <text class="muted small">这里列出当时填写的资料，以及它们对应的结果。</text>
        <template v-if="reading.snapshot">
          <text>输入来源 · {{ reading.snapshot.input_source }}</text>
          <view v-if="reading.snapshot.configuration" class="stack">
            <text v-if="reading.snapshot.configuration.date">日期 · {{ reading.snapshot.configuration.date }}</text>
            <text v-if="reading.snapshot.configuration.timezone">时区 · {{ timeZoneLabel(reading.snapshot.configuration.timezone) }}</text>
            <text v-if="reading.snapshot.configuration.time_precision">时间精度 · {{ precision[reading.snapshot.configuration.time_precision] || '按原档案记录' }}</text>
            <text v-if="reading.snapshot.configuration.spread">牌阵 · {{ reading.snapshot.configuration.spread }}</text>
            <text v-if="reading.snapshot.configuration.birth">{{ birthLabel(reading.snapshot.configuration.birth) }}</text>
            <text v-if="reading.snapshot.configuration.method">起卦方式 · {{ reading.snapshot.configuration.method === 'coins' ? '三钱模拟' : '手动录爻' }}</text>
            <text v-if="reading.snapshot.configuration.house_system">
              {{ houses[reading.snapshot.configuration.house_system] }} · {{ reading.snapshot.configuration.zodiac === 'sidereal' ? '恒星黄道' : '回归黄道' }} · 容许度 {{ reading.snapshot.configuration.orb }}°
            </text>
            <view v-for="(chart, index) in reading.snapshot.configuration.members || (reading.snapshot.configuration.chart ? [reading.snapshot.configuration.chart] : [])"
              :key="index" class="stack">
              <text class="gold">{{ chart.name || '本次排盘' }}</text>
              <text v-if="chart.birth_snapshot">{{ birthLabel(chart.birth_snapshot) }}</text>
              <text>{{ timeZoneLabel(chart.timezone) }} · {{ precision[chart.time_precision || 'unknown'] || '按原档案记录' }}<text v-if="chart.solar_term_basis"> · 节气按{{ timeZoneLabel(chart.solar_term_basis) }}计算</text></text>
              <text v-if="chart.day_boundary || chart.clock_basis">{{ chart.day_boundary === 'local_23' ? '子初换日' : chart.hour_stem_basis === 'split_zi' ? '早晚子时' : '子正换日' }} · {{ chart.clock_basis === 'apparent_solar' ? '真太阳时（近似）' : '当地钟表时间' }}</text>
            </view>
          </view>
          <view v-for="(source, index) in reading.snapshot.sources" :key="index" class="stack">
            <text class="gold">{{ labels[source.kind] }} · {{ readingSource(source.name) }}</text>
            <text>{{ source.scope }}</text>
          </view>
          <view v-for="fact in readableFacts(reading.snapshot.evidence)" :key="fact.path" class="row">
            <text>{{ fact.label }}</text><text class="gold">{{ fact.value }}</text>
          </view>
        </template>
        <text v-else>{{ reading.online ? '这条旧记录保留了当时的结果，详细出处未记录。' : '这次结果保存在本机，详细出处未记录。' }}</text>
      </view>
    </DetailDialog>
  </view>
</template>
