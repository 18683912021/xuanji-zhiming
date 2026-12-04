<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import ActionDock from '../../components/ActionDock.vue'
import AppSwitch from '../../components/AppSwitch.vue'
import ArtworkThumbnail from '../../components/ArtworkThumbnail.vue'
import CopyButton from '../../components/CopyButton.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
// #ifdef MP-WEIXIN
import ModalLayer from '../../components/ModalLayer.vue'
// #endif
// #ifdef H5
import { releaseModalHistory, trackModalHistory } from '../../shared/modalHistory'
// #endif
import type { Catalog, Product } from '../../features/commerce/state'
import {
  catalogContext, checkoutContext, demoDraftId, demoState, fetchCatalog, fetchDemoAddresses, fetchDemoOrder,
  fetchDemoOrders, legacyOrders, orderFilters, orderStatus, readOrderFilter, removeDemoAddress, saveDemoAddress,
  savedSpecs, shopBack, submitDemoOrder, toggleSpec, updateDemoOrder, type AddressBook, type DemoAddress,
  type DemoDraft, type DemoOrder, type DemoStatus, type OrderFilter,
} from '../../features/commerce/shop'
import { ApiError, apiMessage, requestId } from '../../shared/api'
import { beijingStamp } from '../../shared/beijingTime'
import { confirmAction, decodeRouteValue, destination, go, toast, type Query } from '../../shared/navigation'

const props = defineProps<{ view: string; query: Query; active: boolean; demo: boolean }>()
const emit = defineEmits<{ 'access-changed': [] }>()
const draftId = demoDraftId(props.query.draft) || requestId()
const checkout = computed(() => checkoutContext(props.query))
const fromCatalog = computed(() => catalogContext(props.query))
const demoCatalog = computed(() => props.view === 'demo' || props.view === 'demo-checkout' || props.query.entry === 'demo')
const listTarget = computed(() => destination('commerce', props.query.entry === 'demo' ? 'demo' : 'shop', fromCatalog.value))
const catalog = ref<Catalog>()
const category = ref(props.query.category || 'all')
const favoritesOnly = ref(props.query.filter === 'saved')
const displayedProducts = computed(() => (catalog.value?.products || []).filter(item =>
  (category.value === 'all' || item.categories.includes(category.value)) && (!favoritesOnly.value || savedSpecs(item).length),
))
function firstVariant(item: Product) {
  return item.variants.find(option => favoritesOnly.value && option.label === savedSpecs(item)[0]) || item.variants[0]
}
const railTop = ref(0)
let lastRailTop = 0
function railScrolled(event: { detail: { scrollLeft: number } }) { lastRailTop = event.detail.scrollLeft }
async function restoreRail() {
  if (!lastRailTop || !['shop', 'demo'].includes(props.view)) return
  railTop.value = 0
  await nextTick()
  railTop.value = lastRailTop
}

const product = computed(() => catalog.value?.products.find(item => item.id === props.query.id))
const storedDraft = computed(() => {
  const draft = demoState.state.value.drafts?.[draftId]
  return draft?.productId === product.value?.id ? draft : undefined
})
const spec = ref('')
const qty = ref(1)
const addressId = ref('')
const variant = computed(() => product.value?.variants.find(item => item.id === spec.value))
const total = computed(() => (variant.value?.unitAmount || 0) * qty.value)
const isFavorite = computed(() => !!product.value && !!variant.value && savedSpecs(product.value).includes(variant.value.label))
const gallery = ref(0)
function galleryChanged(event: { detail: { current: number } }) { gallery.value = event.detail.current }
function turnGallery(step: number) {
  const total = product.value?.variants.length || 1
  gallery.value = (gallery.value + step + total) % total
}
function artwork(name: string) {
  // #ifdef MP-WEIXIN
  return '/pages/commerce/static/shop-' + name + '.jpg'
  // #endif
  // #ifdef H5
  return '/static/h5/shop/shop-' + name + '.webp'
  // #endif
}
function orderArtwork(item: DemoOrder) { return item.artwork ? artwork(item.artwork) : undefined }
function changeFavorite() {
  if (product.value && variant.value && toggleSpec(product.value, variant.value.label)) {
    toast(isFavorite.value ? '已收藏所选规格。' : '已取消此规格的收藏。')
  }
}

