<script setup lang="ts">
import { computed, ref } from 'vue'
import { natalAtlas } from './astroKnowledge'

const props = defineProps<{ terms: (string | null | undefined)[] }>()
const atlas = new Map(natalAtlas.flatMap(group => group.rows.map(term => [term.id, term] as const)))
const entries = computed(() => [...new Set(props.terms)].flatMap(id => id && atlas.has(id) ? [atlas.get(id)!] : []))
const open = ref('')
const current = computed(() => entries.value.find(term => term.id === open.value))
</script>

<template>
  <view v-if="entries.length" class="stack astro-terms">
    <view class="chips">
      <button v-for="term in entries" :key="term.id" class="chip" :aria-expanded="open === term.id"
        @tap="open = open === term.id ? '' : term.id">{{ term.title }}</button>
    </view>
    <view v-if="current" class="stack astro-term">
      <text>{{ current.body }}</text>
      <button class="link" @tap="open = ''">收起释义</button>
    </view>
  </view>
</template>

<style scoped>
.astro-terms .chip { min-height: 36px; }
.astro-term { padding: 9px; border-left: 2px solid var(--gilt-edge); }
.astro-term .link { justify-self: start; }
</style>
