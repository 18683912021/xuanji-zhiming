export const webPagePaths: Readonly<Record<string, string>> = {
  '/pages/home/index': '/',
  '/pages/tabs/charts': '/charts/select',
  '/pages/tabs/explore': '/explore',
  '/pages/tabs/today': '/today',
  '/pages/tabs/ai': '/ai',
  '/pages/tabs/account': '/account',
  '/pages/charts/index': '/charts',
  '/pages/explore/index': '/explore',
  '/pages/today/index': '/today',
  '/pages/ai/index': '/ai',
  '/pages/account/index': '/account',
  '/pages/divination/index': '/divination',
  '/pages/social/index': '/social',
  '/pages/commerce/index': '/benefits',
  '/pages/login/index': '/login',
  '/pages/register/index': '/register',
  '/pages/security/index': '/security',
}

export function webPagePath(path: string) {
  const normalized = path.replace(/\/+$/, '') || '/'
  return webPagePaths[normalized] || normalized
}
