import { identity, live } from '../../shared/api'
import { back, destination, go, urlFor, type Destination, type Query } from '../../shared/navigation'
import { makeId } from '../../shared/storage'
import { reportPreviewContext } from '../ai/reportThemes'

const viewNames: Record<string, string> = {
  mbti: '四维测验', personal: '个人运势', astro: '本命盘', transit: '西洋星盘', advanced: '进阶星盘', match: '双人比较', 'match-astro': '双人比较',
  bazi: '八字命盘', 'match-bazi': '八字合盘', cycles: '大运流年', ziwei: '紫微盘', mansion: '星宿',
}
function taskName(view?: string) {
  return view && Object.prototype.hasOwnProperty.call(viewNames, view) ? viewNames[view] : undefined
}
export type ProfileSlot = 'first' | 'second'
type EditorOptions = { field?: 'clock' | 'place'; useExisting?: boolean }
let active: { key: string; owner?: string; page: ReturnType<typeof getCurrentPages>[number]; apply: (id: string) => void } | undefined

function returnContext(query: Query): Query {
  const { chapter, year, cycle, topic, from, scene, firstSign, secondSign, method, mode, date, timezone, period, event, tab, daily, zodiac, house, orb, extras, node } = query
  return { ...reportPreviewContext(query), chapter, year, cycle, topic, from, scene, firstSign, secondSign,
    method: query.returnView === 'advanced' ? method : undefined, mode: query.returnView === 'mansion' ? mode : undefined,
    date, timezone, period, event, tab, daily, zodiac, house, orb, extras, node,
    ...(['astro', 'match', 'match-astro', 'advanced'].includes(query.returnView || '') ? { planet: query.planet, pane: query.pane, table: query.table, labels: query.labels } : {}),
    ...(query.returnView === 'advanced' ? { originFirst: query.originFirst } : {}),
    ...(query.returnView === 'ziwei' ? { palace: query.palace, ziweiBoundary: query.ziweiBoundary, ziweiLeap: query.ziweiLeap } : {}),
    ...(query.returnView === 'mansion' ? {
      mansionMethod: query.mansionMethod, direction: query.direction, birthDate: query.birthDate, calendarView: query.calendarView,
    } : {}),
    ...(['match', 'match-astro'].includes(query.returnView || '') ? {
      originFirst: query.originFirst, originNatal: query.originNatal, natalA: query.natalA, natalB: query.natalB,
      pairMode: query.pairMode, pairGroup: query.pairGroup, candidateSign: query.candidateSign,
    } : {}) }
}

export function profileReturnFields(query: Query): Query {
  const { profileFlow, returnView, returnFirst, returnSecond, returnSlot, returnMember, returnSample, members, profileField, useExisting } = query
  if (!taskName(returnView)) return {}
  return { ...returnContext(query), profileFlow, returnView, returnFirst, returnSecond, returnSlot, returnMember, members,
    returnSample: ['1', 'rat', 'ox'].includes(returnSample || '') ? returnSample : undefined,
    profileField: profileField === 'clock' || profileField === 'place' ? profileField : undefined,
    useExisting: useExisting === '1' ? '1' : undefined }
}

export function profileTaskLabel(query: Query) {
  const name = taskName(query.returnView)
  if (!name) return ''
  const pair = query.returnSecond || query.returnSlot === 'second' || query.method === 'composite'
    || ['match', 'match-astro', 'match-bazi'].includes(query.returnView!) || query.chapter === 'relations'
  const member = query.returnMember === '0' ? '成员 A' : query.returnMember === '1' ? '成员 B'
    : query.returnMember ? '第 ' + (Number(query.returnMember) + 1) + ' 位成员' : pair ? (query.returnSlot === 'second' ? '成员 B' : '成员 A') : ''
  return [name, member].filter(Boolean).join(' · ')
}

export function openChartProfileEditor(target: Destination, slot: ProfileSlot, apply: (id: string) => void, id?: string, member?: number, options: EditorOptions = {}) {
  const page = getCurrentPages().at(-1)
  const key = makeId()
  if (page) active = { key, page, apply, owner: identity.value?.is_guest ? undefined : identity.value?.id }
  const fields = profileReturnFields({
    ...target.query, profileFlow: key, returnView: target.view, returnSample: target.query?.sample,
    returnFirst: target.query?.id, returnSecond: target.query?.second, returnSlot: slot, returnMember: member?.toString(),
    profileField: options.field, useExisting: options.useExisting ? '1' : undefined,
  })
  if (live && (!identity.value || identity.value.is_guest)) {
    return go(destination('login', undefined, { ...fields, id, nextView: 'profile-edit' }))
  }
  return go(destination('account', 'profile-edit', { ...fields, id }))
}

export function accountProfileOrigin(query: Query) {
  if (query.profileOrigin === 'profiles') return destination('account', 'profiles')
  if (query.profileOrigin === 'profile' && query.id) return destination('account', 'profile', { id: query.id })
}

export function returnToAccountProfiles(query: Query) {
  const target = accountProfileOrigin(query)
  if (!target) return
  const previous = getCurrentPages().at(-2) as { route?: string; options?: Query } | undefined
  if (previous?.route === 'pages/account/index' && previous.options?.view === target.view
      && (!target.query?.id || previous.options?.id === target.query.id)) return back(target)
  return go(target, 'replace')
}

export function chartAfterProfile(query: Query, id?: string) {
  const fields = profileReturnFields(query)
  if (!fields.returnView) return
  const { chapter, members, returnFirst, returnSecond, returnSlot, returnMember } = fields
  let selected = members
  if (id && members !== undefined) {
    if (chapter === 'relations') {
      const slots = members.split(/[,~]/)
      if (returnMember && /^[0-5]$/.test(returnMember)) slots[Number(returnMember)] = id
      else if (!slots.includes(id)) slots.push(id)
      selected = slots.join('~')
    } else selected = id
  }
  if (fields.returnView === 'mbti') return destination('divination', 'mbti', { ...returnContext(fields), resume: '1', id: id || returnFirst })
  return destination(fields.returnView === 'personal' ? 'today' : 'charts', fields.returnView, {
    ...returnContext(fields), sample: id ? undefined : fields.returnSample,
    id: returnSlot === 'second' ? returnFirst : id || returnFirst,
    second: returnSlot === 'second' ? id || returnSecond : returnSecond, members: selected,
    natalA: returnSlot !== 'second' && id ? undefined : fields.natalA,
    natalB: returnSlot === 'second' && id ? undefined : fields.natalB,
  })
}

// H5 keeps this page instance and its draft/scroll on back. Replace its history URL
// as well, so a reload opens the same person and settings without replaying the editor.
export function syncProfileLocation(target: Destination) {
  // #ifdef H5
  const url = urlFor(target)
  const current = new URL(location.hash.slice(1) || '/', location.origin)
  if (current.pathname === url.split('?')[0] && current.searchParams.get('view') === target.view) {
    getApp().$router.options.history.replace(url)
  }
  // #endif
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
    if (id || deleted) {
      flow.apply(id || '')
      // #ifdef H5
      const off = getApp().$router.afterEach(() => { off(); syncProfileLocation(target) })
      // #endif
    }
    return back(target)
  }
  return go(target, 'replace')
}
