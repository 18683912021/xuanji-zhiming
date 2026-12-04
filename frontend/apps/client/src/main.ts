import { createSSRApp } from 'vue'
import App from './App.vue'
// #ifdef MP-WEIXIN
import { notifyDropdownScroll } from './shared/dropdown'
// #endif

// #ifdef H5
import { installWebButtons } from './shared/webButtons'
import { destination, urlFor, type Destination } from './shared/navigation'
import { webPagePath, webPagePaths } from './shared/webRoutes'
const oldPages: Record<string, Destination> = {
  tarot: destination('divination', 'tarot'),
  bazi: destination('charts', 'bazi'),
  liuyao: destination('divination', 'liuyao'),
  dream: destination('divination', 'dream'),
  oracle: destination('divination', 'oracle'),
  today: destination('today', 'fortune'),
  ai: destination('ai'),
  records: destination('account', 'records'),
}

function upgradeLink() {
  const current = new URL(location.href)
  const isLegacyHash = /^#\/(?![\/\\])/.test(current.hash)
  const source = isLegacyHash ? new URL(current.hash.slice(1), current.origin) : current
  if (source.origin !== current.origin) return
  const path = webPagePath(source.pathname)
  const [, name, id] = isLegacyHash ? (source.pathname.match(/^\/([a-z]+)(?:\/([a-z0-9-]+))?\/?$/i) || []) : []
  const alias = name?.toLowerCase()
  const withId = alias === 'result' ? destination('account', 'result')
    : alias === 'conversation' ? destination('ai', 'chat')
    : alias === 'share' ? destination('account', 'share') : undefined
  const target = withId || (alias && Object.prototype.hasOwnProperty.call(oldPages, alias) ? oldPages[alias] : undefined)
  if (withId && !id) return
  if (!target && !Object.values(webPagePaths).includes(path)) return
  const params = new URLSearchParams(isLegacyHash ? current.search : '')
  source.searchParams.forEach((value, key) => params.set(key, value))
  if (withId && id) params.set('id', id)
  if (target?.view && (withId || !params.get('view'))) params.set('view', target.view)
  const suffix = params.toString()
  const next = (target ? urlFor(destination(target.section)) : path) + (suffix ? '?' + suffix : '') + source.hash
  if (next !== current.pathname + current.search + current.hash) history.replaceState(history.state, '', next)
}
// Normalize old bookmarks before the router reads a same-document history entry.
window.addEventListener('popstate', upgradeLink, true)
window.addEventListener('hashchange', upgradeLink, true)
// #endif

export function createApp() {
  // #ifdef H5
  upgradeLink()
  // #endif
  const app = createSSRApp(App)
  // #ifdef MP-WEIXIN
  app.mixin({ onPageScroll: notifyDropdownScroll })
  // #endif
  // #ifdef H5
  installWebButtons(app)
  // #endif
  return { app }
}
