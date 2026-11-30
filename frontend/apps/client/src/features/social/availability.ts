import { shallowRef } from 'vue'
import { api, live } from '../../shared/api'

export const matchingAvailable = shallowRef(false)
let pending: Promise<void> | undefined

export async function refreshMatchingAvailability() {
  if (!live) return
  if (!pending) {
    pending = api<{ available: boolean }>('/matching/status').then((status) => {
      matchingAvailable.value = status.available
    }).catch(() => {
      matchingAvailable.value = false
    }).finally(() => { pending = undefined })
  }
  await pending
}
