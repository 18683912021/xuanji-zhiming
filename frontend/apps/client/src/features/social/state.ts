import { dateKey } from '../../shared/storage'
import { accountStore } from '../../shared/api'

export interface Person {
  id: string
  name: string
  sign: string
  birthday: string
  bio: string
  type: string
  color: string
  reason: string
  willing: boolean
}
export const people: Person[] = [
  {
    id: 'lin',
    name: '林晚',
    sign: 'libra',
    birthday: '10-12',
    bio: '喜欢散步，记城市里的月亮和树。',
    type: 'INFP',
    color: '#563862',
    reason: '常分享月相和散步笔记，偏好安静的一对一交流。',
    willing: true,
  },
  {
    id: 'mu',
    name: '顾宁',
    sign: 'aquarius',
    birthday: '02-04',
    bio: '最近在学着认几组北天星座。',
    type: 'INTP',
    color: '#3f395e',
    reason: '也在关注星象日历，可以一起聊一条近期星象。',
    willing: true,
  },
  {
    id: 'he',
    name: '叶禾',
    sign: 'libra',
    birthday: '10-12',
    bio: '在做一本日常颜色手账。',
    type: 'ISFP',
    color: '#5b3b4e',
    reason: '愿意交流每日记录，喜欢以写作认识朋友。',
    willing: false,
  },
]
export interface SocialMessage {
  id: string
  from: 'me' | 'peer'
  body: string
  type: 'text' | 'image' | 'card'
  date: string
}
export interface Room {
  user: string
  messages: SocialMessage[]
  unread: boolean
}
export interface Notice {
  id: string
  title: string
  copy: string
  category: string
  unread: boolean
}
export const connections = accountStore('social-connections', {
  following: [] as string[],
  blocked: [] as string[],
  liked: [] as string[],
  skipped: [] as string[],
  matching: false,
})
export const rooms = accountStore<Room[]>('social-rooms', [
  {
    user: 'lin',
    unread: true,
    messages: [
      { id: 'hello', from: 'peer', body: '你好，我看到你也在关注今日星象。', type: 'text', date: dateKey() },
    ],
  },
])
export const notices = accountStore<Notice[]>('social-notices', [
  {
    id: 'n1',
    title: '顾宁关注了你',
    copy: '可以打开对方主页了解共同话题。',
    category: '关注与互动',
    unread: true,
  },
  {
    id: 'n2',
    title: '今天可以翻开日签',
    copy: '已领取的日签会保存在今日记录中。',
    category: '活动与提醒',
    unread: false,
  },
])
