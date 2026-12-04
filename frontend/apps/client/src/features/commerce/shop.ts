import { ref, shallowRef } from 'vue'
import { accountStore, api, identity, live } from '../../shared/api'
import { decodeRouteValue, destination, go, type Destination, type Query } from '../../shared/navigation'
import { orders, productFavorites, type Catalog, type LegacyStatus, type Product } from './state'

export interface ShopAccess {
  catalog: boolean
  benefits: boolean
  demo_account_id: string | null
}

export const defaultShopAccess: ShopAccess = { catalog: false, benefits: !live, demo_account_id: null }

export function fetchShopAccess() {
  return live ? api<ShopAccess>('/commerce/availability') : Promise.resolve(defaultShopAccess)
}

export function demoAllowed(access: ShopAccess) {
  return Boolean(access.demo_account_id && identity.value?.id === access.demo_account_id && !identity.value?.is_guest)
}

export function useShopAccess() {
  const access = shallowRef(defaultShopAccess)
  const pending = ref(true)
  const failed = ref(false)
  let sequence = 0

  async function refresh() {
    const current = ++sequence
    const owner = identity.value?.id
    pending.value = true
    failed.value = false
    try {
      const result = await fetchShopAccess()
      if (current === sequence && owner === identity.value?.id) access.value = result
    } catch {
      if (current === sequence && owner === identity.value?.id) {
        access.value = defaultShopAccess
        failed.value = true
      }
    } finally {
      if (current === sequence) pending.value = false
    }
  }

  return { access, pending, failed, refresh }
}

export const demoViews = ['demo', 'demo-addresses', 'demo-address', 'demo-checkout', 'demo-orders', 'demo-order'] as const
export const catalogViews = ['shop', 'product'] as const

const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i
export function demoDraftId(value?: string) {
  return value && uuid.test(value) ? value : undefined
}

const productKey = /^[a-z][a-z0-9-]{0,31}$/
export type OrderFilter = 'all' | 'active' | 'ended' | 'activity'
export const orderFilters = [
  { id: 'all', label: '全部' }, { id: 'active', label: '待处理' },
  { id: 'ended', label: '已结束' }, { id: 'activity', label: '活动订单' },
] as const
export function readOrderFilter(value?: string): OrderFilter {
  return orderFilters.find(item => item.id === value)?.id || 'all'
}

export function checkoutContext(query: Query): Query {
  const draft = demoDraftId(query.checkout)
  if (draft && productKey.test(query.item || '')) return { checkout: draft, item: query.item, ...catalogContext(query) }
  return {}
}

export function catalogContext(query: Query): Query {
  return {
    entry: query.entry === 'demo' ? 'demo' : undefined,
    category: productKey.test(query.category || '') ? query.category : undefined,
    filter: query.filter === 'saved' ? 'saved' : undefined,
  }
}

export function shopBack(target: Destination) {
  const pages = getCurrentPages()
  for (let delta = 1; delta < pages.length; delta++) {
    const page = pages.at(-1 - delta) as (typeof pages)[number] & { options?: Query; $page?: { options?: Query } }
    const options = page.options || page.$page?.options
    if (page.route === 'pages/account/index' && target.section === 'account') return uni.navigateBack({ delta })
    if (page.route !== 'pages/commerce/index') break
    if (target.section === 'commerce' && options && options.view === target.view
      && (!target.query?.id || options.id === target.query.id)
      && (target.view !== 'demo-checkout' || !target.query?.draft || options.draft === target.query.draft)) return uni.navigateBack({ delta })
  }
  return go(target, 'replace')
}

export function paymentReturn(query: Query) {
  const view = query.returnShop
  if (view === 'index' || ['member', 'wallet', 'referral'].some(item => item === view)) return destination('commerce', view)
  if (view === 'shop' || view === 'product' || view === 'demo') {
    return destination('commerce', view, { ...catalogContext(query), id: query.returnItem, spec: decodeRouteValue(query.returnSpec) })
  }
  if (view === 'demo-checkout' && demoDraftId(query.returnDraft) && productKey.test(query.returnItem || '')) {
    return destination('commerce', view, { ...catalogContext(query), id: query.returnItem, draft: query.returnDraft })
  }
  if (view === 'demo-orders') return destination('commerce', view, { state: readOrderFilter(query.state), from: query.from === 'account' ? 'account' : undefined })
}

export interface DemoAddress {
  id: string
  sample: string
  isDefault: boolean
}

export type DemoStatus = 'pending' | 'confirmed' | 'cancelled' | 'after_sales'
export const orderStatus = {
  pending: '模拟待确认', confirmed: '模拟已确认', cancelled: '已取消', after_sales: '模拟售后',
} as const
const legacyStatus: Record<LegacyStatus, DemoStatus> = {
  模拟待确认: 'pending', 模拟已确认: 'confirmed', 已取消: 'cancelled', 模拟售后: 'after_sales',
}

