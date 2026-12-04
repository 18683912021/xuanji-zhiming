import { shallowRef } from 'vue'
import { webPagePath } from './webRoutes'
// #ifdef H5
import { dismissCurrentModal, releaseModalHistory } from './modalHistory'
// #endif

export type Section =
  | 'home'
  | 'explore'
  | 'today'
  | 'ai'
  | 'account'
  | 'charts'
  | 'divination'
  | 'social'
  | 'commerce'
export type Page = Section | 'chartTab' | 'login' | 'register' | 'security'
export type Query = Record<string, string | undefined>

export interface Destination {
  section: Page
  view?: string
  query?: Query
}

export function destination(section: Page, view?: string, query?: Query): Destination {
  return { section, view, query }
}

export const chartTypes = [
  { view: 'bazi', title: '八字命盘', sample: '1' },
  { view: 'astro', title: '西洋本命盘', sample: '1' },
  { view: 'ziwei', title: '紫微斗数', sample: 'rat' },
] as const

export function chartTabTarget(chart: typeof chartTypes[number], profileId?: string) {
  return destination('charts', chart.view, {
    from: 'chart-tab', id: profileId, sample: profileId ? undefined : chart.sample,
  })
}

let useFourTabs = true
// #ifdef XUANJI_LEGACY_TABS
useFourTabs = false
// #endif
export const fourTabs = useFourTabs

const homeTab = { section: 'home', title: '首页', icon: 'home' } as const
const exploreTab = { section: 'explore', title: '探索', icon: 'explore' } as const
const accountTab = { section: 'account', title: '我的', icon: 'user' } as const
export const primaryTabs = fourTabs
  ? [homeTab, { section: 'charts', title: '命盘', icon: 'chart' } as const, exploreTab, accountTab]
  : [homeTab, exploreTab, { section: 'today', title: '今日', icon: 'today' } as const,
      { section: 'ai', title: 'AI 对话', icon: 'ai' } as const, accountTab]

export function primaryDestination(section: Section) {
  return destination(section === 'charts' && fourTabs ? 'chartTab' : section)
}

export function primarySection(section: Section): Section {
  if (section === 'charts' && !fourTabs) return 'explore'
  if (section === 'today') return fourTabs ? 'home' : 'today'
  if (section === 'ai') return fourTabs ? 'explore' : 'ai'
  if (section === 'divination') return 'explore'
  if (section === 'commerce' || section === 'social') return 'account'
  return section
}

export function decodeRouteValue(value?: string) {
  if (!value?.includes('%')) return value
  try { return decodeURIComponent(value) } catch { return value }
}

function nativePagePath(target: Destination) {
  return target.section === 'chartTab' ? '/pages/tabs/charts' : '/pages/' + target.section + '/index'
}

function routeUrl(target: Destination, path: string) {
  const entries = Object.entries({ ...target.query, view: target.view })
    .filter(([, value]) => value !== undefined)
    .map(([key, value]) => encodeURIComponent(key) + '=' + encodeURIComponent(value!))
  return path + (entries.length ? '?' + entries.join('&') : '')
}

export function urlFor(target: Destination) {
  let path = nativePagePath(target)
  // #ifdef H5
  path = webPagePath(path)
  // #endif
  return routeUrl(target, path)
}

export function publicLink(target: Destination) {
  const path = routeUrl(target, webPagePath(nativePagePath(target)))
  let origin = ''
  // #ifdef H5
  origin = location.origin
  // #endif
  // #ifdef MP-WEIXIN
  const configured = (import.meta.env.VITE_XUANJI_PUBLIC_WEB_URL || import.meta.env.VITE_XUANJI_API_ORIGIN || '')
    .trim().replace(/\/+$/, '')
  if (/^https:\/\/[a-z0-9.-]+(?::[0-9]+)?$/i.test(configured)) origin = configured
  // #endif
  return origin ? origin + path : ''
}

type NavigationMode = 'push' | 'replace' | 'root' | 'tab'

// #ifdef MP-WEIXIN
const miniTabPaths: Partial<Record<Page, string>> = {
  home: '/pages/home/index',
  explore: '/pages/tabs/explore',
  chartTab: fourTabs ? '/pages/tabs/charts' : undefined,
  today: fourTabs ? undefined : '/pages/tabs/today',
  ai: fourTabs ? undefined : '/pages/tabs/ai',
  account: '/pages/tabs/account',
}
// #endif

export function miniTabUrl(target: Destination, root: boolean): string | undefined {
  // #ifdef MP-WEIXIN
  if ((root || target.section === 'home' || target.section === 'chartTab') && target.view === undefined && Object.values(target.query || {}).every((value) => value === undefined)) {
    return miniTabPaths[target.section]
  }
  // #endif
}

