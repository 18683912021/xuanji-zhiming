<script setup lang="ts">
import { readingSource } from '../../shared/readingText'
import { timeZoneLabel } from '../../shared/beijingTime'
import DetailDialog from '../../components/DetailDialog.vue'
import { computed, ref } from 'vue'
import { pillarKeys, type PillarKey } from '../../features/charts/bazi'
import { birthTimezoneLabel } from '../../features/account/birth'
import { placePrecision } from '../../features/charts/chartBirth'
import type { Insight, StudyMember } from '../../features/charts/study'
const props = defineProps<{ insight: Insight; members: StudyMember[]; version: string; sample?: boolean }>()
defineEmits<{ close: [] }>()
const selected = ref(0)
const fact = computed(() => props.insight.evidence[selected.value])
const terms: Record<string, string> = {
  五行: '查看两人哪些已确定的天干或地支含有同一五行。这里按是否出现对照。',
  历法: '交节是太阳到达相应黄经的时刻。前后相邻的两个时刻界定本次取值。',
  旺衰: '得令看季节的支持，通根看相同五行是否藏在地支，透干看哪些力量见于天干。',
  藏干: '一个地支内可以含有一个或多个天干。第一位是本气。',
  十神: '以观察者的日干为起点，看另一个天干的五行生克与阴阳，观察者改变时称呼也会改变。',
  格局: '先从月支寻找主导线索，再看藏干有无透出、是否得到支持或受到牵制。',
  关系: '合、冲、害是两字之间的传统组合。同一对人可以同时出现几类组合。',
  运: '大运是由月柱顺排或逆排的十年阶段，起始日期取决于出生与交节时刻。',
  岁: '流年每逢立春交替，要与原局和这段时间的大运一起读。',
  调候: '调候关心生月的寒暖燥湿，与取格、扶抑分别核对。',
}
const related = computed(() => fact.value?.refs.length
  ? props.members.filter((m) => fact.value?.refs.some((r) => r.member === m.id))
  : props.members)
const precision = { unknown: '出生日期级', minute: '出生时刻精确至分钟', second: '出生时刻精确至秒' }
function active(id: string, key: PillarKey) {
  return fact.value?.refs.some((r) => r.member === id && r.pillar === key)
}
</script>
<template>
  <DetailDialog :title="insight.title" :category="sample ? '公开示例 · 盘面依据' : '盘面依据'" return-label="返回解读" @close="$emit('close')">
    <view v-if="fact" class="evidence-list">
      <text class="current-rule">{{ fact.rule }}</text><text class="statement">{{ fact.value }}</text>
      <view v-for="m in related" :key="m.id" class="e-person">
        <text>{{ m.name }} · {{ m.chart.solar_date }}</text>
        <text class="source">
          {{ birthTimezoneLabel(m.chart.timezone) }}
          <text v-if="m.chart.time_precision"> · {{ precision[m.chart.time_precision] }}</text>
        </text>
        <text class="source">
          {{ m.chart.day_boundary === 'local_23' ? '23 时换日' : m.chart.hour_stem_basis === 'split_zi' ? '零点换日 · 早晚子时' : '零点换日' }}
          <text v-if="m.chart.solar_term_basis"> · 节气基准 {{ timeZoneLabel(m.chart.solar_term_basis) }}</text>
        </text>
        <text v-if="m.chart.longitude != null" class="source">
          真太阳时（近似） · {{ m.chart.birth_city ? m.chart.birth_city + ' · ' : '' }}经度 {{ m.chart.longitude }}°
          <text v-if="m.chart.place_source"> · {{ placePrecision(m.chart.place_source) }}</text>
        </text>
        <view class="e-pillars">
          <view v-for="(key, i) in pillarKeys" :key="key" :class="['e-cell', { lit: active(m.id, key) }]">
            <text>{{ ['年柱', '月柱', '日柱', '时柱'][i] }}</text><text>{{
              m.chart.pillars[key]?.ganzhi || '待定'
            }}</text>
          </view>
        </view></view
      >
      <view v-for="p in insight.periods" :key="p.label" class="time-origin"
        ><text>{{ p.label }} · {{ p.value }}</text
        ><text>{{ p.range }} · 北京时间</text></view
      >
      <text class="definition">{{ terms[fact.rule] }}</text>
      <text class="source">{{ readingSource(fact.source) }}</text>
      <button
        v-for="(e, i) in insight.evidence"
        :key="i"
        class="e-row"
        :class="{ picked: i === selected }"
        :aria-pressed="i === selected"
        role="button" tabindex="0" @keydown.enter.prevent="selected = i" @keydown.space.prevent="selected = i"
        @tap="selected = i"
      >
        <text>{{ e.rule }}</text><text>{{ e.value }}</text>
      </button>
    </view>
  </DetailDialog>
</template>
<style scoped>
.current-rule { font-size: 12px; letter-spacing: .12em; color: #d6b66c; }
.e-row { background: transparent; color: #e8d5ac; }
.evidence-list {
  display: flex;
  flex-direction: column;
  gap: 13px;
}
.statement,
.source {
  line-height: 1.7;
}
.time-origin {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 9px 11px;
  border-left: 2px solid #ba995f;
  color: #eed4a0;
  font-size: 14px;
}
.time-origin text:last-child,
.definition {
  font-size: 13px;
  color: #ccc0d5;
  line-height: 1.6;
}
.source {
  color: #c8b89f;
  font-size: 13px;
}
.e-person {
  display: grid;
  gap: 3px;
  color: #e2d4ec;
}
.e-pillars {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 5px;
  margin-top: 6px;
}
.e-cell {
  border: 1px solid #443450;
  padding: 7px;
  text-align: center;
  border-radius: 6px;
}
.e-cell text {
  display: block;
}
.e-cell text:first-child {
  font-size: 11px;
}
.e-cell.lit,
.e-row.picked {
  color: #f6dba0;
  border-color: #b89a64;
  background: rgba(205, 166, 92, 0.1);
}
.e-row {
  display: flex;
  flex-direction: column;
  text-align: left;
  align-items: flex-start;
  border: 1px solid #504053;
  border-radius: 8px;
  padding: 10px;
  font-size: 13px;
  line-height: 1.6;
}
</style>
