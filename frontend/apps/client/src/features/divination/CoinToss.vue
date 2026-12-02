<script setup lang="ts">
import type { CoinRound } from './liuyao'

defineProps<{ faces?: CoinRound | null; moving?: boolean }>()
</script>

<template>
  <view class="coin-tray" :class="{ tossing: moving }" aria-hidden="true">
    <view v-for="(face, index) in faces || [0, 0, 0]" :key="index" class="coin-place" :class="'coin-place-' + index">
      <view class="coin-shadow" />
      <view class="coin-flight">
        <view class="coin-roll" :class="{ 'back-up': face === 3 }">
          <view class="coin-edge" />
          <view class="coin-side coin-front"><view class="coin-hole" /><text>{{ face ? '贰' : '·' }}</text></view>
          <view class="coin-side coin-back"><view class="coin-hole" /><text>叁</text></view>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.coin-tray { display:flex; justify-content:center; align-items:flex-end; gap:clamp(10px,4vw,26px); min-height:90px; padding:3px 8px 9px; }
.coin-place { --delay:0ms; --drift:-8px; --rest:0deg; position:relative; width:49px; height:49px; perspective:360px; }
.coin-place-1 { --delay:55ms; --drift:5px; }
.coin-place-2 { --delay:110ms; --drift:10px; }
.coin-shadow { position:absolute; inset:77% 0 0; border-radius:50%; background:radial-gradient(ellipse,#090511c9,transparent 72%); }
.coin-flight,.coin-roll,.coin-side,.coin-edge { position:absolute; inset:0; border-radius:50%; }
.coin-flight,.coin-roll { transform-style:preserve-3d; }
.coin-roll { transform:rotateX(var(--rest)); }
.coin-roll.back-up { --rest:180deg; }
.coin-edge { background:repeating-linear-gradient(90deg,#b08b51 0 2px,#76502e 2px 3px); box-shadow:0 2px 0 #684028; }
.coin-side { box-sizing:border-box; display:flex; align-items:center; justify-content:center; flex-direction:column; gap:1px;
  border:2px solid #ad8348; color:#402b1f; background:radial-gradient(circle at 31% 22%,#ffebaa,#d9ae66 58%,#947047);
  box-shadow:inset 0 0 0 2px #efd193,inset 0 0 0 3px #946b38; font:700 15px/1.05 var(--serif);
  backface-visibility:hidden; -webkit-backface-visibility:hidden; transform:translateZ(2px); }
.coin-back { color:#392c22; background:radial-gradient(circle at 35% 25%,#d9c78e,#aa9765 65%,#79653e); transform:rotateX(180deg) translateZ(2px); }
.coin-hole { width:8px; height:8px; border:1px solid #8d693c; background:#2c2030; box-shadow:1px 1px 0 #faf0ad; }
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
