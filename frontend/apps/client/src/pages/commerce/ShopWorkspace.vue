<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AppSwitch from '../../components/AppSwitch.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { products, type Product } from '../../features/commerce/state'
import {
  addressLabel, demoAllowed, demoState, fetchShopAccess, orderTransitions, sampleAddresses,
  savedSpecs, toggleSpec, visibleOrders, type DemoAddress, type DemoOrder, type DemoStatus,
} from '../../features/commerce/shop'
import { identity, requestId } from '../../shared/api'
import { back, confirmAction, destination, go, toast, type Query } from '../../shared/navigation'
import { dateKey } from '../../shared/storage'

const props = defineProps<{ view: string; query: Query }>()
const emit = defineEmits<{ 'access-changed': [] }>()
const product = computed(() => products.find(item => item.id === props.query.id))
const spec = ref(product.value?.spec.find(value => value === props.query.spec) || product.value?.spec[0] || '')
const favoritesOnly = ref(false)
const displayedProducts = computed(() => products.filter(item => !favoritesOnly.value || savedSpecs(item).length))
const isFavorite = computed(() => Boolean(product.value && savedSpecs(product.value).includes(spec.value)))

function artwork(productId: string) {
  let root = '/static/h5/shop/'
  // #ifdef MP-WEIXIN
  root = '/pages/commerce/static/'
  // #endif
  return root + 'shop-' + productId + '.webp'
}

const addresses = computed(() => demoState.state.value.addresses)
const editingAddress = computed(() => addresses.value.find(item => item.id === props.query.id))
const sampleOptions = computed(() => sampleAddresses
  .filter(sample => sample.id === editingAddress.value?.sample || !addresses.value.some(item => item.sample === sample.id))
  .map(sample => ({ value: sample.id, label: addressLabel(sample.id)! })))
const sample = ref(editingAddress.value?.sample || sampleOptions.value[0]?.value || '')
const setDefault = ref(editingAddress.value?.isDefault || false)
const addressId = ref('')
const addressOptions = computed(() => addresses.value.flatMap(item => {
  const label = addressLabel(item.sample)
  return label ? [{ value: item.id, label }] : []
}))
watch(addressOptions, options => {
  if (!options.some(item => item.value === addressId.value)) {
    const preferred = addresses.value.find(item => item.isDefault)?.id
    addressId.value = options.find(item => item.value === preferred)?.value || options[0]?.value || ''
  }
}, { immediate: true })
const qty = ref('1')
const quantities = computed(() => Array.from({ length: product.value?.stock || 0 }, (_, index) => {
  const value = String(index + 1)
  return { value, label: value + ' 件' }
}))
const draftId = /^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}$/i.test(props.query.draft || '')
  ? props.query.draft!
  : requestId()
const orders = computed(visibleOrders)
const order = computed(() => orders.value.find(item => item.id === props.query.id))
const orderDay = computed(() => {
  const created = order.value?.createdAt
  if (!created) return ''
  return created.includes('T') ? dateKey(new Date(created)) : created
})
const busy = ref(false)

function changeFavorite(item: Product) {
  if (toggleSpec(item, spec.value)) toast(isFavorite.value ? '已收藏所选规格。' : '已取消此规格的收藏。')
}

function openCheckout(item: Product) {
  go(destination('commerce', 'demo-checkout', { id: item.id, draft: requestId() }))
}

async function demoAction(action: () => void) {
  if (busy.value) return
  busy.value = true
  const owner = identity.value?.id
  try {
    const access = await fetchShopAccess()
    if (owner !== identity.value?.id || !demoAllowed(access)) {
      toast('当前账号的演示权限已失效。')
      emit('access-changed')
      return
    }
    action()
  } catch {
    toast('暂时无法核对演示权限，请重试。')
  } finally {
    busy.value = false
  }
}

