<script setup lang="ts">
import FortuneCulture from '../../features/calendar/FortuneCulture.vue'
import FortuneDateRail from '../../features/calendar/FortuneDateRail.vue'
import { fortuneDateOffset } from '../../features/calendar/fortuneDates'
import ResultQuestion from '../../features/ai/ResultQuestion.vue'
import { usePageReading } from '../../features/ai/pageReading'
import { computed, ref, watch } from 'vue'
import { beijingStamp } from '../../shared/beijingTime'
import ActionDock from '../../components/ActionDock.vue'
import DateField from '../../components/DateField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { isFavorited, refreshFavorites, toggleFavorite } from '../../features/account/favorites'
import { preferences } from '../../features/account/state'
import { birthTimezoneLabel } from '../../features/account/birth'
import { validZone } from '../../features/calendar/astronomy'
import { todayMoment, zonedDay } from '../../features/calendar/todayClock'
import { supportedCalendarDate } from '../../features/calendar/calendar'
import { useFortunePeriod, type FortunePeriod } from '../../features/catalog/remote'
import { useProfileSun } from '../../features/catalog/profileSun'
import { usePublicHomeSign } from '../../features/calendar/todaySubject'
import { recordHomeStage } from '../../features/catalog/contentOps'
import { signById, signOptions } from '../../features/catalog/zodiac'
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
const chosenSign = ref(signOptions.value.find(item => item.value === props.query.sign)?.value || '')
const profileSun = useProfileSun(!chosenSign.value)
const randomAllowed = computed(() => !chosenSign.value && !profileSun.checking.value && !profileSun.hasProfile.value && !profileSun.issue.value)
const { sign: publicSign } = usePublicHomeSign(computed(() => zonedDay(new Date(todayMoment.value), 'Asia/Shanghai')), randomAllowed)
const sign = computed(() => chosenSign.value || profileSun.sign.value || publicSign.value?.id || '')
const zodiac = computed(() => sign.value ? signById(sign.value) : undefined)
const revision = ref(supportedCalendarDate(props.query.date) && /^[1-9]\d{0,5}$/.test(props.query.revision || '') ? Number(props.query.revision) : undefined)
const contentRevision = ref(/^[1-9]\d{0,8}$/.test(props.query.contentRevision || '') ? Number(props.query.contentRevision) : undefined)
const requestedZone = ref(validZone(props.query.timezone) ? props.query.timezone : '')
const date = ref(supportedCalendarDate(props.query.date) ? ((revision.value || contentRevision.value) && period.value === 'tomorrow' ? offsetDate(props.query.date, -1) : props.query.date) : '')
const browsing = ref(false)
const showSource = ref(false)
const expanded = ref(false)
const stagesOpen = ref(false)
const { result, loading, failed, timezone, readAt, retry } = useFortunePeriod(zodiac, date, period, { timezone: requestedZone, revision, contentRevision, keepPublished: true })
watch([result, failed], ([payload, error]) => {
  if (props.query.from !== 'home') return
  if (error) recordHomeStage('today', 'failure')
  else if (payload) recordHomeStage('today', 'result')
}, { flush: 'post', immediate: true })
const timezoneName = computed(() => birthTimezoneLabel(timezone.value))
const anchor = computed(() => date.value || zonedDay(new Date(todayMoment.value), timezone.value))
const dateUnit = computed(() => period.value === 'today' || period.value === 'tomorrow' ? 'day' : period.value)
const openingEdition = revision.value || contentRevision.value ? { revision: revision.value, contentRevision: contentRevision.value,
  period: period.value, anchor: anchor.value, sign: sign.value } : undefined
const useCurrentEdition = ref(false)
void refreshFavorites().catch(() => undefined)

function localRange() {
  const base = parseDate(anchor.value)
  if (period.value === 'week') {
    const start = offsetDate(anchor.value, -(base.getUTCDay() + 6) % 7)
    return [start, offsetDate(start, 6)] as const
  }
  if (period.value === 'month') {
    return [new Date(Date.UTC(base.getUTCFullYear(), base.getUTCMonth(), 1)).toISOString().slice(0, 10), new Date(Date.UTC(base.getUTCFullYear(), base.getUTCMonth() + 1, 0)).toISOString().slice(0, 10)] as const
  }
  if (period.value === 'year') return [base.getUTCFullYear() + '-01-01', base.getUTCFullYear() + '-12-31'] as const
  const day = period.value === 'tomorrow' ? offsetDate(anchor.value, 1) : anchor.value
  return [day, day] as const
}

