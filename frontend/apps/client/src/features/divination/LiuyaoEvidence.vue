<script setup lang="ts">
import CopyButton from '../../components/CopyButton.vue'
import { computed, ref } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import { yaoNames, type CastCoins, type LiuyaoAnalysis, type LiuyaoLine } from './liuyao'

const props = defineProps<{ chart: LiuyaoAnalysis; coins?: CastCoins | null; expanded?: boolean }>()
const detailed = ref(!!props.expanded)
const showChanged = ref(false)
const tab = computed(() => showChanged.value ? props.chart.changed || props.chart.base : props.chart.base)
const rows = computed(() => [...tab.value.lines].reverse())
const detail = ref<'time' | 'method' | 'focus' | LiuyaoLine>()
const selected = computed(() => typeof detail.value === 'object' ? detail.value : undefined)
const detailTitle = computed(() => selected.value?.name || (
  detail.value === 'time' ? '排盘时间、月建与日辰' : detail.value === 'focus' ? '用神选择依据' : '纳甲方法与来源'
))
const candidates = computed(() => props.chart.focus.positions.map(position => props.chart.base.lines[position - 1]!))
const clock = (value: string) => value.replace('T', ' ').replace(/([+-]\d{2}:\d{2})$/, ' UTC$1')

function inspectCandidate(line: LiuyaoLine) {
  showChanged.value = false
  detail.value = line
}

</script>

<template>
  <view class="liuyao-evidence stack">
    <view class="row">
      <text class="panel-head">纳甲与六亲</text>
      <button class="btn" :aria-expanded="detailed" @tap="detailed = !detailed">{{ detailed ? '收起爻表' : '查看详版' }}</button>
    </view>
    <view class="liuyao-overview stack">
      <text class="gold">{{ chart.base.name }} · {{ chart.base.palace.name }}宫{{ chart.base.palace.element }} · {{ chart.base.palace.stage }}</text>
      <text>世在{{ yaoNames[chart.base.palace.shi - 1] }}，应在{{ yaoNames[chart.base.palace.ying - 1] }}</text>
      <text>{{ chart.focus.label }}{{ chart.focus.kin ? ' · 先看' + chart.focus.kin : ' · 先核对世应与动爻' }}</text>
      <view class="actions">
        <button class="link" aria-haspopup="dialog" @tap="detail = 'focus'">查看用神依据</button>
        <button class="link" aria-haspopup="dialog" @tap="detail = 'time'">查看日月与时间</button>
        <button class="link" aria-haspopup="dialog" @tap="detail = 'method'">查看规则来源</button>
      </view>
    </view>
    <view v-if="detailed" class="stack">
      <view class="chips">
        <button class="chip" :class="{ selected: !showChanged }" @tap="showChanged = false">本卦 · {{ chart.base.name }}</button>
        <button v-if="chart.changed" class="chip" :class="{ selected: showChanged }" @tap="showChanged = true">变卦 · {{ chart.changed.name }}</button>
        <text v-else class="muted small">静卦</text>
      </view>
      <text v-if="showChanged" class="muted small">变卦归{{ tab.palace.name }}宫。爻表的六亲与世应沿用本卦口径，标「动」的为本次变爻。</text>
      <view class="liuyao-table" aria-label="六爻纳甲表">
        <view class="liuyao-grid names">
          <text class="liuyao-grid-head liuyao-name-cell">爻位</text>
          <button v-for="line in rows" :key="line.position" class="liuyao-row liuyao-name-cell"
            :class="{ moving: line.moving }" aria-haspopup="dialog" role="button" tabindex="0"
            :aria-label="'查看' + line.name + '依据'" @tap="detail = line"
            @keydown.enter.prevent="detail = line" @keydown.space.prevent="detail = line">{{ line.name }}</button>
        </view>
        <scroll-view scroll-x class="liuyao-table-scroll">
          <view class="liuyao-grid details">
            <view class="liuyao-grid-head">
              <text>阴阳</text><text>纳甲</text><text>六亲</text><text>世应与日月</text>
            </view>
            <view v-for="line in rows" :key="line.position" class="liuyao-row" :class="{ moving: line.moving }" @tap="detail = line">
              <view class="liuyao-line" :aria-label="line.yin ? '阴爻' : '阳爻'"><view class="line-segment" /><view v-if="line.yin" class="line-segment" /></view>
              <text>{{ line.stem }}{{ line.branch }}{{ line.element }}</text>
              <text>{{ line.kin }}</text>
              <view class="liuyao-tags">
                <text v-if="line.role" class="mark role">{{ line.role }}</text>
                <text v-if="line.moving" class="mark role">动</text>
                <text v-for="mark in line.marks" :key="mark.label" class="mark">{{ mark.label }}</text>
              </view>
            </view>
          </view>
        </scroll-view>
      </view>
    </view>
    <DetailDialog v-if="detail" :title="detailTitle" category="六爻依据" return-label="返回卦象" @close="detail = undefined">
      <view v-if="selected" class="stack">
        <text class="gold">{{ selected.stem }}{{ selected.branch }}{{ selected.element }} · {{ selected.kin }}{{ selected.role ? ' · ' + selected.role : '' }}</text>
        <text>{{ selected.inner ? '内卦' : '外卦' }}{{ selected.trigram }}按初爻至上爻的顺序纳甲，本爻得{{ selected.stem }}{{ selected.branch }}。</text>
        <text>以本卦{{ chart.base.palace.name }}宫{{ chart.base.palace.element }}为准，{{ selected.kin_basis }}，取{{ selected.kin }}。</text>
        <text v-if="selected.role">本卦位列{{ chart.base.palace.stage }}。世应相隔三位，本位为{{ selected.role }}爻。</text>
        <text v-if="coins?.[selected.position - 1]">起卦三钱值 · {{ coins[selected.position - 1]?.join(' + ') }}</text>
        <view v-for="mark in selected.marks" :key="mark.label" class="stack">
          <text class="gold">{{ mark.label }} · {{ mark.detail }}</text>
          <text class="muted small">《{{ mark.source }}》</text>
        </view>
        <button class="link" @tap="detail = 'time'">查看本次月建、日辰与旬空</button>
        <button class="link" @tap="detail = 'method'">查看纳甲和六亲来源</button>
      </view>
      <view v-else-if="detail === 'focus'" class="stack">
        <text class="gold">{{ chart.focus.label }}{{ chart.focus.kin ? ' · ' + chart.focus.kin : '' }}</text>
        <text>{{ chart.focus.reason }}</text>
        <button v-for="line in candidates" :key="line.position" class="btn" @tap="inspectCandidate(line)">
          {{ line.name }} · {{ line.stem }}{{ line.branch }}{{ line.element }}<text v-if="line.role"> · {{ line.role }}</text>
        </button>
        <text class="muted small">参见《增删卜易·用神章》。这些是本卦的观察候选，供文化解读与对照。</text>
      </view>
      <view v-else-if="detail === 'time'" class="stack">
        <text>{{ chart.time.timezone }} · {{ clock(chart.time.local) }}</text>
        <text class="muted small">存档时刻 {{ clock(chart.time.utc) }}</text>
        <text class="gold">月建 {{ chart.time.month_pillar }} · 日辰 {{ chart.time.day_pillar }}</text>
        <text>旬空 {{ chart.time.void_branches.join('、') }}</text>
        <text>日界采用{{ chart.time.day_boundary === 'late_zi' ? '当地 23:00 子初换日' : '当地 00:00 换日' }}。月建按十二节的实际交接时刻切换。</text>
        <view v-for="term in chart.time.terms" :key="term.time" class="row">
          <text>{{ term.name }}</text><text>{{ clock(term.time) }}</text>
        </view>
        <text class="muted small">历法计算 · lunar-python {{ chart.calendar_version }}</text>
      </view>
      <view v-else class="stack">
        <text>规则版本 · {{ chart.version }}</text>
        <text>以八宫卦序定位世应，纳甲按上下卦各自的装支表。六亲按本卦宫五行推定。</text>
        <text>月破、日冲、六合与旬空分别显示触发条件。用神候选依据所选事项及本卦六亲列出。</text>
        <view v-for="source in chart.sources" :key="source.url" class="stack">
          <text class="gold">{{ source.title }}</text><text>{{ source.sections }}</text>
          <!-- #ifdef H5 -->
          <a class="link" :href="source.url" target="_blank" rel="noopener noreferrer">查看古籍底本</a>
          <!-- #endif -->
          <!-- #ifdef MP-WEIXIN -->
          <CopyButton :value="source.url" label="复制古籍底本链接" />
          <!-- #endif -->
        </view>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.liuyao-evidence { min-width: 0; margin: 8px 0; }
