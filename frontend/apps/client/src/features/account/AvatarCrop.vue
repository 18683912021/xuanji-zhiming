<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import { ApiError, apiMessage, live, putImageBytes, requestId } from '../../shared/api'
import CommunityAvatar from '../social/CommunityAvatar.vue'
import { applyAvatar, avatarOwner, currentAvatar, refreshAvatar, type AvatarState } from './avatarState'
import type { AvatarPhoto } from './avatarPhoto'

const props = defineProps<{ photo: AvatarPhoto; version: number }>()
const emit = defineEmits<{ cancel: []; saved: [] }>()
const x = ref(50), y = ref(50), zoom = ref(100), turn = ref(0)
const expected = ref(props.version)
const key = ref(requestId())
const error = ref('')
const conflict = ref(false)
const saving = ref(false)
const dirty = computed(() => x.value !== 50 || y.value !== 50 || zoom.value !== 100 || turn.value !== 0)
watch([x,y,zoom,turn], () => { key.value = requestId(); error.value = '' }, { flush: 'sync' })
const picture = computed(() => {
  const w = props.photo.width, h = props.photo.height
  const side = Math.min(w,h) * 100 / zoom.value
  const rotatedW = turn.value % 2 ? h : w, rotatedH = turn.value % 2 ? w : h
  return { width: w / side * 100 + '%', height: h / side * 100 + '%',
    left: ((rotatedW / 2 - (rotatedW - side) * x.value / 100) / side * 100) + '%',
    top: ((rotatedH / 2 - (rotatedH - side) * y.value / 100) / side * 100) + '%',
    transform: 'translate(-50%, -50%) rotate(' + turn.value * 90 + 'deg)' }
})
const controls = computed(() => [
  { id: 'zoom', label: '缩放', value: zoom.value, min:100, max:300 },
  { id: 'x', label:'水平位置', value:x.value, min:0, max:100 },
  { id: 'y', label:'垂直位置', value:y.value, min:0, max:100 },
])
function adjust(id: string, value: number) {
  if (saving.value) return
  if (id === 'zoom') zoom.value = Math.max(100, Math.min(300, value))
  else if (id === 'x') x.value = Math.max(0, Math.min(100, value))
  else y.value = Math.max(0, Math.min(100, value))
}
function keyboard(event: KeyboardEvent) {
  const delta = event.shiftKey ? 10 : 2
  if (['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','=','-'].includes(event.key)) event.preventDefault()
  switch (event.key) {
    case 'ArrowLeft': adjust('x', x.value - delta); break
    case 'ArrowRight': adjust('x', x.value + delta); break
    case 'ArrowUp': adjust('y', y.value - delta); break
    case 'ArrowDown': adjust('y', y.value + delta); break
    case '+': case '=': adjust('zoom', zoom.value + delta); break
    case '-': adjust('zoom', zoom.value - delta)
  }
}
async function save() {
  if (saving.value) return
  if (!live) { error.value = '连接账号服务后可保存上传头像。'; return }
  const owner = avatarOwner.value
  if (!owner) return
  saving.value = true; error.value = ''
  try {
    const body = await props.photo.bytes()
    if (owner !== avatarOwner.value) return
    const path = '/me/avatar/upload?request_id=' + key.value + '&expected_version=' + expected.value
      + '&zoom=' + zoom.value + '&x=' + x.value + '&y=' + y.value + '&turn=' + turn.value
    const value = await putImageBytes<AvatarState>(path, body)
    if (owner !== avatarOwner.value) return
    applyAvatar(owner, value); emit('saved')
  } catch (cause) {
    error.value = apiMessage(cause)
    if (cause instanceof ApiError && cause.code === 'avatar_version_conflict') {
      try { await refreshAvatar(); expected.value = currentAvatar.value.version; key.value = requestId(); conflict.value = true }
      catch { error.value = '最新头像暂时无法读取，请恢复网络后重试。' }
    }
  } finally { saving.value = false }
}
</script>

<template>
  <DetailDialog title="裁切头像" :dirty="dirty && !saving" @close="!saving && emit('cancel')">
    <view class="stack crop-controls">
      <view class="crop-frame" role="group" aria-label="裁切预览，可用方向键移动、加减键缩放" tabindex="0" @keydown="keyboard">
        <image :src="photo.src" mode="scaleToFill" :style="picture" class="crop-image" />
      </view>
      <view v-for="item in controls" :key="item.id" class="crop-control">
        <text>{{ item.label }} · {{ item.value }}%</text>
        <view class="crop-slider"><button class="chip" :aria-label="'减小' + item.label" :disabled="saving || item.value <= item.min" @tap="adjust(item.id,item.value - 5)">−</button>
          <slider :value="item.value" :min="item.min" :max="item.max" :disabled="saving" activeColor="#dfbf83" backgroundColor="#665569"
            :block-size="18" @changing="adjust(item.id,$event.detail.value)" @change="adjust(item.id,$event.detail.value)" />
          <button class="chip" :aria-label="'增大' + item.label" :disabled="saving || item.value >= item.max" @tap="adjust(item.id,item.value + 5)">＋</button></view>
      </view>
      <button class="link" :disabled="saving" @tap="turn = (turn + 1) % 4">向右旋转 90°</button>
      <text class="muted small">预览保存在本机。确认保存后才会上传，公开范围由社区主页设置。</text>
      <view v-if="conflict" class="crop-current"><CommunityAvatar :avatar="currentAvatar.avatar" /><text>账号当前头像</text></view>
      <text v-if="error" class="error" role="alert">{{ error }}</text>
    </view>
    <template #footer><view class="actions"><button class="btn" :disabled="saving" @tap="emit('cancel')">取消裁切</button>
      <button class="btn primary" :disabled="saving" @tap="save">{{ saving ? '正在保存…' : '保存头像' }}</button></view></template>
  </DetailDialog>
</template>

<style scoped>
.crop-frame { position:relative; overflow:hidden; width:174px; height:174px; justify-self:center; margin:0 auto; border:2px solid #dec080; border-radius:50%; background:#302433; }
.crop-image { position:absolute; display:block; max-width:none; max-height:none; }
.crop-controls { gap:10px; }
.crop-control { display:grid; gap:2px; }
.crop-slider { display:grid; align-items:center; grid-template-columns:36px 1fr 36px; gap:6px; }
.crop-slider .chip { min-width:34px; min-height: var(--control-height); padding:0; }
.crop-current { display:flex; align-items:center; gap:8px; }
</style>
