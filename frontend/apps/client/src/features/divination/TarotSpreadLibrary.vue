<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import ScrollRegion from '../../components/ScrollRegion.vue'
import { spreads, tarotImage } from './tarot'

const props = defineProps<{ current: string; inProgress: boolean }>()
const emit = defineEmits<{ close: []; choose: [spread: (typeof spreads)[number]] }>()
const uses: Record<string, string> = {
  single: '当下指引', timeline: '时间线索', relationship: '爱情人际', choices: '比较选择', review: '探索成长',
}
const selected = ref(props.current)
const target = ref('spread-' + props.current)
const opened = ref<(typeof spreads)[number]>()
const confirming = ref(false)
const back = tarotImage()
const replacing = computed(() => props.inProgress && opened.value?.id !== props.current)

async function locate(id: string) {
  selected.value = id
  target.value = ''
  await nextTick()
  target.value = 'spread-' + id
}
function preview(item: (typeof spreads)[number]) {
  confirming.value = false
  opened.value = item
}
function choose() {
  if (!opened.value) return
  if (replacing.value && !confirming.value) {
    confirming.value = true
    return
  }
  emit('choose', opened.value)
}
</script>

<template>
  <DetailDialog title="换牌阵" return-label="返回牌桌" start-expanded @close="emit('close')">
    <view class="spread-library">
      <ScrollRegion axis="x" label="牌阵用途" class="spread-rail">
        <view class="spread-tabs">
          <button v-for="item in spreads" :key="item.id" class="chip" :class="{ selected: selected === item.id }"
            :aria-pressed="selected === item.id" @tap="locate(item.id)">{{ uses[item.id] }}</button>
        </view>
      </ScrollRegion>
      <!-- #ifdef H5 -->
      <ScrollRegion label="牌阵分组列表" class="spread-groups" :target="target">
      <!-- #endif -->
      <!-- #ifdef MP-WEIXIN -->
      <scroll-view class="spread-groups" scroll-y :scroll-into-view="target" aria-label="牌阵分组列表">
      <!-- #endif -->
        <view v-for="item in spreads" :id="'spread-' + item.id" :key="item.id" class="spread-group">
          <text class="muted small">{{ uses[item.id] }}</text>
          <button class="spread-card" :aria-label="'查看牌阵 · ' + item.name" @tap="preview(item)">
            <view class="mini-layout" aria-hidden="true">
              <image v-for="pos in item.positions" :key="pos" :src="back" mode="aspectFit" />
            </view>
            <view class="spread-copy">
              <text class="spread-title content-title">{{ item.name }} · {{ item.positions.length }} 张</text>
              <text>{{ item.guide }}</text><text class="muted small">{{ item.positions.join(' · ') }}</text>
            </view>
          </button>
        </view>
      <!-- #ifdef MP-WEIXIN -->
      </scroll-view>
      <!-- #endif -->
      <!-- #ifdef H5 -->
      </ScrollRegion>
      <!-- #endif -->
    </view>
  </DetailDialog>
  <DetailDialog v-if="opened" :title="opened.name" :category="uses[opened.id]" return-label="返回牌阵库" @close="opened = undefined">
    <view class="spread-preview stack">
      <text>{{ opened.guide }}</text>
      <view class="position-preview">
        <view v-for="pos in opened.positions" :key="pos"><image :src="back" mode="aspectFit" /><text>{{ pos }}</text></view>
      </view>
      <template v-if="confirming">
        <text class="notice" role="status">换阵会结束当前未完成的牌局，已抽的牌将放回牌组。</text>
        <button class="btn" @tap="confirming = false">保留当前牌局</button>
      </template>
      <button class="btn primary" @tap="choose">{{ confirming ? '确认换阵并重新开局' : opened.id === current ? '回到当前牌桌' : '使用此牌阵' }}</button>
    </view>
  </DetailDialog>
</template>

<style scoped>
.spread-library { display:grid; gap:14px; min-width:0; }
.spread-tabs { display:inline-flex; gap:8px; padding:2px; white-space:nowrap; }
.spread-tabs .chip { flex:none; min-width:82px; min-height: var(--control-height); margin:0; }
.spread-groups { height:40vh; max-height:330px; }
.spread-group { display:grid; gap:5px; padding:6px 2px 12px; }
.spread-card { display:flex; gap:12px; align-items:center; width:100%; margin:0; padding:12px; text-align:left; line-height:1.5; color:var(--ink, #f2e7dc); border:1px solid var(--gilt-edge, #846748); border-radius:9px; background:var(--control-surface, #2d2039); }
.spread-copy { display:grid; gap:4px; min-width:0; font-size:14px; }
.spread-title { font:600 19px/1.4 var(--serif); color:var(--gold, #d6b66c); }
.mini-layout { display:flex; flex:none; justify-content:center; align-items:center; width:65px; }
.mini-layout image { width:26px; height:40px; }
.mini-layout image + image { margin-left:-7px; }
.position-preview { display:flex; gap:12px; justify-content:center; margin:10px 0; }
.position-preview > view { display:grid; justify-items:center; text-align:center; gap:6px; flex:1; max-width:105px; }
.position-preview image { width:44px; height:67px; }
</style>
