<script setup lang="ts">
import InterpretationPanel from '../../features/divination/InterpretationPanel.vue'
import { fortuneReading } from '../../features/calendar/todayInterpretation'
import { computed, ref } from 'vue'
import DateField from '../../components/DateField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { isFavorited, refreshFavorites, toggleFavorite } from '../../features/account/favorites'
import { preferences } from '../../features/account/state'
import { validZone, zoneOptions } from '../../features/calendar/astronomy'
import { todayMoment, zonedDay } from '../../features/calendar/todayClock'
import { monthOffset, supportedCalendarDate } from '../../features/calendar/calendar'
import { useFortunePeriod, type FortunePeriod } from '../../features/catalog/remote'
import { signById } from '../../features/catalog/zodiac'
import FortuneSignPicker from '../../features/catalog/FortuneSignPicker.vue'
import ZodiacBadge from '../../features/catalog/ZodiacBadge.vue'
import { live, restoreIdentity } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'
import { dateKey, displayDate, offsetDate, parseDate } from '../../shared/storage'

const props = defineProps<{ query: Query }>()
const periods = [
  { value: 'today', label: '今日' }, { value: 'tomorrow', label: '明日' },
  { value: 'week', label: '本周' }, { value: 'month', label: '本月' }, { value: 'year', label: '今年' },
] satisfies { value: FortunePeriod; label: string }[]
const period = ref<FortunePeriod>(periods.find(item => item.value === props.query.period)?.value || 'today')
const sign = ref(signById(props.query.sign || preferences.state.value.sign).id)
const zodiac = computed(() => signById(sign.value))
const revision = ref(supportedCalendarDate(props.query.date) && /^[1-9]\d{0,5}$/.test(props.query.revision || '') ? Number(props.query.revision) : undefined)
const requestedZone = ref(validZone(props.query.timezone) ? props.query.timezone : '')
const date = ref(supportedCalendarDate(props.query.date) ? (revision.value && period.value === 'tomorrow' ? offsetDate(props.query.date, -1) : props.query.date) : '')
const browsing = ref(false)
const showSource = ref(false)
const showSigns = ref(false)
const expanded = ref(false)
const stagesOpen = ref(false)
const { result, loading, failed, timezone, retry } = useFortunePeriod(zodiac, date, period, { timezone: requestedZone, revision })
const anchor = computed(() => date.value || zonedDay(new Date(todayMoment.value), timezone.value))
const zones = computed(() => zoneOptions.some(zone => zone.value === timezone.value)
  ? zoneOptions : [...zoneOptions, { value: timezone.value, label: timezone.value }])
void refreshFavorites().catch(() => undefined)

const guide = computed(() => result.value && fortuneReading(result.value))

function localRange() {
  const base = parseDate(anchor.value)
  if (period.value === 'week') {
    const start = offsetDate(anchor.value, -(base.getDay() + 6) % 7)
    return [start, offsetDate(start, 6)] as const
  }
  if (period.value === 'month') {
    return [dateKey(new Date(base.getFullYear(), base.getMonth(), 1)), dateKey(new Date(base.getFullYear(), base.getMonth() + 1, 0))] as const
  }
  if (period.value === 'year') return [base.getFullYear() + '-01-01', base.getFullYear() + '-12-31'] as const
  const day = period.value === 'tomorrow' ? offsetDate(anchor.value, 1) : anchor.value
  return [day, day] as const
}

const range = computed(() => result.value?.start_date ? [result.value.start_date, result.value.end_date] as const : localRange())
const dateLabel = computed(() => range.value[0] === range.value[1]
  ? displayDate(range.value[0]) : displayDate(range.value[0]) + ' 至 ' + displayDate(range.value[1]))
const periodLabel = computed(() => periods.find(item => item.value === period.value)?.label)
const source = computed(() => result.value?.source || '玄机知命星座基础图鉴')
const sourceType = computed(() => result.value?.content_kind === 'period_editorial' ? '周期编辑稿'
  : result.value?.content_kind === 'transit_theme' ? '天象主题' : '基础资料')
