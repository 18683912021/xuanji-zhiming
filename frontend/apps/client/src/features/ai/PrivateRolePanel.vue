<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { ApiError, apiMessage, identity, live, requestId } from '../../shared/api'
import { silkTexture } from '../../shared/artwork'
import { back, confirmAction, destination } from '../../shared/navigation'
// #ifdef H5
import { releaseModalHistory } from '../../shared/modalHistory'
// #endif
import { account } from '../account/state'
import { officialRoles, privateRoles, roles, type Role } from './state'
import { remoteRoles } from './remote'
import { privateRoleDrafts, refreshPrivateRoles, removePrivateRole, roleProfile, savePrivateRole } from './privateRoles'

const props = defineProps<{ editing: boolean; roleId?: string; loading: boolean }>()
const current = computed(() => roles.value.find(item => item.id === props.roleId && item.privateRole))
const items = computed(() => roles.value.filter(item => item.privateRole))
const draft = ref(roleProfile())
const questions = ref('')
const step = ref(1)
const pending = ref(false)
const error = ref('')
const key = ref(requestId())
const version = ref<number>()
const closing = ref(false)
const ready = ref(false)
const slot = computed(() => props.roleId || 'new')
const glyph = computed(() => officialRoles.find(item => item.id === draft.value.avatar)?.glyph)
const scope = computed(() => remoteRoles.value[draft.value.domain])
const valid = computed(() => draft.value.name.trim() && draft.value.opening.trim())
const dirty = computed(() => {
  const initial = roleProfile(current.value)
  return JSON.stringify(draft.value) !== JSON.stringify(initial) || questions.value !== initial.questions.join('\n')
})
const versionChanged = computed(() => !!current.value && version.value !== current.value.version)
const parsedQuestions = computed(() => questions.value.split('\n').map(value => value.trim()).filter(Boolean)
  .slice(0, 4).map(value => value.slice(0, 72)))

function clearDraft() {
  const drafts = { ...privateRoleDrafts.state.value }
  if (!(slot.value in drafts)) return
  delete drafts[slot.value]
  privateRoleDrafts.write(drafts)
}

watch([slot, () => identity.value?.id], () => { ready.value = false; closing.value = false; error.value = '' })
watch([current, () => props.loading, slot, () => identity.value?.id], ([item, loading]) => {
  if (ready.value || loading || !props.editing || !account.state.value || (props.roleId && !item)) return
  const saved = privateRoleDrafts.state.value[slot.value]
  draft.value = saved?.profile || roleProfile(item)
  questions.value = saved?.questions ?? draft.value.questions.join('\n')
  key.value = saved?.key || requestId()
  version.value = saved ? saved.version : item?.version
  step.value = saved?.step || 1
  ready.value = true
}, { immediate: true })
watch([draft, questions, step, version], () => {
  if (!ready.value || !account.state.value || (props.roleId && !current.value)) return
  if (!dirty.value) { clearDraft(); return }
  privateRoleDrafts.write({ ...privateRoleDrafts.state.value, [slot.value]: {
    profile: { ...draft.value }, questions: questions.value, step: step.value, version: version.value, key: key.value,
  } })
}, { deep: true })

async function leave(discard = false) {
  if (pending.value) return
  if (discard) clearDraft()
  closing.value = false
  await nextTick()
  // #ifdef H5
  await releaseModalHistory()
  // #endif
  void back(destination('ai', 'custom'))
}

async function save() {
  if (!valid.value || pending.value || versionChanged.value) return
  pending.value = true
  error.value = ''
  try {
    const item = await savePrivateRole({
      ...draft.value, questions: parsedQuestions.value,
    }, props.roleId, key.value, version.value)
    if (item) {
      ready.value = false
      clearDraft()
      void back(destination('ai', 'custom'))
    }
  } catch (cause) {
    error.value = apiMessage(cause)
    if (cause instanceof ApiError && cause.code === 'private_role_version_changed')
      await refreshPrivateRoles().catch(() => undefined)
  } finally {
    pending.value = false
  }
}

