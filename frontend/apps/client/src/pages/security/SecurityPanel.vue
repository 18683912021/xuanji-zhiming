<script setup lang="ts">
import { onHide } from '@dcloudio/uni-app'
import { computed, onMounted, onUnmounted, ref } from 'vue'
import NavLink from '../../components/NavLink.vue'
import { apiMessage, authStatus, bindEmail, bindWechat, identity, live, resetPassword, restoreIdentity, sendEmailCode, updateCredentials, type EmailPurpose } from '../../shared/api'
import { destination, go, toast, type Query } from '../../shared/navigation'
import AuthField from '../../features/account/AuthField.vue'
import AuthLayout from '../../features/account/AuthLayout.vue'
import { emailPattern, finishAuth, minPasswordLength, usernamePattern } from '../../features/account/authFlow'

const props = defineProps<{ view: 'credentials' | 'email' | 'reset' | 'wechat'; query: Query }>()
const dataReady = ref(false)
const checking = ref(false)
const status = ref<{ email_codes: boolean; wechat_login: boolean }>()
const member = computed(() => identity.value && !identity.value.is_guest ? identity.value : null)
const setting = computed(() => props.view === 'credentials')
const binding = computed(() => props.view === 'email')
const recovering = computed(() => props.view === 'reset')
const linking = computed(() => props.view === 'wechat')
const changingEmail = computed(() => Boolean(binding.value && member.value?.email))
let mini = false
// #ifdef MP-WEIXIN
mini = true
// #endif
const onboarding = computed(() => props.query.onboarding === '1' && setting.value)
const needsUsername = computed(() => setting.value && !member.value?.username)
const needsNewPassword = computed(() => recovering.value || (setting.value && (!member.value?.password_set || !needsUsername.value)))
const wechatProof = ref(false)
const canWechatVerify = computed(() => {
  // #ifdef MP-WEIXIN
  return (setting.value || binding.value) && Boolean(status.value?.wechat_login && member.value?.wechat_linked)
  // #endif
  // #ifndef MP-WEIXIN
  return false
  // #endif
})
const withWechat = computed(() => (setting.value || binding.value) && (!member.value?.password_set || wechatProof.value))
const needsCurrentPassword = computed(() => (binding.value || setting.value) && !withWechat.value)
const title = computed(() => recovering.value ? '找回密码' : linking.value ? '绑定微信' : binding.value ? changingEmail.value ? '更换邮箱' : '绑定邮箱' : needsUsername.value ? '设置登录账号' : '更新密码')
const description = computed(() => {
  if (recovering.value) return '通过已绑定的邮箱验证身份。微信用户也可在小程序的账号设置中通过微信验证更新密码。'
  if (linking.value) return '验证当前微信后，可在小程序用它登录这个账号。'
  if (binding.value) return member.value?.password_set
    ? '绑定后可用此邮箱登录，也可通过它重设密码。'
    : '绑定后可通过此邮箱设置登录密码，再用邮箱和密码登录。'
  if (needsUsername.value) return '设置用户名和密码，即可在 PC、H5 和小程序登录同一账号。'
  return '更新密码后，其他设备需重新登录。'
})
const email = ref('')
const code = ref('')
const username = ref('')
const currentPassword = ref('')
const password = ref('')
const confirmation = ref('')
onHide(() => {
  currentPassword.value = ''
  code.value = ''
  password.value = ''
  confirmation.value = ''
})
const pending = ref(false)
const sending = ref(false)
const error = ref('')
const fieldError = ref<{ id: string; message: string; request: number }>()
let validationRequest = 0

function invalid(id: string, message: string) {
  fieldError.value = { id, message, request: ++validationRequest }
}
const notice = ref('')
const now = ref(Date.now())
const cooldowns = ref<Record<string, number>>({})
const emailKey = computed(() => email.value.trim().toLowerCase())
const countdown = computed(() => Math.max(0, Math.ceil(((cooldowns.value[emailKey.value] || 0) - now.value) / 1000)))
const validEmail = computed(() => emailPattern.test(emailKey.value))
const settingsPage = destination('account', 'settings')
const loginPage = computed(() => destination('login', undefined,
  recovering.value ? props.query : { next: 'security', nextView: props.view },
))
let timer: ReturnType<typeof setInterval> | undefined

async function checkAccount() {
  if (checking.value) return
  if (!live) { dataReady.value = true; return }
  checking.value = true
  error.value = ''
  await Promise.allSettled([
    restoreIdentity(true),
    authStatus().then((value) => { status.value = value }).catch((cause) => { error.value = apiMessage(cause) }),
  ])
  checking.value = false
  dataReady.value = true
}
onMounted(checkAccount)
onUnmounted(() => { if (timer) clearInterval(timer) })
function tick() {
  now.value = Date.now()
  if (timer && Object.values(cooldowns.value).every((value) => value <= now.value)) {
    clearInterval(timer)
    timer = undefined
  }
}

