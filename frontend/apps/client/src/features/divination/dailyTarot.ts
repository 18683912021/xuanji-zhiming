import { computed, onMounted, shallowRef, watch } from 'vue'
import { apiMessage, identity, live, restoreIdentity } from '../../shared/api'
import { todayActivation, todayClock } from '../calendar/todayClock'
import { readings, refreshDailyTarot } from './records'

const inFlight = new Map<string, ReturnType<typeof refreshDailyTarot>>()

function fetchOnce(owner: string, day: string, timezone: string) {
  const key = [owner, day, timezone].join('|')
  const pending = inFlight.get(key)
  if (pending) return pending
  const request = refreshDailyTarot(timezone, day).finally(() => inFlight.delete(key))
  inFlight.set(key, request)
  return request
}

export function useDailyTarot(enabled = true) {
  const checked = shallowRef(!live || !enabled)
  const loading = shallowRef(live && enabled)
  const error = shallowRef('')
  const retry = shallowRef(0)
  const day = computed(() => todayClock.value.day)
  const daily = computed(() => (live && !identity.value) ? undefined : readings.state.value.find(
    item => item.kind === 'daily' && item.date === day.value && Boolean(item.cards?.length),
  ))

  if (live && enabled) {
    watch([() => identity.value?.id, todayClock, todayActivation, retry], ([owner, clock], _old, onCleanup) => {
      let active = true
      onCleanup(() => { active = false })
      loading.value = true
      error.value = ''
      const request = owner ? fetchOnce(owner, clock.day, clock.timezone) : checked.value ? Promise.resolve() : restoreIdentity()
      void request.catch(cause => { if (active) error.value = apiMessage(cause) }).finally(() => {
        if (active) { checked.value = true; loading.value = false }
      })
    }, { immediate: true })
    onMounted(() => { void restoreIdentity() })
  }
  return { day, daily, loading, error, reload: () => { retry.value++ } }
}
