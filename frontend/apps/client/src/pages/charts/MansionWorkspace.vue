<script setup lang="ts">
import ResultQuestion from '../../features/ai/ResultQuestion.vue'
import { usePageReading } from '../../features/ai/pageReading'
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import DateField from '../../components/DateField.vue'
import CopyButton from '../../components/CopyButton.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import MansionDetail from '../../features/charts/MansionDetail.vue'
import NavLink from '../../components/NavLink.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import ProfileRequired from '../../features/account/ProfileRequired.vue'
import { BEIJING_TIME_ZONE, birthTimezoneLabel } from '../../features/account/birth'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import { defaultProfile, refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { dateInZone, validZone } from '../../features/calendar/astronomy'
import { supportedCalendarDate } from '../../features/calendar/calendar'
import { mansionForDate, mansionGroupNotes, mansionGroups, mansionMethodBasis, mansionMethodLabel, mansionRelation, mansions, sukuyoRelationSource, type Mansion, type MansionDay, type MansionMethod } from '../../features/charts/mansions'
import { apiMessage, identity, live, restoreIdentity } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'
import { dateKey, offsetDate, parseDate } from '../../shared/storage'

const props = defineProps<{ query: Query; currentScroll: () => number }>()
let groupArt = '/static/h5/mansions/mansion-four.webp'
// #ifdef MP-WEIXIN
groupArt = '/pages/charts/static/mansion-four.jpg'
// #endif
const modes = [
  { id: 'natal', label: '本命星宿' }, { id: 'day', label: '值日星宿' }, { id: 'pair', label: '星宿关系' },
] as const
type Mode = (typeof modes)[number]['id'] | 'atlas'
const mode = ref<Mode>(props.query.mode === 'atlas' ? 'atlas' : modes.find(item => item.id === props.query.mode)?.id || 'day')
const positions: Partial<Record<Mode, number>> = {}
const method = ref<MansionMethod>(props.query.mansionMethod === 'daily28' ? 'daily28' : 'sukuyo27')
const reverse = ref(props.query.direction === 'reverse')
const initialZone = props.query.timezone || props.query.tz
const zone = ref(validZone(initialZone) ? initialZone : BEIJING_TIME_ZONE)
const routeDate = supportedCalendarDate(props.query.date) ? props.query.date : ''
const explicitDate = ref(mode.value === 'natal' && !props.query.from ? '' : routeDate)
const birthday = ref(props.query.birthDate || (mode.value === 'natal' && !props.query.from ? routeDate : ''))
const manual = ref(Boolean(birthday.value && !props.query.id))
const now = ref(new Date())
const date = computed(() => explicitDate.value || dateInZone(zone.value, now.value))
const daily = computed(() => mansionForDate(date.value))
const firstId = ref(props.query.id || '')
const secondId = ref(props.query.second || '')
const first = computed(() => savedProfiles.value.find(item => item.id === firstId.value))
const secondOptions = computed(() => savedProfiles.value.filter(item => item.id !== firstId.value))
const second = computed(() => secondOptions.value.find(item => item.id === secondId.value))
const natal = computed(() => mansionForDate(mode.value === 'natal' && manual.value ? birthday.value : first.value?.date || '', method.value))
const other = computed(() => mansionForDate(second.value?.date || '', method.value))
const fromPerson = computed(() => reverse.value ? second.value : first.value)
const toPerson = computed(() => reverse.value ? first.value : second.value)
const fromDay = computed(() => reverse.value ? other.value : natal.value)
const toDay = computed(() => reverse.value ? natal.value : other.value)
const pair = computed(() => fromDay.value && toDay.value ? mansionRelation(fromDay.value, toDay.value) : undefined)
const { contextKey, prepare } = usePageReading('mansion', () => {
  if (mode.value === 'pair' && pair.value && fromDay.value && toDay.value) {
    return { summary: pair.value.prompt, facts: [
      { label: '观察方向', value: fromDay.value.mansion.id + '宿 → ' + toDay.value.mansion.id + '宿' },
      { label: '传统关系', value: pair.value.label }, { label: '取宿方法', value: mansionMethodLabel(method.value) },
    ] }
  }
  const result = mode.value === 'day' ? daily.value : mode.value === 'natal' ? natal.value : undefined
  if (!result) return
  const note = mansionGroupNotes[result.mansion.group]
  return { summary: note.observation, facts: [
    { label: mode.value === 'day' ? '所选日期的值日星宿' : '所选生日对应的本命星宿', value: result.mansion.label },
    { label: '取宿方法', value: mansionMethodLabel(result.method) }, { label: '传统观察主题', value: note.meaning },
  ] }
})
const direction = computed(() => fromPerson.value?.name + ' → ' + toPerson.value?.name)
const atlasReturn = ref<Exclude<Mode, 'atlas'>>('day')
const selectedGroup = ref('')
const atlasGroups = ['east', 'south', 'west', 'north'].map(id => mansionGroups.find(item => item.id === id)!)
const visibleGroups = computed(() => atlasGroups.filter(item => !selectedGroup.value || item.id === selectedGroup.value))
const selectedMansion = ref('')
const detail = ref<Mansion>()
const detailContext = ref('')
const detailFacts = ref<MansionDay>()
const detailZone = ref('')
const pairEvidence = ref(false)
const loading = ref(false)
const error = ref('')
let timer: ReturnType<typeof setInterval>
let loadRevision = 0

async function loadProfiles() {
  const revision = ++loadRevision
  loading.value = true
  error.value = ''
  try {
    if (live) { await restoreIdentity(false, true); await refreshBirthProfiles() }
    if (revision !== loadRevision) return
    if (!firstId.value) firstId.value = defaultProfile.value?.id || ''
    if (secondId.value === firstId.value) secondId.value = ''
  } catch (cause) { if (revision === loadRevision) error.value = apiMessage(cause) }
  finally { if (revision === loadRevision) loading.value = false }
}

onMounted(() => {
  timer = setInterval(() => { now.value = new Date() }, 15_000)
  if (mode.value === 'day' && props.query.atlas === '1' && daily.value) inspectDay(daily.value, '值日星宿', zone.value)
})
watch(mode, value => { if (value === 'natal' || value === 'pair') void loadProfiles() }, { immediate: true })
watch(() => identity.value?.id, (current, previous) => {
  if (!previous || current === previous) return
  detail.value = undefined
  pairEvidence.value = false
  firstId.value = props.query.id || ''
  secondId.value = props.query.second || ''
  if (mode.value === 'natal' || mode.value === 'pair') void loadProfiles()
})
onUnmounted(() => { loadRevision++; clearInterval(timer) })

function chooseDate(value: string) {
  if (supportedCalendarDate(value)) explicitDate.value = value
}

function monthDate(offset: number) {
  const current = parseDate(date.value)
  const month = new Date(Date.UTC(current.getUTCFullYear(), current.getUTCMonth() + offset, 1))
  const end = new Date(Date.UTC(month.getUTCFullYear(), month.getUTCMonth() + 1, 0))
  month.setUTCDate(Math.min(current.getUTCDate(), end.getUTCDate()))
  return month.toISOString().slice(0, 10)
}
function inspect(mansion: Mansion, context = '二十八星宿图鉴', facts?: MansionDay, timezone = '') {
  detailContext.value = context
  detailFacts.value = facts
  detailZone.value = timezone
  if (mode.value === 'atlas') selectedMansion.value = mansion.id
  detail.value = mansion
}
function inspectDay(result: MansionDay, context: string, timezone = '') {
  inspect(result.mansion, context, result, timezone)
}
function today() {
  now.value = new Date()
  explicitDate.value = ''
}

async function chooseMode(value: Mode) {
  if (value === mode.value) return
  positions[mode.value] = props.currentScroll()
  if (value === 'atlas' && mode.value !== 'atlas') atlasReturn.value = mode.value
  mode.value = value
  await nextTick()
  uni.pageScrollTo({ scrollTop: positions[value] || 0, duration: 0 })
}

function swapPeople() {
  const previous = firstId.value
  firstId.value = secondId.value
  secondId.value = previous
}


function selectFirst(id: string) {
  firstId.value = id
  if (secondId.value === id) secondId.value = ''
}

function addProfile(slot: 'first' | 'second') {
  void openChartProfileEditor(destination('charts', 'mansion', {
    ...props.query, id: firstId.value, second: secondId.value, mode: mode.value,
    date: explicitDate.value || undefined, timezone: zone.value, birthDate: manual.value ? birthday.value : undefined,
    mansionMethod: method.value, direction: reverse.value ? 'reverse' : 'forward',
  }), slot, id => {
    if (slot === 'first') { selectFirst(id); manual.value = false }
    else secondId.value = id
  })
}

</script>

<template>
  <view class="content-width stack mansion">
    <view class="chips mansion-tabs" aria-label="星宿功能">
      <button v-for="item in modes" :key="item.id" class="chip" :class="{ selected: mode === item.id }"
        role="button" tabindex="0" :aria-pressed="mode === item.id" @tap="chooseMode(item.id)"
        @keydown.enter.prevent="chooseMode(item.id)" @keydown.space.prevent="chooseMode(item.id)">{{ item.label }}</button>
    </view>

    <view v-if="mode === 'day'" class="mansion-layout">
      <view v-if="daily" class="panel reading-panel stack mansion-result" :class="daily.mansion.group">
        <text class="field-label">值日 · {{ daily.date }} · {{ zone }}</text>
        <text class="mansion-name content-title">{{ daily.mansion.id }}宿</text>
        <text class="gold">{{ daily.mansion.label }} · {{ daily.mansion.groupName }}</text>
        <text>{{ mansionMethodLabel(daily.method) }} · {{ mansionGroupNotes[daily.mansion.group].direction }}方</text>
        <text>{{ mansionGroupNotes[daily.mansion.group].meaning }}</text>
        <text class="mansion-observation">{{ mansionGroupNotes[daily.mansion.group].observation }}</text>
        <view class="actions">
          <ResultQuestion role-id="astrologer" scope="值日星宿" :context-key="contextKey" :prepare="prepare"
            :key="'day:' + daily.date" :summary="mansionGroupNotes[daily.mansion.group].observation" />
          <button class="btn mansion-detail" role="button" tabindex="0" @tap="inspectDay(daily, '值日星宿', zone)"
            @keydown.enter.prevent="inspectDay(daily, '值日星宿', zone)">查看值日依据</button>
          <NavLink class="link" :to="destination('today', query.calendarView || 'calendar', { date, timezone: zone })">查看当天日历</NavLink>
        </view>
      </view>
      <view class="panel stack mansion-inputs">
        <view class="mansion-dates">
          <DateField :model-value="date" label="公历日期" start="1901-01-01" end="2099-12-31" @update:model-value="chooseDate" />
        </view>
        <view class="actions">
          <button class="btn" :disabled="date <= '1901-01-01'" @tap="chooseDate(offsetDate(date, -1))">前一日</button>
          <button class="btn" @tap="today">回今天</button>
          <button class="btn" :disabled="date >= '2099-12-31'" @tap="chooseDate(offsetDate(date, 1))">后一日</button>
        </view>
        <view class="actions">
          <button class="link" :disabled="!supportedCalendarDate(monthDate(-1))" @tap="chooseDate(monthDate(-1))">上个月</button>
          <button class="link" :disabled="!supportedCalendarDate(monthDate(1))" @tap="chooseDate(monthDate(1))">下个月</button>
        </view>
      </view>
    </view>

    <view v-else-if="mode === 'atlas'" class="stack">
      <button class="link" @tap="chooseMode(atlasReturn)">返回原星宿页签</button>
      <view class="chips" aria-label="四象筛选">
        <button class="chip" :class="{ selected: !selectedGroup }" :aria-pressed="!selectedGroup" role="button" tabindex="0"
          @tap="selectedGroup = ''" @keydown.enter.prevent="selectedGroup = ''">全部四象</button>
        <button v-for="group in atlasGroups" :key="group.id" class="chip" :class="{ selected: selectedGroup === group.id }"
          :aria-pressed="selectedGroup === group.id" role="button" tabindex="0"
          @tap="selectedGroup = group.id" @keydown.enter.prevent="selectedGroup = group.id">{{ group.name }}</button>
      </view>
      <view class="atlas-grid">
        <view v-for="group in visibleGroups" :key="group.id" class="panel atlas-group stack" :class="group.id">
          <view class="group-cover">
            <image class="group-sheet" :src="groupArt" mode="scaleToFill" aria-hidden="true" />
            <text class="panel-head">{{ group.name }}</text>
          </view>
          <text class="muted small">方位{{ mansionGroupNotes[group.id].direction }} · 出处《协纪辨方书》二十八宿配日</text>
          <view class="mansion-list">
            <button v-for="item in mansions.filter(row => row.group === group.id)" :key="item.id" class="atlas-entry"
              :class="{ 'entry-current': selectedMansion === item.id }" :aria-pressed="selectedMansion === item.id"
              role="button" tabindex="0" :aria-label="item.id + '宿 · ' + item.label" @tap="inspect(item)"
              @keydown.enter.prevent="inspect(item)" @keydown.space.prevent="inspect(item)">
              <text class="mansion-mark">{{ item.id }}</text><text>{{ item.label }}</text>
            </button>
          </view>
        </view>
      </view>
    </view>

    <view v-else class="mansion-layout" :class="{ 'pair-layout': mode === 'pair' }">
      <view v-if="mode === 'natal' && natal" class="panel reading-panel stack mansion-result" :class="natal.mansion.group">
        <text class="field-label">本命 · {{ manual ? '临时查询' : first?.name }} · {{ natal.date }}</text>
        <text class="mansion-name content-title">{{ natal.mansion.id }}宿</text>
        <text class="gold">{{ natal.mansion.label }} · {{ natal.mansion.groupName }}</text>
        <text>{{ mansionMethodLabel(natal.method) }} · {{ mansionGroupNotes[natal.mansion.group].direction }}方 · 宿序第 {{ natal.order }}</text>
        <text>{{ mansionGroupNotes[natal.mansion.group].meaning }}</text>
        <view class="actions">
          <ResultQuestion role-id="astrologer" scope="本命星宿" :context-key="contextKey" :prepare="prepare"
            :key="'natal:' + natal.date" :summary="mansionGroupNotes[natal.mansion.group].observation" />
          <button class="btn mansion-detail" role="button" tabindex="0" @tap="inspectDay(natal, '本命星宿', manual ? '' : first?.timezone)"
            @keydown.enter.prevent="inspectDay(natal, '本命星宿', manual ? '' : first?.timezone)">查看生日映射</button>
        </view>
      </view>
      <view v-else-if="mode === 'pair' && natal && other && pair && first && second" class="panel reading-panel stack mansion-result mansion-pair">
        <text class="field-label">双人星宿 · {{ first.name }} 与 {{ second.name }}</text>
        <text class="pair-direction gold">{{ direction }} · {{ pair.direction }}</text>
        <text class="panel-head pair-label">{{ pair.label }}</text>
        <text>{{ mansionMethodLabel(method) }} · 顺数 {{ pair.distance }} 步</text>
        <text class="mansion-observation">{{ pair.prompt }}</text>
        <view class="pair-mansions">
          <button class="atlas-entry mansion-detail" :class="natal.mansion.group" role="button" tabindex="0"
            @tap="inspectDay(natal, first.name + ' · 本命星宿', first.timezone)"
            @keydown.enter.prevent="inspectDay(natal, first.name + ' · 本命星宿', first.timezone)">
            <text class="mansion-mark">{{ natal.mansion.id }}</text><text>{{ first.name }} · {{ natal.mansion.label }}</text>
          </button>
          <button class="atlas-entry mansion-detail" :class="other.mansion.group" role="button" tabindex="0"
            @tap="inspectDay(other, second.name + ' · 本命星宿', second.timezone)"
            @keydown.enter.prevent="inspectDay(other, second.name + ' · 本命星宿', second.timezone)">
            <text class="mansion-mark">{{ other.mansion.id }}</text><text>{{ second.name }} · {{ other.mansion.label }}</text>
          </button>
        </view>
        <view class="actions">
          <ResultQuestion role-id="astrologer" scope="双人星宿" :context-key="contextKey" :prepare="prepare" :summary="pair.prompt" />
          <button class="btn" @tap="reverse = !reverse">反看方向</button>
          <button class="btn" @tap="swapPeople">交换甲乙</button>
          <button class="btn" aria-haspopup="dialog" @tap="pairEvidence = true">查看关系词条</button>
        </view>
      </view>

      <view class="panel stack mansion-inputs">
        <view class="chips" aria-label="取宿规则">
          <button class="chip" :aria-pressed="method === 'sukuyo27'" :class="{ selected: method === 'sukuyo27' }" @tap="method = 'sukuyo27'">二十七宿生日法</button>
          <button class="chip" :aria-pressed="method === 'daily28'" :class="{ selected: method === 'daily28' }" @tap="method = 'daily28'">二十八宿值日</button>
        </view>
        <view v-if="mode === 'natal'" class="chips">
          <button class="chip" :class="{ selected: !manual }" :aria-pressed="!manual" @tap="manual = false">使用出生档案</button>
          <button class="chip" :class="{ selected: manual }" :aria-pressed="manual" @tap="manual = true">手输公历生日</button>
        </view>
        <DateField v-if="mode === 'natal' && manual" v-model="birthday" label="出生地当地公历生日" start="1901-01-01" />
        <template v-else>
          <text v-if="loading" class="muted" role="status">正在读取出生档案…</text>
          <view v-if="error" class="notice error"><text>{{ error }}</text> <button class="link" @tap="loadProfiles">重试</button></view>
          <BirthProfilePicker v-if="savedProfiles.length" :model-value="firstId" :items="savedProfiles"
            :label="mode === 'pair' ? '第一份出生档案' : '出生档案'" :show-manage="false" @update:model-value="selectFirst" />
          <BirthProfilePicker v-if="mode === 'pair' && first && secondOptions.length" v-model="secondId" :items="secondOptions"
            label="第二份出生档案" :show-manage="false" />
          <text v-if="savedProfiles.length && !first && !loading" class="muted">请选择当前账号的出生档案。</text>
          <text v-else-if="mode === 'pair' && !second && savedProfiles.length >= 2" class="muted">请选择另一份出生档案。</text>
          <button v-if="mode === 'pair' && first && savedProfiles.length >= 2" class="link" @tap="addProfile('second')">新增第二份出生档案</button>
          <ProfileRequired v-if="!loading && !error && savedProfiles.length < (mode === 'pair' ? 2 : 1)"
            :pair="mode === 'pair'" :add="() => addProfile(first ? 'second' : 'first')" />
        </template>
        <text class="muted small">取出生地的当地公历生日。农历档案按原闰月标记换算，生时可留空。</text>
      </view>
    </view>

    <view v-if="(mode === 'day' && daily) || (mode === 'natal' && natal) || (mode === 'pair' && pair)" class="panel stack mansion-end">
      <template v-if="mode === 'day' && daily">
        <text class="panel-head">值日换宿依据</text>
        <text>农历{{ daily.lunar }} · 日支{{ daily.branch }} · {{ daily.weekday }}</text>
        <text>{{ mansionMethodBasis(daily.method) }}时区用于确定当地日期。已选日期按该日查表。</text>
        <button class="btn" @tap="chooseMode('atlas')">浏览二十八宿图鉴</button>
      </template>
      <template v-else-if="mode === 'natal' && natal">
        <text class="panel-head">生日取宿依据</text>
        <text>{{ natal.date }} · {{ manual ? '出生当地日期' : birthTimezoneLabel(first?.timezone || '') }} · 农历{{ natal.lunar }}</text>
        <text v-if="natal.fullMoon">本月望宿为{{ natal.fullMoon }}宿，农历{{ natal.lunarDay }}日得{{ natal.mansion.id }}宿。</text>
        <text>{{ mansionMethodBasis(natal.method) }}出生时刻可留空。</text>
        <button class="btn" @tap="chooseMode('pair')">查看更多星宿关系</button>
      </template>
      <template v-else-if="mode === 'pair' && pair && fromDay && toDay">
        <text class="panel-head">关系由来</text>
        <text>{{ direction }} · {{ pair.evidence }}</text>
        <text>{{ mansionMethodBasis(method) }}</text>
      </template>
    </view>

    <MansionDetail v-if="detail" :mansion="detail" :artwork="groupArt" :context="detailContext" :facts="detailFacts" :timezone="detailZone"
      @close="detail = undefined" />
    <DetailDialog v-if="pairEvidence && fromDay && toDay && pair && fromPerson && toPerson" :title="pair.label" category="星宿关系"
      return-label="返回原方向" start-expanded @close="pairEvidence = false">
      <view class="stack mansion-relation-detail">
        <view class="actions relation-symbols" aria-hidden="true">
          <text class="mansion-mark">{{ fromDay.mansion.id }}</text><text>→</text><text class="mansion-mark">{{ toDay.mansion.id }}</text>
        </view>
        <text class="gold">{{ direction }} · {{ pair.direction }}</text>
        <text>{{ pair.prompt }}</text>
        <text class="panel-head">由来</text>
        <text>{{ pair.evidence }} 宿序由 {{ fromDay.order }} 到 {{ toDay.order }}。</text>
        <text>{{ fromPerson.name }} · {{ fromDay.date }} · {{ birthTimezoneLabel(fromPerson.timezone) }} · 农历{{ fromDay.lunar }}</text>
        <text>{{ toPerson.name }} · {{ toDay.date }} · {{ birthTimezoneLabel(toPerson.timezone) }} · 农历{{ toDay.lunar }}</text>
        <text class="gold small">{{ mansionMethodLabel(method) }}</text>
        <text class="muted small">{{ mansionMethodBasis(method) }}相处问题为编辑提问。</text>
        <template v-if="method === 'sukuyo27'">
          <!-- #ifdef H5 -->
          <a class="link" :href="sukuyoRelationSource" target="_blank" rel="noopener noreferrer">查《宿曜经》三九秘宿品</a>
          <!-- #endif -->
          <!-- #ifdef MP-WEIXIN -->
          <CopyButton :value="sukuyoRelationSource" label="复制《宿曜经》三九秘宿品出处" />
          <!-- #endif -->
        </template>
        <text v-else class="small muted">按二十八宿四象和配日七曜比较，见值日星宿出处。</text>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.mansion { gap: 16px; --mansion-ink: #ecd6a9; }
.mansion-layout { display: grid; grid-template-columns: minmax(0,1.2fr) minmax(0,.8fr); align-items: start; gap: 14px; }
.mansion-result { background: #251931f2; gap: 7px; }
.mansion-end { max-width: 780px; width: 100%; box-sizing: border-box; }
.mansion-inputs:only-child { grid-column: 1 / -1; }
.mansion-dates { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 8px; }
.mansion-observation { line-height: 1.5; }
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
.mansion-list { display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 7px; }
.atlas-entry { display: flex; gap: 7px; align-items: center; color: inherit; font-size: 14px; text-align: left;
  line-height: 1.4; width: 100%; min-width: 0; min-height: 48px; margin: 0; padding: 6px;
  background: #ffffff06; border: 1px solid #ffffff20; border-radius: 8px; }
.atlas-entry::after { border: 0; }
.atlas-entry.entry-current { border-color: var(--mansion-ink); background: #ffffff12; }
.atlas-entry text { pointer-events: none; }
.mansion-mark { width: 32px; height: 32px; display: inline-grid; place-items: center; flex: 0 0 auto;
  border: 1px solid currentColor; border-radius: 50%; color: var(--mansion-ink); font: 17px/1 var(--font-title, serif); }
.pair-mansions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
@media (max-width: 900px) { .mansion-list { grid-template-columns: repeat(3, minmax(0,1fr)); } }
@media (max-width: 767px) { .mansion-layout { grid-template-columns:minmax(0,1fr); } }
@media (max-width: 650px) {
  .mansion-layout, .atlas-grid { grid-template-columns: 1fr; }
  .pair-layout .mansion-inputs { order: -1; }
  .mansion-tabs { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 6px; }
  .mansion-tabs .chip { min-height: var(--control-height); margin: 0; padding-inline: 3px; white-space: nowrap; }
}
</style>
