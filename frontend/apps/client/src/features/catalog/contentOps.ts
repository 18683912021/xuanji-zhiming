import { shallowRef, watch, type Ref } from 'vue'
import { api, live, requestId } from '../../shared/api'

export type ContentChannel = 'home' | 'fortune' | 'atlas' | 'report'
export type HomeTask = 'today' | 'tarot' | 'natal'
type Stage = 'exposure' | 'action' | 'result' | 'profile_exit' | 'recovery' | 'failure' | 'return'
type Copy = { revision: number; content: { title: string; text: string; source: string; rule_version: string; asset_version: string } }

export function clientPlatform(): 'h5' | 'mp-weixin' {
  // #ifdef MP-WEIXIN
  return 'mp-weixin'
  // #endif
  // #ifndef MP-WEIXIN
  return 'h5'
  // #endif
}

export function usePublishedCopy(channel: ContentChannel, keys: Readonly<Ref<readonly string[]>>) {
  const revisions = shallowRef<Record<string, Copy>>({})
  watch(() => keys.value.join(','), async (_, __, onCleanup) => {
    let current = true
    onCleanup(() => { current = false })
    if (!live || !keys.value.length) { revisions.value = {}; return }
    const query = keys.value.map(key => 'key=' + encodeURIComponent(key)).join('&')
    try {
      const response = await api<{ items: Record<string, Copy> }>(`/content/placements/${channel}?platform=${clientPlatform()}&${query}`)
      if (current) revisions.value = response.items
    } catch {
      if (current) revisions.value = {}
    }
  }, { immediate: true })
  return revisions
}

const lifetime = 1_800_000
const journeys = new Map<HomeTask, { id: string; start: number; action?: number; stages: Set<Stage> }>()
type EventPayload = { id: string; journey: string; platform: ReturnType<typeof clientPlatform>; task: HomeTask; stage: Stage; elapsed_ms: number }
const pending: EventPayload[] = []
let sending = false

async function flushEvents() {
  if (sending) return
  sending = true
  try {
    while (pending.length) {
      const event = pending[0]!
      await api('/content/home-events', { method: 'POST', anonymous: true, body: event })
      if (pending[0]?.id === event.id) pending.shift()
    }
  } catch { /* The next task event or the next return to the home page retries the queue. */ }
  finally { sending = false }
}

export function recordHomeStage(task: HomeTask, stage: Stage) {
  if (!live) return
  const now = Date.now()
  let journey = journeys.get(task)
  if (stage === 'exposure') {
    if (journey && now - journey.start < lifetime && !journey.stages.has('return')) return
    journey = { id: requestId(), start: now, stages: new Set() }
    journeys.set(task, journey)
  }
  if (!journey || now - journey.start > lifetime || journey.stages.has(stage)) return
  if (stage !== 'exposure' && stage !== 'action' && !journey.stages.has('action')) return
  if (stage === 'result' && journey.stages.has('failure')) recordHomeStage(task, 'recovery')
  if (stage === 'action') journey.action = now
  journey.stages.add(stage)
  const elapsed_ms = Math.max(0, now - (journey.action ?? journey.start))
  pending.push({
    id: requestId(), journey: journey.id, platform: clientPlatform(), task, stage, elapsed_ms,
  })
  if (pending.length > 48) pending.shift()
  void flushEvents()
}

export function finishHomeReturn(task: HomeTask) {
  const journey = journeys.get(task)
  if (!journey?.stages.has('action')) return
  recordHomeStage(task, 'return')
  void flushEvents()
}
