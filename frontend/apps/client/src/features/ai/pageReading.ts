import { computed } from 'vue'
import { identity, requestId } from '../../shared/api'
import type { FortuneSelection } from '../catalog/remote'
import { performReading } from '../divination/records'

type Result = { summary: string; facts: { label: string; value: string }[] } | { fortune: FortuneSelection }
export function usePageReading(subject: 'fortune' | 'zodiac-pair' | 'mansion', current: () => Result | undefined) {
  const payload = computed(() => {
    const result = current()
    if (!result) return
    if ('fortune' in result) return { subject, ...result.fortune }
    const facts = result.facts.filter(item => item.value.trim()).slice(0, 8)
      .map(item => ({ label: item.label.slice(0, 40), value: item.value.slice(0, 360) }))
    if (!facts.length) return
    return { subject, summary: result.summary.slice(0, 320), facts }
  })
  const contextKey = computed(() => JSON.stringify(payload.value))
  let attempt: { fingerprint: string; key: string } | undefined
  async function prepare() {
    const result = payload.value
    const owner = identity.value
    if (!result || !owner || owner.is_guest) return
    const fingerprint = owner.id + ':' + contextKey.value
    if (attempt?.fingerprint !== fingerprint) attempt = { fingerprint, key: requestId() }
    const record = await performReading('guide', result, attempt.key, undefined, undefined, owner.id)
    if (payload.value === result && identity.value?.id === owner.id) return record.id
  }
  return { contextKey, prepare }
}
