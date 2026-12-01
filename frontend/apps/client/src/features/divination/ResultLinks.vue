<script setup lang="ts">
import { computed, watch } from 'vue'
import NavLink from '../../components/NavLink.vue'
import { identity, restoreIdentity } from '../../shared/api'
import { destination } from '../../shared/navigation'
import { loadReadingSummaries, readings } from './records'
import type { ResultOrigin } from './resultSummary'

const props = defineProps<{ from: ResultOrigin }>()
defineEmits<{ leaving: [] }>()
const entries = computed(() => ([{ kind: 'tarot', name: '塔罗' }, { kind: 'astro', name: '西洋本命盘' }] as const).map(entry => {
  const reading = readings.state.value.find(item => item.kind === entry.kind)
  return {
    kind: entry.kind, label: reading ? `回看${entry.name}` : `查看${entry.name}示例`,
    to: destination('account', 'result', reading ? { id: reading.id, from: props.from } : { sample: entry.kind, from: props.from }),
  }
}))

void restoreIdentity()
watch(() => identity.value?.id, id => {
  if (id) void Promise.allSettled(['tarot', 'astro'].map(kind => loadReadingSummaries({ kind, limit: 1 })))
}, { immediate: true })
</script>

<template>
  <view class="actions reading-result-links">
    <NavLink v-for="entry in entries" :key="entry.kind" class="btn reading-result-link" :to="entry.to"
      @tap="$emit('leaving')" @click="$emit('leaving')">{{ entry.label }}</NavLink>
  </view>
</template>
