<script setup lang="ts">
import { computed, getCurrentInstance, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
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
const saveNotice = ref('')
const albumDenied = ref(false)
const instance = getCurrentInstance()
const canvasId = 'share-poster-' + instance?.uid
const avatarPath = '/static/share-avatar.png'
const coverPath = '/static/share-poster-cover.jpg'
const fileName = '命盘说分享海报.png'
let revision = 0
let mobileWeb = false
// #ifdef H5
mobileWeb = (matchMedia('(pointer: coarse)').matches || /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent))
// #endif
const posterFile = shallowRef<File>()
let isMiniProgram = false
// #ifdef MP-WEIXIN
isMiniProgram = true
// #endif
const saveLabel = computed(() => albumDenied.value ? '开启相册权限'
  : saving.value ? '正在保存…' : mobileWeb || isMiniProgram ? '保存到相册' : '保存海报')

// #ifdef H5
async function webImage(src: string) {
  const image = new Image()
  image.src = src
  await image.decode()
  return image
}
// #endif

// #ifdef MP-WEIXIN
function miniImage(src: string) {
  return new Promise<string>((resolve, reject) => {
    uni.getImageInfo({ src, success: image => resolve(image.path), fail: reject })
  })
}
// #endif

async function renderPoster(url: string) {
  // #ifdef H5
  const [webAvatar, cover] = await Promise.all([webImage(avatarPath), webImage(coverPath).catch(() => undefined)])
  const canvas = document.createElement('canvas')
  canvas.width = posterWidth
  canvas.height = posterHeight
  const context = canvas.getContext('2d')
  if (!context) throw new Error('Canvas unavailable')
  drawSharePoster(context, webAvatar, cover, props.title, props.summary || '', url)
  const blob = await new Promise<Blob>((resolve, reject) => {
    canvas.toBlob(value => value ? resolve(value) : reject(new Error('Poster export unavailable')), 'image/png')
  })
  return { path: URL.createObjectURL(blob), file: new File([blob], fileName, { type: 'image/png' }) }
  // #endif
  // #ifdef MP-WEIXIN
  const [localAvatar, miniCover] = await Promise.all([miniImage(avatarPath), miniImage(coverPath).catch(() => undefined)])
  return await new Promise<{ path: string; file?: File }>((resolve, reject) => {
    const context = uni.createCanvasContext(canvasId, instance?.proxy)
    drawSharePoster(context, localAvatar, miniCover, props.title, props.summary || '', url)
    const timer = setTimeout(() => reject(new Error('Canvas export timed out')), 7000)
    context.draw(false, () => {
      uni.canvasToTempFilePath({ canvasId, width: posterWidth, height: posterHeight,
        destWidth: posterWidth, destHeight: posterHeight, fileType: 'png',
        success: image => resolve({ path: image.tempFilePath }), fail: reject, complete: () => clearTimeout(timer),
      }, instance?.proxy)
    })
  })
  // #endif
}

function release(path: string) {
  // #ifdef H5
  if (path) URL.revokeObjectURL(path)
  // #endif
}

