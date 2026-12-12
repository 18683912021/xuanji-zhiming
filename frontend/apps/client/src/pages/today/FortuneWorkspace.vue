<script setup lang="ts">
import FortuneCulture from '../../features/calendar/FortuneCulture.vue'
import ResultQuestion from '../../features/ai/ResultQuestion.vue'
import { usePageReading } from '../../features/ai/pageReading'
import { computed, ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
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
import { clientPlatform, recordHomeStage } from '../../features/catalog/contentOps'
import { signById, signOptions } from '../../features/catalog/zodiac'
import FortuneSignPicker from '../../features/catalog/FortuneSignPicker.vue'
import ZodiacBadge from '../../features/catalog/ZodiacBadge.vue'
import { live, restoreIdentity } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'
import { displayDate, offsetDate, parseDate } from '../../shared/storage'

const props = defineProps<{ query: Query }>()
const periodNames = { today: '今日', tomorrow: '明日', week: '本周', month: '本月', year: '今年' }
const editablePeriods = ['today', 'month', 'year'] as const
const requestedPeriod = Object.keys(periodNames).find(value => value === props.query.period) as FortunePeriod | undefined
const period = ref<FortunePeriod>(requestedPeriod || 'today')
const chosenSign = ref(signOptions.value.find(item => item.value === props.query.sign)?.value || '')
const profileSun = useProfileSun(!chosenSign.value)
const randomAllowed = computed(() => !chosenSign.value && !profileSun.checking.value && !profileSun.hasProfile.value && !profileSun.issue.value)
const { sign: publicSign, manual: publicChoice } = usePublicHomeSign(computed(() => zonedDay(new Date(todayMoment.value), 'Asia/Shanghai')), randomAllowed)
const sign = computed(() => chosenSign.value || profileSun.sign.value || publicSign.value?.id || '')
const zodiac = computed(() => sign.value ? signById(sign.value) : undefined)
const revision = ref(supportedCalendarDate(props.query.date) && /^[1-9]\d{0,5}$/.test(props.query.revision || '') ? Number(props.query.revision) : undefined)
const contentRevision = ref(/^[1-9]\d{0,8}$/.test(props.query.contentRevision || '') ? Number(props.query.contentRevision) : undefined)
const requestedZone = ref(validZone(props.query.timezone) ? props.query.timezone : '')
const date = ref(supportedCalendarDate(props.query.date) ? ((revision.value || contentRevision.value) && period.value === 'tomorrow' ? offsetDate(props.query.date, -1) : props.query.date) : '')
const { result, loading, failed, timezone, readAt, retry } = useFortunePeriod(zodiac, date, period, { timezone: requestedZone, revision, contentRevision, keepPublished: true })
watch([result, failed], ([payload, error]) => {
  if (props.query.from !== 'home') return
  if (error) recordHomeStage('today', 'failure')
  else if (payload) recordHomeStage('today', 'result')
}, { flush: 'post', immediate: true })
const timezoneName = computed(() => birthTimezoneLabel(timezone.value))
const currentDay = computed(() => zonedDay(new Date(todayMoment.value), timezone.value))
const anchor = computed(() => date.value || currentDay.value)
const archived = computed(() => Boolean(revision.value || contentRevision.value || (date.value && date.value !== currentDay.value)))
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
const periodLabel = computed(() => periodNames[period.value])
const reading = computed(() => result.value?.availability !== 'missing' && result.value?.summary ? result.value : undefined)
const unavailableMessage = computed(() => {
  if (failed.value) return readAt.value ? '暂时无法更新，当前显示此前读取的同一版。' : '这一期暂时未能读取。'
  if (!live) return '连接星历服务后可查看所选星座的运势。'
  if (revision.value || contentRevision.value) return '所选的历史运势版本暂时无法读取。'
  if (result.value?.availability === 'missing') {
    return archived.value ? '所选日期的运势暂未发布。' : periodLabel.value + '运势暂未发布。'
  }
  return '这一期暂时未能读取。'
})
const summary = computed(() => reading.value?.summary || '')
const action = computed(() => reading.value?.action || '')
const stars = computed(() => reading.value?.overall_stars)
const aspectGroups = [
  { id: 'work', title: '事业与学业', icon: 'book', parts: [{ id: 'work', label: '事业', icon: 'note' }, { id: 'study', label: '学业', icon: 'book' }] },
  { id: 'love', title: '感情', icon: 'heart', parts: [{ id: 'love', label: '' }, { id: 'single', label: '单身', icon: 'user' }, { id: 'partner', label: '有伴', icon: 'match' }] },
  { id: 'wealth', title: '财运', icon: 'fortune-wealth', parts: [{ id: 'wealth', label: '' }] },
  { id: 'health', title: '健康', icon: 'bazi', parts: [{ id: 'health', label: '' }] },
  { id: 'social', title: '人际', icon: 'message', parts: [{ id: 'social', label: '' }] },
]
const groups = computed(() => {
  const contents = new Map(reading.value?.sections.map(item => [item.id, item.content]))
  return aspectGroups.map(group => ({ ...group, parts: group.parts
    .map(part => ({ ...part, content: contents.get(part.id) })).filter(part => part.content) }))
    .filter(group => group.parts.length)
})
const culture = computed(() => reading.value?.cultural || {})
const hasCulture = computed(() => Boolean(culture.value.color || culture.value.flower || culture.value.stone || culture.value.number != null))
const { contextKey, prepare } = usePageReading('fortune', () => {
  const current = reading.value
  if (!current) return
  return { fortune: {
    sign: current.sign, day: current.anchor, period: current.period, timezone: current.timezone, platform: clientPlatform(),
    revision: current.revision, content_revision: current.content_revision, content_version: current.content_version,
    stage_key: current.stage?.key,
  } }
})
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
}

