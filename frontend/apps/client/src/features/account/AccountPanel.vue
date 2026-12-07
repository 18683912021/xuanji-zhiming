<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import AppSwitch from '../../components/AppSwitch.vue'
import NavLink from '../../components/NavLink.vue'
import { usePageAnchor } from '../../shared/listViewport'
import ActionDock from '../../components/ActionDock.vue'
import DateField from '../../components/DateField.vue'
import SelectField from '../../components/SelectField.vue'
import ToolCard from '../../components/ToolCard.vue'
import AvatarPicker from './AvatarPicker.vue'
import SceneImage from '../../components/SceneImage.vue'
import { loadReportHistory } from '../ai/reports'
import { reports, type Report } from '../ai/state'
import AppIcon from '../../components/AppIcon.vue'
import LunarBirthField from './LunarBirthField.vue'
import ChartPlaceField from '../charts/ChartPlaceField.vue'
import { chartBirth, chartSite, type ChartSite } from '../charts/chartBirth'
import { profileGender } from './state'
import { account, defaultProfile, deleteBirthProfile, fetchBirthProfile, makeDefaultBirthProfile, preferences, profiles, refreshBirthProfiles, saveBirthProfile, updateAccount, type BirthProfile } from './state'
import { api, ApiError, apiMessage, authStatus, identity as signedIdentity, live, restoreIdentity, signOut } from '../../shared/api'
import { BEIJING_TIME_ZONE, birthPurpose, birthTimezoneLabel, clockOccurrences, profileTimeLabel } from './birth'
import { calculateBazi, lunarDateToSolar, lunarMonthsIn, solarDateToLunar } from '../charts/bazi'
import { studyQuery } from '../charts/study'
import { accountProfileOrigin, profileReturnFields, profileTaskLabel, returnFromProfileEditor, returnToAccountProfiles } from './profileFlow'
import { back, confirmAction, destination, go, toast, type Query } from '../../shared/navigation'
import { dateKey } from '../../shared/storage'
import ScrollRegion from '../../components/ScrollRegion.vue'
import AccountHelp from './AccountHelp.vue'
import { focusAccountLink } from './returnFocus'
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
const canBindEmail = computed(() => {
  if (signedIdentity.value?.password_set) return true
  // #ifdef MP-WEIXIN
  return wechatReady.value && Boolean(signedIdentity.value?.wechat_linked)
  // #endif
  // #ifndef MP-WEIXIN
  return false
  // #endif
})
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
const moreBirth = ref(props.query.profileField === 'place')
const taskLabel = computed(() => profileTaskLabel(props.query))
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
        relation: props.query.returnSlot === 'second' ? '其他' : '本人',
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
const issueField = ref('')
const scrollToField = usePageAnchor()
function fieldError(field: string, message: string) {
  issueField.value = field
  error.value = message
  scrollToField('#birth-' + field, 84)
}
watch([entry, profilesLoading], ([item, loading]) => {
  if (loading || !item || props.view !== 'profile-edit') return
  if (props.query.profileField === 'clock' || props.query.profileField === 'place') {
    scrollToField('#birth-' + props.query.profileField, 84)
  }
}, { immediate: true, flush: 'post' })
const relationshipOptions = computed(() => {
  const known = ['本人', '伴侣', '家人', '朋友']
  const current = profile.value.relation
  if (current && current !== '其他' && !known.includes(current)) known.push(current)
  return options([...known, '其他'])
})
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
const lunarIssue = computed(() => {
  const { year, month, day } = lunar.value
  if (!year || !month) return ''
  const selected = lunarMonthsIn(Number(year)).find(item => String(item.getMonth()) === month)
  if (!selected) return '这一年没有所选农历月，请重新选月。'
  return day && Number(day) > selected.getDayCount() ? '所选农历月没有这一天，请重新选日。' : ''
})
const lunarEntry = computed(() => {
  const { year, month, day } = lunar.value
  if (!year || !month || !day || lunarIssue.value) return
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
  else profile.value.time = time && birthSecond.value ? time + ':' + birthSecond.value : time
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
const recentRemote = ref<Report>()
const latestReport = computed(() => {
  if (!account.state.value) return
  const local = reports.state.value.find(item => !item.online)
  const remote = recentRemote.value
  if (!remote) return local
  return local && (local.createdTime || local.createdAt) > (remote.createdTime || remote.createdAt) ? local : remote
})
const reportsLoading = ref(false)
const reportsError = ref(false)
watch([() => signedIdentity.value?.id, () => props.appearance, () => props.entering], async ([owner], _before, onCleanup) => {
  if (props.view !== 'index' || !props.entering || !owner || signedIdentity.value?.is_guest) return
  let current = true
  onCleanup(() => { current = false })
  reportsLoading.value = true
  reportsError.value = false
  try {
    const recent = await loadReportHistory('', '', 0, 1)
    if (current && signedIdentity.value?.id === owner) recentRemote.value = recent[0]
  }
  catch { if (current) reportsError.value = true }
  finally { if (current) reportsLoading.value = false }
}, { immediate: true })
const menu = [
  ['档案管理', '出生资料与默认档案', destination('account', 'profiles')],
  ['我的愿望', '查阅私人信笺和公开摘句状态', destination('divination', 'wishes', { tab: 'mine', from: 'mine' })],
  ['体验记录', '查看测算结果、依据和保存的笔记', destination('account', 'records')],
  ['报告记录', '回看正文或浏览样章', destination('ai', 'my-reports')],
  ['真人与社区消息', '查看私聊、关注、互动和邀请', destination('social', 'messages', { from: 'mine' })],
  ['AI 对话历史', '继续与 AI 角色的会话', destination('ai', 'history')],
  ['我的收藏', '回看收藏的结果、图鉴、日历与运势', destination('account', 'favorites')],
  ['私人日记', '按日期查看日记与关联体验', destination('account', 'journal')],
  ['特别日期', '管理私人事件、生日和倒数', destination('account', 'events')],
  ['分享管理', '查看和撤回已有分享', destination('account', 'shares')],
  ['客服与反馈', '提交问题或查看处理进度', destination('account', 'support', { from: 'mine' })],
  ['设置与隐私', '账号、公开范围与使用偏好', destination('account', 'settings')],
] as const
const covers = [
  { name: '紫宸夜', scene: 'paper' },
  { name: '星仪', scene: 'home' },
  { name: '星图', scene: 'explore' },
] as const
const coverFor = (name?: string) => covers.find(item => item.name === name)?.scene || 'paper'
const coverPicker = ref(false)
const focusOnReturn = ref('')
function rememberHelp(id: string) { focusOnReturn.value = id }
watch(() => props.appearance, () => { if (focusOnReturn.value) void focusAccountLink(focusOnReturn.value) })


function options(values: string[]) {
  return values.map((value) => ({ value, label: value }))
}
async function saveProfile() {
  issueField.value = ''
  error.value = ''
  if (profilePending.value || (props.query.id && !entry.value)) return
  if (calendar.value === 'lunar' && lunarIssue.value) {
    scrollToField('#birth-date', 84)
    return
  }
  const original = calendar.value === 'lunar' ? lunarEntry.value : undefined
  const date = calendar.value === 'solar' ? profile.value.date : original && lunarDateToSolar(original.date, original.leap)
  if (!profile.value.name.trim() || !date) {
    if (!profile.value.name.trim()) fieldError('name', '请填写档案名称。')
    else fieldError('date', '请选择出生日期。')
    return
  }
  if (date > dateKey()) {
    fieldError('date', '出生日期不能晚于今天。')
    return
  }
  const point = chartSite(site.value)
  const originalSite = chartBirth(profile.value).site
  const unchangedSite = JSON.stringify(originalSite) === JSON.stringify(site.value)
  if (!unchangedSite && (site.value.latitude || site.value.longitude) && !point) {
    error.value = '请核对出生地经纬度。'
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
    } else if (accountProfileOrigin(props.query)) await returnToAccountProfiles(props.query)
    else await go(destination('account', 'profile', { id: item.id }), 'replace')
  } catch (cause) {
    error.value = apiMessage(cause)
    needsBirthOccurrence.value = cause instanceof ApiError && cause.code === 'repeated_birth_time'
  } finally {
    profilePending.value = false
  }
}
function cancelProfile() {
  if (props.query.returnView) return returnFromProfileEditor(props.query)
  if (accountProfileOrigin(props.query)) return returnToAccountProfiles(props.query)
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
    await signOut()
    go(destination('account'), 'replace')
  } catch (cause) {
    toast(apiMessage(cause))
  }
}
async function saveAccount() {
  if (!edit.value || !edit.value.nickname.trim() || cardSaving.value) return
  cardSaving.value = true
  const owner = signedIdentity.value?.id
  try {
    if (await updateAccount({ nickname: edit.value.nickname.trim(), bio: edit.value.bio.trim(), theme: edit.value.theme }) && signedIdentity.value?.id === owner) {
      toast('已保存个人资料。')
      await back(destination('account'))
    }
  } finally { cardSaving.value = false }
}
</script>

