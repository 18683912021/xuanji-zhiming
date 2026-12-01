import type { BaziPair } from '../../features/charts/baziPair'
import { destination } from '../../shared/navigation'

export type PairScope = 'summary' | 'details'
export type PairStatus = 'pending' | 'expired' | 'accepted' | 'declined' | 'withdrawn' | 'revoked'
export interface PairInvitation {
  id: string
  direction: 'sent' | 'received'
  sender: string
  recipient: string
  sender_profile_id: string | null
  purpose: string
  scope: PairScope
  public_link: boolean
  status: PairStatus
  revision: number
  created_at: string
  expires_at: string
}
export interface PairSummary {
  version: string
  counts: { name: string; count: number }[]
}
export interface PairResult extends PairSummary {
  invitation: PairInvitation
  accepted_at: string
  scope: PairScope
  details: BaziPair['relations'] | null
  share_token: string | null
  coverage?: { sender: string[]; recipient: string[] } | null
  observation?: { rule: string | null; situation: string; question: string }
}

export const pairViews = ['invite', 'pair-invites', 'pair-result', 'pair-share'] as const
export const pairEndpoint = '/pair-invitations'
export const pairInbox = destination('social', 'pair-invites')
export const statuses: Record<PairStatus, string> = {
  pending: '待对方确认', expired: '已过期', accepted: '共享中', declined: '已拒绝',
  withdrawn: '已撤回', revoked: '共享已撤销',
}
export const scopes: Record<PairScope, string> = { summary: '关系摘要', details: '摘要及关系明细' }

export function pairDirection(value?: string) {
  return value === 'received' || value === 'sent' ? value : 'all'
}

export function pairStateLabel(invite: PairInvitation) {
  if (invite.status === 'pending') return invite.direction === 'received' ? '等你确认' : '等对方确认'
  return statuses[invite.status]
}

export function pairId(value?: string) {
  return value && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(value) ? value : undefined
}

export function pairShare(token: string) {
  return destination('social', 'pair-share', { token })
}
