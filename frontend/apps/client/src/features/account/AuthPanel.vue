<script setup lang="ts">
import { onHide } from '@dcloudio/uni-app'
import { computed, onMounted, ref, watch } from 'vue'
import NavLink from '../../components/NavLink.vue'
import AppSwitch from '../../components/AppSwitch.vue'
import { apiMessage, authenticate, authenticateWechat, authStatus, identity, live, restoreIdentity } from '../../shared/api'
import { destination, go, toast, type Query } from '../../shared/navigation'
import AuthField from './AuthField.vue'
import AuthLayout from './AuthLayout.vue'
import { emailPattern, finishAuth, guestReading, minPasswordLength, refreshAccountData, usernamePattern } from './authFlow'
import { profileTaskLabel, returnFromProfileEditor } from './profileFlow'

const props = defineProps<{ mode: 'login' | 'register'; query: Query }>()
const registering = computed(() => props.mode === 'register')
const title = computed(() => registering.value ? '创建账号' : '账号登录')
const profileTask = computed(() => profileTaskLabel(props.query))
const identifier = ref('')
const nickname = ref('')
const password = ref('')
const confirmation = ref('')
const invite = ref('')
const inviteFromLink = computed(() => props.query.invite)
watch(inviteFromLink, code => { invite.value = code?.slice(0, 12) || '' }, { immediate: true })
onHide(() => {
  password.value = ''
  confirmation.value = ''
})
const pending = ref(false)
const status = ref<{ email_codes: boolean; wechat_login: boolean }>()
const error = ref('')
const fieldError = ref<{ id: string; message: string; request: number }>()
let validationRequest = 0

function invalid(id: string, message: string) {
  fieldError.value = { id, message, request: ++validationRequest }
}
const carry = ref(true)
const statusProblem = ref(false)
const switching = ref(false)
const member = computed(() => identity.value && !identity.value.is_guest ? identity.value : null)
const statusPending = ref(false)
const reading = computed(() => guestReading(props.query))
const canCarry = computed(() => Boolean(identity.value?.is_guest && reading.value))
const redirectQuery = computed(() => {
  const { reset, identifier: _identifier, ...query } = props.query
  return query
})

async function checkStatus() {
  if (statusPending.value) return
  statusPending.value = true
  statusProblem.value = false
  try { status.value = await authStatus() }
  catch { statusProblem.value = true }
  finally { statusPending.value = false }
}

onMounted(() => {
  identifier.value = props.query.identifier || ''
  if (live) {
    void restoreIdentity(true)
    void checkStatus()
  }
})

