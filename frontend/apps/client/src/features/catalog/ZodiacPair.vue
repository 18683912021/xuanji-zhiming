<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { usePageAnchor } from '../../shared/listViewport'
import SelectField from '../../components/SelectField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import ResultQuestion from '../ai/ResultQuestion.vue'
import { usePageReading } from '../ai/pageReading'
import { destination } from '../../shared/navigation'
import ZodiacBadge from './ZodiacBadge.vue'
import { signById, signs, signOptions, zodiacPair } from './zodiac'
import { useProfileSun } from './profileSun'

const props = defineProps<{ initial?: string; partner?: string; initialMode?: string; initialGroup?: string; candidateSign?: string; readScroll?: () => number }>()
const initial = signs.find(sign => sign.id === props.initial)?.id || ''
const partner = signs.find(sign => sign.id === props.partner)?.id || ''
const mode = ref<'browse' | 'known'>(props.initialMode === 'browse' ? 'browse' : 'known')
const browseFirst = ref(signs.some(sign => sign.id === props.candidateSign) ? props.candidateSign! : initial)
const first = ref(initial)
const second = ref(partner)
const profileSun = useProfileSun(!initial)
watch(profileSun.sign, sign => {
  if (!first.value) first.value = sign
  if (!browseFirst.value) browseFirst.value = sign
})
const comparison = ref(initial && partner ? { first: initial, second: partner } : undefined)
const evidence = ref(false)
const pairFields = ref<InstanceType<typeof SelectField>[]>([])
const slots = computed(() => [
  { key: 'first' as const, label: 'A · 第一位', id: first.value },
  { key: 'second' as const, label: 'B · 第二位', id: second.value },
])
watch([first, second], ([a, b]) => {
  if (mode.value === 'known' && comparison.value && (comparison.value.first !== a || comparison.value.second !== b)) {
    comparison.value = undefined
    evidence.value = false
  }
})
let candidateTop: number | undefined
const scrollToComparison = usePageAnchor()

const groups = [
  { id: 'all', label: '全部', description: '按黄道顺序浏览，包含和你同座的人。' },
  { id: 'element', label: '同元素', description: '比较同一元素下熟悉的做事与表达方式。' },
  { id: 'quality', label: '同属性', description: '比较同属开创、固定或变动的节奏。' },
  { id: 'conversation', label: '讨论分歧', description: '用 90° 和 180° 的象征角距，找一个可以谈清分歧的话题。' },
  { id: 'activity', label: '一起做事', description: '用 60° 和 120° 的象征角距，找一个适合共同尝试的场景。' },
] as const
const group = ref(groups.find(item => item.id === props.initialGroup)?.id || 'all')
const groupNote = computed(() => groups.find(item => item.id === group.value)?.description)
const options = computed(() => [{ value: '', label: '请选择星座' }, ...signs.map(({ id, name }) => ({ value: id, label: name }))])
const candidates = computed(() => {
  if (!browseFirst.value) return []
  const source = signById(browseFirst.value)
  return signs.map(sign => ({ sign, pair: zodiacPair(source, sign) })).filter(({ pair }) => {
    switch (group.value) {
      case 'element': return pair.sameElement
      case 'quality': return pair.sameQuality
      case 'conversation': return pair.angle === 90 || pair.angle === 180
      case 'activity': return pair.angle === 60 || pair.angle === 120
      default: return true
    }
  })
})
const details = computed(() => {
  if (!comparison.value) return undefined
  const a = signById(comparison.value.first)
  const b = signById(comparison.value.second)
  return { a, b, result: zodiacPair(a, b) }
})
const { contextKey, prepare } = usePageReading('zodiac-pair', () => {
  if (!details.value) return
  const { a, b, result } = details.value
  return { summary: result.common, facts: [
    { label: '选择的太阳星座', value: a.name + ' × ' + b.name },
    { label: '星座象征角距', value: result.name + ' · ' + result.angle + '°' },
    { label: '容易遇到的分歧', value: result.friction },
    { label: '可以怎样开口', value: result.line },
  ] }
})

