<script setup lang="ts">
import { computed, getCurrentInstance, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import DetailDialog from './DetailDialog.vue'
import { publicLink, toast, type Destination } from '../shared/navigation'
import { drawSharePoster, posterHeight, posterWidth } from '../shared/sharePoster'

const props = defineProps<{ target?: Destination; title: string; summary?: string; primary?: boolean; autoOpen?: boolean }>()
const link = computed(() => props.target ? publicLink(props.target) : '')
const visible = ref(false)
const pending = ref(false)
const saving = ref(false)
const preview = ref('')
const failed = ref(false)
const instance = getCurrentInstance()
const canvasId = 'share-poster-' + instance?.uid
const avatarPath = '/static/share-avatar.png'
let revision = 0

async function renderPoster(url: string) {
  // #ifdef H5
  const webAvatar = new Image()
  webAvatar.src = avatarPath
  await webAvatar.decode()
  const canvas = document.createElement('canvas')
  canvas.width = posterWidth
  canvas.height = posterHeight
  const context = canvas.getContext('2d')
  if (!context) throw new Error('Canvas unavailable')
  drawSharePoster(context, webAvatar, props.title, props.summary || '', url)
  return canvas.toDataURL('image/png')
  // #endif
  // #ifdef MP-WEIXIN
  const localAvatar = await new Promise<string>((resolve, reject) => {
    uni.getImageInfo({ src: avatarPath, success: image => resolve(image.path), fail: reject })
  })
  return await new Promise<string>((resolve, reject) => {
    const context = uni.createCanvasContext(canvasId, instance?.proxy)
    drawSharePoster(context, localAvatar, props.title, props.summary || '', url)
    const timer = setTimeout(() => reject(new Error('Canvas export timed out')), 7000)
    context.draw(false, () => {
      uni.canvasToTempFilePath({ canvasId, width: posterWidth, height: posterHeight,
        destWidth: posterWidth, destHeight: posterHeight, fileType: 'png',
        success: image => resolve(image.tempFilePath), fail: reject, complete: () => clearTimeout(timer),
      }, instance?.proxy)
    })
  })
  // #endif
}

async function open() {
  const url = link.value
  if (!url || pending.value) return
  const run = ++revision
  visible.value = true
  pending.value = true
  failed.value = false
  preview.value = ''
  await nextTick()
  try {
    const path = await renderPoster(url)
    if (run === revision) preview.value = path || ''
  } catch {
    if (run === revision) failed.value = true
  } finally {
    if (run === revision) pending.value = false
  }
}

function close() {
  revision++
  visible.value = false
  pending.value = false
  saving.value = false
  preview.value = ''
}

function save() {
  const path = preview.value
  if (!path || saving.value) return
  // #ifdef H5
  const download = document.createElement('a')
  download.download = '命盘说分享海报.png'
  download.href = path
  download.click()
  // #endif
  // #ifdef MP-WEIXIN
  saving.value = true
  const run = revision
  uni.saveImageToPhotosAlbum({ filePath: path,
    success: () => { if (revision === run) toast('海报已存入相册') },
    fail: () => { if (revision === run) uni.previewImage({ urls: [path] }) },
    complete: () => { if (revision === run) saving.value = false },
  })
  // #endif
}

onMounted(() => { if (props.autoOpen) void open() })
onBeforeUnmount(() => { revision++ })
watch([link, () => props.title, () => props.summary], () => { if (visible.value) close() })
</script>

<template>
  <button v-if="link" class="btn" :class="{ primary }" @tap="open">分享海报</button>
  <!-- #ifdef MP-WEIXIN -->
  <canvas v-if="visible" :canvas-id="canvasId" class="poster-canvas" aria-hidden="true" />
  <!-- #endif -->
  <DetailDialog v-if="visible" title="分享海报" @close="close">
    <view class="stack poster-body">
      <text v-if="pending" class="muted" role="status">正在生成海报…</text>
      <text v-else-if="failed" class="error" role="alert">海报暂时生成失败，可以重试。</text>
      <image v-else-if="preview" class="poster-preview" :src="preview" mode="widthFix" :alt="title + '的分享海报'" show-menu-by-longpress />
    </view>
    <template #footer>
      <button v-if="failed" class="btn" @tap="open">重新生成</button>
      <button v-else class="btn primary" :disabled="!preview || saving" @tap="save">{{ saving ? '正在保存…' : '保存海报' }}</button>
    </template>
  </DetailDialog>
</template>

<style scoped>
.poster-canvas { position: fixed; left: -2000px; top: 0; width: 600px; height: 760px; pointer-events: none; }
.poster-body { justify-items: center; padding-block: 6px; }
.poster-preview { display: block; width: min(100%, 335px); max-width: 100%; border-radius: 10px; }
</style>
