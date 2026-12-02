<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AppSwitch from '../../components/AppSwitch.vue'
import NavLink from '../../components/NavLink.vue'
import DateField from '../../components/DateField.vue'
import SelectField from '../../components/SelectField.vue'
import ToolCard from '../../components/ToolCard.vue'
import AvatarPicker from './AvatarPicker.vue'
import AppIcon from '../../components/AppIcon.vue'
import LunarBirthField from './LunarBirthField.vue'
import ChartPlaceField from '../charts/ChartPlaceField.vue'
import { chartBirth, chartSite, type ChartSite } from '../charts/chartBirth'
import { profileGender } from './state'
import { account, clearDemoAccount, defaultProfile, deleteBirthProfile, fetchBirthProfile, logoutAccount, makeDefaultBirthProfile, preferences, profiles, refreshBirthProfiles, saveBirthProfile, updateAccount, type BirthProfile } from './state'
import { api, ApiError, apiMessage, authStatus, identity as signedIdentity, live, restoreIdentity } from '../../shared/api'
import { BEIJING_TIME_ZONE, birthPurpose, birthTimezoneLabel, clockOccurrences } from './birth'
import { calculateBazi, lunarDateToSolar, solarDateToLunar } from '../charts/bazi'
import { studyQuery } from '../charts/study'
import { profileReturnFields, returnFromProfileEditor } from './profileFlow'
import { back, confirmAction, destination, go, toast, type Query } from '../../shared/navigation'
import { dateKey } from '../../shared/storage'
import FeedbackPanel from './FeedbackPanel.vue'
import { demoAllowed, useShopAccess } from '../commerce/shop'
import { continuableDrafts } from '../divination/draft'
import { loadReadingSummaries, readings } from '../divination/records'

const props = defineProps<{ view: string; query: Query; entering?: boolean; appearance?: number }>()
const { access: shopAccess, refresh: refreshShopAccess } = useShopAccess()
watch([() => props.view, () => signedIdentity.value?.id], ([view]) => {
  if (view === 'index') void refreshShopAccess()
}, { immediate: true })
const profilePending = ref(false)
const profilesLoading = ref(false)
const profileError = ref('')
const makingDefault = ref('')
const wechatReady = ref(false)
watch(() => props.view, async (view) => {
  if (!live || view !== 'settings') return
  try {
    const status = await authStatus()
    wechatReady.value = status.wechat_login
  } catch {
    wechatReady.value = false
  }
}, { immediate: true })
const edit = ref(account.state.value ? { ...account.state.value } : null)
const cardSaving = ref(false)
const actionsOpen = ref('')
const moreBirth = ref(false)
const draft = computed(() => continuableDrafts()[0])
const lastReading = computed(() => readings.state.value[0])
watch([() => props.view, () => signedIdentity.value?.id], ([view, id]) => {
  if (live && view === 'index' && id && !signedIdentity.value?.is_guest) void loadReadingSummaries({ limit: 3 }).catch(() => undefined)
}, { immediate: true })
watch([() => signedIdentity.value?.id, () => account.state.value], ([id, value], [previousId]) => {
  if (!value) edit.value = null
  else if (!edit.value || id !== previousId) edit.value = { ...value }
})
const directProfile = ref<{ owner: string; value: BirthProfile }>()
const entry = computed(() => profiles.state.value.find((item) => item.id === props.query.id)
  || (directProfile.value?.owner === signedIdentity.value?.id ? directProfile.value?.value : undefined))
const managedProfiles = computed(() => [
  ...(defaultProfile.value ? [defaultProfile.value] : []),
  ...profiles.state.value.filter((item) => item.id !== defaultProfile.value?.id),
])

