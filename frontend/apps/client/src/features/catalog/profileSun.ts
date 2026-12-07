import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api, identity, live, restoreIdentity } from '../../shared/api'
import { birthInput } from '../account/birth'
import { defaultProfile, profiles, refreshBirthProfiles } from '../account/state'

export function useProfileSun(enabled: boolean) {
  const sign = ref(''), checking = ref(enabled && live), hasProfile = ref(false), issue = ref('')
  let revision = 0
  async function load() {
    if (!enabled || !live) return
    const stamp = ++revision
    checking.value = true
    sign.value = issue.value = ''
    hasProfile.value = false
    try {
      await restoreIdentity()
      if (stamp !== revision || !identity.value || identity.value.is_guest) return
      await refreshBirthProfiles()
      if (stamp !== revision) return
      const profile = defaultProfile.value
      hasProfile.value = profiles.state.value.length !== 0
      if (!profile) {
        if (hasProfile.value) issue.value = '请设置默认档案，或直接选择想看的星座。'
        return
      }
      const lunar = profile.lunarBirth
      const birth = birthInput(lunar?.date || profile.date, profile.time, profile.timezone,
        lunar ? 'lunar' : 'solar', !!lunar?.leap, profile.occurrence)
      const result = await api<{ signs: string[] }>('/zodiac/sun', { method: 'POST', body: { birth } })
      if (stamp !== revision) return
      if (result.signs.length === 1) sign.value = result.signs[0]!
      else issue.value = '生日接近星座交界。可以先选择星座，或在档案中补出生时刻。'
    } catch {
      if (stamp === revision) issue.value = '暂时无法确认档案的星座，可以手动选择。'
    } finally { if (stamp === revision) checking.value = false }
  }
  onMounted(load)
  onBeforeUnmount(() => revision++)
  watch(() => identity.value?.id, () => { void load() })
  return { sign, checking, hasProfile, issue }
}
