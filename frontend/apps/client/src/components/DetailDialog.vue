<script setup lang="ts">
// #ifdef H5
import WebModalLayer from './WebModalLayer.vue'
// #endif
defineProps<{ title: string; category: string; returnLabel: string }>()
defineEmits<{ close: [] }>()
</script>

<template>
  <!-- #ifdef MP-WEIXIN -->
  <root-portal>
  <!-- #endif -->
  <!-- #ifdef H5 -->
  <WebModalLayer :label="title" @close="$emit('close')">
  <!-- #endif -->
    <view class="detail-overlay">
      <view class="detail-scrim" aria-hidden="true" @tap="$emit('close')" @touchmove.stop.prevent />
      <view class="detail-surface" role="dialog" aria-modal="true" :aria-label="title">
        <view class="detail-head">
          <view><text class="detail-category">{{ category }}</text><text class="detail-title">{{ title }}</text></view>
          <button class="detail-close" role="button" tabindex="0" @keydown.enter.prevent="$emit('close')" @keydown.space.prevent="$emit('close')" aria-label="关闭详情" @tap="$emit('close')">×</button>
        </view>
        <scroll-view scroll-y class="detail-scroll"><view class="detail-content"><slot /></view></scroll-view>
        <view class="detail-foot"><button class="detail-return" role="button" tabindex="0" @keydown.enter.prevent="$emit('close')" @keydown.space.prevent="$emit('close')" @tap="$emit('close')">{{ returnLabel }}</button></view>
      </view>
    </view>
  <!-- #ifdef H5 -->
  </WebModalLayer>
  <!-- #endif -->
  <!-- #ifdef MP-WEIXIN -->
  </root-portal>
  <!-- #endif -->
</template>

<style scoped>
.detail-overlay { position: fixed; inset: 0; z-index: 2000; display: flex; align-items: center; justify-content: center; padding: 18px; box-sizing: border-box; }
.detail-scrim { position: absolute; inset: 0; background: #100a19b8; }
.detail-surface { position: relative; display: flex; flex-direction: column; width: min(590px,100%); max-height: 88vh; overflow: hidden; color: #f1e8f3; background: radial-gradient(ellipse at 12% 0%,#58405b,#2b1c36 55%,#201528); border: 1px solid #bc975f; border-radius: 16px; box-shadow: inset 0 1px #f5dbac82, 0 18px 80px #090410a8; text-align: left; }
.detail-head { display: flex; flex: none; align-items: center; justify-content: space-between; gap: 12px; margin: 0 24px; padding: 18px 0 14px; border-bottom: 1px solid #a68a5e61; }
.detail-category,.detail-title { display: block; }
.detail-category { color: #dfc28b; font-size: 13px; }
.detail-title { color: #ffebc9; font: 600 28px/1.4 var(--serif); text-shadow: 0 2px 4px #130919; }
.detail-close,.detail-return { color: #fae2b2; border: 1px solid #bb9968; background: #261b30; margin: 0; }
.detail-close { width: 44px; height: 44px; padding: 0; border-radius: 50%; line-height: 40px; font-size: 28px; }
.detail-scroll { min-height: 0; max-height: 65vh; overscroll-behavior: contain; }
.detail-content { padding: 22px 24px; }
.detail-foot { display: none; }
@media (max-width: 767px) {
  .detail-overlay { padding: 0; align-items: flex-end; }
  .detail-surface { width: 100%; max-height: 86vh; border-radius: 20px 20px 0 0; }
  .detail-head { margin: 0 18px; padding: 14px 0 10px; }
  .detail-title { font-size: 24px; }
  .detail-content { padding: 16px 18px; }
  .detail-scroll { max-height: 54vh; }
  .detail-foot { display: block; padding: 10px 18px calc(12px + env(safe-area-inset-bottom)); border-top: 1px solid #a38a5c45; }
  .detail-return { width: 100%; min-height: 44px; border-radius: 8px; color: #2b1c27; background: linear-gradient(115deg,#c6a068,#eed5a3 48%,#c5a16e); font: 600 16px/42px var(--serif); }
}
</style>
