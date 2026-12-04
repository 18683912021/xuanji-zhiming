<script setup lang="ts">
import { computed } from 'vue'
import NavLink from '../../components/NavLink.vue'
import type { Destination } from '../../shared/navigation'
import { beijingTime, benefits, benefitsIssue, quotaStatus, refreshBenefits, type QuotaKind } from './benefits'

const props = defineProps<{ kind: QuotaKind; to: Destination; description: string; reportPolish?: boolean }>()
const label = computed(() => ({ ai: '对话', report: '报告', deep: '深度解读' })[props.kind])
const quota = computed(() => benefits.value?.quotas[props.kind])
const state = computed(() => quotaStatus(benefits.value, props.kind))
</script>

<template>
  <view class="allowance">
    <text v-if="benefitsIssue" class="muted small" role="status">暂时无法同步{{ label }}额度</text>
    <text v-else-if="benefits?.unlimited" class="gold small">管理员权益 · 不限次</text>
    <template v-else-if="quota">
      <text class="gold small" role="status">{{ quota.remaining ? `今日${label}可用 ${quota.remaining} / ${quota.limit} 次`
        : state === 'exhausted' ? `今日${label}额度已用完` : `剩余${label}次数正在暂占` }}</text>
      <text v-if="quota.pending" class="muted small">生成中暂占 {{ quota.pending }} 次</text>
      <text v-if="reportPolish && benefits?.polish_credits" class="gold small">已购精修可用 {{ benefits.polish_credits }} 次</text>
      <text class="muted small">北京时间 {{ beijingTime(benefits?.reset_at) }} 恢复</text>
    </template>
    <text class="muted small">{{ description }}</text>
    <button v-if="benefitsIssue" class="link" @tap="refreshBenefits">重试同步额度</button>
    <NavLink class="link" :to="to">额度明细</NavLink>
  </view>
</template>

<style scoped>
.allowance { display:flex; flex-wrap:wrap; align-items:center; gap:4px 12px; }
</style>