const sections = computed(() => result.value?.sections || [
  { id: 'general', title: '基础观察', content: zodiac.value.prompt },
  { id: 'social', title: '关系观察', content: zodiac.value.relationship },
])
const summary = computed(() => result.value?.summary || zodiac.value.prompt)
const action = computed(() => result.value?.action || summary.value)
const reviewPoints = computed(() => result.value?.review_points || [])
const stageTitle = computed(() => ({ today: '', tomorrow: '', week: '本周进展', month: '本月复盘', year: '年度阶段' })[period.value])
const topics = computed(() => sections.value.filter(item => item.id !== 'general'))
const focus = computed(() => topics.value.find(item => item.id === result.value?.primary_topic) || topics.value[0])
const otherTopics = computed(() => topics.value.filter(item => item !== focus.value))
const culture = computed(() => result.value?.cultural || {})
const favoriteTarget = computed(() => {
  const current = result.value
  if (current?.availability !== 'published' || !current.revision) return
  return destination('today', 'fortune', {
    date: current.start_date, sign: current.sign, period: current.period,
    revision: String(current.revision), timezone: current.timezone,
  })
})
const favorited = computed(() => !!favoriteTarget.value && isFavorited(favoriteTarget.value))

function browse() {
  revision.value = undefined
  expanded.value = false
  stagesOpen.value = false
  showSource.value = false
}

function chooseSign(value: string) {
  showSigns.value = false
  if (sign.value === value) return
  browse()
  sign.value = value
  preferences.write({ ...preferences.state.value, sign: value, fortuneMode: 'sign' })
}

function choosePeriod(value: FortunePeriod) {
  if (period.value === value) return
  if (revision.value && period.value === 'tomorrow') date.value = offsetDate(date.value, 1)
  browse()
  period.value = value
}

function previousPublished() {
  const earlier = result.value?.previous_published_start
  if (earlier) chooseDate(offsetDate(earlier, period.value === 'tomorrow' ? -1 : 0))
}

function adjacent(amount: number) {
  const start = range.value[0]
  if (period.value === 'month') return monthOffset(start, amount)
  if (period.value === 'year') return (Number(start.slice(0, 4)) + amount) + '-01-01'
  if (period.value === 'week') return offsetDate(start, 7 * amount)
  // A tomorrow edition is addressed by the previous local day.
  return offsetDate(start, amount - (period.value === 'tomorrow' ? 1 : 0))
}

function chooseDate(day: string) {
  if (!supportedCalendarDate(day)) return
  browse()
  date.value = day
}

function chooseTimezone(zone: string) {
  if (zone === timezone.value) return
  browse()
  requestedZone.value = zone
}

function resetDate() {
  browse()
  date.value = requestedZone.value = ''
  browsing.value = false
}

async function favorite() {
  const target = favoriteTarget.value
  if (!target) return
  const value = {
    id: [sign.value, period.value, range.value[0], result.value?.revision, timezone.value].join(':'),
    title: [zodiac.value.name, periodLabel.value, dateLabel.value].filter(Boolean).join(' · '),
    to: target,
  }
  await restoreIdentity()
  await toggleFavorite(value)
}
</script>

