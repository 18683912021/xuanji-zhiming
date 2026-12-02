<script setup lang="ts">
import { computed, ref } from 'vue'
import AppSwitch from '../../components/AppSwitch.vue'
import SelectField from '../../components/SelectField.vue'
import { apiMessage, identity } from '../../shared/api'
import { back, destination, go, toast, type Destination } from '../../shared/navigation'
import { signById, signs } from '../../features/catalog/zodiac'
import CommunityAvatar from '../../features/social/CommunityAvatar.vue'
import AvatarPicker from '../../features/account/AvatarPicker.vue'
import { publicPreview, putCommunity, type OwnProfile } from '../../features/social/community'

const props = defineProps<{ original: OwnProfile; birthdaySetup?: boolean; returnTo?: Destination }>()
const emit = defineEmits<{ saved: []; cancel: [] }>()
const { account_id, suspended, ...settings } = props.original
const draft = ref(settings)
const error = ref('')
const saving = ref(false)
const month = ref(draft.value.birthday?.slice(0, 2) || '')
const day = ref(draft.value.birthday?.slice(3) || '')
const dayCount = computed(() => month.value ? new Date(2000, Number(month.value), 0).getDate() : 0)
const dateOptions = (size: number, unit: string) => [{ value: '', label: '未填写' }, ...Array.from({ length: size }, (_, i) => ({
  value: String(i + 1).padStart(2, '0'), label: i + 1 + unit,
}))]
const types = ['ISTJ','ISFJ','INFJ','INTJ','ISTP','ISFP','INFP','INTP','ESTP','ESFP','ENFP','ENTP','ESTJ','ESFJ','ENFJ','ENTJ']
const dateLabel = computed(() => month.value && day.value && Number(day.value) <= dayCount.value ? month.value + '-' + day.value : '')
const preview = computed(() => publicPreview({ ...draft.value, birthday: dateLabel.value || null }, suspended))
const signChoices = [{ value: '', label: '未填写' }, ...signs.map(value => ({ value: value.id, label: value.name }))]

function useAccountValues() {
  const owner = identity.value
  if (!owner || owner.id !== account_id) return
  const birth = String(owner.details?.birth || '')
  if (owner.display_name) draft.value.nickname = owner.display_name.slice(0, 24)
  if (/^\d{4}-\d{2}-\d{2}$/.test(birth)) {
    month.value = birth.slice(5, 7)
    day.value = birth.slice(8, 10)
  }
  const type = String(owner.details?.mbti || '')
  if (types.includes(type)) draft.value.personality = type
}

