<script setup lang="ts">
// #ifdef H5
import WebModalLayer from '../../components/WebModalLayer.vue'
// #endif
import { computed, ref } from 'vue'
import { pillarKeys, type PillarKey } from './bazi'
import type { Insight, StudyMember } from './study'
const props = defineProps<{ insight: Insight; members: StudyMember[] }>()
defineEmits<{ close: [] }>()
const selected = ref(0)
const fact = computed(() => props.insight.evidence[selected.value])
const terms: Record<string, string> = {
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
const related = computed(() => props.members.filter((m) => fact.value?.refs.some((r) => r.member === m.id)))
function active(id: string, key: PillarKey) {
  return fact.value?.refs.some((r) => r.member === id && r.pillar === key)
}
</script>
<template>
    <!-- #ifdef H5 -->
    <WebModalLayer :label="insight.title + '的依据'" @close="$emit('close')">
    <!-- #endif -->
  <view class="evidence-mask" @tap.self="$emit('close')" @keydown.esc.stop="$emit('close')">
    <view class="evidence-sheet" role="dialog" aria-modal="true" :aria-label="insight.title + '的依据'">
      <view class="sheet-head"
        ><view
          ><text class="sheet-kicker">盘面依据</text
          ><text class="sheet-title">{{ insight.title }}</text></view
        ><button class="close-evidence" aria-label="关闭依据" @tap="$emit('close')">关闭</button></view
      >
      <scroll-view scroll-y class="sheet-body">
        <view v-if="fact" class="evidence-list">
          <text class="current-rule">{{ fact.rule }}</text><text class="statement">{{ fact.value }}</text>
          <view v-for="m in related" :key="m.id" class="e-person"
            ><text>{{ m.name }}</text
            ><view class="e-pillars">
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
          <text class="definition">{{ terms[fact.rule] }}</text><text class="source">{{ fact.source }}</text>
          <button
            v-for="(e, i) in insight.evidence"
            :key="i"
            class="e-row"
            :class="{ picked: i === selected }"
            :aria-pressed="i === selected"
            @tap="selected = i"
          >
            <text>{{ e.rule }}</text><text>{{ e.value }}</text>
          </button>
        </view>
      </scroll-view>
    </view>
  </view>
    <!-- #ifdef H5 -->
    </WebModalLayer>
    <!-- #endif -->
</template>
<style scoped>
.evidence-mask {
  position: fixed;
  inset: 0;
  z-index: 1200;
  background: rgba(9, 5, 16, 0.57);
  display: flex;
  justify-content: flex-end;
  align-items: center;
  padding: 20px;
  box-sizing: border-box;
}
.evidence-sheet {
  width: min(440px, 100%);
  max-height: 90vh;
  border: 1px solid #806740;
  border-radius: 18px;
  background: linear-gradient(145deg, #312238, #171020 62%);
  color: #f0eaf6;
  box-shadow: 0 16px 70px #08050e;
}
.sheet-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 20px 22px;
  border-bottom: 1px solid #5b465d;
}
.sheet-kicker,
.sheet-title {
  display: block;
}
.sheet-kicker,
.current-rule {
  font-size: 12px;
  letter-spacing: 0.12em;
  color: #d6b66c;
}
.sheet-title {
  font-size: 24px;
  margin-top: 4px;
}
.close-evidence,
.e-row {
  background: transparent;
  color: #e8d5ac;
}
.close-evidence {
  font-size: 14px;
  padding: 8px;
}
.sheet-body {
  height: min(64vh, 620px);
}
.evidence-list {
  display: flex;
  flex-direction: column;
  gap: 13px;
  padding: 18px 22px 30px;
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
@media (max-width: 767px) {
  .evidence-mask {
    align-items: flex-end;
    padding: 0;
  }
  .evidence-sheet {
    border-radius: 18px 18px 0 0;
    width: 100%;
    padding-bottom: env(safe-area-inset-bottom);
  }
  .sheet-body {
    height: 56vh;
  }
}
</style>
