<script lang="ts">
let previousHomeScroll = 0
</script>

<script setup lang="ts">
import { computed, nextTick, ref, shallowRef, watch } from 'vue'
import { onPageScroll, onShow } from '@dcloudio/uni-app'
import AppShell from '../../components/AppShell.vue'
import SceneImage from '../../components/SceneImage.vue'
import { scenes } from '../../shared/artwork'
import { usePageMotion } from '../../shared/pageMotion'
import { useReducedMotion } from '../../shared/reducedMotion'
import AppIcon from '../../components/AppIcon.vue'
import NavLink from '../../components/NavLink.vue'
import ToolCard from '../../components/ToolCard.vue'
import SectionHeading from '../../components/SectionHeading.vue'
import SelectField from '../../components/SelectField.vue'
import { defaultProfile, refreshBirthProfiles } from '../../features/account/state'
import { concerns } from '../../features/catalog/concerns'
import { reportThemeTarget } from '../../features/ai/reportThemes'
import ConcernGrid from '../../features/catalog/ConcernGrid.vue'
import TopicsList from '../../features/catalog/TopicsList.vue'
import ZodiacBadge from '../../features/catalog/ZodiacBadge.vue'
import { useCalendar, useFortunePeriod, type FortunePeriod } from '../../features/catalog/remote'
import { todaySignOptions, useTodaySubject } from '../../features/calendar/todaySubject'
import { activateToday, todayClock } from '../../features/calendar/todayClock'
import { usePersonalDaily } from '../../features/charts/personalDaily'
import { useDailyTarot } from '../../features/divination/dailyTarot'
import ResultLinks from '../../features/divination/ResultLinks.vue'
import { loadReadingSummaries, readings, type Reading } from '../../features/divination/records'
import { continuableDrafts, experienceNames } from '../../features/divination/draft'
import { hydrateConversation, refreshConversations } from '../../features/ai/remote'
import { loadReportTemplates } from '../../features/ai/reports'
import { officialRoles, roleForReading, sessions, type Session } from '../../features/ai/state'
import { currentTerm } from '../../features/calendar/terms'
import { events, happensOn, refreshCalendarEvents } from '../../features/calendar/events'
import { ApiError, api, apiMessage, identity, live, restoreIdentity } from '../../shared/api'
import { destination, go } from '../../shared/navigation'
import { dateKey, displayDate, parseDate } from '../../shared/storage'

const { day: date, record: daily, action: dailyAction, loading: dailyLoading, error: dailyError, reload: reloadDaily } = useDailyTarot()
const term = computed(() => currentTerm(parseDate(date.value)))
const { sign, personal, subject, chooseSign, togglePersonal } = useTodaySubject()
const signOptions = todaySignOptions
const { result: fortune, loading: fortuneLoading, failed: fortuneFailed, retry: retryFortune } = useFortunePeriod(sign, date, ref<FortunePeriod>('today'))
const calendar = useCalendar(date)
const analysisZone = computed(() => todayClock.value.timezone)
const { result: personalResult, pending: personalLoading, issue: personalIssue, retry: retryPersonal } = usePersonalDaily(date, analysisZone, defaultProfile, personal)
const personalTarget = computed(() => destination('today', 'personal', {
  date: date.value, timezone: analysisZone.value, id: defaultProfile.value?.id, sample: defaultProfile.value ? undefined : '1', from: 'home',
}))
const member = computed(() => !live || (!!identity.value && !identity.value.is_guest))
const eventCount = computed(() => member.value ? events.state.value.filter(event => happensOn(event, date.value)).length : 0)
const annualTarget = computed(() => destination('charts', 'bazi', {
  chapter: 'annual', year: date.value.slice(0, 4), id: defaultProfile.value?.id, sample: defaultProfile.value ? undefined : '1',
}))
const fortuneTarget = computed(() => destination('today', 'fortune', {
  sign: sign.value.id, date: date.value, timezone: analysisZone.value, from: 'home',
  revision: fortune.value?.revision ? String(fortune.value.revision) : undefined,
}))
const calendarTarget = computed(() => destination('today', 'calendar', { date: date.value, timezone: analysisZone.value, from: 'home' }))
const dailyTarget = destination('divination', 'daily', { from: 'home' })

