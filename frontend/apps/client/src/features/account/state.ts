import { computed, shallowRef, watch } from 'vue'
import { ApiError, accountStore, api, apiMessage, identity, live, signOut, type Identity } from '../../shared/api'
import { toast } from '../../shared/navigation'
import { birthInput } from './birth'
import { lunarDateToSolar } from '../charts/bazi'
import { chartBirthInput, chartSite, type ChartBirth, type PlaceSource } from '../charts/chartBirth'
import { dateKey, localStore, makeId, readStorage } from '../../shared/storage'

export interface Account {
  nickname: string
  identity: string
  bio: string
  birth: string
  mbti: string
  publicBirthday: boolean
  publicSign: boolean
  publicMbti: boolean
  theme: string
}
export interface BirthProfile {
  id: string
  name: string
  relation: string
  gender: string
  date: string
  time: string
  approximateTime?: string
  city: string
  timezone: string
  occurrence?: string
  lunarBirth?: { date: string; leap: boolean }
  isDefault?: boolean
  longitude?: number
  latitude?: number
  placeSource?: PlaceSource
  currentCity: string
}
export interface JournalEntry {
  id: string
  title: string
  content: string
  updated: string
  date: string
  sourceId?: string
  orphanedSource?: boolean
}
export { favorites, toggleFavorite } from './favorites'
export interface SharedItem {
  id: string
  title: string
  summary: string
  createdAt: string
  online?: boolean
  expiresAt?: string
  state?: 'active' | 'expired' | 'revoked'
}
export interface Feedback {
  id: string
  category: string
  text: string
  createdAt: string
}

export const profileExamples: BirthProfile[] = [
  {
    id: 'sample-lin',
    name: '林晚',
    relation: '示例',
    gender: '女',
    date: '1996-10-12',
    time: '09:30',
    city: '杭州',
    timezone: 'Asia/Shanghai',
    currentCity: '',
  },
  {
    id: 'sample-mu',
    name: '顾宁',
    relation: '示例',
    gender: '男',
    date: '1995-02-04',
    time: '14:15',
    city: '成都',
    timezone: 'Asia/Shanghai',
    currentCity: '',
  },
]
const demoAccount = localStore<Account | null>('account', null)

function projectAccount(user: Identity): Account {
  const details = user.details || {}
  return {
    nickname: user.display_name,
    identity: user.email || user.username || '',
    bio: String(details.bio || ''),
    birth: String(details.birth || ''),
    mbti: String(details.mbti || ''),
    publicBirthday: Boolean(details.public_birthday),
    publicSign: Boolean(details.public_sign),
    publicMbti: Boolean(details.public_mbti),
    theme: String(details.theme || '紫宸夜'),
  }
}