<template>
  <view class="fortune-workspace">
    <view class="panel stack fortune-controls">
      <text class="panel-head">太阳星座</text>
      <FortuneSignPicker :selected="sign" @select="chooseSign" />
    </view>
    <view class="stack">
      <view class="panel reading-panel stack fortune-head">
        <view class="fortune-sign">
          <view class="fortune-desktop-badge"><ZodiacBadge :sign="zodiac" small /></view>
          <button class="fortune-sign-trigger" :aria-label="'选择星座，当前' + zodiac.name" aria-haspopup="dialog" role="button" tabindex="0"
            @tap="showSigns = true" @keydown.enter.prevent="showSigns = true" @keydown.space.prevent="showSigns = true">
            <ZodiacBadge :sign="zodiac" contrast />
          </button>
          <view class="stack fortune-heading">
            <text class="panel-head">{{ zodiac.name }} · {{ periodLabel }}</text>
            <text class="gold">{{ dateLabel }}</text>
            <text class="muted small">时区 {{ timezone }}<text v-if="period === 'week'"> · 周一至周日</text></text>
          </view>
        </view>
        <view class="period-options" aria-label="运势周期">
          <button v-for="item in periods" :key="item.value" class="chip" :class="{ selected: period === item.value }"
            :aria-pressed="period === item.value" role="button" tabindex="0" @tap="choosePeriod(item.value)"
            @keydown.enter.prevent="choosePeriod(item.value)" @keydown.space.prevent="choosePeriod(item.value)">{{ item.label }}</button>
        </view>
        <text v-if="loading" class="muted" role="status">正在读取这一期…</text>
        <template v-else>
          <text class="fortune-summary">{{ action }}</text>
          <view v-if="failed" class="notice stack">
            <text>暂时无法读取这一期。当前显示星座图鉴的常驻内容。</text>
            <button class="link" @tap="retry">重试读取</button>
          </view>
          <view v-else-if="!live || result?.availability === 'missing'" class="notice stack" role="status">
            <text>{{ revision ? '该发布版次当前不可读取。' : live ? '当期暂无稿 · 以下为星座图鉴的常驻观察。' : '本机展示星座图鉴的常驻观察。' }}</text>
            <button v-if="revision" class="link" @tap="browse">查看该期当前版次</button>
            <button v-else-if="result?.previous_published_start" class="link" role="button" tabindex="0"
              @tap="previousPublished" @keydown.enter.prevent="previousPublished">查看上一期已发布稿</button>
          </view>
          <view class="row fortune-source-line">
            <text class="gold small">{{ sourceType }} · {{ source }}</text>
            <button class="link" aria-haspopup="dialog" role="button" tabindex="0" @tap="showSource = true"
              @keydown.enter.prevent="showSource = true" @keydown.space.prevent="showSource = true">查看解读依据</button>
          </view>
          <InterpretationPanel v-if="guide" :document="guide" button-only label="深入读本期与编辑依据" />
          <view class="actions fortune-navigation">
            <button class="btn" role="button" :tabindex="supportedCalendarDate(adjacent(-1)) ? 0 : -1"
              :disabled="!supportedCalendarDate(adjacent(-1))" @tap="chooseDate(adjacent(-1))"
              @keydown.enter.prevent="chooseDate(adjacent(-1))">上一期</button>
            <button class="btn" role="button" :tabindex="supportedCalendarDate(adjacent(1)) ? 0 : -1"
              :disabled="!supportedCalendarDate(adjacent(1))" @tap="chooseDate(adjacent(1))"
              @keydown.enter.prevent="chooseDate(adjacent(1))">下一期</button>
            <button class="link" role="button" tabindex="0" :aria-expanded="browsing" @tap="browsing = !browsing"
              @keydown.enter.prevent="browsing = !browsing">{{ browsing ? '收起日期和时区' : '日期和时区' }}</button>
          </view>
          <view v-if="browsing" class="stack fortune-date-settings">
            <DateField :model-value="anchor" :label="period === 'tomorrow' ? '起算日期（取次日）' : '定位日期'"
              start="1901-01-01" end="2099-12-31" @update:model-value="chooseDate" />
            <SelectField :model-value="timezone" label="运势时区" :options="zones" @update:model-value="chooseTimezone" />
            <button v-if="date || requestedZone" class="link" @tap="resetDate">回到当前</button>
          </view>
          <view v-if="summary !== action" class="fortune-section">
            <text class="fortune-section-title">综合</text><text>{{ summary }}</text>
          </view>
          <view v-if="focus" class="fortune-section">
            <text class="fortune-section-title">{{ focus.title }}</text>
            <text>{{ focus.content }}</text>
          </view>
        </template>
      </view>
      <view v-if="!loading && reviewPoints.length" class="panel reading-panel stack fortune-content">
        <button v-if="reviewPoints.length > 1" class="row fortune-more" :aria-expanded="stagesOpen" role="button" tabindex="0" @tap="stagesOpen = !stagesOpen"
          @keydown.enter.prevent="stagesOpen = !stagesOpen" @keydown.space.prevent="stagesOpen = !stagesOpen">
          <text>{{ stageTitle }}</text><text aria-hidden="true">{{ stagesOpen ? '⌃' : '⌄' }}</text>
        </button>
        <text v-else class="panel-head">{{ stageTitle }}</text>
        <view v-for="point in stagesOpen ? reviewPoints : reviewPoints.slice(0, 1)" :key="point.label" class="fortune-section">
          <text class="fortune-section-title">{{ point.label }}</text><text>{{ point.content }}</text>
        </view>
      </view>
      <view v-if="!loading && otherTopics.length" class="panel stack fortune-content">
        <button class="row fortune-more" :aria-expanded="expanded" role="button" tabindex="0" @tap="expanded = !expanded"
          @keydown.enter.prevent="expanded = !expanded" @keydown.space.prevent="expanded = !expanded">
          <text>{{ expanded ? '收起全部主题' : '展开全部主题' }}</text><text aria-hidden="true">{{ expanded ? '⌃' : '⌄' }}</text>
        </button>
        <template v-if="expanded">
          <view v-for="item in otherTopics" :key="item.id" class="fortune-section">
            <text class="fortune-section-title">{{ item.title }}</text><text>{{ item.content }}</text>
          </view>
        </template>
      </view>
      <view v-if="!loading && (culture.color || culture.number != null || culture.direction)" class="panel stack fortune-content">
        <text class="fortune-section-title">文化栏目</text>
        <view class="chips">
          <text v-if="culture.color" class="tag">幸运色 · {{ culture.color }}</text>
          <text v-if="culture.number != null" class="tag">参考数字 · {{ culture.number }}</text>
          <text v-if="culture.direction" class="tag">参考方位 · {{ culture.direction }}</text>
        </view>
      </view>
      <view class="panel stack fortune-content">
        <view class="actions">
          <button v-if="favoriteTarget" class="btn" role="button" tabindex="0" @tap="favorite"
            @keydown.enter.prevent="favorite" @keydown.space.prevent="favorite">{{ favorited ? '取消收藏' : '收藏这一期' }}</button>
          <NavLink class="link" :to="destination('explore', 'sign', { id: sign })">查看星座图鉴</NavLink>
          <NavLink class="link" :to="destination('today', 'personal', { date: range[0], timezone })">查看个人每日</NavLink>
          <NavLink v-if="favoriteTarget" class="link" :to="destination('account', 'journal-edit', { date: range[0] })">写日记</NavLink>
        </view>
      </view>
    </view>
  </view>
  <DetailDialog v-if="showSigns" title="选择星座" category="太阳星座" return-label="返回运势" @close="showSigns = false">
    <FortuneSignPicker :selected="sign" grid compact @select="chooseSign" />
  </DetailDialog>
  <DetailDialog v-if="showSource" title="解读依据" category="星座运势" return-label="返回运势" @close="showSource = false">
    <view class="stack">
      <text class="gold">{{ source }}</text>
      <text>{{ sourceType }}<text v-if="result?.content_version"> · {{ result.content_version }}</text></text>
      <text v-if="result?.published_at">第 {{ result.revision }} 版 · {{ result.published_at.slice(0, 10) }} {{ result.published_at.slice(11, 16) }} UTC 发布</text>
      <text>{{ dateLabel }} · {{ timezone }}</text>
      <text v-if="sourceType === '基础资料'">星座图鉴内容全年可读，供了解相应星座的常驻条目。</text>
      <template v-else-if="sourceType === '周期编辑稿'">
        <text v-if="result?.basis">{{ result.basis }}</text>
        <text>这是按太阳星座和周期整理的编辑内容。个人星盘行运另用出生档案计算。</text>
      </template>
      <text v-else>按所示期间的天象整理主题。</text>
    </view>
  </DetailDialog>