async function loadProfiles() {
  const { view } = props
  if (!live || props.entering === false || !['index', 'public-edit', 'profiles', 'profile', 'profile-edit'].includes(view)) return
  profilesLoading.value = true
  profileError.value = ''
  try {
    await restoreIdentity()
    await refreshBirthProfiles()
    const owner = signedIdentity.value
    if (props.query.id && owner && !owner.is_guest && !entry.value) {
      const value = await fetchBirthProfile(props.query.id)
      if (signedIdentity.value?.id === owner.id) directProfile.value = { owner: owner.id, value }
    }
  } catch (cause) {
    profileError.value = apiMessage(cause)
  } finally {
    profilesLoading.value = false
  }
}
watch([() => props.view, () => signedIdentity.value?.id, () => props.entering], loadProfiles, { immediate: true })
const profile = ref<BirthProfile>(
  entry.value
    ? { ...entry.value }
    : {
        id: '',
        name: '',
        relation: '本人',
        gender: '暂不填写',
        date: '',
        time: '',
        city: '',
        timezone: BEIJING_TIME_ZONE,
        occurrence: '',
        currentCity: '',
      },
)
const error = ref('')
const approximate = ref(Boolean(profile.value.approximateTime))
const site = ref(chartBirth(profile.value).site)
function changeSite(value: ChartSite) {
  if (value.timezone !== site.value.timezone) profile.value.occurrence = ''
  site.value = value
}
const calendar = ref<'lunar' | 'solar'>(profile.value.lunarBirth ? 'lunar' : 'solar')
const maxBirthYear = Number(dateKey().slice(0, 4))
function lunarForm(value?: BirthProfile['lunarBirth']) {
  if (!value) return { year: '', month: '', day: '' }
  const [year, month, day] = value.date.split('-').map(Number)
  return { year: String(year), month: String(value.leap ? -month! : month), day: String(day) }
}
const lunar = ref(lunarForm(profile.value.lunarBirth))
const lunarEntry = computed(() => {
  const { year, month, day } = lunar.value
  if (!year || !month || !day) return
  return { date: [year, String(Math.abs(Number(month))).padStart(2, '0'), day.padStart(2, '0')].join('-'), leap: Number(month) < 0 }
})
function useCalendar(next: 'solar' | 'lunar') {
  if (calendar.value === next) return
  if (next === 'lunar' && profile.value.date) {
    const { year, month, day } = solarDateToLunar(profile.value.date)
    if (year >= 1901) lunar.value = { year: String(year), month: String(month), day: String(day) }
  } else if (next === 'solar' && lunarEntry.value) {
    const { date, leap } = lunarEntry.value
    profile.value.date = lunarDateToSolar(date, leap)
  }
  calendar.value = next
  profile.value.occurrence = ''
  needsBirthOccurrence.value = false
  error.value = ''
}
function changeBirthTime(time: string) {
  if (approximate.value) profile.value.approximateTime = time
  else profile.value.time = time
  profile.value.occurrence = ''
}
function changePrecision(isApproximate: boolean) {
  if (isApproximate === approximate.value) return
  if (isApproximate) profile.value.approximateTime = profile.value.time.slice(0, 5)
  profile.value.time = ''
  if (!isApproximate) profile.value.approximateTime = undefined
  profile.value.occurrence = ''
  approximate.value = isApproximate
}
function birthDateLabel(value: BirthProfile) {
  const original = value.lunarBirth
  return original ? '农历 ' + (original.leap ? '闰月 ' : '') + original.date + '（公历 ' + value.date + '）' : '公历 ' + value.date
}
const needsBirthOccurrence = ref(false)
const secondOptions = [
  { value: '', label: '未填写' },
  ...Array.from({ length: 60 }, (_, index) => {
    const value = String(index).padStart(2, '0')
    return { value, label: value + ' 秒' }
  }),
]
const birthSecond = computed({
  get: () => profile.value.time.split(':')[2] || '',
  set: (value: string) => {
    profile.value.time = profile.value.time.slice(0, 5) + (value ? ':' + value : '')
    profile.value.occurrence = ''
  },
})
watch(entry, (value) => {
  if (!value || profile.value.id === value.id) return
  profile.value = { ...value }
  approximate.value = Boolean(value.approximateTime)
  site.value = chartBirth(value).site
  calendar.value = value.lunarBirth ? 'lunar' : 'solar'
  lunar.value = lunarForm(value.lunarBirth)
})
watch([() => profile.value.date, () => profile.value.time], () => { needsBirthOccurrence.value = false })
const menu = [
  ['档案管理', '保存多人出生资料，设置默认档案', '☯', destination('account', 'profiles')],
  ['体验记录', '查看测算、笔记和来源', '▤', destination('account', 'records')],
  ['我的收藏', '回看图鉴、日期与运势', '☆', destination('account', 'favorites')],
  ['私人日记', '按日期写下观察', '▱', destination('account', 'journal')],
  ['特别日期', '管理私人事件、生日和倒数', '☼', destination('account', 'events')],
  ['历史对话', '新建、续聊和管理会话', '✧', destination('ai', 'history')],
  ['分享管理', '查看和撤回已有分享', '☼', destination('account', 'shares')],
  ['设置与隐私', '账号和通知管理', '⚙', destination('account', 'settings')],
] as const

