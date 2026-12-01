<script setup lang="ts">
import { ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import AuthPanel from '../../features/account/AuthPanel.vue'
import { destination, go, type Query } from '../../shared/navigation'

const query = ref<Query>({})
onLoad((value) => {
  if (value?.bind === 'email' || value?.bind === 'wechat') { void go(destination('security', value.bind), 'replace'); return }
  query.value = value || {}
})
</script>

<template>
  <AuthPanel mode="login" :query="query" />
</template>
