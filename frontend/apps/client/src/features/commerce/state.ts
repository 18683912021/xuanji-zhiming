import { accountStore } from '../../shared/api'

export interface ProductVariant {
  label: string
  artwork: string
  description: string
  unitAmount: number
}

export interface Product {
  id: string
  title: string
  variants: ProductVariant[]
  description: string
  stock: number
}
export const products: Product[] = [
  {
    id: 'journal',
    title: '星象观察手札',
    variants: [
      { label: '玄夜紫 · 64 页', artwork: 'journal', description: '深紫布面配金色月相，内页为暖色空白纸。', unitAmount: 36 },
      { label: '烟雾紫 · 64 页', artwork: 'journal-smoke', description: '浅灰紫布面配金色月相，保留同样的暖色空白纸。', unitAmount: 36 },
    ],
    description: '节气写生、月相小记与日常观察的留白页。',
    stock: 12,
  },
  {
    id: 'cards',
    title: '紫曜塔罗图鉴卡',
    variants: [
      { label: '基础图鉴 · 22 张', artwork: 'cards', description: '收录 22 张大阿卡那图示，适合开始读牌。', unitAmount: 62 },
      { label: '完整图鉴 · 78 张', artwork: 'cards-full', description: '收录大阿卡那与四组小阿卡那，共 78 张。', unitAmount: 62 },
    ],
    description: '原创紫曜配色的牌义图鉴示例，用来学习牌位与正逆位。',
    stock: 8,
  },
  {
    id: 'print',
    title: '东方星宿折页',
    variants: [
      { label: '月白纸', artwork: 'print', description: '暖白折页搭配深色星线，方便在白天翻查。', unitAmount: 22 },
      { label: '夜紫纸', artwork: 'print-night', description: '深紫折页搭配金色星线，保留相同的星宿索引。', unitAmount: 22 },
    ],
    description: '四象与二十八星宿的中文索引示例。',
    stock: 15,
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
