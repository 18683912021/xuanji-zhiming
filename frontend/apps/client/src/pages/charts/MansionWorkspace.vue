<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import DateField from '../../components/DateField.vue'
import MansionDetail from '../../features/charts/MansionDetail.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import ProfileRequired from '../../features/account/ProfileRequired.vue'
import { birthTimezoneLabel } from '../../features/account/birth'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import { refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { dateInZone, validZone, zoneOptions } from '../../features/calendar/astronomy'
import { supportedCalendarDate } from '../../features/calendar/calendar'
import { mansionForDate, mansionGroups, mansionPair, mansionReference, mansionRule, mansions, mansionSource, type Mansion } from '../../features/charts/mansions'
import { apiMessage, live, restoreIdentity } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'
import { dateKey, offsetDate, parseDate } from '../../shared/storage'

const props = defineProps<{ query: Query }>()
let groupArt = '/static/h5/mansions/mansion-four.webp'
// #ifdef MP-WEIXIN
groupArt = '/pages/charts/static/mansion-four.webp'
// #endif
const modes = [
  { id: 'day', label: '值日星宿' }, { id: 'atlas', label: '星宿图鉴' },
  { id: 'natal', label: '本命星宿' }, { id: 'pair', label: '双人主题' },
] as const
const mode = ref<(typeof modes)[number]['id']>(modes.find(item => item.id === props.query.mode)?.id || 'day')
const initialZone = props.query.timezone || props.query.tz
const zone = ref(validZone(initialZone) ? initialZone : 'Asia/Shanghai')
const explicitDate = ref(supportedCalendarDate(props.query.date) ? props.query.date : '')
const birthday = ref(mode.value === 'natal' ? explicitDate.value : '')
const manual = ref(Boolean(birthday.value && !props.query.id))
const now = ref(new Date())
const date = computed(() => explicitDate.value || dateInZone(zone.value, now.value))
const daily = computed(() => mansionForDate(date.value))
const choices = computed(() => zoneOptions.some(item => item.value === zone.value) ? zoneOptions
  : [...zoneOptions, { value: zone.value, label: zone.value }])
const firstId = ref(props.query.id || '')
const secondId = ref(props.query.second || '')
const firstOptions = computed(() => savedProfiles.value.filter(item => mode.value !== 'pair' || item.id !== secondId.value))
const first = computed(() => firstOptions.value.find(item => item.id === firstId.value))
const secondOptions = computed(() => savedProfiles.value.filter(item => item.id !== firstId.value))
const second = computed(() => secondOptions.value.find(item => item.id === secondId.value))
const natal = computed(() => mansionForDate(mode.value === 'natal' && manual.value ? birthday.value : first.value?.date || ''))
const other = computed(() => mansionForDate(second.value?.date || ''))
const pair = computed(() => natal.value && other.value ? mansionPair(natal.value.mansion, other.value.mansion) : undefined)
const selectedGroup = ref('')
const visibleGroups = computed(() => mansionGroups.filter(item => !selectedGroup.value || item.id === selectedGroup.value))
const detail = ref<Mansion>()
const detailContext = ref('')
const loading = ref(false)
const error = ref('')
let timer: ReturnType<typeof setInterval>

async function loadProfiles() {
  loading.value = true
  error.value = ''
  try {
    if (live) { await restoreIdentity(); await refreshBirthProfiles() }
    if (!firstId.value) firstId.value = savedProfiles.value[0]?.id || ''
    if (!secondId.value && secondOptions.value.length === 1) secondId.value = secondOptions.value[0]!.id
  } catch (cause) { error.value = apiMessage(cause) }
  finally { loading.value = false }
}

onMounted(() => {
  timer = setInterval(() => { now.value = new Date() }, 15_000)
  if (props.query.atlas === '1' && daily.value) inspect(daily.value.mansion, '值日星宿 · ' + date.value + ' · ' + zone.value)
})
watch(mode, value => { if (value === 'natal' || value === 'pair') void loadProfiles() }, { immediate: true })
onUnmounted(() => clearInterval(timer))

function chooseDate(value: string) {
  if (supportedCalendarDate(value)) explicitDate.value = value
}

function monthDate(offset: number) {
  const current = parseDate(date.value)
  const month = new Date(current.getFullYear(), current.getMonth() + offset, 1)
  const end = new Date(month.getFullYear(), month.getMonth() + 1, 0)
  month.setDate(Math.min(current.getDate(), end.getDate()))
  return dateKey(month)
}
function inspect(mansion: Mansion, context = '二十八星宿图鉴') {
  detailContext.value = context
  detail.value = mansion
}
function today() {
  now.value = new Date()
  explicitDate.value = ''
}

function chooseMode(value: (typeof modes)[number]['id']) {
  mode.value = value
  if (value === 'pair' && secondId.value === firstId.value) secondId.value = ''
}

function addProfile(slot: 'first' | 'second') {
  void openChartProfileEditor(destination('charts', 'mansion', {
    id: firstId.value, second: secondId.value, mode: mode.value,
  }), slot, id => {
    if (slot === 'first') { firstId.value = id; manual.value = false }
    else secondId.value = id
  })
}

function copy(url: string) { uni.setClipboardData({ data: url }) }
</script>

<template>
  <view class="content-width stack mansion">
    <view class="chips mansion-tabs" aria-label="星宿功能">
      <button v-for="item in modes" :key="item.id" class="chip" :class="{ selected: mode === item.id }"
        role="button" tabindex="0" :aria-pressed="mode === item.id" @tap="chooseMode(item.id)"
        @keydown.enter.prevent="chooseMode(item.id)" @keydown.space.prevent="chooseMode(item.id)">{{ item.label }}</button>
    </view>

    <view v-if="mode === 'day'" class="mansion-layout">
      <view class="panel stack">
        <DateField :model-value="date" label="公历日期" start="1901-01-01" end="2099-12-31" @update:model-value="chooseDate" />
        <SelectField v-model="zone" label="值日时区" :options="choices" />
        <view class="actions">
          <button class="link" :disabled="!supportedCalendarDate(monthDate(-1))" @tap="chooseDate(monthDate(-1))">上个月</button>
          <button class="link" :disabled="!supportedCalendarDate(monthDate(1))" @tap="chooseDate(monthDate(1))">下个月</button>
          <button class="btn" :disabled="date <= '1901-01-01'" @tap="chooseDate(offsetDate(date, -1))">前一日</button>
          <button class="btn" @tap="today">回今天</button>
          <button class="btn" :disabled="date >= '2099-12-31'" @tap="chooseDate(offsetDate(date, 1))">后一日</button>
        </view>
      </view>
      <view v-if="daily" class="panel stack mansion-result" :class="daily.mansion.group">
        <text class="field-label">二十八星宿 · 值日</text>
        <text class="mansion-name">{{ daily.mansion.id }}宿</text>
        <text>{{ daily.mansion.label }} · {{ daily.mansion.groupName }}</text>
        <text class="muted">{{ date }} · {{ daily.weekday }} · 农历{{ daily.lunar }}</text>
        <text class="muted small">日支{{ daily.branch }}与星期查表。当地 00:00 换宿，连续轮值，每 28 日一轮。</text>
        <view class="actions">
          <button class="btn primary mansion-detail" role="button" tabindex="0" @tap="inspect(daily.mansion, '值日星宿 · ' + date + ' · ' + zone)"
            @keydown.enter.prevent="inspect(daily.mansion, '值日星宿 · ' + date + ' · ' + zone)" @keydown.space.prevent="inspect(daily.mansion, '值日星宿 · ' + date + ' · ' + zone)">查{{ daily.mansion.id }}宿图鉴</button>
          <NavLink class="btn" :to="destination('today', 'calendar', { date, timezone: zone })">查看当天日历</NavLink>
        </view>
      </view>
    </view>

    <view v-else-if="mode === 'atlas'" class="stack">
      <view class="chips" aria-label="四象筛选">
        <button class="chip" :class="{ selected: !selectedGroup }" @tap="selectedGroup = ''">全部四象</button>
        <button v-for="group in mansionGroups" :key="group.id" class="chip" :class="{ selected: selectedGroup === group.id }"
          @tap="selectedGroup = group.id">{{ group.name }}</button>
      </view>
      <view class="atlas-grid">
        <view v-for="group in visibleGroups" :key="group.id" class="panel atlas-group stack" :class="group.id">
          <view class="group-cover">
            <image class="group-sheet" :src="groupArt" mode="scaleToFill" aria-hidden="true" />
            <text class="panel-head">{{ group.name }}</text>
          </view>
          <view class="mansion-list">
            <button v-for="item in mansions.filter(row => row.group === group.id)" :key="item.id" class="atlas-entry"
              role="button" tabindex="0" :aria-label="item.id + '宿 · ' + item.label" @tap="inspect(item)"
              @keydown.enter.prevent="inspect(item)" @keydown.space.prevent="inspect(item)">
              <text class="mansion-mark">{{ item.id }}</text><text>{{ item.label }}</text>
            </button>
          </view>
        </view>
      </view>
    </view>

    <view v-else class="mansion-layout">
      <view class="panel stack">
        <view v-if="mode === 'natal'" class="chips">
          <button class="chip" :class="{ selected: !manual }" @tap="manual = false">使用出生档案</button>
          <button class="chip" :class="{ selected: manual }" @tap="manual = true">手输公历生日</button>
        </view>
        <DateField v-if="mode === 'natal' && manual" v-model="birthday" label="出生地当地公历生日" start="1901-01-01" />
        <template v-else>
          <text v-if="loading" class="muted" role="status">正在读取出生档案…</text>
          <view v-if="error" class="notice error"><text>{{ error }}</text> <button class="link" @tap="loadProfiles">重试</button></view>
          <BirthProfilePicker v-if="firstOptions.length" v-model="firstId" :items="firstOptions"
            :label="mode === 'pair' ? '第一份出生档案' : '出生档案'" :show-manage="false" />
          <BirthProfilePicker v-if="mode === 'pair' && secondOptions.length" v-model="secondId" :items="secondOptions"
            label="第二份出生档案" :show-manage="false" />
          <text v-if="mode === 'pair' && !second && savedProfiles.length >= 2" class="muted">请选择另一份出生档案。</text>
          <ProfileRequired v-if="!loading && savedProfiles.length < (mode === 'pair' ? 2 : 1)"
            :pair="mode === 'pair'" :add="() => addProfile(first ? 'second' : 'first')" />
        </template>
        <text class="muted small">取出生地的当地公历日期。农历档案按原闰月标记换算，生时可留空。</text>
      </view>
      <view v-if="mode === 'natal' && natal" class="panel stack mansion-result" :class="natal.mansion.group">
        <text class="field-label">二十八星宿 · 出生本命</text>
        <text class="mansion-name">{{ natal.mansion.id }}宿</text>
        <text>{{ natal.mansion.label }} · {{ natal.mansion.groupName }}</text>
        <text class="muted">{{ manual ? birthday : first?.name + ' · ' + first?.date + ' · ' + birthTimezoneLabel(first?.timezone || '') }}</text>
        <text class="muted small">农历{{ natal.lunar }} · 日支{{ natal.branch }} · {{ natal.weekday }}</text>
        <view class="actions"><button class="btn primary mansion-detail" role="button" tabindex="0" @tap="inspect(natal.mansion, '出生本命星宿 · ' + (manual ? birthday : first?.date))" @keydown.enter.prevent="inspect(natal.mansion, '出生本命星宿 · ' + (manual ? birthday : first?.date))" @keydown.space.prevent="inspect(natal.mansion, '出生本命星宿 · ' + (manual ? birthday : first?.date))">查{{ natal.mansion.id }}宿图鉴</button></view>
      </view>
      <view v-else-if="mode === 'pair' && natal && other && pair" class="panel stack mansion-result">
        <text class="field-label">二十八星宿 · 双人主题</text>
        <text class="panel-head">{{ pair.label }}</text>
        <view class="pair-mansions">
          <button class="atlas-entry mansion-detail" :class="natal.mansion.group" role="button" tabindex="0" @tap="inspect(natal.mansion, '出生本命星宿 · ' + (manual ? birthday : first?.date))" @keydown.enter.prevent="inspect(natal.mansion, '出生本命星宿 · ' + (manual ? birthday : first?.date))" @keydown.space.prevent="inspect(natal.mansion, '出生本命星宿 · ' + (manual ? birthday : first?.date))">
            <text class="mansion-mark">{{ natal.mansion.id }}</text><text>{{ first?.name }} · {{ natal.mansion.label }}</text>
          </button>
          <button class="atlas-entry mansion-detail" :class="other.mansion.group" role="button" tabindex="0" @tap="inspect(other.mansion, '出生本命星宿 · ' + second?.date)" @keydown.enter.prevent="inspect(other.mansion, '出生本命星宿 · ' + second?.date)" @keydown.space.prevent="inspect(other.mansion, '出生本命星宿 · ' + second?.date)">
            <text class="mansion-mark">{{ other.mansion.id }}</text><text>{{ second?.name }} · {{ other.mansion.label }}</text>
          </button>
        </view>
        <text>{{ pair.evidence }}</text>
        <text class="muted small">编辑提问</text>
        <text>{{ pair.prompt }}</text>
      </view>
      <view v-else class="panel muted">选好{{ mode === 'pair' ? '双方档案' : '出生日期' }}后查看星宿。</view>
    </view>

    <view class="mansion-sources muted small">
      <text>{{ mansionRule }}</text>
      <!-- #ifdef H5 -->
      <a class="link" :href="mansionSource" target="_blank" rel="noopener noreferrer">Lunar 值日表</a>
      <a class="link" :href="mansionReference" target="_blank" rel="noopener noreferrer">《协纪辨方书》二十八宿配日</a>
      <!-- #endif -->
      <!-- #ifdef MP-WEIXIN -->
      <button class="link" @tap="copy(mansionSource)">复制 Lunar 值日表来源</button>
      <button class="link" @tap="copy(mansionReference)">复制《协纪辨方书》出处</button>
      <!-- #endif -->
    </view>
    <MansionDetail v-if="detail" :mansion="detail" :artwork="groupArt" :context="detailContext" @close="detail = undefined" />
  </view>
</template>

<style scoped>
.mansion { gap: 16px; --mansion-ink: #ecd6a9; }
.mansion-layout { display: grid; grid-template-columns: minmax(0,.8fr) minmax(0,1.2fr); align-items: start; gap: 14px; }
.atlas-grid { display: grid; grid-template-columns: repeat(2, minmax(0,1fr)); gap: 14px; }
.east { --mansion-ink: #a9dbcb; }
.north { --mansion-ink: #b5cdea; }
.west { --mansion-ink: #f2e1bd; }
.south { --mansion-ink: #f5b09b; }
.mansion-name { color: var(--mansion-ink); font: 48px/1.15 var(--font-title, serif); }
.group-cover { position: relative; overflow: hidden; display: flex; aspect-ratio: 2; min-height: 138px; align-items: flex-end; padding: 15px; color: var(--mansion-ink);
  border-radius: 11px; border: 1px solid #c49a6340; background: radial-gradient(ellipse at 65% 26%, #573753, #201528 76%); }
.group-sheet { position: absolute; width: 200%; height: 200%; top: 0; left: 0; pointer-events: none; }
.north .group-sheet, .south .group-sheet { left: -100%; }
.west .group-sheet, .south .group-sheet { top: -100%; }
.group-cover .panel-head { z-index: 1; }
.group-cover .panel-head { text-shadow: 0 1px 8px #170d20, 0 1px 4px #170d20; }
.mansion-list { display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 7px; }
.atlas-entry { display: flex; gap: 7px; align-items: center; color: inherit; font-size: 14px; text-align: left;
  line-height: 1.4; width: 100%; min-width: 0; min-height: 48px; margin: 0; padding: 6px;
  background: #ffffff06; border: 1px solid #ffffff20; border-radius: 8px; }
.atlas-entry::after { border: 0; }
.atlas-entry text { pointer-events: none; }
.mansion-mark { width: 32px; height: 32px; display: inline-grid; place-items: center; flex: 0 0 auto;
  border: 1px solid currentColor; border-radius: 50%; color: var(--mansion-ink); font: 17px/1 var(--font-title, serif); }
.pair-mansions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.mansion-sources { display: flex; gap: 8px 16px; flex-wrap: wrap; align-items: center; }
@media (max-width: 900px) { .mansion-list { grid-template-columns: repeat(3, minmax(0,1fr)); } }
@media (max-width: 650px) { .mansion-layout, .atlas-grid { grid-template-columns: 1fr; } }
</style>
