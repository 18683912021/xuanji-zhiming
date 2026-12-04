<script setup lang="ts">
import { computed, ref } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import CoinToss from './CoinToss.vue'
import { useTimedMotion } from '../../shared/motionInterruption'
import { changed, isMoving, isYin, yaoLabels, yaoNames, type CastCoins, type LiuyaoResult, type Yao } from './liuyao'

const props = defineProps<{ lines: Yao[]; coins?: CastCoins; result?: LiuyaoResult; editable?: boolean; editing?: number }>()
const emit = defineEmits<{ edit: [index: number] }>()
const active = ref<number>()
const { playing, play, settle } = useTimedMotion(755)
const changedLines = computed(() => props.result?.changedHexagram ? changed(props.lines) : [])
const inspected = computed(() => active.value === undefined ? undefined : props.lines[active.value])
const rows = [...yaoNames].reverse().map((name, row) => ({ name, index: 5 - row }))

function inspectable(index: number) {
  return Boolean((props.result || props.editable) && props.lines[index] !== undefined)
}

function inspect(index: number) {
  if (!inspectable(index)) return
  if (props.result) active.value = index
  else emit('edit', index)
}

function label(index: number) {
  const value = props.lines[index]
  if (value === undefined) return '待录入'
  return value + ' · ' + yaoLabels[value] + (isMoving(value) ? ' · 动' : '')
}
</script>

<template>
  <view class="liuyao-board stack">
    <view v-if="result" class="hexagram-head">
      <view class="hexagram-label"><text class="muted small">本卦</text><text class="hexagram-name content-title">{{ result.hexagram }}</text></view>
      <view class="hexagram-label"><text class="muted small">{{ result.changedHexagram ? '变卦' : '无动爻' }}</text><text class="hexagram-name content-title">{{ result.changedHexagram || '静卦' }}</text></view>
    </view>
    <view class="hexagram-grid" :class="{ 'with-change': changedLines.length }">
      <view v-for="row in rows" :key="row.name" class="hexagram-row"
        :class="{ focused: row.index === editing, recorded: lines[row.index] !== undefined }"
        :role="inspectable(row.index) ? 'button' : undefined" :tabindex="inspectable(row.index) ? 0 : undefined"
        :aria-label="row.name + '，' + label(row.index)" :aria-haspopup="result && inspectable(row.index) ? 'dialog' : undefined"
        @tap="inspect(row.index)" @keydown.enter.prevent="inspect(row.index)" @keydown.space.prevent="inspect(row.index)">
        <text class="yao-position">{{ row.name }}</text>
        <view class="yao-shape" :class="{ yin: lines[row.index] !== undefined && isYin(lines[row.index]!), empty: lines[row.index] === undefined }" aria-hidden="true" />
        <view v-if="changedLines.length" class="yao-shape change" :class="{ yin: isYin(changedLines[row.index]!) }" aria-hidden="true" />
        <text class="yao-state">{{ label(row.index) }}</text>
        <text v-if="coins?.[row.index]" class="yao-coins small">{{ coins[row.index]!.join(' + ') }}</text>
      </view>
    </view>
    <text class="muted small">上爻在上，起卦从初爻向上记录。{{ result ? '点击一爻查看释义。' : editable ? '点击已录入的爻可修改。' : '' }}</text>
    <DetailDialog v-if="active !== undefined && inspected !== undefined" category="本卦爻象"
      :title="yaoNames[active] + ' · ' + yaoLabels[inspected]" return-label="返回卦象" @close="settle(); active = undefined">
      <view class="stack">
        <text class="gold">原始爻值 · {{ inspected }}</text>
        <text>{{ isYin(inspected) ? '阴爻以中间断开的两段表示。' : '阳爻以连续的一横表示。' }}</text>
        <text>{{ isMoving(inspected) ? '本爻为动爻，变卦中翻转为' + (isYin(inspected) ? '阳爻。' : '阴爻。') : '本爻为静爻，保持原来的阴阳。' }}</text>
        <template v-if="coins?.[active]">
          <CoinToss :faces="coins[active]" :moving="playing" />
          <text>本轮三枚钱 {{ coins[active]!.join(' + ') }} = {{ inspected }}。</text>
          <button class="btn" @tap="playing ? settle() : play()">{{ playing ? '跳过动画' : '回放本轮投钱' }}</button>
        </template>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.hexagram-head { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.hexagram-label { padding: 8px 12px; border: 1px solid #d6b66c4d; border-radius: 8px; background: #241731; }
.hexagram-name { display: block; color: #f5db9e; font: 650 23px/1.35 var(--serif); }
.hexagram-grid { --yao-columns: 1; display: grid; min-width: 0; gap: 5px; }
.hexagram-grid.with-change { --yao-columns: 2; }
.hexagram-row {
  /* Reserve the same space for “9 · 老阳 · 动” in every row, including unfilled rows. */
  display: grid; grid-template-columns: 2.15em repeat(var(--yao-columns), minmax(0, 1fr)) 6em; align-items: center;
  gap: 6px 9px; min-height: 39px; padding: 5px 7px; text-align: left;
  border: 1px solid #d6b66c30; border-radius: 6px; background: #181124bc;
  color: #f0eaf6; font-size: 13px; white-space: nowrap;
}
.yao-state { white-space: normal; font-variant-numeric: tabular-nums; }
.hexagram-row:not(.recorded) { color: #c5b6cf; }
.hexagram-row.focused, .hexagram-row:focus-visible { border-color: var(--gold); }
.yao-shape { display: block; height: 6px; background: #d6b66c; border-radius: 2px; }
.yao-shape.yin { background: linear-gradient(90deg, #d6b66c 42%, transparent 42%, transparent 58%, #d6b66c 58%); }
.yao-shape.change { opacity: .8; }
.yao-shape.empty { background: none; border-top: 1px dashed #b9afc986; }
.yao-coins { grid-column: 2 / -1; color: #d5c3df; }
</style>
