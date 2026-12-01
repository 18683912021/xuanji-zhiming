import { readonly, shallowRef } from 'vue'
import { deviceTimezone } from '../account/birth'
import { dateKey } from '../../shared/storage'

export function zonedDay(now: Date, timezone: string) {
  try {
    const parts = new Intl.DateTimeFormat('en-CA', {
      timeZone: timezone, year: 'numeric', month: '2-digit', day: '2-digit',
    }).formatToParts(now)
    return ['year', 'month', 'day'].map(part => parts.find(value => value.type === part)?.value).join('-')
  } catch {
    if (timezone === 'Asia/Shanghai') return new Date(now.getTime() + 28_800_000).toISOString().slice(0, 10)
    return dateKey(now)
  }
}

function readClock() {
  const timezone = deviceTimezone()
  return { day: zonedDay(new Date(), timezone), timezone }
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
