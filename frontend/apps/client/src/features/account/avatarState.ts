import { computed, shallowRef, watch } from 'vue'
import { api, identity, live, requestId } from '../../shared/api'
import { localStore } from '../../shared/storage'
import { account } from './state'

export interface AvatarState { kind: 'legacy' | 'system' | 'upload'; avatar: string; legacy_id: string; version: number }
const initial: AvatarState = { kind: 'legacy', avatar: 'star', legacy_id: 'star', version: 0 }
export const avatarOwner = computed(() => live ? identity.value && !identity.value.is_guest ? identity.value.id : '' : account.state.value?.identity || '')
export const currentAvatar = shallowRef<AvatarState>({ ...initial })
watch(avatarOwner, () => { currentAvatar.value = { ...initial } }, { flush: 'sync' })
const offlineStore = (owner: string) => localStore<AvatarState>('portrait:' + encodeURIComponent(owner), initial)

export function applyAvatar(owner: string, value: AvatarState) {
  if (owner === avatarOwner.value && value.version >= currentAvatar.value.version) currentAvatar.value = value
}
export async function refreshAvatar() {
  const owner = avatarOwner.value
  if (!owner) return
  const avatar = live ? await api<AvatarState>('/me/avatar') : offlineStore(owner).state.value
  applyAvatar(owner, avatar)
}
export async function chooseAvatar(id: string, version: number, key = requestId()) {
  const owner = avatarOwner.value
  if (!owner) return
  const restore = id === currentAvatar.value.legacy_id
  if (live) {
    applyAvatar(owner, await api<AvatarState>('/me/avatar', { method: 'PUT', body: {
      kind: restore ? 'restore' : 'system', system_id: restore ? null : id, expected_version: version, request_id: key,
    } }))
  } else {
    const next: AvatarState = { ...currentAvatar.value, kind: restore ? 'legacy' : 'system', avatar: id, version: version + 1 }
    if (!offlineStore(owner).write(next)) throw new Error('storage')
    applyAvatar(owner, next)
  }
}
