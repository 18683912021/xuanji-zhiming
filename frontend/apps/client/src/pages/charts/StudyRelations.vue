<script setup lang="ts">
import { computed, ref } from 'vue'
import StudyCard from './StudyCard.vue'
import BaziBoard from '../../features/charts/BaziBoard.vue'
import { pillarKeys, projectBazi } from '../../features/charts/bazi'
import type { Insight, Pair, Study } from '../../features/charts/study'

const props = defineProps<{ result: Study; filter: string; detailed: boolean }>()
defineEmits<{ inspect: [Insight]; pair: [Pair]; member: [string]; filter: [string] }>()
const side = ref(0)
const morePatterns = ref(false)
const group = computed(() => props.result.members.length > 2)
const shown = computed(() => props.result.pairs.filter((p) => !props.filter || p.ids.includes(props.filter)))
const perspectives = computed(() => props.result.cards.filter((c) => c.id.startsWith('from-')))
const overview = computed(() => props.result.pairs[0]?.overview || [])
const groupPatterns = computed(() => props.result.groups.filter(item => item.insight))
const common = computed(() => props.result.cards.filter((c) => !c.id.startsWith('from-')))
const gaps = computed(() =>
  props.result.members.flatMap((m) => {
    const missing = pillarKeys
      .filter((k) => !m.chart.pillars[k])
      .map((k) => ({ year: '年柱', month: '月柱', day: '日柱', hour: '时柱' })[k])
    return missing.length ? [m.name + '的' + missing.join('、') + '待定，仅对照可确定的柱位。'] : []
  }),
)
const boards = computed(() =>
  props.detailed && !group.value
    ? props.result.members.map((m) => ({ id: m.id, name: m.name, board: projectBazi(m.chart) }))
    : [],
)
</script>
<template>
  <view class="relations-result">
    <text class="overline">{{ result.scene }} · {{ result.members.length }} 人</text>
    <text class="rel-title">{{ group ? '整组关系' : result.members.map((m) => m.name).join(' 与 ') }}</text>
    <text v-for="gap in gaps" :key="gap" class="meta">{{ gap }}</text>
    <view v-if="group" class="group-content">
      <text class="meta">共 {{ result.pairs.length }} 组双人对照</text>
      <text class="subhead">组内共性</text>
      <view v-if="groupPatterns.length" class="relation-insights">
        <StudyCard v-for="item in morePatterns ? groupPatterns : groupPatterns.slice(0, 1)" :key="item.label" :insight="item.insight" @inspect="$emit('inspect', $event)" />
      </view>
      <text v-else class="meta">已知柱位中，各配对还没有重复出现的同类合冲害，可逐对查看。</text>
      <button v-if="groupPatterns.length > 1" class="link" :aria-expanded="morePatterns" @tap="morePatterns = !morePatterns">{{ morePatterns ? '收起其他共性' : '展开其他共性' }}</button>
      <text class="subhead">查看具体搭配</text>
      <view class="pills">
        <button class="person-filter" :class="{ active: !filter }" :aria-pressed="!filter" @tap="$emit('filter', '')">
          全部配对
        </button>
        <button
          v-for="m in result.members"
          :key="m.id"
          class="person-filter"
          :class="{ active: filter === m.id }" :aria-pressed="filter === m.id"
          @tap="$emit('filter', m.id)"
        >
          {{ m.name }}
        </button>
      </view>
      <view class="pair-list">
        <button v-for="p in shown" :key="p.ids.join(',')" class="open-pair" @tap="$emit('pair', p)">
          <view
            ><text class="pair-name">{{ p.names.join(' × ') }}</text
            ><text class="pair-facts">{{ p.priority ? p.overview?.[1]?.evidence[0]?.value : p.headline }}</text>
            <text v-if="p.partial" class="pair-facts">有柱位待定</text></view
          ><text class="pair-action">{{ p.priority ? '关注' + p.priority.slice(2) + ' · ' : '' }}查看对照</text>
        </button>
      </view>
    </view>
    <template v-else>
      <view class="relation-insights">
        <StudyCard v-for="item in overview.length ? overview : common" :key="item.id" :insight="item" @inspect="$emit('inspect', $event)" />
      </view>
      <StudyCard v-if="overview.length && detailed && common[0]" :insight="common[0]" @inspect="$emit('inspect', $event)" />
      <template v-if="perspectives.length">
        <view class="pills"
          ><button
            v-for="(p, i) in perspectives"
            :key="p.id"
            class="perspective"
            :class="{ active: side === i }"
            @tap="side = i"
          >
            {{ p.title }}
          </button></view
        >
        <StudyCard
          v-if="perspectives[side]"
          :insight="perspectives[side]!"
          @inspect="$emit('inspect', $event)"
        />
      </template>
      <text v-else class="meta">双方日干确定后可查看两个方向的十神。</text>
      <view v-if="boards.length" class="boards"
        ><view v-for="b in boards" :key="b.id"
          ><text class="subhead">{{ b.name }} · 四柱</text><BaziBoard :reading="b.board" compact /></view
      ></view>
    </template>
    <view class="member-links"
      ><text class="meta">查看个人命盘</text
      ><view class="pills"
        ><button v-for="m in result.members" :key="m.id" class="open-member" @tap="$emit('member', m.id)">
          {{ m.name }}的命盘
        </button></view
      ></view
    >
  </view>
</template>
<style scoped>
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
  text-shadow: 0 3px 12px #160c1c;
}
.pills {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.pills button,
.open-pair {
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
.relation-insights, .boards {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.boards > view {
  min-width: 0;
}
@media (max-width: 960px) {
  .relation-insights, .boards {
    grid-template-columns: 1fr;
  }
}
</style>
