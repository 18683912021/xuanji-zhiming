<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import AppSwitch from '../../components/AppSwitch.vue'
import ArtworkThumbnail from '../../components/ArtworkThumbnail.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { products, type Product } from '../../features/commerce/state'
import {
  addressLabel, checkoutContext, demoAllowed, demoDraftId, demoState, fetchShopAccess, orderTransitions, sampleAddresses,
  savedSpecs, toggleSpec, visibleOrders, type DemoAddress, type DemoDraft, type DemoOrder, type DemoStatus,
} from '../../features/commerce/shop'
import { identity, requestId } from '../../shared/api'
import { back, confirmAction, decodeRouteValue, destination, go, toast, type Query } from '../../shared/navigation'
import { dateKey } from '../../shared/storage'
import { silkTexture } from '../../shared/artwork'

const props = defineProps<{ view: string; query: Query; active: boolean }>()
const emit = defineEmits<{ 'access-changed': [] }>()
const product = computed(() => products.find(item => item.id === props.query.id))
const draftId = demoDraftId(props.query.draft) || requestId()
const checkout = computed(() => checkoutContext(props.query))
const orders = computed(visibleOrders)
const order = computed(() => orders.value.find(item => item.id === props.query.id))
const placed = computed(() => orders.value.find(item => item.id === draftId && item.productId === product.value?.id))
const savedDraft = computed(() => {
  const draft = demoState.state.value.drafts?.[draftId]
  if (draft?.productId === product.value?.id) return draft
})
const spec = ref(product.value?.variants.find(value => value.label === (placed.value?.spec || savedDraft.value?.spec || decodeRouteValue(props.query.spec)))?.label
  || product.value?.variants[0]?.label || '')
const variant = computed(() => product.value?.variants.find(item => item.label === spec.value))
const favoritesOnly = ref(props.query.filter === 'saved')
const catalogSelection = ref<Record<string, string>>({})
const displayedProducts = computed(() => products.filter(item => !favoritesOnly.value || savedSpecs(item).length))
const isFavorite = computed(() => Boolean(product.value && savedSpecs(product.value).includes(spec.value)))

function artwork(productId: string) {
  let root = '/static/h5/shop/'
  // #ifdef MP-WEIXIN
  root = '/pages/commerce/static/'
  // #endif
  return root + 'shop-' + productId + '.webp'
}

const addresses = computed(() => demoState.state.value.addresses.filter(item => addressLabel(item.sample)))
const editingAddress = computed(() => addresses.value.find(item => item.id === props.query.id))
const sampleOptions = computed(() => sampleAddresses
  .filter(sample => sample.id === editingAddress.value?.sample || !addresses.value.some(item => item.sample === sample.id))
  .map(sample => ({ value: sample.id, label: addressLabel(sample.id)! })))
const sample = ref(editingAddress.value?.sample || sampleOptions.value[0]?.value || '')
const setDefault = ref(editingAddress.value?.isDefault || false)
const originalAddress = { sample: sample.value, isDefault: setDefault.value }
const newAddressId = requestId()
const addressDirty = computed(() => sample.value !== originalAddress.sample || setDefault.value !== originalAddress.isDefault)
const addressId = ref(savedDraft.value?.addressId || '')
const addressOptions = computed(() => addresses.value.flatMap(item => {
  const label = addressLabel(item.sample)
  return label ? [{ value: item.id, label }] : []
}))
function syncAddress() {
  const options = addressOptions.value
  if (savedDraft.value?.addressId && options.some(item => item.value === savedDraft.value?.addressId)) {
    addressId.value = savedDraft.value.addressId
  }
  if (!options.some(item => item.value === addressId.value)) {
    const preferred = addresses.value.find(item => item.isDefault)?.id
    addressId.value = options.find(item => item.value === preferred)?.value || options[0]?.value || ''
  }
}
watch([addressOptions, () => savedDraft.value?.addressId], syncAddress, { immediate: true })
const qty = ref(savedDraft.value?.quantity || '1')
const quantities = computed(() => Array.from({ length: product.value?.stock || 0 }, (_, index) => {
  const value = String(index + 1)
  return { value, label: value + ' 件' }
}))
const total = computed(() => (variant.value?.unitAmount || 0) * Number(qty.value))
const orderArtwork = (item: DemoOrder) => {
  const name = item.artwork || products.find(product => product.id === item.productId)?.variants.find(option => option.label === item.spec)?.artwork
  return name ? artwork(name) : undefined
}
const orderDay = computed(() => {
  const created = order.value?.createdAt
  if (!created) return ''
  return created.includes('T') ? dateKey(new Date(created)) : created
})
const busy = ref(false)
const writeError = ref('')
const payment = computed(() => destination('commerce', 'payment', {
  returnShop: props.view, returnItem: props.query.id, returnSpec: spec.value || undefined,
  returnDraft: props.view === 'demo-checkout' ? draftId : undefined, filter: props.query.filter,
}))

