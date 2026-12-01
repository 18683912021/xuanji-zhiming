<script setup lang="ts">
import { computed, ref } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import { diceFaces, diceLabels, type DiceReading } from './lightDraw'

const props = defineProps<{ result?: DiceReading; moving?: boolean }>()
const faces = computed(() => props.result && !props.moving ? diceFaces(props.result) : [])
const selected = ref<number>()
const face = computed(() => selected.value === undefined ? undefined : faces.value[selected.value])
</script>

<template>
  <view class="dice-board" :class="{ tumbling: moving }">
    <view v-for="(side, index) in diceLabels" :key="side.die" class="die-column">
      <button class="die-control" :class="'die-tone-' + index" role="button" :tabindex="faces[index] ? 0 : -1"
        :disabled="!faces[index]" :aria-haspopup="faces[index] ? 'dialog' : undefined" :aria-label="side.die + ' · ' + (faces[index]?.label || '待揭晓')"
        @tap="selected = index" @keydown.enter.prevent="selected = index" @keydown.space.prevent="selected = index">
        <view class="die-shape" aria-hidden="true"><text>{{ faces[index]?.mark || '·' }}</text></view>
        <text class="die-title">{{ side.die }}</text>
        <text class="die-label">{{ faces[index]?.label || '待揭晓' }}</text>
      </button>
      <text v-if="faces[index]" class="die-lens">{{ side.lens }}</text>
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
  --die-light: #f6d790; --die-mid: #75513f; --die-dark: #302035;
  display: grid; justify-items: center; gap: 2px; width: 100%; min-height: 124px; padding: 6px 1px;
  border: 1px solid #f0dc963b; border-radius: 9px; background: #170f22; color: #f4e5f4;
}
.die-tone-1 { --die-light: #e7bffa; --die-mid: #674482; --die-dark: #2c1d43; }
.die-tone-2 { --die-light: #b9e6db; --die-mid: #3c6a69; --die-dark: #172d3d; }
.die-control:disabled { opacity: 1; }
.die-control:focus-visible, .die-control:not(:disabled):hover { border-color: var(--die-light); }
.die-shape {
  display: grid; place-items: center; width: clamp(42px, 13vw, 80px); aspect-ratio: 1;
  clip-path: polygon(50% 0, 91% 22%, 100% 63%, 72% 100%, 28% 100%, 0 63%, 9% 22%);
  background: conic-gradient(from -30deg, var(--die-mid), var(--die-dark), var(--die-mid), var(--die-light), var(--die-mid));
  color: var(--die-light); font: 700 clamp(21px, 5vw, 34px)/1 var(--serif); text-shadow: 0 2px 3px #100b1c;
}
.die-shape text { display: grid; place-items: center; width: 72%; height: 68%; background: #180e29bd; clip-path: polygon(50% 0, 100% 34%, 83% 100%, 17% 100%, 0 34%); }
.die-title, .die-lens { color: #cfb9d8; font-size: 12px; }
.die-label { font-weight: 650; overflow-wrap: anywhere; }
.die-lens { display: block; margin: 6px 0; }
.tumbling .die-shape { animation: dice-drop 420ms ease-out both; }
.tumbling .die-tone-1 .die-shape { animation-delay: 35ms; }
.tumbling .die-tone-2 .die-shape { animation-delay: 70ms; }
@keyframes dice-drop {
  0% { transform: translateY(-24px) rotate(-45deg); }
  60% { transform: translateY(4px) rotate(14deg); }
  82% { transform: translateY(-4px) rotate(-4deg); }
  100% { transform: translateY(0) rotate(0); }
}
</style>
