<script setup lang="ts">
import StudioObject from '../../components/StudioObject.vue'
import { computed, ref } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import { diceFaces, diceLabels, type DiceReading } from './lightDraw'

const props = defineProps<{ result?: DiceReading; moving?: boolean }>()
const faces = computed(() => props.result ? diceFaces(props.result) : [])
const selected = ref<number>()
const face = computed(() => selected.value === undefined ? undefined : faces.value[selected.value])
</script>

<template>
  <view class="dice-board" :class="{ tumbling: moving }">
    <view v-for="(side, index) in diceLabels" :key="side.die" class="die-column">
      <button class="die-control" :class="['die-tone-' + index, { 'die-unavailable': moving || !faces[index] }]"
        role="button" :tabindex="!moving && faces[index] ? 0 : -1"
        :disabled="moving || !faces[index]" :aria-haspopup="!moving && faces[index] ? 'dialog' : undefined" :aria-label="side.die + ' · ' + (moving ? '正在落定' : faces[index]?.label || '待揭晓')"
        @tap="selected = index" @keydown.enter.prevent="selected = index" @keydown.space.prevent="selected = index">
        <view class="die-place" aria-hidden="true">
          <view class="die-shadow" />
          <view class="die-body"><view class="die-shape"><view class="die-art"><StudioObject name="die" /></view><text class="die-mark">{{ faces[index]?.mark || '·' }}</text></view></view>
        </view>
        <text class="die-title">{{ side.die }}</text>
        <text class="die-label">{{ moving ? '正在落定' : faces[index]?.label || '待揭晓' }}</text>
      </button>
      <text v-if="faces[index] && !moving" class="die-lens">{{ side.lens }}</text>
    </view>
    <DetailDialog v-if="face && selected !== undefined" :title="face.label" :category="diceLabels[selected]!.die + ' · ' + diceLabels[selected]!.lens"
      return-label="返回三枚星骰" @close="selected = undefined">
      <view class="stack">
        <text>{{ face.meaning }}</text>
        <text v-if="result?.mappingVersion" class="muted small">映射版本 {{ result.mappingVersion }}</text>
        <text v-else class="muted small">旧记录保留本次骰面，释义来自当前词条。</text>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.dice-board { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 7px; align-items: start; }
.die-column { min-width: 0; text-align: center; }
.die-control {
  --die-light:#f6d790; --die-mid:#75513f; --die-dark:#302035; --lag:0ms; --roll:-234deg; --drift:-9px;
  display: grid; justify-items: center; gap: 2px; width: 100%; min-height: 124px; padding: 6px 1px;
  border: 1px solid #f0dc963b; border-radius: 9px; background: #170f22; color: #f4e5f4;
}
.die-tone-1 { --die-light:#e7bffa; --die-mid:#674482; --die-dark:#2c1d43; --lag:65ms; --roll:173deg; --drift:6px; }
.die-tone-2 { --die-light:#b9e6db; --die-mid:#3c6a69; --die-dark:#172d3d; --lag:135ms; --roll:-132deg; --drift:10px; }
.die-control.die-unavailable {
  opacity:1;
  background:#20152b;
  color:#eee1f1;
  border-color:#b494bc80;
  cursor:default;
}
.die-unavailable .die-label { color:#eee1f1; }
.die-control:focus-visible, .die-control:not(:disabled):hover { border-color: var(--die-light); }
.die-place { position:relative; width:clamp(42px,13vw,80px); aspect-ratio:1; margin:18px 0 4px; perspective:280px; }
.die-shadow { position:absolute; inset:83% 3% -2%; border-radius:50%; background:radial-gradient(ellipse,#07040be0,transparent 73%); }
.die-body,.die-shape { position:absolute; inset:0; }
.die-shape {
  display:grid; place-items:center;
  clip-path: polygon(50% 0, 91% 22%, 100% 63%, 72% 100%, 28% 100%, 0 63%, 9% 22%);
  background: conic-gradient(from -30deg, var(--die-mid), var(--die-dark), var(--die-mid), var(--die-light), var(--die-mid));
  color: var(--die-light); font: 700 clamp(21px, 5vw, 34px)/1 var(--serif); text-shadow: 0 2px 3px #100b1c;
}
.die-title, .die-lens { color: #cfb9d8; font-size: 12px; }
.die-label { font-weight: 650; overflow-wrap: anywhere; }
.die-lens { display: block; margin: 6px 0; }
.tumbling .die-body { animation:die-drop 665ms ease-out var(--lag) both; }
.tumbling .die-shape { animation:die-roll 665ms ease-out var(--lag) both; }
.tumbling .die-shadow { animation:die-contact 665ms ease-out var(--lag) both; }
.tumbling .die-mark { animation:die-landed 665ms linear var(--lag) both; }
@keyframes die-drop {
  0%,100% { transform:translate(0,0); } 26% { transform:translate(var(--drift),-22px); }
  58% { transform:translate(3px,1px); } 70% { transform:translate(1px,-7px); } 82% { transform:translate(0,0); } 91% { transform:translate(0,-2px); }
}
@keyframes die-roll {
  0% { transform:rotate(0); } 28% { transform:rotateX(49deg) rotateZ(var(--roll)); }
  58% { transform:rotateX(-18deg) rotateZ(16deg); } 78% { transform:rotateX(9deg) rotateZ(-7deg); } 100% { transform:rotate(0); }
}
@keyframes die-contact { 0%,58%,100% { transform:scale(1); opacity:1; } 26% { transform:scale(.55); opacity:.32; } 70% { transform:scale(.8); opacity:.7; } }
@keyframes die-landed { 0%,58% { opacity:0; } 86%,100% { opacity:1; } }
.die-art { position:absolute; inset:0; }
.die-mark { display:grid; place-items:center; position:relative; z-index:1; color:#ffedcc; width:61%; height:58%; font-size:.84em; background:transparent; }
.die-tone-1 .die-art { filter:hue-rotate(38deg); }
.die-tone-2 .die-art { filter:hue-rotate(-58deg); }
</style>