function persistDraft() {
  const item = product.value
  if (props.view !== 'demo-checkout' || !props.active || !item || !variant.value || placed.value) return
  const state = demoState.state.value
  const next: DemoDraft = { productId: item.id, spec: spec.value, quantity: qty.value, addressId: addressId.value }
  const previous = state.drafts?.[draftId]
  if (previous && previous.productId !== item.id) return
  if (previous?.spec === next.spec && previous.quantity === next.quantity && previous.addressId === next.addressId) return
  writeError.value = demoState.write({ ...state, drafts: { ...state.drafts, [draftId]: next } }) ? '' : '结算草稿暂未保存，请重试。'
}
watch([spec, qty, addressId], persistDraft, { flush: 'sync' })
onMounted(() => {
  if (props.view !== 'demo-checkout' || !product.value) return
  persistDraft()
  if (!demoDraftId(props.query.draft)) void go(destination('commerce', 'demo-checkout', { id: product.value.id, draft: draftId }), 'replace')
})

function changeFavorite(item: Product) {
  if (toggleSpec(item, spec.value)) toast(isFavorite.value ? '已收藏所选规格。' : '已取消此规格的收藏。')
}

function catalogVariant(item: Product) {
  const saved = savedSpecs(item)
  const selection = catalogSelection.value[item.id]
  return item.variants.find(option => option.label === selection && (!favoritesOnly.value || saved.includes(selection)))
    || item.variants.find(option => favoritesOnly.value && saved[0] === option.label) || item.variants[0]!
}

function changeCatalogFavorite(item: Product) {
  const label = catalogVariant(item).label
  if (toggleSpec(item, label)) toast(savedSpecs(item).includes(label) ? '已收藏所选规格。' : '已取消此规格的收藏。')
}

function openCheckout(item: Product) {
  void go(destination('commerce', 'demo-checkout', { id: item.id, draft: requestId(), spec: catalogVariant(item).label }))
}

async function demoAction(action: () => void) {
  if (busy.value || !props.active) return
  busy.value = true
  const owner = identity.value?.id
  try {
    const access = await fetchShopAccess()
    if (!props.active) return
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
    const id = existing?.id || newAddressId
    const others = addresses.value.filter(item => item.id !== id)
    const defaultId = setDefault.value || !others.length
      ? id
      : (others.find(item => item.isDefault) || others[0])?.id
    const updated = [
      { id, sample: sample.value, isDefault: defaultId === id },
      ...others.map(item => ({ ...item, isDefault: item.id === defaultId })),
    ]
    const state = demoState.state.value
    const key = checkout.value.checkout
    const draft = key ? state.drafts?.[key] : undefined
    const drafts = key && draft?.productId === checkout.value.item && draft
      ? { ...state.drafts, [key]: { ...draft, addressId: id } } : state.drafts
    if (demoState.write({ ...state, addresses: updated, drafts })) {
      if (key) returnToCheckout()
      else void back(destination('commerce', 'demo-addresses'))
    }
  })
}

function chooseAddress(address: DemoAddress, returning: boolean) {
  void demoAction(() => {
    const state = demoState.state.value
    if (!addresses.value.some(item => item.id === address.id)) return
    if (returning) {
      const key = checkout.value.checkout
      const draft = key ? state.drafts?.[key] : undefined
      if (!key || !draft || draft.productId !== checkout.value.item) return
      if (demoState.write({ ...state, drafts: { ...state.drafts, [key]: { ...draft, addressId: address.id } } })) returnToCheckout()
    } else demoState.write({ ...state, addresses: addresses.value.map(item => ({ ...item, isDefault: item.id === address.id })) })
  })
}

