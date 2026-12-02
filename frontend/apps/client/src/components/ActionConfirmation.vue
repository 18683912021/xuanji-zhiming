<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import DetailDialog from './DetailDialog.vue'
import { confirmation } from '../shared/navigation'

const page = shallowRef<ReturnType<typeof getCurrentPages>[number]>()
const dialog = ref<InstanceType<typeof DetailDialog>>()
const request = computed(() => confirmation.value?.page === page.value ? confirmation.value : undefined)
let accepted = false
onMounted(() => { page.value = getCurrentPages().at(-1) })
onBeforeUnmount(() => { if (request.value) confirmation.value = undefined })
function close() {
  const action = request.value?.accept
  confirmation.value = undefined
  if (accepted && getCurrentPages().at(-1) === page.value) action?.()
  accepted = false
}
</script>

<template>
  <DetailDialog v-if="request" ref="dialog" :title="request.title" @close="close">
    <text class="confirmation-copy">{{ request.content }}</text>
    <template #footer>
      <view class="actions">
        <button class="btn" @tap="dialog?.dismiss()">取消</button>
        <button class="btn primary" @tap="accepted = true; dialog?.dismiss()">确认</button>
      </view>
    </template>
  </DetailDialog>
</template>

<style scoped>
.confirmation-copy { white-space: pre-line; overflow-wrap: anywhere; }
</style>
