<script setup lang="ts">
import { timeZoneLabel } from '../../shared/beijingTime'
import ResultQuestion from '../../features/ai/ResultQuestion.vue'
import InterpretationPanel from '../../features/divination/InterpretationPanel.vue'
import { chartGuide } from '../../features/charts/chartInterpretation'
import { computed, nextTick, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import AppSwitch from '../../components/AppSwitch.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import ProfileRequired from '../../features/account/ProfileRequired.vue'
import ChartBirthFields from '../../features/charts/ChartBirthFields.vue'
import { chartBirth, chartBirthInput, chartSite, siteFromPayload, type ChartBirth, type PlaceSource } from '../../features/charts/chartBirth'
import { natalDestination } from '../../features/charts/natal'
import { openChartProfileEditor, syncProfileLocation } from '../../features/account/profileFlow'
import { defaultProfile, refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { degreeText } from '../../features/charts/astro'
import { houseLabels, pairTopics, type PairAspect, type PairOverlay, type PairPlanet, type PairSettings, type PairSlot } from '../../features/charts/synastry'
import { prepareAttempt, readingAttempts, submitAttempt } from '../../features/divination/readingAttempts'
import { fetchReading, updateReading, type Reading } from '../../features/divination/records'
import { accountStore, apiMessage, identity, live, restoreIdentity } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'
import AstroWheel from './AstroWheel.vue'
import AstroTermNotes from './AstroTermNotes.vue'
import { aspectReading, planetSubjects } from './astroKnowledge'

type Perspective = 'both' | PairSlot
type Filter = 'all' | 'common' | 'difference'
type MemberInput = Partial<ReturnType<typeof chartBirthInput>> & {
  profile_id: string; natal_snapshot_id?: string; place?: string; longitude?: number; latitude?: number; place_source?: PlaceSource
}
type PairInput = {
  first: MemberInput; second: MemberInput; topic: string; zodiac: string; house_system: string; orb: number; extras: boolean; node_type?: 'true' | 'mean'
}
const props = defineProps<{ query: Query; settings: PairSettings }>()
const archive = props.query.snapshot
const selection = reactive({ A: props.query.id || '', B: props.query.second || '' })
const snapshots = reactive<Record<PairSlot, string>>({ A: props.query.natalA || '', B: props.query.natalB || '' })
const sourceCharts = reactive<Partial<Record<PairSlot, Reading>>>({})
const node = ref<'true' | 'mean'>(props.query.node === 'mean' ? 'mean' : 'true')
const drafts = reactive<Record<PairSlot, ChartBirth>>({ A: chartBirth(), B: chartBirth() })
const locks = accountStore<Record<string, { perspective: Perspective; filter: Filter }>>('synastry-display', {})
const perspective = ref<Perspective>('both')
const filter = ref<Filter>('all')
const mobileWheel = ref(false)
const labelMode = ref<'glyph' | 'name'>('glyph')
const tuning = ref(false)
const topic = ref(pairTopics.some(item => item.value === props.query.topic) ? props.query.topic! : 'relationship')
const zodiac = ref(props.query.zodiac === 'sidereal' || (!props.query.zodiac && props.settings.zodiac === '恒星黄道') ? 'sidereal' : 'tropical')
const house = ref(props.query.house && houseLabels[props.query.house] ? props.query.house
  : ({ 普拉西德: 'placidus', 等宫制: 'equal', 整宫制: 'whole_sign' }[props.settings.house] || 'placidus'))
const orb = ref(props.query.orb || props.settings.orb)
const extras = ref(props.query.extras !== undefined ? props.query.extras === '1' : props.settings.extras)
const reading = shallowRef<Reading>()
const result = computed(() => reading.value?.synastry)
const detail = shallowRef<{ name: string; rows: { label: string; value: string }[]; terms: string[] }>()
const loading = ref(true)
const pending = ref(false)
const saving = ref(false)
const error = ref('')
const calculatedInput = ref('')
const slots: PairSlot[] = ['A', 'B']
const views = [{ id: 'both', label: '双方共同项' }, { id: 'A', label: 'A 视角' }, { id: 'B', label: 'B 视角' }] as const
const filters = [{ id: 'all', label: '全部相位' }, { id: 'common', label: '共性' }, { id: 'difference', label: '差异' }] as const
const zodiacOptions = [{ value: 'tropical', label: '回归黄道' }, { value: 'sidereal', label: '恒星黄道 · 拉希里岁差' }]
const houseOptions = Object.entries(houseLabels).map(([value, label]) => ({ value, label }))
const options = (slot: PairSlot) => savedProfiles.value.filter(item => item.id !== selection[other(slot)])
const other = (slot: PairSlot): PairSlot => slot === 'A' ? 'B' : 'A'
const profile = (slot: PairSlot) => options(slot).find(item => item.id === selection[slot])
const member = (slot: PairSlot) => result.value!.members[slot === 'A' ? 0 : 1]
const planet = (slot: PairSlot, id: string) => member(slot).chart.planets.find(item => item.id === id)!
const aspectGroup = (angle: number) => [0, 60, 120].includes(angle) ? 'common' : 'difference'
const leadAspect = computed(() => result.value?.aspects[0])
const conversation = computed(() => {
  const aspect = leadAspect.value
  if (!aspect) return result.value?.topic.prompt
  const first = planetSubjects[aspect.first]
  const second = planetSubjects[aspect.second]
  const subjects = first === second ? first : first + '、' + second
  const question = aspectGroup(aspect.angle) === 'difference' ? '你希望对方先听你说，还是一起定一个做法？' : '最近哪件小事配合得顺利？下次想怎样分工？'
  return '找一件最近和' + subjects + '有关的小事，问对方「' + question + '」'
})
const highlights = computed(() => ({
  common: result.value?.aspects.find(item => aspectGroup(item.angle) === 'common'),
  difference: result.value?.aspects.find(item => aspectGroup(item.angle) === 'difference'),
}))
const shownAspects = computed(() => result.value?.aspects.filter(item => filter.value === 'all' || aspectGroup(item.angle) === filter.value) || [])
const receiver = computed(() => result.value && perspective.value !== 'both' ? member(perspective.value) : undefined)
const wheelMember = computed(() => {
  if (receiver.value) return receiver.value
  const pair = result.value?.members
  return pair?.[0].chart.mode === 'date' ? pair[1] : pair?.[0]
})
const doubleWheel = computed(() => !receiver.value && result.value?.members.every(item => item.chart.mode === 'timed'))
const shownOverlays = computed(() => result.value?.overlays.filter(item => item.to === perspective.value) || [])
const form = computed(() => JSON.stringify([
  ...slots.map(slot => [selection[slot], snapshots[slot], drafts[slot]]), topic.value, zodiac.value, house.value, orb.value, extras.value, node.value,
]))
const changed = computed(() => !archive && reading.value && form.value !== calculatedInput.value)
const hasOwnedProfiles = computed(() => live && Boolean(identity.value && !identity.value.is_guest))
const newPair = computed(() => {
  const snapshot = result.value
  if (!snapshot) return destination('charts', 'match-astro')
  return destination('charts', 'match-astro', {
    id: snapshot.members[0].id, second: snapshot.members[1].id, topic: snapshot.topic.id,
    zodiac: snapshot.settings.zodiac, house: snapshot.settings.house_system, orb: String(snapshot.settings.orb),
    extras: snapshot.settings.extras ? '1' : '0',
  })
})
const compositeTarget = computed(() => {
  const data = result.value!
  return destination('charts', 'advanced', {
    method: 'composite', id: data.members[0].id, second: data.members[1].id, zodiac: data.settings.zodiac,
    house: data.settings.house_system, orb: String(data.settings.orb), extras: data.settings.extras ? '1' : '0', node: data.settings.node_type,
    basis: reading.value?.id, from: 'advanced-pair',
  })
})
function pairTarget() {
  return destination('charts', props.query.view === 'match' ? 'match' : 'match-astro', {
    ...props.query, id: selection.A || undefined, second: selection.B || undefined,
    natalA: snapshots.A || undefined, natalB: snapshots.B || undefined,
    topic: topic.value, zodiac: zodiac.value, house: house.value, orb: orb.value, extras: extras.value ? '1' : '0', node: node.value,
  })
}

function select(slot: PairSlot, id: string) {
  selection[slot] = id
  snapshots[slot] = ''
  sourceCharts[slot] = undefined
  drafts[slot] = chartBirth(profile(slot))
  syncProfileLocation(pairTarget())
}

function edit(slot: PairSlot, field?: 'clock' | 'place') {
  void openChartProfileEditor(pairTarget(), slot === 'A' ? 'first' : 'second', id => select(slot, id),
    field ? selection[slot] : undefined, undefined, { field })
}

async function loadSnapshot(slot: PairSlot) {
  const id = snapshots[slot]
  if (!id) return
  const record = await fetchReading(id)
  if (snapshots[slot] === id && record?.natal && record.snapshot?.configuration.profile_id === selection[slot]) sourceCharts[slot] = record
}
function sourceBirth(slot: PairSlot) {
  const chart = sourceCharts[slot]?.natal
  return chart ? [chart.local_time?.replace('T', ' ') || chart.local_date, chart.place].filter(Boolean).join(' · ')
    : '此快照无法使用，可改用当前档案。'
}

function swap() {
  if (pending.value || !profile('A') || !profile('B')) return
  const { A, B } = selection
  const first = drafts.A
  selection.A = B
  selection.B = A
  drafts.A = drafts.B
  drafts.B = first
  const snapshotA = snapshots.A
  snapshots.A = snapshots.B
  snapshots.B = snapshotA
  const sourceA = sourceCharts.A
  sourceCharts.A = sourceCharts.B
  sourceCharts.B = sourceA
  syncProfileLocation(pairTarget())
}

function memberInput(slot: PairSlot): MemberInput | undefined {
  const item = profile(slot)
  if (!item) return
  if (snapshots[slot]) return { profile_id: item.id, natal_snapshot_id: snapshots[slot] }
  const draft = drafts[slot]
  const site = chartSite(draft.site)
  if (!site && (draft.site.longitude.trim() || draft.site.latitude.trim() || draft.site.reference)) {
    error.value = '请同时填写 ' + slot + ' 的有效经纬度，或清空坐标，仅比较星体。'
    return
  }
  return { profile_id: item.id, ...chartBirthInput(item, draft), ...site, place: draft.site.place.trim() }
}

function show(record: Reading) {
  if (!record.synastry) { error.value = '找不到这份比较盘快照。'; return }
  const saved = locks.state.value[record.id]
  perspective.value = saved?.perspective || 'both'
  filter.value = saved?.filter || 'all'
  calculatedInput.value = form.value
  reading.value = record
  detail.value = undefined
}

function restoreForm(input: PairInput) {
  for (const [slot, item] of [['A', input.first], ['B', input.second]] as const) {
    selection[slot] = item.profile_id
    snapshots[slot] = item.natal_snapshot_id || ''
    const current = chartBirth(profile(slot))
    const birth = item.birth
    drafts[slot] = {
      clock: birth ? birth.birth_time || '' : current.clock, fold: birth ? (birth.fold == null ? '' : String(birth.fold)) : current.fold,
      site: siteFromPayload(current.site, { ...item, timezone: birth?.timezone }),
    }
  }
  topic.value = input.topic
  zodiac.value = input.zodiac
  house.value = input.house_system
  orb.value = String(input.orb)
  extras.value = input.extras
  node.value = input.node_type || 'true'
}

async function initialize() {
  loading.value = true
  error.value = ''
  try {
    if (!live) return
    await restoreIdentity()
    if (archive) {
      const saved = await fetchReading(archive)
      if (saved) show(saved)
      else error.value = '请使用创建这份比较盘的账号打开历史。'
      return
    }
    await refreshBirthProfiles()
    if (!props.query.id) selection.A = defaultProfile.value?.id || savedProfiles.value[0]?.id || ''
    if (!props.query.second && options('B').length === 1) selection.B = options('B')[0]!.id
    if (selection.A && selection.A === selection.B) selection.B = ''
    slots.forEach(slot => { drafts[slot] = chartBirth(profile(slot)) })
    const attempt = props.query.resume === '1' ? readingAttempts.state.value['match-astro'] : undefined
    const owner = identity.value?.id
    if (attempt && owner) {
      restoreForm(attempt.payload as PairInput)
      show(await submitAttempt('match-astro', attempt, owner))
    }
    await Promise.all(slots.map(loadSnapshot))
  } catch (cause) { error.value = apiMessage(cause) }
  finally { loading.value = false }
}

async function compare() {
  const owner = identity.value?.id
  if (!owner || pending.value || !profile('A') || !profile('B')) return
  error.value = ''
  const first = memberInput('A')
  const second = memberInput('B')
  if (!first || !second) return
  const limit = Number(orb.value)
  if (!Number.isFinite(limit) || limit < 1 || limit > 10) {
    error.value = '相位容许度需要在 1° 至 10° 之间。'
    return
  }
  const payload: PairInput = { first, second, zodiac: zodiac.value, house_system: house.value, orb: limit, extras: extras.value, topic: topic.value, node_type: node.value }
  pending.value = true
  const requested = form.value
  try {
    const previous = readingAttempts.state.value['match-astro']
    const attempt = previous && !previous.readingId && JSON.stringify(previous.payload) === JSON.stringify(payload)
      ? previous : prepareAttempt('match-astro', payload)
    const record = await submitAttempt('match-astro', attempt, owner)
    if (identity.value?.id === owner) {
      show(record)
      calculatedInput.value = requested
      await nextTick()
      // #ifdef H5
      document.getElementById('synastry-result')?.scrollIntoView({ block: 'start' })
      // #endif
      // #ifndef H5
      uni.pageScrollTo({ selector: '#synastry-result', duration: 0 })
      // #endif
    }
  } catch (cause) { error.value = apiMessage(cause) }
  finally { pending.value = false }
}

async function save() {
  const current = reading.value
  if (!current || current.saved || saving.value) return
  saving.value = true
  try {
    await updateReading(current.id, { saved: true })
    if (reading.value?.id === current.id) reading.value = { ...current, saved: true }
  } catch (cause) { error.value = apiMessage(cause) }
  finally { saving.value = false }
}

function rangeLabel([from, to]: readonly number[], circular = false) {
  const print = circular ? degreeText : (value: number) => value.toFixed(2) + '°'
  return from === to ? print(from!) : print(from!) + ' 至 ' + print(to!) + (circular && from! > to! ? '（跨 0°）' : '')
}

function planetLabel(item: PairPlanet) {
  if (item.longitude !== null) return degreeText(item.longitude)
  return item.range ? rangeLabel([item.range.from, item.range.to], true) : '暂无黄经'
}

function inspectWheel(id: string, outer: boolean) {
  const item = outer ? result.value?.members[1] : wheelMember.value
  const body = item?.chart.planets.find(candidate => candidate.id === id)
  if (!item || !body) return
  detail.value = { name: item.slot + ' · ' + body.name, terms: [body.id], rows: [
    { label: item.natal_snapshot_id ? '本命快照' : '本次比较', value: item.name + ' · ' + planetLabel(body) },
    ...(body.house ? [{ label: '本命宫位', value: '第 ' + body.house + ' 宫' }] : []),
  ] }
}

function aspectLabel(item: PairAspect) {
  return `A 的${planet('A', item.first).name}与 B 的${planet('B', item.second).name}${item.name}`
}

function aspectDetail(item: PairAspect) {
  detail.value = {
    name: planet('A', item.first).name + ' · ' + item.name + ' · ' + planet('B', item.second).name,
    terms: [item.first, item.second, 'aspect:' + item.angle],
    rows: [
      { label: 'A · ' + member('A').name, value: planet('A', item.first).name + ' ' + planetLabel(planet('A', item.first)) },
      { label: 'B · ' + member('B').name, value: planet('B', item.second).name + ' ' + planetLabel(planet('B', item.second)) },
      { label: '实测最短角距', value: rangeLabel(item.separation) },
      { label: '标准角度与最大偏差', value: item.angle + '° · ' + item.max_deviation.toFixed(2) + '°' },
      { label: '容许度', value: '±' + result.value!.settings.orb + '°' },
      { label: '相处观察', value: aspectReading(item.angle) },
    ],
  }
}

function overlayDetail(item: PairOverlay) {
  detail.value = {
    name: item.from + ' → ' + item.to + ' · 第 ' + item.house + ' 宫',
    terms: [item.planet, 'house:' + item.house, result.value!.settings.house_system],
    rows: [
      { label: item.from + ' · ' + member(item.from).name, value: planet(item.from, item.planet).name + ' ' + rangeLabel(item.longitude, true) },
      { label: item.to + ' · ' + member(item.to).name, value: '第 ' + item.house + ' 宫起止 ' + rangeLabel(item.cusps, true) },
      { label: '接收方宫位制', value: houseLabels[result.value!.settings.house_system] || result.value!.settings.house_system },
    ],
  }
}

watch([perspective, filter], () => {
  const id = reading.value?.id
  if (id) locks.write({ ...locks.state.value, [id]: { perspective: perspective.value, filter: filter.value } })
})
watch(() => identity.value?.id, (current, previous) => {
  if (previous && previous !== current) { reading.value = undefined; detail.value = undefined; void initialize() }
})
onMounted(initialize)
const guide = computed(() => {
  const r=result.value
  if (!r) return
  const selected = r.overlays.findIndex(v=>v.to===perspective.value)
  const i=perspective.value==='B'?1:0
  const who=r.members[i], other=r.members[i?0:1]
  return chartGuide('synastry',r,{id:reading.value?.id,scope:who.name+' 看 '+other.name,
    action:'围绕「'+r.topic.label+'」，请'+who.name+'先说一件希望对方了解的事，再听'+other.name+'核对。', indices:{overlay:perspective.value==='both'?0:selected}})
})
</script>

<template>
  <view class="synastry stack">
    <text v-if="loading" class="notice" role="status">正在读取比较盘…</text>
    <template v-else>
      <view v-if="error" class="notice error" role="alert">
        <text>{{ error }}</text><button v-if="archive" class="link" @tap="initialize">重试</button>
      </view>
      <view v-if="!archive" class="panel stack pair-form">
        <text class="panel-head">{{ query.view === 'match' ? '实盘 · 选择双方出生档案' : '选择双方出生档案' }}</text>
        <text v-if="!live" class="muted">连接计算服务后即可比较两张星盘。</text>
        <template v-else-if="hasOwnedProfiles && savedProfiles.length">
          <text class="muted small">用你账号下的两份档案比较星体与落宫。需要另一位用户同意时，可发起八字合盘邀请。</text>
          <view class="pair-members">
            <view v-for="slot in slots" :key="slot" class="member-card stack" :class="'slot-' + slot">
              <BirthProfilePicker :model-value="selection[slot]" :items="options(slot)" :clearable="false"
                :label="'成员 ' + slot" allow-add :show-manage="false" @add="edit(slot)" :disabled="pending" compact @update:model-value="select(slot, $event)" />
              <view v-if="profile(slot) && snapshots[slot]" class="stack">
                <text class="gold small">本命快照 · {{ sourceBirth(slot) }}</text>
                <button class="link use-current" :disabled="pending" @tap="select(slot, selection[slot])">改用当前档案</button>
              </view>
              <text v-else-if="profile(slot)" class="muted small">{{ profile(slot)?.date }} · {{ profile(slot)?.time || '出生时间不详' }}</text>
              <text v-else class="notice small">{{ selection[slot] ? '原档案已不可用，请重新选择。' : '请选择或添加与另一方不同的档案。' }}</text>
              <ChartBirthFields v-if="tuning && profile(slot) && !snapshots[slot]" :key="selection[slot]" v-model="drafts[slot]"
                :profile="profile(slot)" :disabled="pending" />
              <view v-if="profile(slot) && !snapshots[slot]" class="actions">
                <button v-if="!drafts[slot].clock" class="link" @tap="edit(slot, 'clock')">补{{ slot }} 的出生时刻</button>
                <button v-else-if="!chartSite(drafts[slot].site)" class="link" @tap="edit(slot, 'place')">补{{ slot }} 的出生地</button>
              </view>
            </view>
          </view>
          <SelectField v-model="topic" label="关系议题" :options="pairTopics" />
          <view v-if="tuning" class="pair-settings">
            <SelectField v-model="zodiac" label="黄道制" :options="zodiacOptions" />
            <SelectField v-model="house" label="宫位制" :options="houseOptions" />
            <label><text class="field-label">相位容许度（°）</text><input v-model="orb" class="field pair-orb" type="digit"
              :disabled="pending" aria-label="相位容许度" /></label>
            <view class="extras-switch"><AppSwitch label="加入小行星与交点" :checked="extras" @change="extras = $event" /><text class="muted small">加入小行星与交点</text></view>
          </view>
          <AstroTermNotes v-if="tuning" :terms="[zodiac, house, 'aspect:90']" />
          <view class="actions">
            <button class="btn primary pair-generate" role="button" tabindex="0" :disabled="pending || !profile('A') || !profile('B')"
              @tap="compare" @keydown.enter.prevent="compare" @keydown.space.prevent="compare">
              {{ pending ? '正在比较…' : '生成比较盘' }}
            </button>
            <button class="btn pair-swap" role="button" tabindex="0" :disabled="pending || !profile('A') || !profile('B')"
              @tap="swap" @keydown.enter.prevent="swap" @keydown.space.prevent="swap">互换 A / B</button>
            <button class="link" :aria-expanded="tuning" @tap="tuning = !tuning">{{ tuning ? '收起出生资料与参数' : '出生资料与参数' }}</button>
          </view>
          <text class="muted small">互换 A / B 后重新生成。角距对应同一对星体，落宫随接收方的宫头解读。</text>
        </template>
        <ProfileRequired v-else pair :add="() => edit(savedProfiles.length ? 'B' : 'A')" />
        <text v-if="changed" class="notice small">当前显示上一次生成的快照。生成比较盘后应用上方选择。</text>
      </view>

      <view v-if="result && reading" class="stack">
        <view id="synastry-result" class="panel stack pair-intro">
          <view class="pair-header">
            <text class="panel-head">{{ result.topic.label }}</text>
            <text v-if="archive" class="badge">历史快照</text>
            <button class="btn primary pair-save" role="button" tabindex="0" :disabled="saving || reading.saved"
              @tap="save" @keydown.enter.prevent="save" @keydown.space.prevent="save">
              {{ reading.saved ? '已保存' : '保存比较盘' }}
            </button>
          </view>
          <text class="pair-identity"><text class="person-a">A · {{ result.members[0].name }}</text><text class="muted"> × </text><text class="person-b">B · {{ result.members[1].name }}</text></text>
          <text>{{ conversation }}</text>
          <button v-if="leadAspect" class="link highlight-link" @tap="aspectDetail(leadAspect)">{{ aspectLabel(leadAspect) }} · 查看依据</button>
          <text v-if="result.members[0].missing_houses || result.members[1].missing_houses" class="muted small">
            <text v-for="item in result.members.filter(item => item.missing_houses)" :key="item.slot">{{ item.slot }} · {{ item.name }} {{ item.missing_houses }} </text>
          </text>
          <view class="pair-members pair-highlights">
            <view class="member-card stack">
              <text class="gold">相处中的共同点</text>
              <button v-if="highlights.common" class="link highlight-link" role="button" tabindex="0"
                @tap="aspectDetail(highlights.common)" @keydown.enter.prevent="aspectDetail(highlights.common)">{{ aspectLabel(highlights.common) }} · 查看依据</button>
              <text v-else class="muted small">当前容许度内没有确认的合相、六合或拱相。</text>
            </view>
            <view class="member-card stack">
              <text class="gold">需要沟通的差异</text>
              <button v-if="highlights.difference" class="link highlight-link" role="button" tabindex="0"
                @tap="aspectDetail(highlights.difference)" @keydown.enter.prevent="aspectDetail(highlights.difference)">{{ aspectLabel(highlights.difference) }} · 查看依据</button>
              <text v-else class="muted small">当前容许度内没有确认的刑相或对冲。</text>
            </view>
          </view>
          <text class="muted small">当前视角 · {{ receiver ? receiver.slot + ' · ' + receiver.name : '双方共同项' }}</text>
          <view class="chips" aria-label="关系视角">
            <button v-for="view in views" :key="view.id" class="chip pair-view" :class="{ selected: perspective === view.id }"
              role="button" tabindex="0" :aria-pressed="perspective === view.id"
              @tap="perspective = view.id" @keydown.enter.prevent="perspective = view.id" @keydown.space.prevent="perspective = view.id">{{ view.label }}</button>
          </view>
        </view>
        <view class="pair-results">
          <view class="panel stack pair-evidence">
            <template v-if="perspective === 'both'">
              <text class="panel-head">重点相位</text>
              <view class="chips" aria-label="相位筛选">
                <button v-for="item in filters" :key="item.id" class="chip pair-filter" :class="{ selected: filter === item.id }"
                  role="button" tabindex="0" :aria-pressed="filter === item.id"
                  @tap="filter = item.id" @keydown.enter.prevent="filter = item.id" @keydown.space.prevent="filter = item.id">{{ item.label }}</button>
              </view>
              <text v-if="filter !== 'all'" class="muted small">{{ filter === 'common' ? '共性 · 合相、六合与拱相' : '差异 · 刑相与对冲' }}</text>
              <text v-if="result.uncertain_pairs" class="notice small">
                {{ result.uncertain_pairs }} 对星体的角距区间跨过容许度边界，需补充出生时间以确认。
              </text>
              <button v-for="item in shownAspects" :key="item.id" class="pair-fact pair-aspect" role="button" tabindex="0"
                @tap="aspectDetail(item)" @keydown.enter.prevent="aspectDetail(item)" @keydown.space.prevent="aspectDetail(item)">
                <text class="person-a">A · {{ planet('A', item.first).name }}</text>
                <text>{{ item.name }} · {{ item.angle }}°</text>
                <text class="person-b">B · {{ planet('B', item.second).name }}</text>
                <text class="muted small">{{ aspectGroup(item.angle) === 'common' ? '共性' : '差异' }} · 角距 {{ rangeLabel(item.separation) }} · 查看依据 ›</text>
              </button>
              <text v-if="!shownAspects.length" class="muted">当前筛选和容许度下没有可确认的相位。</text>
            </template>
            <template v-else-if="receiver">
              <text class="panel-head">{{ receiver.slot }} · {{ receiver.name }} 接收的落宫</text>
              <text class="muted small">{{ other(receiver.slot) }} 的星体 → {{ receiver.slot }} 的宫位</text>
              <text v-if="receiver.missing_houses" class="notice small">{{ receiver.missing_houses }}</text>
              <template v-else>
                <text v-if="member(other(receiver.slot)).chart.mode === 'date'" class="muted small">仅列出星体在全天范围内始终落入同一宫的项目。</text>
                <button v-for="item in shownOverlays" :key="item.planet" class="pair-fact pair-overlay" role="button" tabindex="0"
                  @tap="overlayDetail(item)" @keydown.enter.prevent="overlayDetail(item)" @keydown.space.prevent="overlayDetail(item)">
                  <text :class="'person-' + item.from.toLowerCase()">{{ item.from }} · {{ planet(item.from, item.planet).name }}</text>
                  <text>→</text><text :class="'person-' + item.to.toLowerCase()">{{ item.to }} · 第 {{ item.house }} 宫</text>
                  <text class="muted small">查看接收方宫头 ›</text>
                </button>
                <text v-if="!shownOverlays.length" class="muted">当前资料下没有可确认的落宫。</text>
              </template>
            </template>
          </view>
          <view class="panel stack pair-wheel">
            <button class="btn wheel-toggle" role="button" tabindex="0" :aria-expanded="mobileWheel"
              @tap="mobileWheel = !mobileWheel" @keydown.enter.prevent="mobileWheel = !mobileWheel" @keydown.space.prevent="mobileWheel = !mobileWheel">{{ mobileWheel ? '收起双方盘面' : '展开双方盘面' }}</button>
            <view class="stack wheel-content" :class="{ 'wheel-expanded': mobileWheel }">
              <text class="panel-head">{{ receiver ? receiver.slot + ' · ' + receiver.name + ' 的盘面' : '双方盘面' }}</text>
              <AstroWheel v-if="wheelMember && wheelMember.chart.planets.some(body => body.longitude != null)" :planets="wheelMember.chart.planets"
                :cusps="wheelMember.chart.cusps" :ascendant="wheelMember.chart.ascendant" :midheaven="wheelMember.chart.midheaven"
                :transit="doubleWheel ? result.members[1].chart.planets : undefined" :label-mode="labelMode" outer-label="外环 B"
                @planet="inspectWheel" />
              <button v-if="wheelMember?.chart.mode === 'timed'" class="link" @tap="labelMode = labelMode === 'glyph' ? 'name' : 'glyph'">{{ labelMode === 'glyph' ? '显示星名' : '显示符号' }}</button>
              <text v-if="doubleWheel" class="small"><text class="person-a">内环 A</text><text class="muted"> · </text><text class="person-b">外环 B</text></text>
              <text v-else-if="wheelMember?.chart.mode === 'timed'" class="muted small">当前显示 {{ wheelMember.slot }} · {{ wheelMember.name }} 的盘面</text>
              <text v-else class="muted small">按出生日期读取下方星体区间。</text>
              <view class="pair-members">
                <view v-for="item in receiver ? [receiver] : result.members" :key="item.slot" class="member-card stack" :class="'slot-' + item.slot">
                  <text :class="'person-' + item.slot.toLowerCase()">{{ item.slot }} · {{ item.name }}</text>
                  <text class="muted small">{{ item.birth.year }}-{{ item.birth.month }}-{{ item.birth.day }}{{ item.birth.calendar === 'lunar' ? '（农历）' : '' }} · {{ item.birth.birth_time || '时间不详' }} · {{ timeZoneLabel(item.chart.timezone) }}</text>
                  <text v-if="item.missing_houses" class="muted small">{{ item.missing_houses }}</text>
                  <NavLink v-if="item.natal_snapshot_id" class="link" :to="natalDestination({ kind: 'snapshot', id: item.natal_snapshot_id })">打开{{ item.slot }} 的本命快照</NavLink>
                  <view v-for="body in item.chart.planets" :key="body.id" class="pair-planet small">
                    <text>{{ body.name }}</text><text class="muted">{{ planetLabel(body) }}</text>
                  </view>
                </view>
              </view>
            </view>
          </view>
        </view>
        <view class="panel stack">
          <text class="muted small">{{ result.settings.zodiac === 'sidereal' ? '恒星黄道 · 拉希里岁差' : '回归黄道' }} · {{ houseLabels[result.settings.house_system] }} · 容许度 ±{{ result.settings.orb }}°</text>
          <AstroTermNotes :terms="[result.settings.zodiac, result.settings.house_system]" />
          <text class="muted small">逐一比较两人出生盘中的星体位置，再看彼此形成的角度。</text>
          <InterpretationPanel :document="guide" label="结合这两个人的关系深入看" button-only />
          <view class="actions">
            <NavLink class="btn" :to="destination('account', 'result', { id: reading.id })">体验记录</NavLink>
            <ResultQuestion v-if="reading" :reading-id="reading.id" role-id="astrologer" scope="本次保存的比较盘" />
            <NavLink class="btn" :to="compositeTarget">查看关系组合盘</NavLink>
            <NavLink v-if="!archive" class="link" :to="destination('charts', 'bazi', { chapter: 'relations', members: [selection.A, selection.B].filter(Boolean).join('~') })">查看八字关系</NavLink>
            <NavLink class="btn" :to="destination('account', 'share-preview', { id: reading.id })">分享预览</NavLink>
            <NavLink v-if="archive" class="btn" :to="newPair">用当前档案新建</NavLink>
            <NavLink v-if="!archive" class="link" :to="destination('charts', 'history')">合盘历史</NavLink>
          </view>
        </view>
      </view>
      <view v-else-if="!archive" class="panel pair-empty">
        <view class="empty-rings" aria-hidden="true"><view></view><view></view><text class="person-a">A</text><text class="person-b">B</text></view>
        <text class="muted">选定两份档案后，在这里查看双方星体角距与可确认的落宫。</text>
        <NavLink class="link" :to="destination('charts', 'history')">合盘历史</NavLink>
      </view>
    </template>

    <view v-if="!archive && !loading" class="actions pair-secondary">
      <NavLink class="link" :to="destination('social', 'invite')">发起八字合盘邀请</NavLink>
      <NavLink class="link" :to="destination('social', 'pair-invites')">查看邀请状态</NavLink>
    </view>

    <DetailDialog v-if="detail" :title="detail.name" category="比较盘依据" return-label="返回比较盘" @close="detail = undefined">
      <view class="stack"><view v-for="row in detail.rows" :key="row.label" class="stack">
        <text class="muted small">{{ row.label }}</text><text>{{ row.value }}</text>
      </view><AstroTermNotes :terms="detail.terms" /></view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.synastry { gap: 16px; --pair-a: #f0c790; --pair-b: #d8bbff; }
.pair-header { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.pair-members, .pair-coordinates, .pair-settings, .pair-results { display: grid; gap: 12px; }
.pair-members, .pair-coordinates { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.pair-settings { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.pair-results { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); align-items: start; }
.pair-evidence { grid-column: 2; grid-row: 1; }
.pair-wheel { grid-column: 1; grid-row: 1; }
.member-card { min-width: 0; padding: 12px; border: 1px solid #ffffff1d; border-radius: 10px; overflow-wrap: anywhere; }
.member-card.slot-A { border-top-color: #c69c69; }
.member-card.slot-B { border-top-color: #9370c1; }
.person-a { color: var(--pair-a); }
.person-b { color: var(--pair-b); }
.pair-identity { font-size: 19px; overflow-wrap: anywhere; }
.pair-intro { scroll-margin-top: 90px; }
.highlight-link { width: fit-content; margin: 0; text-align: left; white-space: normal; line-height: 1.55; }
.extras-switch { display: flex; gap: 8px; align-items: center; }
.pair-fact { display: grid; grid-template-columns: 1fr auto 1fr; gap: 4px 10px; align-items: center; width: 100%;
  padding: 11px; margin: 0; border: 1px solid #ffffff19; border-radius: 9px; background: #ffffff05; color: inherit;
  font-size: 14px; line-height: 1.5; text-align: left; }
.pair-fact::after { border: 0; }
.pair-fact text { pointer-events: none; }
.pair-fact text:nth-child(3) { text-align: right; }
.pair-fact text:last-child { grid-column: 1 / -1; }
.pair-planet { display: grid; gap: 2px; padding-top: 6px; border-top: 1px solid #ffffff15; }
.pair-empty { display: grid; gap: 14px; place-items: center; text-align: center; }
.empty-rings { position: relative; width: 126px; height: 87px; }
.empty-rings view { position: absolute; top: 1px; width: 84px; height: 84px; border: 1px solid #c69c69; border-radius: 50%; }
.empty-rings view:nth-child(2) { right: 0; border-color: #9370c1; }
.empty-rings text { position: absolute; left: 25px; top: 32px; }
.empty-rings text:last-child { left: auto; right: 25px; }
.wheel-toggle { display: none; }
@media (max-width: 767px) {
  .pair-results, .pair-form > .pair-members { grid-template-columns: minmax(0, 1fr); }
  .pair-settings { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .pair-wheel { grid-area: 1 / 1; }
  .pair-evidence { grid-area: 2 / 1; }
  .wheel-content:not(.wheel-expanded) { display: none; }
  .wheel-toggle { display: inline-flex; justify-self: start; }
}
</style>
