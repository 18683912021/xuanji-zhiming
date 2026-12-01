import { identity, live } from '../../shared/api'
import { back, destination, go, type Destination, type Query } from '../../shared/navigation'
import { makeId } from '../../shared/storage'
import { reportPreviewContext } from '../ai/reportThemes'

const chartViews = new Set(['bazi', 'match-bazi', 'cycles', 'astro', 'transit', 'match-astro', 'match', 'ziwei', 'mansion', 'advanced'])
let active: { key: string; owner?: string; page: ReturnType<typeof getCurrentPages>[number]; apply: (id: string) => void } | undefined

export function profileReturnFields(query: Query): Query {
  const { profileFlow, returnView, returnFirst, returnSecond, returnSlot, returnMember, chapter, year, cycle, topic, from, scene, members, method, mode, date, timezone, period, event, tab, daily, zodiac, house, orb, extras } = query
  if (returnView === 'personal') return { profileFlow, returnView, returnFirst, date, timezone, period, event }
  if (!returnView || !chartViews.has(returnView)) return {}
  return { ...reportPreviewContext(query), profileFlow, returnView, returnFirst, returnSecond, returnSlot, returnMember, chapter, year, cycle, topic, from, scene, members,
    method: returnView === 'advanced' ? method : undefined, mode: returnView === 'mansion' ? mode : undefined, date, timezone, tab, daily, zodiac, house, orb, extras }
}

export function openChartProfileEditor(target: Destination, slot: 'first' | 'second', apply: (id: string) => void, id?: string, member?: number) {
  const page = getCurrentPages().at(-1)
  const key = makeId()
  if (page) active = { key, page, apply, owner: identity.value?.is_guest ? undefined : identity.value?.id }
  const fields = profileReturnFields({
    ...target.query, profileFlow: key, returnView: target.view,
    returnFirst: target.query?.id, returnSecond: target.query?.second, returnSlot: slot, returnMember: member?.toString(),
  })
  if (live && (!identity.value || identity.value.is_guest)) {
    return go(destination('login', undefined, { ...fields, id, nextView: 'profile-edit' }))
  }
  return go(destination('account', 'profile-edit', { ...fields, id }))
}

export function chartAfterProfile(query: Query, id?: string) {
  const fields = profileReturnFields(query)
  if (!fields.returnView) return
  if (fields.returnView === 'personal') return destination('today', 'personal', {
    id: id || fields.returnFirst, date: fields.date, timezone: fields.timezone, period: fields.period, event: fields.event,
  })
  const { chapter, year, cycle, topic, from, scene, members, method, mode, date, timezone, tab, daily, zodiac, house, orb, extras, returnFirst, returnSecond, returnSlot, returnMember } = fields
  let selected = members
  if (id && members !== undefined) {
    if (chapter === 'relations') {
      const slots = members.split(/[,~]/)
      if (returnMember && /^[0-5]$/.test(returnMember)) slots[Number(returnMember)] = id
      else if (!slots.includes(id)) slots.push(id)
      selected = slots.join('~')
    } else selected = id
  }
  return destination('charts', fields.returnView, {
    ...reportPreviewContext(fields),
    id: returnSlot === 'second' ? returnFirst : id || returnFirst,
    second: returnSlot === 'second' ? id || returnSecond : returnSecond,
    chapter, year, cycle, topic, from, scene, method, mode, date, timezone, tab, daily, zodiac, house, orb, extras, members: selected,
  })
}

export function returnFromProfileEditor(query: Query, id?: string, deleted?: string) {
  const original = deleted ? { ...query,
    returnFirst: query.returnFirst === deleted ? undefined : query.returnFirst,
    returnSecond: query.returnSecond === deleted ? undefined : query.returnSecond,
    members: query.members?.split(/[,~]/).map(member => member === deleted ? '' : member).join('~'),
  } : query
  const target = chartAfterProfile(original, id)
  if (!target) return
  const flow = active?.key === query.profileFlow ? active : undefined
  if (flow) active = undefined
  if (flow && (!flow.owner || flow.owner === identity.value?.id) && getCurrentPages().at(-2) === flow.page) {
    if (id || deleted) flow.apply(id || '')
    return back(target)
  }
  return go(target, 'replace')
}