async function requestCode() {
  if (!validEmail.value || !status.value?.email_codes || sending.value || countdown.value || pending.value) return
  error.value = ''
  notice.value = ''
  const address = emailKey.value
  const purpose: EmailPurpose = binding.value ? 'bind_email' : 'reset_password'
  sending.value = true
  try {
    const result = await sendEmailCode(address, purpose, changingEmail.value)
    tick()
    cooldowns.value[address] = now.value + result.cooldown * 1000
    timer ||= setInterval(tick, 500)
    if (address === emailKey.value) {
      notice.value = binding.value ? '验证码已发送，5 分钟内有效。' : '如果邮箱已绑定账号，你会收到有效期 5 分钟的验证码。'
    }
  } catch (cause) {
    if (address === emailKey.value) error.value = apiMessage(cause)
  } finally {
    sending.value = false
  }
}

async function submit() {
  if (pending.value || sending.value) return
  error.value = ''
  fieldError.value = undefined
  if (needsUsername.value && !usernamePattern.test(username.value.trim())) return invalid('security-username', '请填写符合规则的用户名。')
  if (needsCurrentPassword.value && !currentPassword.value) return invalid('security-current-password', '请输入当前密码。')
  if (needsNewPassword.value) {
    if ([...password.value].length < minPasswordLength) {
      return invalid('security-new-password', '新密码至少需要 ' + minPasswordLength + ' 个字符。')
    }
    if (confirmation.value !== password.value) return invalid('security-confirm-password', '两次输入的密码不一致。')
  }
  if (!setting.value) {
    if (!validEmail.value) return invalid('security-email', '请输入有效的邮箱。')
    if (!/^[0-9]{6}$/.test(code.value)) return invalid('security-code', '请输入 6 位验证码。')
  }
  if (withWechat.value && !canWechatVerify.value) { error.value = '请在微信小程序中完成验证。'; return }
  pending.value = true
  try {
    if (recovering.value) {
      await resetPassword(emailKey.value, code.value, password.value)
      go(destination('login', undefined, { ...props.query, identifier: usernamePattern.test(props.query.identifier || '') ? props.query.identifier : undefined, reset: 'done' }), 'replace')
      return
    }
    if (binding.value) {
      const changing = changingEmail.value
      await bindEmail(emailKey.value, code.value, withWechat.value ? undefined : currentPassword.value, changing, withWechat.value)
      toast(changing ? '邮箱已更换。' : '邮箱已绑定。')
    } else {
      const newUsername = needsUsername.value
      await updateCredentials({
        username: newUsername ? username.value.trim() : undefined,
        password: needsNewPassword.value ? password.value : undefined,
        current_password: withWechat.value ? undefined : currentPassword.value,
      }, withWechat.value)
      toast(newUsername ? '登录账号已设置。' : '密码已更新。')
    }
    if (onboarding.value) void finishAuth(props.query, props.query.relocated, props.query.lostReading === '1')
    else go(settingsPage, 'replace')
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}

async function confirmWechat() {
  if (pending.value || !mini || !member.value || !status.value?.wechat_login) return
  pending.value = true
  error.value = ''
  const owner = member.value.id
  try {
    await bindWechat()
    if (identity.value?.id === owner) { toast('微信账号已绑定。'); await go(settingsPage, 'replace') }
  } catch (cause) { error.value = apiMessage(cause) }
  finally { pending.value = false }
}
</script>

<template>
  <AuthLayout :title="title" :description="description">
    <view v-if="!dataReady" class="auth-advice">正在检查账号状态…</view>
    <view v-else-if="!live || (!recovering && !member)" class="credential-form">
      <text class="auth-advice">{{ live ? '请先登录账号。' : '当前为本机体验模式。' }}</text>
      <NavLink class="auth-secondary" :to="loginPage" mode="redirect">返回登录</NavLink>
    </view>
    <view v-else-if="linking" class="credential-form">
      <text v-if="member?.wechat_linked" class="auth-advice">当前账号已绑定微信。</text>
      <text v-else-if="!mini || !status?.wechat_login" class="auth-advice">微信绑定需要在已启用微信登录的小程序中完成。当前可使用账号密码登录。</text>
      <button v-else class="auth-submit" :disabled="pending" @tap="confirmWechat">{{ pending ? '正在验证…' : '验证并绑定当前微信' }}</button>
      <text v-if="error" class="auth-error" role="alert">{{ error }}</text>
      <NavLink class="auth-secondary" :to="settingsPage" mode="redirect">返回设置</NavLink>
    </view>
    <view v-else-if="binding && !member?.password_set && !canWechatVerify" class="credential-form">
      <text class="auth-advice">请先设置登录密码。</text>
      <NavLink class="auth-secondary" :to="destination('security', 'credentials')" mode="redirect">设置登录账号</NavLink>
    </view>
    <view v-else-if="(withWechat && !canWechatVerify) || (!setting && !status?.email_codes)" class="credential-form">
      <text class="auth-advice">{{ error || (withWechat ? '请在已开通微信验证的小程序中设置登录账号。' : '邮箱验证服务暂未启用。') }}</text>
      <text v-if="recovering" class="auth-advice">微信用户可在小程序登录后，通过微信验证重设密码。</text>
      <button v-if="!status" class="auth-secondary" :disabled="checking" @tap="checkAccount">{{ checking ? '正在检查…' : '重新检查' }}</button>
      <button v-if="onboarding" class="auth-secondary" @tap="finishAuth(query, query.relocated, query.lostReading === '1')">稍后设置</button>
      <NavLink v-else class="auth-secondary" :to="recovering ? loginPage : settingsPage" mode="redirect">{{ recovering ? '返回登录' : '返回设置' }}</NavLink>
    </view>
    <form v-else @submit="submit">
      <view class="credential-form">
        <AuthField v-if="needsUsername" v-model="username" id="security-username"
          :error="fieldError?.id === 'security-username' ? fieldError.message : undefined"
          :focus-request="fieldError?.id === 'security-username' ? fieldError.request : undefined" autocomplete="username" label="用户名"
          :limit="24" placeholder="输入用户名" hint="以英文字母开头，3–24 位字母、数字或下划线。" />
        <template v-if="!setting">
          <text v-if="changingEmail" class="auth-advice">当前邮箱 · {{ member?.email }}。保存后，找回密码将使用新邮箱。</text>
          <AuthField v-model="email" id="security-email"
          :error="fieldError?.id === 'security-email' ? fieldError.message : undefined"
          :focus-request="fieldError?.id === 'security-email' ? fieldError.request : undefined" autocomplete="email" kind="email" :label="changingEmail ? '新邮箱' : '邮箱'" placeholder="输入邮箱" :limit="254" />
          <AuthField v-model="code" id="security-code"
          :error="fieldError?.id === 'security-code' ? fieldError.message : undefined"
          :focus-request="fieldError?.id === 'security-code' ? fieldError.request : undefined" autocomplete="one-time-code" label="邮箱验证码" placeholder="输入 6 位验证码" kind="number" :limit="6">
            <button class="auth-code-button" :disabled="sending || pending || !validEmail || countdown > 0"
              @tap="requestCode">{{ sending ? '发送中…' : countdown ? countdown + ' 秒后重发' : '获取验证码' }}</button>
          </AuthField>
        </template>
        <AuthField v-if="needsCurrentPassword" v-model="currentPassword" id="security-current-password"
          :error="fieldError?.id === 'security-current-password' ? fieldError.message : undefined"
          :focus-request="fieldError?.id === 'security-current-password' ? fieldError.request : undefined" autocomplete="current-password"
          label="当前密码" kind="password" placeholder="输入当前密码" />
        <AuthField v-if="needsNewPassword" v-model="password" id="security-new-password"
          :error="fieldError?.id === 'security-new-password' ? fieldError.message : undefined"
          :focus-request="fieldError?.id === 'security-new-password' ? fieldError.request : undefined" autocomplete="new-password" label="新密码"
          kind="password" :placeholder="'至少 ' + minPasswordLength + ' 个字符'" />
        <AuthField v-if="needsNewPassword" v-model="confirmation" id="security-confirm-password"
          :error="fieldError?.id === 'security-confirm-password' ? fieldError.message : undefined"
          :focus-request="fieldError?.id === 'security-confirm-password' ? fieldError.request : undefined" autocomplete="new-password" label="确认新密码"
          kind="password" placeholder="再输入一次密码" @confirm="submit" />
        <button v-if="canWechatVerify && member?.password_set" class="auth-text-link action-button" :disabled="pending"
          @tap="wechatProof = !wechatProof">{{ wechatProof ? '改用当前密码验证' : '改用微信验证' }}</button>
        <text v-if="notice" class="auth-advice" aria-live="polite">{{ notice }}</text>
        <text v-if="error" class="auth-error" role="alert">{{ error }}</text>
        <button class="auth-submit" form-type="submit" @tap="submit" :disabled="pending || sending">
          {{ pending ? '正在处理…' : binding ? (withWechat ? '验证微信并绑定' : changingEmail ? '确认更换' : '确认绑定') : withWechat ? '验证微信并保存' : '保存' }}
        </button>
        <view class="auth-options auth-footer">
          <button v-if="onboarding" class="auth-text-link action-button" :disabled="pending"
            @tap="finishAuth(query, query.relocated, query.lostReading === '1')">稍后设置</button>
          <NavLink v-else class="auth-text-link action-button" :to="recovering ? loginPage : settingsPage" mode="redirect">
            {{ recovering ? '返回登录' : '返回设置' }}
          </NavLink>
        </view>
      </view>
    </form>
  </AuthLayout>
</template>

<style src="../../features/account/auth.css" scoped></style>