const choice = ref(false)
const pendingSpec = ref('')
const pendingQty = ref(1)
function openChoice() {
  pendingSpec.value = spec.value
  pendingQty.value = qty.value
  choice.value = true
}
function applyChoice() {
  spec.value = pendingSpec.value
  qty.value = pendingQty.value
  if (props.view === 'product') gallery.value = Math.max(0, product.value?.variants.findIndex(item => item.id === spec.value) ?? 0)
  if (props.demo) persistDraft()
  choice.value = false
}
const quantityOptions = computed(() => Array.from({ length: product.value?.stock || 0 }, (_, i) => ({
  label: (i + 1) + ' 件', value: String(i + 1),
})))
function loadSelection() {
  const item = product.value
  if (!item) return
  const asked = storedDraft.value?.spec || decodeRouteValue(props.query.spec)
  spec.value = (item.variants.find(option => option.id === asked || option.label === asked) || item.variants[0])?.id || ''
  qty.value = Math.min(Math.max(1, Number(storedDraft.value?.quantity) || 1), Math.max(1, item.stock))
  if (!gallery.value) gallery.value = Math.max(0, item.variants.findIndex(option => option.id === spec.value))
}
function persistDraft() {
  const state = demoState.state.value
  if (!product.value || !variant.value) return false
  const next: DemoDraft = {
    productId: product.value.id, spec: spec.value, quantity: String(qty.value),
    addressId: props.view === 'product' ? storedDraft.value?.addressId || '' : addressId.value,
  }
  const saved = demoState.write({ ...state, drafts: { ...state.drafts, [draftId]: next } })
  if (!saved) error.value = '结算草稿暂未保存，请重试。'
  return saved
}
function openCheckout() {
  if (!product.value || !props.demo || !persistDraft()) return
  void go(destination('commerce', 'demo-checkout', { ...fromCatalog.value, id: product.value.id, draft: draftId }))
}

const book = ref<AddressBook>({ items: [], samples: [] })
const addresses = computed(() => book.value.items)
const editingAddress = computed(() => addresses.value.find(item => item.id === props.query.id))
const sampleOptions = computed(() => book.value.samples.filter(sample =>
  sample.value === editingAddress.value?.sample || !addresses.value.some(item => item.sample === sample.value),
))
const labelFor = (sample?: string) => book.value.samples.find(item => item.value === sample)?.label
const sample = ref('')
const setDefault = ref(false)
const originalAddress = ref({ sample: '', isDefault: false })
const addressDirty = computed(() => sample.value !== originalAddress.value.sample || setDefault.value !== originalAddress.value.isDefault)
const newAddressId = requestId()
const leavingAddress = ref(false)
const confirmingAddressExit = ref(false)
watch(addressDirty, dirty => { if (!dirty) confirmingAddressExit.value = false })
// #ifdef MP-WEIXIN
const editLayer = ref<InstanceType<typeof ModalLayer>>()
// #endif
const addressLabel = computed(() => labelFor(addresses.value.find(item => item.id === addressId.value)?.sample))

function syncAddress() {
  if (props.view === 'demo-checkout') {
    const preferred = storedDraft.value?.addressId
    addressId.value = (preferred && addresses.value.some(item => item.id === preferred) ? preferred : '')
      || addresses.value.find(item => item.isDefault)?.id || addresses.value[0]?.id || ''
  }
  if (props.view === 'demo-address' && !addressDirty.value) {
    const selected = editingAddress.value
    sample.value = selected?.sample || sampleOptions.value[0]?.value || ''
    setDefault.value = selected?.isDefault || false
    originalAddress.value = { sample: sample.value, isDefault: setDefault.value }
  }
}
function returnToCheckout() {
  const { checkout: draft, item: id } = checkout.value
  if (id && draft) void shopBack(destination('commerce', 'demo-checkout', { ...fromCatalog.value, id, draft }))
}
function selectAddress(id: string) {
  const key = checkout.value.checkout
  const state = demoState.state.value
  const draft = key ? state.drafts?.[key] : undefined
  if (!key || !draft || draft.productId !== checkout.value.item) return false
  return demoState.write({ ...state, drafts: { ...state.drafts, [key]: { ...draft, addressId: id } } })
}
async function leaveAddress(navigate: () => unknown) {
  // #ifdef MP-WEIXIN
  await editLayer.value?.releaseNativeScroll()
  // #endif
  leavingAddress.value = true
  await nextTick()
  // #ifdef H5
  await releaseModalHistory()
  // #endif
  void navigate()
}
function returnToAddresses() {
  confirmingAddressExit.value = false
  void leaveAddress(() => shopBack(destination('commerce', 'demo-addresses', checkout.value)))
}
function requestBack() {
  if (busy.value || leavingAddress.value) return
  if (!addressDirty.value) returnToAddresses()
  else confirmingAddressExit.value = !confirmingAddressExit.value
}
defineExpose({ requestBack })
// #ifdef H5
watch(() => props.view === 'demo-address' && props.active && addressDirty.value && !leavingAddress.value, (dirty, _before, onCleanup) => {
  if (!dirty) return
  const release = trackModalHistory(() => { requestBack(); return false })
  onCleanup(() => { void release() })
})
// #endif

