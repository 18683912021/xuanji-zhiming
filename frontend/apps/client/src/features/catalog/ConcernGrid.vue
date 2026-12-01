<script setup lang="ts">
import ToolCard from '../../components/ToolCard.vue'
import NavLink from '../../components/NavLink.vue'
import { concernDestination, concerns } from './concerns'

defineProps<{ ids?: string[]; compact?: boolean }>()
</script>

<template>
  <view v-if="compact" class="concern-grid compact-concerns">
    <NavLink v-for="item in concerns.filter(({ id }) => !ids || ids.includes(id))" :key="item.id"
      class="chip concern-link" :to="concernDestination(item.id)"><text>{{ item.title }}</text></NavLink>
  </view>
  <view v-else class="concern-grid">
    <ToolCard v-for="item in concerns.filter(({ id }) => !ids || ids.includes(id))" :key="item.id"
      :title="item.title" :description="item.description" :glyph="item.glyph" :to="concernDestination(item.id)" plain />
  </view>
</template>

<style scoped>
.concern-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
.compact-concerns { grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 7px; }
.concern-link { display:grid; place-items:center; min-height:44px; margin:0; padding:5px; text-align:center; }
@media (max-width: 767px) {
  .concern-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .compact-concerns { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 7px; }
}
</style>
