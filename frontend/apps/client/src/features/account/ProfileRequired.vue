<script setup lang="ts">
import { onMounted, ref } from 'vue'
import NavLink from '../../components/NavLink.vue'
import { destination } from '../../shared/navigation'
import { apiMessage, live, restoreIdentity } from '../../shared/api'
import { account, refreshBirthProfiles } from './state'

defineProps<{ pair?: boolean; add?: () => void; sample?: () => void }>()
const loading = ref(live)
const error = ref('')

async function checkProfiles() {
  if (!live) return
  loading.value = true
  error.value = ''
  try {
    await restoreIdentity()
    await refreshBirthProfiles()
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    loading.value = false
  }
}

onMounted(checkProfiles)
</script>

<template>
  <text v-if="loading" class="muted" role="status">正在读取出生档案…</text>
  <view v-else-if="error" class="stack">
    <text class="error">{{ error }}</text>
    <view class="actions"><button class="btn" @tap="checkProfiles">重试</button></view>
  </view>
  <view v-else class="stack">
    <text class="muted">{{ pair ? '此功能需要两份不同的出生档案，请先补齐档案。' : '请先添加出生档案，之后会自动使用默认档案。' }}</text>
    <view class="actions">
      <button v-if="add" class="btn primary" @tap="add()">
        {{ live && !account.state.value ? '登录并添加档案' : '添加出生档案' }}
      </button>
      <NavLink v-else-if="live && !account.state.value" class="btn primary"
        :to="destination('login', undefined, { nextView: 'profile-edit' })">登录并添加档案</NavLink>
      <NavLink v-else class="btn primary" :to="destination('account', 'profile-edit')">添加出生档案</NavLink>
      <button v-if="sample" class="btn" @tap="sample()">先看示例</button>
    </view>
  </view>
</template>
