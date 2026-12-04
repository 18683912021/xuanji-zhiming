<script setup lang="ts">
import { timeZoneLabel } from '../../shared/beijingTime'
import InterpretationPanel from '../../features/divination/InterpretationPanel.vue'
import { studyInterpretation } from '../../features/charts/studyInterpretation'
import { computed, nextTick, ref, watch } from 'vue'
import StudyFlowColumns from './StudyFlowColumns.vue'
import BaziBoard from '../../features/charts/BaziBoard.vue'
import SelectField from '../../components/SelectField.vue'
import StudyCard from './StudyCard.vue'
import { pillarKeys, projectBazi } from '../../features/charts/bazi'
import { placePrecision } from '../../features/charts/chartBirth'
import { topics, studyPrecision, type PersonalTab, type FlowLayer, type Insight, type Study } from '../../features/charts/study'

const props = defineProps<{ result: Study; readingId?: string; topic: string; tab: PersonalTab; flowYear?: number; pillar: number; layers: FlowLayer[]; detailed: boolean; sample?: boolean; editable?: boolean }>()
const emit = defineEmits<{ select: [number]; board: []; decade: []; inspect: [Insight]; topic: [string]; year: [number]; cycle: [string]; edit: []; 'toggle-detail': [] }>()
const godsExpanded = ref(false)
function selectPillar(index: number) {
  emit('select', index)
  if (props.tab !== 'chart') emit('board')
}
const member = computed(() => props.result.members[0]!)
const chart = computed(() => member.value.chart)
const board = computed(() => projectBazi(chart.value))
const pillarNames = ['年柱', '月柱', '日柱', '时柱']
const cycles = computed(() =>
  chart.value.major_cycles?.status === 'ready' ? chart.value.major_cycles.periods : [],
)
const yearAnchor = ref('')
const cycleAnchor = ref('')
watch(() => [props.result.year, props.result.period?.start, props.result.chapter], async () => {
  yearAnchor.value = ''
  cycleAnchor.value = ''
  await nextTick()
  if (props.result.year) yearAnchor.value = 'bazi-year-' + props.result.year
  const index = cycles.value.findIndex(c => c.start === props.result.period?.start)
  if (index >= 0) cycleAnchor.value = 'bazi-cycle-' + index
}, { immediate: true, flush: 'post' })
const nextCycle = computed(() => {
  if (props.result.next_period !== undefined) return props.result.next_period
  const index = cycles.value.findIndex(p => p.start === props.result.current_period?.start)
  if (index >= 0) return cycles.value[index + 1]
  if (props.result.cards[0]?.title === '尚未起运') return cycles.value[0]
})
const chosenStage = computed(() => props.result.segments.find(segment =>
  segment.start === props.result.active_segment_start) || props.result.segments[0])
const mainInsight = computed(() => {
  const result = props.result
  if (result.chapter === 'annual') {
    const cards = chosenStage.value?.cards || []
    return cards.find(card => card.id.endsWith('-overview')) || cards[0]
  }
  return result.cards[0]
})
const known = computed(() => pillarKeys.filter(key => chart.value.pillars[key]).length)
const expandedStages = ref<string[]>([])
function toggleStage(start: string) {
  expandedStages.value = expandedStages.value.includes(start)
    ? expandedStages.value.filter(item => item !== start) : [...expandedStages.value, start]
}
const yearOptions = computed(() => {
  const b = props.result.bounds
  return b
    ? Array.from({ length: b[1] - b[0] + 1 }, (_, i) => ({
        value: String(b[0] + i),
        label: String(b[0] + i) + ' 年',
      })).reverse()
    : []
})
const ascendingYears = computed(() => [...yearOptions.value].reverse())
const draftYear = ref('')
const decadeOf = (year: string) => year.slice(0, -1) + '0'
const yearColumns = computed(() => {
  const decade = decadeOf(draftYear.value)
  const decades = [...new Set(yearOptions.value.map(option => decadeOf(option.value)))]
  return [
    { label: '年代', value: decade, options: decades.map(value => ({ value, label: value + ' 年代' })) },
    { label: '年份', value: draftYear.value, options: yearOptions.value.filter(option => decadeOf(option.value) === decade) },
  ]
})
function pickYear(column: number, value: string) {
  if (column === 1) draftYear.value = value
  else if (decadeOf(draftYear.value) !== value) {
    const choices = yearOptions.value.filter(option => decadeOf(option.value) === value)
    draftYear.value = (choices.find(option => option.value.endsWith(draftYear.value.slice(-1))) || choices[0])!.value
  }
}
function relevant(cards: Insight[]) {
  if (!props.topic) return cards
  const selected = cards.filter((c) => c.id === props.topic || c.id.endsWith('-' + props.topic))
  return selected.length ? selected : cards.filter((c) => c.id === 'known' || c.id.endsWith('-partial'))
}
const technicalCards = computed(() => props.result.chapter === 'natal'
  ? props.result.cards.filter(item => ['strength', 'pattern', 'elements'].includes(item.id)) : [])
