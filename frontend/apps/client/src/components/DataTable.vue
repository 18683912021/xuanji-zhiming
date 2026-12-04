<script setup lang="ts">
import ScrollRegion from './ScrollRegion.vue'
defineProps<{ headings: string[]; rows: (string | number)[][]; label?: string }>()
defineOptions({ options: { virtualHost: true } })
</script>
<template>
  <ScrollRegion axis="x" class="table-scroll" :label="label || headings.join('、')">
    <view class="table-row table-header"
      ><text v-for="(column, index) in headings" :key="index" class="table-cell gold">{{
        column
      }}</text></view
    >
    <view v-for="(row, index) in rows" :key="index" class="table-row"
      ><text v-for="(cell, column) in row" :key="column" class="table-cell">{{ cell }}</text></view
    >
  </ScrollRegion>
</template>
