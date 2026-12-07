import { computed, shallowRef, watch, type Ref } from 'vue'
import { go } from '../../shared/navigation'
import { personalDayTarget } from '../charts/personalDaily'
import { todayClock } from './todayClock'
import { defaultProfile, preferences } from '../account/state'
import { signs } from '../catalog/zodiac'
import { useProfileSun } from '../catalog/profileSun'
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
    if (sign.value && (choice.value?.day === day.value || choice.value?.manual)) return
    chooseSign(signs[Math.floor(Math.random() * signs.length)]!.id, false)
  }, { immediate: true })

  return { sign, manual: computed(() => !!choice.value?.manual), chooseSign }
}

export function useTodaySubject() {
  const profileSun = useProfileSun(true)
  const day = computed(() => todayClock.value.day)
  const allowRandom = computed(() => !profileSun.hasProfile.value && !profileSun.issue.value && !profileSun.checking.value)
  const publicSign = usePublicHomeSign(day, allowRandom)
  const chosen = shallowRef('')
  watch([() => identity.value?.id, () => defaultProfile.value?.id], () => { chosen.value = '' })
  const sign = computed(() => signs.find(item => item.id === (chosen.value || profileSun.sign.value)) || publicSign.sign.value)
  const personal = computed(() => preferences.state.value.fortuneMode !== 'sign' && Boolean(defaultProfile.value))
  const subject = computed(() => personal.value ? '我的行运 · ' + defaultProfile.value?.name : sign.value?.name || '星座运势')

  function chooseSign(value: string) {
    chosen.value = value
    publicSign.chooseSign(value)
    preferences.write({ ...preferences.state.value, sign: value, fortuneMode: 'sign' })
  }

  function togglePersonal() {
    if (!defaultProfile.value) return go(personalDayTarget(todayClock.value.day, todayClock.value.timezone))
    preferences.write({ ...preferences.state.value, fortuneMode: personal.value ? 'sign' : 'personal' })
  }

  return { sign, personal, subject, chooseSign, togglePersonal, signChecking: profileSun.checking, signIssue: profileSun.issue }
}