</template>

<style scoped>
.fortune-workspace { display: grid; grid-template-columns: minmax(224px, .34fr) minmax(0, 1fr); align-items: start; gap: clamp(16px, 3vw, 30px); }
.fortune-controls, .fortune-content { border-color: #c6a36e59; background: var(--reading-fill); box-shadow: var(--gilt-inset); }
.fortune-sign { display: flex; align-items: center; gap: 17px; }
.fortune-sign-trigger { display: none; }
.fortune-heading { gap: 4px; }
.fortune-heading .panel-head { font-family: var(--serif); font-size: clamp(25px, 3vw, 38px); text-shadow: 0 2px 8px #0c0718; }
.period-options { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); max-width: 430px; gap: 5px; }
.period-options .chip { min-height: 44px; min-width: 0; margin: 0; padding: 4px 2px; }
.fortune-date-settings { padding: 8px 0; }
.fortune-navigation .btn, .fortune-more { min-height: 44px; }
.fortune-source-line { align-items: start; gap: 10px; }
.fortune-source-line .link { flex: 0 0 auto; }
.fortune-summary { color: #fff0d7; font: 640 clamp(18px, 2.1vw, 28px)/1.55 var(--serif); }
.fortune-more { margin: 0; padding: 0; color: #f4d9a1; text-align: left; background: transparent; }
.fortune-more::after, .fortune-sign-trigger::after { border: 0; }
.fortune-section { display: grid; gap: 6px; padding: 14px 0; line-height: 1.7; border-top: 1px solid #9c758947; }
.fortune-section-title { color: #f4d9a1; font-family: var(--serif); font-size: 18px; font-weight: 700; }
@media (max-width: 767px) {
  .fortune-workspace { display: flex; flex-direction: column; }
  .fortune-workspace > view { width: 100%; }
  .fortune-controls, .fortune-desktop-badge { display: none; }
  .fortune-sign-trigger { display: inline-flex; flex: none; align-items: center; gap: 5px; min-height: 44px; padding: 4px 7px; margin: 0; border: 1px solid #aa8956; border-radius: 10px; color: #f4d9a1; background: #21172d; }
  .fortune-source-line { flex-wrap: wrap; }
}
</style>
