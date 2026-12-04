<script setup lang="ts">
import CopyButton from '../../components/CopyButton.vue'
import { computed, getCurrentInstance, nextTick, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import { isFavorited, toggleFavorite } from '../../features/account/favorites'
import InterpretationPanel from '../../features/divination/InterpretationPanel.vue'
import { atlasInterpretation } from '../../features/divination/privateInterpretation'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import { destination } from '../../shared/navigation'
import { cultureAtlas, type AtlasKind } from '../../features/divination/cultureCatalog'
import { usePublishedCopy } from '../../features/catalog/contentOps'
import type { LocalPhoto } from './photoInput'
// #ifdef H5
import { browserPhoto, selectBrowserPhoto, takeBrowserPhoto } from './photoInput'
import palmArt from './static/culture/palm.webp'
import faceArt from './static/culture/face.webp'
// #endif
// #ifdef MP-WEIXIN
import { miniPhoto, releaseMiniPhoto } from './photoInput'
// #endif

const props = defineProps<{ kind: AtlasKind; entry?: string; from?: string; topic?: string }>()
const atlas = computed(() => cultureAtlas[props.kind])
const copy = usePublishedCopy('atlas', computed(() => [props.kind]))
const published = computed(() => copy.value[props.kind]?.content)
const selectedId = ref(props.entry || '')
const selected = computed(() => atlas.value.entries.find(item => item.id === selectedId.value) || atlas.value.entries[0])
const detailId = ref(atlas.value.entries.some(entry => entry.id === props.entry) ? props.entry : '')
const atlasImageFailed = ref(false)
const art = computed(() => {
  // #ifdef H5
  return props.kind === 'palm' ? palmArt : faceArt
  // #endif
  // #ifdef MP-WEIXIN
  return '/pages/divination/static/culture/' + props.kind + '.webp'
  // #endif
})
const other = computed(() => props.kind === 'palm' ? 'face' : 'palm')
watch(art, () => { atlasImageFailed.value = false })
const photo = shallowRef<LocalPhoto>()
const confirmed = ref(false)
const checkOpen = ref(props.entry === 'photo')
const busy = ref(false)
const status = ref('')
const sample = ref(false)
const rotation = ref(0)
const cameraOpen = ref(false)
const cameraReady = ref(false)
const zoomOpen = ref(false)
const enlarged = ref(false)
const marking = ref(false)
type Point = { x: number; y: number }
const marks = shallowRef<Record<string, Point>>({})
const videoHost = ref<HTMLElement | { $el: HTMLElement }>()
const instance = getCurrentInstance()?.proxy
let generation = 0
let alive = true
let nativePicker = false

const dimensions = computed(() => {
  const item = photo.value
  if (!item) return
  return rotation.value % 180
    ? { width: item.height, height: item.width }
    : { width: item.width, height: item.height }
})
const previewStyle = computed(() => ({ transform: 'rotate(' + rotation.value + 'deg)' }))
const visibleMarks = computed(() => atlas.value.entries.flatMap(entry => {
  const point = marks.value[entry.id]
  if (!point) return []
  const { x, y } = rotatePoint(point, rotation.value)
  return [{ ...entry, style: { left: x + '%', top: y + '%' } }]
}))

const favoriteTarget = computed(() => destination('divination', props.kind, { entry: selected.value?.id, from: 'favorites' }))
function saveEntry() {
  const item = selected.value
  if (item) void toggleFavorite({ id: 'catalog:atlas:' + props.kind + ':' + item.id,
    title: atlas.value.title + ' · ' + item.term, to: favoriteTarget.value })
}

function openPart(id: string) {
  selectedId.value = id
  detailId.value = id
}

function rotatePoint(point: Point, degrees: number) {
  for (let turn = 0; turn < ((degrees + 360) % 360) / 90; turn++) point = { x: 100 - point.y, y: point.x }
  return point
}

function placeMark(event: Event) {
  const current = photo.value
  const id = selected.value?.id
  if (!marking.value || !current || !id) return
  const pointer = (event as TouchEvent).changedTouches?.[0] || event as MouseEvent
  const detail = (event as CustomEvent<{ x?: number; y?: number }>).detail
  const x = pointer.clientX ?? detail?.x
  const y = pointer.clientY ?? detail?.y
  if (typeof x !== 'number' || typeof y !== 'number') return
  uni.createSelectorQuery().in(instance).select('#culture-photo-frame').boundingClientRect(data => {
    const rect = Array.isArray(data) ? data[0] : data
    if (!rect?.width || !rect.height || photo.value !== current || !marking.value) return
    const point = { x: (x - (rect.left || 0)) / rect.width * 100, y: (y - (rect.top || 0)) / rect.height * 100 }
    if (point.x < 0 || point.x > 100 || point.y < 0 || point.y > 100) return
    marks.value = { ...marks.value, [id]: rotatePoint(point, -rotation.value) }
    marking.value = false
  }).exec()
}


function discard() {
  photo.value?.release()
  photo.value = undefined
  confirmed.value = false
  rotation.value = 0
  marks.value = {}
  marking.value = false
  zoomOpen.value = false
  enlarged.value = false
}

function removePhoto() {
  cancelPhotoWork()
  discard()
  status.value = '已撤回照片，本机预览和标记已清除。'
}

async function inspectPhoto(token: number, load: () => Promise<LocalPhoto>) {
  if (!alive || token !== generation) return
  busy.value = true
  status.value = '正在本机检查画面…'
  try {
    const item = await load()
    if (!alive || token !== generation) { item.release(); return }
    discard()
    photo.value = item
    sample.value = false
    status.value = '已生成本机预览，确认照片后可查看画面质量。'
  } catch (cause) {
    if (alive && token === generation) status.value = cause instanceof Error ? cause.message : '无法检查这张照片，请重新选择。'
  } finally {
    if (alive && token === generation) busy.value = false
  }
}

// #ifdef H5
let stream: MediaStream | undefined
let video: HTMLVideoElement | undefined
let dismissPicker: (() => void) | undefined

function closeCamera() {
  stream?.getTracks().forEach(track => track.stop())
  stream = undefined
  if (video) {
    video.srcObject = null
    video.remove()
    video = undefined
  }
}

async function startCamera() {
  closeCamera()
  const token = ++generation
  cameraOpen.value = true
  cameraReady.value = false
  status.value = '正在等待浏览器相机权限…'
  try {
    if (!navigator.mediaDevices?.getUserMedia) throw new Error('当前环境无法打开相机，可以从相册选图。')
    const opened = await navigator.mediaDevices.getUserMedia({
      audio: false, video: { facingMode: { ideal: props.kind === 'face' ? 'user' : 'environment' } },
    })
    if (!alive || token !== generation) { opened.getTracks().forEach(track => track.stop()); return }
    stream = opened
    await nextTick()
    const host = videoHost.value
    const element = host instanceof HTMLElement ? host : host?.$el
    if (token !== generation) { opened.getTracks().forEach(track => track.stop()); return }
    if (!element) throw new Error('无法显示取景窗口，可以从相册选图。')
    video = document.createElement('video')
    video.playsInline = true
    video.muted = true
    video.setAttribute('aria-label', '相机取景')
    video.srcObject = opened
    element.append(video)
    await video.play()
    if (alive && token === generation) {
      cameraReady.value = true
      status.value = ''
    }
  } catch (cause) {
    if (!alive || token !== generation) return
    closeCamera()
    cameraOpen.value = false
    const name = cause instanceof DOMException ? cause.name : ''
    status.value = name === 'NotAllowedError' ? '相机权限未开启，可以从相册选图。'
      : name === 'NotFoundError' ? '没有检测到相机，可以从相册选图。'
        : name === 'NotReadableError' ? '相机正被占用，可以从相册选图。'
          : cause instanceof Error ? cause.message : '相机未能打开，可以从相册选图。'
  }
}

async function capture() {
  const current = video
  if (!current || !cameraReady.value || busy.value) return
  const token = ++generation
  cameraReady.value = false
  await inspectPhoto(token, async () => {
    try {
      const file = await takeBrowserPhoto(current)
      return await browserPhoto(file)
    } finally {
      if (alive && token === generation) {
        closeCamera()
        cameraOpen.value = false
      }
    }
  })
}
// #endif

function cancelPhotoWork() {
  generation++
  // #ifdef H5
  dismissPicker?.()
  dismissPicker = undefined
  closeCamera()
  // #endif
  busy.value = false
  cameraOpen.value = false
  cameraReady.value = false
}

function leavePhotoPage() {
  const hasPreview = Boolean(photo.value)
  const wasChecking = busy.value || cameraOpen.value
  discard()
  // The native camera/album briefly hides this page while it owns the picker.
  if (nativePicker) return
  cancelPhotoWork()
  if (hasPreview) status.value = '离开页面时已清除本机预览。'
  else if (wasChecking) status.value = '离开页面时已取消本次检查。'
}

function toggleCheck() {
  checkOpen.value = !checkOpen.value
  if (checkOpen.value) return
  cancelPhotoWork()
  discard()
  sample.value = false
  status.value = ''
}

function cancelCheck() {
  cancelPhotoWork()
  status.value = '已取消本次检查。'
}

defineExpose({ leavePhotoPage })

// #ifdef H5
function stopIfHidden() {
  if (document.hidden && !dismissPicker) leavePhotoPage()
}
onMounted(() => document.addEventListener('visibilitychange', stopIfHidden))
// #endif

function choosePhoto(source: 'camera' | 'album') {
  if (busy.value || cameraOpen.value) return
  status.value = ''
  // #ifdef H5
  chooseWebPhoto(source)
  // #endif
  // #ifdef MP-WEIXIN
  chooseMiniPhoto(source)
  // #endif
}

// #ifdef H5
function chooseWebPhoto(source: 'camera' | 'album') {
  if (source === 'camera') { void startCamera(); return }
  dismissPicker?.()
  const token = ++generation
  busy.value = true
  status.value = '请在设备中选择一张照片。'
  dismissPicker = selectBrowserPhoto((file) => {
    if (!alive || token !== generation) return
    dismissPicker = undefined
    if (!file) {
      busy.value = false
      status.value = '已取消选图。'
      return
    }
    void inspectPhoto(token, () => browserPhoto(file))
  })
}
// #endif

// #ifdef MP-WEIXIN
function chooseMiniPhoto(source: 'camera' | 'album') {
  const token = ++generation
  busy.value = true
  nativePicker = true
  status.value = '请在设备中选择或拍摄一张照片。'
  uni.chooseMedia({
    count: 1, mediaType: ['image'], sourceType: [source], sizeType: ['original'],
    camera: props.kind === 'face' ? 'front' : 'back',
    success: ({ tempFiles }) => {
      const file = tempFiles[0]
      const path = file?.tempFilePath
      nativePicker = false
      if (!alive || token !== generation) { if (path) releaseMiniPhoto(path); return }
      if (!path) { busy.value = false; status.value = '没有选中照片。'; return }
      void inspectPhoto(token, async () => {
        try {
          const canvas = await new Promise<Parameters<typeof miniPhoto>[2]>((resolve, reject) => {
            uni.createSelectorQuery().in(instance).select('#culture-pixel-canvas').fields({ node: true }, result => {
              const node = (result as { node?: Parameters<typeof miniPhoto>[2] })?.node
              if (node) resolve(node)
              else reject(new Error('当前微信版本无法检查画面，可继续浏览图鉴。'))
            }).exec()
          })
          return await miniPhoto(path, file?.size || 0, canvas)
        } catch (cause) {
          releaseMiniPhoto(path)
          throw cause
        }
      })
    },
    fail: ({ errMsg }) => {
      nativePicker = false
      if (!alive || generation !== token) return
      busy.value = false
      status.value = errMsg.includes('cancel') ? '已取消。'
        : /privacy/i.test(errMsg) ? '微信隐私授权尚未完成，可继续浏览图鉴。'
          : source === 'camera' ? '相机未能打开，请检查权限或从相册选图。' : '未能打开相册，可继续浏览图鉴。'
    },
  })
}
// #endif

onUnmounted(() => {
  alive = false
  cancelPhotoWork()
  discard()
  // #ifdef H5
  document.removeEventListener('visibilitychange', stopIfHidden)
  // #endif
})

onMounted(() => {
  if (props.entry === 'photo') void nextTick(() => uni.pageScrollTo({ selector: '#culture-photo', duration: 0 }))
})
</script>

<template>
  <view class="content-width stack culture-atlas">
    <view class="atlas-heading">
      <text v-if="published" class="panel-head">{{ published.title }}</text>
      <text class="muted">{{ published?.text || atlas.description }}</text>
      <text v-if="published" class="small muted">{{ [published.source, published.asset_version].filter(Boolean).join(' · ') }}</text>
      <nav-link class="btn" :to="destination('divination', other, { from, topic })" mode="redirect">{{ cultureAtlas[other].title }}</nav-link>
    </view>
    <view class="atlas-grid">
      <view class="panel stack atlas-visual">
        <view class="atlas-map">
          <image v-if="!atlasImageFailed" :key="art" class="atlas-art" :src="art" mode="aspectFit" role="img"
            :aria-label="atlas.subject + '位置示意，下方可按部位名称查看'" lazy-load @error="atlasImageFailed = true" />
          <view v-else class="atlas-unavailable" role="status">
            <text>{{ atlas.subject }}位置图暂时无法加载，可按部位名称查看。</text>
            <button class="btn" @tap="atlasImageFailed = false">重新加载位置图</button>
          </view>
          <button v-for="(entry, index) in atlasImageFailed ? [] : atlas.entries" :key="entry.id" class="atlas-marker"
            :class="{ selected: selected?.id === entry.id }" :style="{ left: entry.x + '%', top: entry.y + '%' }"
            :aria-label="entry.name" :aria-pressed="selected?.id === entry.id" aria-haspopup="dialog"
            @tap="openPart(entry.id)" @keydown.enter.prevent="openPart(entry.id)" @keydown.space.prevent="openPart(entry.id)">
            <text class="atlas-dot atlas-number" aria-hidden="true">{{ index + 1 }}</text>
          </button>
        </view>
        <text class="muted small">原创位置示意 · 点选标记查看术语</text>
      </view>

      <view class="panel stack atlas-reading">
        <text class="panel-head">按部位查术语</text>
        <view class="atlas-parts" aria-label="可见位置">
          <button v-for="(entry, index) in atlas.entries" :key="entry.id" class="row-link atlas-part"
            :class="{ selected: selected?.id === entry.id }" :aria-pressed="selected?.id === entry.id"
            aria-haspopup="dialog" @tap="openPart(entry.id)" @keydown.enter.prevent="openPart(entry.id)" @keydown.space.prevent="openPart(entry.id)">
            <text>{{ index + 1 }} · {{ entry.name }}</text><text class="gold small">{{ entry.term }}</text>
          </button>
        </view>
      </view>
    </view>

    <DetailDialog v-if="detailId && selected" :title="selected.name" category="图鉴术语"
      :return-label="'返回' + atlas.subject + '图鉴'" @close="detailId = ''">
      <view class="stack atlas-entry">
        <text class="atlas-term">{{ selected.term }}</text>
        <text>{{ selected.place }}</text>
        <text class="muted">{{ selected.detail }}</text>
        <button class="btn atlas-favorite" :aria-pressed="isFavorited(favoriteTarget)" @tap="saveEntry">{{ isFavorited(favoriteTarget) ? '取消收藏条目' : '收藏图鉴条目' }}</button>
        <InterpretationPanel :document="atlasInterpretation(kind, selected.id)" button-only label="对照部位与出处" />
        <!-- #ifdef H5 -->
        <a class="link" :href="selected.source.url" target="_blank" rel="noopener noreferrer">{{ selected.source.title }}</a>
        <!-- #endif -->
        <!-- #ifdef MP-WEIXIN -->
        <text class="muted small">{{ selected.source.title }}</text>
        <CopyButton :value="selected.source.url" label="复制出处链接" />
        <!-- #endif -->
      </view>
    </DetailDialog>

    <view id="culture-photo" class="panel stack photo-panel">
      <view class="photo-header">
        <view class="stack photo-intro">
          <text class="panel-head">本机画面检查</text>
          <text class="muted small">可选。检查光照、清晰度和构图，照片留在本机。</text>
        </view>
        <button class="btn" role="button" tabindex="0" :aria-expanded="checkOpen" @tap="toggleCheck"
          @keydown.enter.prevent="toggleCheck">{{ checkOpen ? '关闭画面检查' : '打开画面检查' }}</button>
      </view>
      <template v-if="checkOpen">
      <view class="photo-header">
        <view class="stack photo-intro">
          <text class="muted">{{ atlas.framing }}</text>
          <text class="small">支持 JPEG、PNG、WebP，15 MB 以内，最多 2400 万像素。请选择对焦清晰、主体完整的照片。</text>
          <text class="muted small">照片和手动标记留在本机临时预览，删除、关闭检查或离开页面时会清除。</text>
        </view>
        <view class="actions photo-actions">
          <button class="btn primary" :disabled="busy || cameraOpen" @tap="choosePhoto('camera')">拍摄{{ atlas.subject }}</button>
          <button class="btn" :disabled="busy || cameraOpen" @tap="choosePhoto('album')">从相册选图</button>
          <button v-if="busy && !cameraOpen" class="link" @tap="cancelCheck">取消本次检查</button>
          <button class="btn" :aria-expanded="sample" @tap="sample = !sample">{{ sample ? '收起构图示例' : '查看构图示例' }}</button>
        </view>
      </view>
      <button v-if="selected" class="link photo-read-entry" @tap="openPart(selected.id)">读公开图鉴 · {{ selected.term }}</button>
      <text v-if="status" class="notice photo-status" role="status">{{ status }}</text>
      <view v-if="sample" class="photo-grid photo-example">
        <view class="photo-frame">
          <image class="photo-preview" :src="art" mode="aspectFit" :aria-label="atlas.subject + '构图示例'" />
          <view class="photo-guide" aria-hidden="true" />
        </view>
        <view class="stack">
          <text class="panel-head">构图示例</text>
          <text class="muted">让主体处在构图线内，边缘留出空间。可先对照示例，再拍摄或选图。</text>
        </view>
      </view>
      <!-- #ifdef H5 -->
      <view v-if="cameraOpen" class="photo-grid camera-panel">
        <view class="photo-frame">
          <view ref="videoHost" class="camera-host" />
          <view class="photo-guide" aria-hidden="true" />
        </view>
        <view class="actions">
          <button class="btn primary" :disabled="!cameraReady || busy" @tap="capture">拍下画面</button>
          <button class="btn" @tap="cancelCheck">关闭相机</button>
        </view>
      </view>
      <!-- #endif -->
      <view v-if="photo && !cameraOpen" class="photo-grid photo-result">
        <view class="stack">
          <view id="culture-photo-frame" class="photo-frame" :class="{ 'is-marking': marking }" @tap="placeMark">
            <image class="photo-preview private-photo" :src="photo.src" :style="previewStyle" mode="aspectFit" aria-label="本机照片预览" />
            <view class="photo-guide" aria-hidden="true" />
            <text v-for="mark in visibleMarks" :key="mark.id" class="photo-mark" :style="mark.style">{{ mark.name }}</text>
          </view>
          <view class="actions">
            <button v-if="selected" class="btn" :aria-pressed="marking" @tap="marking = !marking">{{ marking ? '取消标记' : '标记' + selected.name }}</button>
            <button class="link" @tap="zoomOpen = true">放大照片</button>
            <button class="btn" @tap="rotation = (rotation + 90) % 360">顺时针旋转</button>
            <button class="link photo-withdraw" @tap="removePhoto">撤回照片</button>
          </view>
          <text v-if="marking && selected" class="muted small" role="status">请点照片上你要标记「{{ selected.name }}」的位置。</text>
        </view>
        <view v-if="!confirmed" class="stack">
          <text class="panel-head">本机照片预览</text>
          <button class="btn primary photo-confirm" @tap="confirmed = true; status = ''">确认使用这张照片</button>
        </view>
        <view v-else class="stack photo-quality">
          <text class="panel-head">本次照片 · 画面检查</text>
          <text class="muted small">依据画面的明暗、边缘细节和留白给出提示。</text>
          <view class="quality-row"><text class="gold">光照</text><text>{{ photo.quality.light }}</text></view>
          <view class="quality-row"><text class="gold">清晰度</text><text>{{ photo.quality.clarity }}</text></view>
          <view class="quality-row"><text class="gold">构图</text><text>{{ photo.quality.framing }}</text></view>
          <text v-if="dimensions" class="muted small">{{ dimensions.width }} × {{ dimensions.height }} 像素</text>
          <text v-if="dimensions && (dimensions.width < 300 || dimensions.height < 300)" class="muted small">画面较小，细节检查可参考更高分辨率的照片。</text>
        </view>
      </view>
      <!-- #ifdef MP-WEIXIN -->
      <canvas id="culture-pixel-canvas" class="pixel-canvas" type="2d" aria-hidden="true" />
      <!-- #endif -->
      </template>
    </view>
    <DetailDialog v-if="photo && zoomOpen" title="本机照片" :return-label="selected ? '返回' + selected.name : '返回图鉴'"
      @close="zoomOpen = false; enlarged = false">
      <view class="stack">
        <button class="btn zoom-toggle" :aria-pressed="enlarged" @tap="enlarged = !enlarged">{{ enlarged ? '恢复原比例' : '继续放大' }}</button>
        <scroll-view scroll-x scroll-y class="photo-zoom" :show-scrollbar="false">
          <view class="photo-frame zoom-frame" :class="{ enlarged }">
            <image class="photo-preview" :src="photo.src" :style="previewStyle" mode="aspectFit" aria-label="本机照片放大预览" />
            <text v-for="mark in visibleMarks" :key="mark.id" class="photo-mark" :style="mark.style">{{ mark.name }}</text>
          </view>
        </scroll-view>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.culture-atlas { gap:18px; padding-bottom:env(safe-area-inset-bottom,0px); }
.atlas-heading { display:flex; justify-content:space-between; align-items:center; gap:10px 18px; flex-wrap:wrap; }
.atlas-grid { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:18px; }
.atlas-visual,.atlas-reading,.photo-panel { background:linear-gradient(145deg,#2b1d34,#191123); border-color:#9774497a; min-width:0; }
.atlas-visual { justify-items:center; }
.atlas-reading { align-content:start; }
.atlas-map { position:relative; width:min(100%,400px); aspect-ratio:1; overflow:hidden; background:#1b1226; border-radius:9px; }
.atlas-art { display:block; width:100%; height:100%; }
.atlas-unavailable { height:100%; display:grid; place-content:center; justify-items:center; gap:10px; padding:16px; color:var(--muted); text-align:center; }
.atlas-marker { margin:0; padding:0; position:absolute; z-index:1; transform:translate(-50%,-50%); width:36px; height:36px; border-radius:100%; display:grid; place-items:center; background:transparent; }
.atlas-marker::after { border:0; }
.atlas-marker:focus-visible { z-index:2; outline:2px solid #e6c27d; outline-offset:-1px; }
@media (min-width:1024px) {
  .atlas-marker { width:40px; height:40px; }
}
.atlas-dot { width:13px; height:13px; background:#422b4a; border:2px solid #f6d487; border-radius:100%; box-shadow:0 1px 6px #100b1c; }
.atlas-marker.selected .atlas-dot { background:#ffe0a0; outline:2px solid #231629; }
.atlas-part { min-height:46px; text-align:left; margin:0; gap:8px; background:transparent; color:inherit; border-radius:0; }
.atlas-part::after { border:0; }
.atlas-part.selected { color:#ffe0a0; }
.atlas-term { color:#faedda; font:700 clamp(25px,4vw,37px)/1.2 var(--serif); }
.photo-header { display:flex; flex-wrap:wrap; gap:14px; justify-content:space-between; align-items:center; }
.photo-intro { max-width:570px; gap:7px; }
.photo-grid { display:grid; grid-template-columns:minmax(180px,340px) minmax(0,1fr); gap:14px; align-items:start; }
.photo-frame { position:relative; aspect-ratio:1; max-width:340px; overflow:hidden; background:#160e22; border:1px solid #8a6a5380; border-radius:8px; }
.photo-preview,.camera-host { width:100%; height:100%; display:block; }
/* #ifdef H5 */
.camera-host :deep(video) { display:block; width:100%; height:100%; object-fit:contain; }
/* #endif */
.photo-guide { position:absolute; inset:11%; border:1px dashed #ffe0a4bb; border-radius:14px; pointer-events:none; }
.photo-frame.is-marking { cursor:crosshair; border-color:#ffe0a0; }
.photo-mark { position:absolute; transform:translate(-50%,-50%); padding:3px 6px; font-size:12px; color:#ffedbc; background:#271a30ed; border:1px solid #f6d487; border-radius:5px; pointer-events:none; white-space:nowrap; }
.zoom-toggle { justify-self:start; }
.photo-zoom { height:min(52vh,460px); }
.zoom-frame { width:100%; max-width:none; }
.zoom-frame.enlarged { width:180%; }
.photo-example .photo-guide::before, .photo-example .photo-guide::after { content:''; position:absolute; opacity:.6; }
.photo-example .photo-guide::before { inset:12% 50%; border-left:1px dashed #ffe0a4; }
.photo-example .photo-guide::after { inset:50% 12%; border-top:1px dashed #ffe0a4; }
.quality-row { display:grid; grid-template-columns:64px 1fr; gap:8px; padding:8px 0; border-bottom:1px solid #99754d46; }
.pixel-canvas { position:fixed; left:-400px; top:0; width:256px; height:256px; pointer-events:none; }
@media (max-width:679px) {
  .atlas-grid,.photo-grid { grid-template-columns:minmax(0,1fr); }
  .atlas-map { max-width:336px; }
  .photo-frame { width:100%; }
  .photo-actions { width:100%; }
}
</style>

<style scoped>
.atlas-marker .atlas-number { display:grid; place-items:center; width:18px; height:18px; color:#211528; background:#e3c48d; font:700 11px/1 sans-serif; }
</style>
