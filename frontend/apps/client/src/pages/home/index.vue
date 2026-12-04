<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch, type ComponentPublicInstance } from 'vue'
import { onHide, onPageScroll, onShow } from '@dcloudio/uni-app'
import AppShell from '../../components/AppShell.vue'
import AppIcon from '../../components/AppIcon.vue'
import NavLink from '../../components/NavLink.vue'
import SceneImage from '../../components/SceneImage.vue'
import SectionHeading from '../../components/SectionHeading.vue'
import SelectField from '../../components/SelectField.vue'
import ZodiacBadge from '../../features/catalog/ZodiacBadge.vue'
import { defaultProfile, profiles, refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { refreshConversations } from '../../features/ai/remote'
import { sessions } from '../../features/ai/state'
import { activateToday, todayClock } from '../../features/calendar/todayClock'
import { todaySignOptions as signOptions, usePublicHomeSign } from '../../features/calendar/todaySubject'
import { useFortunePeriod, type FortunePeriod } from '../../features/catalog/remote'
import { finishHomeReturn, recordHomeStage, usePublishedCopy, type HomeTask } from '../../features/catalog/contentOps'
import { signs } from '../../features/catalog/zodiac'
import { usePersonalDaily } from '../../features/charts/personalDaily'
import { continuableDrafts, experienceNames } from '../../features/divination/draft'
import { useDailyTarot } from '../../features/divination/dailyTarot'
import { loadReadingSummaries, readings } from '../../features/divination/records'
import { identity, live, restoreIdentity } from '../../shared/api'
import { scenes } from '../../shared/artwork'
import { destination } from '../../shared/navigation'
import { usePageMotion } from '../../shared/pageMotion'
import { displayDate } from '../../shared/storage'

const entering = usePageMotion()
const homeTasks = ['today', 'tarot', 'natal'] as const
const copy = usePublishedCopy('home', ref(homeTasks))
const taskByEntry: Record<string, HomeTask> = { 'home-today': 'today', 'home-tarot': 'tarot', 'home-natal-sample': 'natal' }
const backdropStyle = { '--home-art': `url(${scenes.home.desktop})` }
const date = computed(() => todayClock.value.day)
const profileStatus = ref<'loading' | 'ready' | 'error'>(live ? 'loading' : 'ready')
const resolvingProfile = computed(() => !defaultProfile.value && profileStatus.value !== 'ready')
const personal = computed(() => !!defaultProfile.value)
const publicMode = computed(() => profileStatus.value === 'ready' && profiles.state.value.length === 0)
const needsDefault = computed(() => profileStatus.value === 'ready' && profiles.state.value.length > 0 && !defaultProfile.value)
const { sign: publicSign, manual, chooseSign } = usePublicHomeSign(date, publicMode)
const { result: fortune, loading: fortuneLoading, failed: fortuneFailed, retry: retryFortune } = useFortunePeriod(publicSign, date, ref<FortunePeriod>('today'))
const analysisZone = computed(() => todayClock.value.timezone)
const { result: personalResult, pending: personalLoading, issue: personalIssue, retry: retryPersonal } = usePersonalDaily(date, analysisZone, defaultProfile, personal)
const birthSun = computed(() => personalResult.value?.facts.natal.planets.find(planet => planet.id === 'sun'))
const profileSign = computed(() => signs.find(item => item.id === birthSun.value?.sign))
const signNeedsTime = computed(() => (birthSun.value?.range?.signs.length ?? 0) > 1)
const shownSign = computed(() => personal.value ? profileSign.value : publicSign.value)
const member = computed(() => !live || (!!identity.value && !identity.value.is_guest))
const personalTarget = computed(() => destination('today', 'personal', {
  date: date.value, timezone: analysisZone.value, id: defaultProfile.value?.id, from: 'home',
}))
const fortuneTarget = computed(() => {
  const signId = shownSign.value?.id
  const edition = publicMode.value && fortune.value?.sign === signId ? fortune.value : undefined
  return destination('today', 'fortune', {
    sign: signId, date: date.value, timezone: analysisZone.value, from: 'home',
    revision: edition?.revision ? String(edition.revision) : undefined,
    contentRevision: edition?.content_revision ? String(edition.content_revision) : undefined,
  })
})
const calendarTarget = computed(() => destination('today', 'calendar', { date: date.value, timezone: analysisZone.value, from: 'home' }))
const natalTarget = computed(() => destination('charts', 'astro', { id: savedProfiles.value[0]?.id, from: 'home' }))
const { action: dailyAction } = useDailyTarot()
const quickTools = [
  { title: '塔罗', glyph: '✧', view: 'tarot' },
  { title: '六爻', glyph: '䷀', view: 'liuyao' },
  { title: '星骰', glyph: '⚄', view: 'dice' },
  { title: '解梦', glyph: '☽', view: 'dream' },
].map(item => ({ ...item, to: destination('divination', item.view, { from: 'home' }) }))
const directories = [
  { title: '更多工具', description: '按问题找工具，也可搜索名称', glyph: '◇', shelf: 'tools' },
  { title: '报告目录', description: '按主题挑选，用自己的记录生成报告', glyph: '▧', shelf: 'reports' },
]
const historyIds = shallowRef<string[]>()
const recent = computed(() => {
  const draft = continuableDrafts()[0]
  if (draft) return { ...draft, to: { ...draft.to, query: { ...draft.to.query, from: 'home' } } }
  const record = readings.state.value.filter(item => !item.online || !historyIds.value || historyIds.value.includes(item.id))
    .slice().sort((a, b) => b.createdAt.localeCompare(a.createdAt))[0]
  const chat = sessions.state.value.filter(item => !item.archived).sort((a, b) => b.updated.localeCompare(a.updated))[0]
  if (chat && (!record || Date.parse(chat.updated) > Date.parse(record.createdAt))) {
    return { title: chat.title, status: '回看对话', to: destination('ai', 'chat', { id: chat.id, from: 'home' }) }
  }
  if (record) return { title: record.title || experienceNames[record.kind], status: '回看结果', to: destination('account', 'result', { id: record.id, from: 'home' }) }
})
let homeRefresh = 0
async function refreshHome() {
  if (!live) return
  const run = ++homeRefresh
  profileStatus.value = 'loading'
  try {
    await restoreIdentity(false, true)
    if (run !== homeRefresh) return
    const owner = identity.value?.id
    if (owner) void loadReadingSummaries({ limit: 8 }).then(({ items }) => {
      if (identity.value?.id === owner) historyIds.value = items.map(item => item.id)
    }).catch(() => { /* Keep the account's cached activity. */ })
    void refreshConversations().catch(() => undefined)
    await refreshBirthProfiles()
    if (run === homeRefresh) profileStatus.value = 'ready'
  } catch {
    if (run === homeRefresh) profileStatus.value = 'error'
  }
}
watch(() => identity.value?.id, () => {
  historyIds.value = undefined
  void refreshHome()
}, { flush: 'sync' })

const frame = ref<ComponentPublicInstance>()
// #ifdef H5
// Move the same links so their focus order follows the layout at both widths.
const desktopShortcutsHost = ref<ComponentPublicInstance>()
const desktopShortcutsElement = computed(() => desktopShortcutsHost.value?.$el as HTMLElement | undefined)
const desktopViewport = window.matchMedia('(min-width: 768px)')
const desktopHome = ref(desktopViewport.matches)
function syncHomeLayout() { desktopHome.value = desktopViewport.matches }
onMounted(() => desktopViewport.addEventListener('change', syncHomeLayout))
onBeforeUnmount(() => desktopViewport.removeEventListener('change', syncHomeLayout))
// #endif
let scroll = 0
let departure: { top: number; trigger?: string } | undefined
function remember(id?: string) {
  let top = scroll
  // #ifdef H5
  top = window.scrollY
  // #endif
  departure = { top, trigger: id }
  const task = id && taskByEntry[id]
  if (task) {
    recordHomeStage(task, 'exposure')
    recordHomeStage(task, 'action')
  }
}
function rememberLink(event: Event) {
  // #ifdef H5
  const link = event.target instanceof Element ? event.target.closest('a') : null
  if (link) remember(link.id)
  // #endif
}
onPageScroll(({ scrollTop }) => { scroll = scrollTop })
const exposures: ReturnType<typeof uni.createIntersectionObserver>[] = []
function disconnectExposures() {
  for (const observer of exposures.splice(0)) observer.disconnect()
}
onHide(disconnectExposures)
onShow(async () => {
  activateToday()
  void refreshHome()
  const previous = departure
  const previousTask = previous?.trigger && taskByEntry[previous.trigger]
  if (previousTask) finishHomeReturn(previousTask)
  await nextTick()
  disconnectExposures()
  for (const [id, task] of Object.entries(taskByEntry)) {
    const observer = uni.createIntersectionObserver(undefined)
    observer.relativeToViewport().observe('#' + id, entry => {
      if (entry.intersectionRatio > 0) recordHomeStage(task, 'exposure')
    })
    exposures.push(observer)
  }
  if (!previous) return
  // #ifdef H5
  requestAnimationFrame(() => requestAnimationFrame(() => {
    const root = frame.value?.$el as HTMLElement | undefined
    if (!root?.isConnected) return
    window.scrollTo(0, previous.top)
    if (previous.trigger) root.querySelector<HTMLElement>('#' + CSS.escape(previous.trigger))?.focus({ preventScroll: true })
  }))
  // #endif
  // #ifdef MP-WEIXIN
  uni.pageScrollTo({ scrollTop: previous.top, duration: 0 })
  // #endif
})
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
    <view ref="frame" class="content-width" @click.capture="rememberLink">
      <view class="home-first">
        <view class="hero-copy">
          <text class="hero-title content-title" role="heading" aria-level="1">窥天地玄机，<text class="title-line">知人生万象</text></text>
        </view>
        <view class="home-panel today-card">
          <view class="today-reading">
            <view class="today-emblem">
              <ZodiacBadge v-if="shownSign" :sign="shownSign" small />
              <AppIcon v-else name="personal" class="today-glyph" />
            </view>
            <view class="today-heading">
              <text v-if="resolvingProfile || needsDefault" class="today-subject content-title">今日运势</text>
              <text v-else-if="personal" class="today-subject content-title">{{ defaultProfile?.name }}的今日行运</text>
              <SelectField v-else-if="publicSign" inline label="切换星座"
                :model-value="publicSign.id" :options="signOptions" @update:model-value="chooseSign" />
              <text class="today-date">{{ displayDate(date) }}</text>
            </view>
            <view class="today-copy">
              <template v-if="resolvingProfile">
                <text class="muted" role="status">{{ profileStatus === 'error' ? '暂时无法读取默认档案。' : '正在读取默认档案…' }}</text>
                <button v-if="profileStatus === 'error'" class="link today-retry" @tap="refreshHome">重试读取</button>
              </template>
              <text v-else-if="needsDefault" class="block today-result">选一份默认档案，查看对应的星座和今日行运。</text>
              <template v-else-if="personal">
                <template v-if="personalResult">
                  <text class="block today-result">{{ personalResult.editorial.focus }}</text>
                  <view class="today-basis">
                    <text class="muted small">默认档案{{ profileSign ? ' · ' + profileSign.name : signNeedsTime ? ' · 太阳星座待确认' : '' }}</text>
                    <text v-if="personalResult.index?.overall != null" class="gold small">参考指数 {{ personalResult.index.overall }} / 100</text>
                    <text v-else-if="personalResult.index && !signNeedsTime" class="muted small">四项齐全时显示综合分</text>
                  </view>
                </template>
                <text v-if="personalIssue" class="block muted small" role="status">{{ personalIssue }}</text>
                <text v-else-if="personalLoading && !personalResult" class="muted" role="status">正在读取当天行运…</text>
              </template>
              <template v-else>
                <text v-if="fortuneLoading || !publicSign" class="muted" role="status">正在读取今日指引…</text>
                <template v-else>
                  <text class="block today-result">{{ fortune?.action || fortune?.summary || publicSign.prompt }}</text>
                  <text v-if="fortune?.availability === 'published'" class="block muted small">{{ manual ? '' : '随机星座 · ' }}按太阳星座解读</text>
                  <text v-else class="block muted small">
                    {{ manual ? '' : '随机星座 · ' }}{{ fortuneFailed ? '今日运势暂时打不开 · 先看星座日常建议' : live ? '今日运势暂未更新 · 先看星座日常建议' : '来自星座图鉴的日常建议' }}
                  </text>
                </template>
              </template>
              <button v-if="!resolvingProfile && (personal ? personalIssue : fortuneFailed)" class="link today-retry" @tap="personal ? retryPersonal() : retryFortune()">重试读取</button>
            </view>
          </view>
          <view v-if="personal || publicSign" class="today-actions">
            <NavLink id="home-today" class="btn primary today-detail" :to="personal ? personalTarget : fortuneTarget" @tap="remember('home-today')">{{ copy.today?.content.title || '看今日运势' }}</NavLink>
            <NavLink v-if="defaultProfile && profileSign" class="link today-switch" :to="fortuneTarget">看{{ profileSign.name }}运势</NavLink>
            <NavLink v-else-if="defaultProfile" class="link today-switch" :to="destination('account', 'profile-edit', { id: defaultProfile.id, profileOrigin: 'profile' })">{{ signNeedsTime ? '补充出生时刻' : '查看出生档案' }}</NavLink>
            <NavLink v-else-if="!member" class="link today-switch" :to="destination('login', undefined, { next: 'home' })">登录看我的行运</NavLink>
            <NavLink v-else class="link today-switch" :to="destination('account', 'profile-edit', { profileOrigin: 'profiles' })">添加出生档案</NavLink>
          </view>
          <view v-else-if="needsDefault" class="today-actions">
            <NavLink class="btn primary today-detail" :to="destination('account', 'profiles')">选择默认档案</NavLink>
          </view>
          <!-- #ifdef H5 -->
          <view ref="desktopShortcutsHost" class="desktop-shortcuts" />
          <!-- #endif -->
        </view>
        <view class="quick-section">
          <SectionHeading title="常用工具" />
          <view class="quick-grid">
            <NavLink v-for="tool in quickTools" :id="'home-' + tool.view" :key="tool.view" class="quick-card" :to="tool.to"
              @tap="remember('home-' + tool.view)">
              <AppIcon :glyph="tool.glyph" /><text>{{ tool.view === 'tarot' ? copy.tarot?.content.title || tool.title : tool.title }}</text>
            </NavLink>
          </view>
        </view>
        <!-- #ifdef H5 -->
        <Teleport v-if="desktopShortcutsElement" :to="desktopShortcutsElement" :disabled="!desktopHome">
        <!-- #endif -->
        <view class="day-links">
          <NavLink id="home-calendar" class="day-link" :to="calendarTarget" @tap="remember('home-calendar')"><AppIcon name="calendar" />星象日历</NavLink>
          <NavLink id="home-daily" class="day-link" :to="destination('divination', 'daily', { from: 'home' })" @tap="remember('home-daily')"><AppIcon name="draw" />{{ dailyAction }}</NavLink>
          <NavLink id="home-natal-sample" class="day-link" :to="natalTarget" @tap="remember('home-natal-sample')"><AppIcon name="chart" />{{ publicMode ? copy.natal?.content.title || '试读公开本命盘' : '查看我的本命盘' }}</NavLink>
        </view>
        <!-- #ifdef H5 -->
        </Teleport>
        <!-- #endif -->
      </view>
      <view v-if="recent" class="section-block">
        <SectionHeading title="继续上次" />
        <NavLink id="home-continue" class="home-panel directory-card" :to="recent.to" @tap="remember('home-continue')">
          <AppIcon name="write" /><view class="directory-copy"><text>{{ recent.title }}</text><text class="muted small">{{ recent.status }}</text></view><text class="arrow">›</text>
        </NavLink>
      </view>
      <view class="section-block">
        <SectionHeading title="探索" />
        <view class="directory-grid">
          <NavLink v-for="item in directories" :id="'home-' + item.shelf" :key="item.shelf" class="home-panel directory-card"
            :to="destination('explore', 'directory', { shelf: item.shelf, from: 'home' })" @tap="remember('home-' + item.shelf)">
            <AppIcon :glyph="item.glyph" /><view class="directory-copy"><text>{{ item.title }}</text><text class="muted small">{{ item.description }}</text></view><text class="arrow">›</text>
          </NavLink>
        </view>
      </view>
    </view>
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
  opacity: .56;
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
  top: 0;
  left: 0;
  width: 100%;
  aspect-ratio: 2 / 3;
  -webkit-mask-image: linear-gradient(#000 40%, transparent 95%);
  mask-image: linear-gradient(#000 40%, transparent 95%);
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
  gap: 14px;
  padding: 16px;
  background: radial-gradient(ellipse at top left, #4d324785, transparent 65%),
    linear-gradient(125deg, #2c1f34f7, #211829f7 70%);
}
.today-reading {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  grid-template-areas: "emblem heading" "copy copy";
  align-items: center;
  gap: 8px 11px;
  min-width: 0;
}
.today-emblem {
  grid-area: emblem;
  display: grid;
  place-items: center;
  width: 46px;
  height: 46px;
}
.today-glyph { width: 42px; height: 42px; }
.today-heading {
  grid-area: heading;
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  color: #faeedb;
  font: 650 calc(var(--reader-unit) * 1.25)/1.3 var(--serif);
}
.today-subject { min-width: 0; overflow-wrap: anywhere; }
.today-date {
  margin-left: auto;
  color: #d1b88f;
  font: 500 calc(var(--reader-unit) * .8125)/1.4 var(--sans);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.today-copy {
  grid-area: copy;
  display: grid;
  min-width: 0;
  gap: 3px;
  line-height: 1.5;
}
.today-result {
  color: #fff0dc;
  font-size: calc(var(--reader-unit) * 1.125);
  font-weight: 550;
  line-height: 1.55;
  overflow-wrap: anywhere;
}
.today-basis { display: flex; flex-wrap: wrap; gap: 2px 12px; }
.today-retry { justify-self: start; min-height: var(--control-height); }
.today-actions {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.today-actions .today-detail, .today-actions .today-switch {
  box-sizing: border-box;
  display: flex;
  align-items: center;
  justify-content: center;
  min-width: 0;
  min-height: var(--control-height);
  padding: 8px;
  text-align: center;
  font-size: var(--reader-label);
  line-height: 1.4;
  white-space: normal;
  overflow-wrap: anywhere;
}
.today-switch.link { color: #d5c6dc; }
.today-switch:focus-visible, .today-retry:focus-visible { outline: 2px solid var(--gold); outline-offset: 2px; }

.home-first { display:grid; gap:18px; align-content:start; }
.hero-title { color:#fff3e4; font:600 clamp(41px,4.8vw,74px)/1.13 var(--serif); letter-spacing:.04em; }
.title-line { display:block; color:#f4dfbd; }
.desktop-shortcuts { display: none; }
.quick-section { display:grid; gap:12px; }
.quick-grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:10px; }
.quick-card,.day-link { display:flex; justify-content:center; align-items:center; gap:10px; min-width:0; min-height:54px; color:#f8e7cd; }
.quick-card { padding:10px 4px; border:1px solid var(--gilt-edge); border-radius:10px; background:linear-gradient(145deg,#3b283d,#211729); box-shadow:inset 0 1px #f2c88e26; font:600 var(--reader-unit)/1.4 var(--serif); }
.quick-card .app-icon { width:40px; height:40px; }
.day-links,.directory-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px; }
.day-link { border-top:1px solid var(--gilt-edge); font-size:var(--reader-label); }
.day-link .app-icon { width:24px; height:24px; }
.directory-card { display:flex; align-items:center; gap:12px; min-height:82px; background:linear-gradient(130deg,#34253b,#211728); }
.directory-copy { display:grid; min-width:0; gap:5px; flex:1; overflow-wrap:anywhere; }
.arrow { color:var(--gold); font-size:24px; }
.quick-card:focus-visible,.directory-card:focus-visible,.today-detail:focus-visible,.day-link:focus-visible { outline:2px solid var(--gold); outline-offset:2px; }
/* #ifdef H5 */
@media (min-width: 768px) {
  .home-first { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0; }
  .hero-art {
    left: 72%;
    width: clamp(900px, 100vw, 1536px);
    aspect-ratio: 3 / 2;
    transform: translateX(-50%);
    filter: brightness(1.12) contrast(1.045);
    -webkit-mask-image: linear-gradient(90deg, transparent, #000 24%, #000 81%, transparent);
    mask-image: linear-gradient(90deg, transparent, #000 24%, #000 81%, transparent);
  }
  .hero-copy {
    display: grid;
    align-content: center;
    justify-items: start;
    min-height: clamp(365px, 36vw, 520px);
    padding: 36px 0;
  }
  .hero-copy::before {
    content: '';
    width: clamp(94px, 15vw, 184px);
    height: 2px;
    margin-bottom: clamp(13px, 1.8vw, 23px);
    background: linear-gradient(90deg, #e8bf76, #f5d9a6 11%, #a5753d 39%, transparent 95%);
  }
  .today-card {
    grid-column: 1 / -1;
    grid-template-columns: minmax(0, 1fr) clamp(136px, 13vw, 164px);
    gap: 12px clamp(20px, 3vw, 42px);
    padding: 18px clamp(20px, 2.4vw, 30px) 8px;
  }
  .today-reading {
    grid-template-areas: "emblem heading" "emblem copy";
    gap: 0 16px;
  }
  .today-heading { gap: 14px; font-size: calc(var(--reader-unit) * 1.375); }
  .today-date {
    margin-left: 0;
    padding-left: 14px;
    border-left: 1px solid var(--gilt-edge);
  }
  .today-actions {
    grid-template-columns: minmax(0, 1fr);
    gap: 0;
  }
  .desktop-shortcuts { display: block; grid-column: 1 / -1; border-top: 1px solid var(--gilt-edge); }
  .day-links { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
  .day-link { min-height: 44px; border: 0; }
  .quick-section { grid-column: 1 / -1; margin-top: 25px; }
}
@media (max-width:767px) {
/* #endif */
  .nebula-band { display:none; }
  .home-first { min-height:calc(100vh - var(--shell-header-height) - var(--mobile-tab-height)); min-height:calc(100svh - var(--shell-header-height) - var(--mobile-tab-height)); align-content:space-evenly; gap:13px; padding:10px 0; }
  /* The brass instrument ends about 40% of the portrait's width below its top. */
  .hero-copy { padding-top: 41vw; text-align: center; }
  .hero-title { display: block; font-size: clamp(24px, 6.5vw, 38px); }
  .quick-grid { gap:7px; }
  .quick-card { flex-direction:column; gap:4px; min-height:74px; }
  .quick-card .app-icon { width:30px; height:30px; }
  .directory-grid { grid-template-columns:minmax(0,1fr); }
  .day-links { gap:8px; }
/* #ifdef H5 */
}
/* #endif */
</style>
