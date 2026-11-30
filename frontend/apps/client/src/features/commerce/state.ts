import { accountStore } from '../../shared/api'

export interface Product {
  id: string
  title: string
  spec: string[]
  description: string
  stock: number
  price: number
}
export const products: Product[] = [
  {
    id: 'journal',
    title: '星象观察手札',
    spec: ['玄夜紫 · 64 页', '烟雾紫 · 64 页'],
    description: '节气写生、月相小记与日常观察的留白页。',
    stock: 12,
    price: 36,
  },
  {
    id: 'cards',
    title: '紫曜塔罗图鉴卡',
    spec: ['基础图鉴 · 22 张', '完整图鉴 · 78 张'],
    description: '原创紫曜配色的牌义图鉴示例，用来学习牌位与正逆位。',
    stock: 8,
    price: 62,
  },
  {
    id: 'print',
    title: '东方星宿折页',
    spec: ['月白纸', '夜紫纸'],
    description: '四象与二十八星宿的中文索引示例。',
    stock: 15,
    price: 22,
  },
]
export interface Order {
  id: string
  product: string
  spec: string
  qty: number
  amount: number
  createdAt: string
  status: '模拟待确认' | '模拟已确认' | '已取消' | '模拟售后'
}
export const productFavorites = accountStore<string[]>('product-favorites', [])
export const orders = accountStore<Order[]>('demo-orders', [])
