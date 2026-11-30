<script setup lang="ts">
import { computed, ref } from 'vue'
import DateField from '../../components/DateField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { isFavorited, toggleFavorite } from '../../features/account/favorites'
import { preferences } from '../../features/account/state'
import { useFortunePeriod, type FortunePeriod } from '../../features/catalog/remote'
import { signById, signs } from '../../features/catalog/zodiac'
import ZodiacBadge from '../../features/catalog/ZodiacBadge.vue'
import { live } from '../../shared/api'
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
const date = ref(props.query.date && /^\d{4}-\d{2}-\d{2}$/.test(props.query.date)
  && dateKey(parseDate(props.query.date)) === props.query.date ? props.query.date : '')
const anchor = computed(() => date.value || dateKey())
const browsing = ref(false)
const showSource = ref(false)
const { result, loading, failed, timezone, retry } = useFortunePeriod(zodiac, date, period)
const options = signs.map(({ id, name }) => ({ value: id, label: name }))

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
const periodLabel = computed(() => {
  if (!date.value) return periods.find(item => item.value === period.value)?.label
  return { today: '单日', tomorrow: '次日', week: '周运', month: '月运', year: '年运' }[period.value]
})
const source = computed(() => result.value?.source || '玄机知命星座基础图鉴')
const sourceType = computed(() => result.value?.content_kind === 'period_editorial' ? '周期编辑稿'
  : result.value?.content_kind === 'transit_theme' ? '天象主题' : '基础资料')
const sections = computed(() => result.value?.sections || [
  { id: 'general', title: '基础观察', content: zodiac.value.prompt },
  { id: 'social', title: '关系观察', content: zodiac.value.relationship },
])
const culture = computed(() => result.value?.cultural || {})
const favoriteTarget = computed(() => destination('today', 'fortune', {
  date: period.value === 'tomorrow' ? offsetDate(range.value[0], -1) : range.value[0],
  sign: sign.value, period: period.value,
}))
const favorited = computed(() => isFavorited(favoriteTarget.value))

function chooseSign(value: string) {
  sign.value = value
  preferences.write({ ...preferences.state.value, sign: value, fortuneMode: 'sign' })
}

function previous() {
  date.value = offsetDate(range.value[0], period.value === 'tomorrow' ? -2 : -1)
}

function resetDate() {
  date.value = ''
  browsing.value = false
}

function favorite() {
  void toggleFavorite({
    id: [sign.value, period.value, range.value[0]].join(':'),
    title: [zodiac.value.name, periodLabel.value, dateLabel.value].filter(Boolean).join(' · '),
    to: favoriteTarget.value,
  })
}
</script>