const busy = ref(false)
const loading = ref(true)
const error = ref('')
function handleError(cause: unknown) {
  if (cause instanceof ApiError && ['commerce_demo_unavailable', 'commerce_catalog_closed'].includes(cause.code)) emit('access-changed')
  else error.value = apiMessage(cause)
}
async function mutate(action: () => Promise<void>) {
  if (busy.value || loading.value || !props.active) return
  busy.value = true
  error.value = ''
  try { await action() }
  catch (cause) { handleError(cause) }
  finally { busy.value = false }
}
function saveAddress() {
  if (!sampleOptions.value.some(option => option.value === sample.value)) return
  void mutate(async () => {
    const id = editingAddress.value?.id || newAddressId
    book.value = await saveDemoAddress(id, sample.value, setDefault.value)
    if (checkout.value.checkout && selectAddress(id)) await leaveAddress(returnToCheckout)
    else await leaveAddress(() => shopBack(destination('commerce', 'demo-addresses', checkout.value)))
  })
}
function chooseAddress(entry: DemoAddress) {
  if (selectAddress(entry.id)) returnToCheckout()
  else error.value = '结算草稿已失效，请返回样品后重新选择。'
}
function makeDefault(entry: DemoAddress) {
  void mutate(async () => { book.value = await saveDemoAddress(entry.id, entry.sample, true) })
}
function removeAddress(entry: DemoAddress) {
  confirmAction('删除模拟地址', '已创建的模拟订单仍可回看原地址。', () => {
    void mutate(async () => { book.value = await removeDemoAddress(entry.id) })
  })
}

const stateFilter = ref<OrderFilter>(readOrderFilter(props.query.state))
const pageSize = 20
const rows = ref<DemoOrder[]>([])
const moreOrders = ref(false)
const listLoading = ref(false)
let orderRequest = 0
let nextOffset = 0
const order = ref<DemoOrder>()
const placed = ref<DemoOrder>()
const localHistory = computed(legacyOrders)
const shownOrders = computed(() => {
  const remote = rows.value
  if (stateFilter.value === 'activity') return remote
  const match = (entry: DemoOrder) => stateFilter.value === 'all' ||
    ((stateFilter.value === 'active') === ['pending', 'confirmed'].includes(entry.status))
  return [...remote, ...localHistory.value.filter(entry => match(entry) && !remote.some(row => row.id === entry.id))]
})
const orderListQuery = computed(() => ({ state: stateFilter.value, from: props.query.from === 'account' ? 'account' : undefined }))
const orderListTarget = computed(() => destination('commerce', 'demo-orders', orderListQuery.value))
async function loadOrders(append = false) {
  if (append && (listLoading.value || !moreOrders.value)) return
  const request = ++orderRequest
  listLoading.value = true
  try {
    const offset = append ? nextOffset : 0
    const received = await fetchDemoOrders(stateFilter.value, offset)
    if (request !== orderRequest) return
    const page = received.slice(0, pageSize)
    rows.value = append ? [...rows.value, ...page.filter(item => !rows.value.some(row => row.id === item.id))] : page
    nextOffset = offset + page.length
    moreOrders.value = received.length > pageSize
  } catch (cause) { if (request === orderRequest) handleError(cause) }
  finally { if (request === orderRequest) listLoading.value = false }
}
function setOrderFilter(value: OrderFilter) {
  if (stateFilter.value === value) return
  stateFilter.value = value
  rows.value = []
  moreOrders.value = false
  error.value = ''
  void loadOrders()
}
async function getOrder(id: string | undefined) {
  const valid = demoDraftId(id)
  if (valid) {
    try { return await fetchDemoOrder(valid) }
    catch (cause) { if (!(cause instanceof ApiError) || cause.status !== 404) throw cause }
  }
  return localHistory.value.find(item => item.id === id)
}
function openOrder(id: string, replace = false) {
  void go(destination('commerce', 'demo-order', { ...orderListQuery.value, id }), replace ? 'replace' : 'push')
}
function placeOrder() {
  void mutate(async () => {
    if (!product.value || !variant.value || !addressId.value || !persistDraft()) return
    try {
      placed.value = await submitDemoOrder(draftId, product.value.id, variant.value.id, qty.value, addressId.value)
    } catch (cause) {
      if (!(cause instanceof ApiError) || cause.code !== 'commerce_order_conflict') throw cause
      placed.value = await fetchDemoOrder(draftId)
    }
    const state = demoState.state.value
    const drafts = { ...state.drafts }
    delete drafts[draftId]
    demoState.write({ ...state, drafts })
    openOrder(placed.value.id, true)
  })
}
function changeOrder(next: DemoStatus) {
  const update = () => void mutate(async () => {
    if (!order.value || order.value.source !== 'demo') return
    const id = order.value.id
    try { order.value = await updateDemoOrder(id, next) }
    catch (cause) {
      if (cause instanceof ApiError && cause.code === 'commerce_order_status_conflict') order.value = await fetchDemoOrder(id)
      throw cause
    }
  })
  if (next === 'cancelled') confirmAction('取消此模拟订单？', '取消后将结束这条演示记录。', update)
  else update()
}

