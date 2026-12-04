<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { LunarUtil } from 'lunar-typescript'
import { baziClockConvention, baziElements, pillarKeys, type BaziReading } from './bazi'

const props = defineProps<{ reading: BaziReading; compact?: boolean; summary?: boolean; pillar?: number }>()
const firstCandidate = pillarKeys.findIndex((key) => props.reading.candidates?.[key]?.length)
const emit = defineEmits<{ select: [number] }>()
const selected = ref(props.pillar ?? (firstCandidate < 0 ? 2 : firstCandidate))
watch(() => props.pillar, v => { if (v !== undefined) selected.value = v })
function selectPillar(index: number) {
  selected.value = index
  emit('select', index)
}
const focus = computed(() => props.reading.pillars[selected.value])
const options = computed(() => props.reading.candidates?.[pillarKeys[selected.value]!])
const focusRows = computed(() => {
  const item = focus.value
  if (!item?.sound) return []
  const hidden = item.hidden.split('、')
    .map((stem, index) => [stem, item.hiddenDeities?.[index]].filter(Boolean).join(' '))
    .join('　')
  return [
    ['五行', item.elements],
    ['藏干', hidden],
    ['主星（天干十神）', item.deity || '待定'],
    ['纳音', item.sound],
    ['本柱旬空', item.void || '—'],
    ['地势（按日干）', item.stage || '待定'],
    ['自坐（按本柱）', item.selfStage || '—'],
  ]
})
const knownCount = computed(() => Object.values(props.reading.elements || {}).reduce((total, count) => total + count, 0))
const hasUnknown = computed(() => props.reading.pillars.some((pillar) => !pillar.sound))
const birthInfo = computed(() => [
  props.reading.birthCity,
  props.reading.timezone,
  props.reading.occurrence === undefined ? '' : (props.reading.occurrence === 0 ? '回拨前第一次' : '回拨后第二次'),
].filter(Boolean).join(' · '))
const partialNote = computed(() => props.reading.timePrecision === 'minute'
  ? '该分钟跨过排盘边界。若知道出生秒数，可补填后重新排盘。'
  : '已列出可确定的柱。点开待定项可查看原因。')
const showBasis = ref(false)
const highContrast = ref(false)
const dayMasterLabel = computed(() => {
  const stem = props.reading.dayMaster
  return stem ? stem + (LunarUtil.WU_XING_GAN[stem] || '') : '待定'
})
const tones = ['#a6c1a3', '#e0a29c', '#d9af90', '#ebca86', '#aab8e4']
</script>

