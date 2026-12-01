<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import FortuneSignPicker from './FortuneSignPicker.vue'
import SignEntry from './SignEntry.vue'
import ZodiacBirthLookup from './ZodiacBirthLookup.vue'
import { signById, signs } from './zodiac'

const props = defineProps<{
  initial?: string
  initialLookup?: boolean
  initialDate?: string
  appearance?: number
  readScroll?: () => number
}>()
const search = ref('')
const element = ref('全部')
const selected = ref(signById(props.initial).id)
const open = ref(false)
const lookupRequest = ref(0)
const wide = ref(false)
let returnTop: number | undefined
let resumeDetail = false

function measure() {
  wide.value = uni.getWindowInfo().windowWidth >= 900
  if (wide.value) open.value = false
}
onMounted(() => {
  measure()
  uni.onWindowResize?.(measure)
})
onBeforeUnmount(() => uni.offWindowResize?.(measure))

const filtered = computed(() => signs.filter(sign =>
  (element.value === '全部' || element.value === sign.element)
  && (sign.name + ' ' + sign.id).includes(search.value.trim().toLowerCase()),
))

function inspect(id: string) {
  selected.value = id
  open.value = !wide.value
}

async function lookup() {
  open.value = false
  lookupRequest.value++
  await nextTick()
  uni.pageScrollTo({ selector: '#zodiac-lookup', duration: 0 })
}

function leave() {
  returnTop = props.readScroll?.()
  resumeDetail = open.value
  open.value = false
}

watch(() => props.appearance, async () => {
  const scrollTop = returnTop
  returnTop = undefined
  await nextTick()
  if (scrollTop !== undefined) uni.pageScrollTo({ scrollTop, duration: 0 })
  if (resumeDetail && !wide.value) open.value = true
  resumeDetail = false
})
</script>

<template>
  <view class="atlas-layout">
    <view class="panel reading-panel stack atlas-list">
      <view class="atlas-lookup">
        <view id="zodiac-lookup" class="page-scroll-anchor" aria-hidden="true" />
        <ZodiacBirthLookup :initial-open="initialLookup" :initial-date="initialDate" :open-request="lookupRequest" @inspect="inspect" />
      </view>
      <input v-model="search" class="field" placeholder="搜索星座名称" aria-label="搜索星座" />
      <view class="chips" aria-label="按元素筛选">
        <button v-for="item in ['全部', '火', '土', '风', '水']" :key="item" class="chip"
          :class="{ selected: element === item }" :aria-pressed="element === item" role="button" tabindex="0"
          @tap="element = item" @keydown.enter.prevent="element = item" @keydown.space.prevent="element = item">
          {{ item === '全部' ? item : item + '象' }}
        </button>
      </view>
      <FortuneSignPicker v-if="filtered.length" :selected="selected" :items="filtered" :dialog="!wide" grid @select="inspect" />
      <text v-else class="muted" role="status">没有符合条件的星座。</text>
    </view>
    <view v-if="wide" class="panel reading-panel atlas-detail">
      <SignEntry :id="selected" in-atlas @change="selected = $event" @lookup="lookup" @leave="leave" />
    </view>
    <DetailDialog v-else-if="open" :title="signById(selected).name" category="十二星座图鉴" return-label="返回星座图鉴" @close="open = false">
      <SignEntry :id="selected" in-atlas in-dialog @change="selected = $event" @lookup="lookup" @leave="leave" />
    </DetailDialog>
  </view>
</template>

<style scoped>
.atlas-layout { display: grid; gap: 14px; align-items: start; }
.atlas-list, .atlas-detail { min-width: 0; }
.atlas-lookup { position: relative; }
@media (min-width: 900px) {
  .atlas-layout { grid-template-columns: minmax(320px, 0.9fr) minmax(0, 1.1fr); }
}
</style>