export const account = {
  state: computed(() => live
    ? identity.value && !identity.value.is_guest ? projectAccount(identity.value) : null
    : demoAccount.state.value),
}
function localProfiles() {
  const owner = () => demoAccount.state.value?.identity || ''
  const key = () => 'demo-profiles:' + encodeURIComponent(owner())
  let store = localStore<BirthProfile[]>(key(), [])
  // Before account-scoped demo storage the active device used a single list.
  const legacy = readStorage<BirthProfile[]>('xuanji:client:profiles', [])
  if (legacy.length && !store.state.value.length) {
    if (!legacy.some(profile => profile.isDefault)) legacy[0] = { ...legacy[0]!, isDefault: true }
    if (store.write(legacy)) uni.removeStorageSync('xuanji:client:profiles')
  }
  const state = shallowRef(store.state.value)
  watch(owner, () => {
    store = localStore<BirthProfile[]>(key(), [])
    state.value = store.state.value
  }, { flush: 'sync' })
  return { state, write(value: BirthProfile[]) {
    if (!store.write(value)) return false
    state.value = value
    return true
  } }
}
const profileStore = live ? accountStore<BirthProfile[]>('profiles', []) : localProfiles()
function readStoredProfile(item: BirthProfile): BirthProfile {
  if (item.time != null && item.city != null && item.currentCity != null && item.timezone && item.relation && item.gender) return item
  return { ...item, time: item.time || '', city: item.city || '', currentCity: item.currentCity || '',
    timezone: item.timezone || 'Asia/Shanghai', relation: item.relation || '本人', gender: item.gender || '暂不填写' }
}
export const profiles = { state: computed(() => profileStore.state.value.map(readStoredProfile)), write: profileStore.write }
const legacyJournal = readStorage<Omit<JournalEntry, 'date'>[]>('xuanji:mini:journal:v1', [])
export const journal = accountStore<JournalEntry[]>(
  'journal',
  (live || !Array.isArray(legacyJournal) ? [] : legacyJournal).map((entry) => {
    const parts = entry.updated.match(/(\d{4}) 年 (\d+) 月 (\d+) 日/)
    return {
      ...entry,
      date: parts
        ? parts
            .slice(1)
            .map((part) => part.padStart(2, '0'))
            .join('-')
        : dateKey(),
    }
  }),
)
export const shares = accountStore<SharedItem[]>('shares', [])
export const feedback = accountStore<Feedback[]>('feedback', [])
export const preferences = localStore('preferences', {
  sign: 'aries',
  fortuneMode: 'auto',
  reminders: true,
  messages: true,
  reducedMotion: false,
})
export const defaultProfile = computed(() => profiles.state.value.find((item) => item.isDefault))
export function profileGender(profile: BirthProfile) {
  return !profile.gender || profile.gender === '暂不填写' ? '未填写' : profile.gender
}
export const savedProfiles = computed(() => {
  const preferred = defaultProfile.value
  return preferred ? [preferred, ...profiles.state.value.filter((item) => item !== preferred)] : profiles.state.value
})

export function login(identity: string) {
  const nickname = identity.trim().split('@')[0]!.slice(0, 16)
  const existing = readStorage<Account | null>('xuanji:client:last-account', null)
  return demoAccount.write(
    existing?.identity === identity
      ? existing
      : {
          nickname,
          identity,
          bio: '',
          birth: '',
          mbti: '',
          publicBirthday: false,
          publicSign: false,
          publicMbti: false,
          theme: '紫宸夜',
        },
  )
}

export async function updateAccount(changes: Partial<Account>) {
  if (!account.state.value) return false
  const value = { ...account.state.value, ...changes }
  if (!live) return demoAccount.write(value)
  try {
    identity.value = await api<Identity>('/me', {
      method: 'PUT', body: {
        display_name: value.nickname,
        details: {
          birth: value.birth || null, bio: value.bio, mbti: value.mbti, theme: value.theme,
          public_birthday: value.publicBirthday, public_sign: value.publicSign, public_mbti: value.publicMbti,
        },
      },
    })
    return true
  } catch (error) {
    toast(apiMessage(error))
    return false
  }
}

export async function logoutAccount() {
  if (live) await signOut()
  else demoAccount.write(null)
}

export function clearDemoAccount() {
  if (live) return
  uni.removeStorageSync('xuanji:client:last-account')
  demoAccount.write(null)
}

interface ApiProfile {
  id: string
  name: string
  is_default: boolean
  birth: {
    year: number; month: number; day: number; birth_time: string | null; timezone: string; fold?: 0 | 1 | null
    calendar?: 'solar' | 'lunar'; leap_month?: boolean
  }
  details: {
    relation?: string; gender?: string; city?: string; current_city?: string; longitude?: number | null
    latitude?: number | null; place_source?: PlaceSource | null
    time_precision?: 'minute' | 'second' | null
    approximate_time?: string | null
  }
}

