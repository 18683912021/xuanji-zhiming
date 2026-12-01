import { identity, live } from '../../shared/api'
import { back, destination, go, type Destination, type Query } from '../../shared/navigation'
import { makeId } from '../../shared/storage'

const chartViews = new Set(['bazi', 'match-bazi', 'cycles', 'astro', 'match-astro', 'match', 'ziwei', 'mansion', 'advanced'])
let active: { key: string; page: ReturnType<typeof getCurrentPages>[number]; apply: (id: string) => void } | undefined

export function profileReturnFields(query: Query): Query {
  const { profileFlow, returnView, returnFirst, returnSecond, returnSlot, chapter, year, topic, scene, members, method, mode, date, timezone, period, tab, daily, zodiac, house, orb, extras } = query
  if (returnView === 'personal') return { profileFlow, returnView, returnFirst, date, timezone, period }
  if (!returnView || !chartViews.has(returnView)) return {}
  return { profileFlow, returnView, returnFirst, returnSecond, returnSlot, chapter, year, topic, scene, members,
    method: returnView === 'advanced' ? method : undefined, mode: returnView === 'mansion' ? mode : undefined, date, timezone, tab, daily, zodiac, house, orb, extras }
}

export function openChartProfileEditor(target: Destination, slot: 'first' | 'second', apply: (id: string) => void, id?: string) {
  const page = getCurrentPages().at(-1)
  const key = makeId()
  if (page) active = { key, page, apply }
  const fields = profileReturnFields({
    ...target.query, profileFlow: key, returnView: target.view,
    returnFirst: target.query?.id, returnSecond: target.query?.second, returnSlot: slot,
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
    id: id || fields.returnFirst, date: fields.date, timezone: fields.timezone, period: fields.period,
  })
  const { chapter, year, topic, scene, members, method, mode, date, timezone, tab, daily, zodiac, house, orb, extras, returnFirst, returnSecond, returnSlot } = fields
  const selected = id && members !== undefined
    ? chapter === 'relations' ? [...new Set([...members.split('~').filter(Boolean), id])].join('~') : id
    : members
  return destination('charts', fields.returnView, {
    id: returnSlot === 'second' ? returnFirst : id || returnFirst,
    second: returnSlot === 'second' ? id || returnSecond : returnSecond,
    chapter, year, topic, scene, method, mode, date, timezone, tab, daily, zodiac, house, orb, extras, members: selected,
  })
}

export function returnFromProfileEditor(query: Query, id?: string) {
  const target = chartAfterProfile(query, id)
  if (!target) return
  const flow = active?.key === query.profileFlow ? active : undefined
  if (flow) active = undefined
  if (flow && getCurrentPages().at(-2) === flow.page) {
    if (id) flow.apply(id)
    return back(target)
  }
  return go(target, 'replace')
}