const draftItems = computed(() => continuableDrafts().slice(0, 3))
const latest = shallowRef<Reading[]>()
const recentResults = computed(() => {
  const local = readings.state.value
  const items = (latest.value ? [...latest.value.filter(item => local.some(saved => saved.id === item.id)), ...local.filter(item => !item.online)] : local)
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt))
  const byKind = items.filter((item, index) => items.findIndex(other => other.kind === item.kind) === index)
  const first = byKind.slice(0, 2)
  const dailyResult = byKind.find(item => item.kind === 'daily')
  return dailyResult && !first.includes(dailyResult) ? [...first, dailyResult] : first
})
const recentChats = computed(() => sessions.state.value.filter(item => !item.archived).sort((a, b) => b.updated.localeCompare(a.updated)).slice(0, 2))
type AvailableRole = { id: string; model_available: boolean; reading_kinds: string[] }
const availableRoles = shallowRef<AvailableRole[]>([])
const homeRoles = computed(() => officialRoles.filter(role => availableRoles.value.some(item => item.id === role.id)).slice(0, 3))
const recentAiSource = computed(() => recentResults.value.find(item =>
  item.online && availableRoles.value.some(role => role.id === roleForReading(item.kind) && role.reading_kinds.includes(item.kind))))
const opening = ref('')
const activityMessage = ref('')

const quickTools = computed(() => [
  { title: '塔罗占卜', description: '选牌阵，按牌位查看解读', glyph: '✧', to: destination('divination', 'tarot') },
  { title: '六爻问事', description: '投三钱或手动录爻', glyph: '䷀', to: destination('divination', 'liuyao') },
  { title: '占卜问签', description: '按处境抽一则原创短签', glyph: '籤', to: destination('divination', 'oracle') },
  { title: '十二星座图鉴', description: '查星座或核对临界生日', glyph: '♈', to: destination('explore', 'zodiac') },
  { title: '八字流年', description: defaultProfile.value ? '使用默认档案看流年' : '查看一份流年例盘', glyph: '☯', to: annualTarget.value },
  { title: '老黄历', description: '查询日期、传统宜忌与时辰', glyph: '☼', to: destination('today', 'almanac', { date: date.value }) },
])
const reportAvailable = ref(false)
const discoveries = computed(() => [
  { title: '星座配对', description: '按元素、属性和角距比较两种表达方式', glyph: '◎', to: destination('explore', 'compatibility') },
  { title: '六爻对照例盘', description: '查看家人之贲的世应、旬空和取用依据', glyph: '䷀', to: destination('divination', 'liuyao', { example: '1' }) },
  ...(reportAvailable.value ? [{ title: '报告目录', description: '查看开放的报告样例及所需记录', glyph: '▧', to: destination('ai', 'reports') }] : []),
])
const reducedMotion = useReducedMotion()
const backdropStyle = { '--home-art': `url(${scenes.home.desktop})` }
const entering = usePageMotion()

function clockLabel(value: string) {
  if (!value) return ''
  if (value.length === 10) return displayDate(value)
  const instant = new Date(value)
  if (!Number.isFinite(instant.getTime())) return ''
  return displayDate(dateKey(instant)) + ' ' + [instant.getHours(), instant.getMinutes()].map(part => String(part).padStart(2, '0')).join(':')
}
watch(() => identity.value?.id, () => {
  latest.value = undefined
  activityMessage.value = ''
})

async function refreshHome() {
  await restoreIdentity()
  if (live) {
    const owner = identity.value?.id
    void api<AvailableRole[]>('/ai/roles')
      .then(roles => { availableRoles.value = roles.filter(role => role.model_available) })
      .catch(() => { availableRoles.value = [] })
    void loadReportTemplates()
      .then(templates => { reportAvailable.value = templates.some(template => template.base_available) })
      .catch(() => { reportAvailable.value = false })
    if (owner) void Promise.allSettled([loadReadingSummaries({ limit: 8 }), loadReadingSummaries({ kind: 'daily', limit: 1 })])
      .then(([results, dailyResult]) => {
        if (identity.value?.id !== owner || results.status !== 'fulfilled') return
        latest.value = [...results.value.items, ...(dailyResult.status === 'fulfilled' ? dailyResult.value.items : [])]
      })
    void Promise.allSettled([refreshBirthProfiles(), refreshConversations(), refreshCalendarEvents()])
  }
}

