import { shallowRef, watch } from 'vue'
import { api, identity, live } from '../../shared/api'

export type QuotaKind = 'ai' | 'report' | 'deep'
type QuotaStatus = 'available' | 'all_reserved' | 'exhausted'
interface Quota {
  limit: number
  used: number
  pending: number
  remaining: number
}
export interface WechatReportOffer {
  title: string
  price_fen: number
  ios_enabled: boolean
}
export interface Benefits {
  day: string
  timezone: string
  server_time: string
  reset_at: string
  unlimited?: boolean
  quotas: Record<QuotaKind, Quota>
  quota_states?: Record<QuotaKind, QuotaStatus>
  balance: number
  ai_available: boolean
  payment_enabled: boolean
  wechat_report_offer?: WechatReportOffer | null
  polish_credits?: number
  trial: {
    available: boolean
    status: 'unused' | 'active' | 'expired'
    duration_days: number
    started_at: string | null
    expires_at: string | null
    free_limits: Record<QuotaKind, number>
    trial_limits: Record<QuotaKind, number>
  }
  checkin: { available: boolean; completed: boolean; reward: number }
  referral: { available: boolean; code: string | null; reward: number; credited_count: number }
}
export interface QuotaEntry {
  id: string
  kind: QuotaKind
  day: string
  reason: string
  state: 'reserved' | 'consumed' | 'released'
  outcome_code?: string | null
  outcome: string | null
  accepted_at: string
  updated_at: string
  result?: { view: 'chat' | 'report'; id: string; title: string; message_id?: string } | null
}
export interface StarEntry {
  id: string
  kind: 'checkin' | 'referral'
  reason: string
  delta: number
  day: string
  created_at: string
}

export const benefits = shallowRef<Benefits>()
export const benefitsIssue = shallowRef(false)
let sequence = 0
let lookup: { owner: string; task: Promise<Benefits | undefined> } | undefined
const root = '/me/benefits'
watch(() => identity.value?.id, () => { sequence++; lookup = undefined; benefits.value = undefined; benefitsIssue.value = false }, { flush:'sync' })

export async function loadBenefits(action?: 'trial' | 'check-in' | 'invite-code') {
  const member = identity.value
  if (!live || !member || member.is_guest) return
  if (!action && lookup?.owner === member.id) return lookup.task
  if (action) lookup = undefined
  const stamp = ++sequence
  const current = () => identity.value?.id === member.id && stamp === sequence
  const task = api<Benefits>(root + (action ? '/' + action : ''), action ? { method:'POST' } : {}).then(value => {
    if (current()) {
      benefitsIssue.value = false
      benefits.value = value
    }
    return value
  }).catch(cause => {
    if (current()) benefitsIssue.value = true
    throw cause
  }).finally(() => {
    if (lookup?.task === task) lookup = undefined
  })
  if (!action) lookup = { owner: member.id, task }
  const value = await task
  if (action && !current() && identity.value?.id === member.id) {
    lookup = undefined
    await loadBenefits().catch(() => undefined)
  }
  return value
}

export function refreshBenefits() {
  void loadBenefits().catch(() => undefined)
}

export function quotaStatus(summary: Benefits | undefined, kind: QuotaKind): QuotaStatus | undefined {
  if (summary?.unlimited) return 'available'
  if (!summary?.quotas[kind]) return
  const { remaining, used, limit } = summary.quotas[kind]
  return summary.quota_states?.[kind] || (remaining ? 'available' : used >= limit ? 'exhausted' : 'all_reserved')
}

export function reportPolishQuotaBlocked(summary: Benefits | undefined) {
  const state = quotaStatus(summary, 'ai')
  return state === 'all_reserved' || state === 'exhausted' && !(summary?.polish_credits ?? 0)
}

export const benefitPageSize = 20
export const fetchQuotaEntries = (offset: number, kind = '', limit = benefitPageSize + 1) =>
  api<QuotaEntry[]>(root + '/usage?offset=' + offset + '&limit=' + limit + (kind ? '&kind=' + kind : ''))
export const fetchStarEntries = (offset: number, limit = benefitPageSize + 1) =>
  api<StarEntry[]>(root + '/stars?offset=' + offset + '&limit=' + limit)

export function beijingTime(value: string | null | undefined) {
  if (!value) return ''
  const utc = Date.parse(value)
  if (!Number.isFinite(utc)) return ''
  return new Date(utc + 8 * 3600_000).toISOString().slice(0,16).replace('T',' ')
}