let loadSequence = 0
async function load() {
  const sequence = ++loadSequence
  loading.value = true
  error.value = ''
  try {
    if (['shop', 'demo', 'product', 'demo-checkout'].includes(props.view)) {
      // Keep the rendered catalogue in place while returning to a cached page.
      if (!catalog.value) {
        const result = await fetchCatalog(demoCatalog.value)
        if (sequence !== loadSequence) return
        catalog.value = result
      }
      if (!catalog.value.categories.some(item => item.id === category.value)) category.value = 'all'
      if (!spec.value || props.view === 'demo-checkout' || storedDraft.value) loadSelection()
    }
    if (['demo-addresses', 'demo-address', 'demo-checkout'].includes(props.view)) {
      const result = await fetchDemoAddresses()
      if (sequence !== loadSequence) return
      book.value = result
      syncAddress()
    }
    if (props.view === 'demo-orders') {
      if (rows.value.length > pageSize) {
        const ownerRows = await Promise.all(Array.from({ length: Math.ceil(rows.value.length / pageSize) }, (_, i) =>
          fetchDemoOrders(stateFilter.value, i * pageSize)))
        if (sequence === loadSequence) {
          rows.value = ownerRows.flatMap(page => page.slice(0, pageSize))
          nextOffset = rows.value.length
          moreOrders.value = (ownerRows.at(-1)?.length || 0) > pageSize
        }
      } else await loadOrders()
    }
    if (props.view === 'demo-order' || (props.view === 'demo-checkout' && product.value)) {
      const checkoutView = props.view === 'demo-checkout'
      const result = await getOrder(checkoutView ? demoDraftId(props.query.draft) : props.query.id)
      if (sequence !== loadSequence) return
      if (checkoutView) placed.value = result
      else order.value = result
    }
    if (props.view === 'demo-checkout' && product.value) {
      if (!placed.value) persistDraft()
      if (!demoDraftId(props.query.draft)) void go(destination('commerce', 'demo-checkout', {
        ...fromCatalog.value, id: product.value.id, draft: draftId,
      }), 'replace')
    }
    await restoreRail()
  } catch (cause) { if (sequence === loadSequence) handleError(cause) }
  finally { if (sequence === loadSequence) loading.value = false }
}
watch(() => props.active, (active, _, clean) => {
  if (active) void load()
  clean(() => { loadSequence++ })
}, { immediate: true })

const payment = computed(() => destination('commerce', 'payment', {
  ...fromCatalog.value, returnShop: props.view, returnItem: props.query.id, returnSpec: spec.value || undefined,
  returnDraft: props.view === 'demo-checkout' ? draftId : undefined, ...orderListQuery.value,
}))
</script>

