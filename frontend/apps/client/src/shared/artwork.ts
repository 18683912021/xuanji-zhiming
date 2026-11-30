interface SceneArtwork {
  desktop: string
  mobile: string
  miniProgram: string
  mobileMaxWidth: number
}

export const scenes = {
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
    desktop: '/static/h5/home/hero-desktop.webp',
    mobile: '/static/h5/home/hero-mobile-v02.webp',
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

export let silkTexture = '/static/mp-weixin/silk.jpg'
// #ifdef H5
silkTexture = '/static/h5/explore/silk.webp'
// #endif
