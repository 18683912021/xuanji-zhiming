<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { back, destination } from '../../shared/navigation'
import { api, apiMessage, live } from '../../shared/api'
import LiuyaoEvidence from '../../features/divination/LiuyaoEvidence.vue'
import LiuyaoBoard from '../../features/divination/LiuyaoBoard.vue'
import { basicLiuyao, type LiuyaoWireResult, type Yao } from '../../features/divination/liuyao'

const example = ref<LiuyaoWireResult>()
const lines: Yao[] = [7, 8, 7, 8, 9, 7]
const basic = basicLiuyao(lines)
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
      <text class="muted">用现代同月建、同日柱时刻复核「家人之贲」的排盘口径。</text>
      <LiuyaoBoard v-if="!example?.analysis" :lines="lines" :result="basic" />
      <LiuyaoEvidence v-if="example?.analysis" :chart="example.analysis" expanded />
      <text v-else-if="pending" class="muted">正在计算对照例盘…</text>
      <view v-else-if="error" class="stack"><text class="notice error">{{ error }}</text><button class="btn" @tap="load">重试读取例盘</button></view>
      <text v-else class="muted">连接服务后可查看例盘的纳甲和历法依据。</text>
      <button class="btn" @tap="back(destination('divination', 'liuyao'))">回到起卦</button>
    </view>
  </view>
</template>