<template>
  <view class="bazi-board" :class="{ 'compact-board': compact, 'high-contrast': highContrast }">
    <view class="board-summary">
      <view v-if="!compact" class="board-date">
        <text class="summary-label">{{ reading.calendar === '农历输入' ? '农历输入 · 折合公历' : '公历出生时刻' }}</text>
        <text v-if="reading.calendar === '农历输入' && reading.birthDate" class="summary-label">{{ reading.birthDate }}</text>
        <text class="summary-value">{{ reading.solarDate }} {{ reading.birthTime || '时辰不详' }}</text>
        <text v-if="birthInfo" class="summary-label">{{ birthInfo }}</text>
      </view>
      <view class="master-mark">
        <text>日主</text><text class="master-stem">{{ dayMasterLabel }}</text>
      </view>
      <button class="chip contrast-toggle" :class="{ selected: highContrast }" aria-label="高对比度" :aria-pressed="highContrast" @tap="highContrast = !highContrast">
        {{ highContrast ? '关闭高对比度' : '开启高对比度' }}
      </button>
    </view>

    <text v-if="hasUnknown" class="board-note">{{ partialNote }}</text>

    <view class="pillars" aria-label="四柱">
      <button
        v-for="(item, index) in reading.pillars"
        :key="item.label"
        class="pillar"
        :class="{ 'is-selected': selected === index, 'day-pillar': index === 2, 'is-undetermined': !item.sound }"
        role="button"
        tabindex="0"
        :aria-pressed="selected === index"
        @tap="selectPillar(index)"
        @keydown.enter.prevent="selectPillar(index)"
      >
        <text class="pillar-label">{{ item.label }}{{ index === 2 ? ' · 日主' : '' }}</text>
        <text class="pillar-ganzhi">{{ item.sound ? item.text : (index === 3 && !reading.birthTime ? '不详' : '待定') }}</text>
        <text class="pillar-elements">{{ item.sound ? item.elements : '待补资料' }}</text>
      </button>
    </view>

    <view v-if="!summary && focus" class="pillar-detail">
      <text class="detail-title">{{ focus.label }}明细</text>
      <view v-if="focusRows.length" class="detail-grid">
        <view v-for="[label, value] in focusRows" :key="label" class="detail-cell">
          <text class="detail-label">{{ label }}</text><text>{{ value }}</text>
        </view>
      </view>
      <text v-else class="board-note">
        {{ options?.length
          ? '按已知时间范围，可能为 ' + options.join(' 或 ') + '。'
          : '时柱按出生时刻及所选子时口径计算。补充时间后可查看。' }}
      </text>
    </view>

    <view v-if="!summary && reading.elements" class="five-elements">
      <view class="elements-heading"><text class="detail-title">五行明字分布</text><text class="board-note">已计 {{ knownCount }} 字</text></view>
      <view class="element-grid">
        <view v-for="(element, index) in baziElements" :key="element" class="element" :style="{ color: highContrast ? undefined : tones[index] }">
          <text>{{ element }} {{ reading.elements[element] }}<text v-if="knownCount" class="board-note"> · {{ Math.round(reading.elements[element] / knownCount * 100) }}%</text></text>
          <view class="element-track">
            <view v-if="reading.elements[element]" class="element-fill" :style="{ width: (reading.elements[element] / Math.max(knownCount, 1) * 100) + '%' }" />
          </view>
        </view>
      </view>
      <text class="board-note">每个已确定的天干、地支各计一字，待定柱和藏干不计入。占比按已计字数计算，逐项取整后合计可能不为 100%。旺衰结合月令等条件判断。</text>
    </view>

    <view v-if="!summary" class="chart-basis">
      <button class="basis-toggle" role="button" tabindex="0" :aria-expanded="showBasis"
        @tap="showBasis = !showBasis" @keydown.enter.prevent="showBasis = !showBasis">
        <text>查看排盘依据</text><text aria-hidden="true">{{ showBasis ? '−' : '＋' }}</text>
      </button>
      <view v-if="showBasis" class="basis-details">
        <text>以立春分年、以十二个节的交接时刻分月。</text>
        <text>{{ reading.solarTime ? '近似真太阳时' : '当地钟表时间' }} · {{ baziClockConvention(reading.lateZi, reading.splitZi) }}</text>
        <text v-if="!compact && reading.solarTime && reading.effectiveTime">
          {{ reading.timePrecision === 'minute' ? '该分钟起点约为' : '真太阳时约为' }} {{ reading.effectiveTime }} · 经度 {{ reading.longitude }}°
        </text>
        <text v-else-if="!compact && reading.solarTime">待补出生时刻 · 经度 {{ reading.longitude }}°</text>
        <view v-if="reading.terms?.length === 2" class="terms">
          <text>确定月柱的节气时段 · 北京时间</text>
          <text>{{ reading.terms[0]?.name }} {{ reading.terms[0]?.time }}</text>
          <text>至 {{ reading.terms[1]?.name }} {{ reading.terms[1]?.time }}</text>
        </view>
        <text>十神与十二长生以日干为基准。旬空按各柱所属的旬列出。</text>
        <text>自坐按本柱天干与地支对应的十二长生显示。藏干后的十神为副星。</text>
      </view>
    </view>
  </view>
</template>