const range = computed(() => result.value?.start_date ? [result.value.start_date, result.value.end_date] as const : localRange())
const dateLabel = computed(() => range.value[0] === range.value[1]
  ? displayDate(range.value[0]) : displayDate(range.value[0]) + ' 至 ' + displayDate(range.value[1]))
const periodLabel = computed(() => periods.find(item => item.value === period.value)?.label)
const source = computed(() => result.value?.source || '命盘说-万象有解星座基础图鉴')
const sourceType = computed(() => result.value?.content_kind === 'period_editorial' ? '本期星座运势'
  : result.value?.content_kind === 'transit_theme' ? '天象主题' : '基础资料')
const sections = computed(() => result.value?.sections || [
  { id: 'general', title: '基础观察', content: zodiac.value?.prompt || '' },
  { id: 'social', title: '关系观察', content: zodiac.value?.relationship || '' },
])
const summary = computed(() => result.value?.summary || zodiac.value?.prompt || '')
const action = computed(() => result.value?.action || summary.value)
const { contextKey, prepare } = usePageReading('fortune', () => {
  if (!zodiac.value || !summary.value) return
  return { summary: summary.value, facts: [
    { label: '太阳星座', value: zodiac.value.name }, { label: '所选周期', value: dateLabel.value },
    { label: '内容来源', value: sourceType.value }, { label: '行动建议', value: action.value },
    ...sections.value.filter(item => item.id !== 'general').slice(0, 4).map(item => ({ label: item.title, value: item.content })),
  ] }
})
const reviewPoints = computed(() => result.value?.review_points || [])
const stageTitle = computed(() => ({ today: '', tomorrow: '', week: '本周进展', month: '本月复盘', year: '年度阶段' })[period.value])
const topics = computed(() => sections.value.filter(item => item.id !== 'general'))
const focus = computed(() => topics.value.find(item => item.id === result.value?.primary_topic) || topics.value[0])
const otherTopics = computed(() => topics.value.filter(item => item !== focus.value))
const culture = computed(() => result.value?.cultural || {})
const favoriteTarget = computed(() => {
  const current = result.value
  if (current?.availability !== 'published' || (!current.revision && !current.content_revision)) return
  return destination('today', 'fortune', {
    date: current.start_date, sign: current.sign, period: current.period,
    revision: current.revision ? String(current.revision) : undefined, timezone: current.timezone,
    contentRevision: current.content_revision ? String(current.content_revision) : undefined,
  })
})
const favorited = computed(() => !!favoriteTarget.value && isFavorited(favoriteTarget.value))

function browse() {
  revision.value = undefined
  contentRevision.value = undefined
  expanded.value = false
  stagesOpen.value = false
  showSource.value = false
}

function chooseSign(value: string) {
  if (chosenSign.value === value) return
  browse()
  chosenSign.value = value
  preferences.write({ ...preferences.state.value, sign: value, fortuneMode: 'sign' })
}

function choosePeriod(value: FortunePeriod) {
  if (period.value === value) return
  browse()
  period.value = value
  if (!useCurrentEdition.value && openingEdition?.period === value && openingEdition.anchor === anchor.value && openingEdition.sign === sign.value) {
    revision.value = openingEdition.revision
    contentRevision.value = openingEdition.contentRevision
  }
}

function previousPublished() {
  const earlier = result.value?.previous_published_start
  if (earlier) chooseDate(offsetDate(earlier, period.value === 'tomorrow' ? -1 : 0))
}

function adjacent(amount: number) {
  return fortuneDateOffset(anchor.value, dateUnit.value, amount)
}

function chooseDate(day: string) {
  if (!supportedCalendarDate(day) || day === anchor.value) return
  browse()
  date.value = day
}

function resetDate() {
  browse()
  date.value = requestedZone.value = ''
  browsing.value = false
}

function chooseCurrentEdition() {
  useCurrentEdition.value = true
  browse()
}

