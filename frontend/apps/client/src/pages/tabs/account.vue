<script setup lang="ts">
import AppShell from '../../components/AppShell.vue'
import AccountPanel from '../../features/account/AccountPanel.vue'
import { account } from '../../features/account/state'
import { identity } from '../../shared/api'
import { usePageMotion } from '../../shared/pageMotion'

const entering = usePageMotion()
const query = {}
</script>

<template>
  <AppShell section="account" :entering="entering">
    <AccountPanel :key="identity?.id || account.state.value?.identity" view="index" :query="query" :entering="entering" />
  </AppShell>
</template>