export interface DemoOrder {
  id: string
  productId: string
  variantId?: string
  product: string
  spec: string
  quantity: number
  unitAmount: number
  amount: number
  address: string | null
  addressSnapshot?: string
  artwork?: string
  createdAt: string
  status: DemoStatus
  source: 'demo' | 'legacy'
  changes?: { status: DemoStatus; at: string }[]
}

export interface DemoDraft {
  productId: string
  spec: string
  quantity: string
  addressId: string
}

// Existing device-local drafts and order history remain available after the upgrade.
type DeviceOrder = Omit<DemoOrder, 'status' | 'changes' | 'source'> & {
  status: LegacyStatus
  changes?: { status: LegacyStatus; at: string }[]
}
export const demoState = accountStore<{ orders: DeviceOrder[]; drafts?: Record<string, DemoDraft> }>('shop-simulation-v1', { orders: [] })

export function legacyOrders(): DemoOrder[] {
  const recent = demoState.state.value.orders.filter(item => Object.prototype.hasOwnProperty.call(legacyStatus, item.status)).map(item => ({
    ...item, status: legacyStatus[item.status], source: 'legacy' as const,
    changes: item.changes?.filter(change => Object.prototype.hasOwnProperty.call(legacyStatus, change.status))
      .map(change => ({ ...change, status: legacyStatus[change.status] })),
  }))
  const seen = new Set(recent.map(item => item.id))
  const historic = orders.state.value.flatMap(item => {
    if (seen.has(item.id) || !Number.isInteger(item.qty) || item.qty < 1 || !Number.isFinite(item.amount)
      || item.amount < 0 || !Object.prototype.hasOwnProperty.call(legacyStatus, item.status)) return []
    return [{
      id: item.id, productId: '', product: item.product, spec: item.spec, quantity: item.qty,
      unitAmount: item.amount / item.qty, amount: item.amount, address: null, createdAt: item.createdAt,
      status: legacyStatus[item.status], source: 'legacy' as const,
    }]
  })
  return [...recent, ...historic].sort((a, b) => b.createdAt.localeCompare(a.createdAt) || b.id.localeCompare(a.id))
}

export function fetchCatalog(demo: boolean) {
  return api<Catalog>('/commerce/catalog' + (demo ? '?mode=demo' : ''))
}

export interface AddressBook {
  items: DemoAddress[]
  samples: { value: string; label: string }[]
}
const addressPath = '/commerce/demo/addresses'
const orderPath = '/commerce/demo/orders'
export const fetchDemoAddresses = () => api<AddressBook>(addressPath)
export const saveDemoAddress = (id: string, sample: string, isDefault: boolean) =>
  api<AddressBook>(addressPath + '/' + id, { method: 'PUT', body: { sample, is_default: isDefault } })
export const removeDemoAddress = (id: string) => api<AddressBook>(addressPath + '/' + id, { method: 'DELETE' })
export const fetchDemoOrders = (filter: OrderFilter, offset: number) =>
  api<DemoOrder[]>(orderPath + '?filter=' + filter + '&offset=' + offset)
export const fetchDemoOrder = (id: string) => api<DemoOrder>(orderPath + '/' + id)
export const submitDemoOrder = (id: string, product: string, variant: string, quantity: number, address: string) =>
  api<DemoOrder>(orderPath + '/' + id, {
    method: 'PUT', body: { product_id: product, variant_id: variant, quantity, address_id: address },
  })
export const updateDemoOrder = (id: string, status: DemoStatus) =>
  api<DemoOrder>(orderPath + '/' + id + '/status', { method: 'PUT', body: { status } })

function favoriteKey(product: string, spec: string) {
  return product + ':' + spec
}

export function savedSpecs(product: Product) {
  const favorites = productFavorites.state.value
  const first = product.variants[0]?.label
  return product.variants.map(option => option.label).filter(spec =>
    favorites.includes(favoriteKey(product.id, spec)) || (spec === first && favorites.includes(product.id)),
  )
}

export function toggleSpec(product: Product, spec: string) {
  if (!product.variants.some(option => option.label === spec)) return false
  const key = favoriteKey(product.id, spec)
  const existing = productFavorites.state.value
  const first = product.variants[0]?.label
  const current = existing.map(entry => entry === product.id && first ? favoriteKey(product.id, first) : entry)
  const next = savedSpecs(product).includes(spec) ? current.filter(entry => entry !== key) : [key, ...current]
  return productFavorites.write([...new Set(next)])
}