function profileFromApi(value: ApiProfile): BirthProfile {
  const { birth } = value
  const details = value.details || {}
  const date = [birth.year, birth.month, birth.day].map((part) => String(part).padStart(2, '0')).join('-')
  const lunarBirth = birth.calendar === 'lunar' ? { date, leap: Boolean(birth.leap_month) } : undefined
  const clock = birth.birth_time || ''
  const minuteOnly = details.time_precision === 'minute' || (!details.time_precision && clock.endsWith(':00'))
  return {
    id: value.id, name: value.name, relation: details.relation || '本人',
    gender: details.gender || '暂不填写', city: details.city || '',
    currentCity: details.current_city || '', timezone: birth.timezone || 'Asia/Shanghai',
    occurrence: birth.fold == null ? '' : String(birth.fold),
    time: clock.slice(0, minuteOnly ? 5 : 8),
    approximateTime: details.approximate_time || undefined,
    date: lunarBirth ? lunarDateToSolar(lunarBirth.date, lunarBirth.leap) : date,
    lunarBirth,
    isDefault: value.is_default,
    longitude: details.longitude ?? undefined, latitude: details.latitude ?? undefined,
    placeSource: details.place_source ?? undefined,
  }
}

interface ApiJournal {
  entry_date: string
  title: string
  body: string
  reading_id: string | null
  source_was_linked?: boolean
  updated_at: string
}

function journalFromApi(value: ApiJournal): JournalEntry {
  return {
    id: value.entry_date, date: value.entry_date, title: value.title, content: value.body,
    sourceId: value.reading_id || undefined, orphanedSource: Boolean(value.source_was_linked && !value.reading_id), updated: value.updated_at,
  }
}

export async function refreshPersonal() {
  const user = identity.value
  if (!live || !user || user.is_guest) return
  const [, journalResult] = await Promise.allSettled([
    refreshBirthProfiles(),
    api<ApiJournal[]>('/me/journal?limit=100'),
  ])
  if (identity.value?.id !== user.id) return
  if (journalResult.status === 'fulfilled') journal.write(journalResult.value.map(journalFromApi))
}

let profileRequest: { owner: string; pending: Promise<void> } | undefined

export async function refreshBirthProfiles() {
  const user = identity.value
  if (!live || !user || user.is_guest) return
  if (profileRequest?.owner === user.id) return profileRequest.pending
  const pending = api<ApiProfile[]>('/me/profiles?limit=100').then((values) => {
    if (identity.value?.id !== user.id || profileRequest?.pending !== pending) return
    if (!profiles.write(values.map(profileFromApi))) throw new Error('档案未同步到本机，请刷新后重试。')
  }).finally(() => {
    if (profileRequest?.pending === pending) profileRequest = undefined
  })
  profileRequest = { owner: user.id, pending }
  return pending
}

export async function fetchBirthProfile(id: string) {
  return profileFromApi(await api<ApiProfile>('/me/profiles/' + encodeURIComponent(id)))
}

export async function saveBirthProfile(profile: BirthProfile) {
  const owner = identity.value?.id
  let item = { ...profile, id: profile.id || makeId(), isDefault: Boolean(profile.isDefault || !profiles.state.value.length) }
  if (live) {
    const lunar = profile.lunarBirth
    const preserveLunar = lunar && lunarDateToSolar(lunar.date, lunar.leap) === profile.date
    const result = await api<ApiProfile>(profile.id ? '/me/profiles/' + profile.id : '/me/profiles', {
      method: profile.id ? 'PUT' : 'POST',
      body: {
        name: profile.name,
        birth: birthInput(
          preserveLunar ? lunar.date : profile.date, profile.time, profile.timezone,
          preserveLunar ? 'lunar' : 'solar', preserveLunar ? lunar.leap : false, profile.occurrence,
        ),
        details: { relation: profile.relation, gender: profile.gender, city: profile.city,
          current_city: profile.currentCity, longitude: profile.longitude, latitude: profile.latitude, place_source: profile.placeSource,
          approximate_time: profile.approximateTime || null,
          time_precision: profile.time ? (profile.time.length > 5 ? 'second' : 'minute') : undefined },
      },
    })
    item = { ...profileFromApi(result), isDefault: result.is_default }
  }
  if (!live || identity.value?.id === owner) {
    profileRequest = undefined
    const records = profiles.state.value
    if (!profiles.write(records.some(existing => existing.id === item.id)
      ? records.map(existing => existing.id === item.id ? item : existing)
      : [item, ...records])) throw new Error('档案未同步到本机，请刷新后重试。')
  }
  return item
}