onShow(() => {
  activateToday()
  if (previousHomeScroll) {
    const scrollTop = previousHomeScroll
    void nextTick(() => { uni.pageScrollTo({ scrollTop, duration: 0 }) })
  }
  void refreshHome()
})
onPageScroll(({ scrollTop }) => { previousHomeScroll = scrollTop })

async function openActivity(item: Reading | Session, kind: 'result' | 'chat') {
  if (opening.value) return
  opening.value = item.id
  activityMessage.value = ''
  const owner = identity.value?.id
  try {
    if (item.online && kind === 'chat') await hydrateConversation(item.id)
    if (identity.value?.id !== owner) return
    await go(kind === 'result' ? destination('account', 'result', { id: item.id, from: 'home' }) : destination('ai', 'chat', { id: item.id }))
  } catch (cause) {
    if (identity.value?.id !== owner) return
    if (cause instanceof ApiError && cause.status === 404) {
      if (kind === 'chat') sessions.write(sessions.state.value.filter(chat => chat.id !== item.id))
      activityMessage.value = kind === 'result' ? '这份体验已删除或当前账号无权查看。' : '这段对话已删除或当前账号无权查看。'
    } else activityMessage.value = apiMessage(cause)
  } finally {
    opening.value = ''
  }
}
function seeTools() {
  uni.pageScrollTo({
    selector: '#home-tools',
    duration: reducedMotion.value ? 0 : 260,
    fail: () => go(destination('explore')),
  })
}
</script>