function chooseSign(value: string) {
  if (chosenSign.value === value) return
  browse()
  chosenSign.value = value
  preferences.write({ ...preferences.state.value, sign: value, fortuneMode: 'sign' })
}

function choosePeriod(value: FortunePeriod) {
  if (period.value === value) return
  resetDate()
  period.value = value
}

function resetDate() {
  browse()
  date.value = requestedZone.value = ''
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
    <view v-else class="stack fortune-main">
      <view class="panel reading-panel stack fortune-head">
        <view class="fortune-sign">
          <view class="fortune-desktop-badge"><ZodiacBadge :sign="zodiac" small /></view>
          <view class="fortune-mobile-sign"><SelectField hide-label label="选择星座" :model-value="sign" :options="signOptions" @update:model-value="chooseSign">
            <template #trigger><view class="fortune-sign-trigger"><ZodiacBadge :sign="zodiac" contrast /></view></template>
          </SelectField></view>
          <view class="stack fortune-heading">
            <text class="panel-head">{{ zodiac.name }} · {{ periodLabel }}</text>
            <text class="gold">{{ dateLabel }}</text>
            <text class="muted small">{{ timezoneName }}<text v-if="!chosenSign && profileSun.sign.value"> · 默认档案</text><text v-else-if="!chosenSign && publicSign && !publicChoice"> · 随机星座</text></text>
          </view>
        </view>
        <view class="fortune-controls-row">
          <view class="period-options" aria-label="运势周期">
            <button v-for="item in editablePeriods" :key="item" class="chip" :class="{ selected: period === item }"
              :aria-pressed="period === item" role="button" tabindex="0" @tap="choosePeriod(item)"
              @keydown.enter.prevent="choosePeriod(item)" @keydown.space.prevent="choosePeriod(item)">{{ periodNames[item] }}</button>
          </view>
          <ResultQuestion v-if="reading" class="fortune-deep" role-id="astrologer" :scope="zodiac.name + ' · ' + dateLabel"
            :context-key="contextKey" :prepare="prepare" :summary="summary" :suggestion="action === summary ? undefined : action" />
          <view v-else class="fortune-deep fortune-deep-placeholder" aria-hidden="true"><text class="btn">深度解读</text></view>
        </view>
        <button v-if="archived" class="link fortune-archive" @tap="resetDate">回到本期</button>
        <text v-if="loading && !reading" class="muted" role="status">正在读取这一期…</text>
        <view v-else-if="failed || !live || !reading" class="notice stack" role="status">
          <text>{{ unavailableMessage }}</text>
          <button v-if="failed" class="link" @tap="retry">重试读取</button>
        </view>
        <view v-if="reading" class="fortune-lead" data-fortune-overall>
          <view class="fortune-section-heading">
            <view class="fortune-medal"><AppIcon name="today" /></view>
            <text class="fortune-section-title content-title" role="heading" aria-level="2">综合</text>
            <view v-if="stars" class="fortune-stars" :aria-label="'综合参考 ' + stars + ' 星，满分 5 星'">
              <text v-for="star in 5" :key="star" :class="{ 'is-lit': star <= stars }" aria-hidden="true">★</text>
            </view>
          </view>
          <text class="fortune-copy">{{ summary }}</text>
          <view v-if="reading.stage" class="fortune-stage">
            <text class="fortune-stage-label">{{ periodLabel }} · {{ reading.stage.label }}</text>
            <text>{{ reading.stage.advice }}</text>
          </view>
          <text v-if="action && action !== summary" class="fortune-action"><text class="gold">可以先做</text> {{ action }}</text>
          <text class="muted small">太阳星座 · 娱乐参考</text>
        </view>
      </view>
      <template v-if="reading">
        <view class="fortune-topics">
          <view v-for="group in groups" :key="group.id" class="panel fortune-content" :class="'topic-' + group.id" :data-fortune-topic="group.id">
            <view class="fortune-section-heading">
              <view class="fortune-medal"><AppIcon :name="group.icon" /></view>
              <text class="fortune-section-title content-title" role="heading" aria-level="2">{{ group.title }}</text>
            </view>
            <view v-for="part in group.parts" :key="part.id" class="fortune-topic-part">
              <view v-if="part.label" class="fortune-part-label">
                <AppIcon v-if="part.icon" :name="part.icon" /><text>{{ part.label }}</text>
              </view>
              <text class="fortune-copy">{{ part.content }}</text>
            </view>
          </view>
        </view>
        <view v-if="hasCulture" class="panel fortune-content fortune-luck" data-fortune-culture>
          <view class="fortune-section-heading">
            <view class="fortune-medal"><AppIcon name="ai" /></view>
            <text class="fortune-section-title content-title" role="heading" aria-level="2">幸运参考</text>
          </view>
          <FortuneCulture :items="culture" zodiac hide-caption />
        </view>
        <view class="fortune-followup actions">
          <button v-if="favoriteTarget" class="btn" @tap="favorite" @keydown.enter.prevent="favorite">{{ favorited ? '取消收藏' : '收藏这一期' }}</button>
          <NavLink class="link" :to="destination('today', 'personal')">查看个人今日运势</NavLink>
        </view>
      </template>
    </view>
  </view>

</template>

<style scoped>
.fortune-workspace { display: grid; grid-template-columns: minmax(224px, .34fr) minmax(0, 1fr); align-items: start; gap: clamp(16px, 3vw, 30px); }
.fortune-main { min-width: 0; }
.fortune-controls, .fortune-content { border-color: #c6a36e59; background: var(--reading-fill); box-shadow: var(--gilt-inset); }
.fortune-sign { display: flex; align-items: center; gap: 17px; }
.fortune-mobile-sign { display: none; }
.fortune-heading { gap: 4px; }
.fortune-heading .panel-head { font-family: var(--serif); font-size: clamp(25px, 3vw, 38px); }
.fortune-controls-row { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }
.period-options { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); flex: 1 1 auto; max-width: 258px; gap: 5px; }
.period-options .chip { min-height: var(--control-height); min-width: 0; margin: 0; padding: 4px 2px; }
.fortune-deep { flex: none; }
.fortune-deep :deep(.btn) { min-height: var(--control-height); margin: 0; white-space: nowrap; }
.fortune-deep-placeholder { visibility: hidden; }
.fortune-archive { justify-self: start; }
.fortune-sign-trigger::after { border: 0; }
.fortune-lead { display: grid; gap: 9px; padding-top: 14px; border-top: 1px solid #c9a57255; }
.fortune-section-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 9px; min-width: 0; }
.fortune-section-title { color: #f4d9a1; font: 700 1.2em/1.35 var(--serif); }
.fortune-medal { display: grid; place-items: center; flex: none; width: 37px; height: 37px; border-radius: 50%; border: 1px solid #bb965d85; background: radial-gradient(circle at 40% 28%, #64464b, #2c1d37 67%, #1b1225); box-shadow: inset 0 1px #f4cd8e38, 0 3px 8px #0e071b8a; }
.fortune-medal :deep(.app-icon) { width: 29px; height: 29px; }
.fortune-stars { display: flex; gap: 3px; margin-left: auto; font-size: 1.05em; color: #907681; }
.fortune-stars .is-lit { color: #f0ca81; text-shadow: 0 1px 5px #bc824c80; }
.fortune-copy { color: var(--text); line-height: 1.68; overflow-wrap: anywhere; }
.fortune-action { color: #e9d7d5; line-height: 1.55; }
.fortune-stage { display: flex; align-items: baseline; flex-wrap: wrap; gap: 5px 10px; padding: 8px 11px; border-left: 2px solid #d0a260; border-radius: 0 6px 6px 0; background: #d5a96315; color: #efdee7; font-size: .9em; line-height: 1.5; }
.fortune-stage-label, .fortune-part-label { flex: none; color: #efcd91; font-weight: 650; }
.fortune-topics { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.fortune-content { display: grid; align-content: start; gap: 10px; min-width: 0; }
.fortune-topic-part { display: grid; gap: 2px; }
.fortune-topic-part + .fortune-topic-part { padding-top: 8px; border-top: 1px solid #b48c7250; }
.fortune-part-label { display: flex; align-items: center; gap: 6px; font-size: .88em; }
.fortune-part-label :deep(.app-icon) { width: 18px; height: 18px; }
.topic-social { grid-column: 1 / -1; }
.fortune-followup { padding: 0 0 4px; align-items: center; }
@media (max-width: 1000px) { .fortune-topics { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 767px) {
  .fortune-workspace { display: flex; flex-direction: column; }
  .fortune-workspace > view { width: 100%; }
  .fortune-controls, .fortune-desktop-badge { display: none; }
  .fortune-mobile-sign { display: block; flex: 0 0 4.7em; min-width: 0; }
  .fortune-sign-trigger { box-sizing: border-box; display: flex; width: 100%; align-items: center; min-height: 44px; padding: 4px var(--select-arrow-space) 4px 7px; margin: 0; border: 1px solid #aa8956; border-radius: 10px; color: #f4d9a1; background: #21172d; }
}

.fortune-workspace, .fortune-head, .fortune-content { font-size:var(--reader-unit); }
</style>