<template>
  <view class="fortune-workspace">
    <view class="panel stack fortune-controls">
      <view class="fortune-sign-field"><SelectField :model-value="sign" label="选择星座" :options="options" @update:model-value="chooseSign" /></view>
      <NavLink class="link" :to="destination('explore', 'sign', { id: sign })">查看星座图鉴</NavLink>
      <NavLink class="btn" :to="destination('today', 'personal')">查看个人运势</NavLink>
    </view>
    <view class="stack">
      <view class="panel stack fortune-head">
        <view class="fortune-sign">
          <ZodiacBadge :sign="zodiac" small />
          <view class="stack fortune-heading">
            <text class="panel-head">{{ zodiac.name }} · {{ periodLabel }}</text>
            <text class="gold">{{ dateLabel }}</text>
            <text class="muted small">时区 {{ timezone }}<text v-if="period === 'week'"> · 周一至周日</text></text>
          </view>
        </view>
        <view class="row fortune-source-line">
          <text class="gold small">{{ sourceType }} · {{ source }}</text>
          <button class="link" @tap="showSource = true">内容来源</button>
        </view>
        <scroll-view scroll-x class="period-scroll" :show-scrollbar="false" aria-label="运势周期">
          <view class="chips period-options">
            <button v-for="item in periods" :key="item.value" class="chip" :class="{ selected: period === item.value }"
              :aria-pressed="period === item.value" @tap="period = item.value">{{ item.label }}</button>
          </view>
        </scroll-view>
        <view class="actions">
          <button class="link" @tap="previous">上一期</button>
          <button class="link" @tap="browsing = !browsing">{{ browsing ? '收起日期' : '查看往期' }}</button>
          <button v-if="date" class="link" @tap="resetDate">回到当前</button>
        </view>
        <DateField v-if="browsing" :model-value="anchor" label="定位日期" start="1901-01-01" end="2099-12-31"
          @update:model-value="date = $event" />
      </view>
      <view class="panel stack fortune-content">
        <text v-if="loading" class="muted" role="status">正在读取这一期…</text>
        <template v-else>
          <view v-if="failed" class="notice stack">
            <text>暂时无法读取这一期。下方为本机图鉴的常驻内容。</text>
            <button class="link" @tap="retry">重试读取</button>
          </view>
          <text v-else-if="!live || result?.availability === 'missing'" class="notice">
            {{ live ? '该周期暂无发布内容。下方为星座图鉴的常驻内容。' : '本机展示星座图鉴的常驻内容。' }}
          </text>
          <view v-for="item in sections" :key="item.id" class="fortune-section">
            <text class="fortune-section-title">{{ item.title }}</text>
            <text>{{ item.content }}</text>
          </view>
          <view v-if="culture.color || culture.number != null || culture.direction" class="fortune-section">
            <text class="fortune-section-title">文化栏目</text>
            <view class="chips">
              <text v-if="culture.color" class="tag">幸运色 · {{ culture.color }}</text>
              <text v-if="culture.number != null" class="tag">参考数字 · {{ culture.number }}</text>
              <text v-if="culture.direction" class="tag">参考方位 · {{ culture.direction }}</text>
            </view>
          </view>
          <view class="actions">
            <button class="btn" @tap="favorite">{{ favorited ? '取消收藏' : '收藏这一期' }}</button>
            <NavLink class="btn" :to="destination('account', 'journal-edit', { date: range[0] })">写日记</NavLink>
          </view>
        </template>
      </view>
    </view>
  </view>
  <DetailDialog v-if="showSource" title="内容来源" category="星座运势" return-label="返回运势" @close="showSource = false">
    <view class="stack">
      <text class="gold">{{ source }}</text>
      <text>{{ sourceType }}<text v-if="result?.content_version"> · {{ result.content_version }}</text></text>
      <text v-if="result?.published_at">发布于 {{ result.published_at.slice(0, 10) }} UTC</text>
      <text>{{ dateLabel }} · {{ timezone }}</text>
      <text v-if="sourceType === '基础资料'">星座图鉴内容全年可读，供了解相应星座的常驻条目。</text>
      <text v-else-if="sourceType === '周期编辑稿'">编辑将建议编入指定星座和周期，文化栏字段随同一篇稿件发布。</text>
      <text v-else>按所示期间的天象整理主题。</text>
    </view>
  </DetailDialog>
</template>

<style scoped>
.fortune-workspace { display: grid; grid-template-columns: minmax(224px, .34fr) minmax(0, 1fr); align-items: start; gap: clamp(16px, 3vw, 30px); }
.fortune-head, .fortune-controls, .fortune-content { border-color: #c6a36e59; background: radial-gradient(ellipse at 14% 0%, #6a486546, transparent 72%), #21152fcc; box-shadow: inset 0 1px #faddaf21, 0 18px 44px #0e0a1980; }
.fortune-sign { display: flex; align-items: center; gap: 17px; }
.fortune-heading { gap: 4px; }
.fortune-heading .panel-head { font-family: var(--serif); font-size: clamp(25px, 3vw, 38px); text-shadow: 0 2px 8px #0c0718; }
.period-scroll { width: 100%; white-space: nowrap; }
.period-options { display: inline-flex; flex-wrap: nowrap; align-items: center; gap: 7px; padding: 2px; }
.period-options .chip { min-height: 43px; min-width: 55px; }
.fortune-source-line { align-items: start; gap: 10px; }
.fortune-source-line .link { flex: 0 0 auto; }
.fortune-section { display: grid; gap: 6px; padding: 14px 0; line-height: 1.7; border-top: 1px solid #9c758947; }
.fortune-section-title { color: #f4d9a1; font-family: var(--serif); font-size: 18px; font-weight: 700; }
@media (max-width: 767px) {
  .fortune-workspace { display: flex; flex-direction: column; }
  .fortune-workspace > view { width: 100%; }
  .fortune-controls { grid-template-columns: 1fr 1fr; align-items: center; gap: 11px; }
  .fortune-sign-field { grid-column: 1 / -1; }
  .fortune-source-line { flex-wrap: wrap; }
}
</style>
