<script setup lang="ts">
import { ref } from 'vue'
import { onLoad, onPageScroll, onShareAppMessage, onShow } from '@dcloudio/uni-app'
import AccountPage from './AccountPage.vue'
import { destination, go, urlFor, type Query } from '../../shared/navigation'

const query = ref<Query>()
const appearance = ref(0)
onShow(() => { appearance.value++ })
const scrollTop = ref(0)
onPageScroll(event => { scrollTop.value = event.scrollTop })
onLoad((value) => {
  if (value?.view === 'login' || value?.bind === 'email' || value?.bind === 'wechat') {
    const { view: _view, bind, ...redirect } = value
    query.value = {}
    go(bind === 'email' || bind === 'wechat' ? destination('security', bind) : destination('login', undefined, redirect), 'replace')
    return
  }
  query.value = value || {}
})
// #ifdef MP-WEIXIN
onShareAppMessage(() => {
  const id = query.value?.id
  if (query.value?.view === 'share' && id && /^[0-9a-f-]{36}$/i.test(id)) {
    return { title: '命盘说-万象有解 · 分享摘要', path: urlFor(destination('account', 'share', { id })) }
  }
  return { title: '命盘说-万象有解', path: urlFor(destination('home')) }
})
// #endif
</script>

<template>
  <AccountPage v-if="query" :query="query" :scroll-top="scrollTop" :appearance="appearance" />
</template>