function saveAddress() {
  void demoAction(() => {
    const existing = editingAddress.value
    if ((props.query.id && !existing) || !sampleOptions.value.some(item => item.value === sample.value)) return
    const id = existing?.id || requestId()
    const others = addresses.value.filter(item => item.id !== id)
    const defaultId = setDefault.value || !others.length
      ? id
      : (others.find(item => item.isDefault) || others[0])?.id
    const updated = [
      { id, sample: sample.value, isDefault: defaultId === id },
      ...others.map(item => ({ ...item, isDefault: item.id === defaultId })),
    ]
    if (demoState.write({ ...demoState.state.value, addresses: updated })) {
      back(destination('commerce', 'demo-addresses'))
    }
  })
}

function removeAddress(address: DemoAddress) {
  confirmAction('删除模拟地址', '移除这条虚构地址。已有模拟订单仍保留其样例地址。', () => {
    void demoAction(() => {
      const kept = addresses.value.filter(item => item.id !== address.id)
      if (!kept.some(item => item.isDefault) && kept[0]) kept[0] = { ...kept[0], isDefault: true }
      demoState.write({ ...demoState.state.value, addresses: kept })
    })
  })
}

function placeOrder() {
  void demoAction(() => {
    if (orders.value.some(item => item.id === draftId)) {
      go(destination('commerce', 'demo-order', { id: draftId }), 'replace')
      return
    }
    const item = product.value
    const address = addresses.value.find(value => value.id === addressId.value)
    const quantity = Number(qty.value)
    if (!item || !address || !addressLabel(address.sample) || !item.spec.includes(spec.value)
      || !Number.isInteger(quantity) || quantity < 1 || quantity > item.stock) {
      toast('请核对商品规格、数量和模拟地址。')
      return
    }
    const next: DemoOrder = {
      id: draftId, productId: item.id, product: item.title, spec: spec.value,
      quantity, unitAmount: item.price, amount: quantity * item.price, address: address.sample,
      createdAt: new Date().toISOString(), status: '模拟待确认',
    }
    const state = demoState.state.value
    if (demoState.write({ ...state, orders: [next, ...state.orders] })) {
      go(destination('commerce', 'demo-order', { id: next.id }), 'replace')
    }
  })
}

function updateOrder(status: DemoStatus) {
  const update = () => void demoAction(() => {
    const current = order.value
    if (!current || !orderTransitions[current.status].includes(status)) return
    const state = demoState.state.value
    demoState.write({ ...state, orders: [{ ...current, status }, ...state.orders.filter(item => item.id !== current.id)] })
  })
  if (status === '已取消') confirmAction('取消此模拟订单？', '取消后将结束这条模拟订单。', update)
  else update()
}
</script>

