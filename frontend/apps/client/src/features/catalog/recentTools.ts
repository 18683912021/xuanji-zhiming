import { computed } from 'vue'
import { accountStore } from '../../shared/api'
import type { Destination } from '../../shared/navigation'
import { catalogDestinationKey, catalogTool } from './search'
import { tools } from './tools'

// Store only catalog entries. A profile, reading ID or search phrase never becomes a shortcut.
const visits = accountStore<string[]>('recent-tools', [])
export const recentTools = computed(() => visits.state.value.flatMap(key => {
  const tool = tools.find(item => catalogDestinationKey(item.to) === key)
  return tool ? [tool] : []
}))

export function rememberTool(to: Destination) {
  const tool = catalogTool(to)
  if (!tool) return
  const key = catalogDestinationKey(tool.to)
  if (visits.state.value[0] !== key) visits.write([key, ...visits.state.value.filter(item => item !== key)].slice(0, 4))
}
