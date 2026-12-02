<script lang="ts">
// Switching main sections relaunches the page and creates a new header.
let previousHeaderTab: number | undefined
</script>

<script setup lang="ts">
import { computed, onActivated, onMounted, ref, watch } from 'vue'
import SceneImage from './SceneImage.vue'
import AppIcon from './AppIcon.vue'
import NavLink from './NavLink.vue'
import DetailDialog from './DetailDialog.vue'
import ActionConfirmation from './ActionConfirmation.vue'
import { resumeAccountRefresh } from '../features/account/authFlow'
import { account } from '../features/account/state'
import { refreshSocialStats, socialStats } from '../features/social/remote'
import { back, destination, type Destination, type Section } from '../shared/navigation'
import { useReducedMotion } from '../shared/reducedMotion'
import { useVisibleViewport } from '../shared/visibleViewport'

const props = withDefaults(defineProps<{
  section: Section
  title?: string
  headingScene?: 'paper' | 'room'
  subtitle?: string
  detail?: boolean
  entering?: boolean
  backTo?: Destination
  backLabel?: string
  backAction?: () => void
  conversation?: boolean
}>(), { entering: true })
onMounted(() => { if (!['ai', 'login', 'register'].includes(props.section)) resumeAccountRefresh() })
const menuOpen = ref(false)
const hasMessageNotice = computed(() => !!socialStats.value?.enabled && Object.values(socialStats.value.unread).some(Boolean))
watch(menuOpen, opened => { if (opened) void refreshSocialStats().catch(() => undefined) })
const reducedMotion = useReducedMotion()
const hasPreviousPage = ref(false)
const { top, height, keyboard } = useVisibleViewport(() => !!props.conversation)
const shellStyle = computed(() => ({
  '--status-padding': statusPadding,
  '--conversation-top': top.value + 'px',
  '--conversation-height': height.value ? height.value + 'px' : undefined,
}))
const returnLabel = computed(() => {
  if (hasPreviousPage.value) return '返回上一页'
  return props.backLabel || '返回' + (tabs.find(item => item.section === active.value)?.title || '首页')
})

function returnToPreviousPage() {
  if (props.backAction) return props.backAction()
  void back(props.backTo || destination(fallback[props.section] || props.section))
}
watch(() => props.entering, (entering) => {
  if (!entering) menuOpen.value = false
})
const tabs = [
  { section: 'home', title: '首页', icon: 'home' },
  { section: 'explore', title: '探索', icon: 'explore' },
  { section: 'today', title: '今日', icon: 'today' },
  { section: 'ai', title: 'AI 对话', icon: 'ai' },
  { section: 'account', title: '我的', icon: 'user' },
] as const
let statusPadding = '0px'
let capsulePadding: string | undefined
// #ifdef MP-WEIXIN
const capsule = uni.getMenuButtonBoundingClientRect()
const { windowWidth, statusBarHeight } = uni.getWindowInfo()
statusPadding = (statusBarHeight || 0) + 'px'
if (capsule.top > 0 && capsule.left > 0) {
  statusPadding = Math.max(statusBarHeight || 0, capsule.top - (56 - capsule.height) / 2) + 'px'
  capsulePadding = Math.max(0, windowWidth - capsule.left + 8 - 16) + 'px'
}
// #endif
const fallback: Partial<Record<Section, Section>> = {
  charts: 'explore',
  divination: 'explore',
  social: 'account',
  commerce: 'account',
}
const active = computed(() => fallback[props.section] || props.section)
const activeTabIndex = computed(() => tabs.findIndex((item) => item.section === active.value))
const startingTabIndex = previousHeaderTab ?? activeTabIndex.value
onMounted(() => {
  previousHeaderTab = activeTabIndex.value
  hasPreviousPage.value = getCurrentPages().length > 1
})
onActivated(() => { hasPreviousPage.value = getCurrentPages().length > 1 })

const sectionArtwork: Record<Section, string> = {
  home: 'home',
  explore: 'explore',
  today: 'today',
  ai: 'ai',
  account: 'user',
  charts: 'chart',
  divination: 'tarot',
  social: 'match',
  commerce: 'seal',
}
</script>

