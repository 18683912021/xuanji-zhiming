<script setup lang="ts">
import type { CoinRound } from './liuyao'

defineProps<{ faces?: CoinRound | null; moving?: boolean }>()

let coinRoot = '/static/h5/liuyao/'
let coinExtension = '.webp'
// #ifdef MP-WEIXIN
coinRoot = '/pages/divination/static/liuyao/'
coinExtension = '.png'
// #endif
const obverse = coinRoot + 'casting-coin-obverse' + coinExtension
const reverse = coinRoot + 'casting-coin-reverse' + coinExtension
</script>

<template>
  <view class="coin-tray" :class="{ tossing: moving }" aria-hidden="true">
    <view v-for="(face, index) in faces || [0, 0, 0]" :key="index" class="coin-place" :class="'coin-place-' + index">
      <view class="coin-shadow" />
      <view class="coin-flight">
        <view class="coin-roll" :class="{ 'back-up': face === 3 }">
          <view class="coin-edge" />
          <view class="coin-side coin-front"><image :src="obverse" mode="aspectFit" /></view>
          <view class="coin-side coin-back"><image :src="reverse" mode="aspectFit" /></view>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.coin-tray { display:flex; justify-content:center; align-items:flex-end; gap:clamp(10px,4vw,26px); min-height:90px; padding:3px 8px 9px; }
.coin-place { --delay:0ms; --drift:-8px; --rest:0deg; --tilt:-11deg; position:relative; width:clamp(50px, 9vw, 66px); height:clamp(50px, 9vw, 66px); perspective:360px; }
.coin-place-1 { --delay:55ms; --drift:5px; --tilt:7deg; }
.coin-place-2 { --delay:110ms; --drift:10px; --tilt:-22deg; }
.coin-shadow { position:absolute; inset:77% 0 0; border-radius:50%; background:radial-gradient(ellipse,#090511c9,transparent 72%); }
.coin-flight,.coin-roll,.coin-side,.coin-edge { position:absolute; inset:0; border-radius:50%; }
.coin-flight,.coin-roll { transform-style:preserve-3d; }
.coin-roll { transform:rotateX(var(--rest)); }
.coin-roll.back-up { --rest:180deg; }
.coin-edge { inset:2%; border:1.5px solid #83663d; box-shadow:0 1px 0 #61492e; }
.coin-side { backface-visibility:hidden; -webkit-backface-visibility:hidden; transform:translateZ(1px); }
.coin-side image { display:block; width:100%; height:100%; transform:rotate(var(--tilt)); }
.coin-back { transform:rotateX(180deg) translateZ(1px); }
.tossing .coin-flight { animation:coin-arc 620ms cubic-bezier(.32,.03,.58,.98) var(--delay) both; }
.tossing .coin-roll { animation:coin-turn 620ms ease-out var(--delay) both; }
.tossing .coin-shadow { animation:coin-contact 620ms ease-out var(--delay) both; }
@keyframes coin-arc {
  0%,100% { transform:translate(0,0); } 33% { transform:translate(var(--drift),-33px); }
  65% { transform:translate(2px,1px); } 78% { transform:translate(1px,-6px); } 91% { transform:translate(0,0); }
}
@keyframes coin-turn {
  0% { transform:rotateX(0); } 60% { transform:rotateX(calc(var(--rest) + 682deg)) rotateZ(-9deg); }
  78% { transform:rotateX(calc(var(--rest) + 731deg)) rotateZ(3deg); } 100% { transform:rotateX(calc(var(--rest) + 720deg)); }
}
@keyframes coin-contact {
  0%,65%,100% { opacity:1; transform:scale(1); } 33% { opacity:.33; transform:scale(.59); } 78% { opacity:.71; transform:scale(.88); }
}
</style>
