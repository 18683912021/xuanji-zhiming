import { computed } from 'vue'
import { go, destination } from '../../shared/navigation'
import { defaultProfile, preferences } from '../account/state'
import { signById, signs } from '../catalog/zodiac'

export const todaySignOptions = signs.map(({ id, name }) => ({ value: id, label: name }))

export function useTodaySubject() {
  const sign = computed(() => signById(preferences.state.value.sign))
  const personal = computed(() => preferences.state.value.fortuneMode === 'personal' && Boolean(defaultProfile.value))

  function chooseSign(value: string) {
    preferences.write({ ...preferences.state.value, sign: value, fortuneMode: 'sign' })
  }

  function togglePersonal() {
    if (!defaultProfile.value) return go(destination('today', 'personal'))
    preferences.write({ ...preferences.state.value, fortuneMode: personal.value ? 'sign' : 'personal' })
  }

  return { sign, personal, chooseSign, togglePersonal }
}
