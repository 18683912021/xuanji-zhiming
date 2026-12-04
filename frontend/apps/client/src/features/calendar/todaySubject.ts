import { computed, shallowRef, watch, type Ref } from 'vue'
import { go } from '../../shared/navigation'
import { personalDayTarget } from '../charts/personalDaily'
import { todayClock } from './todayClock'
import { defaultProfile, preferences } from '../account/state'
import { signById, signs } from '../catalog/zodiac'
import { accountStore, identity } from '../../shared/api'

export const todaySignOptions = signs.map(({ id, name }) => ({ value: id, label: name }))

const homeChoice = accountStore<{ day: string; id: string; manual: boolean } | null>('home-public-sign', null)

export function usePublicHomeSign(day: Readonly<Ref<string>>, enabled: Readonly<Ref<boolean>>) {
  const choice = shallowRef(homeChoice.state.value)
  const sign = computed(() => enabled.value ? signs.find(item => item.id === choice.value?.id) : undefined)

  function chooseSign(id: string, manual = true) {
    if (!enabled.value || !signs.some(item => item.id === id)) return
    choice.value = { day: day.value, id, manual }
    homeChoice.write(choice.value)
  }

  watch([enabled, day, () => identity.value?.id], ([active]) => {
    if (!active) return
    choice.value = homeChoice.state.value
    if (choice.value?.day === day.value && sign.value) return
    chooseSign(signs[Math.floor(Math.random() * signs.length)]!.id, false)
  }, { immediate: true })

  return { sign, manual: computed(() => !!choice.value?.manual), chooseSign }
}

export function useTodaySubject() {
  const sign = computed(() => signById(preferences.state.value.sign))
  const personal = computed(() => preferences.state.value.fortuneMode !== 'sign' && Boolean(defaultProfile.value))
  const subject = computed(() => personal.value ? '我的行运 · ' + defaultProfile.value?.name : sign.value.name)

  function chooseSign(value: string) {
    preferences.write({ ...preferences.state.value, sign: value, fortuneMode: 'sign' })
  }

  function togglePersonal() {
    if (!defaultProfile.value) return go(personalDayTarget(todayClock.value.day, todayClock.value.timezone))
    preferences.write({ ...preferences.state.value, fortuneMode: personal.value ? 'sign' : 'personal' })
  }

  return { sign, personal, subject, chooseSign, togglePersonal }
}
