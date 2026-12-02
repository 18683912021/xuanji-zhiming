<script setup lang="ts">
import StudioObject from '../../components/StudioObject.vue'

defineProps<{ landed?: boolean; playing?: boolean; number?: string }>()
const sticks = [
  { x:25, y:25, angle:-12 }, { x:33, y:18, angle:-6 }, { x:39, y:23, angle:-3 }, { x:44, y:13, angle:2 },
  { x:52, y:22, angle:4 }, { x:58, y:16, angle:8 }, { x:65, y:22, angle:11 }, { x:71, y:25, angle:14 },
]
</script>

<template>
  <view class="oracle-model" :class="{landed,playing}">
    <view class="contact-shadow" />
    <view class="vessel-assembly">
      <view class="vessel-back"><StudioObject name="vessel" /></view>
      <view class="vessel-mouth" />
      <view v-for="(stick,i) in sticks" :key="i" class="bamboo-stick" :style="{
        left:stick.x + '%',top:stick.y + '%','--lean':stick.angle + 'deg','--lag':(i % 4) * 26 + 'ms' }" />
      <view class="winning-stick"><text v-if="number" class="stick-number">{{ number }}</text></view>
      <view class="vessel-front"><StudioObject name="vessel" /></view>
    </view>
    <view v-if="landed || playing" class="landed-shadow" />
  </view>
</template>

<style scoped>
.oracle-model { position:relative; isolation:isolate; width:166px; height:218px; margin:auto; --stick-fill:linear-gradient(90deg,#80512f 0%,#d6a466 23%,#e3c295 58%,#a57243 100%); }
.vessel-assembly { position:absolute; inset:0; transform-origin:50% 93%; }
.contact-shadow { position:absolute; left:14%; top:89%; width:76%; height:9%; border-radius:50%; background:radial-gradient(ellipse,#100912b8,transparent 69%); }
.vessel-back,.vessel-front { position:absolute; left:13%; top:42%; width:74%; height:52%; }
.vessel-back { z-index:0; border-radius:45% 45% 35% 35% / 12% 12% 8% 8%; background:linear-gradient(90deg,#8e633b,#be945b 48%,#5c3c2a); }
.vessel-mouth { position:absolute; left:17%; top:44%; width:66%; height:7%; background:#291c1c; border-radius:50%; }
.bamboo-stick,.winning-stick { position:absolute; width:5%; height:45%; z-index:2; transform-origin:50% 90%; transform:rotate(var(--lean,0deg)); border-radius:55% 40% 12% 12% / 4% 4% 2% 2%; background:var(--stick-fill); border-top:2px solid #f6deab; box-shadow:inset 1px 0 #e6bd87; }
.winning-stick { left:48%; top:14%; height:52%; width:7%; border-top:4px solid #ac4f3b; }
.vessel-front { z-index:3; clip-path:polygon(0 8%,5% 10%,12% 14%,24% 17%,41% 19%,59% 19%,76% 17%,88% 14%,97% 10%,100% 8%,100% 100%,0 100%); }
 .vessel-front { border-radius:6% 6% 38% 38% / 7% 7% 9% 9%; background:linear-gradient(90deg,#845734,#d0a263 45%,#765136); }
.landed .winning-stick { z-index:5; transform:translate(-290%,56%) rotate(74deg); }
.stick-number { opacity:0; }
.landed .stick-number { opacity:1; }
.landed-shadow { position:absolute; z-index:-1; bottom:6%; left:32%; width:61%; height:3%; background:#140c16a6; border-radius:50%; transform:rotate(-12deg); }
.playing .landed-shadow { animation:slip-shadow 1400ms both; }
.playing .contact-shadow { animation:ground-pressure 1150ms ease-out both; }
.playing .vessel-assembly { animation:rock-vessel 1150ms ease-in-out both; }
.playing .bamboo-stick { animation:knock-stick 850ms ease-in-out var(--lag) both; }
.playing .winning-stick { animation:draw-stick 1400ms cubic-bezier(.36,.04,.26,1) both; }
.playing .stick-number { animation:read-number 1400ms linear both; }
@keyframes rock-vessel {
  0%,100% { transform:rotate(0); } 12% { transform:rotate(-4deg); } 24% {transform:rotate(9deg);}
  38% {transform:rotate(-12deg);} 51% {transform:rotate(7deg);} 64% {transform:rotate(-5deg);} 78% {transform:rotate(2deg);}
}
@keyframes ground-pressure {
  0%,100% {transform:translateX(0) scaleX(1);} 26%,54% {transform:translateX(5%) scaleX(.86);}
  40%,68% {transform:translateX(-4%) scaleX(.91);}
}
@keyframes knock-stick {
  0%,100% {transform:rotate(var(--lean));} 24% {transform:translateY(3%) rotate(calc(var(--lean) - 7deg));}
  41% {transform:translateY(-6%) rotate(calc(var(--lean) + 10deg));}
  58% {transform:translateY(2%) rotate(calc(var(--lean) - 5deg));} 76% {transform:translateY(-3%) rotate(calc(var(--lean) + 4deg));}
}
@keyframes draw-stick {
  0%,38% {transform:translate(0,0) rotate(0);z-index:2;}
  46% {transform:translate(0,-9%) rotate(-4deg);z-index:2;}
  55% {transform:translate(8%,-34%) rotate(3deg);z-index:2;}
  62% {transform:translate(29%,-62%) rotate(12deg);z-index:2;}
  63% {z-index:5;} 69% {transform:translate(58%,-64%) rotate(36deg);z-index:5;}
  80% {transform:translate(-265%,58%) rotate(77deg);z-index:5;}
  84% {transform:translate(-282%,52%) rotate(71deg);z-index:5;}
  89%,100% {transform:translate(-290%,56%) rotate(74deg);z-index:5;}
}
@keyframes slip-shadow { 0%,59% {opacity:0; transform:translate(0,-18px) scale(.45);}
  70% {opacity:.26;transform:translate(15%,-12px) rotate(-18deg) scale(.74);}
  87%,100% {opacity:1;transform:rotate(-12deg);} }
@keyframes read-number {0%,83%{opacity:0;}100%{opacity:1;}}

.stick-number { display:block; padding:4px 0; font-size:9px; color:#3d201c; writing-mode:vertical-rl; }
@media(max-width:767px){.oracle-model{width:115px;height:154px;}}
</style>
