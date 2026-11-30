import { api } from '../../shared/api'

export interface ProfileSettings {
  enabled: boolean
  nickname: string
  avatar: string
  bio: string
  sign: string | null
  birthday: string | null
  personality: string | null
  show_nickname: boolean
  show_avatar: boolean
  show_bio: boolean
  show_sign: boolean
  show_birthday: boolean
  show_personality: boolean
}

export interface OwnProfile extends ProfileSettings {
  account_id: string
  suspended: boolean
}

export interface ProfileCard {
  id: string
  nickname?: string
  avatar?: string
  bio?: string
  sign?: string
  birthday?: string
  personality?: string
}

export interface PublicProfile extends ProfileCard {
  owner: boolean
  following: boolean
  following_count: number
  followers_count: number
}

export interface CommunityPost {
  id: string
  author: ProfileCard
  body: string
  status: 'published' | 'withdrawn' | 'removed'
  created_at: string
  updated_at: string
  owner: boolean
  likes: number
  liked: boolean
}

export interface ReportReceipt {
  id: string
  target_kind: 'profile' | 'post'
  reason: string
  status: 'received' | 'reviewing' | 'resolved' | 'dismissed'
  created_at: string
  updated_at: string
}

export interface ReviewRow extends ReportReceipt {
  evidence: { body?: string; nickname?: string; bio?: string }
  details: string
}

export const reasonLabels = ['骚扰攻击', '广告或垃圾信息', '泄露隐私', '其他']
export const reviewLabels = { received: '已收到', reviewing: '审核中', resolved: '已处理', dismissed: '已结案' }
export const postLabels = { published: '已发布', withdrawn: '已撤回', removed: '审核已隐藏' }
export const avatarOptions = [
  { id: 'star', title: '星光', icon: 'ai' },
  { id: 'moon', title: '月影', icon: 'dream' },
  { id: 'sun', title: '朝日', icon: 'today' },
  { id: 'seal', title: '金印', icon: 'seal' },
  { id: 'lotus', title: '灵签', icon: 'oracle' },
]
const root = '/community'
export const communityPageSize = 20
const page = (offset: number) => `limit=${communityPageSize}&offset=${offset}`
export const ownCommunity = () => api<OwnProfile>(root + '/me/profile')
export const communityPermissions = () => api<{ can_review: boolean }>(root + '/me/permissions')
export const putCommunity = (body: ProfileSettings) => api<OwnProfile>(root + '/me/profile', { method: 'PUT', body })
export const getCommunityPerson = (id: string) => api<PublicProfile>(root + '/profiles/' + id)
export const getCommunityPost = (id: string) => api<CommunityPost>(root + '/posts/' + id)
export const listCommunityPosts = (scope: string, author = '', offset = 0) =>
  api<CommunityPost[]>(root + '/posts?scope=' + scope + '&' + page(offset) + (author ? '&author=' + author : ''))
export const saveCommunityPost = (id: string, body: string, edit: boolean) =>
  api(root + '/posts/' + id, { method: edit ? 'PUT' : 'POST', body: { body } })
export const withdrawCommunityPost = (id: string) => api(root + '/posts/' + id, { method: 'DELETE' })
export const reactCommunityPost = (id: string, add: boolean) =>
  api(root + '/posts/' + id + '/reaction', { method: add ? 'PUT' : 'DELETE' })
export const listCommunityRelations = (kind: string, offset = 0) =>
  api<ProfileCard[]>(root + '/me/relations?kind=' + kind + '&' + page(offset))
export const changeCommunityRelation = (id: string, kind: 'follow' | 'block', add: boolean) =>
  api(root + '/me/relations/' + id + '/' + kind, { method: add ? 'PUT' : 'DELETE' })
export const listCommunityReports = (offset = 0) => api<ReportReceipt[]>(root + '/me/reports?' + page(offset))
export const sendCommunityReport = (kind: 'profile' | 'post', id: string, reason: string, details: string) =>
  api<ReportReceipt>(root + '/me/reports', { method: 'POST', body: { target_kind: kind, target_id: id, reason, details } })
export const listCommunityReview = (status: string, offset = 0) =>
  api<ReviewRow[]>(root + '/moderation/reports?' + page(offset) + (status ? '&status=' + status : ''))
export const reviewCommunityReport = (id: string, action: 'review' | 'hide' | 'dismiss') =>
  api<ReportReceipt>(root + '/moderation/reports/' + id, { method: 'PUT', body: { action } })