.liuyao-overview { padding: 14px 16px; background: #24162f; border-left: 2px solid #b99154; }
.liuyao-table {
  --liuyao-line-height: 3.75em;
  display: grid;
  grid-template-columns: 4.1em minmax(0, 1fr);
  gap: 4px;
  font-size: 14px;
  min-width: 0;
}
.liuyao-grid { display: grid; gap: 4px; }
.liuyao-grid.details { min-width: 420px; }
.liuyao-grid-head, .liuyao-row {
  display: grid; grid-template-columns: .65fr .9fr .7fr 1.7fr; gap: 8px;
  width: 100%; align-items: center; padding: 6px 10px; box-sizing: border-box;
  text-align: left; font-size: inherit; line-height: 1.4;
}
.liuyao-grid-head { height: 2.4em; color: #d4c0dc; }
.liuyao-row {
  height: var(--liuyao-line-height); margin: 0; color: #f6edf7;
  border: 1px solid #b28f544a; border-radius: 8px; background: #261b30;
}
.liuyao-name-cell { display: grid; grid-template-columns: 1fr; justify-items: center; padding-inline: 3px; }
.liuyao-row.moving, .liuyao-row:focus-visible { border-color: #cfac6a; }
.liuyao-line { display: flex; align-items: center; gap: 5px; }
.line-segment { flex: 1; height: 4px; border-radius: 2px; background: #d4b576; }
.liuyao-tags { display: flex; flex-wrap: wrap; gap: 4px; }
.mark { font-size: .8em; color: #ebd8ec; }
.role { color: #f5d58e; font-weight: 700; }
/* #ifdef H5 */
.liuyao-table-scroll :deep(.uni-scroll-view) { overscroll-behavior-x: contain; }
/* #endif */
</style>