function setMode(next: typeof mode.value) {
  if (mode.value === next) return
  mode.value = next
  comparison.value = undefined
  candidateTop = undefined
  if (next === 'known' && !first.value) first.value = browseFirst.value
  if (next === 'browse' && !browseFirst.value) browseFirst.value = first.value
}
function changeBrowseSign(id: string) {
  browseFirst.value = id
  comparison.value = undefined
  candidateTop = undefined
}
async function compare(a: string, b: string) {
  if (!a || !b) {
    const target = slots.value[a ? 1 : 0]!
    pairFields.value.find(field => field.$props.label === target.label + '的星座')?.open()
    return
  }
  const wide = uni.getWindowInfo().windowWidth >= 900
  if (mode.value === 'browse' && !wide) candidateTop = props.readScroll?.()
  comparison.value = { first: a, second: b }
  if (wide && mode.value === 'browse') return
  await nextTick()
  scrollToComparison('#zodiac-comparison')
}
async function returnToCandidates() {
  comparison.value = undefined
  if (candidateTop === undefined) return
  const scrollTop = candidateTop
  candidateTop = undefined
  await nextTick()
  uni.pageScrollTo({ scrollTop, duration: 0 })
}
function swap() {
  if (!comparison.value) return
  const swapped = { first: comparison.value.second, second: comparison.value.first }
  comparison.value = swapped
  if (mode.value === 'known') {
    first.value = swapped.first
    second.value = swapped.second
  }
}
function choose(side: 'first' | 'second', id: string) {
  if (side === 'first') first.value = id
  else second.value = id
}
function chartTarget(view: 'match-astro' | 'match-bazi') {
  return destination('charts', view, { from: 'zodiac-pair', firstSign: comparison.value?.first, secondSign: comparison.value?.second,
      pairMode: mode.value, pairGroup: group.value, candidateSign: browseFirst.value || undefined })
}
</script>

<template>
  <view class="stack">
    <view class="panel reading-panel stack">
      <view v-if="mode === 'known'" class="pair-grid" aria-label="选择两位的太阳星座">
        <SelectField v-for="slot in slots" ref="pairFields" :key="slot.key" hide-label :label="slot.label + '的星座'"
          :model-value="slot.id" :options="signOptions" @update:model-value="choose(slot.key, $event)">
          <template #trigger><view class="pair-slot" :class="{ chosen: slot.id }">
            <text class="muted small">{{ slot.label }}</text>
            <ZodiacBadge v-if="slot.id" :sign="signById(slot.id)" contrast />
            <text class="pair-slot-name">{{ slot.id ? signById(slot.id).name : '选择星座' }}</text>
            <text v-if="slot.id" class="muted small">{{ signById(slot.id).range }}</text>
          </view></template>
        </SelectField>
      </view>
      <SelectField v-else :model-value="browseFirst" label="我的星座" :options="options" @update:model-value="changeBrowseSign" />
      <view class="actions">
        <button v-if="mode === 'known'" class="btn primary pair-action" role="button" tabindex="0"
          @tap.stop="compare(first, second)" @keydown.enter.prevent="compare(first, second)">看两人相处</button>
        <button class="link" role="button" tabindex="0" @tap="setMode(mode === 'known' ? 'browse' : 'known')"
          @keydown.enter.prevent="setMode(mode === 'known' ? 'browse' : 'known')">{{ mode === 'known' ? '只知道自己的星座' : '选择两位星座' }}</button>
      </view>
      <text v-if="mode === 'known' && (!first || !second)" class="muted small">选双方的太阳星座即可查看相处提示，无需登录或建档。</text>
    </view>

    <view class="pair-layout" :class="{ 'pair-browse': mode === 'browse' && details }">
      <view v-if="mode === 'browse' && browseFirst" class="panel stack candidate-panel">
        <text class="panel-head">浏览候选</text>
        <view class="chips" aria-label="候选分组">
          <button v-for="item in groups" :key="item.id" class="chip" :class="{ selected: group === item.id }"
            :aria-pressed="group === item.id" @tap="group = item.id">{{ item.label }}</button>
        </view>
        <text class="muted small">{{ groupNote }} 共 {{ candidates.length }} 座。</text>
        <view class="candidate-grid">
          <button v-for="{ sign, pair } in candidates" :key="sign.id" class="candidate"
            :aria-pressed="!!details && [details.a.id, details.b.id].includes(sign.id) && (details.a.id === details.b.id || sign.id !== browseFirst)"
            role="button" tabindex="0" @tap="compare(browseFirst, sign.id)" @keydown.enter.prevent="compare(browseFirst, sign.id)"
            @keydown.space.prevent="compare(browseFirst, sign.id)">
            <view class="candidate-heading">
              <ZodiacBadge :sign="sign" contrast />
              <view><text>{{ sign.name }}</text><text class="muted small">{{ sign.range }}</text></view>
            </view>
            <text class="muted small">{{ sign.element }}象 · {{ sign.quality }} · {{ pair.angle }}°</text>
            <text class="small">{{ pair.theme }}</text>
          </button>
        </view>
      </view>
      <view v-if="details" class="panel reading-panel stack comparison-panel">
        <view id="zodiac-comparison" class="page-scroll-anchor" aria-hidden="true" />
        <text class="panel-head" aria-live="polite">{{ details.a.name }} × {{ details.b.name }}</text>
        <view class="stack pair-takeaway">
          <text><text class="gold">共同点</text>　{{ details.result.common }}</text>
          <text><text class="gold">易卡住的地方</text>　{{ details.result.friction }}</text>
          <text><text class="gold">可以这样说</text>　「{{ details.result.line }}」</text>
        </view>
        <view class="actions">
          <ResultQuestion role-id="astrologer" :scope="details.a.name + ' × ' + details.b.name" :context-key="contextKey"
            :prepare="prepare" :summary="details.result.common" :suggestion="details.result.line" />
          <button class="btn" aria-haspopup="dialog" role="button" tabindex="0" @tap="evidence = true"
            @keydown.enter.prevent="evidence = true" @keydown.space.prevent="evidence = true">查看配对依据</button>
          <button class="btn" role="button" tabindex="0" @tap="swap" @keydown.enter.prevent="swap">互换 A/B</button>
          <button v-if="mode === 'browse'" class="link" @tap="returnToCandidates">返回候选</button>
        </view>
        <view class="pair-grid">
          <view v-for="(sign, index) in [details.a, details.b]" :key="index" class="pair-person stack">
            <view class="candidate-heading">
              <ZodiacBadge :sign="sign" contrast />
              <view><text>{{ index === 0 ? 'A' : 'B' }} · {{ sign.name }}</text>
                <text class="muted small">{{ sign.element }}象 · {{ sign.quality }}</text></view>
            </view>
            <text>{{ sign.relationship }}</text>
          </view>
        </view>
        <view class="stack pair-tools">
          <text class="muted small">想比较个人出生盘时，需要两份出生档案。</text>
          <view class="actions">
            <NavLink class="btn" :to="chartTarget('match-astro')">西洋比较盘</NavLink>
            <NavLink class="btn" :to="chartTarget('match-bazi')">八字合盘</NavLink>
          </view>
        </view>
      </view>
    </view>

    <DetailDialog v-if="evidence && details" title="配对依据" category="传统星座编辑参考" return-label="返回配对" @close="evidence = false">
      <view class="stack">
        <text class="gold">{{ details.result.name }} · {{ details.result.angle }}°</text>
        <text>用十二星座在回归黄道上每段 30° 的起点计算最短角距，用来讨论星座之间的象征关系。</text>
        <text>A · {{ details.a.name }} · {{ details.a.element }}象 · {{ details.a.quality }}</text>
        <text>B · {{ details.b.name }} · {{ details.b.element }}象 · {{ details.b.quality }}</text>
        <text>{{ details.result.sameElement ? '共同元素 · ' + details.a.element + '象' : '元素差异 · ' + details.a.name + details.a.element + '象、' + details.b.name + details.b.element + '象' }}</text>
        <text>{{ details.result.sameQuality ? '共同属性 · ' + details.a.quality : '属性差异 · ' + details.a.name + ' ' + details.a.quality + '、' + details.b.name + ' ' + details.b.quality }}</text>
        <text class="muted small">这里只比较两人的太阳星座。想看具体星体之间的角度，可以查看两人的出生盘。</text>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.pair-action { justify-self: start; }