<template>
  <AppShell section="home" :entering="entering">
    <template #backdrop>
      <view class="home-backdrop" :style="backdropStyle" aria-hidden="true">
        <!-- #ifdef H5 -->
        <view class="nebula-band" />
        <view class="nebula-band nebula-lower" />
        <!-- #endif -->
        <view class="hero-art"><SceneImage scene="home" priority /></view>
      </view>
    </template>

    <view class="content-width hero-layout">
        <view class="hero-copy">
          <text class="hero-title">
            <text class="title-line">窥天地玄机，</text>
            <text class="title-line">知人生万象</text>
          </text>
          <view class="actions hero-actions">
            <button v-if="!daily && (dailyLoading || dailyError)" class="btn primary" :disabled="dailyLoading" @tap="reloadDaily">
              {{ dailyLoading ? '正在读取日签…' : '重试读取日签' }}
            </button>
            <NavLink v-else class="btn primary" :to="dailyTarget">{{ dailyAction }}</NavLink>
            <button class="btn secondary-button" @tap="seeTools">常用工具</button>
          </view>
          <text v-if="dailyError" class="block small hero-daily-status" role="status">
            {{ daily ? '当前显示 ' + displayDate(date) + ' 的日签缓存。' : '暂时无法读取今天的日签。' }}
          </text>
        </view>

        <view class="home-panel today-card">
          <view class="today-heading">
            <text class="gold small today-date">{{ displayDate(date) }}</text>
            <text class="section-title today-subject">{{ subject }}</text>
          </view>
          <view class="today-main">
            <AppIcon v-if="personal" name="personal" class="today-glyph" />
            <ZodiacBadge v-else :sign="sign" small />
            <view class="today-copy">
              <template v-if="personal">
                <text v-if="personalResult" class="block today-result">{{ personalResult.editorial.focus }}</text>
                <text v-if="personalIssue" class="block muted small" role="status">{{ personalIssue }}</text>
                <text v-else-if="personalLoading && !personalResult" class="muted" role="status">正在读取当天行运…</text>
              </template>
              <template v-else>
                <text v-if="fortuneLoading" class="muted" role="status">正在读取今日指引…</text>
                <template v-else>
                  <text class="block today-result">{{ fortune?.summary || sign.prompt }}</text>
                  <text v-if="fortune?.availability !== 'published'" class="block muted small">
                    {{ fortuneFailed ? '今日稿件暂不可读 · 星座图鉴' : live ? '今日暂无发布稿 · 星座图鉴' : '星座图鉴 · 常驻指引' }}
                  </text>
                </template>
              </template>
            </view>
          </view>
          <view class="today-controls">
            <view class="today-actions">
              <NavLink class="link today-detail" :to="personal ? personalTarget : fortuneTarget">看今日详情</NavLink>
              <button v-if="defaultProfile" class="link today-switch" @tap="togglePersonal">{{ personal ? '切到星座' : '切到我的行运' }}</button>
              <NavLink v-else-if="!member" class="link today-switch" :to="destination('login', undefined, { next: 'home' })">登录看我的行运</NavLink>
              <NavLink v-else class="link today-switch" :to="personalTarget">看行运样例</NavLink>
              <button v-if="personal ? personalIssue : fortuneFailed" class="link" @tap="personal ? retryPersonal() : retryFortune()">重试读取</button>
            </view>
            <SelectField
              v-if="!personal"
              class="today-sign"
              label="星座"
              :model-value="sign.id"
              :options="signOptions"
              @update:model-value="chooseSign"
            />
          </view>
          <view class="today-shortcuts">
            <NavLink class="today-shortcut" :to="calendarTarget">
              <AppIcon name="calendar" class="shortcut-icon" />
              <view><text class="block">星象日历</text><text class="muted small">{{ calendar?.moon_phase?.name || term.title }}</text></view>
            </NavLink>
            <NavLink class="today-shortcut" :to="destination('account', 'events')">
              <AppIcon name="write" class="shortcut-icon" />
              <view><text class="block">私人事件</text><text class="muted small">{{ member ? '今日 ' + eventCount + ' 条' : '登录后查看' }}</text></view>
            </NavLink>
            <NavLink class="today-shortcut" :to="annualTarget">
              <AppIcon name="bazi" class="shortcut-icon" />
              <view><text class="block">八字流年</text><text class="muted small">{{ defaultProfile ? '年度主题' : '查看例盘' }}</text></view>
            </NavLink>
          </view>
        </view>
    </view>

    <view class="content-width home-content">
      <view class="section-block tool-section home-concerns">
        <SectionHeading title="你想了解什么？" :to="destination('explore')" action="探索全部" />
        <ConcernGrid />
        <view v-if="reportAvailable" class="stack home-report-themes">
          <SectionHeading title="主题报告" :to="destination('ai', 'reports')" action="报告目录" />
          <view class="chips"><NavLink v-for="item in concerns" :key="item.id" class="chip" :to="reportThemeTarget(item.id)">{{ item.title }}</NavLink></view>
        </view>
      </view>

      <view class="section-block tool-section home-quick">
        <view id="home-tools" class="page-scroll-anchor" aria-hidden="true"></view>
        <SectionHeading title="常用工具" :to="destination('explore')" />
        <view class="quick-grid">
          <ToolCard v-for="tool in quickTools" :key="tool.title" v-bind="tool" feature plain />
        </view>
      </view>
      <view v-if="draftItems.length || recentChats.length || recentResults.length || opening || activityMessage" class="section-block home-activity">
        <view class="home-panel stack continue-panel">
          <SectionHeading title="继续上次" />
          <text v-if="activityMessage" class="notice" role="status">{{ activityMessage }}</text>
          <NavLink v-for="item in draftItems" :key="item.kind" class="row-link continue-row" :to="item.to">
            <view><text>{{ item.title }}</text><text class="muted block small">{{ clockLabel(item.time) ? clockLabel(item.time) + ' · ' : '' }}{{ item.status }}</text></view>
          </NavLink>
          <button v-for="item in recentChats" :key="item.id" class="row-link continue-row continue-button"
            role="button" tabindex="0" :disabled="!!opening" @tap="openActivity(item, 'chat')"
            @keydown.enter.prevent="openActivity(item, 'chat')" @keydown.space.prevent="openActivity(item, 'chat')">
            <view><text>AI 对话</text><text class="muted block small">{{ clockLabel(item.updated) }} · {{ availableRoles.some(role => role.id === item.roleId) ? '继续对话' : '回看会话' }}</text></view>
          </button>
          <text v-if="!draftItems.length && !recentChats.length" class="muted small">暂无草稿或可继续的会话。</text>
        </view>
        <view class="home-panel stack">
          <SectionHeading title="近期结果" :to="destination('account', 'records')" action="全部记录" />
          <button v-for="item in recentResults" :key="item.id" class="row-link continue-row continue-button"
            role="button" tabindex="0" :disabled="!!opening" @tap="openActivity(item, 'result')"
            @keydown.enter.prevent="openActivity(item, 'result')" @keydown.space.prevent="openActivity(item, 'result')">
            <view><text>{{ experienceNames[item.kind] || '体验结果' }}</text><text class="muted block small">{{ clockLabel(item.kind === 'daily' ? item.date : item.createdAt) }} · {{ item.saved ? '已保存' : '已完成' }}</text></view>
          </button>
          <text v-if="!recentResults.length" class="muted small">暂无已完成的体验。</text>
        </view>
      </view>

      <view class="section-block">
        <SectionHeading title="发现" :to="destination('explore')" action="更多工具" />
        <ResultLinks from="home" />
        <view class="cols-3">
          <ToolCard v-for="tool in discoveries" :key="tool.title" v-bind="tool" plain />
        </view>
      </view>

      <view v-if="homeRoles.length" class="section-block home-panel home-ai">
        <SectionHeading title="AI 对话" :to="destination('ai')" action="查看角色" />
        <view class="role-links">
          <NavLink
            v-for="role in homeRoles"
            :key="role.id"
            class="home-role plain-card"
            :to="destination('ai', 'role', { id: role.id })"
          >
            <AppIcon :glyph="role.glyph" />
            <view>
              <text class="block">{{ role.name }}</text>
              <text class="muted small">{{ role.specialty }}</text>
            </view>
          </NavLink>
        </view>
        <view class="actions">
          <NavLink
            class="btn primary"
            :to="recentAiSource ? destination('ai', 'new', { source: recentAiSource.id, role: roleForReading(recentAiSource.kind) }) : destination('ai', 'new')"
          >
            {{ recentAiSource ? '询问最近结果' : '新建对话' }}
          </NavLink>
        </view>
      </view>
    </view>
    <view class="content-width section-block home-topics"><TopicsList /></view>
  </AppShell>