<template>
  <view class="stack shop-workspace">
    <view v-if="view.startsWith('demo')" class="notice simulation-note">
      <text class="panel-head block">内部模拟</text>
      <text class="small muted">使用预置虚构地址。样例金额仅供演练，订单随账号保存。</text>
    </view>
    <view v-if="error" class="notice shop-error" role="alert">
      <text>{{ error }}</text><button v-if="!busy" class="btn" @tap="load">重新读取</button>
    </view>
    <text v-if="loading && !catalog && !order && !addresses.length && !rows.length" class="muted" role="status">正在读取…</text>

    <template v-if="view === 'shop' || view === 'demo'">
      <view class="catalog-intro">
        <text class="muted">{{ view === 'shop' ? '浏览样品，收藏喜欢的规格。' : '选择一件样品，演练结算与订单。' }}</text>
        <view v-if="view === 'demo'" class="actions">
          <NavLink class="btn" :to="destination('commerce', 'demo-addresses')">模拟收货地址</NavLink>
          <NavLink class="btn" :to="destination('commerce', 'demo-orders')">模拟订单</NavLink>
        </view>
        <button v-else class="btn" :aria-pressed="favoritesOnly" @tap="favoritesOnly = !favoritesOnly">
          {{ favoritesOnly ? '显示全部' : '只看收藏' }}
        </button>
      </view>
      <scroll-view v-if="catalog" class="catalog-rail" scroll-x :scroll-left="railTop" :show-scrollbar="false" aria-label="样品分类" @scroll="railScrolled">
        <view class="category-strip">
          <button v-for="group in catalog.categories" :key="group.id" class="chip" :class="{ selected: group.id === category }"
            :aria-pressed="group.id === category" @tap="category = group.id">{{ group.label }}</button>
        </view>
      </scroll-view>
      <view v-if="displayedProducts.length" class="catalog-grid">
        <NavLink v-for="item in displayedProducts" :key="item.id" class="shop-card" :to="destination('commerce', 'product', {
          entry: view === 'demo' ? 'demo' : undefined, id: item.id, spec: firstVariant(item)?.id, category,
          filter: favoritesOnly ? 'saved' : undefined,
        })">
          <view class="shop-image">
            <ArtworkThumbnail v-if="firstVariant(item)" fill :src="artwork(firstVariant(item)!.artwork)" :label="item.title" />
          </view>
          <view class="shop-card-body stack">
            <text class="panel-head">{{ item.title }}</text>
            <text class="muted small">{{ firstVariant(item)?.label }} · {{ item.variants.length }} 种规格</text>
            <text class="gold small">{{ item.stock ? (view === 'demo' ? '可模拟' : '样品') : '暂缺样品' }}</text>
          </view>
        </NavLink>
      </view>
      <view v-else-if="catalog" class="panel stack">
        <text class="panel-head">{{ favoritesOnly ? '此分类暂无收藏' : '此分类暂无样品' }}</text>
        <button class="btn" @tap="category = 'all'; favoritesOnly = false">浏览全部样品</button>
      </view>
    </template>

    <template v-else-if="view === 'product'">
      <view v-if="product && variant" class="product-layout">
        <view class="product-gallery stack">
          <swiper class="shop-carousel" :current="gallery" :circular="product.variants.length > 1" @change="galleryChanged">
            <swiper-item v-for="image in product.variants" :key="image.id">
              <ArtworkThumbnail fill eager fit="contain" :src="artwork(image.artwork)" :label="product.title + ' · ' + image.label" />
            </swiper-item>
          </swiper>
          <view class="gallery-controls">
            <button class="btn" aria-label="上一张商品图" @tap="turnGallery(-1)">上一张</button>
            <text aria-live="polite">{{ gallery + 1 }} / {{ product.variants.length }} · {{ product.variants[gallery]?.label }}</text>
            <button class="btn" aria-label="下一张商品图" @tap="turnGallery(1)">下一张</button>
          </view>
        </view>
        <view class="panel stack product-summary">
          <text class="panel-head">{{ product.title }}</text>
          <text>{{ product.description }}</text>
          <text class="gold">{{ variant.label }}</text>
          <text class="muted">{{ variant.description }}</text>
          <text v-if="demo && product.stock">样例单价 ¥{{ variant.unitAmount }} · {{ qty }} 件</text>
          <text v-if="!product.stock" class="notice">此样品当前不可选。</text>
        </view>
        <view class="product-details stack">
          <text class="panel-head">图文详情</text>
          <view v-for="image in product.variants" :key="image.id" class="panel stack detail-figure">
            <view class="detail-image"><ArtworkThumbnail fill eager fit="contain" :src="artwork(image.artwork)" :label="image.label" /></view>
            <text class="gold">{{ image.label }}</text><text>{{ image.description }}</text>
          </view>
        </view>
        <ActionDock label="商品操作">
          <button class="btn" @tap="openChoice">查看规格</button>
          <button class="btn" :aria-pressed="isFavorite" @tap="changeFavorite">{{ isFavorite ? '取消收藏' : '收藏规格' }}</button>
          <button v-if="demo" class="btn primary" :disabled="!product.stock" @tap="openCheckout">模拟结算</button>
        </ActionDock>
      </view>
      <view v-else-if="catalog" class="panel stack task-notice">
        <text class="panel-head">找不到此商品</text>
        <button class="btn" @tap="shopBack(listTarget)">返回样品列表</button>
      </view>
    </template>

    <template v-else-if="view === 'demo-checkout'">
      <view v-if="product && variant" class="stack checkout-layout">
        <view v-if="placed" class="panel stack">
          <text class="panel-head">此草稿已创建模拟订单</text>
          <text>{{ placed.spec }} · {{ placed.quantity }} 件 · 样例合计 ¥{{ placed.amount }}</text>
          <button class="btn primary" @tap="openOrder(placed.id, true)">查看已创建的模拟订单</button>
        </view>
        <template v-else>
          <view class="panel stack checkout-address">
            <text class="panel-head">模拟收货地址</text>
            <text>{{ addressLabel || '请选择预置虚构地址' }}</text>
            <NavLink class="btn" :to="destination('commerce', 'demo-addresses', { ...fromCatalog, checkout: draftId, item: product.id })">选择或管理模拟地址</NavLink>
          </view>
          <view class="panel stack">
            <view class="order-row"><ArtworkThumbnail :src="artwork(variant.artwork)" /><text class="panel-head">{{ product.title }}</text></view>
            <text class="gold">{{ variant.label }} · {{ qty }} 件</text>
            <text class="muted">样例单价 ¥{{ variant.unitAmount }}</text>
            <button class="btn" :disabled="busy" @tap="openChoice">修改规格与数量</button>
          </view>
          <ActionDock label="模拟结算操作">
            <text class="gold checkout-total">样例合计 ¥{{ total }}</text>
            <button class="btn primary" :disabled="busy || loading || !addressId || !product.stock" @tap="placeOrder">
              {{ busy ? '正在保存模拟订单…' : '创建模拟订单' }}
            </button>
          </ActionDock>
        </template>
      </view>
      <view v-else-if="catalog" class="panel stack">
        <text class="panel-head">没有待结算样品</text>
        <NavLink class="btn" :to="destination('commerce', 'demo')">选择样品</NavLink>
      </view>
    </template>

    <template v-else-if="view === 'demo-addresses'">
      <view v-if="!loading || addresses.length" class="panel stack">
        <view v-for="entry in addresses" :key="entry.id" class="sample-row">
          <button v-if="checkout.checkout" class="sample-select" :disabled="busy" @tap="chooseAddress(entry)">
            <text>{{ labelFor(entry.sample) }}</text>
            <text v-if="entry.isDefault" class="gold small">默认模拟地址</text>
            <text class="gold small">使用此地址</text>
          </button>
          <view v-else class="stack"><text>{{ labelFor(entry.sample) }}</text><text v-if="entry.isDefault" class="gold">默认模拟地址</text></view>
          <view class="actions">
            <button v-if="!entry.isDefault" class="btn" :disabled="busy" @tap="makeDefault(entry)">设为默认</button>
            <NavLink class="btn" :to="destination('commerce', 'demo-address', { ...checkout, id: entry.id })">编辑</NavLink>
            <button class="btn" :disabled="busy" @tap="removeAddress(entry)">删除</button>
          </view>
        </view>
        <text v-if="!addresses.length" class="muted">还没有模拟地址。可从虚构地址中选择一条。</text>
        <ActionDock label="模拟地址操作">
          <NavLink v-if="addresses.length < book.samples.length" class="btn primary" :to="destination('commerce', 'demo-address', checkout)">添加模拟地址</NavLink>
          <button v-if="checkout.checkout" class="btn" @tap="returnToCheckout">返回原结算草稿</button>
        </ActionDock>
      </view>
    </template>

    <template v-else-if="view === 'demo-address' && !loading">
      <view v-if="(!query.id || editingAddress) && sampleOptions.length" class="panel stack">
        <SelectField v-model="sample" label="预置虚构地址" :options="sampleOptions" />
        <view class="row"><text>设为默认地址</text><AppSwitch :checked="setDefault" label="设为默认地址" @change="setDefault = $event" /></view>
        <ActionDock label="编辑模拟地址操作">
          <template v-if="confirmingAddressExit">
            <text class="dock-message" role="status">放弃地址修改？退出后会保留上次保存的样例地址。</text>
            <button class="btn primary" @tap="confirmingAddressExit = false">继续编辑</button>
            <button class="btn" @tap="returnToAddresses">放弃修改</button>
          </template>
          <template v-else>
            <button class="btn" :disabled="busy" @tap="requestBack">退出编辑</button>
            <button class="btn primary" :disabled="busy || !sample" @tap="saveAddress">保存模拟地址</button>
          </template>
        </ActionDock>
      </view>
      <view v-else class="panel stack">
        <text class="panel-head">{{ query.id ? '此模拟地址已移除' : '当前没有可添加的样例地址' }}</text>
        <button class="btn" @tap="requestBack">返回模拟地址列表</button>
      </view>
    </template>

    <template v-else-if="view === 'demo-orders'">
      <view class="actions order-filters" aria-label="筛选模拟订单">
        <button v-for="item in orderFilters" :key="item.id" class="chip" :class="{ selected: stateFilter === item.id }"
          :aria-pressed="stateFilter === item.id" @tap="setOrderFilter(item.id)">{{ item.label }}</button>
      </view>
      <button v-for="entry in shownOrders" :key="entry.id" class="panel order-row order-list-item" @tap="openOrder(entry.id)">
        <ArtworkThumbnail :src="orderArtwork(entry)" />
        <view class="order-names">
          <text class="panel-head block">{{ entry.product }}</text>
          <text class="muted small block">{{ entry.spec }} · {{ entry.quantity }} 件</text>
          <text class="muted small">{{ entry.source === 'legacy' ? '设备旧记录' : '模拟单' }} · {{ entry.id.slice(-8) }}</text>
        </view>
        <view class="order-total"><text class="gold block">{{ orderStatus[entry.status] }}</text><text class="small muted">¥{{ entry.amount }}</text></view>
      </button>
      <button v-if="moreOrders" class="btn" :disabled="listLoading" @tap="loadOrders(true)">加载更多</button>
      <view v-if="!loading && !listLoading && !shownOrders.length" class="panel stack">
        <text class="panel-head">{{ stateFilter === 'activity' ? '当前没有活动订单' : '此筛选下没有模拟订单' }}</text>
        <NavLink class="btn" :to="destination('commerce', 'demo')">返回样品列表</NavLink>
      </view>
    </template>

    <template v-else-if="view === 'demo-order'">
      <view v-if="order" class="panel stack">
        <view class="order-row"><ArtworkThumbnail :src="orderArtwork(order)" /><text class="panel-head order-names">{{ order.product }}</text><text class="gold order-total">{{ orderStatus[order.status] }}</text></view>
        <view class="row"><text>模拟单号</text><text class="order-number" selectable>{{ order.id }}</text><CopyButton :value="order.id" label="复制单号" /></view>
        <view class="row"><text>规格</text><text>{{ order.spec }} · {{ order.quantity }} 件</text></view>
        <view class="row"><text>模拟收货地址</text><text>{{ order.addressSnapshot || '旧版样例地址已隐藏' }}</text></view>
        <view class="row"><text>样例单价</text><text>¥{{ order.unitAmount }}</text></view>
        <view class="row"><text>样例合计</text><text class="gold">¥{{ order.amount }}</text></view>
        <view class="stack order-history" aria-label="订单时间线">
          <view class="row"><text>创建模拟订单</text><text class="muted">{{ beijingStamp(order.createdAt, true) }}</text></view>
          <view v-for="change in order.changes" :key="change.status" class="row">
            <text>{{ orderStatus[change.status] }}</text><text class="muted">{{ beijingStamp(change.at, true) }}</text>
          </view>
        </view>
        <text v-if="order.source === 'legacy'" class="muted">设备旧记录，可回看详情。</text>
        <ActionDock label="模拟订单操作">
          <button class="btn" @tap="shopBack(orderListTarget)">返回订单列表</button>
          <template v-if="order.source === 'demo'">
            <button v-if="order.status === 'pending'" class="btn" :disabled="busy" @tap="changeOrder('cancelled')">取消模拟订单</button>
            <button v-if="order.status === 'pending'" class="btn primary" :disabled="busy" @tap="changeOrder('confirmed')">模拟确认</button>
            <button v-if="order.status === 'confirmed'" class="btn primary" :disabled="busy" @tap="changeOrder('after_sales')">模拟售后</button>
          </template>
        </ActionDock>
      </view>
      <view v-else-if="!loading && !error" class="panel stack">
        <text class="panel-head">找不到此模拟订单</text>
        <button class="btn" @tap="shopBack(orderListTarget)">返回模拟订单列表</button>
      </view>
    </template>

    <DetailDialog v-if="choice && product" title="样品规格" :category="product.title" @close="choice = false">
      <view class="stack">
        <button v-for="option in product.variants" :key="option.id" class="variant-row" :class="{ selected: pendingSpec === option.id }"
          :aria-pressed="pendingSpec === option.id" @tap="pendingSpec = option.id">
          <view class="variant-image"><ArtworkThumbnail fill :src="artwork(option.artwork)" :label="option.label" /></view>
          <text class="block gold">{{ option.label }}</text>
          <text class="block">{{ option.description }}</text>
          <text v-if="demo" class="muted small block">样例单价 ¥{{ option.unitAmount }}</text>
        </button>
        <SelectField v-if="demo && product.stock" :model-value="String(pendingQty)" label="模拟数量"
          :options="quantityOptions" @update:model-value="pendingQty = Number($event)" />
        <text class="muted small spec-end">{{ product.stock ? '规格已读完' : '此样品当前不可选' }}</text>
      </view>
      <template #footer><button class="btn primary choice-apply" @tap="applyChoice">应用所选规格</button></template>
    </DetailDialog>
    <!-- #ifdef MP-WEIXIN -->
    <ModalLayer v-if="view === 'demo-address' && active && addressDirty && !leavingAddress" ref="editLayer"
      label="地址编辑返回确认" pass-through @close="requestBack" />
    <!-- #endif -->
    <NavLink v-if="['shop','product','demo','demo-checkout','demo-orders'].includes(view)" class="link shop-payment" :to="payment">支付说明</NavLink>
  </view>
