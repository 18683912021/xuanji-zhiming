import { avatarVisibilityRevision } from '../account/portraits'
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
  gender?: string | null
  show_gender?: boolean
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
  gender?: string
}

export interface PublicProfile extends ProfileCard {
  owner: boolean
  following: boolean
  following_count: number
  followers_count: number
}

export function publicPreview(settings: ProfileSettings, suspended: boolean): Omit<ProfileCard, 'id'> | undefined {
  if (!settings.enabled || suspended) return
  return {
    nickname: settings.show_nickname ? settings.nickname.trim() || undefined : undefined,
    avatar: settings.show_avatar ? settings.avatar : undefined,
    bio: settings.show_bio ? settings.bio.trim() || undefined : undefined,
    sign: settings.show_sign ? settings.sign || undefined : undefined,
    birthday: settings.show_birthday ? settings.birthday || undefined : undefined,
    gender: settings.show_gender ? settings.gender || undefined : undefined,
    personality: settings.show_personality ? settings.personality || undefined : undefined,
  }
}

export interface CommunityPost {
  id: string
  author: ProfileCard
  body: string
  status: 'pending' | 'published' | 'withdrawn' | 'removed'
  created_at: string
  updated_at: string
  owner: boolean
  likes: number
  liked: boolean
}

export interface ReportReceipt {
  id: string
  target_kind: 'profile' | 'post' | 'chat'
  reason: string
  status: 'received' | 'reviewing' | 'resolved' | 'dismissed'
  created_at: string
  updated_at: string
  decision?: 'hide' | 'no_action' | 'recorded'
}

export type ReviewAction = 'review' | 'hide' | 'dismiss' | 'resolve'
export interface ReviewRow extends ReportReceipt {
  target_id: string
  evidence: Partial<ProfileCard> & { body?: string; author?: { nickname?: string }; message_kind?: string }
  details: string
  review_log?: { operator_id: string; action: ReviewAction; reason: string; result: string; status: ReportReceipt['status']; at: string }[]
}

export const reasonLabels = ['骚扰攻击', '广告或垃圾信息', '泄露隐私', '其他']
export const reviewLabels = { received: '待处理', reviewing: '处理中', resolved: '已处理', dismissed: '已结案' }
export const reportTypes = { profile: '主页举报', post: '动态举报', chat: '私聊举报' }
export const postLabels = { pending: '待审核', published: '已公开', withdrawn: '已撤回', removed: '审核未通过或已隐藏' }
export type PublicationChannel = 'wish' | 'post'
export interface ReviewPublication { id: string; body: string; created_at: string; updated_at: string; status: CommunityPost['status'] }
const root = '/community'
export const communityPageSize = 20
const page = (offset: number) => `limit=${communityPageSize}&offset=${offset}`
export const ownCommunity = () => api<OwnProfile>(root + '/me/profile')
export const communityPermissions = () => api<{ can_review: boolean }>(root + '/me/permissions')
export async function putCommunity(settings: ProfileSettings) {
  const { avatar: _accountAvatar, ...body } = settings
  const profile = await api<OwnProfile>(root + '/me/profile', { method: 'PUT', body })
  avatarVisibilityRevision.value++
  return profile
}
export const getCommunityPerson = (id: string) => api<PublicProfile>(root + '/profiles/' + id)
export const getCommunityPost = (id: string) => api<CommunityPost>(root + '/posts/' + id)
export const listCommunityPosts = (scope: string, author = '', cursor?: CommunityPost, anchor?: string) => {
  const start = cursor ? '&before_at=' + encodeURIComponent(cursor.created_at) + '&before_id=' + cursor.id
    : anchor ? '&anchor=' + encodeURIComponent(anchor) : ''
  return api<CommunityPost[]>(root + '/posts?scope=' + scope + '&' + page(0) + start + (author ? '&author=' + author : ''))
}
export const listPublications = (channel: PublicationChannel, offset: number) =>
  api<ReviewPublication[]>(root + '/moderation/publications/' + channel + '?' + page(offset))
export const decidePublication = (channel: PublicationChannel, item: ReviewPublication, decision: 'approve' | 'reject') =>
  api<ReviewPublication>(root + '/moderation/publications/' + channel + '/' + item.id, {
    method: 'PUT', body: { decision, expected_updated_at: item.updated_at },
  })
export const saveCommunityPost = (id: string, body: string, edit: boolean) =>
  api(root + '/posts/' + id, { method: edit ? 'PUT' : 'POST', body: { body } })
export const withdrawCommunityPost = (id: string) => api(root + '/posts/' + id, { method: 'DELETE' })
export const reactCommunityPost = (id: string, add: boolean) =>
  api(root + '/posts/' + id + '/reaction', { method: add ? 'PUT' : 'DELETE' })
export const listCommunityRelations = (kind: string, offset = 0, anchor?: string) =>
  api<ProfileCard[]>(root + '/me/relations?kind=' + kind + '&' + page(offset) + (anchor ? '&anchor=' + encodeURIComponent(anchor) : ''))
export const changeCommunityRelation = (id: string, kind: 'follow' | 'block', add: boolean) =>
  api(root + '/me/relations/' + id + '/' + kind, { method: add ? 'PUT' : 'DELETE' })
export const listCommunityReports = (offset = 0) => api<ReportReceipt[]>(root + '/me/reports?' + page(offset))
export const getCommunityReceipt = (id: string) => api<ReportReceipt>(root + '/me/reports/' + encodeURIComponent(id))
export const sendCommunityReport = (kind: 'profile' | 'post', id: string, reason: string, details: string) =>
  api<ReportReceipt>(root + '/me/reports', { method: 'POST', body: { target_kind: kind, target_id: id, reason, details } })
export const listCommunityReview = (status: string, kind: string, offset: number) =>
  api<ReviewRow[]>(root + '/moderation/reports?' + page(offset) + '&include_evidence=false' + (status ? '&status=' + status : '') + (kind ? '&target_kind=' + kind : ''))
export const getCommunityReview = (id: string) => api<ReviewRow>(root + '/moderation/reports/' + encodeURIComponent(id))
export const reviewCommunityReport = (id: string, action: ReviewAction, reason: string) =>
  api<ReportReceipt>(root + '/moderation/reports/' + id, { method: 'PUT', body: { action, reason } })