<template>
  <view class="stack">
    <text v-if="view.startsWith('demo')" class="notice">内部演示 · 仅使用虚构资料。金额与订单状态均为本机样例。</text>

    <template v-if="view === 'shop' || view === 'demo'">
      <view class="catalog-intro">
        <text class="muted">{{ view === 'shop' ? '浏览样品，查看并收藏喜欢的规格。' : '选择一件样品，演练从结算到订单的操作。' }}</text>
        <view v-if="view === 'demo'" class="actions">
          <NavLink class="btn" :to="destination('commerce', 'demo-addresses')">模拟收货地址</NavLink>
          <NavLink class="btn" :to="destination('commerce', 'demo-orders')">模拟订单</NavLink>
        </view>
        <button v-else class="btn" :aria-pressed="favoritesOnly" @tap="favoritesOnly = !favoritesOnly">
          {{ favoritesOnly ? '显示全部' : '只看收藏' }}
        </button>
      </view>
      <view v-if="displayedProducts.length" class="catalog-grid">
        <view v-for="item in displayedProducts" :key="item.id" class="shop-card">
          <image class="shop-image" mode="aspectFill" :src="artwork(item.id)" :alt="item.title" />
          <view class="shop-card-body stack">
            <text class="panel-head">{{ item.title }}</text>
            <text class="muted">{{ item.description }}</text>
            <view class="actions specs">
              <text v-for="option in item.spec" :key="option" class="chip">{{ option }}</text>
            </view>
            <text v-if="view === 'shop' && savedSpecs(item).length" class="gold">已收藏 {{ savedSpecs(item).join('、') }}</text>
            <button v-if="view === 'demo'" class="btn" @tap="openCheckout(item)">模拟结算</button>
            <NavLink v-else class="btn" :to="destination('commerce', 'product', { id: item.id })">查看 {{ item.title }}</NavLink>
          </view>
        </view>
      </view>
      <view v-else class="panel stack">
        <text class="panel-head">还没有收藏的规格</text>
        <text class="muted">打开商品详情，选择规格并收藏。</text>
        <button class="btn" @tap="favoritesOnly = false">浏览全部样品</button>
      </view>
    </template>

    <template v-else-if="view === 'product' || view === 'demo-checkout'">
      <view v-if="product" class="product-layout">
        <view class="shop-card">
          <image class="shop-image" mode="aspectFill" :src="artwork(product.id)" :alt="product.title" />
        </view>
        <view class="panel stack">
          <text class="panel-head">{{ product.title }}</text>
          <text class="muted">{{ product.description }}</text>
          <SelectField v-model="spec" label="样品规格" :options="product.spec.map(value => ({ value, label: value }))" />
          <template v-if="view === 'product'">
            <button class="btn primary" :aria-pressed="isFavorite" @tap="changeFavorite(product)">
              {{ isFavorite ? '取消收藏此规格' : '收藏此规格' }}
            </button>
          </template>
          <template v-else>
            <SelectField v-model="qty" label="模拟数量" :options="quantities" />
            <SelectField v-if="addressOptions.length" v-model="addressId" label="模拟收货地址" :options="addressOptions" />
            <NavLink class="link" :to="destination('commerce', 'demo-addresses')">
              {{ addressOptions.length ? '管理模拟地址' : '请先添加模拟地址' }}
            </NavLink>
            <view class="row"><text>样例合计</text><text class="gold">¥{{ product.price * Number(qty) }}</text></view>
            <button class="btn primary" :disabled="busy || !addressId" @tap="placeOrder">
              {{ busy ? '正在核对演示权限…' : '创建模拟订单' }}
            </button>
          </template>
        </view>
      </view>
      <view v-else class="panel stack">
        <text class="panel-head">找不到此商品</text>
        <NavLink class="btn" :to="destination('commerce', view === 'product' ? 'shop' : 'demo')">返回样品列表</NavLink>
      </view>
    </template>

    <template v-else-if="view === 'demo-addresses'">
      <view class="panel stack">
        <view v-for="entry in addresses" :key="entry.id" class="sample-row">
          <view class="stack">
            <text>{{ addressLabel(entry.sample) }}</text>
            <text v-if="entry.isDefault" class="gold">默认模拟地址</text>
          </view>
          <view class="actions">
            <NavLink class="btn" :to="destination('commerce', 'demo-address', { id: entry.id })">编辑</NavLink>
            <button class="btn" :disabled="busy" @tap="removeAddress(entry)">删除</button>
          </view>
        </view>
        <text v-if="!addresses.length" class="muted">还没有模拟地址。可从虚构地址中选择一条。</text>
        <NavLink v-if="addresses.length < sampleAddresses.length" class="btn primary" :to="destination('commerce', 'demo-address')">
          添加模拟地址
        </NavLink>
      </view>
    </template>

    <template v-else-if="view === 'demo-address'">
      <view v-if="(!query.id || editingAddress) && sampleOptions.length" class="panel stack">
        <SelectField v-model="sample" label="预置虚构地址" :options="sampleOptions" />
        <view class="row">
          <text>设为默认地址</text>
          <AppSwitch :checked="setDefault" label="设为默认地址" @change="setDefault = $event" />
        </view>
        <button class="btn primary" :disabled="busy" @tap="saveAddress">保存模拟地址</button>
      </view>
      <view v-else class="panel stack">
        <text class="panel-head">{{ query.id ? '此模拟地址已移除' : '预置虚构地址已全部添加' }}</text>
        <NavLink class="btn" :to="destination('commerce', 'demo-addresses')">返回模拟地址列表</NavLink>
      </view>
    </template>

    <template v-else-if="view === 'demo-orders'">
      <view v-if="orders.length" class="stack">
        <NavLink v-for="entry in orders" :key="entry.id" class="panel stack" :to="destination('commerce', 'demo-order', { id: entry.id })">
          <view class="row"><text class="panel-head">{{ entry.product }}</text><text class="gold">{{ entry.status }}</text></view>
          <text class="muted">{{ entry.spec }} · {{ entry.quantity }} 件 · 样例合计 ¥{{ entry.amount }}</text>
        </NavLink>
      </view>
      <view v-else class="panel stack">
        <text class="panel-head">还没有模拟订单</text>
        <NavLink class="btn primary" :to="destination('commerce', 'demo')">选择样品并模拟结算</NavLink>
      </view>
    </template>

    <template v-else-if="view === 'demo-order'">
      <view v-if="order" class="panel stack">
        <view class="row"><text class="panel-head">{{ order.product }}</text><text class="gold">{{ order.status }}</text></view>
        <view class="row"><text>规格</text><text>{{ order.spec }} · {{ order.quantity }} 件</text></view>
        <view class="row"><text>模拟收货地址</text><text>{{ addressLabel(order.address || undefined) || '旧版样例地址已隐藏' }}</text></view>
        <view class="row"><text>样例合计</text><text class="gold">¥{{ order.amount }}</text></view>
        <view class="row"><text>创建日期</text><text class="muted">{{ orderDay }}</text></view>
        <view class="actions">
          <button v-if="order.status === '模拟待确认'" class="btn" :disabled="busy" @tap="updateOrder('已取消')">取消模拟订单</button>
          <button v-if="order.status === '模拟待确认'" class="btn primary" :disabled="busy" @tap="updateOrder('模拟已确认')">模拟确认</button>
          <button v-if="order.status === '模拟已确认'" class="btn" :disabled="busy" @tap="updateOrder('模拟售后')">模拟售后</button>
          <NavLink class="link" :to="destination('commerce', 'demo-orders')">全部模拟订单</NavLink>
        </view>
      </view>
      <view v-else class="panel stack">
        <text class="panel-head">找不到此模拟订单</text>
        <NavLink class="btn" :to="destination('commerce', 'demo-orders')">返回模拟订单列表</NavLink>
      </view>
    </template>
  </view>
</template>

<style scoped>
.catalog-intro, .sample-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.catalog-grid, .product-layout {
  display: grid;
  gap: 16px;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.product-layout {
  grid-template-columns: minmax(0, 3fr) minmax(0, 2fr);
  align-items: start;
}
.shop-card {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid #ad817050;
  border-radius: 18px;
  background: linear-gradient(155deg, #35253f, #21182e);
}
.shop-image {
  display: block;
  width: 100%;
  height: auto;
  aspect-ratio: 3 / 2;
  background-color: #241320;
}
.shop-card-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  padding: 18px;
}
.shop-card-body .btn { margin-top: auto; }
.specs { gap: 6px; }
.specs .chip { min-height: 0; padding: 4px 8px; }
.sample-row + .sample-row { border-top: 1px solid #ad817050; padding-block-start: 14px; }

@media (max-width: 860px) {
  .catalog-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 600px) {
  .catalog-grid, .product-layout { grid-template-columns: minmax(0, 1fr); }
  .shop-card-body { padding: 16px; }
}
</style>
