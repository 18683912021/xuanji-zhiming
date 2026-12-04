<script lang="ts">
// Switching main sections relaunches the page and creates a new header.
let previousHeaderTab: number | undefined
</script>

<script setup lang="ts">
import { dismissDropdown } from '../shared/dropdown'
import { computed, onMounted, ref, watch } from 'vue'
import SceneImage from './SceneImage.vue'
import AppIcon from './AppIcon.vue'
import NavLink from './NavLink.vue'
import DetailDialog from './DetailDialog.vue'
import ActionConfirmation from './ActionConfirmation.vue'
import { resumeAccountRefresh } from '../features/account/authFlow'
import { account } from '../features/account/state'
import { refreshSocialStats, socialStats } from '../features/social/remote'
import { back, destination, fourTabs, primaryDestination, primarySection, primaryTabs as tabs, type Destination, type Section } from '../shared/navigation'
import { useReducedMotion } from '../shared/reducedMotion'
import { headerInsets, useVisibleViewport, wechatTextSize } from '../shared/visibleViewport'

const props = withDefaults(defineProps<{
  section: Section
  navSection?: Section
  primaryChart?: boolean
  pinnedActions?: boolean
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
const textSize = wechatTextSize()
const { statusPadding, capsulePadding } = headerInsets()
const { top, height, keyboard } = useVisibleViewport(() => !!props.conversation)
const shellStyle = computed(() => ({
  '--reader-unit': textSize,
  '--status-padding': statusPadding,
  '--capsule-end-padding': capsulePadding,
  '--conversation-top': top.value + 'px',
  '--conversation-height': height.value ? height.value + 'px' : undefined,
}))
const returnLabel = computed(() => {
  return props.backLabel || '返回' + (tabs.find(item => item.section === (props.backTo?.section || active.value))?.title || '上一页')
})

function returnToPreviousPage() {
  if (props.backAction) return props.backAction()
  void back(props.backTo || primaryDestination(primarySection(props.section)))
}
watch(() => props.entering, (entering) => {
  if (!entering) { menuOpen.value = false; dismissDropdown() }
})
const active = computed(() => primarySection(fourTabs && props.navSection ? props.navSection : props.section))
const activeTabIndex = computed(() => tabs.findIndex((item) => item.section === active.value))
const startingTabIndex = previousHeaderTab ?? activeTabIndex.value
onMounted(() => {
  previousHeaderTab = activeTabIndex.value
})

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
  <view class="app-shell" @tap="dismissDropdown" :class="{ 'home-shell': section === 'home', 'has-page-backdrop': !!$slots.backdrop, 'has-page-return': detail, 'primary-chart-shell': primaryChart, 'has-action-dock': pinnedActions, 'conversation-shell': conversation, 'keyboard-open': conversation && keyboard }" :style="shellStyle">
    <view class="site-header brand-bar">
      <view class="header-inner" :style="{ paddingRight: capsulePadding }">
        <NavLink class="brand" aria-label="命盘说-万象有解首页" :to="destination('home')" mode="reLaunch">
          <AppIcon name="seal" class="brand-seal" /><text class="brand-lettering">命盘说<text class="brand-tagline">-万象有解</text></text>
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
              :label="item.title"
              :to="primaryDestination(item.section)"
              mode="tab"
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
          :label="item.title"
          :to="primaryDestination(item.section)"
          mode="tab"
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
    <view class="shell-content" :class="{ 'content-below-nav': !detail && !title && section !== 'home' }">
      <view v-if="detail || title" class="shell-heading content-width" :class="{ 'return-only': detail && !title }">
        <view v-if="detail" class="page-return-row">
          <button hover-class="brand-return-press" class="page-return" role="button" tabindex="0" :aria-label="returnLabel"
            @keydown.enter.prevent="returnToPreviousPage" @keydown.space.prevent="returnToPreviousPage" @tap="returnToPreviousPage">
            <view class="page-return-mark" aria-hidden="true" />
            <text class="page-return-label">{{ returnLabel }}</text>
          </button>
        </view>
        <view v-if="title" class="page-heading" :class="{'illustrated-heading': headingScene}">
          <view v-if="headingScene" class="heading-art" aria-hidden="true"><SceneImage :scene="headingScene" /></view>
          <view class="heading-text">
            <text class="page-title" :title="title" role="heading" aria-level="1">{{ title }}</text>
            <text v-if="subtitle" class="muted heading-copy">{{ subtitle }}</text>
          </view>
          <AppIcon :name="sectionArtwork[section]" class="page-ornament" />
        </view>
        <view v-if="$slots['detail-actions']" class="shell-detail-actions"><slot name="detail-actions" /></view>
      </view>
      <slot />
      <view class="site-footer content-width">
        <text>命盘说-万象有解</text>
        <NavLink class="link" :to="destination('account', 'settings')">设置与隐私</NavLink>
        <!-- #ifdef H5 -->
        <view class="site-registration">
          <a href="https://beian.miit.gov.cn/" target="_blank" rel="noopener noreferrer">蜀ICP备2026045754号</a>
        </view>
        <!-- #endif -->
      </view>
    </view>
    <view class="mobile-tabs" aria-label="主导航">
      <NavLink
        v-for="item in tabs"
        :key="item.section"
        class="mobile-tab"
        :class="{ active: item.section === active }"
        :aria-current="item.section === active ? 'page' : undefined"
        :label="item.title"
        :to="primaryDestination(item.section)"
        mode="tab"
      >
        <AppIcon :name="item.icon" class="tab-icon" /><text>{{ item.title }}</text>
      </NavLink>
    </view>
    <ActionConfirmation />
  </view>
</template>

<style scoped>
/* #ifdef H5 */
.site-footer { flex-wrap: wrap; }
.site-registration { flex: 0 0 100%; text-align: center; }
.site-registration a { display: inline-flex; align-items: center; min-height: 32px; color: inherit; }
/* #endif */
.illustrated-heading { position:relative; isolation:isolate; overflow:hidden; }
.heading-art { position:absolute; inset:0; z-index:-1; opacity:.54; background:#21172b; }
.heading-art::after { content:''; position:absolute; inset:0; background:linear-gradient(90deg,#1c1426e8,#1c142630); }
 .shell-detail-actions { display:none; }
@media (max-width:767px) { .shell-detail-actions { display:flex; flex:none; } }
</style>
