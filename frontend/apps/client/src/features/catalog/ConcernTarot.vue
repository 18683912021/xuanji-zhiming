<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import NavLink from '../../components/NavLink.vue'
import { spreads } from '../divination/tarot'
import { concernTarotTarget, findConcern } from './concerns'

const props = defineProps<{ id: string }>()
const concern = computed(() => findConcern(props.id))
const spread = computed(() => spreads.find(item => item.id === concern.value?.tarotSpread))
const covers: Record<string, string> = { love: 'loving-conversation', choices: 'two-choices' }
const cover = computed(() => covers[props.id] ? '/static/topic-covers/' + covers[props.id] + '.webp' : '')
const examples: Record<string, string[]> = {
  love: ['先说出自己在意的具体一件事。', '用开放问题确认对方的顾虑。', '约一个双方都有空的时间聊。'],
  career: ['列出最近已经做成的一件事。', '区分自己能改变的事和外部限制。', '安排一次小范围的尝试。'],
  relationships: ['回想对话里的一个具体时刻。', '问清对方听到了什么。', '用一句话说清自己的边界。'],
  choices: ['列出 A 的实际投入。', '找出 B 最需要补齐的信息。', '用同一个条件比较 A 和 B。'],
  self: ['记下一次类似感受出现的时间和场景。'],
  daily: ['选一件能在今晚回看的小行动。'],
}
</script>

<template>
  <view v-if="concern && spread" class="concern-tarot">
    <view class="topic-cover" aria-hidden="true">
      <AppIcon :glyph="concern.glyph" class="topic-mark" />
      <image v-if="cover" class="topic-cover-art" :src="cover" mode="aspectFill" lazy-load webp />
    </view>
    <view class="stack topic-copy">
      <text class="panel-head">{{ concern.question }}</text>
      <text class="muted">{{ concern.description }}</text>
      <text class="gold">{{ spread.name }} · {{ spread.positions.length }} 张牌</text>
      <text class="muted small">{{ spread.guide }}</text>
      <view class="actions"><NavLink class="btn primary" :to="concernTarotTarget(concern)">带着这个问题去抽牌</NavLink></view>
    </view>
    <view class="stack topic-example">
      <text class="gold small">解读示例</text>
      <view v-for="(position, i) in spread.positions" :key="position" class="topic-example-row">
        <text class="topic-position">{{ position }}</text>
        <text class="muted small">{{ examples[id]?.[i] }}</text>
      </view>
    </view>
  </view>
</template>

<style scoped>
.concern-tarot { display: grid; grid-template-columns: minmax(0, .85fr) minmax(0, 1fr) minmax(0, .72fr); align-items: start; gap: clamp(15px, 2vw, 30px); padding: clamp(15px, 2vw, 26px); border: 1px solid var(--gilt-edge); border-radius: 13px; background: var(--silk-weave), #24192e; }
.topic-cover { display: grid; place-items: center; position: relative; isolation: isolate; overflow: hidden; aspect-ratio: 4 / 3; border: 1px solid var(--gilt-edge); border-radius: 9px; background: radial-gradient(ellipse at 30% 10%, #4c3249, #160f21); }
.topic-cover-art { position: absolute; inset: 0; width: 100%; height: 100%; }
.topic-mark.app-icon { width: 56px; height: 56px; opacity: .82; }
.topic-copy .panel-head { font: 650 clamp(20px, 2.2vw, 29px)/1.45 var(--serif); color: #fff0d7; }
.topic-example { gap: 9px; }
.topic-example-row { display: grid; gap: 3px; padding: 8px 0; border-top: 1px solid var(--gilt-edge); }
.topic-position { color: #f0ddbb; }
@media (max-width: 850px) {
  .concern-tarot { grid-template-columns: minmax(0, 1fr); gap: 14px; }
  .topic-copy { grid-row: 1; }
  .topic-cover { aspect-ratio: 2.5; }
}
</style>
