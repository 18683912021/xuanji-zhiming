<script setup lang="ts">
import { computed, ref, watch } from 'vue'

defineOptions({ options: { virtualHost: true } })
const props = defineProps<{ name?: string; glyph?: string }>()
const actions: Record<string, string> = {
  calendar: 'today',
  personal: 'chart',
  pair: 'match',
  draw: 'tarot',
  write: 'note',
  settings: 'settings',
}
const glyphs: Record<string, string> = {
  '☯': 'bazi',
  '✧': 'draw',
  '䷀': 'liuyao',
  籤: 'oracle',
  '♈': 'zodiac',
  '♈︎': 'zodiac',
  '☾': 'calendar',
  '☽': 'dream',
  '⊙': 'personal',
  '✦': 'ai',
  '⋇': 'mansion',
  '◇': 'explore',
  '◎': 'pair',
  '❋': 'pair',
  '♡': 'heart',
  '♧': 'heart',
  '⚄': 'dice',
  '▤': 'book',
  '☼': 'calendar',
  '✹': 'home',
  掌: 'hand',
  相: 'face',
  '▦': 'test',
  '▧': 'write',
  '▱': 'write',
  '⚙': 'settings',
  '☆': 'home',
}
let directory = '/static/h5/icons/'
let extension = '.webp'
// #ifdef MP-WEIXIN
directory = '/static/mp-weixin/icons/'
extension = '.png'
// #endif
const icon = computed(() => props.name || glyphs[props.glyph || ''] || 'home')
const path = computed(() => directory + (actions[icon.value] || icon.value) + extension)
const failed = ref(false)
watch(path, () => { failed.value = false })
const marks: Record<string, string> = { home:'⌂', chart:'◎', explore:'◇', user:'人', menu:'☰', seal:'玄', today:'☼', note:'▤', settings:'⚙' }
const fallback = computed(() => props.glyph || marks[icon.value] || '✦')
</script>

<template>
  <text v-if="failed" class="app-icon icon-fallback" aria-hidden="true">{{ fallback }}</text>
  <image v-else :key="path" class="app-icon" :src="path" mode="aspectFit" aria-hidden="true" alt="" @error="failed = true" />
</template>

<style scoped>
.icon-fallback { display:inline-grid; place-items:center; color:var(--gold); line-height:1; font-family:var(--serif); }
</style>
