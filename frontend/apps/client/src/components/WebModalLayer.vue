<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

defineProps<{ label: string }>()
defineEmits<{ close: [] }>()

const dialog = ref<HTMLDialogElement>()
onMounted(() => dialog.value?.showModal())
onBeforeUnmount(() => dialog.value?.close())
</script>

<template>
  <dialog ref="dialog" class="web-modal-layer" :aria-label="label" @cancel.prevent="$emit('close')">
    <slot />
  </dialog>
</template>

<style>
.web-modal-layer {
  position: fixed;
  inset: 0;
  width: 100%;
  height: 100%;
  max-width: none;
  max-height: none;
  margin: 0;
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  overflow: hidden;
}
.web-modal-layer::backdrop { background: transparent; }
html:has(.web-modal-layer:modal) { overflow: hidden; }
</style>
