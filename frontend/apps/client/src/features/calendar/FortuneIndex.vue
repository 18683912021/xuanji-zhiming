<script setup lang="ts">
import { ref, watch } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import { beijingStamp } from '../../shared/beijingTime'
import type { FortuneDimension, FortuneReferenceIndex } from './fortuneReference'

const props = defineProps<{ index: FortuneReferenceIndex }>()
const selected = ref<FortuneDimension>()
watch(() => props.index, () => { selected.value = undefined })
const bodyNames: Record<string, string> = {
  sun: '太阳', moon: '月亮', mercury: '水星', venus: '金星', mars: '火星', jupiter: '木星', saturn: '土星',
}
</script>

<template>
  <view class="fortune-index">
    <view class="index-overall">
      <view v-if="index.overall !== null" class="index-arc" aria-hidden="true">
        <view class="index-ring" :style="{ '--progress': index.overall * 1.8 + 'deg' }" />
      </view>
      <view class="index-total">
        <text class="muted small">参考指数</text>
        <text v-if="index.overall !== null" class="index-score">{{ index.overall }}<text class="small"> / 100</text></text>
        <template v-else>
          <text class="gold">{{ index.coverage ? '可读 ' + index.coverage + '/4 项' : '暂无法计算' }}</text>
          <text class="muted small">四项齐全时显示综合分</text>
        </template>
      </view>
    </view>
    <view class="index-dimensions" aria-label="运势维度">
      <button v-for="item in index.dimensions" :key="item.id" class="index-item" aria-haspopup="dialog"
        :aria-label="item.label + ' ' + (item.value ?? '待补资料') + '，查看依据'" @tap="selected = item">
        <text>{{ item.label }}</text>
        <view v-if="item.value !== null" class="index-track" aria-hidden="true">
          <view :style="{ width: item.value + '%' }" />
        </view>
        <text class="gold">{{ item.value === null ? '—' : item.value }}</text>
      </button>
    </view>
  </view>
  <DetailDialog v-if="selected" :title="selected.label + (selected.value === null ? '' : ' · ' + selected.value)"
    category="为什么这样读" return-label="返回运势" @close="selected = undefined">
    <view class="stack">
      <text v-if="selected.value !== null" class="panel-head">{{ selected.action }}</text>
      <text v-if="selected.reason" class="notice">{{ selected.reason }}</text>
      <text v-else-if="!selected.events.length">这段时间没有入选相位，参考指数为 50（平稳）。</text>
      <view v-for="event in selected.events" :key="event.id" class="stack index-evidence">
        <text class="gold">{{ event.label }}</text>
        <text v-if="event.local" class="muted small">{{ beijingStamp(event.local) }} 北京时间</text>
        <text class="muted small">{{ event.angle }}° · 权重 {{ event.weight.toFixed(2) }} · {{ event.angle === 0 ? '主题集中' : '角度权重 ' + event.angle_weight }}</text>
      </view>
      <text class="muted small">{{ index.source }} · {{ selected.bodies.map(body => bodyNames[body] || body).join('、') }}</text>
      <text class="muted small">{{ beijingStamp(index.start) }} 至 {{ beijingStamp(index.end) }}，结束时刻不计入。</text>
      <text class="muted small">{{ index.exact ? '取精确相位' : '容许度 ' + index.orb_limit + '°' }} · {{ index.version }}</text>
    </view>
  </DetailDialog>
</template>

<style scoped>
.fortune-index { display:grid; grid-template-columns:minmax(86px, .62fr) minmax(0,1.38fr); gap:12px; align-items:center; max-width:650px; }
.index-overall { position:relative; min-width:0; text-align:center; padding:10px 0; }
.index-arc { width:min(100%,118px); aspect-ratio:2 / 1; overflow:hidden; margin:auto auto -33px; }
.index-ring { width:100%; aspect-ratio:1; border-radius:50%; background:conic-gradient(from 270deg, #edc776 var(--progress), #6a536d var(--progress) 180deg, transparent 180deg 360deg); mask-image:radial-gradient(transparent 61%, #000 62%); }
.index-total { position:relative; display:grid; justify-items:center; line-height:1.4; padding-top:5px; }
.index-score { color:#ffe3a5; font:700 24px/1.1 var(--serif); }
.index-dimensions { display:grid; gap:4px; min-width:0; }
.index-item { display:grid; grid-template-columns:auto minmax(0,1fr) auto; align-items:center; gap:8px; width:100%; min-height:44px; padding:4px 8px; margin:0; border:1px solid #7a608376; border-radius:6px; background:#30213d; color:var(--text); font-size:14px; line-height:1.2; text-align:left; }
.index-track { height:6px; background:#5e4a66; border-radius:99px; overflow:hidden; }
.index-track > view, .index-track > uni-view { height:100%; background:#deba75; }
.index-evidence { border-bottom:1px solid var(--line); padding:6px 0; }
</style>
