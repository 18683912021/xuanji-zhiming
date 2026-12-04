<script setup lang="ts">
import { timeZoneLabel } from '../../shared/beijingTime'
import InterpretationPanel from '../../features/divination/InterpretationPanel.vue'
import { studyInterpretation } from '../../features/charts/studyInterpretation'
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import StudyCard from './StudyCard.vue'
import BaziPairColumns from '../../features/charts/BaziPairColumns.vue'
import { baziClockConvention, pillarKeys, projectBazi } from '../../features/charts/bazi'
import { studyPrecision, type Insight, type Pair, type RelationPanel, type RelationPosition, type Study } from '../../features/charts/study'

const props = defineProps<{ result: Study; position: RelationPosition; original?: Study; readingId?: string; sample?: boolean; filter: string; detailed: boolean; direction?: string; inPair?: boolean }>()
const emit = defineEmits<{ position: [RelationPanel, number?]; inspect: [Insight]; pair: [Pair]; member: [string]; filter: [string]; direction: [string] }>()
const panels = [{ key: 'parameters', label: '比较参数' }, { key: 'compare', label: '四柱对照' }, { key: 'reading', label: '关系解读' }] as const
const panel = ref<RelationPanel>(props.position.panel)
const savedTops = { ...props.position.tops }
const scrollTops = reactive<Partial<Record<RelationPanel, number>>>({})
const visited = new Set<RelationPanel>()
async function restorePanel(key: RelationPanel) {
  if (visited.has(key)) return
  visited.add(key)
  await nextTick()
  if (savedTops[key]) scrollTops[key] = savedTops[key]
}
onMounted(() => { void restorePanel(panel.value) })
function showPanel(key: RelationPanel) {
  panel.value = key
  emit('position', key)
  void restorePanel(key)
}
function scrolled(key: RelationPanel, top: number) {
  if (panel.value === key) emit('position', key, top)
}
const morePatterns = ref(false)
const group = computed(() => props.result.members.length > 2)
const shown = computed(() => props.result.pairs.filter((p) => !props.filter || p.ids.includes(props.filter)))
const perspectives = computed(() => props.result.cards.filter((c) => c.id.startsWith('from-')))
const directionCard = computed(() => perspectives.value.find(item => item.id === props.direction) || perspectives.value[0])
const overview = computed(() => props.result.pairs[0]?.overview || [])
const groupPatterns = computed(() => props.result.groups.filter(item => item.insight))
const common = computed(() => props.result.cards.filter((c) => !c.id.startsWith('from-')))
const coverage = computed(() => props.result.members.map((m) => {
  const missing = pillarKeys.filter(key => !m.chart.pillars[key])
    .map(key => ({ year: '年柱', month: '月柱', day: '日柱', hour: '时柱' })[key])
  return { id: m.id, name: m.name, known: pillarKeys.length - missing.length, missing: missing.join('、') }
}))
const boards = computed(() => group.value ? [] : props.result.members.map((m) => ({ name: m.name, chart: projectBazi(m.chart) })))
const guide = computed(() => {
  const r = props.result
  const items = group.value ? (groupPatterns.value.length ? groupPatterns.value.map(g=>g.insight) : r.pairs[0]?.overview || []) :
    [overview.value[0], directionCard.value, overview.value.find(c=>c.id === 'ask')]
  return studyInterpretation(r,items,props.readingId || '',props.sample,props.original || r)
})
</script>
<template>
  <view class="relations-result">
    <text class="overline">{{ result.scene }} · {{ result.members.length }} 人<text v-if="group"> · {{ result.pairs.length }} 组对照</text></text>
    <view class="relation-heading" :class="{ 'keep-names': !inPair && !group }">
      <text v-if="!inPair" class="rel-title content-title">{{ group ? result.members.map(m => m.name).join('、') : result.members.map((m) => m.name).join(' 与 ') }}</text>
      <view class="relation-panel-tabs" aria-label="合盘面板">
        <button v-for="item in panels" :key="item.key" class="person-filter action-button" :aria-pressed="panel === item.key"
          :class="{active: panel === item.key}" @tap="showPanel(item.key)">{{ item.label }}</button>
      </view>
    </view>
    <scroll-view v-show="panel === 'parameters'" :scroll-top="scrollTops.parameters" @scroll="scrolled('parameters', $event.detail.scrollTop)" scroll-y class="relation-scroll param-scroll" aria-label="比较参数">
      <view class="panel-contents"><view v-for="m in result.members" :key="m.id" class="relation-point">
        <text class="subhead content-title">{{ m.name }}</text><text>{{ m.chart.solar_date }} · {{ studyPrecision(m) }}</text>
        <text>{{ m.chart.birth_snapshot?.birth_time || '按日期取可定柱' }} · {{ timeZoneLabel(m.chart.timezone) }}</text>
        <text>{{ baziClockConvention(m.chart.day_boundary === 'local_23', m.chart.hour_stem_basis === 'split_zi') }}</text>
        <text>{{ m.chart.clock_basis === 'apparent_solar' ? '近似真太阳时 · 经度 ' + m.chart.longitude + '°' : '出生地民用时间' }}</text>
      </view>
    <view :id="inPair ? 'pair-relation-members' : 'relation-members'" class="member-links"
      ><text class="meta">查看个人命盘</text
      ><view class="pills"
        ><button v-for="m in result.members" :key="m.id" class="open-member action-button" role="button" tabindex="0" aria-haspopup="dialog" @tap="$emit('member', m.id)"
          @keydown.enter.prevent="$emit('member', m.id)">
          {{ m.name }}的原盘
        </button></view
      ></view
    >
      </view>
    </scroll-view>
    <scroll-view v-show="panel === 'compare'" :scroll-top="scrollTops.compare" @scroll="scrolled('compare', $event.detail.scrollTop)" scroll-y class="relation-scroll compare-scroll" aria-label="四柱对照">
      <view class="panel-contents"><template v-if="group">
      <text class="subhead content-title">查看具体搭配</text>
      <view class="pills">
        <button class="person-filter action-button" :class="{ active: !filter }" :aria-pressed="!filter" @tap="$emit('filter', '')">
          全部配对
        </button>
        <button
          v-for="m in result.members"
          :key="m.id"
          class="person-filter action-button"
          :class="{ active: filter === m.id }" :aria-pressed="filter === m.id"
          @tap="$emit('filter', m.id)"
        >
          {{ m.name }}
        </button>
      </view>
      <view class="pair-list">
        <button v-for="p in shown" :key="p.ids.join(',')" class="open-pair" role="button" tabindex="0" aria-haspopup="dialog" @tap="$emit('pair', p)"
          @keydown.enter.prevent="$emit('pair', p)">
          <view
            ><text class="pair-name content-title">{{ p.names.join(' × ') }}</text
            ><text class="pair-facts">{{ p.headline }}</text>
            <text v-if="p.partial" class="pair-facts">有柱位待定</text></view
          ><text class="pair-action">{{ p.priority ? '关注' + p.priority.slice(2) + ' · ' : '' }}查看对照</text>
        </button>
      </view>
      </template>
      <template v-else><BaziPairColumns v-if="boards[0] && boards[1]" :first="boards[0]" :second="boards[1]" />
        <view class="coverage"><text v-for="m in coverage" :key="m.id" class="name-tag">{{ m.name }} · {{ m.known }}/4 柱</text></view>
        <button v-for="m in result.members" :key="m.id" class="open-member link" @tap="$emit('member', m.id)">查看{{ m.name }}的原盘</button>
      </template></view>
    </scroll-view>
    <scroll-view v-show="panel === 'reading'" :scroll-top="scrollTops.reading" @scroll="scrolled('reading', $event.detail.scrollTop)" scroll-y class="relation-scroll reading-scroll" aria-label="关系解读">
      <view class="panel-contents">
    <InterpretationPanel v-if="guide" :document="guide" :label="group ? '看哪些配对支持这条观察' : '看这两个人可以怎样配合'" />
    <view v-if="group" class="group-content">
      <view class="relation-points">
        <view v-for="item in morePatterns ? groupPatterns : groupPatterns.slice(0, 1)" :key="item.label" class="relation-point">
          <view class="point-head"><text class="subhead content-title">共同议题 · {{ item.label }}</text>
            <button class="link" role="button" tabindex="0" :aria-label="'查看依据 · ' + item.label" @tap="$emit('inspect', item.insight)"
              @keydown.enter.prevent="$emit('inspect', item.insight)">查看依据</button>
          </view>
          <text>{{ item.insight.text }}</text>
        </view>
        <text v-if="!groupPatterns.length" class="meta">已确认的柱位里没有重复出现的同类关系。下方 {{ result.pairs.length }} 组都可打开查看。</text>
        <text><text class="gold">可以先试</text>　{{ result.group_action || groupPatterns[0]?.insight.advice || '找一件大家都参与过的事，请每个人说出最希望先确认的安排。' }}</text>
      </view>
      <button v-if="groupPatterns.length > 1" class="link" :aria-expanded="morePatterns" @tap="morePatterns = !morePatterns">{{ morePatterns ? '收起其他共性' : '展开其他共性' }}</button>
      <view class="coverage" aria-label="参与者的柱位覆盖">
        <text v-for="m in coverage" :key="m.id" class="name-tag">{{ m.name }} · {{ m.known }}/4 柱<text v-if="m.missing"> · {{ m.missing }}待定</text></text>
      </view>
    </view>
    <template v-else>
      <view class="relation-points">
        <view v-for="item in overview.length ? overview : common" :key="item.id" class="relation-point" :id="(inPair ? 'pair-' : '') + 'relation-' + item.id">
          <view class="point-head"><text class="subhead content-title">{{ item.title }}</text>
            <button class="link" role="button" tabindex="0" :aria-label="'查看依据 · ' + item.title" @tap="$emit('inspect', item)"
              @keydown.enter.prevent="$emit('inspect', item)">查看依据</button>
          </view>
          <text>{{ item.id === 'ask' ? '「' + item.text + '」' : item.text }}</text>
        </view>
        <text v-if="overview.length && !overview.some(item => item.id === 'ask') && overview[1]?.advice">{{ overview[1].advice }}</text>
      </view>
      <view class="coverage" aria-label="双方柱位覆盖">
        <text v-for="(m, i) in coverage" :key="m.id" class="name-tag">{{ i === 0 ? 'A' : 'B' }} · {{ m.name }} · {{ m.known }}/4 柱<text v-if="m.missing"> · {{ m.missing }}待定</text></text>
      </view>
      <template v-if="perspectives.length">
        <view :id="inPair ? 'pair-relation-direction' : 'relation-direction'" class="pills"
          ><button
            v-for="(p, i) in perspectives"
            :key="p.id"
            class="perspective action-button"
            :class="{ active: directionCard?.id === p.id }"
            role="button" tabindex="0" :aria-pressed="directionCard?.id === p.id"
            @tap="$emit('direction', p.id)" @keydown.enter.prevent="$emit('direction', p.id)"
          >
            {{ i === 0 ? 'A 看 B' : 'B 看 A' }} · {{ p.title }}
          </button></view
        >
        <StudyCard
          v-if="directionCard"
          :insight="directionCard"
          @inspect="$emit('inspect', $event)"
        />
      </template>
      <text v-else class="meta">双方日干确定后可查看两个方向的十神。</text>
      <StudyCard v-if="overview.length && (detailed || inPair) && common[0]" :insight="common[0]" @inspect="$emit('inspect', $event)" />
    </template>
    </view></scroll-view>
  </view>
