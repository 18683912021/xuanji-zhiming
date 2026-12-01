import { accountStore, api, identity, live } from '../../shared/api'
import { officialRoles, privateRoles, syncedRoles, type Role } from './state'

export interface RoleProfile {
  name: string
  domain: string
  avatar: string
  opening: string
  expertise: string
  questions: string[]
}

export interface RoleSnapshot extends RoleProfile {
  id: string
  version: number
}

export const privateRoleDrafts = accountStore<Record<string, {
  profile: RoleProfile; questions: string; step: number; version?: number; key: string
}>>('private-role-drafts', {})

export function projectRole(item: RoleSnapshot): Role {
  const domain = officialRoles.find(role => role.id === item.domain)!
  return {
    id: item.id, version: item.version, privateRole: true, name: item.name,
    domain: item.domain, portrait: item.avatar, glyph: officialRoles.find(role => role.id === item.avatar)?.glyph || domain.glyph,
    opening: item.opening, specialty: item.expertise, questions: item.questions,
  }
}

export function roleProfile(item?: Role): RoleProfile {
  const original = officialRoles.find(role => role.id === item?.domain || role.specialty === item?.specialty)
  const domain = original?.id || 'astrologer'
  return {
    name: item?.name || '', domain, avatar: item?.portrait || domain,
    opening: item?.opening || '', expertise: item?.specialty || '', questions: item?.questions || [],
  }
}

export async function refreshPrivateRoles() {
  const owner = identity.value
  if (!live || !owner || owner.is_guest) return
  const rows = await api<RoleSnapshot[]>('/ai/private-roles')
  if (identity.value?.id === owner.id) syncedRoles.write(rows.map(projectRole))
}

export async function savePrivateRole(profile: RoleProfile, id: string | undefined, key: string, version?: number) {
  const owner = identity.value?.id
  const updated = live
    ? projectRole(await api<RoleSnapshot>('/ai/private-roles' + (id ? '/' + id + (version ? '?version=' + version : '') : ''), {
      method: id ? 'PUT' : 'POST', body: profile, key,
    }))
    : projectRole({ ...profile, id: id || key, version: 1 })
  if (live && owner !== identity.value?.id) return
  const store = live ? syncedRoles : privateRoles
  store.write([updated, ...store.state.value.filter(item => item.id !== updated.id)])
  return updated
}

export async function removePrivateRole(id: string) {
  const owner = identity.value?.id
  if (live) await api('/ai/private-roles/' + id, { method: 'DELETE' })
  if (live && owner !== identity.value?.id) return
  const store = live ? syncedRoles : privateRoles
  store.write(store.state.value.filter(item => item.id !== id))
}
