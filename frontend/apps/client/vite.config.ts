import { createHash } from 'node:crypto'
import { createReadStream, existsSync, readFileSync, readdirSync } from 'node:fs'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { searchForWorkspaceRoot, defineConfig, loadEnv, type Plugin, type UserConfig } from 'vite'
import uni from '@dcloudio/vite-plugin-uni'
import { webPagePaths } from './src/shared/webRoutes'

const proxy = { '/api': 'http://127.0.0.1:8000' }
const clientDir = fileURLToPath(new URL('.', import.meta.url))
const sharedAssets = fileURLToPath(new URL('../../assets', import.meta.url))
const sharedTarot = resolve(sharedAssets, 'tarot')

function tarotDeckRevision() {
  const hash = createHash('sha256')
  hash.update(readFileSync(resolve(sharedTarot, 'back.webp')))
  const faces = resolve(sharedTarot, 'faces')
  for (const file of readdirSync(faces).sort()) {
    if (!file.endsWith('.webp')) continue
    hash.update(file)
    hash.update(readFileSync(resolve(faces, file)))
  }
  return hash.digest('hex').slice(0, 16)
}

const webTarotAssets: Plugin = {
  name: 'xuanji:web-tarot-assets',
  configureServer(server) {
    // Serve the deck before uni-app's HTML fallback handles the path in development.
    server.middlewares.use('/tarot', (request, response, next) => {
      const filename = request.url?.split('?')[0]?.match(/^\/(back|faces\/[0-7]\d)\.webp$/)?.[0]
      if (!filename || !['GET', 'HEAD'].includes(request.method || '')) return next()
      const image = resolve(sharedTarot, '.' + filename)
      if (!existsSync(image)) return next()
      response.setHeader('Content-Type', 'image/webp')
      if (request.method === 'HEAD') response.end()
      else createReadStream(image).on('error', next).pipe(response)
    })
  },
}

const webRoutes: Plugin = {
  name: 'xuanji:web-routes',
  enforce: 'post',
  transform(code, id) {
    if (!id.split('?', 1)[0]!.endsWith('/pages-json-js')) return
    // uni.preloadPage calls this record's loader. Resolve Vue's async wrapper as well as the module,
    // so redirectTo and reLaunch can mount it immediately after removing the old page.
    const resolved = code
      .replace(/^([ \t]*)path:'(\/pages\/[^']+)',/gm, (record, indent: string, nativePath: string) => {
        const publicPath = webPagePaths[nativePath]
        return publicPath ? indent + 'path:' + JSON.stringify(publicPath) + ',\n'
          + indent + 'alias:' + JSON.stringify(nativePath) + ',' : record
      })
      .replace(/^(\s*loader:\s*)(\w+)Loader,/gm, '$1$2.__asyncLoader,')
    if (resolved !== code) return { code: resolved, map: null }
  },
}

function wechatProjectAppId(appId: string | undefined): Plugin {
  return {
    name: 'xuanji:wechat-project-app-id',
    enforce: 'post',
    generateBundle(_options, bundle) {
      const project = bundle['project.config.json']
      if (!appId || project?.type !== 'asset') return
      // Only the WeChat tool's emitted project configuration needs the AppID.
      const config = JSON.parse(Buffer.from(project.source).toString('utf8'))
      project.source = JSON.stringify({ ...config, appid: appId }, null, 2)
    },
  }
}

function wechatApiOrigin(configured: string | undefined) {
  const url = new URL(configured?.trim() || 'https://wxyj.iyouzi.cc')
  if (url.protocol !== 'https:' || url.href !== url.origin + '/'
      || !url.hostname.includes('.') || /^[\d.]+$/.test(url.hostname)) {
    throw new Error('小程序 VITE_XUANJI_API_ORIGIN 须填写已登记的 HTTPS 域名。')
  }
  return url.origin
}

export default defineConfig(({ mode }): UserConfig => {
  const miniProgram = process.env.UNI_PLATFORM === 'mp-weixin'
  const wechatEnv = miniProgram ? loadEnv('production', clientDir, ['WECHAT_APP_ID', 'VITE_XUANJI_']) : undefined
  const platformPlugins = wechatEnv
    ? [wechatProjectAppId(wechatEnv.WECHAT_APP_ID?.trim())]
    : [webRoutes, webTarotAssets]
  return {
    plugins: [uni(), ...platformPlugins],
    // Watch the production build so the simulator and uploads use the same package.
    build: miniProgram && mode === 'mp-watch' ? { watch: {} } : undefined,
    define: wechatEnv ? {
      'import.meta.env.VITE_XUANJI_API_ORIGIN': JSON.stringify(wechatApiOrigin(wechatEnv.VITE_XUANJI_API_ORIGIN)),
      'import.meta.env.VITE_XUANJI_PUBLIC_WEB_URL': JSON.stringify(wechatEnv.VITE_XUANJI_PUBLIC_WEB_URL || ''),
      'import.meta.env.VITE_XUANJI_MODE': JSON.stringify('live'),
    } : { __TAROT_DECK_REVISION__: JSON.stringify(tarotDeckRevision()) },
    publicDir: miniProgram ? false : sharedAssets,
    server: { proxy, fs: { allow: [searchForWorkspaceRoot(process.cwd()),
      ...['tarot_catalog.json', 'tarot_deep.json', 'liuyao_deep.json', 'light_deep.json', 'chart_guides.json', 'situation.json', 'daily_tarot_editorial.json', 'light_catalog.json', 'oracle_catalog.json', 'personality_v1.json', 'culture_atlas_v1.json'].map(name => fileURLToPath(new URL('../../../backend/app/readings/' + name, import.meta.url))),
    ] } },
    preview: { proxy },
  }
})
