<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { back, destination } from '../../shared/navigation'
import { api, apiMessage, live } from '../../shared/api'
import InterpretationPanel from '../../features/divination/InterpretationPanel.vue'
import type { Reading } from '../../features/divination/records'
import LiuyaoEvidence from '../../features/divination/LiuyaoEvidence.vue'
import LiuyaoBoard from '../../features/divination/LiuyaoBoard.vue'
import { basicLiuyao, type LiuyaoWireResult, type Yao } from '../../features/divination/liuyao'

const example = ref<LiuyaoWireResult>()
const lines: Yao[] = [7, 8, 7, 8, 9, 7]
const basic = basicLiuyao(lines)
const table = ref(false)
const reading = computed<Reading>(() => ({
  id: 'example:liuyao', kind: 'liuyao', title: '公开示例 · 家人之贲', topic: '一笔共同开支怎样跟进？',
  castContext: { topic: 'money' }, summary: '家人之贲，五爻动。', sections: [], lines,
  liuyao: { ...basic, analysis: example.value?.analysis }, version: example.value?.analysis?.version || '六值基础卦',
  createdAt: '', date: '', note: '', saved: false,
}))
const pending = ref(live)
const error = ref('')
async function load() {
  if (!live) return
  pending.value = true
  error.value = ''
  try { example.value = await api<LiuyaoWireResult>('/readings/liuyao/example') }
  catch (cause) { error.value = apiMessage(cause) }
  finally { pending.value = false }
}
onMounted(load)
</script>

<template>
  <view class="content-width stack">
    <view class="panel stack">
      <text class="gold small">公开示例 · 《增删卜易》</text>
      <text class="panel-head">家人之贲</text>
      <text class="muted">示例问题 · 一笔共同开支怎样跟进？</text>
      <InterpretationPanel :reading="reading" example label="看这个动爻与共同开支的关系" />
      <button class="link" :aria-expanded="table" @tap="table = !table">{{ table ? '收起原始卦表' : '核对六爻、纳甲与历法原表' }}</button>
      <view v-if="table" class="stack">
      <text class="muted">用现代同月建、同日柱时刻复核「家人之贲」的排盘口径。</text>
      <LiuyaoBoard v-if="!example?.analysis" :lines="lines" :result="basic" />
      <LiuyaoEvidence v-if="example?.analysis" :chart="example.analysis" expanded />
      <text v-else-if="pending" class="muted">正在计算对照例盘…</text>
      <view v-else-if="error" class="stack"><text class="notice error">{{ error }}</text><button class="btn" @tap="load">重试读取例盘</button></view>
      <text v-else class="muted">连接服务后可查看例盘的纳甲和历法依据。</text>
      </view>
      <button class="btn" @tap="back(destination('divination', 'liuyao'))">回到起卦</button>
    </view>
  </view>
</template>
