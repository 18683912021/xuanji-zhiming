<script setup lang="ts">
import { onMounted, ref } from 'vue'
import NavLink from '../../components/NavLink.vue'
import { destination } from '../../shared/navigation'
import { api, apiMessage, live } from '../../shared/api'
import LiuyaoEvidence from '../../features/divination/LiuyaoEvidence.vue'
import type { LiuyaoWireResult } from '../../features/divination/liuyao'

const example = ref<LiuyaoWireResult>()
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
      <text class="panel-head">《增删卜易》对照例盘</text>
      <text class="muted">用现代同月建、同日柱时刻复核「家人之贲」的排盘口径。</text>
      <LiuyaoEvidence v-if="example?.analysis" :chart="example.analysis" expanded />
      <text v-else-if="pending" class="muted">正在计算对照例盘…</text>
      <view v-else-if="error" class="stack"><text class="notice error">{{ error }}</text><button class="btn" @tap="load">重试读取例盘</button></view>
      <text v-else class="muted">连接服务后可查看例盘的纳甲和历法依据。</text>
      <NavLink class="btn" :to="destination('divination', 'liuyao')" mode="redirect">回到起卦</NavLink>
    </view>
  </view>
</template>
