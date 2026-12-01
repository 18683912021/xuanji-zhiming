<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { api, apiMessage } from '../../shared/api'

const props = defineProps<{ reportId: string }>()
type Vote = { helpful: boolean }
const helpful = ref<boolean>()
const loading = ref(true)
const loadFailed = ref(false)
const saving = ref(false)
const error = ref('')
let active = true

onMounted(load)
onBeforeUnmount(() => { active = false })

async function load() {
  loading.value = true
  loadFailed.value = false
  error.value = ''
  try {
    const vote = await api<Vote | null>('/reports/' + props.reportId + '/feedback')
    if (active) helpful.value = vote?.helpful
  } catch (cause) {
    if (active) {
      loadFailed.value = true
      error.value = apiMessage(cause)
    }
  } finally {
    if (active) loading.value = false
  }
}

async function save(value: boolean) {
  if (saving.value || helpful.value === value) return
  saving.value = true
  error.value = ''
  try {
    const vote = await api<Vote>('/reports/' + props.reportId + '/feedback', { method: 'PUT', body: { helpful: value } })
    if (active) helpful.value = vote.helpful
  } catch (cause) {
    if (active) error.value = apiMessage(cause)
  } finally {
    if (active) saving.value = false
  }
}
</script>

<template>
  <view class="panel stack">
    <text class="panel-head">这版报告对你有帮助吗？</text>
    <text v-if="loading" class="muted small">正在读取你的反馈…</text>
    <button v-else-if="loadFailed" class="link" @tap="load">重新读取反馈</button>
    <view v-else class="actions">
      <button class="chip" :class="{ selected: helpful === true }" :aria-pressed="helpful === true" :disabled="saving" @tap="save(true)">有帮助</button>
      <button class="chip" :class="{ selected: helpful === false }" :aria-pressed="helpful === false" :disabled="saving" @tap="save(false)">帮助不大</button>
    </view>
    <text v-if="error" class="muted small" role="alert">{{ error }}</text>
    <text v-else-if="helpful !== undefined" class="muted small" role="status">已保存反馈，可修改。</text>
  </view>
</template>