<template>
  <view class="app-shell" :class="{ 'home-shell': section === 'home', 'has-page-backdrop': !!$slots.backdrop, 'has-page-return': detail, 'conversation-shell': conversation, 'keyboard-open': conversation && keyboard }" :style="shellStyle">
    <view class="site-header brand-bar">
      <view class="header-inner" :style="{ paddingRight: capsulePadding }">
        <NavLink class="brand" aria-label="玄机知命首页" :to="destination('home')" mode="reLaunch">
          <AppIcon name="seal" class="brand-seal" /><text class="brand-lettering">玄机知命</text>
        </NavLink>
        <view class="desktop-tabs" aria-label="主导航">
          <view class="desktop-tab-track">
            <view
              class="desktop-tab-indicator"
              :class="{ sliding: !reducedMotion && startingTabIndex !== activeTabIndex }"
              :style="{
                width: `${100 / tabs.length}%`,
                '--tab-start': `${startingTabIndex * 100}%`,
                '--tab-end': `${activeTabIndex * 100}%`,
              }"
              aria-hidden="true"
            />
            <NavLink
              v-for="item in tabs"
              :key="item.section"
              class="desktop-tab"
              :class="{ active: item.section === active }"
              :aria-current="item.section === active ? 'page' : undefined"
              :to="destination(item.section)"
              mode="reLaunch"
            >
              {{ item.title }}
            </NavLink>
          </view>
        </view>
        <view class="header-actions">
          <NavLink
            class="header-login btn bar-control"
            :class="{ 'signed-in': account.state.value }"
            :to="destination(account.state.value ? 'account' : 'login')"
          >
            {{ account.state.value ? '我的' : '登录' }}
          </NavLink>
          <button
            class="header-menu bar-control"
            :class="{ expanded: menuOpen }"
            :aria-label="menuOpen ? '收起菜单' : '展开菜单'"
            :aria-expanded="menuOpen"
            @tap="menuOpen = !menuOpen"
          >
            <AppIcon name="menu" />
          </button>
        </view>
      </view>
      <DetailDialog v-if="menuOpen" title="导航菜单" @close="menuOpen = false">
      <view @tap="menuOpen = false">
        <NavLink
          v-for="item in tabs"
          :key="item.section"
          class="drawer-link"
          :class="{ active: item.section === active }"
          :aria-current="item.section === active ? 'page' : undefined"
          :to="destination(item.section)"
          mode="reLaunch"
        >
          <AppIcon :name="item.icon" /> <text>{{ item.title }}</text>
        </NavLink>
        <NavLink class="drawer-link" :to="destination('social', 'messages')"
          ><AppIcon name="message" /><text>{{ hasMessageNotice ? '消息 · 有未读' : '消息' }}</text></NavLink
        >
      </view>
      </DetailDialog>
    </view>
    <view v-if="$slots.backdrop" class="pinned-page-backdrop" aria-hidden="true">
      <slot name="backdrop" />
    </view>
    <view class="shell-content">
      <view v-if="detail || title" class="shell-heading content-width">
        <view v-if="detail" class="page-return-row">
          <button hover-class="brand-return-press" class="page-return" role="button" tabindex="0"
            @keydown.enter.prevent="returnToPreviousPage" @keydown.space.prevent="returnToPreviousPage" @tap="returnToPreviousPage">
            <view class="page-return-mark" aria-hidden="true" />
            <text>{{ returnLabel }}</text>
          </button>
        </view>
        <view v-if="title" class="page-heading" :class="{'illustrated-heading': headingScene}">
          <view v-if="headingScene" class="heading-art" aria-hidden="true"><SceneImage :scene="headingScene" /></view>
          <view class="heading-text">
            <text class="page-title" role="heading" aria-level="1">{{ title }}</text>
            <text v-if="subtitle" class="muted heading-copy">{{ subtitle }}</text>
          </view>
          <AppIcon :name="sectionArtwork[section]" class="page-ornament" />
        </view>
      </view>
      <slot />
      <view class="site-footer content-width">
        <text>玄机知命</text>
        <NavLink class="link" :to="destination('account', 'settings')">设置与隐私</NavLink>
      </view>
    </view>
    <view class="mobile-tabs" aria-label="主导航">
      <NavLink
        v-for="item in tabs"
        :key="item.section"
        class="mobile-tab"
        :class="{ active: item.section === section || item.section === fallback[section] }"
        :to="destination(item.section)"
        mode="reLaunch"
      >
        <AppIcon :name="item.icon" class="tab-icon" /><text>{{ item.title }}</text>
      </NavLink>
    </view>
    <ActionConfirmation />
  </view>
</template>

<style scoped>
.illustrated-heading { position:relative; isolation:isolate; overflow:hidden; }
.heading-art { position:absolute; inset:0; z-index:-1; opacity:.54; background:#21172b; }
.heading-art::after { content:''; position:absolute; inset:0; background:linear-gradient(90deg,#1c1426e8,#1c142630); }
</style>