function remove(item: Role) {
  confirmAction('删除私有角色', '删除后无法用这个角色新建对话，已有会话仍可回看和继续。', async () => {
    try { await removePrivateRole(item.id) } catch (cause) { error.value = apiMessage(cause) }
  })
}

async function importRole(item: Role) {
  if (pending.value) return
  pending.value = true
  error.value = ''
  try {
    const loaded = await savePrivateRole(roleProfile(item), undefined, 'device-role:' + item.id)
    if (loaded) privateRoles.write(privateRoles.state.value.filter(role => role.id !== item.id))
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <view class="stack">
    <text v-if="error" class="error" role="alert">{{ error }}</text>
    <text v-if="loading" class="muted">正在读取角色…</text>
    <view v-else-if="!account.state.value" class="panel stack">
      <text>登录后可管理账号中的私有角色。</text>
      <NavLink class="btn primary" :to="destination('login', undefined, { next: 'ai', nextView: 'custom' })">去登录</NavLink>
    </view>
    <template v-else-if="!editing">
      <view class="actions"><NavLink class="btn primary" :to="destination('ai', 'role-edit')">创建私有角色</NavLink></view>
      <text v-if="!items.length" class="muted">你还没有私有角色。</text>
      <view v-for="item in items" :key="item.id" class="panel private-role-row">
        <NavLink class="role-identity" :to="destination('ai', 'role', { id: item.id })">
          <view class="avatar"><AppIcon :glyph="item.glyph" /></view>
          <view class="role-details"><text class="panel-head">{{ item.name }}</text>
            <text class="small muted">{{ officialRoles.find(role => role.id === item.domain)?.name }} · 第 {{ item.version }} 版</text></view>
        </NavLink>
        <view class="actions">
          <NavLink class="link" :to="destination('ai', 'role-edit', { id: item.id })">编辑</NavLink>
          <button class="link" @tap="remove(item)">删除</button>
        </view>
      </view>
      <view v-if="live && privateRoles.state.value.length" class="panel stack">
        <text class="section-title">旧版设备角色</text>
        <text class="muted">选择要同步到当前账号的角色。旧对话可在原设备回看。</text>
        <view v-for="item in privateRoles.state.value" :key="item.id" class="row">
          <text>{{ item.name }}</text><button class="btn" :disabled="pending" @tap="importRole(item)">同步此角色</button>
        </view>
      </view>
    </template>
    <view v-else-if="roleId && !current" class="panel stack">
      <text>该角色已删除或无权编辑。</text>
      <NavLink class="btn" :to="destination('ai', 'custom')">返回私有角色</NavLink>
    </view>
    <view v-else class="role-editor" :class="{ 'role-step-two': step === 2 }">
      <view class="panel stack">
        <view class="role-editor-heading"><text class="gold small">第 {{ step }} 步 / 共 2 步</text>
          <button class="link" :disabled="pending" @tap="dirty ? closing = true : leave()">关闭编辑</button></view>
        <view v-if="versionChanged" class="notice stack">
          <text>角色已有新版，仍可查看刚才的草稿。</text>
          <button class="link" @tap="version = current?.version; error = ''">保留草稿并基于新版继续</button>
        </view>
        <view class="stack role-step-first">
          <text class="section-title">角色与领域</text>
          <view><text class="field-label">角色名称</text>
            <input v-model="draft.name" class="field" maxlength="24" placeholder="例如 观星笔记" /></view>
          <SelectField v-model="draft.domain" label="专业领域" :options="officialRoles.map(item => ({ value: item.id, label: item.specialty }))" />
          <text class="small muted">{{ scope?.reading_labels?.length ? '可关联 · ' + scope.reading_labels.join('、') : officialRoles.find(item => item.id === draft.domain)?.specialty }}</text>
          <view class="stack"><text class="field-label">角色头像</text>
            <view class="actions"><button v-for="item in officialRoles" :key="item.id" class="portrait avatar"
              :class="{ selected: draft.avatar === item.id }" :aria-label="item.name + '头像'" :aria-pressed="draft.avatar === item.id"
              @tap="draft.avatar = item.id"><AppIcon :glyph="item.glyph" /></button></view>
          </view>
          <button class="btn primary step-next" :disabled="!draft.name.trim()" @tap="step = 2">下一步</button>
        </view>
        <view class="stack role-step-last">
          <text class="section-title">开场与表达</text>
          <view><text class="field-label">开场白</text><textarea v-model="draft.opening" class="field area" maxlength="180" placeholder="新对话打开时显示的第一句话" /></view>
          <view><text class="field-label">擅长的主题（选填）</text><input v-model="draft.expertise" class="field" maxlength="120" placeholder="例如 喜欢用生活例子解释相位" /></view>
          <view><text class="field-label">建议问题（每行一条，最多 4 条）</text><textarea v-model="questions" class="field area" maxlength="288" placeholder="例如 第七宫可以怎么看？" /></view>
          <view class="actions"><button class="btn step-back" @tap="step = 1">上一步</button>
            <button class="btn primary" :disabled="!valid || pending || versionChanged" @tap="save">{{ pending ? '正在保存…' : '保存私有角色' }}</button>
          </view>
        </view>
      </view>
      <view class="panel stack role-preview">
        <image class="role-paper" :src="silkTexture" mode="aspectFill" />
        <text class="small gold">对话预览</text>
        <text class="small muted">仅自己可见</text>
        <view class="avatar"><AppIcon :glyph="glyph" /></view>
        <text class="panel-head">{{ draft.name || '角色名称' }}</text>
        <text class="muted">{{ draft.expertise || scope?.scope || '先选定角色服务的领域' }}</text>
        <text class="role-opening">{{ draft.opening || '保存后，开场白会显示在新对话里。' }}</text>
        <text v-for="(question, index) in parsedQuestions" :key="index" class="small gold">{{ question }}</text>
      </view>
    </view>
    <DetailDialog v-if="closing" title="退出角色编辑" return-label="继续编辑" @close="closing = false">
      <view class="stack">
        <text>可以保留这份草稿，下次从当前步骤继续。</text>
        <view class="actions">
          <button class="btn primary" @tap="leave()">保留草稿并退出</button>
          <button class="btn" @tap="leave(true)">放弃草稿并退出</button>
        </view>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.private-role-row,.role-identity { display:flex; align-items:center; gap:12px; min-width:0; }
.private-role-row { justify-content:space-between; flex-wrap:wrap; }
.role-details { display:grid; gap:4px; overflow-wrap:anywhere; }
.avatar :deep(image) { width:24px; height:24px; }
.role-editor { display:grid; gap:18px; align-items:start; }
.role-editor-heading { display:flex; align-items:center; justify-content:space-between; gap:12px; }
.role-preview { position:relative; isolation:isolate; overflow:hidden; background:linear-gradient(145deg,#332344df,#1a1125e8); border-color:#8c7350; overflow-wrap:anywhere; }
.role-paper { position:absolute; inset:0; width:100%; height:100%; z-index:-1; opacity:.26; pointer-events:none; }
.role-opening { background:#100b1c7a; border:1px solid #625174; border-radius:10px; padding:10px 12px; }
.portrait.selected { border-color:#f1d796; box-shadow:0 0 13px #d6b66c42; }
.role-step-last,.role-preview { display:none; }
.role-step-two .role-step-first { display:none; }
.role-step-two .role-step-last,.role-step-two .role-preview { display:grid; }
/* #ifdef H5 */
@media (min-width: 768px) {
  .role-editor { grid-template-columns:minmax(0,1.2fr) minmax(0,1fr); }
  .role-preview { position:sticky; top:calc(var(--shell-header-height) + 16px); }
}
/* #endif */
</style>
