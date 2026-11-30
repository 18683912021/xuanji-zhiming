import { createReadStream, existsSync } from 'node:fs'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { searchForWorkspaceRoot, defineConfig, type Plugin, type UserConfig } from 'vite'
import uni from '@dcloudio/vite-plugin-uni'

const proxy = { '/api': 'http://127.0.0.1:8000' }
const sharedAssets = fileURLToPath(new URL('../../assets', import.meta.url))
const sharedTarot = resolve(sharedAssets, 'tarot')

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

const preloadRouteComponents: Plugin = {
  name: 'xuanji:preload-route-components',
  enforce: 'post',
  transform(code, id) {
    if (!id.split('?', 1)[0]!.endsWith('/pages-json-js')) return
    // uni.preloadPage calls this record's loader. Resolve Vue's async wrapper as well as the module,
    // so redirectTo and reLaunch can mount it immediately after removing the old page.
    const resolved = code.replace(/^(\s*loader:\s*)(\w+)Loader,/gm, '$1$2.__asyncLoader,')
    if (resolved !== code) return { code: resolved, map: null }
  },
}

export default defineConfig((): UserConfig => {
  const miniProgram = process.env.UNI_PLATFORM === 'mp-weixin'
  return {
    plugins: [uni(), preloadRouteComponents, ...(miniProgram ? [] : [webTarotAssets])],
    publicDir: miniProgram ? false : sharedAssets,
    server: { proxy, fs: { allow: [searchForWorkspaceRoot(process.cwd()),
      ...['tarot_catalog.json', 'light_catalog.json', 'personality_v1.json'].map(name => fileURLToPath(new URL('../../../backend/app/readings/' + name, import.meta.url))),
    ] } },
    preview: { proxy },
  }
})