function openPage(url: string, mode: NavigationMode) {
  if (mode === 'root') return uni.reLaunch({ url })
  if (mode === 'replace' || getCurrentPages().length >= 9) return uni.redirectTo({ url })
  return uni.navigateTo({ url })
}

// A deliberate tab press opens the default chart. Returning from its detail
// page exposes the stable chart selector, including on a cached WeChat tab.
let enterDefaultChart = false
export function takeChartTabEntry() {
  const requested = enterDefaultChart
  enterDefaultChart = false
  return requested
}

// #ifdef H5
const loadedPages = new Map<string, Promise<void>>()
let navigationSequence = 0

function preloadPage(path: string) {
  let loading = loadedPages.get(path)
  if (!loading) {
    loading = new Promise<void>((resolve, reject) => {
      uni.preloadPage({ url: path, success: () => resolve(), fail: reject })
    }).catch(() => { loadedPages.delete(path) })
    loadedPages.set(path, loading)
  }
  return loading
}

function isCurrentPage(url: string) {
  const current = new URL(location.href)
  const next = new URL(url, location.origin)
  if (next.pathname !== webPagePath(current.pathname)) return false
  current.searchParams.sort()
  next.searchParams.sort()
  return current.searchParams.toString() === next.searchParams.toString()
}

async function goWeb(url: string, mode: NavigationMode) {
  const sequence = ++navigationSequence
  if (isCurrentPage(url)) return

  const from = location.href
  const preloadPath = url.split('?', 1)[0]!
  await Promise.all([preloadPage(preloadPath), releaseModalHistory()])
  // Keep the current page mounted while the next route loads. Its artwork loads independently.
  if (sequence !== navigationSequence || location.href !== from) return
  try {
    return await openPage(url, mode)
  } catch {
    toast('页面暂时无法打开，请重试。')
  }
}
// #endif

export function go(target: Destination, mode: NavigationMode = 'push') {
  if (mode === 'tab') {
    const current = getCurrentPages().at(-1) as { route?: string; options?: Query } | undefined
    if (target.section === 'chartTab') {
      // #ifdef H5
      const here = new URL(location.href)
      if (here.pathname === '/charts/select' || (here.pathname === '/charts' && here.searchParams.get('from') === 'chart-tab')) return
      // #endif
      if (current?.route === 'pages/tabs/charts' || (current?.route === 'pages/charts/index' && current.options?.from === 'chart-tab')) return
      enterDefaultChart = true
    } else {
      enterDefaultChart = false
    }
  }
  // #ifdef MP-WEIXIN
  const tab = miniTabUrl(target, mode === 'root' || mode === 'tab')
  if (tab) {
    if (getCurrentPages().at(-1)?.route === tab.slice(1)) return
    return uni.switchTab({ url: tab })
  }
  // #endif
  const url = urlFor(target)
  // #ifdef H5
  return goWeb(url, mode === 'tab' && !fourTabs ? 'root' : mode)
  // #endif
  // #ifndef H5
  return openPage(url, mode)
  // #endif
}

type OpenPage = ReturnType<typeof getCurrentPages>[number] & { options?: Query; $page?: { options?: Query } }

function matchesDestination(page: OpenPage, target: Destination) {
  const route = webPagePath('/' + (page.route || '').replace(/^\//, ''))
  if (route !== webPagePath(nativePagePath(target))) return false
  const options = page.options || page.$page?.options || {}
  const view = decodeRouteValue(options.view) || 'index'
  if (view !== (target.view || 'index')) return false
  return Object.entries(target.query || {}).every(([key, value]) => value === undefined || decodeRouteValue(options[key]) === value)
}

export async function back(target: Destination, mode: 'target' | 'history' = 'target') {
  // #ifdef H5
  navigationSequence++
  if (dismissCurrentModal()) return
  // #endif
  const pages = getCurrentPages()
  if (mode === 'history') {
    if (pages.length > 1) return uni.navigateBack()
    return go(target, 'root')
  }
  for (let index = pages.length - 2; index >= 0; index--) {
    if (matchesDestination(pages[index] as OpenPage, target)) return uni.navigateBack({ delta: pages.length - 1 - index })
  }
  const tab = primaryTabs.some(item => primaryDestination(item.section).section === target.section)
  if (tab && (!target.view || target.view === 'index')) return go({ ...target, view: undefined }, 'root')
  return go(target, 'replace')
}

export function toast(title: string) {
  uni.showToast({ title, icon: 'none' })
}

export const confirmation = shallowRef<{
  page: ReturnType<typeof getCurrentPages>[number]; title: string; content: string; accept: () => void
}>()

export function confirmAction(title: string, content: string, accept: () => void) {
  const page = getCurrentPages().at(-1)
  if (page && confirmation.value?.page !== page) confirmation.value = { page, title, content, accept }
}