.pair-grid, .pair-layout, .candidate-grid { display: grid; gap: 10px; }
.pair-grid, .candidate-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.pair-slot { display: grid; justify-items: center; align-content: center; gap: 5px; min-height: 96px; padding: 9px var(--select-arrow-space); margin: 0; border: 1px dashed var(--gilt-edge); border-radius: 9px; background: var(--reading-contrast); }
.pair-slot.chosen { border-style: solid; border-color: var(--gold); }
.pair-slot-name { color: var(--text); }
.pair-takeaway { padding: 10px 12px; border-inline-start: 2px solid var(--gilt-edge); background: var(--reading-contrast); }
.pair-tools { padding-top: 10px; border-top: 1px solid var(--gilt-edge); }
.candidate-heading { display: flex; gap: 8px; align-items: center; }
.candidate-heading text { display: block; }
.candidate { display: grid; justify-items: start; gap: 6px; min-width: 0; min-height: 74px; width: 100%; margin: 0; padding: 10px; border: 1px solid #9d7c6170; border-radius: 9px; text-align: left; color: #f5e9ef; background: #251a30; line-height: 1.45; }
.candidate::after { border: 0; }
.candidate:hover, .candidate:focus-visible, .candidate[aria-pressed="true"] { border-color: #e0b878; background: #432f48; }
.comparison-panel { position: relative; min-width: 0; }
.pair-person { padding: 10px; border: 1px solid #9d7c6170; border-radius: 9px; gap: 6px; }
@media (min-width: 900px) {
  .pair-browse { grid-template-columns: minmax(0, 1.05fr) minmax(0, 0.95fr); align-items: start; }
  .pair-browse .comparison-panel { position: sticky; top: 86px; }
}
@media (max-width: 899px) {
  .pair-browse .candidate-panel { display: none; }
}
</style>
