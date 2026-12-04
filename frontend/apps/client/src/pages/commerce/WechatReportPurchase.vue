<script setup lang="ts">
import { onUnmounted, ref, watch } from 'vue'
import { api, apiMessage, bindWechat, identity, wechatCode } from '../../shared/api'
import { beijingTime, refreshBenefits, type WechatReportOffer } from '../../features/commerce/benefits'

type OrderState = 'pending' | 'delivered' | 'closed' | 'refunded'
type Order = { number: string; created_at: string; price_fen: number; state: OrderState }
type Payment = { mode: 'short_series_goods'; signData: string; paySig: string; signature: string }
type PaymentFailure = { errCode?: number; errMsg?: string }
type PaymentOptions = Payment & { success: () => void; fail: (error: PaymentFailure) => void }
declare const wx: { requestVirtualPayment?: (options: PaymentOptions) => void }
const props = defineProps<{ offer?: WechatReportOffer | null }>()
const orders = ref<Order[]>([])
const status = ref('')
const busy = ref(false)
const orderLabels: Record<OrderState, string> = {
  pending: '待确认', delivered: '已到账', closed: '已关闭', refunded: '已退款',
}
let generation = 0

function remember(order: Order) {
  const index = orders.value.findIndex(item => item.number === order.number)
  if (index === -1) orders.value.unshift(order)
  else orders.value[index] = order
}

watch(() => identity.value?.id, async (owner) => {
  const current = ++generation
  orders.value = []
  status.value = ''
  busy.value = false
  if (!owner) return
  try {
    const history = await api<Order[]>('/pay/orders')
    if (current === generation) orders.value = history
  } catch (error) {
    if (current === generation && props.offer) status.value = apiMessage(error)
  }
}, { immediate: true })
onUnmounted(() => { generation++ })

function price(fen: number) {
  return '¥' + (fen / 100).toFixed(2)
}

function iosSupported(version: string) {
  const [major = 0, minor = 0, patch = 0] = version.split('.').map(Number)
  return major > 8 || major === 8 && (minor > 0 || minor === 0 && patch >= 68)
}

async function verifyOrder(number: string, current: number, attempts = 1) {
  for (let attempt = 0; attempt < attempts && current === generation; attempt++) {
    const order = await api<Order>('/pay/query/' + number, { method: 'POST' })
    if (current !== generation) return
    remember(order)
    if (order.state === 'delivered') {
      status.value = '已到账 1 次报告精修，可以返回报告继续。'
      refreshBenefits()
      return
    }
    if (order.state !== 'pending') {
      status.value = '订单' + orderLabels[order.state] + '。'
      refreshBenefits()
      return
    }
    if (attempt + 1 < attempts) await new Promise(resolve => setTimeout(resolve, 1800))
  }
  if (current === generation) status.value = '微信订单正在确认，可稍后从购买记录查看。'
}

async function refreshOrder(order: Order) {
  if (busy.value) return
  const current = generation
  busy.value = true
  status.value = '正在向微信核对订单…'
  try {
    await verifyOrder(order.number, current)
  } catch (error) {
    if (current === generation) status.value = apiMessage(error)
  } finally {
    if (current === generation) busy.value = false
  }
}

async function buy() {
  if (busy.value || !props.offer) return
  // #ifdef MP-WEIXIN
  const device = uni.getSystemInfoSync()
  if (device.platform === 'ios' && !props.offer.ios_enabled) {
    status.value = '此小程序的 iOS 购买尚未开放。'
    return
  }
  if (device.platform === 'ios' && !iosSupported(device.version || '')) {
    status.value = '请将微信更新至 8.0.68 或更新版本后再购买。'
    return
  }
  if (typeof wx === 'undefined' || typeof wx.requestVirtualPayment !== 'function') {
    status.value = '当前微信版本暂不支持购买，请更新微信后重试。'
    return
  }
  const current = generation
  const offer = props.offer
  busy.value = true
  status.value = ''
  try {
    if (!identity.value?.wechat_linked) {
      await bindWechat()
      if (current === generation) status.value = '微信已绑定。你现在可以购买。'
      return
    }
    const code = await wechatCode()
    if (current !== generation) return
    const order = await api<Order & {payment: Payment}>('/pay/order', {
      method: 'POST', body: { code, price_fen: offer.price_fen },
    })
    if (current !== generation) return
    const { payment, ...item } = order
    remember(item)
    try {
      await new Promise<void>((resolve, reject) => wx.requestVirtualPayment!({
        ...payment, success: resolve, fail: reject,
      }))
    } catch (cause) {
      if (current !== generation) return
      const problem = cause as PaymentFailure
      status.value = problem.errCode === -2 || /cancel/i.test(problem.errMsg ?? '')
        ? '已取消微信支付。' : '微信支付未完成，可通过购买记录核对订单。'
      return
    }
    if (current !== generation) return
    status.value = '正在确认微信付款与到账状态…'
    await verifyOrder(item.number, current, 6)
  } catch (error) {
    if (current === generation) status.value = apiMessage(error)
  } finally {
    if (current === generation) busy.value = false
  }
  // #endif
}
</script>

<template>
  <view v-if="offer || orders.length" class="panel stack purchase-card">
    <text class="section-title">{{ offer?.title || '报告精修购买记录' }}</text>
    <template v-if="offer">
      <text class="muted">免费 AI 额度用完后使用。精修结果保存后扣除，生成失败时自动返还。</text>
      <view class="purchase-row">
        <text class="gold">{{ price(offer.price_fen) }}</text>
        <button class="btn primary" :disabled="busy" @tap="buy">
          {{ identity?.wechat_linked ? '微信购买' : '绑定微信' }}
        </button>
      </view>
    </template>
    <text v-if="status" class="muted small" role="status">{{ status }}</text>
    <view v-for="order in orders.slice(0, 5)" :key="order.number" class="purchase-row purchase-order">
      <view class="purchase-details">
        <text>{{ orderLabels[order.state] }} · {{ price(order.price_fen) }}</text>
        <text class="muted small">{{ beijingTime(order.created_at) }} · {{ order.number }}</text>
      </view>
      <button v-if="order.state === 'pending'" class="btn" :disabled="busy" @tap="refreshOrder(order)">核对订单</button>
    </view>
  </view>
</template>

<style scoped>
.purchase-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
.purchase-order { border-top: 1px solid var(--line); padding-top: 10px; }
.purchase-details { display: grid; gap: 4px; min-width: 0; overflow-wrap: anywhere; }
</style>
