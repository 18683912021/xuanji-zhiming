<script setup lang="ts">
import { computed } from 'vue'
import SelectField from '../../components/SelectField.vue'
import { destination, go, type Destination } from '../../shared/navigation'
import { favorites, toggleFavorite } from '../account/state'
import { signById, signs } from './zodiac'

const props = defineProps<{ id: string }>()
const emit = defineEmits<{ change: [id: string]; leave: [] }>()
const sign = computed(() => signById(props.id))
const options = signs.map(({ id, name }) => ({ value: id, label: name }))
const favoriteId = computed(() => 'zodiac-' + sign.value.id)
function save() {
  toggleFavorite({ id: favoriteId.value, title: sign.value.name + '图鉴', to: destination('explore', 'sign', { id: sign.value.id }) })
}
function open(target: Destination) {
  emit('leave')
  void go(target)
}
</script>
<template>
  <view class="stack">
    <text class="panel-head">{{ sign.glyph }}　{{ sign.name }} · {{ sign.range }}</text>
    <view class="row"><text>元素与属性</text><text>{{ sign.element }}象 · {{ sign.quality }}</text></view>
    <view class="row"><text>守护星</text><text>{{ sign.planet }}</text></view>
    <view class="row"><text>象征宫位</text><text>{{ sign.house }}</text></view>
    <text>{{ sign.prompt }}{{ sign.relationship }}</text>
    <text class="muted small">日期属于通用分段，临界日期可用准确出生时间核对。</text>
    <SelectField label="切换星座" :model-value="id" :options="options" @update:model-value="emit('change', $event)" />
    <view class="actions">
      <button class="btn" @tap="save">{{ favorites.state.value.some(item => item.id === favoriteId) ? '取消收藏' : '收藏图鉴' }}</button>
      <button class="btn" @tap="open(destination('today', 'fortune', { sign: id }))">查看运势</button>
      <button class="btn" @tap="open(destination('explore', 'compatibility', { id }))">开始配对</button>
    </view>
  </view>
</template>
