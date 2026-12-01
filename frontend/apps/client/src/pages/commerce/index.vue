<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { onLoad, onShow } from '@dcloudio/uni-app'
// #ifdef MP-WEIXIN
import { onShareAppMessage } from '@dcloudio/uni-app'
// #endif
import AppShell from '../../components/AppShell.vue'
import NavLink from '../../components/NavLink.vue'
import BenefitsWorkspace from './BenefitsWorkspace.vue'
import { silkTexture } from '../../shared/artwork'
import { catalogViews, demoAllowed, demoViews, useShopAccess } from '../../features/commerce/shop'
import { benefitContext, benefitReturn } from '../../features/commerce/benefitFlow'
import { identity, restoreIdentity } from '../../shared/api'
import { destination, urlFor, type Query } from '../../shared/navigation'
import ShopWorkspace from './ShopWorkspace.vue'

const query = ref<Query>({})
const benefitsPage = ref<{ refresh: () => void; sharePath: () => string | undefined }>()
const { access, pending, failed, refresh } = useShopAccess()
const demo = computed(() => demoAllowed(access.value))
const titles = {
  index: '体验权益',
  member: '会员中心',
  wallet: '星币与任务',
  referral: '邀请体验',
  shop: '珍宝阁',
  product: '商品详情',
  demo: '内部商城演示',
  'demo-addresses': '模拟收货地址',
  'demo-address': '编辑模拟地址',
  'demo-checkout': '模拟结算',
  'demo-orders': '模拟订单',
  'demo-order': '模拟订单详情',
  payment: '支付说明',
} as const
type View = keyof typeof titles
const benefitsViews = ['member', 'wallet', 'referral'] as const
const requested = computed(() => query.value.view || 'index')
const gated = computed(() =>
  [...benefitsViews, ...catalogViews, ...demoViews].some(item => item === requested.value),
)
const view = computed<View>(() => {
  const target = requested.value
  if (benefitsViews.some(item => item === target) && access.value.benefits) return target as View
  if (catalogViews.some(item => item === target) && access.value.catalog) return target as View
  if (demoViews.some(item => item === target) && demo.value) return target as View
  return target === 'index' ? 'index' : 'payment'
})
const showShop = computed(() => [...catalogViews, ...demoViews].some(item => item === view.value))
const parentViews: Partial<Record<View, View>> = {
  product: 'shop', referral: 'wallet', 'demo-addresses': 'demo', 'demo-address': 'demo-addresses',
  'demo-checkout': 'demo', 'demo-orders': 'demo', 'demo-order': 'demo-orders',
}
const origin = computed(() => benefitReturn(query.value))
const returnLabel = computed(() => origin.value?.label || '返回' + (view.value === 'index' ? '我的' : titles[parentViews[view.value] || 'index']))
const returnTo = computed(() => origin.value?.target || (view.value === 'index'
  ? destination('account') : destination('commerce', parentViews[view.value])))
const showBenefits = computed(() => access.value.benefits && (view.value === 'index' || benefitsViews.some(item => item === view.value)))

async function refreshPage() {
  await restoreIdentity()
  await refresh()
  benefitsPage.value?.refresh()
}

onLoad(params => { query.value = params || {} })
onShow(refreshPage)
watch(() => identity.value?.id, refresh)
// #ifdef MP-WEIXIN
onShareAppMessage(() => {
  const path = benefitsPage.value?.sharePath()
  return path ? { title:'加入玄机知命 · 好友邀请', path } : { title:'玄机知命', path:urlFor(destination('home')) }
})
// #endif
</script>

<template>
  <AppShell section="commerce" :back-label="returnLabel" :back-to="returnTo" :title="titles[view]" :detail="view !== 'index' || !!origin">
    <template v-if="showBenefits" #backdrop><view class="benefits-mist">
      <image :src="silkTexture" class="benefits-silk" mode="aspectFill" aria-hidden="true" />
    </view></template>
    <view class="content-width stack">
      <view v-if="failed && (benefitsViews.some(item => item === requested) || requested === 'index')" class="panel stack" role="alert">
        <text class="panel-head">暂时无法同步体验权益</text>
        <text class="muted">请检查网络连接后重试。</text>
        <button class="btn primary" @tap="refreshPage">重新同步</button>
      </view>
      <view v-else-if="pending && gated && view === 'payment'" class="panel stack" role="status">
        <text class="muted">正在检查开放状态…</text>
      </view>
      <template v-else-if="view === 'index'">
        <BenefitsWorkspace v-if="showBenefits" ref="benefitsPage" view="index" :context="benefitContext(query)" />
        <view v-else class="panel stack">
          <text class="panel-head">免费体验</text>
          <text>当前可使用基础工具、已开放的 AI 角色和报告功能。</text>
          <view class="actions">
            <NavLink class="btn primary" :to="destination('explore')">浏览体验工具</NavLink>
            <NavLink class="btn" :to="destination('commerce', 'payment')">支付说明</NavLink>
          </view>
        </view>
        <view v-if="access.catalog || demo" class="cols-3">
          <NavLink v-if="access.catalog" class="panel stack" :to="destination('commerce', 'shop')">
            <text class="panel-head">珍宝阁</text>
            <text class="muted">浏览样品、查看和收藏规格</text>
          </NavLink>
          <NavLink v-if="demo" class="panel stack" :to="destination('commerce', 'demo')">
            <text class="panel-head">内部商城演示</text>
            <text class="muted">使用虚构地址演练结算与订单</text>
          </NavLink>
        </view>
      </template>
      <BenefitsWorkspace v-else-if="showBenefits" :key="view" ref="benefitsPage" :view="view" :context="benefitContext(query)" />
      <ShopWorkspace
        v-else-if="showShop"
        :key="view + ':' + (query.id || '') + ':' + (identity?.id || '')"
        :view="view"
        :query="query"
        @access-changed="refresh"
      />
      <view v-else class="panel stack">
        <text class="panel-head">{{ gated ? '此入口暂未开放' : '当前为免费体验' }}</text>
        <text>支付入口现已关闭。</text>
        <text v-if="failed && gated" class="muted">暂时无法检查开放状态，可稍后重试。</text>
        <view class="actions">
          <NavLink v-if="origin" class="btn primary" :to="origin.target">{{ origin.label }}</NavLink>
          <NavLink v-if="access.benefits" class="btn" :to="destination('commerce', 'member')">查看体验权益</NavLink>
          <NavLink v-if="access.catalog" class="btn" :to="destination('commerce', 'shop')">返回珍宝阁目录</NavLink>
          <NavLink v-if="!access.benefits && !access.catalog" class="btn primary" :to="destination('commerce')">返回体验权益</NavLink>
        </view>
      </view>
    </view>
  </AppShell>
</template>
<style scoped>
.benefits-mist { position:absolute; inset:0; overflow:hidden; background:radial-gradient(ellipse at 77% 12%,#51405c7a,#140d20 75%); }
.benefits-silk { position:absolute; inset:0; width:100%; height:100%; opacity:.2; }
</style>
