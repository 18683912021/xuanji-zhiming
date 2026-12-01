<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import SelectField from '../../components/SelectField.vue'
import ZodiacBadge from './ZodiacBadge.vue'
import { destination, go, type Destination } from '../../shared/navigation'
import { isFavorited, toggleFavorite } from '../account/favorites'
import { atlasNotes, atlasNotesVersion, elementNotes, houseNotes, planetNotes } from './zodiacAtlasNotes'
import { signById, signs, zodiacEditorialVersion } from './zodiac'

const props = defineProps<{ id: string; inDialog?: boolean; inAtlas?: boolean }>()
const emit = defineEmits<{ change: [id: string]; leave: []; lookup: [] }>()
const sign = computed(() => signById(props.id))
const notes = computed(() => atlasNotes[sign.value.id])
const facts = computed(() => [
  { label: '守护星', value: sign.value.planet, note: planetNotes[sign.value.planet] },
  { label: '元素与属性', value: sign.value.element + '象 · ' + sign.value.quality, note: elementNotes[sign.value.element] },
  { label: '象征宫位', value: sign.value.house, note: houseNotes[sign.value.house] },
])
const activeFact = ref('')
watch(() => sign.value.id, () => { activeFact.value = '' })
function toggleFact(label: string) { activeFact.value = activeFact.value === label ? '' : label }
const options = computed(() => signs.map(({ id, name }) => ({ value: id, label: name })))
const favoriteId = computed(() => 'zodiac-' + sign.value.id)
const favoriteTarget = computed(() => destination('explore', 'sign', { id: sign.value.id }))
function save() {
  void toggleFavorite({ id: favoriteId.value, title: sign.value.name + '图鉴', to: favoriteTarget.value })
}
function open(target: Destination) {
  emit('leave')
  void go(target)
}
function lookup() {
  if (props.inAtlas) emit('lookup')
  else open(destination('explore', 'zodiac', { lookup: '1', id: sign.value.id }))
}
</script>
<template>
  <view class="stack sign-entry" :class="{ 'sign-in-dialog': inDialog }">
    <view class="sign-overview">
      <ZodiacBadge :sign="sign" :small="inDialog" />
      <view>
        <text v-if="inAtlas && !inDialog" class="panel-head">{{ sign.name }}</text>
        <text class="sign-dates">常用日期 · {{ sign.range }}</text>
      </view>
    </view>
    <view v-if="notes" class="sign-tendencies">
      <text>{{ notes.trait }}</text>
      <text>{{ notes.connection }}</text>
    </view>
    <view class="actions">
      <button class="btn primary sign-fortune" role="button" tabindex="0" @tap="open(destination('today', 'fortune', { sign: id, from: 'sign' }))"
        @keydown.enter.prevent="open(destination('today', 'fortune', { sign: id, from: 'sign' }))">看今日运势</button>
    </view>
    <view class="sign-facts stack">
      <view v-for="fact in facts" :key="fact.label" class="stack">
        <button class="sign-fact" hover-class="sign-fact-pressed" role="button" tabindex="0" :aria-expanded="activeFact === fact.label"
          @tap="toggleFact(fact.label)" @keydown.enter.prevent="toggleFact(fact.label)" @keydown.space.prevent="toggleFact(fact.label)">
          <text>{{ fact.label }} · {{ fact.value }}</text><text aria-hidden="true">{{ activeFact === fact.label ? '−' : '＋' }}</text>
        </button>
        <text v-if="activeFact === fact.label" class="muted">{{ fact.note }}<text v-if="fact.label === '象征宫位'">此处为文化上的象征对应。</text></text>
      </view>
    </view>
    <view class="sign-notes">
      <view><text class="gold small">做事</text><text>{{ sign.prompt }}</text></view>
      <view><text class="gold small">关系</text><text>{{ sign.relationship }}</text></view>
      <view v-if="notes"><text class="gold small">表达</text><text>{{ notes.expression }}</text></view>
    </view>
    <text class="muted small">编辑口径 · 现代守护星、回归黄道的常用日期分段，宫位为象征对应。星座条目 {{ sign.editorial_version || zodiacEditorialVersion }} · 图鉴解读 {{ atlasNotesVersion }}。</text>
    <SelectField v-if="!inAtlas" label="切换星座" :model-value="id" :options="options" @update:model-value="emit('change', $event)" />
    <view class="actions">
      <button class="btn" @tap="save">{{ isFavorited(favoriteTarget) ? '取消收藏' : '收藏图鉴' }}</button>
      <button class="btn" @tap="open(destination('explore', 'compatibility', { first: id, from: 'sign' }))">开始配对</button>
      <button class="btn" @tap="lookup">核对临界生日</button>
    </view>
  </view>
</template>
<style scoped>
.sign-overview { display: flex; align-items: center; gap: 14px; }
.sign-in-dialog { gap: 9px; }
.sign-in-dialog .sign-fortune { min-height: 44px; }
.sign-dates { display: block; color: #e9d7d7; }
.sign-facts { gap: 4px; padding: 6px 0; border-block: 1px solid var(--gilt-edge); }
.sign-fact { display: flex; align-items: center; justify-content: space-between; gap: 10px; width: 100%; min-height: 44px; padding: 0 7px; color: var(--gold); text-align: left; background: var(--reading-surface); }
.sign-fact-pressed, .sign-fact:focus-visible { background: var(--reading-light); }
.sign-notes view { display: grid; gap: 4px; }
.sign-tendencies { display: grid; gap: 6px; color: var(--text); font-size: 1.05em; line-height: 1.55; }
.sign-notes { display: grid; gap: 10px; line-height: 1.55; }
</style>
