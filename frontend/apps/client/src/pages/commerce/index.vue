<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { onHide, onLoad, onShow, onPageScroll } from '@dcloudio/uni-app'
// #ifdef MP-WEIXIN
import { onShareAppMessage } from '@dcloudio/uni-app'
// #endif
import AppShell from '../../components/AppShell.vue'
import NavLink from '../../components/NavLink.vue'
import BenefitsWorkspace from './BenefitsWorkspace.vue'
import { silkTexture } from '../../shared/artwork'
import { catalogContext, catalogViews, checkoutContext, demoAllowed, demoViews, paymentReturn, readOrderFilter, shopBack, useShopAccess } from '../../features/commerce/shop'
import { benefitContext, benefitReturn, returnToBenefitTask } from '../../features/commerce/benefitFlow'
import { identity, restoreIdentity } from '../../shared/api'
import { restorePageViewport, usePageViewport } from '../../shared/listViewport'
import { destination, urlFor, type Query } from '../../shared/navigation'
import ShopWorkspace from './ShopWorkspace.vue'

const query = ref<Query>({})
const benefitsPage = ref<{ refresh: () => void; sharePath: () => string | undefined }>()
const shopPage = ref<{ requestBack: () => void }>()
const showing = ref(false)
let checking = false
let listPosition: { owner?: string; view: string; top: number } | undefined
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
const requestedDemo = computed(() => demoViews.some(item => item === requested.value))
const requestedCatalog = computed(() => catalogViews.some(item => item === requested.value))
const activityCatalog = computed(() => requestedCatalog.value && query.value.from === 'activity')
const internalProduct = computed(() => requested.value === 'product' && query.value.entry === 'demo')
const gated = computed(() =>
  [...benefitsViews, ...catalogViews, ...demoViews].some(item => item === requested.value),
)
const view = computed<View>(() => {
  const target = requested.value
  if (activityCatalog.value) return 'payment'
  if (benefitsViews.some(item => item === target) && access.value.benefits) return target as View
  if (internalProduct.value && demo.value) return 'product'
  if (catalogViews.some(item => item === target) && !internalProduct.value && access.value.catalog) return target as View
  if (demoViews.some(item => item === target) && demo.value) return target as View
  return target === 'index' ? 'index' : 'payment'
})
const showShop = computed(() => [...catalogViews, ...demoViews].some(item => item === view.value))
const parentViews: Partial<Record<View, View>> = {
  product: 'shop', referral: 'wallet', 'demo-addresses': 'demo', 'demo-address': 'demo-addresses',
  'demo-checkout': 'demo', 'demo-orders': 'demo', 'demo-order': 'demo-orders',
}
const shopsWithDock = ['product', 'demo-checkout', 'demo-addresses', 'demo-address', 'demo-order']
const checkoutReturn = computed(() => checkoutContext(query.value))
const orderOrigin = computed(() => query.value.from === 'account' ? 'account' : undefined)
const shopReturn = computed(() => {
  const context = catalogContext(query.value)
  if (view.value === 'product') return { label: '返回样品列表', to: destination('commerce', internalProduct.value ? 'demo' : 'shop', context) }
  if (view.value === 'demo-checkout' && query.value.id) return {
    label: '返回商品详情',
    to: destination('commerce', 'product', { ...context, id: query.value.id, draft: query.value.draft }),
  }
  if (view.value === 'demo-addresses' && checkoutReturn.value.checkout) return {
    label: '返回原结算草稿',
    to: destination('commerce', 'demo-checkout', { ...context, id: checkoutReturn.value.item, draft: checkoutReturn.value.checkout }),
  }
  if (view.value === 'demo-order') return {
    label: '返回订单列表', to: destination('commerce', 'demo-orders', { state: readOrderFilter(query.value.state), from: orderOrigin.value }),
  }
  if (['shop', 'demo', 'demo-orders'].includes(view.value) && orderOrigin.value) return { label: '返回我的', to: destination('account', 'index') }
  if (view.value === 'payment' && gated.value) return { label: '返回体验权益', to: destination('commerce', 'index') }
})
const origin = computed(() => benefitReturn(query.value))
const paymentFrom = computed(() => {
  if (view.value !== 'payment') return
  const target = paymentReturn(query.value)
  if (!target || (target.view?.startsWith('demo') && !demo.value)) return
  return { ...target, query: { ...benefitContext(query.value), ...target.query } }
})
const returnLabel = computed(() => view.value === 'payment' && paymentFrom.value
  ? '返回' + titles[paymentFrom.value.view as View]
  : origin.value?.label || shopReturn.value?.label || '返回' + (view.value === 'index' ? '我的' : titles[parentViews[view.value] || 'index']))