function options(values: string[]) {
  return values.map((value) => ({ value, label: value }))
}
async function saveProfile() {
  error.value = ''
  if (profilePending.value || (props.query.id && !entry.value)) return
  const original = calendar.value === 'lunar' ? lunarEntry.value : undefined
  const date = calendar.value === 'solar' ? profile.value.date : original && lunarDateToSolar(original.date, original.leap)
  if (!profile.value.name.trim() || !date) {
    error.value = '请填写档案名称与出生日期。'
    return
  }
  if (date > dateKey()) {
    error.value = '出生日期不能晚于今天。'
    return
  }
  const point = chartSite(site.value)
  const originalSite = chartBirth(profile.value).site
  const unchangedSite = JSON.stringify(originalSite) === JSON.stringify(site.value)
  if (!unchangedSite && (site.value.latitude || site.value.longitude) && !point) {
    error.value = '请核对出生地经纬度和时区。'
    return
  }
  profile.value.timezone = site.value.timezone.trim() || BEIJING_TIME_ZONE
  if (!live) {
    const { time, timezone, occurrence } = profile.value
    const check = calculateBazi({ calendar: calendar.value, date: original?.date || date, time, timezone, occurrence,
      leapMonth: original?.leap || false, timeUnknown: !time, lateZi: false })
    if (!check.ok) {
      error.value = check.error
      needsBirthOccurrence.value = Boolean(check.needsOccurrence)
      return
    }
  }
  profilePending.value = true
  const editor = getCurrentPages().at(-1)
  const owner = signedIdentity.value?.id
  try {
    const item = await saveBirthProfile({ ...profile.value, date, lunarBirth: original, name: profile.value.name.trim(),
      city: site.value.place.trim(), latitude: unchangedSite ? profile.value.latitude : point?.latitude, longitude: unchangedSite ? profile.value.longitude : point?.longitude,
      placeSource: unchangedSite ? profile.value.placeSource : point?.place_source })
    if (getCurrentPages().at(-1) !== editor || signedIdentity.value?.id !== owner) return
    profile.value = item
    if (props.query.returnView) {
      await returnFromProfileEditor(props.query, item.id)
      return
    }
    if (props.query.baziReturn === '1') {
      const { chapter, year, topic, scene, members: previous } = studyQuery(props.query)
      const members = chapter === 'relations' ? [...new Set([...(previous || '').split(/[,~]/).filter(Boolean), item.id])] : [item.id]
      go(destination('charts','bazi',{ chapter,year,topic,scene,members:members.join('~') }), 'replace')
    } else go(destination('account', 'profile', { id: item.id }), 'replace')
  } catch (cause) {
    error.value = apiMessage(cause)
    needsBirthOccurrence.value = cause instanceof ApiError && cause.code === 'repeated_birth_time'
  } finally {
    profilePending.value = false
  }
}
function cancelProfile() {
  if (props.query.returnView) return returnFromProfileEditor(props.query)
  return back(destination('account', entry.value ? 'profile' : 'profiles', { id: entry.value?.id }))
}
async function chooseDefault(id: string) {
  if (makingDefault.value || defaultProfile.value?.id === id) return
  makingDefault.value = id
  try {
    await makeDefaultBirthProfile(id)
    toast('默认档案已更新。')
  } catch (cause) {
    toast(apiMessage(cause))
  } finally {
    makingDefault.value = ''
  }
}
async function removeProfile(item: BirthProfile) {
  if (profilePending.value) return
  const owner = signedIdentity.value?.id
  profilePending.value = true
  try {
    const target = managedProfiles.value.filter(profile => profile.id !== item.id)
    const impact = live ? await api<{ last: boolean; next_default: string | null }>(`/me/profiles/${encodeURIComponent(item.id)}/deletion-preview`)
      : { last: target.length === 0, next_default: item.id === defaultProfile.value?.id ? target.at(-1)?.name : undefined }
    if (signedIdentity.value?.id !== owner) return
    const next = impact.last ? '这是最后一份档案，下次排盘时需要重新选用示例或添加档案。'
      : impact.next_default ? `当前预计由「${impact.next_default}」接任默认档案。` : ''
    const birth = [birthDateLabel(item), item.time || '时辰不详', birthTimezoneLabel(item.timezone)].join(' · ')
    confirmAction('删除「' + item.name + '」？', birth + '\n已保存的测算仍可按当时的快照回看。' + next, async () => {
      if (signedIdentity.value?.id !== owner || profilePending.value) return
      profilePending.value = true
      try {
        await deleteBirthProfile(item.id)
        if (signedIdentity.value?.id !== owner) return
        if (props.query.returnView) await returnFromProfileEditor(props.query, undefined, item.id)
        else if (props.view !== 'profiles') await go(destination('account', 'profiles'), 'replace')
        actionsOpen.value = ''
      } catch (cause) { toast(apiMessage(cause)) }
      finally { profilePending.value = false }
    })
  } catch (cause) { toast(apiMessage(cause)) }
  finally { profilePending.value = false }
}
async function logout() {
  try {
    const current = account.state.value
    if (!live && current) uni.setStorageSync('xuanji:client:last-account', current)
    await logoutAccount()
    go(destination('account'), 'replace')
  } catch (cause) {
    toast(apiMessage(cause))
  }
}
function deactivate() {
  confirmAction('注销体验账号', '移除本机体验登录信息。', () => {
    clearDemoAccount()
    go(destination('account'), 'replace')
  })
}
async function saveAccount() {
  if (!edit.value || cardSaving.value) return
  cardSaving.value = true
  const owner = signedIdentity.value?.id
  try {
    if (await updateAccount({ nickname: edit.value.nickname.trim(), bio: edit.value.bio }) && signedIdentity.value?.id === owner) {
      toast('已保存个人资料。')
      await back(destination('account'))
    }
  } finally { cardSaving.value = false }
}
</script>