async function save() {
  if (saving.value) return
  if (props.birthdaySetup && (!draft.value.enabled || !draft.value.show_birthday)) {
    error.value = '请确认开放主页和公开生日月日。'
    return
  }
  if (draft.value.show_birthday && !dateLabel.value) {
    error.value = '请选择要公开的生日月日，或关闭此字段。'
    return
  }
  if (draft.value.show_gender && !draft.value.gender) { error.value = '请选择本人性别，或关闭公开。'; return }
  error.value = ''
  saving.value = true
  try {
    await putCommunity({ ...draft.value, sign: draft.value.sign || null,
      birthday: dateLabel.value || null, personality: draft.value.personality || null })
    if (identity.value?.id !== account_id) return
    toast('公开范围已保存。')
    if (props.birthdaySetup) emit('saved')
    else if (props.returnTo) void back(props.returnTo)
    else go(destination('social', 'person', { id: 'self' }), 'replace')
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally { saving.value = false }
}
</script>

<template>
  <view class="profile-edit-grid">
    <view class="panel stack community-preview">
      <text class="gold small">别人看到的我</text>
      <template v-if="preview">
        <CommunityAvatar :avatar="preview.avatar" large />
        <text class="panel-head">{{ preview.nickname || '观星人' }}</text>
        <text v-if="preview.bio">{{ preview.bio }}</text>
        <view class="chips">
          <text v-if="preview.sign" class="gold">{{ signById(preview.sign).name }}</text>
          <text v-if="preview.birthday" class="gold">生日 {{ preview.birthday }}</text>
          <text v-if="preview.gender" class="gold">性别 {{ preview.gender }}</text>
          <text v-if="preview.personality" class="gold">{{ preview.personality }}</text>
        </view>
      </template>
      <text v-else class="muted">此主页当前不可访问。</text>
    </view>
    <view class="panel stack community-editor">
      <view class="switch-row"><view><text class="panel-head block">开放我的主页</text>
        <text class="muted small">开启后，访客可看到你选择公开的字段及已发布动态。</text></view>
        <AppSwitch label="开放我的主页" :checked="draft.enabled" @change="draft.enabled = $event" />
      </view>
      <text v-if="suspended" class="notice">主页当前由社区审核隐藏。你仍可以调整资料。</text>
      <template v-if="!birthdaySetup">
      <button class="link apply-account" @tap="useAccountValues">填入已有昵称、生日月日和类型</button>
      <view class="profile-field stack">
        <view class="switch-row"><text class="field-label">公开昵称</text>
          <AppSwitch label="公开昵称" :checked="draft.show_nickname" @change="draft.show_nickname = $event" /></view>
        <input v-model="draft.nickname" class="field community-name" maxlength="24" placeholder="给社区主页留一个称呼" />
      </view>
      <view class="profile-field stack">
        <view class="switch-row"><text class="field-label">公开头像</text>
          <AppSwitch label="公开头像" :checked="draft.show_avatar" @change="draft.show_avatar = $event" /></view>
        <AvatarPicker compact @saved="draft.avatar = $event" />
      </view>
      <view class="profile-field stack">
        <view class="switch-row"><text class="field-label">公开签名</text>
          <AppSwitch label="公开签名" :checked="draft.show_bio" @change="draft.show_bio = $event" /></view>
        <textarea v-model="draft.bio" class="field area" maxlength="120" placeholder="可只写一句兴趣介绍" />
      </view>
      <view class="profile-field stack">
        <view class="switch-row"><text class="field-label">公开星座</text>
          <AppSwitch label="公开星座" :checked="draft.show_sign" @change="draft.show_sign = $event" /></view>
        <SelectField label="星座" :model-value="draft.sign || ''" :options="signChoices" @update:model-value="draft.sign = $event" />
      </view>
      </template>
      <view class="profile-field stack">
        <view class="switch-row"><text class="field-label">公开生日月日</text>
          <AppSwitch label="公开生日月日" :checked="draft.show_birthday" @change="draft.show_birthday = $event" /></view>
        <view class="cols-2">
          <SelectField v-model="month" label="月份" :options="dateOptions(12, ' 月')" />
          <SelectField v-model="day" label="日期" :options="dateOptions(dayCount, ' 日')" />
        </view>
      </view>
      <view v-if="!birthdaySetup" class="profile-field stack">
        <view class="switch-row"><text class="field-label">公开本人性别</text>
          <AppSwitch label="公开本人性别" :checked="!!draft.show_gender" @change="draft.show_gender = $event" /></view>
        <SelectField v-if="draft.show_gender" label="在社区显示的本人性别" :model-value="draft.gender || ''"
          :options="['', '女', '男', '其他'].map(value => ({ value, label: value || '请选择' }))" @update:model-value="draft.gender = $event || null" />
        <text class="muted small">自行选择要公开的值。更换默认出生档案只影响本人账户页。</text>
      </view>
      <view v-if="!birthdaySetup" class="profile-field stack">
        <view class="switch-row"><text class="field-label">公开四维类型</text>
          <AppSwitch label="公开四维类型" :checked="draft.show_personality" @change="draft.show_personality = $event" /></view>
        <SelectField label="四维类型" :model-value="draft.personality || ''"
          :options="['', ...types].map(item => ({value:item,label:item || '未填写'}))" @update:model-value="draft.personality = $event" />
      </view>
      <text v-if="error" class="error" role="alert">{{ error }}</text>
      <view class="actions">
        <button class="btn primary" :disabled="saving" @tap="save">{{ saving ? '正在保存…' : birthdaySetup ? '保存公开范围并返回' : '保存公开范围' }}</button>
        <button v-if="birthdaySetup" class="link" :disabled="saving" @tap="emit('cancel')">取消</button>
      </view>
    </view>
  </view>
</template>

<style scoped>
.profile-edit-grid { display:grid; gap:16px; align-items:start; }
.community-editor,.community-preview { background:linear-gradient(145deg,#30213cdd,#191122e8); border-color:#ae8e6266; box-shadow:0 12px 26px #0d08116e,inset 0 1px #d6b66c29; }
.profile-field { border-top:1px solid #ad895e3b; padding-top:12px; gap:8px; }
.profile-field .field-label { margin:0; }
.apply-account { justify-self:start; text-align:left; }
/* #ifdef H5 */
@media (min-width: 768px) {
  .profile-edit-grid { grid-template-columns:minmax(0,1.4fr) minmax(260px,.8fr); grid-template-areas:"editor preview"; }
  .community-editor { grid-area:editor; }
  .community-preview { grid-area:preview; position:sticky; top:calc(var(--shell-header-height) + 16px); }
}
/* #endif */
</style>
