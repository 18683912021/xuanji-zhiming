<script setup lang="ts">
import ToolCard from '../../components/ToolCard.vue'
import { concernDestination, concerns } from './concerns'

defineProps<{ ids?: string[] }>()
</script>

<template>
  <view class="concern-grid">
    <ToolCard v-for="item in concerns.filter(({ id }) => !ids || ids.includes(id))" :key="item.id"
      :title="item.title" :description="item.description" :glyph="item.glyph" :to="concernDestination(item.id)" plain />
  </view>
</template>

<style scoped>
.concern-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
@media (max-width: 767px) {
  .concern-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
}
</style>
