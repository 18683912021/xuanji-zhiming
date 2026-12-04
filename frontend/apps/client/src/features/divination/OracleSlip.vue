<script setup lang="ts">
import { entryNumber } from '../../shared/readingText'
import { ref } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import { silkTexture } from '../../shared/artwork'
import type { OracleResult } from './oracle'

defineProps<{ result: OracleResult; sample?: boolean }>()
const detail = ref<'source' | 'reading'>()
</script>

<template>
  <view class="oracle-slip">
    <image class="slip-grain" :src="silkTexture" mode="aspectFill" aria-hidden="true" />
    <view class="slip-mark"><text>{{ entryNumber(result.id) || '签文' }} · {{ sample ? '本机示例' : result.topic_label || '原始签文' }}</text></view>
    <text class="slip-title content-title">{{ result.title }}</text>
    <text class="slip-verse">{{ result.verse }}</text>
    <view class="slip-section"><text class="slip-label content-title">现在可以做的事</text><text>{{ result.reflection ? '写下你对这一问的回答：' + result.reflection : result.reading }}</text></view>
    <text v-if="result.fallback" class="slip-small">{{ result.topic_label }}暂无对应签文，本次从通用签库抽取。</text>
    <view class="slip-links">
      <button class="slip-source action-button" aria-haspopup="dialog" role="button" tabindex="0" @tap="detail = 'reading'"
        @keydown.enter.prevent="detail = 'reading'" @keydown.space.prevent="detail = 'reading'">查看白话释义</button>
      <button class="slip-source action-button" aria-haspopup="dialog" role="button" tabindex="0" @tap="detail = 'source'"
        @keydown.enter.prevent="detail = 'source'" @keydown.space.prevent="detail = 'source'">查看签文出处</button>
    </view>
  </view>
  <DetailDialog v-if="detail" :title="detail === 'reading' ? '白话释义' : '签文出处'"
    category="占卜问签" return-label="返回签文" @close="detail = undefined">
    <text v-if="detail === 'reading'">{{ result.reading }}</text>
    <view v-else class="stack">
      <text class="gold">{{ result.source }}</text>
      <text>摇签筒、按签号读签文的形式取自民间抽签习俗。</text>
      <text v-if="result.pool_label && !sample">本次从{{ result.pool_label }}签库的 {{ result.candidate_count }} 条候选中抽取。</text>
      <text>签文及释义用于观察当下处境，给自己留下一条可以继续追问的线索。</text>
    </view>
  </DetailDialog>
</template>

<style scoped>
.oracle-slip { position: relative; isolation: isolate; display: grid; gap: 17px; padding: clamp(22px, 4vw, 44px); color: #402735; border: 1px solid #b58a58; border-radius: 12px; background: radial-gradient(ellipse at 32% 0, #faebcd, #e9cfa3 72%, #d7b282); box-shadow: inset 0 0 0 4px #8c5e3529, 0 18px 38px #09060fa6; line-height: 1.65; }
.slip-grain { position: absolute; z-index: -1; inset: 0; width: 100%; height: 100%; border-radius: inherit; opacity: .11; pointer-events: none; }
.slip-mark { color: #653b45; font-size: 13px; letter-spacing: .09em; }
.slip-title { font-family: var(--serif); font-weight: 700; font-size: clamp(30px, 5vw, 53px); line-height: 1.17; color: #512c39; }
.slip-verse { padding-bottom: 15px; font-family: var(--serif); font-weight: 700; font-size: clamp(19px, 2.7vw, 28px); border-bottom: 1px solid #8b562d66; }
.slip-section { display: grid; gap: 2px; }
.slip-label { font-weight: 700; color: #612d3c; }
.slip-links { display: flex; flex-wrap: wrap; gap: 4px 18px; }
.slip-source { justify-self: start; margin: 0; min-height: var(--control-height); font-size: 14px; color: #573142; text-decoration: underline; }
.slip-small { font-size: 13px; color: #583742; }
</style>