const natal = computed(() => relevant(props.result.cards).filter(item =>
  item.id !== mainInsight.value?.id && !technicalCards.value.includes(item)))
const segments = computed(() => props.result.segments.map(s => {
  const summary = s.cards.find(item => item.id.endsWith('-overview') || item.id.endsWith('-partial'))
  return { ...s, summary, cards: relevant(s.cards).filter(item => item.id !== summary?.id) }
}))
const missing = computed(() =>
  pillarKeys
    .filter((k) => !chart.value.pillars[k])
    .map((k) => pillarNames[pillarKeys.indexOf(k)])
    .join('、'),
)
const precisionNotice = computed(() => {
  if (chart.value.time_precision === 'unknown') {
    return '时辰待补，' + (known.value ? '目前可看 ' + known.value + ' 柱。' : '需要确认出生时段后才能定柱。')
  }
  if (missing.value) return missing.value + '跨越计算边界，目前可看 ' + known.value + ' 柱。'
  if (props.result.chapter === 'decade' && chart.value.major_cycles?.status === 'need_gender') return '可在「档案与设置 → 计算口径」选择本次男命或女命以确定大运顺逆，也可先看已确定的柱。'
  return ''
})
const candidates = computed(() =>
  (chart.value.candidate_periods || []).map((row) => ({
    start: row.start.replace('T', ' '),
    end: row.end.replace('T', ' '),
    text: pillarKeys
      .filter((k) => row.pillars[k])
      .map((k) => pillarNames[pillarKeys.indexOf(k)] + row.pillars[k])
      .join(' · '),
  })),
)
const guide = computed(() => {
  const r = props.result
  const featured = r.chapter === 'annual' ? r.segments.flatMap(s => relevant(s.cards).slice(0,1)) :
    r.chapter === 'decade' ? [...r.cards, ...(r.next_period?.start !== r.period?.start ? [r.next_insight] : [])] : relevant(r.cards)
  return studyInterpretation(r, [featured[0] || mainInsight.value, ...featured.slice(1)], props.readingId || '', props.sample)
})
</script>
<template>
  <text v-if="member.gender_source === 'this_reading'" class="notice">{{ member.name }} 本盘采用{{ chart.birth_gender === 'female' ? '女命' : '男命' }}起运。保存时档案性别为{{ member.profile_gender }}。</text>
  <view class="personal-result" :class="{ 'with-detail': detailed }">
    <view class="section-head">
      <text class="kicker">{{ sample ? '公开示例 · ' : '' }}{{ member.name }}</text>
      <text class="section-title">{{ result.year ? result.year + ' 年 · ' + result.annual + '流年' : result.title }}</text>
    </view>
    <text class="range">{{ board.birthDate || board.solarDate }} {{ board.birthTime || '' }} · {{ studyPrecision(member) }} · {{ timeZoneLabel(board.timezone) }}</text>
    <BaziBoard :reading="board" compact :summary="tab !== 'chart'" :pillar="pillar" @select="selectPillar" />
    <text v-if="mainInsight?.evidence[0]" class="range basis-line">{{ mainInsight.evidence[0].value }}</text>
    <view v-if="tab === 'flow'" class="brief-actions flow-mode" aria-label="岁运周期">
      <button class="minor action-button" :class="{active: result.chapter === 'decade'}" @tap="$emit('decade')">大运</button>
      <button class="minor action-button" :class="{active: result.chapter === 'annual'}" @tap="$emit('year', result.year || flowYear || result.current_year)">流年</button>
    </view>
    <view class="reading-intro">
      <view v-if="mainInsight" class="brief-copy">
        <text class="brief-title content-title">{{ mainInsight.title }}</text>
        <text>{{ mainInsight.text }}</text>
        <text class="brief-advice">{{ mainInsight.advice }}</text>
        <InterpretationPanel v-if="guide" :document="guide" button-only :label="result.chapter === 'annual' ? '按这一年的交运分段深入看' : result.chapter === 'decade' ? '对照当前与下一步大运' : '结合原局深入看'" />
        <view class="brief-actions">
          <button class="minor action-button" role="button" tabindex="0" aria-haspopup="dialog" @tap="$emit('inspect', mainInsight)"
            @keydown.enter.prevent="$emit('inspect', mainInsight)" @keydown.space.prevent="$emit('inspect', mainInsight)">查看本段依据</button>
          <button v-if="tab !== 'chart'" class="minor action-button" :aria-expanded="detailed" @tap="$emit('toggle-detail')">
            {{ detailed ? '收起详版' : '查看详版' }}
          </button>
        </view>
      </view>
      <text v-if="result.chapter === 'annual' && result.segments.length > 1" class="range">
        这一年跨 {{ result.segments.length }} 个运段。以各段交运日期分别核对。
      </text>
      <view v-if="precisionNotice" class="gap-note">
        <text>{{ precisionNotice }}</text>
        <button v-if="editable" class="minor action-button" @tap="$emit('edit')">补充档案</button>
      </view>
    </view>
    <view v-if="tab === 'chart' || detailed" class="detailed-board">
      <text class="segment-title content-title">四柱与计算口径</text>
      <BaziBoard v-if="tab !== 'chart'" :reading="board" :pillar="pillar" @select="$emit('select', $event)" />
      <text v-if="chart.longitude != null" class="range">
        经度 {{ chart.longitude }}° · {{ chart.place_source ? placePrecision(chart.place_source) : '本次计算输入' }}
      </text>
      <view v-for="c in candidates" :key="c.start" class="candidate">
        <text>{{ c.start }} 至 {{ c.end }} 前</text><text>{{ c.text }}</text>
      </view>
      <text class="range">出生时段按出生地的钟表时间列出，节气交接和大运起止按北京时间对照。</text>
      <StudyCard v-for="item in technicalCards" :key="item.id" :insight="item" @inspect="$emit('inspect', $event)" />
    </view>
    <view class="reading-followup">
    <template v-if="result.chapter === 'decade'">
      <scroll-view v-if="cycles.length" scroll-x class="time-scroll" aria-label="大运时间条" :scroll-into-view="cycleAnchor">
      <view class="timeline">
        <button
          v-for="(p, index) in cycles"
          :id="'bazi-cycle-' + index"
          :key="p.start"
          class="cycle-item"
          :class="{ active: p.start === result.period?.start }"
          @tap="$emit('cycle', p.start)"
        >
          <text>{{
            p.start === result.current_period?.start
              ? '当前大运'
              : p.start === nextCycle?.start
                ? '下一步大运'
                : '运柱'
          }}</text>
          <text>{{ p.ganzhi }}</text><text>{{ p.start.slice(0, 10) }} 至 {{ p.end.slice(0, 10) }}</text>
        </button>
      </view>
      </scroll-view>
      <view v-if="result.next_insight && result.period?.start !== nextCycle?.start" class="candidate next-brief">
        <text class="brief-title content-title">下一步 · {{ nextCycle?.ganzhi }}大运</text>
        <text>{{ result.next_insight.text }}</text>
        <button class="minor action-button" role="button" tabindex="0" aria-haspopup="dialog" @tap="$emit('inspect', result.next_insight)"
          @keydown.enter.prevent="$emit('inspect', result.next_insight)">查看下步大运依据</button>
      </view>
      <view v-if="result.period" class="period-info"
        ><text>{{ result.period.start }} 至 {{ result.period.end }} 前 · 北京时间</text
        ><button
          class="minor action-button"
          @tap="
            $emit(
              'year',
              result.period.start === result.current_period?.start
                ? result.current_year
                : Number(result.period.start.slice(0, 4)) + 1,
            )
          "
        >
          看运中流年
        </button></view
      >
    </template>
    <scroll-view v-if="result.chapter === 'annual' && yearOptions.length" scroll-x class="time-scroll" aria-label="流年时间条" :scroll-into-view="yearAnchor">
      <view class="timeline years"><button v-for="y in ascendingYears" :key="y.value" :id="'bazi-year-' + y.value" class="minor year-chip action-button"
        :aria-pressed="y.value === String(result.year)" :class="{active: y.value === String(result.year)}" @tap="$emit('year', Number(y.value))">{{ y.label }}</button></view>
    </scroll-view>
    <view v-if="result.chapter === 'annual'" class="annual-controls">
      <button
        class="minor prev-year action-button"
        :disabled="result.year === result.bounds?.[0]"
        @tap="$emit('year', result.year! - 1)"
      >
        上一年
      </button>
      <SelectField hide-label
        label="选择流年"
        :display="result.year + ' 年'"
        :columns="yearColumns" @open="draftYear = String(result.year)" @pick="pickYear"
        @confirm="$emit('year', Number(draftYear))"
      />
      <button
        class="minor next-year action-button"
        :disabled="result.year === result.bounds?.[1]"
        @tap="$emit('year', result.year! + 1)"
      >
        下一年
      </button>
      <button
        class="minor action-button"
        :disabled="result.year === result.current_year"
        @tap="$emit('year', result.current_year)"
      >
        今年
      </button>
    </view>
    <StudyFlowColumns v-if="result.chapter === 'annual'" :result="result" :layers="layers" />
    <view v-if="result.chapter !== 'decade'" class="topic-row" aria-label="阅读维度">
      <button
        v-for="t in topics"
        :key="t.key"
        class="minor topic action-button"
        :class="{ active: topic === t.key }"
        @tap="$emit('topic', t.key)"
      >
        {{ t.label }}
      </button>
    </view>
    <template v-if="result.chapter === 'annual'">
      <view v-for="s in segments" :key="s.start" class="time-segment">
        <text class="segment-title content-title">{{ s.stage }}<text v-if="s.start === result.active_segment_start" class="range"> · 当前阶段</text></text>
        <text class="range">{{ s.start }} 至 {{ s.end }} 前 · 北京时间</text>
        <StudyCard v-if="s.summary && s.summary.id !== mainInsight?.id" :insight="s.summary" @inspect="$emit('inspect', $event)" />
        <template v-if="topic || s.start === chosenStage?.start || expandedStages.includes(s.start)">
          <StudyCard v-for="item in s.cards" :key="item.id" :insight="item" @inspect="$emit('inspect', $event)" />
          <text v-if="topic && !s.cards.length" class="range">这一分项所需的柱位或起运资料待确认。</text>
        </template>
        <button v-if="!topic && s.start !== chosenStage?.start && s.cards.length" class="minor action-button" :aria-expanded="expandedStages.includes(s.start)"
          @tap="toggleStage(s.start)">{{ expandedStages.includes(s.start) ? '收起这一段分项' : '展开这一段分项' }}</button>
      </view>
    </template>
    <template v-else>
      <StudyCard v-for="item in natal" :key="item.id" :insight="item" @inspect="$emit('inspect', $event)" />
      <text v-if="topic && !natal.length" class="range"
        >现有柱位不足以展开这一维度。可补充档案，或切回「全部」查看已知依据。</text
      >
    </template>
    <view v-if="tab === 'birth'" class="gods-section">
      <text class="segment-title content-title">十神解读</text>
      <text class="range">{{ board.dayMaster ? '以日干' + board.dayMaster + '为参照，逐柱核对天干主星和地支藏干。' : '日干待定，十神须保留到出生时段确认后。' }}</text>
      <button v-if="!godsExpanded" class="minor action-button" :aria-expanded="false" @tap="godsExpanded = true">展开十神全文</button>
      <template v-else><view v-for="item in board.pillars" :key="item.label" class="candidate">
        <text>{{ item.label }} · {{ item.text }}</text><text>天干十神 · {{ item.deity || '待定' }}</text>
        <text>藏干 · {{ item.hidden }}　藏干十神 · {{ item.hiddenDeities?.join('、') || '待定' }}</text>
      </view><button class="minor close-gods action-button" :aria-expanded="true" @tap="godsExpanded = false">收起十神全文</button></template>
    </view>
    </view>
  </view>
