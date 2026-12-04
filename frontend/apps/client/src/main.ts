import { createSSRApp } from 'vue'
import App from './App.vue'
import { destination, urlFor, type Destination } from './shared/navigation'
// #ifdef MP-WEIXIN
import { notifyDropdownScroll } from './shared/dropdown'
// #endif

// #ifdef H5
import { installWebButtons } from './shared/webButtons'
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
  const url = window.location.hash.match(/^#\/([a-z]+)(?:\/([a-z0-9-]+))?\/?(?:\?(.*))?$/i)
  if (!url) return
  const [, name, id, search] = url
  const path = name!.toLowerCase()
  const withId = path === 'result' ? destination('account', 'result')
    : path === 'conversation' ? destination('ai', 'chat')
    : path === 'share' ? destination('account', 'share') : undefined
  const target = withId || (Object.prototype.hasOwnProperty.call(oldPages, path) ? oldPages[path] : undefined)
  if (!target || (withId && !id)) return
  const params = new URLSearchParams(search)
  if (withId && id) params.set('id', id)
  if (target.view && (withId || !params.get('view'))) params.set('view', target.view)
  const suffix = params.toString()
  window.history.replaceState(window.history.state, '', '#' + urlFor(destination(target.section)) + (suffix ? '?' + suffix : ''))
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