<template>
  <view class="content-width stack" :class="{ 'settings-width': view === 'settings' }">
    <template v-if="view === 'index'">
      <view class="panel account-overview">
        <view class="account-art" aria-hidden="true"><SceneImage :scene="coverFor(account.state.value?.theme)" priority /></view>
        <AvatarPicker v-if="account.state.value" identity-card :appearance="appearance" :active="entering" />
        <AppIcon v-else name="seal" class="account-seal" />
        <view class="account-name stack">
          <text class="panel-head">{{ account.state.value?.nickname || '你好，观星人' }}</text>
          <text v-if="account.state.value" class="muted small">{{ defaultProfile ? '默认档案 · ' + defaultProfile.name + ' · ' + profileGender(defaultProfile) : profilesLoading ? '正在读取默认档案…' : '还未设置默认档案' }}</text>
          <text v-else class="muted">{{ live ? '游客可回看当前会话的体验，登录后查看账号记录。' : '当前为本机体验，记录保存在这台设备。' }}</text>
        </view>
        <NavLink v-if="account.state.value" class="btn" :to="destination('account', 'public-edit')">编辑公开资料</NavLink>
        <NavLink v-else class="btn primary" :to="destination('login')">登录或注册</NavLink>
      </view>
      <view v-if="account.state.value" class="panel stack account-reports">
        <text class="panel-head">我的报告</text>
        <template v-if="latestReport">
          <text class="gold content-title">{{ latestReport.title }}</text>
          <text class="recent-report-copy">{{ latestReport.sections[0]?.content || latestReport.sourceMeta?.summary }}</text>
          <view class="actions">
            <NavLink class="btn primary" :to="destination('ai', 'report', { id: latestReport.id })">继续阅读</NavLink>
            <NavLink class="btn" :to="destination('ai', 'my-reports')">查看全部</NavLink>
          </view>
        </template>
        <text v-else-if="reportsLoading" class="muted" role="status">正在读取最近报告…</text>
        <template v-else>
          <text class="muted">{{ reportsError ? '暂时无法读取最近报告。' : '你还没有报告。' }}</text>
          <NavLink class="btn" :to="destination('ai', 'my-reports')">打开我的报告</NavLink>
        </template>
      </view>
      <view v-if="account.state.value && draft" class="panel stack">
        <text class="panel-head">继续上次</text>
        <NavLink v-if="draft" class="btn primary" :to="draft.to">{{ draft.title }} · {{ draft.status }}</NavLink>

        <view class="actions">
          <NavLink class="link" :to="destination('account', 'profiles')">{{ defaultProfile ? '默认档案 · ' + defaultProfile.name + ' · 性别：' + profileGender(defaultProfile) : profilesLoading ? '正在读取默认档案…' : '管理出生档案' }}</NavLink>
          <NavLink class="link" :to="destination('account', 'records')">查看体验记录</NavLink>
        </view>
      </view>
      <view class="split">
        <view v-for="(group, index) in [menu.slice(0, 4), menu.slice(4, 8), menu.slice(8)]" :key="index" class="panel stack account-links">
          <text class="panel-head">{{ ['档案与体验', '收藏、日记与分享', '设置与帮助'][index] }}</text>
          <NavLink v-for="[title, description, to] in group" :key="title" class="row-link account-link" :to="to">
            <text>{{ title }}</text><text class="muted small">{{ description }}</text>
          </NavLink>
        </view>
      </view>
      <view class="cols-3">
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
          :to="destination('commerce', 'shop', { from: 'account' })"
        />
        <ToolCard
          v-if="demoAllowed(shopAccess)"
          title="内部商城演示"
          description="使用虚构地址演练结算与订单"
          glyph="▤"
          :to="destination('commerce', 'demo', { from: 'account' })"
        />
        <ToolCard
          v-if="demoAllowed(shopAccess)"
          title="模拟订单"
          description="回看模拟订单状态和样例明细"
          glyph="▤"
          :to="destination('commerce', 'demo-orders', { from: 'account' })"
        />
      </view>
    </template>
    <template v-else-if="view === 'public-edit'">
      <view v-if="edit" class="panel stack account-form">
        <view class="panel stack account-preview">
          <view class="account-art" aria-hidden="true"><SceneImage :scene="coverFor(edit.theme)" /></view>
          <AvatarPicker :appearance="appearance" :active="entering" />
          <text class="muted small">个人名片预览</text>
          <text class="panel-head">{{ edit.nickname.trim() || '尚未填写昵称' }}</text>
          <text v-if="edit.bio">{{ edit.bio }}</text>
          <NavLink v-if="defaultProfile" class="link" :to="destination('account', 'profile-edit', { id: defaultProfile.id })">默认档案 · {{ defaultProfile.name }} · 性别：{{ profileGender(defaultProfile) }} · 编辑档案</NavLink>
        </view>
        <button class="link" :aria-expanded="coverPicker" @tap="coverPicker = !coverPicker">选择名片封面 · {{ edit.theme }}</button>
        <ScrollRegion v-if="coverPicker" axis="x" label="名片封面">
          <view class="cover-rail">
            <button v-for="cover in covers" :key="cover.name" class="cover-choice"
              :aria-pressed="edit.theme === cover.name" @tap="edit.theme = cover.name">
              <view class="cover-image"><SceneImage :scene="cover.scene" /></view>
              <text>{{ cover.name }}{{ edit.theme === cover.name ? ' · 已选' : '' }}</text>
            </button>
          </view>
        </ScrollRegion>
        <view class="stack">
          <view class="row"><text class="field-label">昵称</text><text class="muted small">{{ edit.nickname.length }} / 16</text></view>
          <input v-model="edit.nickname" aria-label="昵称" class="field" maxlength="16" />
          <text v-if="!edit.nickname.trim()" class="notice">请填写昵称。</text>
        </view>
        <view class="stack">
          <view class="row"><text class="field-label">签名</text><text class="muted small">{{ edit.bio.length }} / 100</text></view>
          <textarea v-model="edit.bio" aria-label="签名" class="field area" maxlength="100" />
          <button v-if="edit.bio" class="link" @tap="edit.bio = ''">清空签名</button>
        </view>
        <button
          class="btn primary"
          :disabled="cardSaving || !edit.nickname.trim()"
          @tap="saveAccount"
        >
          保存个人资料
        </button>
        <text v-if="live" class="muted small">这里预览账号名片；社区公开字段在社区主页的公开范围中管理。</text>
        <NavLink v-if="live" class="link" :to="destination('social', 'profile-edit')">设置社区公开资料</NavLink>
      </view>
      <NavLink v-else class="btn primary" :to="destination('login', undefined, { nextView: 'public-edit' })"
        >先登录账号</NavLink
      >
    </template>
    <template v-else-if="view === 'profiles'">
      <view v-if="profilesLoading && !managedProfiles.length" class="panel">正在读取档案…</view>
      <view v-else-if="live && !account.state.value" class="panel stack task-notice">
        <text>登录后可管理本人和他人的出生档案。</text>
        <NavLink class="btn primary" :to="destination('login', undefined, { nextView: 'profiles' })">登录</NavLink>
      </view>
      <view v-else class="panel stack">
        <view class="profile-list-head">
          <text class="muted">默认档案会在排盘和档案运势中自动带入。</text>
          <NavLink class="btn primary" :to="destination('account', 'profile-edit', { profileOrigin: 'profiles' })">新增出生档案</NavLink>
        </view>
        <text v-if="profileError" class="error">{{ profileError }}</text>
        <text v-if="!managedProfiles.length && !profileError" class="muted">还没有出生档案。</text>
        <view v-for="item in managedProfiles" :key="item.id" class="profile-group">
          <view class="profile-row">
            <NavLink class="profile-row-link" :to="destination('account', 'profile', { id: item.id })">
              <text class="profile-row-name">{{ item.name }}</text>
              <text class="muted small">{{ item.relation }} · {{ profileGender(item) }} · {{ profileTimeLabel(item) }}</text>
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
            <NavLink class="btn" :to="destination('account', 'profile-edit', { id: item.id, profileOrigin: 'profiles' })">编辑</NavLink>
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
        <text class="muted">出生地 · {{ entry.city || (entry.latitude != null && entry.longitude != null ? entry.latitude + '° 纬，' + entry.longitude + '° 经' : '待补充') }}</text>
        <text class="muted">时区 · {{ birthTimezoneLabel(entry.timezone) }}</text>
        <view class="actions">
          <NavLink class="btn primary" :to="destination('charts', 'bazi', { id: entry.id })">看八字</NavLink>
          <NavLink class="btn" :to="destination('charts', 'astro', { id: entry.id })">{{ entry.time ? '查看星盘' : '查看出生日期盘' }}</NavLink>
          <NavLink class="btn" :to="destination('charts', 'mansion', { mode: 'natal', id: entry.id })">本命星宿</NavLink>
          <NavLink v-if="managedProfiles.length > 1" class="btn" :to="destination('charts', 'match-bazi', { id: entry.id })">八字合盘</NavLink>
          <button class="link" :aria-expanded="Boolean(actionsOpen)" @tap="actionsOpen = actionsOpen ? '' : entry.id">档案操作</button>
        </view>
        <view v-if="actionsOpen" class="actions">
          <NavLink class="btn" :to="destination('account', 'profile-edit', { id: entry.id, profileOrigin: 'profile' })">编辑</NavLink
          ><button v-if="entry.id !== defaultProfile?.id" class="btn" :disabled="Boolean(makingDefault)"
            @tap="chooseDefault(entry.id)">设为默认</button>
          <button class="link" :disabled="profilePending" @tap="removeProfile(entry)">删除档案</button>
        </view>
      </view>
      <text v-else class="panel muted">{{ profilesLoading ? '正在读取档案…' : profileError || '这份档案已不可用。' }}</text>
    </template>
    <template v-else-if="view === 'profile-edit'">
      <view v-if="profilesLoading && !entry" class="panel" role="status">正在读取档案…</view>
      <view v-else-if="live && !account.state.value" class="panel stack task-notice">
        <text>登录后可编辑出生档案。</text>
        <NavLink class="btn primary" :to="destination('login', undefined, { ...profileReturnFields(query), nextView: 'profile-edit', id: query.id, profileOrigin: accountProfileOrigin(query)?.view })" mode="redirect">登录</NavLink>
        <button class="btn" @tap="cancelProfile">取消</button>
      </view>
      <view v-else-if="query.id && !entry" class="panel stack task-notice">
        <text class="muted">{{ profileError || '这份档案已不可用。' }}</text>
        <button v-if="profileError" class="btn" @tap="loadProfiles">重试</button>
        <button class="btn" @tap="cancelProfile">返回</button>
      </view>
      <view v-else class="panel stack account-form">
        <text v-if="taskLabel" class="gold small">{{ taskLabel }} · 保存后返回</text>
        <text v-if="entry" class="muted small">正在编辑 {{ entry.name }} · {{ profileTimeLabel(entry) }}。修改用于今后的排盘，历史记录保留原快照。</text>
        <text class="notice">{{ birthPurpose(query.returnView, query.chapter) }}</text>
        <view id="birth-name">
          <text class="field-label">档案名称</text>
          <input v-model="profile.name" class="field" maxlength="24" aria-label="档案名称" :adjust-position="false" :cursor-spacing="80"
            :aria-invalid="issueField === 'name' && !!error" placeholder="例如自己、家人昵称" @input="issueField === 'name' && (error = '')" />
          <text v-if="issueField === 'name' && error" class="error" role="alert">{{ error }}</text>
        </view>
        <view v-if="moreBirth" class="cols-2"
          ><SelectField
            v-model="profile.relation"
            label="关系"
            :options="relationshipOptions" />
          <SelectField
            v-model="profile.gender"
            label="性别（可选）"
            :options="options([...new Set(['暂不填写', '女', '男', '其他', profile.gender].filter(Boolean))])"
        /></view>
        <view id="birth-date" class="stack">
          <text v-if="moreBirth || calendar === 'lunar'" class="field-label">出生日期</text>
          <view v-if="moreBirth || calendar === 'lunar'" class="chips">
            <button class="chip" :class="{ selected: calendar === 'solar' }" :aria-pressed="calendar === 'solar'" @tap="useCalendar('solar')">公历</button>
            <button class="chip" :class="{ selected: calendar === 'lunar' }" :aria-pressed="calendar === 'lunar'" @tap="useCalendar('lunar')">农历</button>
          </view>
          <DateField v-if="calendar === 'solar'" :model-value="profile.date" label="公历出生日期" start="1901-01-01" :end="dateKey()"
            @update:model-value="profile.date = $event; profile.occurrence = ''; if (issueField === 'date') error = ''" />
          <LunarBirthField v-else :model-value="lunar" :last-year="maxBirthYear"
            @update:model-value="lunar = $event; profile.occurrence = ''; needsBirthOccurrence = false" />
          <text v-if="calendar === 'lunar' && lunarIssue" class="error" role="alert">{{ lunarIssue }}</text>
          <text v-else-if="issueField === 'date' && error" class="error" role="alert">{{ error }}</text>
        </view>
        <view id="birth-clock" class="cols-2">
          <DateField
            :model-value="approximate ? profile.approximateTime || '' : profile.time.slice(0, 5)"
            @update:model-value="changeBirthTime"
            :label="approximate ? '大约出生时间（仅作备注）' : '出生时间（可选）'"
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
        <ChartPlaceField v-if="moreBirth" id="birth-place" label="出生地" :initially-open="query.profileField === 'place'" :model-value="site" @update:model-value="changeSite" />
        <text v-if="moreBirth" class="muted small">新录入使用北京时间，出生地经纬度用于计算宫位和真太阳时。</text>
        <button class="link" :aria-expanded="moreBirth" @tap="moreBirth = !moreBirth">{{ moreBirth ? '收起出生选项' : '关系、出生地与更多选项' }}</button>
        <button v-if="entry && moreBirth" class="link" :disabled="profilePending" @tap="removeProfile(entry)">删除档案</button>
        <ActionDock label="出生档案操作" form>
          <text v-if="!issueField && error" class="error dock-message" role="alert">{{ error }}</text>
          <button class="btn primary" :disabled="profilePending" :aria-disabled="profilePending" @tap="saveProfile">{{ profilePending ? '正在保存…' : '保存出生档案' }}</button>
          <button class="btn" :disabled="profilePending" @tap="cancelProfile">取消</button>
        </ActionDock>
      </view>
    </template>
    <template v-else-if="view === 'settings'">
      <view class="account-settings stack">
        <view class="panel settings-group settings-account">
          <text class="panel-head" role="heading" aria-level="2">账号安全</text>
          <text v-if="!live" class="settings-group-copy muted small">体验数据保存在当前设备。</text>
          <view v-if="account.state.value" class="settings-row">
            <view class="settings-copy">
              <text>当前账号</text><text class="muted small">{{ account.state.value.nickname }}</text>
            </view>
            <text v-if="signedIdentity?.is_admin" class="gold small">管理员权限</text>
          </view>
          <template v-if="live && account.state.value">
            <view class="settings-row">
              <view class="settings-copy"><text>用户名</text><text class="muted small">{{ signedIdentity?.username || '未设置' }}</text></view>
              <NavLink v-if="canBindEmail" class="btn" :to="destination('security', 'credentials')">{{ !signedIdentity?.username ? '设置登录账号' : signedIdentity.password_set ? '更新密码' : '设置密码' }}</NavLink>
            </view>
            <view class="settings-row">
              <view class="settings-copy">
                <text>邮箱</text><text class="muted small">{{ signedIdentity?.email || '未绑定' }}</text>
                <text v-if="canBindEmail && signedIdentity?.wechat_linked && !signedIdentity.email" class="muted small">绑定后可用邮箱验证码登录网页。</text>
              </view>
              <NavLink v-if="canBindEmail" class="btn" :to="destination('security', 'email')">{{ signedIdentity?.email ? '更换邮箱' : '绑定邮箱' }}</NavLink>
            </view>
            <view class="settings-row">
              <view class="settings-copy"><text>微信</text><text class="muted small">{{ signedIdentity?.wechat_linked ? '已绑定' : '未绑定' }}</text></view>
              <!-- #ifdef MP-WEIXIN -->
              <NavLink v-if="wechatReady && !signedIdentity?.wechat_linked" class="btn" :to="destination('security', 'wechat')">绑定微信</NavLink>
              <!-- #endif -->
            </view>
          </template>
          <view v-if="!account.state.value" class="settings-row">
            <text class="muted">当前未登录</text>
            <NavLink class="btn primary" :to="destination('login', undefined, { nextView: 'settings' })">登录</NavLink>
          </view>
        </view>
        <view class="panel settings-group">
          <text class="panel-head" role="heading" aria-level="2">隐私与公开范围</text>
          <NavLink class="settings-row settings-nav" :to="destination('social', 'profile-edit')">编辑社区主页公开范围</NavLink>
          <NavLink class="settings-row settings-nav" :to="destination('account', 'shares')">管理公开分享</NavLink>
          <NavLink class="settings-row settings-nav" :to="destination('social', 'blocks', { from: 'settings' })">已拉黑的用户</NavLink>
        </view>
        <view class="panel settings-group">
          <text class="panel-head" role="heading" aria-level="2">通知与显示</text>
          <text class="settings-group-copy muted small">事件提醒和动画偏好保存在当前设备。</text>
          <view class="settings-row">
            <text>事件提醒</text>
            <AppSwitch label="事件提醒" :checked="preferences.state.value.reminders"
              @change="preferences.write({ ...preferences.state.value, reminders: $event })" />
          </view>
          <NavLink v-if="live" class="settings-row settings-nav" :to="destination('social', 'messages', { settings: '1' })">设置消息提醒</NavLink>
          <view v-else class="settings-row">
            <text>互动消息提醒</text>
            <AppSwitch label="互动消息提醒" :checked="preferences.state.value.messages"
              @change="preferences.write({ ...preferences.state.value, messages: $event })" />
          </view>
          <view class="settings-row">
            <text>减少滚动动画</text>
            <AppSwitch label="减少滚动动画" :checked="preferences.state.value.reducedMotion"
              @change="preferences.write({ ...preferences.state.value, reducedMotion: $event })" />
          </view>
        </view>
        <view class="panel settings-group">
          <text class="panel-head" role="heading" aria-level="2">帮助与账号请求</text>
          <NavLink id="help-records" class="settings-row settings-nav" :to="destination('account', 'help', { topic: 'records' })"
            @click="rememberHelp('help-records')" @tap="rememberHelp('help-records')">找回记录</NavLink>
          <NavLink id="help-privacy" class="settings-row settings-nav" :to="destination('account', 'help', { topic: 'privacy' })"
            @click="rememberHelp('help-privacy')" @tap="rememberHelp('help-privacy')">隐私与分享说明</NavLink>
          <NavLink class="settings-row settings-nav" :to="destination('account', 'support')">联系客服与使用反馈</NavLink>
          <NavLink v-if="live && account.state.value" class="settings-row settings-nav" :to="destination('account', 'support', { privacy: '1' })">
            <view class="settings-copy"><text>申请注销账号</text><text class="muted small">提交后可在反馈历史查看处理状态。</text></view>
          </NavLink>
          <view v-if="account.state.value" class="settings-row">
            <text class="muted small">退出当前设备后，重新登录可继续查看已保存的内容。</text>
            <button class="btn" @tap="logout">退出登录</button>
          </view>
        </view>
      </view>
    </template>
    <AccountHelp v-else-if="view === 'help'" :topic="query.topic" />
    <FeedbackPanel v-else-if="view === 'support'" :resume="query.resume" :privacy="query.privacy === '1'" />
  </view>
