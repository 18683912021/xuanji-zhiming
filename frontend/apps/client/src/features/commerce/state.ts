import { accountStore } from '../../shared/api'

export interface ProductVariant {
  id: string
  label: string
  artwork: string
  description: string
  unitAmount: number
}

export interface Product {
  id: string
  title: string
  categories: string[]
  variants: ProductVariant[]
  description: string
  stock: number
}

export interface Catalog {
  version: string
  categories: { id: string; label: string }[]
  products: Product[]
}

export type LegacyStatus = '模拟待确认' | '模拟已确认' | '已取消' | '模拟售后'

interface LegacyOrder {
  id: string
  product: string
  spec: string
  qty: number
  amount: number
  createdAt: string
  status: LegacyStatus
}

export const productFavorites = accountStore<string[]>('product-favorites', [])
export const orders = accountStore<LegacyOrder[]>('demo-orders', [])