async function open() {
  const url = link.value
  if (!url || pending.value) return
  const run = ++revision
  visible.value = true
  pending.value = true
  failed.value = false
  albumDenied.value = false
  saveNotice.value = ''
  release(preview.value)
  preview.value = ''
  posterFile.value = undefined
  await nextTick()
  try {
    const result = await renderPoster(url)
    if (run === revision) {
      preview.value = result?.path || ''
      posterFile.value = result?.file
    } else if (result?.path) release(result.path)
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
  release(preview.value)
  preview.value = ''
  posterFile.value = undefined
}

function previewOriginal() {
  // #ifdef MP-WEIXIN
  if (preview.value) uni.previewImage({ urls: [preview.value] })
  // #endif
}

async function save() {
  const path = preview.value
  if (!path || saving.value) return
  const run = revision
  saveNotice.value = ''
  // #ifdef H5
  if (mobileWeb) {
    const file = posterFile.value
    const data = file ? { files: [file] } : undefined
    if (!data || !navigator.canShare?.(data) || typeof navigator.share !== 'function') {
      saveNotice.value = '长按海报，在图片菜单中选择保存到相册。'
      return
    }
    saving.value = true
    try { await navigator.share(data) }
    catch (error) {
      if (run === revision && (!(error instanceof DOMException) || error.name !== 'AbortError'))
        saveNotice.value = '长按海报，在图片菜单中选择保存到相册。'
    } finally { if (run === revision) saving.value = false }
    return
  }
  const download = document.createElement('a')
  download.download = fileName
  download.href = path
  download.click()
  // #endif
  // #ifdef MP-WEIXIN
  if (albumDenied.value) {
    uni.openSetting({ success: ({ authSetting }) => {
      if (run !== revision || !authSetting['scope.writePhotosAlbum']) return
      albumDenied.value = false
      void save()
    }, fail: () => {
      if (run === revision) saveNotice.value = '暂时无法打开相册权限设置，可以先预览原图。'
    } })
    return
  }
  saving.value = true
  uni.saveImageToPhotosAlbum({ filePath: path,
    success: () => {
      if (revision !== run) return
      saveNotice.value = '已保存到相册。可在微信扫一扫里从相册选择这张海报识别。'
      toast('海报已存入相册')
    },
    fail: () => {
      if (run !== revision) return
      saveNotice.value = '海报暂时无法存入相册，可以先预览原图。'
      uni.getSetting({ success: ({ authSetting }) => {
        if (run !== revision || authSetting['scope.writePhotosAlbum'] !== false) return
        albumDenied.value = true
        saveNotice.value = '请开启相册权限，或预览原图后长按保存。'
      } })
    },
    complete: () => { if (revision === run) saving.value = false },
  })
  // #endif
}

onMounted(() => { if (props.autoOpen) void open() })
onBeforeUnmount(close)
watch([link, () => props.title, () => props.summary], () => { if (visible.value) close() })
</script>

<template>
  <button v-if="link" class="btn" :class="{ primary }" @tap="open">分享海报</button>
  <!-- #ifdef MP-WEIXIN -->
  <canvas v-if="visible" :canvas-id="canvasId" class="poster-canvas" :style="{ width: posterWidth + 'px', height: posterHeight + 'px' }" aria-hidden="true" />
  <!-- #endif -->
  <DetailDialog v-if="visible" title="分享海报" @close="close">
    <view class="stack poster-body">
      <text v-if="pending" class="muted" role="status">正在生成海报…</text>
      <text v-else-if="failed" class="error" role="alert">海报暂时生成失败，可以重试。</text>
      <!-- #ifdef H5 -->
      <img v-else-if="preview" class="poster-preview" :src="preview" :alt="title + '的分享海报'" />
      <!-- #endif -->
      <!-- #ifdef MP-WEIXIN -->
      <image v-else-if="preview" class="poster-preview" :src="preview" mode="widthFix" :alt="title + '的分享海报'" show-menu-by-longpress />
      <!-- #endif -->
      <text v-if="saveNotice" class="muted small" role="status">{{ saveNotice }}</text>
    </view>
    <template #footer>
      <button v-if="failed" class="btn" @tap="open">重新生成</button>
      <template v-else>
        <!-- #ifdef MP-WEIXIN -->
        <button v-if="preview && saveNotice && !saving" class="btn" @tap="previewOriginal">预览原图</button>
        <!-- #endif -->
        <button class="btn primary" :disabled="!preview || saving" @tap="save">{{ saveLabel }}</button>
      </template>
    </template>
  </DetailDialog>
</template>

<style scoped>
.poster-canvas { position: fixed; left: -2000px; top: 0; pointer-events: none; }
.poster-body { justify-items: center; padding-block: 6px; }
.poster-preview { display: block; width: min(100%, 360px); max-width: 100%; border-radius: 10px; -webkit-touch-callout: default; }
</style>
