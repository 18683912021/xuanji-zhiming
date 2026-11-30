<script lang="ts">
let previousHomeScroll = 0
</script>

<script setup lang="ts">
import { computed, nextTick, ref, shallowRef, watch } from 'vue'
import { onPageScroll, onShow, onUnload } from '@dcloudio/uni-app'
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
import ConcernGrid from '../../features/catalog/ConcernGrid.vue'
import TopicsList from '../../features/catalog/TopicsList.vue'
import ZodiacBadge from '../../features/catalog/ZodiacBadge.vue'
import { useCalendar, useFortune } from '../../features/catalog/remote'
import { todaySignOptions, useTodaySubject } from '../../features/calendar/todaySubject'
import { activateToday } from '../../features/calendar/todayClock'
import { useDailyTarot } from '../../features/divination/dailyTarot'
import { fetchReading, loadReadingSummaries, readings, type Reading } from '../../features/divination/records'
import { continuableDrafts, experienceNames } from '../../features/divination/draft'
import { hydrateConversation, refreshConversations } from '../../features/ai/remote'
import { officialRoles, roleForReading, sessions, type Session } from '../../features/ai/state'
import { currentTerm } from '../../features/calendar/terms'
import { events, happensOn, refreshCalendarEvents } from '../../features/calendar/events'
import { ApiError, api, apiMessage, identity, live, restoreIdentity } from '../../shared/api'
import { destination, go } from '../../shared/navigation'
import { dateKey, displayDate, parseDate } from '../../shared/storage'

const { day: date, daily } = useDailyTarot()
const term = computed(() => currentTerm(parseDate(date.value)))
const { sign, personal, chooseSign, togglePersonal } = useTodaySubject()
const signOptions = todaySignOptions
const fortune = useFortune(sign, date)
const calendar = useCalendar(date)
const eventCount = computed(() => live && (!identity.value || identity.value.is_guest) ? 0 : events.state.value.filter(event => happensOn(event, date.value)).length)
const annualTarget = computed(() => destination('charts', 'bazi', {
  chapter: 'annual', id: defaultProfile.value?.id, sample: defaultProfile.value ? undefined : '1',
}))
const fortuneTarget = computed(() => destination('today', 'fortune', { sign: sign.value.id, date: date.value }))
const dailyTarget = computed(() => daily.value
  ? destination('account', 'result', { id: daily.value.id })
  : destination('divination', 'daily'))

const draftItems = computed(() => continuableDrafts().slice(0, 3))
const latest = shallowRef<Reading[]>()
const recentResults = computed(() => {
  const local = readings.state.value
  return (latest.value ? [...latest.value.filter(item => local.some(saved => saved.id === item.id)), ...local.filter(item => !item.online)] : local)
    .filter((item, index, items) => items.findIndex(other => other.id === item.id) === index)
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt))
    .slice(0, 2)
})
const recentChats = computed(() => sessions.state.value.filter(item => !item.archived).sort((a, b) => b.updated.localeCompare(a.updated)).slice(0, 2))
const hasActivity = computed(() => draftItems.value.length || recentResults.value.length || recentChats.value.length)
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
const discoveries = [
  { title: '星座配对', description: '按元素、属性和角距比较两种表达方式', glyph: '♈', to: destination('explore', 'compatibility') },
  { title: '六爻对照例盘', description: '查看家人之贲的世应、旬空和取用依据', glyph: '䷀', to: destination('divination', 'liuyao', { example: '1' }) },
  { title: '报告目录', description: '从一份已完成的体验查看报告', glyph: '▧', to: destination('ai', 'reports') },
]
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
    if (owner) void loadReadingSummaries({ limit: 8 }).then(result => {
      if (identity.value?.id === owner) latest.value = result.items
    }).catch(() => undefined)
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
onUnload(() => { previousHomeScroll = 0 })