</template>
<style scoped>
.personal-result,
.section-head,
.detailed-board,
.reading-intro,
.reading-followup,
.period-info,
.candidate {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
}
.brief-copy { display: grid; gap: 6px; padding: 13px; background: #35253b; border: 1px solid #b7955e62; border-radius: 10px; }
.brief-copy .minor { justify-self: start; }
.brief-title { color: #f8e2ba; font-weight: 650; }
.next-brief .minor { align-self: start; }
.brief-advice { color: #d8c6df; font-size: 13px; }
.brief-actions { display:flex; flex-wrap:wrap; gap:6px; }
@media (min-width: 1220px) {
  .personal-result.with-detail {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    grid-template-rows: auto auto minmax(0, 1fr);
    align-items: start;
    gap: 12px 20px;
  }
  .with-detail .section-head { grid-column: 1 / -1; }
  .with-detail .reading-followup { grid-column: 1; }
  .with-detail .detailed-board { grid-column: 2; grid-row: 2 / span 2; }
}
.section-head {
  margin-bottom: 12px;
}
.kicker,
.range,
.candidate {
  color: #c8bcd4;
  font-size: 13px;
  line-height: 1.65;
}
.section-title {
  font-family: var(--font-display, serif);
  font-size: clamp(25px, 3vw, 39px);
  line-height: 1.2;
  color: #fff2d9;
}
.time-scroll { width:100%; min-width:0; white-space:nowrap; }
.timeline { display:inline-flex; gap:8px; padding:3px 1px 8px; }
.timeline .cycle-item { flex:0 0 162px; min-width:162px; }
.timeline .year-chip { flex:none; min-width:78px; min-height: var(--control-height); }
.gods-section { display:grid; gap:8px; margin-top:12px; }
.flow-mode { margin-block:10px; }
.cycle-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 12px 4px;
  gap: 4px;
  background: linear-gradient(140deg, rgba(94, 67, 101, 0.31), rgba(32, 19, 42, 0.13));
  border: 1px solid #8b71524f;
  border-radius: 8px;
  color: #d7c5d9;
  font-size: 13px;
}
.cycle-item text:nth-child(2) {
  font-size: 25px;
  color: #ebd19a;
  font-family: serif;
}
.cycle-item.active,
.minor.active {
  color: #f3d99d;
  border-color: #bc9a5d;
  background: rgba(153, 116, 54, 0.19);
}
.cycle-item text:last-child {
  font-size: 12px;
}
.minor {
  margin: 0;
  padding: 6px 10px;
  background: transparent;
  color: #dbc5a0;
  border: 1px solid #9f845549;
  border-radius: 7px;
  font-size: 13px;
  line-height: 1.55;
}
.minor[disabled] {
  opacity: 0.45;
}
.all-cycles,
.period-info .minor {
  align-self: flex-start;
}
.annual-controls,
.topic-row,
.gap-note {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.topic-row {
  margin: 9px 0;
}
.period-info,
.gap-note,
.range {
  font-size: 13px;
  color: #cfc0d2;
  line-height: 1.6;
}
.gap-note {
  padding: 8px 0;
}
.time-segment,
.detailed-board {
  padding-top: 13px;
}
.segment-title,
.range {
  display: block;
}
.segment-title {
  font-size: 20px;
  color: #eed39b;
}
.candidate {
  border-top: 1px solid #ab8a483d;
  padding: 7px 0;
}
.detailed-board {
  border-top: 1px solid #96754369;
  margin-top: 12px;
}
.annual-controls {
  margin-bottom: 7px;
}
.annual-controls :deep(.bazi-picker) {
  max-width: 180px;
}
</style>