function returnToCheckout() {
  const { checkout: draft, item: id } = checkout.value
  if (!draft || !id) return
  const pages = getCurrentPages()
  const index = pages.findIndex(page => {
    const data = page as typeof page & { options?: Query; $page?: { options?: Query } }
    const options = data.options || data.$page?.options
    return data.route === 'pages/commerce/index' && options?.view === 'demo-checkout' && options.draft === draft
  })
  if (index >= 0 && index < pages.length - 1) void uni.navigateBack({ delta: pages.length - 1 - index })
  else void go(destination('commerce', 'demo-checkout', { id, draft }), 'replace')
}

function requestBack() {
  if (busy.value) return
  const fallback = destination('commerce', 'demo-addresses', checkout.value)
  const leave = () => { void back(fallback) }
  if (!addressDirty.value) leave()
  else confirmAction('放弃地址修改？', '退出后会保留上次保存的样例地址。', leave)
}
defineExpose({ requestBack })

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
    if (placed.value) {
      void go(destination('commerce', 'demo-order', { id: draftId }), 'replace')
      return
    }
    const item = product.value
    const address = addresses.value.find(value => value.id === addressId.value)
    const quantity = Number(qty.value)
    const snapshot = addressLabel(address?.sample)
    if (!item || !snapshot || !address || !variant.value || writeError.value || orders.value.some(entry => entry.id === draftId)
      || !Number.isInteger(quantity) || quantity < 1 || quantity > item.stock) {
      toast('请核对商品规格、数量和模拟地址。')
      return
    }
    const next: DemoOrder = {
      id: draftId, productId: item.id, product: item.title, spec: spec.value,
      quantity, unitAmount: variant.value.unitAmount, amount: total.value, address: address.sample,
      addressSnapshot: snapshot, artwork: variant.value.artwork,
      createdAt: new Date().toISOString(), status: '模拟待确认',
    }
    const state = demoState.state.value
    const drafts = { ...state.drafts }
    delete drafts[draftId]
    if (demoState.write({ ...state, drafts, orders: [next, ...state.orders] })) {
      void go(destination('commerce', 'demo-order', { id: next.id }), 'replace')
    }
  })
}

function updateOrder(status: DemoStatus) {
  const update = () => void demoAction(() => {
    const current = order.value
    if (!current || !orderTransitions[current.status]?.includes(status)) return
    const state = demoState.state.value
    demoState.write({ ...state, orders: [{ ...current, status }, ...state.orders.filter(item => item.id !== current.id)] })
  })
  if (status === '已取消') confirmAction('取消此模拟订单？', '取消后将结束这条模拟订单。', update)
  else update()
}
</script>