<style scoped>
.bazi-board { display: grid; gap: 16px; }
.board-summary, .elements-heading { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 12px; }
.contrast-toggle { min-height: var(--control-height); white-space: nowrap; }
.high-contrast .pillar, .high-contrast .element { color: var(--text); background: var(--reading-contrast); }
.high-contrast .element { padding: 3px; }
.high-contrast .pillar-label, .high-contrast .pillar-ganzhi, .high-contrast .pillar-elements, .high-contrast .board-note { color: var(--text); text-shadow: none; }
.pillar.day-pillar { border-color: var(--gilt-edge); }
.high-contrast .pillar.is-selected { background: var(--reading-contrast); color: var(--text); outline: 2px solid currentColor; outline-offset: -3px; }
.high-contrast .pillar.is-undetermined { border-style: dashed; }
.compact-board .board-summary { justify-content: flex-start; }
.board-date, .basis-details, .terms { display: grid; min-width: 0; gap: 4px; overflow-wrap: anywhere; }
.summary-label, .detail-label, .board-note { color: #c8b9d0; font-size: 12px; }
.summary-value { font-size: 15px; font-weight: 600; }
.master-mark {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  min-height: 44px;
  padding: 3px 9px;
  border: 1px solid #d6b66c5e;
  border-radius: 7px;
  color: #eac986;
  font-size: 12px;
  background: #38233d58;
  box-shadow: inset 0 1px #e9ce911f;
}
.master-stem { font: 600 18px/1.4 var(--sans); }
.pillars, .detail-grid, .element-grid { display: grid; gap: 8px; align-items: stretch; }
.pillars { grid-template-columns: repeat(4, minmax(60px, 1fr)); overflow-x: auto; }
.pillar {
  display: grid;
  place-items: center;
  gap: 4px;
  padding: 9px 2px;
  border: 1px solid #c0a3c344;
  border-radius: 9px;
  background: linear-gradient(148deg, #4b335163, #1d14285c);
  box-shadow: inset 0 1px #ead1bb18, 0 4px 9px #0c071f47;
  transition: border-color 160ms, box-shadow 160ms, background 160ms;
  margin: 0;
  width: 100%;
}
.pillar.is-selected {
  border-color: #e3bd74ae;
  background: linear-gradient(148deg, #72504460, #29203770);
  box-shadow: inset 0 1px #f8dfaf4f, 0 5px 12px #0c071f62;
}
.pillar-label, .pillar-elements { color: #d7c8dc; font-size: 11px; white-space: nowrap; }
.pillar-ganzhi {
  color: #f6e3bb;
  text-shadow: 0 2px 5px #100b1c, 0 0 13px #dfb56e3c;
  font: 600 clamp(20px, 3.1vw, 34px)/1.24 var(--serif);
  white-space: nowrap;
}
.pillar.is-undetermined .pillar-ganzhi { color: #d2bfdc; font-size: clamp(16px, 2.2vw, 22px); line-height: 1.9; }
.pillar-detail, .five-elements, .chart-basis { padding-top: 13px; border-top: 1px solid #cdb1cd39; }
.pillar-detail, .five-elements { display: grid; gap: 9px; }
.detail-title { color: #f5e3c9; font: 600 17px/1.5 var(--serif); }
.detail-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.detail-cell { display: grid; font-size: 13px; gap: 2px; }
.element-grid { grid-template-columns: repeat(5, minmax(0, 1fr)); }
.element { display: grid; gap: 4px; font-size: 12px; }
.element-track { height: 4px; border-radius: 6px; overflow: hidden; background: #d4b6de31; }
.element-fill { height: 100%; border-radius: 6px; background: currentColor; }
.basis-toggle {
  display: flex;
  justify-content: space-between;
  align-items: center;
  min-height: 38px;
  width: 100%;
  padding: 0;
  color: #ebc985;
  background: transparent;
  font-size: 13px;
  text-align: left;
}
.basis-details { margin-top: 9px; color: #d5c8dc; font-size: 12px; }
.terms { margin: 3px 0; }
@media (prefers-reduced-motion: reduce) {
  .pillar { transition: none; }
}
</style>