</template>

<style scoped>
.shop-workspace { gap:16px; }
.catalog-intro,.gallery-controls,.sample-row,.shop-error {
  display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:10px;
}
.catalog-rail { width:100%; max-width:100%; white-space:nowrap; }
.category-strip { display:inline-flex; min-width:100%; gap:8px; padding:2px 0 8px; box-sizing:border-box; }
.category-strip .chip { flex:none; min-width:86px; min-height: var(--control-height); }
.catalog-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:16px; }
.shop-card {
  display:flex; flex-direction:column; border:1px solid var(--line); border-radius:16px; overflow:hidden;
  color:var(--text); background:var(--reading-fill);
}
.shop-image { width:100%; aspect-ratio:3 / 2; background:#241320; }
.shop-card-body { padding:12px; gap:4px; }
.shop-card-body .panel-head { line-height:1.3; }
.product-layout { display:grid; grid-template-columns:minmax(0,3fr) minmax(0,2fr); gap:16px; align-items:start; }
.product-layout :deep(.action-dock),.product-details { grid-column:1/-1; }
.shop-carousel { width:100%; aspect-ratio:3 / 2; height:auto; overflow:hidden; border:1px solid var(--line); border-radius:16px; background:#221427; }
.gallery-controls { flex-wrap:nowrap; color:var(--muted); text-align:center; font-size:var(--reader-label); }
.gallery-controls .btn { margin:0; flex:none; }
.detail-figure { overflow:hidden; }
.detail-image { width:100%; aspect-ratio:3 / 2; max-height:540px; background:#221427; border-radius:12px; overflow:hidden; }
.variant-row {
  display:block; width:100%; padding:10px; text-align:left; color:inherit;
  background:var(--control-surface); border:1px solid var(--line); border-radius:12px; line-height:1.45;
}
.variant-row.selected { border-color:var(--gilt-edge-active); box-shadow:var(--gilt-inset); }
.variant-row::after,.sample-select::after,.order-list-item::after { border:none; }
.variant-image { width:100%; aspect-ratio:3 / 2; max-height:230px; border-radius:8px; overflow:hidden; margin-bottom:8px; }
.choice-apply { width:100%; margin:0; }
.sample-row + .sample-row { border-top:1px solid var(--line); padding-top:10px; }
.sample-select { width:100%; text-align:left; display:grid; gap:5px; color:inherit; font-size:inherit; padding:10px; background:var(--control-surface); }
.checkout-total,.order-total { font-variant-numeric:tabular-nums; }
.order-list-item { width:100%; margin:0; color:inherit; text-align:left; }
.order-row { display:flex; align-items:center; gap:10px; line-height:1.4; }
.order-names { flex:1; min-width:0; overflow-wrap:anywhere; }
.order-total { flex:none; text-align:right; }
.order-number { min-width:0; overflow-wrap:anywhere; }
.order-history { gap:6px; }
.order-filters .chip { min-height: var(--control-height); }
.shop-payment { justify-self:start; }
@media (max-width:760px) {
  .catalog-grid { grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px; }
  .product-layout { grid-template-columns:minmax(0,1fr); }
  .gallery-controls .btn { min-height: var(--control-height); padding-inline:9px; }
  .order-row { display:grid; grid-template-columns:auto minmax(0,1fr); gap:6px 10px; }
  .order-total { grid-column:2; text-align:left; }
}
</style>
