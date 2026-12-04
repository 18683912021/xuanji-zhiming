import { readonly, shallowRef } from 'vue'
import { beijingDay, BEIJING_TIME_ZONE } from '../../shared/beijingTime'

export function zonedDay(now: Date, timezone: string) {
  if (timezone === BEIJING_TIME_ZONE) return beijingDay(now)
  try {
    const parts = new Intl.DateTimeFormat('en-CA', {
      timeZone: timezone, year: 'numeric', month: '2-digit', day: '2-digit',
    }).formatToParts(now)
    return ['year', 'month', 'day'].map(part => parts.find(value => value.type === part)?.value).join('-')
  } catch {
    return beijingDay(now)
  }
}

function readClock() {
  return { day: beijingDay(), timezone: BEIJING_TIME_ZONE }
}

const clock = shallowRef(readClock())
const moment = shallowRef(Date.now())
const activation = shallowRef(0)
export const todayClock = readonly(clock)
export const todayMoment = readonly(moment)
export const todayActivation = readonly(activation)
let timer: ReturnType<typeof setTimeout> | undefined

function updateClock() {
  moment.value = Date.now()
  const value = readClock()
  if (value.day !== clock.value.day || value.timezone !== clock.value.timezone) clock.value = value
}

export function activateToday() {
  updateClock()
  activation.value++
}

export function pauseTodayClock() {
  clearTimeout(timer)
}

export function resumeTodayClock() {
  pauseTodayClock()
  activateToday()
  const tick = () => {
    updateClock()
    timer = setTimeout(tick, 60_040 - Date.now() % 60_000)
  }
  tick()
}
