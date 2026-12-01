import { ref, shallowRef } from 'vue'
import { accountStore, api, identity, live } from '../../shared/api'
import { decodeRouteValue, destination, type Query } from '../../shared/navigation'
import { orders, productFavorites, products, type Product } from './state'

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

export function checkoutContext(query: Query): Query {
  const draft = demoDraftId(query.checkout)
  if (draft && products.some(item => item.id === query.item)) return { checkout: draft, item: query.item }
  return {}
}

export function paymentReturn(query: Query) {
  const view = query.returnShop
  if (view === 'index' || ['member', 'wallet', 'referral'].some(item => item === view)) return destination('commerce', view)
  if (view === 'shop' || view === 'product') {
    return destination('commerce', view, { id: query.returnItem, spec: decodeRouteValue(query.returnSpec), filter: query.filter === 'saved' ? 'saved' : undefined })
  }
  if (view === 'demo-checkout' && demoDraftId(query.returnDraft) && products.some(item => item.id === query.returnItem)) {
    return destination('commerce', view, { id: query.returnItem, draft: query.returnDraft })
  }
  if (view === 'demo' || view === 'demo-orders') return destination('commerce', view)
}

export const sampleAddresses = [
  { id: 'north', name: '演示收件人甲', district: '样例北区', line: '虚构月影路 01 号' },
  { id: 'south', name: '演示收件人乙', district: '样例南区', line: '虚构星河路 02 号' },
  { id: 'west', name: '演示收件人丙', district: '样例西区', line: '虚构云图路 03 号' },
] as const
export interface DemoAddress {
  id: string
  sample: string
  isDefault: boolean
}
export type DemoStatus = '模拟待确认' | '模拟已确认' | '已取消' | '模拟售后'
export interface DemoOrder {
  id: string
  productId: string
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
}

export interface DemoDraft {
  productId: string
  spec: string
  quantity: string
  addressId: string
}

export const demoState = accountStore<{ addresses: DemoAddress[]; orders: DemoOrder[]; drafts?: Record<string, DemoDraft> }>('shop-simulation-v1', {
  addresses: [{ id: 'north', sample: 'north', isDefault: true }],
  orders: [],
})

export function addressLabel(sample?: string) {
  const fixture = sampleAddresses.find(item => item.id === sample)
  return fixture && [fixture.name, fixture.district, fixture.line].join(' · ')
}

export const orderTransitions: Record<DemoStatus, readonly DemoStatus[]> = {
  模拟待确认: ['模拟已确认', '已取消'],
  模拟已确认: ['模拟售后'],
  已取消: [],
  模拟售后: [],
}

export function visibleOrders(): DemoOrder[] {
  const current = demoState.state.value.orders
  const previous = orders.state.value.flatMap((item): DemoOrder[] => {
    const product = products.find(row => row.title === item.product)
    if (!Number.isInteger(item.qty) || item.qty < 1 || !Number.isFinite(item.amount) || item.amount < 0
      || !Object.prototype.hasOwnProperty.call(orderTransitions, item.status)) return []
    return [{
      id: item.id, productId: product?.id || '', product: item.product, spec: item.spec, quantity: item.qty,
      unitAmount: item.amount / item.qty, amount: item.amount, address: null, createdAt: item.createdAt, status: item.status,
    }]
  })
  const known = new Set(current.map(item => item.id))
  return [...current, ...previous.filter(item => !known.has(item.id))]
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt) || b.id.localeCompare(a.id))
}

function favoriteKey(product: string, spec: string) {
  return product + ':' + spec
}

function favoriteKeys() {
  return [...new Set(productFavorites.state.value.map(value => {
    const previous = products.find(item => item.id === value)
    return previous ? favoriteKey(previous.id, previous.variants[0]!.label) : value
  }))]
}

export function savedSpecs(product: Product) {
  const saved = favoriteKeys()
  return product.variants.map(option => option.label).filter(spec => saved.includes(favoriteKey(product.id, spec)))
}

export function toggleSpec(product: Product, spec: string) {
  if (!product.variants.some(option => option.label === spec)) return false
  const key = favoriteKey(product.id, spec)
  const saved = favoriteKeys()
  return productFavorites.write(saved.includes(key) ? saved.filter(item => item !== key) : [key, ...saved])
}
