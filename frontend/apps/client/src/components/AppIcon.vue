<script setup lang="ts">
import { computed } from 'vue'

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
const path = computed(() => {
  const icon = props.name || glyphs[props.glyph || ''] || 'home'
  return directory + (actions[icon] || icon) + extension
})
</script>

<template>
  <image class="app-icon" :src="path" mode="aspectFit" aria-hidden="true" alt="" />
</template>