<template>
  <view class="stack shop-workspace">
    <view v-if="view.startsWith('demo')" class="notice simulation-note">
      <image class="simulation-texture" :src="silkTexture" mode="aspectFill" aria-hidden="true" />
      <text class="panel-head block">内部模拟</text>
      <text class="small muted">仅使用虚构地址。样例金额与订单保存在当前设备的本账号下。</text>
    </view>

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
          <image :key="catalogVariant(item).artwork" class="shop-image" mode="aspectFill" :src="artwork(catalogVariant(item).artwork)" :alt="item.title + ' · ' + catalogVariant(item).label" />
          <view class="shop-card-body stack">
            <text class="panel-head">{{ item.title }}</text>
            <text class="muted">{{ item.description }}</text>
            <view class="actions specs">
              <button v-for="option in (favoritesOnly ? item.variants.filter(entry => savedSpecs(item).includes(entry.label)) : item.variants)" :key="option.label" class="chip"
                :class="{ selected: catalogVariant(item).label === option.label }" :aria-pressed="catalogVariant(item).label === option.label" @tap="catalogSelection[item.id] = option.label">{{ option.label }}</button>
            </view>
            <text class="muted small">{{ catalogVariant(item).description }}</text>
            <button v-if="view === 'demo'" class="btn" @tap="openCheckout(item)">模拟结算</button>
            <view v-else class="actions">
              <button class="btn" :aria-pressed="savedSpecs(item).includes(catalogVariant(item).label)" @tap="changeCatalogFavorite(item)">{{ savedSpecs(item).includes(catalogVariant(item).label) ? '取消收藏此规格' : '收藏此规格' }}</button>
              <NavLink class="link" :to="destination('commerce', 'product', { id: item.id, spec: catalogVariant(item).label, filter: favoritesOnly ? 'saved' : undefined })">查看样品详情</NavLink>
            </view>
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
      <view v-if="product && variant" class="product-layout">
        <view class="shop-card">
          <image :key="variant.artwork" class="shop-image" mode="aspectFill" :src="artwork(variant.artwork)" :alt="product.title + ' · ' + variant.label" />
        </view>
        <view class="panel stack">
          <text class="panel-head">{{ product.title }}</text>
          <text class="product-variant gold">{{ variant.label }}</text>
          <text class="muted">{{ variant.description }}</text>
          <view v-if="!placed || view === 'product'" class="actions specs" aria-label="样品规格">
            <button v-for="option in product.variants" :key="option.label" class="chip" :class="{ selected: spec === option.label }"
              :aria-pressed="spec === option.label" @tap="spec = option.label">{{ option.label }}</button>
          </view>
          <template v-if="view === 'product'">
            <button class="btn primary" :aria-pressed="isFavorite" @tap="changeFavorite(product)">
              {{ isFavorite ? '取消收藏此规格' : '收藏此规格' }}
            </button>
          </template>
          <template v-else-if="placed">
            <text>{{ placed.quantity }} 件 · 样例合计 ¥{{ placed.amount }}</text>
            <NavLink class="btn primary" :to="destination('commerce', 'demo-order', { id: placed.id })">查看已创建的模拟订单</NavLink>
          </template>
          <template v-else>
            <SelectField v-model="qty" label="模拟数量" :options="quantities" />
            <view class="checkout-address stack">
              <text class="field-label">模拟收货地址</text>
              <text v-if="addressId">{{ addressOptions.find(item => item.value === addressId)?.label }}</text>
              <text v-else class="muted">请先加入一条预置虚构地址。</text>
            </view>
            <NavLink class="btn" :to="destination('commerce', addressOptions.length ? 'demo-addresses' : 'demo-address', { checkout: draftId, item: product.id })">
              {{ addressOptions.length ? '更换或编辑模拟地址' : '添加预置模拟地址' }}
            </NavLink>
            <view class="checkout-summary stack" aria-label="订单金额核对">
              <view class="row"><text>样例单价</text><text>¥{{ variant.unitAmount }}</text></view>
              <view class="row"><text>数量</text><text>{{ qty }} 件</text></view>
              <view class="row"><text>样例合计</text><text class="gold">¥{{ total }}</text></view>
            </view>
            <view v-if="writeError" class="notice stack" role="alert"><text>{{ writeError }}</text><button class="link" @tap="persistDraft">重试保存草稿</button></view>
            <button class="btn primary" :disabled="busy || !addressId || !!writeError" @tap="placeOrder">
              {{ busy ? '正在核对演示权限…' : '创建模拟订单' }}
            </button>
          </template>
        </view>
      </view>
      <view v-else class="panel stack">
        <text class="panel-head">找不到此商品</text>
        <text class="muted">样品可能已移除，可以回目录选择其他规格。</text>
        <NavLink class="btn" :to="destination('commerce', view === 'product' ? 'shop' : 'demo', { filter: query.filter === 'saved' ? 'saved' : undefined })">返回样品列表</NavLink>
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
            <button v-if="checkout.checkout" class="btn primary" :disabled="busy" @tap="chooseAddress(entry, true)">使用此地址</button>
            <button v-if="!entry.isDefault" class="btn" :disabled="busy" @tap="chooseAddress(entry, false)">设为默认</button>
            <NavLink class="btn" :to="destination('commerce', 'demo-address', { ...checkout, id: entry.id })">编辑</NavLink>
            <button class="btn" :disabled="busy" @tap="removeAddress(entry)">删除</button>
          </view>
        </view>
        <text v-if="!addresses.length" class="muted">还没有模拟地址。可从虚构地址中选择一条。</text>
        <NavLink v-if="addresses.length < sampleAddresses.length" class="btn" :to="destination('commerce', 'demo-address', checkout)">
          添加模拟地址
        </NavLink>
        <button v-if="checkout.checkout" class="link" @tap="returnToCheckout">返回原结算草稿</button>
      </view>
    </template>

    <template v-else-if="view === 'demo-address'">
      <view v-if="(!query.id || editingAddress) && sampleOptions.length" class="panel stack">
        <SelectField v-model="sample" label="预置虚构地址" :options="sampleOptions" />
        <view class="row">
          <text>设为默认地址</text>
          <AppSwitch :checked="setDefault" label="设为默认地址" @change="setDefault = $event" />
        </view>
        <view class="actions"><button class="btn primary" :disabled="busy" @tap="saveAddress">保存模拟地址</button>
          <button class="btn" :disabled="busy" @tap="requestBack">退出编辑</button></view>
      </view>
      <view v-else class="panel stack">
        <text class="panel-head">{{ query.id ? '此模拟地址已移除' : '预置虚构地址已全部添加' }}</text>
        <NavLink class="btn" :to="destination('commerce', 'demo-addresses', checkout)">返回模拟地址列表</NavLink>
      </view>
    </template>

    <template v-else-if="view === 'demo-orders'">
      <view v-if="orders.length" class="stack">
        <NavLink v-for="entry in orders" :key="entry.id" class="panel order-row" :to="destination('commerce', 'demo-order', { id: entry.id })">
          <ArtworkThumbnail :src="orderArtwork(entry)" />
          <view class="order-names"><text class="panel-head block">{{ entry.product }}</text><text class="muted small">{{ entry.spec }} · {{ entry.quantity }} 件</text></view>
          <view class="order-total"><text class="gold block">{{ entry.status }}</text><text class="small muted">¥{{ entry.amount }}</text></view>
        </NavLink>
      </view>
      <view v-else class="panel stack">
        <text class="panel-head">还没有模拟订单</text>
        <NavLink class="btn primary" :to="destination('commerce', 'demo')">选择样品并模拟结算</NavLink>
      </view>
    </template>

    <template v-else-if="view === 'demo-order'">
      <view v-if="order" class="panel stack">
        <view class="order-row"><ArtworkThumbnail :src="orderArtwork(order)" /><text class="panel-head order-names">{{ order.product }}</text><text class="gold order-total">{{ order.status }}</text></view>
        <view class="row"><text>规格</text><text>{{ order.spec }} · {{ order.quantity }} 件</text></view>
        <view class="row"><text>模拟收货地址</text><text>{{ order.addressSnapshot || addressLabel(order.address || undefined) || '旧版样例地址已隐藏' }}</text></view>
        <view class="row"><text>样例单价</text><text>¥{{ order.unitAmount }}</text></view>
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
    <NavLink v-if="['shop','product','demo','demo-checkout','demo-orders'].includes(view)" class="link shop-payment" :to="payment">支付说明</NavLink>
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
.simulation-note { position:relative; isolation:isolate; overflow:hidden; }
.simulation-texture { position:absolute; inset:0; width:100%; height:100%; opacity:.2; z-index:-1; pointer-events:none; }
.product-variant { font-weight:650; }
.checkout-summary { border-top:1px solid #ad817050; padding-top:8px; }
.checkout-summary,.order-total { font-variant-numeric:tabular-nums; }
.order-row { display:flex; align-items:center; gap:10px; }
.order-names { flex:1; min-width:0; overflow-wrap:anywhere; }
.order-total { flex:none; text-align:right; }
.shop-payment { justify-self:start; }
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
.specs .chip { min-height: 44px; padding: 6px 9px; }
.sample-row + .sample-row { border-top: 1px solid #ad817050; padding-block-start: 14px; }

@media (max-width: 860px) {
  .catalog-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 600px) {
  .catalog-grid, .product-layout { grid-template-columns: minmax(0, 1fr); }
  .shop-card-body { padding: 16px; }
}
</style>