async function openActivity(item: Reading | Session, kind: 'result' | 'chat') {
  if (opening.value) return
  opening.value = item.id
  activityMessage.value = ''
  const owner = identity.value?.id
  try {
    if (item.online) {
      if (kind === 'result' && !await fetchReading(item.id)) return
      if (kind === 'chat') await hydrateConversation(item.id)
    }
    if (identity.value?.id !== owner) return
    await go(kind === 'result' ? destination('account', 'result', { id: item.id }) : destination('ai', 'chat', { id: item.id }))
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
        <view class="hero-art"><SceneImage scene="home" /></view>
      </view>
    </template>

    <view>
      <view class="content-width hero-layout">
        <view class="hero-copy">
          <text class="hero-title">
            <text class="title-line">窥天地玄机，</text>
            <text class="title-line">知人生万象</text>
          </text>
          <text class="hero-subtitle">
            <text>以东方智慧为引，</text><text class="subtitle-continuation">探索命理、梦境与人生可能。</text>
          </text>
          <view class="actions hero-actions">
            <button class="btn primary realm-button" @tap="seeTools">
              开启玄境
            </button>
            <NavLink class="btn secondary-button" :to="destination('divination', 'tarot')"
              >抽一张塔罗</NavLink
            >
          </view>
        </view>
      </view>

      <view class="content-width">
        <view class="home-panel today-card">
          <view class="today-heading">
            <text class="section-title">今日一览</text>
            <text class="gold small today-date">{{ displayDate(date) }} · {{ calendar?.solar_term || term.title }}</text>
          </view>
          <view class="today-main">
            <AppIcon v-if="personal" name="bazi" class="today-glyph" />
            <ZodiacBadge v-else :sign="sign" small />
            <view>
              <text class="block today-label">
                {{ personal ? defaultProfile?.name + ' · 八字流年' : sign.name + ' · 今日运势' }}
              </text>
              <text v-if="!personal" class="gold small">{{ fortune?.availability === 'published' ? '今日编辑稿' : '星座图鉴 · 常驻内容' }}</text>
              <text class="block muted">{{ personal ? '带入默认档案，查看当前流年与大运依据。' : fortune?.summary || sign.prompt }}</text>
            </view>
          </view>
          <view class="today-controls">
            <SelectField
              label="星座"
              :model-value="sign.id"
              :options="signOptions"
              @update:model-value="chooseSign"
            />
            <view class="today-actions">
              <button class="link" @tap="togglePersonal">
                {{ personal ? '切回星座运势' : '切换个人运势' }}
              </button>
              <NavLink
                class="link"
                :to="personal ? annualTarget : fortuneTarget"
              >
                {{ personal ? '查看八字流年' : '查看今日详情' }}
              </NavLink>
            </view>
          </view>
          <view class="today-shortcuts">
            <NavLink class="row-link" :to="dailyTarget">
              <text>每日塔罗</text><text class="gold small">{{ daily ? '回看日签' : '翻开日签' }}</text>
            </NavLink>
            <NavLink class="row-link" :to="destination('today', 'calendar', { date })">
              <text>星象日历</text><text class="gold small">{{ calendar?.moon_phase?.name || calendar?.solar_term || term.title }}</text>
            </NavLink>
            <NavLink class="row-link" :to="destination('account', 'events')">
              <text>我的事件</text><text class="gold small">{{ eventCount ? '今日 ' + eventCount + ' 条' : '管理私人事件' }}</text>
            </NavLink>
          </view>
        </view>
      </view>
    </view>

    <view class="content-width home-content">
      <view class="section-block tool-section">
        <SectionHeading title="你想了解什么？" :to="destination('explore')" action="探索全部" />
        <ConcernGrid />
      </view>
      <view class="section-block tool-section">
        <view id="home-tools" class="page-scroll-anchor" aria-hidden="true"></view>
        <SectionHeading title="常用工具" :to="destination('explore')" />
        <view class="quick-grid">
          <ToolCard v-for="tool in quickTools" :key="tool.title" v-bind="tool" feature plain />
        </view>
      </view>

      <view class="section-block">
        <view class="home-panel stack continue-panel">
          <SectionHeading title="继续上次" :to="destination('account', 'records')" action="全部记录" />
          <text v-if="activityMessage" class="notice" role="status">{{ activityMessage }}</text>
          <view v-if="hasActivity" class="continue-groups">
            <view v-if="draftItems.length" class="stack">
              <text class="gold small">未完成</text>
              <NavLink v-for="item in draftItems" :key="item.kind" class="row-link continue-row" :to="item.to">
                <view><text>{{ item.title }}</text><text class="muted block small">{{ clockLabel(item.time) ? clockLabel(item.time) + ' · ' : '' }}{{ item.status }}</text></view>
              </NavLink>
            </view>
            <view v-if="recentResults.length" class="stack">
              <text class="gold small">最近结果</text>
              <button v-for="item in recentResults" :key="item.id" class="row-link continue-row continue-button"
                role="button" tabindex="0" :disabled="!!opening" @tap="openActivity(item, 'result')"
                @keydown.enter.prevent="openActivity(item, 'result')" @keydown.space.prevent="openActivity(item, 'result')">
                <view><text>{{ experienceNames[item.kind] || '体验结果' }}</text><text class="muted block small">{{ clockLabel(item.createdAt) }} · {{ item.saved ? '已保存' : '已完成' }}</text></view>
              </button>
            </view>
            <view v-if="recentChats.length" class="stack">
              <text class="gold small">最近会话</text>
              <button v-for="item in recentChats" :key="item.id" class="row-link continue-row continue-button"
                role="button" tabindex="0" :disabled="!!opening" @tap="openActivity(item, 'chat')"
                @keydown.enter.prevent="openActivity(item, 'chat')" @keydown.space.prevent="openActivity(item, 'chat')">
                <view><text>{{ item.roleName }}</text><text class="muted block small">{{ clockLabel(item.updated) }} · 继续对话</text></view>
              </button>
            </view>
          </view>
          <view v-else class="actions">
            <NavLink class="btn" :to="destination('divination', 'tarot', { spread: 'single' })">开始一张塔罗</NavLink>
            <NavLink class="btn" :to="annualTarget">{{ defaultProfile ? '查看个人流年' : '查看八字流年例盘' }}</NavLink>
          </view>
        </view>
      </view>

      <view class="section-block">
        <SectionHeading title="发现" :to="destination('explore')" action="更多工具" />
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
  top: 0;
  left: 72%;
  width: clamp(900px, 100vw, 1536px);
  height: clamp(600px, 66.6667vw, 1024px);
  transform: translateX(-50%);
  filter: brightness(1.12) contrast(1.045);
  -webkit-mask-image: linear-gradient(90deg, transparent, #000 24%, #000 81%, transparent);
  mask-image: linear-gradient(90deg, transparent, #000 24%, #000 81%, transparent);
}
.hero-layout {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  align-items: center;
  min-height: clamp(365px, 36vw, 520px);
  padding: 36px 0;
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
  font: 600 clamp(41px, 4.8vw, 74px) / 1.13 var(--serif);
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
.hero-subtitle {
  display: block;
  max-width: 33em;
  margin: 20px 0 25px;
  font: 450 clamp(14px, 1.3vw, 19px) / 1.68 var(--serif);
  color: #ead9ee;
  letter-spacing: 0.035em;
  text-shadow:
    0 0 2px #000,
    0 0 5px #000,
    0 0 11px #000,
    0 0 21px #000,
    0 0 30px #000d;
}
.hero-actions .btn {
  min-height: 51px;
  padding: 0 21px;
  font: 650 17px/1.2 var(--serif);
}
.hero-actions .realm-button {
  min-width: 179px;
  gap: 15px;
  font-size: 20px;
  letter-spacing: .04em;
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
  grid-template-columns: minmax(126px, 0.7fr) minmax(0, 1.85fr) minmax(0, 1.7fr);
  align-items: center;
  column-gap: clamp(12px, 2.6vw, 37px);
  padding: 17px 19px;
  border: 1px solid #a67d607e;
  border-radius: 12px;
  box-shadow: inset 0 1px #ffda9c28, inset 0 -1px #10081b8f, 0 7px 21px #0a040e57;
}
.today-card :deep(.select-field) {
  background-color: #181124ad;
}
.today-heading {
  display: grid;
  gap: 6px;
}
.today-date {
  white-space: nowrap;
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
.today-label {
  font-weight: 650;
  margin-bottom: 3px;
}
.today-controls {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: end;
  gap: 14px;
}
.today-actions {
  display: grid;
  gap: 3px;
}
.today-shortcuts {
  grid-column: 1 / -1;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  margin-top: 14px;
  border-top: 1px solid #b58b6259;
}
.today-shortcuts .row-link { min-height: 43px; margin: 2px 0 0; padding-inline: 0; border-bottom: 0; }
.continue-groups { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(235px, 100%), 1fr)); gap: 16px; }
.continue-row { min-height: 48px; text-align: left; }
.continue-button { width: 100%; margin: 0; color: inherit; font: inherit; background: transparent; border-radius: 0; }
.home-content {
  position: relative;
}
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
  .nebula-band {
    display: none;
  }
  .hero-art {
    top: -5vw;
    left: 50%;
    width: max(100%, min(112vw, 650px));
    height: max(calc(100% + 5vw), min(168vw, 975px));
    -webkit-mask-image: none;
    mask-image: none;
  }
  .hero-layout {
    display: block;
    min-height: 0;
    padding: min(55vw, 300px) 0 21px;
    text-align: center;
  }
  .hero-copy::before {
    height: 1px;
    margin: 0 auto 13px;
    background: var(--gold-rule);
  }
  .hero-title {
    font-size: clamp(33px, 8.6vw, 51px);
  }
  .hero-subtitle {
    margin: 11px auto 16px;
    max-width: 24em;
  }
  .subtitle-continuation {
    display: block;
  }
  .hero-actions {
    justify-content: center;
  }
  .hero-actions .btn {
    min-height: 44px;
    padding: 0 12px;
    font-size: 15px;
  }
  .hero-actions .realm-button {
    min-width: 142px;
    gap: 8px;
    font-size: 17px;
  }
  .today-card {
    grid-template-columns: minmax(0, 1fr);
    gap: 10px;
    padding: 14px;
  }
  .today-heading {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
  }
  .today-glyph {
    flex-basis: 38px;
    width: 38px;
    height: 38px;
  }
  .today-controls {
    gap: 11px;
  }
  .today-shortcuts { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; margin-top: 0; }
  .today-shortcuts .row-link { display: grid; gap: 2px; align-content: center; min-height: 48px; font-size: 13px; }
  .quick-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 9px;
  }
  .role-links {
    grid-template-columns: minmax(0, 1fr);
    gap: 8px;
  }
}
</style>