async function submit(withWechat = false) {
  if (!live || pending.value || (member.value && (registering.value || !switching.value))) return
  if (withWechat && !status.value?.wechat_login) return
  error.value = ''
  fieldError.value = undefined
  const name = identifier.value.trim()
  if (!withWechat) {
    if (registering.value ? !usernamePattern.test(name) : !(usernamePattern.test(name) || emailPattern.test(name))) {
      return invalid('account-identifier', registering.value ? '请填写符合规则的用户名。' : '请输入用户名或有效的邮箱。')
    }
    if (registering.value && [...password.value].length < minPasswordLength) {
      return invalid('account-password', '密码至少需要 ' + minPasswordLength + ' 个字符。')
    }
    if (!password.value) return invalid('account-password', '请输入密码。')
    if (registering.value && confirmation.value !== password.value) return invalid('account-confirm-password', '两次输入的密码不一致。')
  }
  const inviteCode = invite.value.trim().toUpperCase() || undefined
  if ((registering.value || withWechat) && inviteCode && !/^[A-F0-9]{12}$/.test(inviteCode)) {
    return invalid('account-invite', '邀请码是 12 位字母或数字，可以留空。')
  }
  pending.value = true
  try {
    await restoreIdentity()
    const visitor = identity.value?.is_guest ? identity.value.id : undefined
    const selectedReading = visitor && carry.value ? reading.value : undefined
    const result = withWechat
      ? await authenticateWechat(selectedReading, carry.value, inviteCode)
      : registering.value
        ? await authenticate('register', { username: name, password: password.value, display_name: nickname.value.trim() || undefined, invite_code: inviteCode }, undefined, carry.value)
        : await authenticate('login', { identifier: name, password: password.value }, selectedReading)
    password.value = ''
    confirmation.value = ''
    if (result.invitation === 'credited') toast('好友邀请已记录。')
    if (result.invitation === 'inactive') toast('邀请活动已暂停，账号已创建。')
    const lostReading = Boolean(visitor && reading.value && result.account.id !== visitor && !result.handoff_reading_id)
    if (props.query.next !== 'ai') void refreshAccountData()
    if (withWechat && !result.account.username) {
      go(destination('security', 'credentials', {
        ...props.query, onboarding: '1', relocated: result.handoff_reading_id || undefined, lostReading: lostReading ? '1' : undefined,
      }), 'replace')
    } else {
      void finishAuth(props.query, result.handoff_reading_id, lostReading)
    }
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <AuthLayout :title="title"
    :description="profileTask ? '登录后继续' + profileTask + '，使用自己的出生档案。' : registering ? '创建后即可用用户名登录，邮箱可稍后绑定。' : '登录后继续查看你的档案、测算和对话。'">
    <button v-if="profileTask" class="auth-text-link action-button" :disabled="pending" @tap="returnFromProfileEditor(query)">{{ query.returnSample ? '返回公开示例' : '返回' + profileTask }}</button>
    <text v-if="!live" role="status" class="auth-advice">当前无法连接账号服务，请在连接网络后重试。</text>
    <view v-else-if="member && (registering || !switching)" class="credential-form">
      <text class="auth-advice">已登录 {{ member.display_name }}{{ member.username ? ' · ' + member.username : '' }}</text>
      <button class="auth-submit" @tap="finishAuth(query)">继续使用当前账号</button>
      <button v-if="!registering" class="auth-secondary" @tap="switching = true">切换账号</button>
      <NavLink v-else class="auth-secondary" :to="destination('account', 'settings')">前往账号设置</NavLink>
    </view>
    <form v-else @submit="submit()">
      <view class="credential-form">
        <!-- #ifdef MP-WEIXIN -->
        <template v-if="!registering">
          <button class="auth-secondary wechat-action" :disabled="pending || statusPending || !status?.wechat_login"
            @tap="submit(true)">微信登录</button>
          <view v-if="!statusPending && !status?.wechat_login" class="auth-options">
            <text class="auth-advice">{{ statusProblem ? '暂时无法检查微信登录状态。' : '微信登录暂不可用，可使用账号密码。' }}</text>
            <button v-if="statusProblem" class="auth-text-link action-button" @tap="checkStatus">重新检查</button>
          </view>
        </template>
        <!-- #endif -->
        <AuthField v-model="identifier" id="account-identifier"
          :error="fieldError?.id === 'account-identifier' ? fieldError.message : undefined"
          :focus-request="fieldError?.id === 'account-identifier' ? fieldError.request : undefined" autocomplete="username" :label="registering ? '用户名' : '用户名或邮箱'"
          :limit="registering ? 24 : 254" :placeholder="registering ? '输入用户名' : '输入用户名或已绑定的邮箱'"
          :hint="registering ? '以英文字母开头，3–24 位字母、数字或下划线。' : undefined" />
        <AuthField v-if="registering" v-model="nickname" id="account-nickname" label="昵称（选填）"
          :limit="48" placeholder="默认使用用户名" />
        <AuthField v-if="registering || inviteFromLink" v-model="invite" id="account-invite"
        :error="fieldError?.id === 'account-invite' ? fieldError.message : undefined"
        :focus-request="fieldError?.id === 'account-invite' ? fieldError.request : undefined" label="邀请码（选填）"
          :limit="12" placeholder="输入好友提供的 12 位邀请码" />
        <AuthField v-model="password" id="account-password"
        :error="fieldError?.id === 'account-password' ? fieldError.message : undefined"
        :focus-request="fieldError?.id === 'account-password' ? fieldError.request : undefined" :autocomplete="registering ? 'new-password' : 'current-password'" kind="password" label="密码"
          :placeholder="registering ? '至少 ' + minPasswordLength + ' 个字符' : '输入密码'" @confirm="!registering && submit()" />
        <AuthField v-if="registering" v-model="confirmation" id="account-confirm-password"
        :error="fieldError?.id === 'account-confirm-password' ? fieldError.message : undefined"
        :focus-request="fieldError?.id === 'account-confirm-password' ? fieldError.request : undefined" autocomplete="new-password"
          kind="password" label="确认密码" placeholder="再输入一次密码" @confirm="submit()" />
        <view v-else class="auth-options">
          <text v-if="query.reset === 'done'" class="auth-advice">密码已更新。</text>
          <NavLink class="auth-text-link action-button" :to="destination('security', 'reset', redirectQuery)">忘记密码</NavLink>
        </view>
        <view v-if="canCarry" class="switch-row">
          <view>
            <text class="block">{{ registering ? '保留当前游客记录' : '把本次游客体验带入账号' }}</text>
            <text class="auth-advice">{{ registering ? '注册后继续使用当前设备的游客记录。' : '登录已有账号时，仅带入打开的这份结果。' }}</text>
          </view>
          <AppSwitch label="把本次游客体验带入账号" :checked="carry" @change="carry = $event" />
        </view>
        <text v-if="error" role="alert" class="auth-error">{{ error }}</text>
        <button class="auth-submit" form-type="submit" @tap="submit()" :disabled="pending">
          {{ pending ? '正在处理…' : registering ? '注册并登录' : '账号密码登录' }}
        </button>
        <!-- #ifdef MP-WEIXIN -->
        <button v-if="registering && invite && status?.wechat_login" class="auth-secondary wechat-action" :disabled="pending"
          @tap="submit(true)">使用微信继续</button>
        <!-- #endif -->
        <view class="auth-options auth-footer">
          <text>{{ registering ? '已有账号？' : '还没有账号？' }}</text>
          <NavLink class="auth-text-link action-button" mode="redirect" :to="destination(registering ? 'login' : 'register', undefined, redirectQuery)">
            {{ registering ? '直接登录' : '注册账号' }}
          </NavLink>
        </view>
      </view>
    </form>
  </AuthLayout>
</template>

<style src="./auth.css" scoped></style>
