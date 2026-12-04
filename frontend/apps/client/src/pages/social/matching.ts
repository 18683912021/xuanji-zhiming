import { api } from '../../shared/api'
import type { ProfileCard } from '../../features/social/community'

export type MatchMode = 'discover' | 'birthday'
export type MatchAction = 'like' | 'skip' | 'withdraw'

export interface MatchPreferences {
  enabled: boolean
  birthday_enabled: boolean
  preferred_sign: string | null
  available: boolean
  public_ready: boolean
  birthday_ready: boolean
}
export interface MatchCard {
  profile: ProfileCard
  reason: string
  mutual: boolean
}
export const getMatchPreferences = () => api<MatchPreferences>('/matching/preferences')
export const putMatchPreferences = (input: Pick<MatchPreferences, 'enabled' | 'birthday_enabled' | 'preferred_sign'>) =>
  api<MatchPreferences>('/matching/preferences', { method:'PUT', body:input })
export const leaveMatching = () => api<MatchPreferences>('/matching/preferences', { method: 'DELETE' })
export const getMatches = (mode: MatchMode, saved: boolean, offset = 0, anchor = '') =>
  api<MatchCard[]>(`/matching/${saved ? 'choices?' : 'candidates?mode=' + mode + '&'}limit=12&offset=${offset}`
    + (anchor ? '&anchor=' + encodeURIComponent(anchor) : ''))
export const getMatchPerson = (id: string, mode: MatchMode, saved: boolean) => api<MatchCard>(
  '/matching/candidates/' + encodeURIComponent(id) + '?mode=' + mode + '&saved=' + saved)
export const chooseMatch = (id: string, action: MatchAction, mode: MatchMode) =>
  api<{state:string;mutual:boolean}>('/matching/choices/' + id, { method:'PUT', body:{ action, mode } })