<template>
  <view class="content-width stack">
    <template v-if="view === 'index'">
      <view class="panel stack account-overview"
          ><AvatarPicker :appearance="appearance" :active="entering" />
          <text class="panel-head">{{ account.state.value?.nickname || '你好，观星人' }}</text>
          <text class="muted">{{
            account.state.value
              ? account.state.value.bio || '在这里管理你的体验资料。'
              : '浏览公开内容，登录后可使用 AI 和保存档案。'
          }}</text>
          <view class="actions"
            ><NavLink v-if="!account.state.value" class="btn primary" :to="destination('login')"
              >{{ live ? '登录或注册' : '体验登录' }}</NavLink
            >
            <NavLink v-if="account.state.value" class="link" :to="destination('account', 'public-edit')">编辑个人名片</NavLink>
            <NavLink v-else class="btn" :to="destination('divination', 'tarot', { spread: 'single' })">先抽一张塔罗</NavLink></view
          >
        </view>
      <view v-if="account.state.value" class="panel stack">
        <text class="panel-head">继续上次</text>
        <NavLink v-if="draft" class="btn primary" :to="draft.to">{{ draft.title }} · {{ draft.status }}</NavLink>
        <NavLink v-else-if="lastReading" class="btn primary" :to="destination('account', 'result', { id: lastReading.id, from: 'mine' })">回看{{ lastReading.title }}</NavLink>
        <NavLink v-else class="btn primary" :to="destination('divination', 'tarot', { spread: 'single' })">开始一次塔罗体验</NavLink>
        <view class="actions">
          <NavLink class="link" :to="destination('account', 'profiles')">{{ defaultProfile ? '默认档案 · ' + defaultProfile.name + ' · 性别：' + profileGender(defaultProfile) : profilesLoading ? '正在读取默认档案…' : '管理出生档案' }}</NavLink>
          <NavLink class="link" :to="destination('account', 'records')">查看体验记录</NavLink>
        </view>
      </view>
      <view class="cols-3"
        ><ToolCard
          v-for="[title, description, glyph, to] in menu"
          :key="title"
          :title="title"
          :description="description"
          :glyph="glyph"
          :to="to"
        />
        <ToolCard
          v-if="shopAccess.benefits"
          title="体验权益"
          description="查看 AI 与报告额度、星币和签到"
          glyph="☆"
          :to="destination('commerce')"
        />
        <ToolCard
          v-if="shopAccess.catalog"
          title="珍宝阁"
          description="浏览样品、查看和收藏规格"
          glyph="✦"
          :to="destination('commerce', 'shop')"
        />
        <ToolCard
          v-if="demoAllowed(shopAccess)"
          title="内部商城演示"
          description="使用虚构地址演练结算与订单"
          glyph="▤"
          :to="destination('commerce', 'demo')"
        />
      </view>
    </template>
    <template v-else-if="view === 'public-edit'">
      <view v-if="edit" class="panel stack account-form">
        <view class="panel stack account-preview">
          <AvatarPicker :appearance="appearance" :active="entering" />
          <text class="muted small">个人名片预览</text>
          <text class="panel-head">{{ edit.nickname.trim() || '尚未填写昵称' }}</text>
          <text v-if="edit.bio">{{ edit.bio }}</text>
          <NavLink v-if="defaultProfile" class="link" :to="destination('account', 'profile-edit', { id: defaultProfile.id })">默认档案 · {{ defaultProfile.name }} · 性别：{{ profileGender(defaultProfile) }} · 编辑档案</NavLink>
        </view>
        <view
          ><text class="field-label">昵称</text><input v-model="edit.nickname" class="field" maxlength="16"
        /></view>
        <view
          ><text class="field-label">签名</text
          ><textarea v-model="edit.bio" class="field area" maxlength="100" />
        </view>
        <button
          class="btn primary"
          :disabled="cardSaving || !edit.nickname.trim()"
          @tap="saveAccount"
        >
          保存个人资料
        </button>
        <NavLink v-if="live" class="link" :to="destination('social', 'profile-edit')">另行设置社区公开资料</NavLink>
      </view>
      <NavLink v-else class="btn primary" :to="destination('login', undefined, { nextView: 'public-edit' })"
        >先登录账号</NavLink
      >
    </template>
    <template v-else-if="view === 'profiles'">
      <view v-if="profilesLoading && !managedProfiles.length" class="panel">正在读取档案…</view>
      <view v-else-if="live && !account.state.value" class="panel stack">
        <text>登录后可管理本人和他人的出生档案。</text>
        <NavLink class="btn primary" :to="destination('login', undefined, { nextView: 'profiles' })">登录</NavLink>
      </view>
      <view v-else class="panel stack">
        <view class="profile-list-head">
          <text class="muted">默认档案会在排盘和档案运势中自动带入。</text>
          <NavLink class="btn primary" :to="destination('account', 'profile-edit')">新增出生档案</NavLink>
        </view>
        <text v-if="profileError" class="error">{{ profileError }}</text>
        <text v-if="!managedProfiles.length && !profileError" class="muted">还没有出生档案。</text>
        <view v-for="item in managedProfiles" :key="item.id" class="profile-group">
          <view class="profile-row">
            <NavLink class="profile-row-link" :to="destination('account', 'profile', { id: item.id })">
              <text class="profile-row-name">{{ item.name }}</text>
              <text class="muted small">{{ item.relation }} · {{ profileGender(item) }} · {{ item.approximateTime ? '约 ' + item.approximateTime : item.time ? item.time.length > 5 ? '时刻到秒' : '时刻到分钟' : '时辰不详' }}</text>
            </NavLink>
            <text v-if="item.id === defaultProfile?.id" class="profile-default">默认档案</text>
            <button class="link" :aria-expanded="actionsOpen === item.id" :aria-label="'档案操作 · ' + item.name"
              @tap="actionsOpen = actionsOpen === item.id ? '' : item.id">操作</button>
          </view>
          <view v-if="actionsOpen === item.id" class="actions">
            <button v-if="item.id !== defaultProfile?.id" class="btn profile-default-action" :disabled="Boolean(makingDefault)"
              role="button" tabindex="0" :aria-label="'设为默认档案 · ' + item.name"
              @tap="chooseDefault(item.id)" @keydown.enter.prevent="chooseDefault(item.id)" @keydown.space.prevent="chooseDefault(item.id)"
            >{{ makingDefault === item.id ? '正在设置…' : '设为默认' }}</button>
            <NavLink class="btn" :to="destination('account', 'profile-edit', { id: item.id })">编辑</NavLink>
            <button class="link" :disabled="profilePending" @tap="removeProfile(item)">删除档案</button>
          </view>
        </view>
      </view>
    </template>
    <template v-else-if="view === 'profile'">
      <view v-if="entry" class="panel stack">
        <text class="avatar">{{ entry.name.slice(0, 1) }}</text
        ><text class="panel-head">{{ entry.name }} · {{ entry.relation }}</text>
        <text v-if="entry.id === defaultProfile?.id" class="gold small">默认档案</text>
        <text>出生日期 {{ birthDateLabel(entry) }}</text>
        <text>档案性别 · {{ profileGender(entry) }}</text>
        <text>出生时刻 {{ entry.approximateTime ? '约 ' + entry.approximateTime + ' · 排盘按日期读取' : entry.time ? entry.time + (entry.time.length > 5 ? ' · 精确到秒' : ' · 精确到分钟') : '时辰不详' }}</text>
        <text class="muted">时区 · {{ birthTimezoneLabel(entry.timezone) }}</text>
        <view class="actions">
          <NavLink class="btn primary" :to="destination('charts', 'bazi', { id: entry.id })">看八字</NavLink>
          <NavLink class="btn" :to="destination('charts', 'astro', { id: entry.id })">{{ entry.time ? '查看星盘' : '查看出生日期盘' }}</NavLink>
          <NavLink class="btn" :to="destination('charts', 'mansion', { mode: 'natal', id: entry.id })">本命星宿</NavLink>
          <NavLink v-if="managedProfiles.length > 1" class="btn" :to="destination('charts', 'match-bazi', { id: entry.id })">八字合盘</NavLink>
          <button class="link" :aria-expanded="Boolean(actionsOpen)" @tap="actionsOpen = actionsOpen ? '' : entry.id">档案操作</button>
        </view>
        <view v-if="actionsOpen" class="actions">
          <NavLink class="btn" :to="destination('account', 'profile-edit', { id: entry.id })">编辑</NavLink
          ><button v-if="entry.id !== defaultProfile?.id" class="btn" :disabled="Boolean(makingDefault)"
            @tap="chooseDefault(entry.id)">设为默认</button>
          <button class="link" :disabled="profilePending" @tap="removeProfile(entry)">删除档案</button>
        </view>
      </view>
      <text v-else class="panel muted">{{ profilesLoading ? '正在读取档案…' : profileError || '这份档案已不可用。' }}</text>
    </template>
    <template v-else-if="view === 'profile-edit'">
      <view v-if="profilesLoading && !entry" class="panel" role="status">正在读取档案…</view>
      <view v-else-if="live && !account.state.value" class="panel stack">
        <text>登录后可编辑出生档案。</text>
        <NavLink class="btn primary" :to="destination('login', undefined, { ...profileReturnFields(query), nextView: 'profile-edit', id: query.id })" mode="redirect">登录</NavLink>
        <button class="btn" @tap="cancelProfile">取消</button>
      </view>
      <view v-else-if="query.id && !entry" class="panel stack">
        <text class="muted">{{ profileError || '这份档案已不可用。' }}</text>
        <button v-if="profileError" class="btn" @tap="loadProfiles">重试</button>
        <button class="btn" @tap="cancelProfile">返回</button>
      </view>
      <view v-else class="panel stack account-form">
        <text class="notice">{{ birthPurpose(query.returnView, query.chapter) }}</text>
        <view
          ><text class="field-label">档案名称</text
          ><input v-model="profile.name" class="field" maxlength="24" placeholder="例如自己、家人昵称"
        /></view>
        <view v-if="moreBirth" class="cols-2"
          ><SelectField
            v-model="profile.relation"
            label="关系"
            :options="options(['本人', '伴侣', '家人', '朋友', '其他'])" />
          <SelectField
            v-model="profile.gender"
            label="性别（可选）"
            :options="options([...new Set(['暂不填写', '女', '男', '其他', profile.gender].filter(Boolean))])"
        /></view>
        <view class="stack">
          <text class="field-label">出生日期</text>
          <view v-if="moreBirth || calendar === 'lunar'" class="chips">
            <button class="chip" :class="{ selected: calendar === 'solar' }" :aria-pressed="calendar === 'solar'" @tap="useCalendar('solar')">公历</button>
            <button class="chip" :class="{ selected: calendar === 'lunar' }" :aria-pressed="calendar === 'lunar'" @tap="useCalendar('lunar')">农历</button>
          </view>
          <DateField v-if="calendar === 'solar'" :model-value="profile.date" label="公历出生日期" start="1901-01-01" :end="dateKey()"
            @update:model-value="profile.date = $event; profile.occurrence = ''" />
          <LunarBirthField v-else :model-value="lunar" :last-year="maxBirthYear"
            @update:model-value="lunar = $event; profile.occurrence = ''; needsBirthOccurrence = false" />
        </view>
        <view class="cols-2">
          <DateField
            :model-value="approximate ? profile.approximateTime || '' : profile.time.slice(0, 5)"
            @update:model-value="changeBirthTime"
            :label="approximate ? '大约出生时间（仅作备注）' : '出生当地时刻（可选）'"
            mode="time"
          />
          <SelectField v-if="profile.time && (moreBirth || profile.time.length > 5)" v-model="birthSecond" label="出生秒数（可选）" :options="secondOptions" />
        </view>
        <view v-if="profile.time" class="actions"><button class="btn" @tap="changeBirthTime('')">设为时辰不详</button></view>
        <text v-else class="muted small">{{ approximate ? '约时按日期盘解读。' : '时辰不详，可先看日期盘。' }}确认出生时刻后可计算时柱、紫微命宫与八字起运。</text>
        <SelectField v-if="moreBirth || approximate" label="时刻来源" :model-value="approximate ? 'estimate' : 'record'"
          :options="[{ value: 'record', label: '出生记录（可留空）' }, { value: 'estimate', label: '只知道大约时间' }]"
          @update:model-value="changePrecision($event === 'estimate')" />
        <SelectField v-if="profile.time && (needsBirthOccurrence || profile.occurrence)" :model-value="profile.occurrence || ''"
          label="夏令时回拨（出生时刻出现两次时填写）" :options="clockOccurrences"
          @update:model-value="profile.occurrence = $event" />
        <view class="profile-timezone">
          <text class="field-label">时区</text>
          <text>{{ birthTimezoneLabel(site.timezone) }}</text>
        </view>
        <ChartPlaceField v-if="moreBirth" label="出生地" :model-value="site" @update:model-value="changeSite" />
        <text v-if="moreBirth" class="muted small">填写出生时所在的地方。宫位使用经纬度，地方时使用当地时区。</text>
        <button class="link" :aria-expanded="moreBirth" @tap="moreBirth = !moreBirth">{{ moreBirth ? '收起出生选项' : '农历、秒数与其他选项' }}</button>
        <text v-if="error" class="error" role="alert">{{ error }}</text>
        <view class="actions">
          <button class="btn primary" :disabled="profilePending" @tap="saveProfile">{{ profilePending ? '正在保存…' : '保存出生档案' }}</button>
          <button class="btn" :disabled="profilePending" @tap="cancelProfile">取消</button>
          <button v-if="entry && moreBirth" class="link" :disabled="profilePending" @tap="removeProfile(entry)">删除档案</button>
        </view>
      </view>
    </template>
    <template v-else-if="view === 'settings'">
      <view class="split account-settings">
        <view class="panel stack">
          <text class="panel-head">账号安全</text
          ><text v-if="!live" class="notice">体验数据保存在当前设备。</text>
          <text v-if="account.state.value">当前账号 · {{ account.state.value.nickname }}</text>
          <template v-if="live && account.state.value">
            <text class="muted">{{ signedIdentity?.username ? '用户名 · ' + signedIdentity.username : '用户名 · 未设置' }}</text>
            <text v-if="signedIdentity?.is_admin" class="gold">账号角色 · 管理员</text>
            <text class="muted">{{ signedIdentity?.email ? '邮箱 · ' + signedIdentity.email : '邮箱 · 未绑定' }}</text>
            <text class="muted">{{ signedIdentity?.wechat_linked ? '微信 · 已绑定' : '微信 · 未绑定' }}</text>
            <NavLink class="link" :to="destination('security', 'credentials')">
              {{ signedIdentity?.username ? '更新密码' : '设置跨端登录账号' }}
            </NavLink>
            <NavLink v-if="signedIdentity?.password_set" class="link" :to="destination('security', 'email')">{{ signedIdentity.email ? '更换邮箱' : '绑定邮箱' }}</NavLink>
            <!-- #ifdef MP-WEIXIN -->
            <NavLink v-if="wechatReady && !signedIdentity?.wechat_linked" class="link" :to="destination('security', 'wechat')">绑定微信</NavLink>
            <!-- #endif -->
          </template>
          <NavLink v-if="!account.state.value" class="link" :to="destination('login')">登录</NavLink>
        </view>
        <view class="panel stack">
          <text class="panel-head">隐私与公开范围</text>
          <NavLink class="link" :to="destination('social', 'profile-edit')">编辑社区主页公开范围</NavLink>
          <NavLink class="link" :to="destination('account', 'shares')">管理已公开的分享链接</NavLink>
          <NavLink class="link" :to="destination('social', 'blocks', { from: 'settings' })">已拉黑的用户</NavLink>
        </view>
        <view class="panel stack">
          <text class="panel-head">通知</text>
          <text class="muted small">这些偏好保存在当前设备，用于应用内提醒。</text>
          <view class="switch-row"
            ><text>事件提醒</text
            ><AppSwitch
              label="事件提醒"
              :checked="preferences.state.value.reminders"
              @change="preferences.write({ ...preferences.state.value, reminders: $event })"
          /></view>
          <NavLink v-if="live" class="link" :to="destination('social', 'messages', { settings: '1' })">设置消息提醒</NavLink>
          <view v-else class="switch-row"
            ><text>互动消息提醒</text
            ><AppSwitch
              label="互动消息提醒"
              :checked="preferences.state.value.messages"
              @change="preferences.write({ ...preferences.state.value, messages: $event })"
          /></view>
        </view>
        <view class="panel stack">
          <text class="panel-head">显示偏好</text>
          <view class="switch-row"
            ><text>减少滚动动画</text
            ><AppSwitch
              label="减少滚动动画"
              :checked="preferences.state.value.reducedMotion"
              @change="preferences.write({ ...preferences.state.value, reducedMotion: $event })"
          /></view>
        </view>
        <view class="panel stack">
          <text class="panel-head">反馈与账户请求</text>
          <view v-if="account.state.value" class="actions"
            ><button class="btn" @tap="logout">退出登录</button
            ><button v-if="!live" class="btn" @tap="deactivate">注销体验账号</button></view
          >
          <text v-if="account.state.value" class="muted small">退出仅结束当前设备的登录，已保存的内容可在重新登录后查看。</text>
          <NavLink class="link" :to="destination('account', 'support')">联系客服与使用反馈</NavLink>
          <NavLink v-if="live && account.state.value" class="link" :to="destination('account', 'support', { privacy: '1' })">申请注销账号</NavLink>
          <text v-if="live && account.state.value" class="muted small">注销是独立的隐私请求，提交后可在反馈历史查看处理状态。</text>
        </view>
      </view>
    </template>
    <FeedbackPanel v-else-if="view === 'support'" :resume="query.resume" :privacy="query.privacy === '1'" />
  </view>
</template>
<style scoped>
.account-overview {
  background: linear-gradient(122deg, #2c1936e8, #171020f3);
  border-color: #c69e666b;
  box-shadow: inset 0 1px #dfbd7b30;
}
.account-form {
  max-width: 680px;
}
.account-seal { width: 48px; height: 48px; }
.account-preview { background: #2c1d38; overflow-wrap: anywhere; }
.profile-list-head, .profile-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 14px;
}
.profile-row {
  padding: 11px 0;
  border-top: 1px solid #9c7aa252;
}
.profile-row-link { display: grid; min-width: 0; flex: 1; gap: 4px; }
.profile-row-name { color: #f8ebf2; font-weight: 600; overflow-wrap: anywhere; }
.profile-default { color: #f1cf91; font-size: 13px; white-space: nowrap; }
.profile-default-action { flex-shrink: 0; }
.profile-timezone {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 5px 16px;
  padding: 9px 0;
  border-top: 1px solid #a383a036;
}
.profile-timezone .field-label { margin: 0; }
</style>