</template>
<style scoped>
.relation-heading { display:grid; gap:8px; }
.relation-heading.keep-names { position:sticky; top:var(--shell-header-height, 0px); z-index:2; padding-block:4px; background:var(--curtain); }
.relation-panel-tabs { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:4px; }
.relation-panel-tabs button { margin:0; min-height:44px; font-size:14px; padding:5px 2px; background:var(--reading-contrast); color:var(--mist); }
.relation-panel-tabs .active { color:var(--gold); border:1px solid var(--gilt-edge); }
.relation-scroll { width:100%; height:clamp(200px,42vh,440px); min-width:0; }
.panel-contents { display:grid; gap:14px; padding:2px 6px 8px; }
.param-scroll .relation-point { display:grid; gap:6px; padding-bottom:12px; border-bottom:1px solid var(--line); }

.relations-result,
.group-content,
.pair-list,
.member-links {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}
.overline,
.meta,
.pair-facts {
  font-size: 13px;
  color: #c5b7cd;
  line-height: 1.6;
}
.overline {
  color: #cfb883;
}
.rel-title {
  font-size: clamp(25px, 3vw, 38px);
  color: #ffecd2;
  font-family: serif;

  overflow-wrap:anywhere;
}
.pills {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.pills button,
.open-pair {
  min-width:0;
  overflow-wrap:anywhere;
  background: rgba(39, 25, 47, 0.33);
  border: 1px solid #a68a5c4d;
  color: #ddd0e0;
  border-radius: 9px;
  margin: 0;
  padding: 8px 12px;
  font-size: 14px;
  line-height: 1.5;
}
.pills .active {
  border-color: #b9955d;
  color: #f2d699;
  background: rgba(157, 111, 45, 0.16);
}
.coverage { display: flex; flex-wrap: wrap; gap: 6px; }
.name-tag { padding: 3px 7px; border: 1px solid var(--line); border-radius: 6px; color: var(--muted); font-size: .85em; }
.relation-points { display: grid; gap: 9px; padding: 10px 12px; border: 1px solid var(--gilt-edge); border-radius: 10px; background: var(--reading-contrast); }
.relation-point { display: grid; gap: 4px; }
.point-head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 4px 8px; }
.point-head .subhead { margin: 0; font-size: 1.05em; }
.point-head .link { min-height: var(--control-height); }
.open-pair {
  display: flex;
  width: 100%;
  justify-content: space-between;
  align-items: center;
  text-align: left;
  gap: 10px;
  padding: 14px 18px;
}
.pair-name,
.pair-facts {
  display: block;
}
.pair-name,
.subhead {
  font-size: 18px;
  color: #f1dcad;
}
.pair-action {
  color: #d6b66c;
  font-size: 12px;
  white-space: nowrap;
}
.subhead,
.member-links {
  margin-top: 12px;
}
</style>
