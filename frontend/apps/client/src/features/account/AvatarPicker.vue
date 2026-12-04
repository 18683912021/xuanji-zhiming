<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import { ApiError, apiMessage, requestId } from '../../shared/api'
import { destination, toast } from '../../shared/navigation'
import CommunityAvatar from '../social/CommunityAvatar.vue'
import AvatarCrop from './AvatarCrop.vue'
import { selectAvatarPhoto, type AvatarPhoto } from './avatarPhoto'
import { avatarOwner, chooseAvatar, currentAvatar, refreshAvatar } from './avatarState'
import { legacyPortraits, portraitById, portraits } from './portraits'

const props = defineProps<{ appearance?: number; active?: boolean; compact?: boolean; identityCard?: boolean }>()
const emit = defineEmits<{ saved: [avatar: string] }>()
const open = ref(false)
const picking = ref(false)
const photo = shallowRef<AvatarPhoto>()
let active = true
function clearPhoto() { photo.value?.release(); photo.value = undefined }
onBeforeUnmount(() => { active = false; clearPhoto() })
watch(open, value => { if (!value) clearPhoto() })
async function pickPhoto() {
  if (picking.value || !avatarOwner.value) return
  const owner = avatarOwner.value
  picking.value = true; error.value = ''
  try {
    const file = await selectAvatarPhoto()
    if (!file) return
    if (!active || !open.value || owner !== avatarOwner.value) { file.release(); return }
    clearPhoto(); photo.value = file
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '无法读取图片，请重新选择。' }
  finally { picking.value = false }
}
function uploaded() {
  clearPhoto(); open.value = false; emit('saved', currentAvatar.value.avatar); toast('头像已保存')
}
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const selected = ref('')
const expected = ref(0)
const key = ref('')
const group = ref<'ink' | 'manga'>('ink')
const page = ref(0)
const items = computed(() => group.value === 'ink' ? portraits.slice(0, 30) : portraits.slice(30))
const pages = computed(() => Math.ceil(items.value.length / 12))
const visibleItems = computed(() => items.value.slice(page.value * 12, page.value * 12 + 12))
const title = computed(() => portraitById.get(selected.value)?.name || legacyPortraits.find(item => item.id === selected.value)?.title || '当前头像')

function changeGroup(value: 'ink' | 'manga') { group.value = value; page.value = 0 }
function select(id: string) { selected.value = id; key.value = requestId(); error.value = '' }
function reset() {
  select(currentAvatar.value.avatar)
  expected.value = currentAvatar.value.version
  const index = portraits.findIndex(item => item.id === selected.value)
  changeGroup(index >= 30 ? 'manga' : 'ink')
  if (index >= 0 && index < 30) page.value = Math.floor(index / 12)
}
async function show() {
  if (open.value) return
  open.value = true
  reset()
  if (!avatarOwner.value) return
  loading.value = true
  const owner = avatarOwner.value
  try { await refreshAvatar(); if (owner === avatarOwner.value) reset() }
  catch (cause) { error.value = apiMessage(cause) }
  finally { loading.value = false }
}
watch([avatarOwner, () => props.appearance, () => props.active], ([owner]) => {
  if (owner && props.active !== false) void refreshAvatar().catch(() => undefined)
}, { immediate: true })
watch(avatarOwner, () => { open.value = false })
async function save() {
  if (!avatarOwner.value || saving.value || loading.value) return
  const owner = avatarOwner.value
  saving.value = true
  try {
    await chooseAvatar(selected.value, expected.value, key.value)
    if (owner !== avatarOwner.value) return
    open.value = false
    emit('saved', currentAvatar.value.avatar)
    toast('头像已保存')
  } catch (cause) {
    error.value = apiMessage(cause)
    if (cause instanceof ApiError && cause.code === 'avatar_version_conflict') {
      await refreshAvatar().catch(() => undefined)
      expected.value = currentAvatar.value.version
      key.value = requestId()
    }
  } finally { saving.value = false }
}
</script>