const returnTo = computed(() => paymentFrom.value || origin.value?.target || shopReturn.value?.to || (view.value === 'index'
  ? destination('account') : destination('commerce', parentViews[view.value], {
    ...checkoutContext(query.value), filter: view.value === 'product' && query.value.filter === 'saved' ? 'saved' : undefined,
  })))
const showBenefits = computed(() => access.value.benefits && (view.value === 'index' || benefitsViews.some(item => item === view.value)))
const context = computed(() => benefitContext(query.value))
const pinned = computed(() => (showBenefits.value && !failed.value
  && (view.value === 'member' || view.value === 'wallet' || !!origin.value))
  || shopsWithDock.includes(view.value))
function headerAction() {
  if (view.value === 'demo-address' && shopPage.value) return shopPage.value.requestBack()
  if (shopReturn.value || (view.value === 'payment' && paymentFrom.value?.section === 'commerce' && !origin.value))
    return shopBack(returnTo.value)
  return returnToBenefitTask(returnTo.value)
}
const paymentLink = computed(() => destination('commerce', 'payment', { ...context.value, returnShop: view.value }))
const { trackScroll } = usePageViewport(top => {
  if (['shop', 'demo', 'product', 'demo-orders'].includes(view.value)) listPosition = { owner: identity.value?.id, view: view.value, top }
})
onPageScroll(trackScroll)

async function refreshPage() {
  const currentBenefits = benefitsPage.value
  checking = true
  try {
    await restoreIdentity()
    await refresh()
    if (currentBenefits && currentBenefits === benefitsPage.value) currentBenefits.refresh()
  } finally { checking = false }
}

onLoad(params => { query.value = params || {} })
onShow(async () => {
  showing.value = true
  await refreshPage()
  if (showing.value && listPosition?.view === view.value && listPosition.owner === identity.value?.id) {
    const { top } = listPosition
    listPosition = undefined
    await restorePageViewport(top)
  }
})
onHide(() => { showing.value = false })
watch(() => identity.value?.id, () => {
  if (showing.value && !checking) void refreshPage()
})
// #ifdef MP-WEIXIN
onShareAppMessage(() => {
  const path = benefitsPage.value?.sharePath()
  return path ? { title:'加入命盘说-万象有解 · 好友邀请', path } : { title:'命盘说-万象有解', path:urlFor(destination('home')) }
})
// #endif
</script>

