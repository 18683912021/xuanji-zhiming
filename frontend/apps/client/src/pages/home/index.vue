<script setup lang="ts">
import { computed, nextTick, ref, shallowRef, watch, type ComponentPublicInstance } from 'vue'
import { onHide, onPageScroll, onShow } from '@dcloudio/uni-app'
import AppShell from '../../components/AppShell.vue'
import AppIcon from '../../components/AppIcon.vue'
import NavLink from '../../components/NavLink.vue'
import SceneImage from '../../components/SceneImage.vue'
import SectionHeading from '../../components/SectionHeading.vue'
import SelectField from '../../components/SelectField.vue'
import ZodiacBadge from '../../features/catalog/ZodiacBadge.vue'
import { defaultProfile, refreshBirthProfiles } from '../../features/account/state'
import { refreshConversations } from '../../features/ai/remote'
import { sessions } from '../../features/ai/state'
import { activateToday, todayClock } from '../../features/calendar/todayClock'
import { todaySignOptions as signOptions, useTodaySubject } from '../../features/calendar/todaySubject'
import { useFortunePeriod, type FortunePeriod } from '../../features/catalog/remote'
import { rememberTool } from '../../features/catalog/recentTools'
import { finishHomeReturn, recordHomeStage, usePublishedCopy, type HomeTask } from '../../features/catalog/contentOps'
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
const { sign, personal, subject, chooseSign, togglePersonal } = useTodaySubject()
const { result: fortune, loading: fortuneLoading, failed: fortuneFailed, retry: retryFortune } = useFortunePeriod(sign, date, ref<FortunePeriod>('today'))
const analysisZone = computed(() => todayClock.value.timezone)
const { result: personalResult, pending: personalLoading, issue: personalIssue, retry: retryPersonal } = usePersonalDaily(date, analysisZone, defaultProfile, personal)
const member = computed(() => !live || (!!identity.value && !identity.value.is_guest))
const personalTarget = computed(() => destination('today', 'personal', {
  date: date.value, timezone: analysisZone.value, id: defaultProfile.value?.id, sample: defaultProfile.value ? undefined : '1', from: 'home',
}))
const fortuneTarget = computed(() => destination('today', 'fortune', {
  sign: sign.value.id, date: date.value, timezone: analysisZone.value, from: 'home',
  revision: fortune.value?.revision ? String(fortune.value.revision) : undefined,
  contentRevision: fortune.value?.content_revision ? String(fortune.value.content_revision) : undefined,
}))
const calendarTarget = computed(() => destination('today', 'calendar', { date: date.value, timezone: analysisZone.value, from: 'home' }))
const { action: dailyAction } = useDailyTarot()
const quickTools = [
  { title: '塔罗', glyph: '✧', view: 'tarot' },
  { title: '六爻', glyph: '䷀', view: 'liuyao' },
  { title: '星骰', glyph: '⚄', view: 'dice' },
  { title: '解梦', glyph: '☽', view: 'dream' },
].map(item => ({ ...item, to: destination('divination', item.view, { from: 'home' }) }))
const directories = [
  { title: '更多工具', description: '按问题找工具，也可搜索名称', glyph: '◇', shelf: 'tools' },
  { title: '报告目录', description: '按主题挑选，先读一段公开样例', glyph: '▧', shelf: 'reports' },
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
watch(() => identity.value?.id, () => { historyIds.value = undefined }, { flush: 'sync' })
async function refreshHome() {
  await restoreIdentity()
  if (!live) return
  const owner = identity.value?.id
  if (owner) void loadReadingSummaries({ limit: 8 }).then(({ items }) => {
    if (identity.value?.id === owner) historyIds.value = items.map(item => item.id)
  }).catch(() => { /* Keep the account's cached activity. */ })
  await Promise.allSettled([refreshBirthProfiles(), refreshConversations()])
}

const frame = ref<ComponentPublicInstance>()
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
        <!-- #endif -->
        <view class="hero-art"><SceneImage scene="home" priority /></view>
      </view>
    </template>
    <view ref="frame" class="content-width" @click.capture="rememberLink">
      <view class="home-first">
        <view class="hero-copy">
          <text class="hero-title" role="heading" aria-level="1">窥天地玄机，<text class="title-line">知人生万象</text></text>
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
                <template v-if="personalResult">
                  <text class="block today-result">{{ personalResult.editorial.focus }}</text>
                  <text v-if="personalResult.index?.overall != null" class="gold small">参考指数 {{ personalResult.index.overall }} / 100</text>
                  <text v-else-if="personalResult.index" class="muted small">四项齐全时显示综合分</text>
                </template>
                <text v-if="personalIssue" class="block muted small" role="status">{{ personalIssue }}</text>
                <text v-else-if="personalLoading && !personalResult" class="muted" role="status">正在读取当天行运…</text>
              </template>
              <template v-else>
                <text v-if="fortuneLoading" class="muted" role="status">正在读取今日指引…</text>
                <template v-else>
                  <text class="block today-result">{{ fortune?.action || fortune?.summary || sign.prompt }}</text>
                  <text v-if="fortune?.availability === 'published'" class="block muted small">太阳星座大众稿 · 第 {{ fortune.revision }} 版</text>
                  <text v-else class="block muted small">
                    {{ fortuneFailed ? '今日稿件暂不可读 · 星座图鉴' : live ? '今日暂无发布稿 · 星座图鉴' : '星座图鉴 · 常驻指引' }}
                  </text>
                </template>
              </template>
            </view>
          </view>
          <view class="today-controls">
            <view class="today-actions">
              <NavLink id="home-today" class="btn primary today-detail" :to="personal ? personalTarget : fortuneTarget" @tap="remember('home-today')">{{ copy.today?.content.title || '看今日运势' }}</NavLink>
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
        </view>
        <view class="quick-section">
          <SectionHeading title="常用工具" />
          <view class="quick-grid">
            <NavLink v-for="tool in quickTools" :id="'home-' + tool.view" :key="tool.view" class="quick-card" :to="tool.to"
              @tap="remember('home-' + tool.view); rememberTool(tool.to)">
              <AppIcon :glyph="tool.glyph" /><text>{{ tool.view === 'tarot' ? copy.tarot?.content.title || tool.title : tool.title }}</text>
            </NavLink>
          </view>
        </view>
        <view class="day-links">
          <NavLink id="home-calendar" class="day-link" :to="calendarTarget" @tap="remember('home-calendar')"><AppIcon name="calendar" />星象日历</NavLink>
          <NavLink id="home-daily" class="day-link" :to="destination('divination', 'daily', { from: 'home' })" @tap="remember('home-daily')"><AppIcon name="draw" />{{ dailyAction }}</NavLink>
          <NavLink id="home-natal-sample" class="day-link" :to="destination('charts', 'astro', { sample: '1', from: 'home' })" @tap="remember('home-natal-sample')"><AppIcon name="chart" />{{ copy.natal?.content.title || '试读公开本命盘' }}</NavLink>
        </view>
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

.home-first { display:grid; gap:18px; align-content:start; }
.hero-copy { display:flex; align-items:center; min-height:clamp(155px,19vw,268px); }
.hero-title { color:#fff3e4; font:600 clamp(36px,4vw,62px)/1.18 var(--serif); letter-spacing:.05em; text-shadow:0 2px 9px #100b1c,0 0 21px #100b1c; }
.title-line { display:block; color:#f4dfbd; }
.hero-art { top:-12%; left:62%; width:min(85vw,1150px); height:min(57vw,770px); }
.today-card { grid-template-columns:minmax(126px,.7fr) minmax(0,1.55fr) minmax(180px,1fr); }
.today-heading { display:grid; }
.today-controls { align-items:center; }
.today-actions .today-detail { min-height:44px; margin:0; }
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
@media (max-width:767px) {
  .nebula-band { display:none; }
  .home-first { min-height:calc(100vh - var(--shell-header-height) - var(--mobile-tab-height)); min-height:calc(100svh - var(--shell-header-height) - var(--mobile-tab-height)); align-content:space-evenly; gap:13px; padding:10px 0; }
  .hero-copy { min-height:clamp(82px,27vw,144px); }
  .hero-title { font-size:clamp(24px,6.5vw,38px); }
  .hero-art { top:0; left:75%; width:min(55vw,290px); height:min(82.5vw,435px); filter:none; mask-image:radial-gradient(ellipse 60% 55% at 50% 22%,#000 43%,transparent); }
  .today-card { grid-template-columns:minmax(0,1fr); padding:13px; gap:8px; }
  .today-heading { display:flex; }
  .today-glyph { width:35px; height:35px; flex-basis:35px; }
  .today-actions { gap:3px 10px; }
  .today-actions .today-switch { font-size:var(--reader-label); }
  .today-sign { min-width:105px; }
  .quick-grid { gap:7px; }
  .quick-card { flex-direction:column; gap:4px; min-height:74px; }
  .quick-card .app-icon { width:30px; height:30px; }
  .directory-grid { grid-template-columns:minmax(0,1fr); }
  .day-links { gap:8px; }
}
</style>
