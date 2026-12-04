<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import SelectField from '../../components/SelectField.vue'
import { api, apiMessage, identity } from '../../shared/api'
import { beijingStamp } from '../../shared/beijingTime'
import { destination, go } from '../../shared/navigation'
import { newRemoteSession } from './remote'
import { officialRoles } from './state'

const props = defineProps<{ roleId: string; reportId?: string; disabled?: boolean; inline?: boolean }>()
interface Choice { id: string; title: string; created_at: string }
const reports = ref<Choice[]>([])
const loading = ref(false), choosing = ref(false), more = ref(false), error = ref('')
let revision = 0
let offset = 0
const selectedRole = computed(() => officialRoles.find(role => role.id === props.roleId))
const choices = computed(() => reports.value.filter(value => value.id !== props.reportId).map(value => ({
  value: value.id, label: value.title, description: beijingStamp(value.created_at, true).slice(0, 10),
})))

watch([() => props.roleId, () => identity.value?.id], () => {
  revision++
  reports.value = []
  loading.value = choosing.value = more.value = false
  error.value = ''
  offset = 0
})
onBeforeUnmount(() => revision++)

async function load(append = false) {
  const role = selectedRole.value
  if (loading.value || !role || !identity.value || identity.value.is_guest) return
  const stamp = ++revision
  loading.value = true
  error.value = ''
  try {
    const page = await api<{ items: Choice[]; more: boolean }>(`/ai/roles/${role.id}/reports?offset=${append ? offset : 0}`)
    if (stamp !== revision) return
    reports.value = append ? [...reports.value, ...page.items] : page.items
    more.value = page.more
    offset = reports.value.length
  } catch (cause) { if (stamp === revision) error.value = apiMessage(cause) }
  finally { if (stamp === revision) loading.value = false }
}

async function select(id: string) {
  const role = selectedRole.value
  if (!role || choosing.value || props.disabled) return
  const stamp = ++revision
  choosing.value = true
  loading.value = false
  error.value = ''
  try {
    const chat = await newRemoteSession(role, undefined, undefined, undefined, id)
    if (stamp === revision) await go(destination('ai', 'chat', { id: chat.id, from: 'role-report', sourceReport: id }))
  } catch (cause) { if (stamp === revision) error.value = apiMessage(cause) }
  finally { if (stamp === revision) choosing.value = false }
}
</script>

<template>
  <view v-if="selectedRole" class="report-picker">
    <SelectField hide-label label="选择相关报告" :display="reportId ? '换一份相关报告' : '选择相关报告'"
      :options="choices" :inline="inline" :disabled="disabled || choosing"
      :empty-text="loading ? '正在读取你的报告…' : error || '还没有适合这位角色的报告。'"
      @open="load()" @update:model-value="select">
      <template #footer>
        <button v-if="error" class="link" @tap="load()">重新读取</button>
        <button v-else-if="more" class="link" :disabled="loading" @tap="load(true)">加载更多报告</button>
      </template>
    </SelectField>
    <text v-if="error && !loading" class="muted small" role="status">{{ error }}</text>
  </view>
</template>

<style scoped>
.report-picker { min-width:0; }
</style>