</template>
<style scoped>
.settings-width { max-width: 820px; }
.account-settings { gap: 14px; }
.settings-group { padding: 16px clamp(14px, 3vw, 24px) 8px; }
.settings-group .panel-head { margin-bottom: 8px; font-size: 20px; }
.settings-group-copy { display: block; margin-bottom: 7px; }
.settings-row {
  box-sizing: border-box;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 50px;
  padding: 7px 0;
  color: var(--text);
  text-align: left;
}
.settings-row + .settings-row { border-top: 1px solid #a884aa2e; }
.settings-row > .btn { flex-shrink: 0; }
.settings-copy { display: grid; gap: 3px; min-width: 0; overflow-wrap: anywhere; }
.settings-nav::after {
  flex: 0 0 7px;
  height: 7px;
  margin-right: 3px;
  border-top: 1px solid var(--gold);
  border-right: 1px solid var(--gold);
  transform: rotate(45deg);
  content: '';
}
.settings-nav:active { color: var(--gold); }
@media (min-width: 768px) {
  .settings-account .settings-copy { grid-template-columns: 88px minmax(0, 1fr); align-items: baseline; column-gap: 16px; }
}
.account-overview {
  position:relative; isolation:isolate; overflow:hidden;
  display:grid; grid-template-columns:auto minmax(0,1fr) auto; align-items:center; gap:12px;
  background: linear-gradient(122deg, #2c1936e8, #171020f3);
  border-color: #c69e666b;
  box-shadow: inset 0 1px #dfbd7b30;
}
.account-art { position:absolute; z-index:-1; inset:0; opacity:.78; pointer-events:none; }
.account-art::after { position:absolute; inset:0; content:''; background:linear-gradient(90deg, #271730f5 0%, #271730df 24%, #26172fa3 54%, #17102044 100%); }
.account-name { min-width:0; overflow-wrap:anywhere; gap:4px; }
.recent-report-copy { display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:2; overflow:hidden; }
@media (max-width:360px) { .account-overview { grid-template-columns:auto minmax(0,1fr); } .account-overview > .btn { grid-column:2; justify-self:start; } }
@media (max-width:767px) { .account-art::after { background:linear-gradient(90deg, #271730f0 5%, #271730c9 58%, #17102080 100%); } }
.account-form {
  max-width: 680px;
}
.account-seal { width: 48px; height: 48px; }
.account-preview { position: relative; isolation:isolate; overflow:hidden; background: #2c1d38; overflow-wrap:anywhere; }
.account-links { min-width:0; }
.account-link { display:grid; gap:4px; }
.cover-rail { display:inline-flex; gap:10px; padding:3px 2px; white-space:nowrap; }
.cover-choice { display:grid; gap:5px; width:124px; margin:0; border:1px solid var(--gilt-edge); border-radius:8px; overflow:hidden; color:var(--text); background:#2c1d38; }
.cover-choice[aria-pressed="true"] { border-color:var(--gold); color:var(--gold); }
.cover-image { display:block; position:relative; height:66px; background:linear-gradient(130deg,#44314c,#23152d); }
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