<template>
  <button class="avatar-entry" :class="{ 'identity-avatar': identityCard }" aria-label="更换头像" @tap="show">
    <CommunityAvatar :avatar="avatarOwner ? currentAvatar.avatar : undefined" :large="!compact" />
    <text v-if="!identityCard">{{ avatarOwner ? '更换头像' : '浏览系统头像' }}</text>
  </button>
  <DetailDialog v-if="open" title="选择头像" @close="open = false">
    <view class="avatar-dialog stack">
      <view class="avatar-preview"><CommunityAvatar :avatar="selected" preview /><view>
        <text class="panel-head block">{{ title }}</text><text class="muted small">{{ portraitById.has(selected) ? selected : '账号头像' }}</text>
      </view></view>
      <view v-if="avatarOwner" class="upload-choice">
        <button class="btn" :disabled="picking || saving || loading" @tap="pickPhoto">上传自己的图片</button>
        <text class="muted small">JPEG、PNG、WebP · 最多 5 MiB、1200 万像素</text>
      </view>
      <text class="field-label">系统头像</text>
      <view class="chips avatar-groups">
        <button class="chip" :class="{selected:group === 'ink'}" @tap="changeGroup('ink')">东方插画 · 30</button>
        <button class="chip" :class="{selected:group === 'manga'}" @tap="changeGroup('manga')">漫画 · 4</button>
      </view>
      <view class="portrait-grid">
        <button v-for="item in visibleItems" :key="item.id" class="portrait-choice" :class="{chosen:selected === item.id}"
          :aria-label="item.id + ' ' + item.name" :aria-pressed="selected === item.id" :disabled="loading || saving" @tap="select(item.id)">
          <CommunityAvatar :avatar="item.id" /><text>{{ item.name }}</text>
        </button>
      </view>
      <view v-if="pages > 1" class="avatar-paging">
        <button class="link" :disabled="page === 0" @tap="page--">上一页</button>
        <text class="muted small">{{ page + 1 }} / {{ pages }}</text>
        <button class="link" :disabled="page + 1 >= pages" @tap="page++">下一页</button>
      </view>
      <button v-if="avatarOwner" class="link" :disabled="loading || saving" @tap="select(currentAvatar.legacy_id)">恢复原始图标</button>
      <view v-if="error && expected !== 0" class="avatar-preview"><CommunityAvatar :avatar="currentAvatar.avatar" /><text>账号当前头像</text></view>
      <text v-if="error" class="error" role="alert">{{ error }}</text>
    </view>
    <template #footer>
      <button v-if="avatarOwner" class="btn primary" :disabled="saving || loading || selected === currentAvatar.avatar" @tap="save">{{ saving ? '正在保存…' : '使用此头像' }}</button>
      <NavLink v-else class="btn primary" :to="destination('login', undefined, { nextView:'public-edit' })">登录后使用此头像</NavLink>
    </template>
    <AvatarCrop v-if="photo" :photo="photo" :version="expected" @cancel="clearPhoto" @saved="uploaded" />
  </DetailDialog>
</template>

<style scoped>
.identity-avatar :deep(.community-avatar) { width:60px; height:60px; }
.avatar-entry { display:inline-flex; align-items:center; justify-self:start; gap:12px; background:transparent; color:var(--gold); padding:2px; }
.upload-choice { display:grid; justify-items:start; gap:5px; }
.avatar-preview,.avatar-paging { display:flex; align-items:center; justify-content:center; gap:16px; }
.avatar-preview { justify-content:flex-start; }
.avatar-dialog { gap:14px; }
.portrait-grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:7px; }
.portrait-choice { display:grid; justify-items:center; align-content:center; gap:4px; padding:7px 2px; min-width:0; border:1px solid #766379; border-radius:10px; background:#281d33; color:#ebe1ea; font-size:13px; line-height:1.35; }
.portrait-choice.chosen { border-color:#efc97e; box-shadow:inset 0 0 0 1px #efc97e; background:#403040; }
.avatar-paging .link,.avatar-groups .chip { min-height: var(--control-height); }
@media(max-width:350px){.portrait-grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(min-width:680px){.portrait-grid{grid-template-columns:repeat(6,minmax(0,1fr))}}
</style>
