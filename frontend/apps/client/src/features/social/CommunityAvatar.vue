<script setup lang="ts">
import { computed } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import { avatarOptions } from './community'

const props = defineProps<{ avatar?: string; large?: boolean }>()
const icon = computed(() => avatarOptions.find(item => item.id === props.avatar)?.icon || 'user')
</script>

<template>
  <view class="community-avatar" :class="{ 'large-avatar': large }" aria-hidden="true"><AppIcon :name="icon" /></view>
</template>

<style scoped>
.community-avatar { display:grid; place-items:center; flex-shrink:0; width:40px; height:40px; border-radius:50%; border:1px solid #d6b66c9e; background:radial-gradient(circle at 28% 17%,#745470bc,#221629 76%); box-shadow:inset 0 0 0 3px #e7c28618,0 3px 10px #09050e6e; }
.community-avatar :deep(image) { width:25px; height:25px; }
.large-avatar { width:72px; height:72px; }
.large-avatar :deep(image) { width:42px; height:42px; }
</style>