export async function saveChartBirth(profile: BirthProfile, draft: ChartBirth, updatePlace: boolean) {
  const owner = identity.value?.id
  const { birth, time_precision } = chartBirthInput(profile, draft)
  const point = chartSite(draft.site)
  const result = await api<ApiProfile>('/me/profiles/' + profile.id + '/birth-settings', {
    method: 'PUT',
    body: {
      birth_time: birth.birth_time, fold: birth.fold, time_precision,
      location: updatePlace ? { place: draft.site.place.trim(), ...point, timezone: birth.timezone } : undefined,
    },
  })
  if (identity.value?.id !== owner) throw new Error('当前账号已切换，请重新打开档案。')
  profileRequest = undefined
  const saved = profileFromApi(result)
  profiles.write(profiles.state.value.map(item => item.id === saved.id ? saved : item))
  return saved
}

export async function makeDefaultBirthProfile(id: string) {
  const owner = identity.value?.id
  if (live) {
    await api<ApiProfile>('/me/profiles/' + id + '/default', { method: 'PUT' })
    if (identity.value?.id !== owner) throw new Error('当前账号已切换。')
    // Read the server's unique default, including concurrent edits from another device.
    profileRequest = undefined
    await refreshBirthProfiles()
    if (identity.value?.id !== owner || defaultProfile.value?.id !== id) throw new Error('默认档案已发生变化，请查看当前列表。')
  } else if (!profiles.write(profiles.state.value.map((item) => ({ ...item, isDefault: item.id === id })))) {
    throw new Error('默认档案保存失败，请重试。')
  }
}

export async function deleteBirthProfile(id: string) {
  if (live) {
    const owner = identity.value?.id
    await api('/me/profiles/' + id, { method: 'DELETE' })
    if (identity.value?.id !== owner) return
    profileRequest = undefined
    profiles.write(profiles.state.value.filter((item) => item.id !== id))
    await refreshBirthProfiles()
    return
  }
  const remaining = profiles.state.value.filter((item) => item.id !== id)
  const oldest = remaining.at(-1)
  if (oldest && !remaining.some((item) => item.isDefault)) {
    remaining[remaining.length - 1] = { ...oldest, isDefault: true }
  }
  profiles.write(remaining)
}

export async function fetchJournalDay(day: string) {
  try {
    return journalFromApi(await api<ApiJournal>('/me/journal/' + encodeURIComponent(day)))
  } catch (cause) {
    if (cause instanceof ApiError && cause.code === 'journal_not_found') return undefined
    throw cause
  }
}

export async function searchJournal(search: string, before?: string) {
  const query = 'limit=30&q=' + encodeURIComponent(search) + (before ? '&before=' + encodeURIComponent(before) : '')
  return (await api<ApiJournal[]>('/me/journal?' + query)).map(journalFromApi)
}

export async function storeJournal(entry: JournalEntry, onlineReading: boolean, detachSource = false, expected?: string | null) {
  const owner = identity.value?.id
  const item = live ? journalFromApi(await api<ApiJournal>('/me/journal/' + entry.date, {
    method: 'PUT', body: {
      title: entry.title, body: entry.content,
      reading_id: onlineReading ? entry.sourceId : undefined, detach_source: detachSource, expected_updated_at: expected,
    },
  })) : entry
  if (owner === identity.value?.id) journal.write([item, ...journal.state.value.filter((existing) => existing.id !== item.id)])
  return item
}

export async function deleteJournal(entry: JournalEntry) {
  const owner = identity.value?.id
  if (live) await api('/me/journal/' + entry.date + '?expected_updated_at=' + encodeURIComponent(entry.updated), { method: 'DELETE' })
  if (owner === identity.value?.id) journal.write(journal.state.value.filter((item) => item.id !== entry.id))
}

export function createShare(title: string, summary: string) {
  const data = { id: makeId(), title, summary, createdAt: dateKey() }
  return shares.write([data, ...shares.state.value]) ? data.id : undefined
}
