<script setup lang="ts">
import { computed } from 'vue'
import NavLink from '../../components/NavLink.vue'
import type { Destination } from '../../shared/navigation'
import { beijingTime, benefits, benefitsIssue, refreshBenefits } from './benefits'

const props = defineProps<{ kind: 'ai' | 'report'; to: Destination; description: string }>()
const label = computed(() => props.kind === 'ai' ? 'AI' : '报告')
const quota = computed(() => benefits.value?.quotas[props.kind])
</script>

<template>
  <view class="allowance">
    <text v-if="quota" class="gold small">今日{{ label }}可用 {{ quota.remaining }} / {{ quota.limit }} 次</text>
    <text v-if="quota?.pending" class="muted small">生成中暂占 {{ quota.pending }} 次</text>
    <text v-if="benefits" class="muted small">北京时间 {{ beijingTime(benefits.reset_at) }} 恢复</text>
    <text class="muted small">{{ description }}</text>
    <button v-if="benefitsIssue" class="link" @tap="refreshBenefits">重试同步额度</button>
    <NavLink class="link" :to="to">额度明细</NavLink>
  </view>
</template>

<style scoped>
.allowance { display:flex; flex-wrap:wrap; align-items:center; gap:4px 12px; }
</style>
