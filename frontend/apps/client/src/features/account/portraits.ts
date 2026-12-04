import { shallowRef } from 'vue'
// #ifdef H5
import { publicAssetUrl } from '../../shared/api'
// #endif

export const portraits: { id: string; name: string }[] = [
  { id: 'P01', name: '松庭' }, { id: 'P02', name: '江帆' }, { id: 'P03', name: '砚秋' },
  { id: 'P04', name: '浩川' }, { id: 'P05', name: '朔风' }, { id: 'P06', name: '柏原' },
  { id: 'P07', name: '容谦' }, { id: 'P08', name: '海岳' }, { id: 'P09', name: '岩清' },
  { id: 'P10', name: '煦阳' }, { id: 'P11', name: '宇衡' }, { id: 'P12', name: '霁松' },
  { id: 'P13', name: '泽远' }, { id: 'P14', name: '庭安' }, { id: 'P15', name: '望舒' },
  { id: 'P16', name: '青梧' }, { id: 'P17', name: '云岚' }, { id: 'P18', name: '南栀' },
  { id: 'P19', name: '朝汐' }, { id: 'P20', name: '霁月' }, { id: 'P21', name: '夏竹' },
  { id: 'P22', name: '明棠' }, { id: 'P23', name: '书禾' }, { id: 'P24', name: '舒影' },
  { id: 'P25', name: '怀瑾' }, { id: 'P26', name: '芷遥' }, { id: 'P27', name: '秋澄' },
  { id: 'P28', name: '绮安' }, { id: 'P29', name: '令仪' }, { id: 'P30', name: '星芮' },
  { id: 'P31', name: '凌锋' }, { id: 'P32', name: '曜辰' }, { id: 'P33', name: '绛羽' },
  { id: 'P34', name: '澄音' },
]
export const portraitVersion = 'v1'
export const portraitById = new Map(portraits.map(item => [item.id, item]))
export const legacyPortraits = [
  { id: 'star', title: '星光', icon: 'ai' },
  { id: 'moon', title: '月影', icon: 'dream' },
  { id: 'sun', title: '朝日', icon: 'today' },
  { id: 'seal', title: '金印', icon: 'seal' },
  { id: 'lotus', title: '灵签', icon: 'oracle' },
]

export function portraitUrl(id: string, size: 96 | 192) {
  if (!portraitById.has(id)) return ''
  // #ifdef MP-WEIXIN
  return '/static/mp-weixin/portraits/' + id + '.jpg'
  // #endif
  // #ifdef H5
  const path = '/api/v1/avatars/system/' + portraitVersion + '/' + size + '/' + id + '.jpg'
  return publicAssetUrl(path) || path
  // #endif
}

export const avatarVisibilityRevision = shallowRef(0)
export function avatarMediaPath(reference: string | undefined, size: 96 | 192) {
  const match = /^(private-photo|photo):([a-f0-9-]{36}):(\d+)$/.exec(reference || '')
  return match ? '/avatars/' + (match[1] === 'private-photo' ? 'private' : 'public') + '/' + match[2] + '/' + match[3] + '/' + size + '.jpg' : ''
}
