<script setup lang="ts">
defineProps<{ text?: string; turning?: boolean; entryId?: string; version?: string }>()
</script>

<template>
  <view class="answer-book" :class="{ turning }">
    <view class="answer-paper">
      <text v-if="text && !turning" class="answer-text">{{ text }}</text>
      <text v-else class="answer-empty">{{ turning ? '正在翻页…' : '默念问题，翻开一页。' }}</text>
      <text v-if="text && !turning && (entryId || version)" class="answer-number">
        {{ [entryId?.toUpperCase(), version].filter(Boolean).join(' · ') }}
      </text>
    </view>
  </view>
</template>

<style scoped>
.answer-book { padding: 8px 13px 11px 20px; border: 1px solid #cdaa67; border-radius: 12px 8px 8px 12px;
  background: linear-gradient(90deg, #261725, #75533a 3%, #2b1928 6%, #251527 94%, #5b3e33);
  box-shadow: 0 14px 28px #090510ac, inset 0 0 0 2px #f5ce8644; perspective: 800px; }
.answer-paper { display: grid; place-content: center; gap: 8px; min-height: 150px; padding: 20px 15px;
  background: radial-gradient(ellipse at 82% 30%, #ffebb3, transparent 73%), linear-gradient(90deg, #bea17b, #ecd7a1 12%, #f3dfac 86%, #d5b879);
  color: #34212f; border: 1px solid #ab804e; border-radius: 3px 7px 7px 3px; text-align: center;
  box-shadow: 3px 4px 0 #b29366, 5px 7px 0 #856540; transform-origin: left; overflow-wrap: anywhere; }
.answer-text { font: 650 clamp(23px, 3vw, 35px)/1.5 var(--serif); }
.answer-empty { font: 550 17px/1.5 var(--serif); }
.answer-number { font-size: 12px; color: #594536; }
.turning .answer-paper { animation: answer-turn 410ms ease-out both; }
@keyframes answer-turn { from { transform: rotateY(-68deg); opacity: .55; } to { transform: rotateY(0); opacity: 1; } }
</style>