</template>

<style scoped>
.home-backdrop {
  position: absolute;
  inset: 0;
  overflow: hidden;
  pointer-events: none;
  background:
    radial-gradient(ellipse at 8% 48%, #3921407a, transparent 55%),
    radial-gradient(ellipse at 82% 87%, #3c224980, transparent 55%),
    linear-gradient(#160e20, #1a1122 58%, #160d1d);
}
.nebula-band {
  position: absolute;
  inset: 0 0 25%;
  overflow: hidden;
  opacity: 0.46;
  mix-blend-mode: screen;
  -webkit-mask-image: linear-gradient(transparent, #000 25%, #000 72%, transparent);
  mask-image: linear-gradient(transparent, #000 25%, #000 72%, transparent);
}
.nebula-lower {
  top: 43%;
  bottom: -17%;
  transform: scaleX(-1);
  opacity: 0.56;
}
.nebula-band::before {
  /* Sample the fog at the right edge, beyond the armillary sphere. */
  position: absolute;
  top: -28%;
  left: -250%;
  width: 350%;
  height: 205%;
  content: '';
  background: var(--home-art) 0 0 / 100% 100% no-repeat;
}
.hero-art {
  position: absolute;
  top: -58px;
  left: 43%;
  width: clamp(840px, 78vw, 1200px);
  height: clamp(560px, 52vw, 800px);
  transform: translateX(-50%);
  filter: brightness(1.12) contrast(1.045);
  -webkit-mask-image: linear-gradient(90deg, transparent, #000 24%, #000 81%, transparent);
  mask-image: linear-gradient(90deg, transparent, #000 24%, #000 81%, transparent);
}
.hero-layout {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(370px, .84fr);
  align-items: center;
  min-height: clamp(390px, 34vw, 500px);
  gap: clamp(24px, 5vw, 78px);
  padding: 28px 0;
}
.hero-copy::before {
  display: block;
  width: clamp(94px, 15vw, 184px);
  height: 2px;
  margin-bottom: clamp(13px, 1.8vw, 23px);
  content: '';
  background: linear-gradient(90deg, #e8bf76, #f5d9a6 11%, #a5753d 39%, transparent 95%);
  box-shadow: 0 1px #331e2c, 0 0 12px #d7a45644;
}
.hero-title {
  display: block;
  font: 600 clamp(36px, 4.15vw, 62px) / 1.13 var(--serif);
  letter-spacing: 0.04em;
  color: #fff3e4;
  text-shadow:
    0 1px #af795994,
    0 3px 1px #190c1b,
    0 0 3px #000,
    0 0 8px #000,
    0 0 17px #000,
    0 0 30px #000,
    0 0 44px #000e;
}
.title-line {
  display: block;
}
.title-line + .title-line { color: #f4dfbd; }
.hero-actions { margin-top: 23px; }
.hero-daily-status { margin-top: 5px; color: #f7e8d5; }
.hero-actions .btn {
  min-height: 51px;
  padding: 0 21px;
  font: 650 17px/1.2 var(--serif);
}
.hero-actions .secondary-button {
  color: #f8e8d1;
  background: linear-gradient(160deg, #74503824, #170e2370 76%);
  border-color: #cfaa7776;
  box-shadow: inset 0 1px #f9d8a12f, 0 4px 12px #08040d8e;
}
.home-panel {
  position: relative;
  min-width: 0;
  border: 1px solid #b58b626b;
  border-radius: 12px;
  background: var(--translucent-card);
  box-shadow: inset 0 1px #ffda9c24, inset 0 -1px #10081b8f, 0 7px 21px #0a040e57;
  padding: 16px;
}
.home-panel::before {
  position: absolute;
  top: -1px;
  left: 13px;
  width: 107px;
  height: 1px;
  background: linear-gradient(90deg, #f0cca5cb, transparent);
  pointer-events: none;
  content: '';
}
.today-card {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-items: center;
  gap: 12px;
  padding: 17px 19px;
  border: 1px solid #a67d607e;
  border-radius: 12px;
  background: var(--silk-weave), radial-gradient(ellipse at 7% 0%, #483040ee, #24192aef 64%, #1b1325f5);
  box-shadow: inset 0 1px #ffda9c28, inset 0 -1px #10081b8f, 0 7px 21px #0a040e57;
}
.today-card :deep(.select-field) {
  background-color: #181124ad;
}
.today-heading {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  align-items: baseline;
  justify-content: space-between;
}
.today-main {
  display: flex;
  align-items: center;
  gap: 13px;
}
.today-glyph {
  flex: 0 0 49px;
  width: 49px;
  height: 49px;
}
.home-shell .today-glyph { filter: drop-shadow(0 2px 3px #0a050d) drop-shadow(0 0 9px #dba8624d); }
.today-copy { min-width: 0; }
.today-result { color: #f9ecd9; line-height: 1.55; overflow-wrap: anywhere; }
.today-subject { overflow-wrap: anywhere; }
.today-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 12px;
}
.today-sign { flex: 1; min-width: 132px; }
.today-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 12px;
}
.today-actions .link { min-height: 36px; display: inline-flex; align-items: center; }
.today-detail { font-weight: 650; }
.today-switch.link { color: var(--muted); }
.today-shortcuts {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  padding-top: 8px;
  border-top: 1px solid #b58b6259;
}
.today-shortcut { display: flex; align-items: center; gap: 6px; min-height: 45px; line-height: 1.38; color: #f7e8d5; }
.shortcut-icon.app-icon { width: 24px; height: 24px; }
.home-activity { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; align-items: start; }
.continue-row { min-height: 48px; text-align: left; }
.continue-button { width: 100%; margin: 0; color: inherit; font: inherit; background: transparent; border-radius: 0; }
.home-content {
  position: relative;
}
.home-report-themes { margin-top: 18px; }
.home-topics { position: relative; }
.tool-section {
  position: relative;
}
.quick-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 12px;
}
.home-ai {
  gap: 18px;
}
.role-links {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}
.home-role {
  display: flex;
  align-items: center;
  gap: 12px;
  border-width: 1px;
  border-style: solid;
  border-radius: 9px;
  padding: 12px;
}
.home-role .app-icon {
  width: 34px;
  height: 34px;
}
@media (max-width: 1110px) {
  .quick-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
@media (max-width: 767px) {
  .home-content { display: flex; flex-direction: column; }
  .home-activity { order: -3; }
  .home-quick { order: -2; }
  .home-concerns { order: -1; }
  .nebula-band {
    display: none;
  }
  .hero-art {
    /* Keep the brass instrument inside the space above the title at every phone width. */
    top: 0;
    left: 50%;
    width: min(76vw, 420px);
    height: min(114vw, 630px);
    filter: none;
    -webkit-mask-image: radial-gradient(ellipse 50% 65% at 50% 26%, #000 68%, transparent);
    mask-image: radial-gradient(ellipse 50% 65% at 50% 26%, #000 68%, transparent);
  }
  .hero-layout {
    grid-template-columns: minmax(0, 1fr);
    gap: 14px;
    min-height: 0;
    padding: min(33vw, 182px) 0 8px;
  }
  .hero-copy {
    text-align: center;
  }
  .hero-copy::before {
    height: 1px;
    margin: 0 auto 13px;
    background: var(--gold-rule);
  }
  .hero-title {
    font-size: clamp(27px, 7.2vw, 46px);
  }
  .hero-actions {
    justify-content: center;
    margin-top: 13px;
  }
  .hero-actions .btn {
    min-height: 44px;
    padding: 0 12px;
    font-size: 15px;
  }
  .today-card {
    grid-template-columns: minmax(0, 1fr);
    gap: 10px;
    padding: 14px;
  }
  .today-glyph {
    flex-basis: 38px;
    width: 38px;
    height: 38px;
  }
  .today-shortcuts { gap: 5px; }
  .today-shortcut { display: grid; justify-items: center; gap: 3px; text-align: center; font-size: 13px; }
  .home-activity { grid-template-columns: minmax(0, 1fr); }
  .quick-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 9px;
  }
  .role-links {
    grid-template-columns: minmax(0, 1fr);
    gap: 8px;
  }
}
/* #ifdef H5 */
@media (min-width: 768px) {
  .hero-art { top: 0; left: 72%; width: clamp(900px, 100vw, 1536px); height: clamp(600px, 66.6667vw, 1024px); }
  .hero-layout { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0; min-height: 0; padding: 0; }
  .hero-copy { display: grid; align-content: center; justify-items: start; min-height: clamp(365px, 36vw, 520px); padding: 36px 0; }
  .hero-title { font-size: clamp(41px, 4.8vw, 74px); }
  .today-card { grid-column: 1 / -1; grid-template-columns: minmax(126px, .7fr) minmax(0, 1.85fr) minmax(0, 1.7fr); column-gap: clamp(12px, 2.6vw, 37px); }
  .today-heading { display: grid; justify-content: start; gap: 6px; }
  .today-controls { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: end; gap: 14px; }
  .today-sign { grid-column: 1; grid-row: 1; }
  .today-controls .today-actions:only-child { grid-column: 1 / -1; }
  .today-actions { display: grid; gap: 3px; }
  .today-actions .link { min-height: 28px; }
  .today-shortcuts { grid-column: 1 / -1; gap: 14px; }
}
@media (min-width: 768px) and (max-width: 970px) {
  .today-controls { grid-template-columns: minmax(0, 1fr); }
}
/* #endif */
</style>
