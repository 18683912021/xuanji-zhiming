import { ref } from 'vue'
import { accountStore } from '../../shared/api'
import { preferences } from '../account/state'
import { events, eventDay, happensOn } from './events'

type Delivery = 'supported' | 'granted' | 'denied' | 'unavailable' | 'failed'
export const reminderDelivery = ref<Delivery>('unavailable')
type DeliveryLog = { day: string; at: string; outcome: 'system' | 'in_app' | 'denied' | 'failed' }
export const reminderLog = accountStore<Record<string, DeliveryLog>>('calendar-reminder-log', {})

export function readReminderPermission() {
  // #ifdef H5
  if (reminderDelivery.value === 'failed') return
  if (typeof Notification === 'undefined' || !window.isSecureContext) return
  reminderDelivery.value = Notification.permission === 'default' ? 'supported' : Notification.permission
  // #endif
}

export async function requestCalendarPermission() {
  readReminderPermission()
  // #ifdef H5
  if (reminderDelivery.value === 'supported') {
    try {
      await Notification.requestPermission()
      readReminderPermission()
    } catch {
      reminderDelivery.value = 'failed'
    }
  }
  // #endif
}

export function checkEventReminders() {
  if (!preferences.state.value.reminders) return
  const due = events.state.value.flatMap(event => {
    if (!event.reminder) return []
    const day = eventDay(event.timezone)
    return happensOn(event, day) && reminderLog.state.value[event.id]?.day !== day ? [{ id: event.id, day }] : []
  })
  if (!due.length) return
  const title = '今天有 ' + due.length + ' 条私人事件'
  readReminderPermission()
  let sent = false
  // #ifdef H5
  if (reminderDelivery.value === 'granted') {
    try {
      new Notification('命盘说-万象有解', { body: title })
      sent = true
    } catch {
      reminderDelivery.value = 'failed'
    }
  }
  // #endif
  if (!sent) uni.showToast({ title, icon: 'none' })
  const outcome = sent ? 'system' : reminderDelivery.value === 'denied' ? 'denied'
    : reminderDelivery.value === 'failed' ? 'failed' : 'in_app'
  const at = new Date().toISOString()
  reminderLog.write({
    ...reminderLog.state.value, ...Object.fromEntries(due.map(item => [item.id, { day: item.day, at, outcome }])),
  })
}