<template>
  <AppShell section="commerce" :back-label="returnLabel" :back-to="returnTo" :title="titles[view]" :detail="view !== 'index' || !!origin"
    :pinned-actions="pinned" :back-action="origin || paymentFrom || shopReturn || (view === 'demo-address' && shopPage) ? headerAction : undefined">
    <template v-if="showBenefits" #backdrop><view class="benefits-mist">
      <image :src="silkTexture" class="benefits-silk" mode="aspectFill" aria-hidden="true" />
    </view></template>
    <view class="content-width stack">
      <view v-if="failed && (benefitsViews.some(item => item === requested) || requested === 'index')" class="panel stack" role="alert">
        <text class="panel-head">暂时无法同步体验权益</text>
        <text class="muted">请检查网络连接后重试。</text>
        <button v-if="origin" class="btn" @tap="returnToBenefitTask(origin.target)">{{ origin.label }}</button>
        <button class="btn primary" @tap="refreshPage">重新同步</button>
      </view>
      <view v-else-if="pending && gated && view === 'payment'" class="panel stack" role="status">
        <text class="muted">正在检查开放状态…</text>
      </view>
      <template v-else-if="view === 'index'">
        <BenefitsWorkspace v-if="showBenefits" ref="benefitsPage" view="index" :context="context" />
        <view v-else class="panel stack">
          <text class="panel-head">免费体验</text>
          <text>当前可使用基础工具、已开放的 AI 角色和报告功能。</text>
          <view class="actions">
            <NavLink class="btn primary" :to="destination('explore')">浏览体验工具</NavLink>
            <button v-if="origin" class="btn" @tap="returnToBenefitTask(origin.target)">{{ origin.label }}</button>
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
        <NavLink class="link commerce-payment" :to="paymentLink">支付说明</NavLink>
      </template>
      <template v-else-if="showBenefits">
        <BenefitsWorkspace :key="view" ref="benefitsPage" :view="view" :context="context" />
        <NavLink class="link commerce-payment" :to="paymentLink">支付说明</NavLink>
      </template>
      <template v-else-if="showShop">
        <view v-if="pending && (requestedDemo || internalProduct)" class="panel" role="status">正在检查演示权限…</view>
        <ShopWorkspace v-show="!pending || !(requestedDemo || internalProduct)" ref="shopPage"
          :key="[view, query.id, query.draft, identity?.id].join(':')" :view="view" :query="query" :demo="demo" :active="showing && !pending"
          @access-changed="refresh" />
      </template>
      <view v-else-if="view === 'payment'" class="panel stack task-notice">
        <text class="panel-head">报告精修</text>
        <text>在微信小程序的体验权益页查看购买开放状态、价格和订单。微信确认到账后，已购次数随账号同步。</text>
        <view class="actions">
          <NavLink v-if="access.benefits" class="btn primary" :to="destination('commerce', 'member', context)">查看体验权益</NavLink>
          <button v-if="paymentFrom || origin || shopReturn" class="btn" @tap="headerAction">{{ returnLabel }}</button>
        </view>
      </view>
      <view v-else class="panel stack task-notice">
        <text class="panel-head">{{ failed && gated ? '暂时无法核对开放状态'
          : activityCatalog ? '当前没有开放的商城活动'
            : requestedDemo || internalProduct ? '此账号没有内部演示权限' : requestedCatalog ? '珍宝阁目录暂未开放' : '当前可使用免费体验' }}</text>
        <text>支付暂未开放。{{ access.benefits ? '可查看体验额度和当前活动。' : '' }}{{ access.catalog ? '珍宝阁可浏览样品和收藏规格。' : '' }}</text>
        <view class="actions">
          <button v-if="failed && gated" class="btn primary" @tap="refreshPage">重新检查</button>
          <button v-if="paymentFrom || origin || shopReturn" class="btn" @tap="headerAction">{{ returnLabel }}</button>
          <NavLink v-if="access.benefits" class="btn" :to="destination('commerce', 'member', context)">查看体验权益</NavLink>
          <NavLink v-if="access.catalog" class="btn" :to="destination('commerce', 'shop')">浏览珍宝阁</NavLink>
          <NavLink v-if="!access.benefits && !access.catalog" class="btn" :to="destination('explore')">浏览免费体验</NavLink>
        </view>
      </view>
    </view>
  </AppShell>
</template>
<style scoped>
.benefits-mist { position:absolute; inset:0; overflow:hidden; background:radial-gradient(ellipse at 77% 12%,#51405c7a,#140d20 75%); }
.benefits-silk { position:absolute; inset:0; width:100%; height:100%; opacity:.2; }
.commerce-payment { justify-self:start; }
</style>
