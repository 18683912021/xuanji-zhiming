<script setup lang="ts">
import { computed } from 'vue'
import SelectField from '../../components/SelectField.vue'
import ZodiacBadge from './ZodiacBadge.vue'
import { destination, go, type Destination } from '../../shared/navigation'
import { isFavorited, toggleFavorite } from '../account/favorites'
import { signById, signs, zodiacEditorialVersion } from './zodiac'

const props = defineProps<{ id: string; inDialog?: boolean }>()
const emit = defineEmits<{ change: [id: string]; leave: [] }>()
const sign = computed(() => signById(props.id))
const options = signs.map(({ id, name }) => ({ value: id, label: name }))
const favoriteId = computed(() => 'zodiac-' + sign.value.id)
const favoriteTarget = computed(() => destination('explore', 'sign', { id: sign.value.id }))
function save() {
  void toggleFavorite({ id: favoriteId.value, title: sign.value.name + '图鉴', to: favoriteTarget.value })
}
function open(target: Destination) {
  emit('leave')
  void go(target)
}
</script>
<template>
  <view class="stack">
    <view class="sign-overview">
      <ZodiacBadge :sign="sign" />
      <view>
        <text v-if="!inDialog" class="panel-head">{{ sign.name }}</text>
        <text class="sign-dates">{{ sign.range }}</text>
      </view>
    </view>
    <view class="sign-facts">
      <view><text>元素与属性</text><text>{{ sign.element }}象 · {{ sign.quality }}</text></view>
      <view><text>守护星</text><text>{{ sign.planet }}</text></view>
      <view><text>象征宫位</text><text>{{ sign.house }}</text></view>
    </view>
    <view class="sign-notes"><text>{{ sign.prompt }}</text><text>{{ sign.relationship }}</text></view>
    <text class="muted small">编辑口径 · 现代守护星、回归黄道的常用日期分段，宫位为象征对应。玄机知命星座图鉴 {{ sign.editorial_version || zodiacEditorialVersion }}。</text>
    <SelectField label="切换星座" :model-value="id" :options="options" @update:model-value="emit('change', $event)" />
    <view class="actions">
      <button class="btn" @tap="save">{{ isFavorited(favoriteTarget) ? '取消收藏' : '收藏图鉴' }}</button>
      <button class="btn" @tap="open(destination('today', 'fortune', { sign: id }))">查看运势</button>
      <button class="btn" @tap="open(destination('explore', 'compatibility', { id }))">开始配对</button>
      <button class="btn" @tap="open(destination('explore', 'zodiac', { lookup: '1' }))">核对临界生日</button>
    </view>
  </view>
</template>
<style scoped>
.sign-overview { display: flex; align-items: center; gap: 14px; }
.sign-dates { display: block; color: #e9d7d7; }
.sign-facts { display: grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap: 6px; border-top: 1px solid #bf966b50; border-bottom: 1px solid #bf966b50; padding: 11px 0; }
.sign-facts view, .sign-notes { display: grid; gap: 5px; }
.sign-facts text:first-child { font-size: 12px; color: #dfbc87; }
.sign-notes { line-height: 1.65; }
</style>
