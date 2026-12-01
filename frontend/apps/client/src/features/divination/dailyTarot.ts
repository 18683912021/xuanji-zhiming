import { computed, shallowRef, watch } from 'vue'
import { apiMessage, identity, live, restoreIdentity } from '../../shared/api'
import { todayActivation, todayClock, todayMoment, zonedDay } from '../calendar/todayClock'
import { localStore } from '../../shared/storage'
import { readings, refreshDailyTarot } from './records'

const inFlight = new Map<string, ReturnType<typeof refreshDailyTarot>>()
export const dailyTarotZone = localStore('daily-tarot-timezone', '')
const timezone = computed(() => dailyTarotZone.state.value || todayClock.value.timezone)
export const dailyTarotDay = computed(() => timezone.value === todayClock.value.timezone
  ? todayClock.value.day : zonedDay(new Date(todayMoment.value), timezone.value))

function fetchOnce(owner: string, day: string, timezone: string) {
  const key = [owner, day, timezone].join('|')
  const pending = inFlight.get(key)
  if (pending) return pending
  const request = refreshDailyTarot(timezone, day).finally(() => inFlight.delete(key))
  inFlight.set(key, request)
  return request
}

export function useDailyTarot(enabled = true) {
  const day = dailyTarotDay
  const loading = shallowRef(live && enabled)
  const error = shallowRef('')
  const retry = shallowRef(0)
  const record = computed(() => (live && !identity.value) ? undefined : readings.state.value.find(
    item => item.kind === 'daily' && item.date === day.value,
  ))
  const daily = computed(() => record.value?.cards?.length ? record.value : undefined)
  const action = computed(() => record.value ? '回看今日牌' : loading.value || error.value ? '打开每日塔罗' : '翻今日牌')

  if (live && enabled) {
    watch([() => identity.value?.id, day, timezone, todayActivation, retry], ([owner, key, zone], _old, onCleanup) => {
      let active = true
      onCleanup(() => { active = false })
      loading.value = true
      error.value = ''
      const request = owner ? fetchOnce(owner, key, zone) : restoreIdentity(false, true)
      void request.catch(cause => { if (active) error.value = apiMessage(cause) }).finally(() => {
        if (active) loading.value = false
      })
    }, { immediate: true })
  }
  return { day, timezone, daily, record, action, loading, error, reload: () => { retry.value++ } }
}