async function favorite() {
  const target = favoriteTarget.value
  if (!target) return
  const value = {
    id: [sign.value, period.value, range.value[0], result.value?.content_revision ? 'editorial-' + result.value.content_revision : result.value?.revision, timezone.value].join(':'),
    title: [zodiac.value?.name, periodLabel.value, dateLabel.value].filter(Boolean).join(' · '),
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
    <view v-if="!zodiac" class="panel stack fortune-head">
      <text class="muted" role="status">{{ profileSun.checking.value ? '正在确认档案星座…' : profileSun.issue.value || '选择一个星座，查看对应运势。' }}</text>
      <SelectField v-if="!profileSun.checking.value" label="选择星座" :options="signOptions" @update:model-value="chooseSign" />
    </view>
    <view v-if="zodiac" class="stack">
      <view class="panel reading-panel stack fortune-head">
        <view class="fortune-sign">
          <view class="fortune-desktop-badge"><ZodiacBadge :sign="zodiac" small /></view>
          <view class="fortune-mobile-sign"><SelectField hide-label label="选择星座" :model-value="sign" :options="signOptions" @update:model-value="chooseSign">
            <template #trigger><view class="fortune-sign-trigger"><ZodiacBadge :sign="zodiac" contrast /></view></template>
          </SelectField></view>
          <view class="stack fortune-heading">
            <text class="panel-head">{{ zodiac.name }} · {{ periodLabel }}</text>
            <text class="gold">{{ dateLabel }}</text>
            <text class="muted small">{{ timezoneName }}<text v-if="period === 'week'"> · 周一至周日</text></text>
          </view>
        </view>
        <view class="period-options" aria-label="运势周期">
          <button v-for="item in periods" :key="item.value" class="chip" :class="{ selected: period === item.value }"
            :aria-pressed="period === item.value" role="button" tabindex="0" @tap="choosePeriod(item.value)"
            @keydown.enter.prevent="choosePeriod(item.value)" @keydown.space.prevent="choosePeriod(item.value)">{{ item.label }}</button>
        </view>
        <FortuneDateRail :date="anchor" :unit="dateUnit" :day-offset="period === 'tomorrow' ? 1 : 0" @select="chooseDate" />
        <text v-if="loading" class="muted" role="status">正在读取这一期…</text>
        <template v-if="!loading || result">
          <text class="fortune-summary">{{ action }}</text>
          <view v-if="failed" class="notice stack">
            <text role="status">{{ readAt ? '暂时无法更新。上次读取于北京时间 ' + beijingStamp(readAt) + '。' : '暂时无法读取这一期。当前显示星座图鉴的常驻内容。' }}</text>
            <button class="link" @tap="retry">重试读取</button>
          </view>
          <view v-else-if="!live || result?.availability === 'missing'" class="notice stack" role="status">
            <text>{{ revision ? '这次保存的运势暂时打不开。' : live ? '本期运势暂未更新，先看看这个星座平时可以留意什么。' : '下面是这个星座的日常建议。' }}</text>
            <button v-if="revision" class="link" @tap="chooseCurrentEdition">查看该期当前版次</button>
            <button v-else-if="result?.previous_published_start" class="link" role="button" tabindex="0"
              @tap="previousPublished" @keydown.enter.prevent="previousPublished">查看上一期已发布稿</button>
          </view>
          <view class="row fortune-source-line">
            <text class="gold small">{{ sourceType }} · {{ source }}</text>
            <ActionDock label="运势依据">
              <button class="btn" aria-haspopup="dialog" role="button" tabindex="0" @tap="showSource = true"
                @keydown.enter.prevent="showSource = true" @keydown.space.prevent="showSource = true">查看解读依据</button>
            </ActionDock>
          </view>
          <ResultQuestion v-if="summary" role-id="astrologer" :scope="zodiac.name + ' · ' + dateLabel"
            :context-key="contextKey" :prepare="prepare" :summary="summary" :suggestion="action === summary ? undefined : action" />
          <view class="actions fortune-navigation">
            <button class="btn" role="button" :tabindex="supportedCalendarDate(adjacent(-1)) ? 0 : -1"
              :disabled="!supportedCalendarDate(adjacent(-1))" :aria-disabled="!supportedCalendarDate(adjacent(-1))" @tap="chooseDate(adjacent(-1))"
              @keydown.enter.prevent="chooseDate(adjacent(-1))">上一期</button>
            <button class="btn" role="button" :tabindex="supportedCalendarDate(adjacent(1)) ? 0 : -1"
              :disabled="!supportedCalendarDate(adjacent(1))" :aria-disabled="!supportedCalendarDate(adjacent(1))" @tap="chooseDate(adjacent(1))"
              @keydown.enter.prevent="chooseDate(adjacent(1))">下一期</button>
            <button class="link" role="button" tabindex="0" :aria-expanded="browsing" @tap="browsing = !browsing"
              @keydown.enter.prevent="browsing = !browsing">{{ browsing ? '收起日期' : '日期' }}</button>
          </view>
          <text v-if="!supportedCalendarDate(adjacent(-1)) || !supportedCalendarDate(adjacent(1))" class="muted small">可查日期从 1901-01-01 到 2099-12-31。</text>
          <view v-if="browsing" class="stack fortune-date-settings">
            <DateField :model-value="anchor" :label="period === 'tomorrow' ? '起算日期（取次日）' : '定位日期'"
              start="1901-01-01" end="2099-12-31" @update:model-value="chooseDate" />
            <button v-if="date || requestedZone" class="link" @tap="resetDate">回到当前</button>
          </view>
          <view v-if="summary !== action" class="fortune-section">
            <text class="fortune-section-title content-title">综合</text><text>{{ summary }}</text>
          </view>
          <view v-if="focus" class="fortune-section">
            <text class="fortune-section-title content-title">{{ focus.title }}</text>
            <text>{{ focus.content }}</text>
          </view>
        </template>
      </view>
      <view v-if="(!loading || result) && reviewPoints.length" class="panel reading-panel stack fortune-content">
        <button v-if="reviewPoints.length > 1" class="row fortune-more" :aria-expanded="stagesOpen" role="button" tabindex="0" @tap="stagesOpen = !stagesOpen"
          @keydown.enter.prevent="stagesOpen = !stagesOpen" @keydown.space.prevent="stagesOpen = !stagesOpen">
          <text>{{ stageTitle }}</text><text aria-hidden="true">{{ stagesOpen ? '⌃' : '⌄' }}</text>
        </button>
        <text v-else class="panel-head">{{ stageTitle }}</text>
        <view v-for="point in stagesOpen ? reviewPoints : reviewPoints.slice(0, 1)" :key="point.label" class="fortune-section">
          <text class="fortune-section-title content-title">{{ point.label }}</text><text>{{ point.content }}</text>
        </view>
      </view>
      <view v-if="(!loading || result) && otherTopics.length" class="panel stack fortune-content">
        <button class="row fortune-more" :aria-expanded="expanded" role="button" tabindex="0" @tap="expanded = !expanded"
          @keydown.enter.prevent="expanded = !expanded" @keydown.space.prevent="expanded = !expanded">
          <text>{{ expanded ? '收起全部主题' : '展开全部主题' }}</text><text aria-hidden="true">{{ expanded ? '⌃' : '⌄' }}</text>
        </button>
        <template v-if="expanded">
          <view v-for="item in otherTopics" :key="item.id" class="fortune-section">
            <text class="fortune-section-title content-title">{{ item.title }}</text><text>{{ item.content }}</text>
          </view>
        </template>
      </view>
      <view v-if="(!loading || result) && (culture.color || culture.number != null || culture.direction || culture.flower || culture.stone)" class="panel stack fortune-content">
        <FortuneCulture :items="culture" />
        <text v-if="culture.direction" class="muted small">参考方位 · {{ culture.direction }}</text>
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

  <DetailDialog v-if="showSource" title="解读依据" category="星座运势" return-label="返回运势" @close="showSource = false">
    <view class="stack">
      <text class="gold">{{ source }}</text>
      <text>{{ sourceType }}</text>
      <text v-if="result?.published_at">更新于 {{ beijingStamp(result.published_at, true) }}（北京时间）</text>
      <text>{{ dateLabel }} · {{ timezoneName }}</text>
      <text v-if="sourceType === '基础资料'">星座图鉴内容全年可读，供了解相应星座的常驻条目。</text>
      <template v-else-if="sourceType === '本期星座运势'">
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
.fortune-mobile-sign { display: none; }
.fortune-heading { gap: 4px; }
.fortune-heading .panel-head { font-family: var(--serif); font-size: clamp(25px, 3vw, 38px); }
.period-options { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); max-width: 430px; gap: 5px; }
.period-options .chip { min-height: var(--control-height); min-width: 0; margin: 0; padding: 4px 2px; }
.fortune-date-settings { padding: 8px 0; }
.fortune-navigation .btn, .fortune-more { min-height: var(--control-height); }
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
  .fortune-mobile-sign { display: block; flex: 0 0 6.5em; min-width: 0; }
  .fortune-sign-trigger { box-sizing: border-box; display: flex; width: 100%; align-items: center; min-height: 44px; padding: 4px var(--select-arrow-space) 4px 7px; margin: 0; border: 1px solid #aa8956; border-radius: 10px; color: #f4d9a1; background: #21172d; }
  .fortune-source-line { flex-wrap: wrap; }
}

.fortune-workspace, .fortune-head, .fortune-content { font-size:var(--reader-unit); }
.fortune-summary { font-size:clamp(1.125em, 2.1vw, 1.75em); }
</style>
