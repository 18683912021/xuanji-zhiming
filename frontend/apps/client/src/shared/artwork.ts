interface SceneArtwork {
  desktop: string
  mobile: string
  miniProgram: string
  mobileMaxWidth: number
}

function studioScene(name: string, mini: string): SceneArtwork {
  return {
    desktop: '/static/h5/studio/' + name + '-pc-v1.webp',
    mobile: '/static/h5/studio/' + name + '-phone-v1.webp',
    miniProgram: mini + '/studio/' + name + '-v1.webp',
    mobileMaxWidth: 767,
  }
}

export const scenes = {
  oracle: studioScene('oracle', '/pages/divination/static'),
  dice: studioScene('dice', '/pages/divination/static'),
  book: studioScene('book', '/pages/divination/static'),
  mansion: studioScene('mansion', '/pages/charts/static'),
  room: studioScene('room', '/static/mp-weixin'),
  paper: studioScene('paper', '/static/mp-weixin'),
  today: {
    desktop: '/static/h5/natal/dome.webp',
    mobile: '/static/h5/natal/dome-mobile.webp',
    miniProgram: '/pages/today/static/sky-dome.webp',
    mobileMaxWidth: 767,
  },
  dream: {
    desktop: '/static/h5/dream/desktop.webp',
    mobile: '/static/h5/dream/mobile.webp',
    miniProgram: '/pages/divination/static/dream.webp',
    mobileMaxWidth: 767,
  },
  personality: {
    desktop: '/static/h5/personality/desktop.webp',
    mobile: '/static/h5/personality/mobile.webp',
    miniProgram: '/pages/divination/static/personality.webp',
    mobileMaxWidth: 767,
  },
  wishes: {
    desktop: '/static/h5/wishes/lantern-letter.webp',
    mobile: '/static/h5/wishes/lantern-letter-mobile.webp',
    miniProgram: '/pages/divination/static/wish-lantern.webp',
    mobileMaxWidth: 767,
  },
  ziwei: {
    desktop: '/static/h5/ziwei/palace-desk.webp',
    mobile: '/static/h5/ziwei/palace-desk-mobile.webp',
    miniProgram: '/pages/charts/static/ziwei-desk.webp',
    mobileMaxWidth: 767,
  },
  natal: {
    desktop: '/static/h5/natal/dome.webp',
    mobile: '/static/h5/natal/dome-mobile.webp',
    miniProgram: '/pages/charts/static/natal-dome.webp',
    mobileMaxWidth: 767,
  },
  home: {
    desktop: '/static/h5/home/hero-desktop-v02.webp',
    mobile: '/static/h5/home/hero-mobile-v03.webp',
    miniProgram: '/static/mp-weixin/home.webp',
    mobileMaxWidth: 767,
  },
  explore: {
    desktop: '/static/h5/explore/desktop.webp',
    mobile: '/static/h5/explore/mobile.webp',
    miniProgram: '/static/mp-weixin/explore.webp',
    mobileMaxWidth: 767,
  },
  tarot: {
    desktop: '/static/h5/tarot/observatory.webp',
    mobile: '/static/h5/tarot/observatory-mobile.webp',
    miniProgram: '/static/mp-weixin/tarot/observatory.webp',
    mobileMaxWidth: 767,
  },
  liuyao: {
    desktop: '/static/h5/liuyao/desk.webp',
    mobile: '/static/h5/liuyao/desk-mobile.webp',
    miniProgram: '/pages/divination/static/liuyao-desk.jpg',
    mobileMaxWidth: 767,
  },
  bazi: {
    desktop: '/static/h5/bazi/desktop.webp',
    mobile: '/static/h5/bazi/mobile.webp',
    miniProgram: '/pages/charts/static/bazi.jpg',
    mobileMaxWidth: 767,
  },
  auth: {
    desktop: '/static/h5/auth/desktop.webp',
    mobile: '/static/h5/auth/mobile.webp',
    miniProgram: '/static/mp-weixin/auth.webp',
    mobileMaxWidth: 900,
  },
} satisfies Record<string, SceneArtwork>

export type Scene = keyof typeof scenes

export function mobileArtworkMedia(scene: Scene) {
  return `(max-width: ${scenes[scene].mobileMaxWidth}px)`
}

let thumbnailRoot = '/static/h5'
// #ifdef MP-WEIXIN
thumbnailRoot = '/static/mp-weixin'
// #endif
const illustratedRoles = new Set(['tarot', 'diviner', 'astrologer', 'dream', 'report'])
const illustratedReportTopics = new Set(['love', 'career', 'relationships', 'choices', 'self', 'daily'])

export function rolePortrait(id: string, privateRole = false) {
  if (!privateRole && illustratedRoles.has(id)) return `${thumbnailRoot}/roles/${id}.webp`
}

export function reportArtwork(topic?: string | null, detail = false) {
  if (!topic || !illustratedReportTopics.has(topic)) return
  // #ifdef H5
  if (detail) return `${thumbnailRoot}/report-covers/${topic}-detail.webp`
  // #endif
  return `${thumbnailRoot}/report-covers/${topic}.webp`
}

export let silkTexture = '/static/mp-weixin/silk.jpg'
// #ifdef H5
silkTexture = '/static/h5/explore/silk.webp'
// #endif

export function studioObject(name: 'vessel' | 'die' | 'volume') {
  let root = '/static/h5/studio/'
  // #ifdef MP-WEIXIN
  root = '/pages/divination/static/studio/'
  // #endif
  return root + name + '-v1.webp'
}
export function seasonArtwork(season: string) {
  const names: Record<string, string> = { 春:'spring', 夏:'summer', 秋:'autumn', 冬:'winter' }
  const name = names[season.slice(0, 1)]
  if (!name) return ''
  let root = '/static/h5/studio/'
  // #ifdef MP-WEIXIN
  root = '/pages/today/static/studio/'
  // #endif
  return root + name + '-v1.webp'
}
