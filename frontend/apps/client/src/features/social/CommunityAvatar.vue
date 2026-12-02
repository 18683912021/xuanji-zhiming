<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import ArtworkThumbnail from '../../components/ArtworkThumbnail.vue'
import { accountImageData, identity } from '../../shared/api'
import { avatarMediaPath, avatarVisibilityRevision, legacyPortraits, portraitById, portraitUrl } from '../account/portraits'

const props = defineProps<{ avatar?: string; large?: boolean; preview?: boolean }>()
const portrait = computed(() => portraitById.get(props.avatar || ''))
const symbol = computed(() => legacyPortraits.find(item => item.id === props.avatar))
const size = computed(() => props.large || props.preview ? 192 : 96)
const path = computed(() => avatarMediaPath(props.avatar, size.value))
const uploaded = ref('')
watch([path, () => identity.value?.id, avatarVisibilityRevision], ([url], _, cleanup) => {
  let active = true
  cleanup(() => { active = false })
  uploaded.value = ''
  if (url) void accountImageData(url).then(value => { if (active) uploaded.value = value }).catch(() => undefined)
}, { immediate: true, flush: 'sync' })
const label = computed(() => portrait.value?.name || symbol.value?.title || (path.value ? '自选照片头像' : '用户头像'))
const src = computed(() => uploaded.value || (props.avatar && portraitUrl(props.avatar, size.value)))
</script>

<template>
  <view class="community-avatar" :class="{ 'large-avatar': large, 'preview-avatar': preview }" role="img" :aria-label="label">
    <ArtworkThumbnail v-if="portrait || path" :src="src" :eager="large || preview" round fill><text>{{ portrait?.name.slice(0, 1) || '像' }}</text></ArtworkThumbnail>
    <AppIcon v-else :name="symbol?.icon || 'user'" />
  </view>
</template>

<style scoped>
.community-avatar { display:grid; place-items:center; flex-shrink:0; width:40px; height:40px; overflow:hidden; border-radius:50%; border:1px solid #d6b66c9e; color:#f5dfb8; background:radial-gradient(circle at 28% 17%,#745470bc,#221629 76%); }
.community-avatar :deep(.app-icon) { width:58%; height:58%; }
.large-avatar { width:72px; height:72px; }
.preview-avatar { width:112px; height:112px; font-size:26px; }
</style>
