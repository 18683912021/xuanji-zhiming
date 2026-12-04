<script setup lang="ts">
import { entryNumber } from '../../shared/readingText'
import StudioObject from '../../components/StudioObject.vue'

defineProps<{ text?: string; previousText?: string; turning?: boolean; entryId?: string; version?: string }>()
</script>

<template>
  <view class="answer-book" :class="{ turning }">
    <view class="book-art" aria-hidden="true"><StudioObject name="volume" /></view>
    <view class="book-spread">
      <view class="book-left" aria-hidden="true" />
      <view class="answer-paper">
        <view class="book-ink" :aria-hidden="turning">
          <text v-if="text" class="answer-text">{{ text }}</text>
          <text v-else class="answer-empty">默念问题，翻开一页。</text>
          <text v-if="text && entryNumber(entryId)" class="answer-number">{{ entryNumber(entryId) }}</text>
        </view>
      </view>
      <view v-if="turning" class="book-leaf" aria-hidden="true">
        <view class="book-face leaf-front"><text class="old-ink">{{ previousText || '默念问题，翻开一页。' }}</text></view>
        <view class="book-face leaf-back" />
      </view>
      <view class="book-spine" aria-hidden="true" />
    </view>
    <text v-if="turning" class="sr-only" role="status">正在翻页…</text>
  </view>
</template>

<style scoped>
.answer-book { --spine:39%; position:relative; isolation:isolate; overflow:hidden; padding:10px 10px 15px; border:1px solid #b89560; border-radius:8px 13px 12px 8px;
  background:linear-gradient(125deg,#513146,#332334 47%,#623f37); box-shadow:0 10px 22px #0a051675; }
.book-art { position:absolute; inset:0; z-index:-1; }
.book-spread { position:relative; display:grid; grid-template-columns:var(--spine) minmax(0,1fr); min-height:171px; perspective:850px;
  box-shadow:1px 2px 0 #a38662,1px 4px 0 #e2c89b,2px 6px 0 #926e49; border-radius:7px; }
.book-left { border-radius:7px 0 0 4px; background:linear-gradient(90deg,#edd8b999,#f8e9cba8 75%,#aa8d6cb8); }
.answer-paper,.book-face { border-radius:0 6px 6px 0; color:#382531; background:linear-gradient(95deg,#cbb28c,#f0dfbe 14%,#f8e6c5 80%,#e9d2a9); }
.answer-paper { display:grid; align-content:center; padding:18px 10px 17px 13px; }
.book-ink { display:grid; gap:8px; text-align:center; overflow-wrap:anywhere; }
.answer-text,.old-ink { font:650 clamp(20px,2.2vw,31px)/1.45 var(--serif); }
.answer-empty { font:550 16px/1.6 var(--serif); }
.answer-number { color:#594132; font-size:12px; line-height:1.4; }
.sr-only { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); }
.book-spine { position:absolute; z-index:3; top:0; bottom:0; left:var(--spine); width:8px; margin-left:-4px; pointer-events:none; background:linear-gradient(90deg,transparent,#70543ba3 44%,#f8e8c887 63%,transparent); }
.book-leaf { position:absolute; z-index:2; inset:0 0 0 var(--spine); transform-origin:left center; transform-style:preserve-3d; animation:turn-leaf 730ms cubic-bezier(.35,.04,.25,1) both; }
.book-face { position:absolute; inset:0; display:grid; place-content:center; padding:10px; text-align:center; overflow:hidden; backface-visibility:hidden; -webkit-backface-visibility:hidden; }
.leaf-front { transform:translateZ(1px); box-shadow:3px 0 5px #704b343a; }
.leaf-back { transform:rotateY(180deg) translateZ(1px); background:linear-gradient(92deg,#d3bb92,#f2deba 28%,#ead0a4); box-shadow:-3px 2px 8px #5a391f47; }
.leaf-front::after,.leaf-back::after { content:''; position:absolute; inset:0; background:linear-gradient(90deg,transparent,#88664666 63%,transparent); animation:page-curve 730ms both; }
.turning .book-ink { animation:new-ink 730ms both; }
@keyframes turn-leaf { 0%,9% { transform:rotateY(0) skewY(0); } 36% { transform:rotateY(-54deg) skewY(-2deg); } 63% { transform:rotateY(-116deg) skewY(-3deg); } 94%,100% { transform:rotateY(-179deg) skewY(0); } }
@keyframes page-curve { 0%,100% { opacity:0; } 48% { opacity:1; } }
@keyframes new-ink { 0%,84% { opacity:0; } 97%,100% { opacity:1; } }
@media(min-width:768px) { .answer-book { --spine:46%; padding:13px 16px 19px; } .book-spread { min-height:195px; } .answer-paper { padding:20px 16px; } }
</style>
