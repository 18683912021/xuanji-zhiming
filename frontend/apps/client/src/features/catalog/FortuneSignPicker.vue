<script setup lang="ts">
import ZodiacBadge from './ZodiacBadge.vue'
import { signs, type Zodiac } from './zodiac'

defineProps<{ selected: string; items?: Zodiac[]; grid?: boolean; dialog?: boolean; compact?: boolean }>()
defineEmits<{ select: [id: string] }>()
</script>

<template>
  <view class="fortune-sign-list" :class="{ 'as-grid': grid }" aria-label="太阳星座选项">
    <button v-for="sign in items || signs" :key="sign.id" class="fortune-sign-option"
      :class="{ 'is-current': selected === sign.id }" :aria-pressed="selected === sign.id" :aria-haspopup="dialog ? 'dialog' : undefined" role="button" tabindex="0"
      @tap="$emit('select', sign.id)" @keydown.enter.prevent="$emit('select', sign.id)" @keydown.space.prevent="$emit('select', sign.id)">
      <ZodiacBadge :sign="sign" contrast />
      <view class="fortune-sign-name"><text>{{ sign.name }}</text><text v-if="!compact" class="fortune-sign-dates">{{ sign.range }}</text></view>
    </button>
  </view>
</template>

<style scoped>
.fortune-sign-list { display: grid; gap: 5px; }
.fortune-sign-option { margin: 0; display: flex; align-items: center; gap: 10px; padding: 7px 10px; border: 1px solid #9d7c6145; border-radius: 9px; text-align: left; color: #f5e9ef; background: #21172d; }
.fortune-sign-option::after { border: 0; }
.fortune-sign-option:hover, .fortune-sign-option:focus-visible, .fortune-sign-option.is-current { border-color: #e0b878; background: #432f48; }
.fortune-sign-option.is-current { color: #ffe2a6; outline: 1px solid #e0b878; outline-offset: -2px; }
.fortune-sign-name { display: grid; gap: 2px; font-size: 14px; line-height: 1.3; }
.fortune-sign-dates { color: #deccd9; font-size: 11px; white-space: nowrap; }
.as-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
.as-grid .fortune-sign-option { min-height: 65px; flex-direction: column; gap: 5px; padding: 7px 2px; text-align: center; }
@media (max-width: 767px) {
  .fortune-sign-list { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }
  .fortune-sign-option { flex-direction: column; padding: 7px 2px; gap: 4px; text-align: center; }
}
</style>
