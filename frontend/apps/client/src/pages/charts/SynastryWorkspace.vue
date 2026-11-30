<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import AppSwitch from '../../components/AppSwitch.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import ProfileRequired from '../../features/account/ProfileRequired.vue'
import { birthInput } from '../../features/account/birth'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import { refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { birthCities, degreeText } from '../../features/charts/astro'
import { advancedDestination } from '../../features/charts/advancedAstro'
import { houseLabels, pairTopics, type PairAspect, type PairMember, type PairOverlay, type PairPlanet, type PairSettings, type PairSlot } from '../../features/charts/synastry'
import { prepareAttempt, readingAttempts, submitAttempt } from '../../features/divination/readingAttempts'
import { fetchReading, updateReading, type Reading } from '../../features/divination/records'
import { accountStore, apiMessage, identity, live, restoreIdentity } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'
import ChartWheel from './ChartWheel.vue'

type Perspective = 'both' | PairSlot
type Filter = 'all' | 'common' | 'difference'
type Location = { place: string; longitude: string; latitude: string }
type MemberInput = { profile_id: string; place: string; longitude?: number; latitude?: number }
type PairInput = {
  first: MemberInput; second: MemberInput; topic: string; zodiac: string; house_system: string; orb: number; extras: boolean
}
const props = defineProps<{ query: Query; settings: PairSettings }>()
const archive = props.query.snapshot
const selection = reactive({ A: props.query.id || '', B: props.query.second || '' })
const location = reactive<Record<PairSlot, Location>>({
  A: { place: '', longitude: '', latitude: '' }, B: { place: '', longitude: '', latitude: '' },
})
const locks = accountStore<Record<string, { perspective: Perspective; filter: Filter }>>('synastry-display', {})
const perspective = ref<Perspective>('both')
const filter = ref<Filter>('all')
const mobileWheel = ref(false)
const topic = ref(pairTopics.some(item => item.value === props.query.topic) ? props.query.topic! : 'relationship')
const zodiac = ref(props.query.zodiac === 'sidereal' || (!props.query.zodiac && props.settings.zodiac === '恒星黄道') ? 'sidereal' : 'tropical')
const house = ref(props.query.house && houseLabels[props.query.house] ? props.query.house
  : ({ 普拉西德: 'placidus', 等宫制: 'equal', 整宫制: 'whole_sign' }[props.settings.house] || 'placidus'))
const orb = ref(props.query.orb || props.settings.orb)
const extras = ref(props.query.extras !== undefined ? props.query.extras === '1' : props.settings.extras)
const reading = shallowRef<Reading>()
const result = computed(() => reading.value?.synastry)
const detail = shallowRef<{ name: string; rows: { label: string; value: string }[] }>()
const loading = ref(true)
const pending = ref(false)
const saving = ref(false)
const error = ref('')
const calculatedInput = ref('')
const slots: PairSlot[] = ['A', 'B']
const views = [{ id: 'both', label: '双方共同项' }, { id: 'A', label: 'A 视角' }, { id: 'B', label: 'B 视角' }] as const
const filters = [{ id: 'all', label: '全部相位' }, { id: 'common', label: '共性' }, { id: 'difference', label: '差异' }] as const
const zodiacOptions = [{ value: 'tropical', label: '回归黄道' }, { value: 'sidereal', label: '恒星黄道 · Lahiri' }]
const houseOptions = Object.entries(houseLabels).map(([value, label]) => ({ value, label }))
const options = (slot: PairSlot) => savedProfiles.value.filter(item => item.id !== selection[other(slot)])
const other = (slot: PairSlot): PairSlot => slot === 'A' ? 'B' : 'A'
const profile = (slot: PairSlot) => options(slot).find(item => item.id === selection[slot])
const member = (slot: PairSlot) => result.value!.members[slot === 'A' ? 0 : 1]
const planet = (slot: PairSlot, id: string) => member(slot).chart.planets.find(item => item.id === id)!
const points = (item: PairMember) => item.chart.planets.flatMap(body => body.longitude == null ? []
  : [{ planet: body.name, degree: body.longitude }])
const aspectGroup = (angle: number) => [0, 60, 120].includes(angle) ? 'common' : 'difference'
const shownAspects = computed(() => result.value?.aspects.filter(item => filter.value === 'all' || aspectGroup(item.angle) === filter.value) || [])
const receiver = computed(() => result.value && perspective.value !== 'both' ? member(perspective.value) : undefined)
const shownOverlays = computed(() => result.value?.overlays.filter(item => item.to === perspective.value) || [])
const form = computed(() => JSON.stringify([
  ...slots.map(slot => [selection[slot], location[slot]]), topic.value, zodiac.value, house.value, orb.value, extras.value,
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

function select(slot: PairSlot, id: string) {
  selection[slot] = id
  const item = profile(slot)
  const place = item?.city || ''
  const zone = item && birthInput(item.date, item.time, item.timezone).timezone
  const coordinates = zone && ['Asia/Shanghai', 'Asia/Hong_Kong', 'Asia/Taipei', 'Asia/Macau'].includes(zone)
    ? birthCities[place.trim().replace(/市$/, '')] : undefined
  location[slot] = {
    place, longitude: coordinates ? (item?.longitude ?? coordinates[0]).toString() : '',
    latitude: coordinates?.[1].toString() || '',
  }
}

function edit(slot: PairSlot) {
  void openChartProfileEditor(destination('charts', 'match-astro', {
    id: selection.A, second: selection.B, topic: topic.value,
  }), slot === 'A' ? 'first' : 'second', id => select(slot, id))
}

function swap() {
  if (pending.value || !profile('A') || !profile('B')) return
  const { A, B } = selection
  const first = location.A
  selection.A = B
  selection.B = A
  location.A = location.B
  location.B = first
}

function memberInput(slot: PairSlot): MemberInput | undefined {
  const item = profile(slot)
  if (!item) return
  const { longitude, latitude, place } = location[slot]
  if (!item.time) return { profile_id: item.id, place: place.trim() }
  const east = longitude.trim() ? Number(longitude) : undefined
  const north = latitude.trim() ? Number(latitude) : undefined
  if ((east === undefined) !== (north === undefined)
    || (east !== undefined && (!Number.isFinite(east) || Math.abs(east) > 180))
    || (north !== undefined && (!Number.isFinite(north) || Math.abs(north) >= 90))) {
    error.value = slot + ' 的经纬度请成对填写。经度在 ±180° 内，纬度在 ±90° 之间。'
    return
  }
  return { profile_id: item.id, longitude: east, latitude: north, place: place.trim() }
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
    location[slot] = { place: item.place, longitude: item.longitude?.toString() || '', latitude: item.latitude?.toString() || '' }
  }
  topic.value = input.topic
  zodiac.value = input.zodiac
  house.value = input.house_system
  orb.value = String(input.orb)
  extras.value = input.extras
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
    if (!props.query.id) selection.A = savedProfiles.value[0]?.id || ''
    if (!props.query.second && options('B').length === 1) selection.B = options('B')[0]!.id
    if (selection.A && selection.A === selection.B) selection.B = ''
    slots.forEach(slot => select(slot, selection[slot]))
    const attempt = props.query.resume === '1' ? readingAttempts.state.value['match-astro'] : undefined
    const owner = identity.value?.id
    if (attempt && owner) {
      restoreForm(attempt.payload as PairInput)
      show(await submitAttempt('match-astro', attempt, owner))
    }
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
  const payload: PairInput = { first, second, zodiac: zodiac.value, house_system: house.value, orb: limit, extras: extras.value, topic: topic.value }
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

function aspectDetail(item: PairAspect) {
  detail.value = {
    name: planet('A', item.first).name + ' · ' + item.name + ' · ' + planet('B', item.second).name,
    rows: [
      { label: 'A · ' + member('A').name, value: planet('A', item.first).name + ' ' + planetLabel(planet('A', item.first)) },
      { label: 'B · ' + member('B').name, value: planet('B', item.second).name + ' ' + planetLabel(planet('B', item.second)) },
      { label: '实测最短角距', value: rangeLabel(item.separation) },
      { label: '标准角度与最大偏差', value: item.angle + '° · ' + item.max_deviation.toFixed(2) + '°' },
      { label: '容许度', value: '±' + result.value!.settings.orb + '°' },
    ],
  }
}

function overlayDetail(item: PairOverlay) {
  detail.value = {
    name: item.from + ' → ' + item.to + ' · 第 ' + item.house + ' 宫',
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
</script>

<template>
  <view class="synastry stack">
    <text v-if="loading" class="notice" role="status">正在读取比较盘…</text>
    <template v-else>
      <view v-if="error" class="notice error" role="alert">
        <text>{{ error }}</text><button v-if="archive" class="link" @tap="initialize">重试</button>
      </view>
      <view v-if="!archive" class="panel stack pair-form">
        <view class="pair-header">
          <text class="panel-head">选择出生档案</text>
          <NavLink class="link" :to="destination('charts', 'history')">合盘历史</NavLink>
        </view>
        <text v-if="!live" class="muted">连接计算服务后即可比较两张星盘。</text>
        <template v-else-if="hasOwnedProfiles && savedProfiles.length >= 2">
          <view class="pair-members">
            <view v-for="slot in slots" :key="slot" class="member-card stack" :class="'slot-' + slot">
              <BirthProfilePicker :model-value="selection[slot]" :items="options(slot)" :clearable="!profile(slot)"
                :label="slot + ' · 出生档案'" :show-manage="false" :disabled="pending" @update:model-value="select(slot, $event)" />
              <text v-if="profile(slot)" class="muted small">{{ profile(slot)?.date }} · {{ profile(slot)?.time || '出生时间不详' }}</text>
              <text v-else-if="selection[slot]" class="notice small">原档案已不可用，请重新选择。</text>
              <view v-if="profile(slot)?.time" class="pair-coordinates">
                <label><text class="field-label">{{ slot }} 出生地经度</text><input v-model="location[slot].longitude" :disabled="pending"
                  class="field" placeholder="可留空" :aria-label="slot + ' 出生地经度'" /></label>
                <label><text class="field-label">{{ slot }} 出生地纬度</text><input v-model="location[slot].latitude" :disabled="pending"
                  class="field" placeholder="可留空" :aria-label="slot + ' 出生地纬度'" /></label>
              </view>
            </view>
          </view>
          <view class="pair-settings">
            <SelectField v-model="topic" label="关系议题" :options="pairTopics" />
            <SelectField v-model="zodiac" label="黄道制" :options="zodiacOptions" />
            <SelectField v-model="house" label="宫位制" :options="houseOptions" />
            <label><text class="field-label">相位容许度（°）</text><input v-model="orb" class="field pair-orb" type="digit"
              :disabled="pending" aria-label="相位容许度" /></label>
          </view>
          <view class="actions">
            <button class="btn primary pair-generate" role="button" tabindex="0" :disabled="pending || !profile('A') || !profile('B')"
              @tap="compare" @keydown.enter.prevent="compare" @keydown.space.prevent="compare">
              {{ pending ? '正在比较…' : '生成比较盘' }}
            </button>
            <button class="btn pair-swap" role="button" tabindex="0" :disabled="pending || !profile('A') || !profile('B')"
              @tap="swap" @keydown.enter.prevent="swap" @keydown.space.prevent="swap">互换 A / B</button>
            <button class="link" :disabled="pending" @tap="edit('B')">添加出生档案</button>
            <view class="extras-switch"><AppSwitch label="加入小行星与交点" :checked="extras" @change="extras = $event" /><text class="muted small">加入小行星与交点</text></view>
          </view>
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
          <text class="muted small">{{ result.settings.zodiac === 'sidereal' ? '恒星黄道 · Lahiri' : '回归黄道' }} · {{ houseLabels[result.settings.house_system] }} · 容许度 ±{{ result.settings.orb }}°</text>
          <text>{{ result.topic.prompt }}</text>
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
              <text class="panel-head">双方盘面</text>
              <ChartWheel :data="points(result.members[0])" :second="points(result.members[1])"
                :cusps="receiver?.chart.cusps || []" label="双方双环盘面" title="A × B" />
              <text class="small"><text class="person-a">外环 A</text><text class="muted"> · </text><text class="person-b">内环 B</text>
                <text v-if="receiver?.chart.cusps.length" class="muted"> · {{ receiver.slot }} 的宫头</text>
              </text>
              <view class="pair-members">
                <view v-for="item in result.members" :key="item.slot" class="member-card stack" :class="'slot-' + item.slot">
                  <text :class="'person-' + item.slot.toLowerCase()">{{ item.slot }} · {{ item.name }}</text>
                  <text class="muted small">{{ item.birth.year }}-{{ item.birth.month }}-{{ item.birth.day }}{{ item.birth.calendar === 'lunar' ? '（农历）' : '' }} · {{ item.birth.birth_time || '时间不详' }} · {{ item.chart.timezone }}</text>
                  <text v-if="item.missing_houses" class="muted small">{{ item.missing_houses }}</text>
                  <view v-for="body in item.chart.planets" :key="body.id" class="pair-planet small">
                    <text>{{ body.name }}</text><text class="muted">{{ planetLabel(body) }}</text>
                  </view>
                </view>
              </view>
            </view>
          </view>
        </view>
        <view class="panel stack">
          <text class="muted small">比较盘 {{ result.version }} · 本命盘 {{ result.natal_version }}</text>
          <view class="actions">
            <NavLink class="btn" :to="destination('account', 'result', { id: reading.id })">体验记录</NavLink>
            <NavLink class="btn" :to="destination('ai', 'new', { role: 'astrologer', source: reading.id })">用这份比较盘追问</NavLink>
            <NavLink v-if="!archive" class="btn" :to="advancedDestination('composite', result.members[0].id, result.members[1].id)">查看组合盘</NavLink>
            <NavLink class="btn" :to="destination('account', 'share-preview', { id: reading.id })">分享预览</NavLink>
            <NavLink v-if="archive" class="btn" :to="newPair">用当前档案新建</NavLink>
            <NavLink class="link" :to="destination('charts', 'history')">合盘历史</NavLink>
          </view>
        </view>
      </view>
      <view v-else-if="!archive" class="panel pair-empty">
        <view class="empty-rings" aria-hidden="true"><view></view><view></view><text class="person-a">A</text><text class="person-b">B</text></view>
        <text class="muted">选定两份档案后，在这里查看双方星体角距与可确认的落宫。</text>
      </view>
    </template>

    <DetailDialog v-if="detail" :title="detail.name" category="比较盘依据" return-label="返回比较盘" @close="detail = undefined">
      <view class="stack"><view v-for="row in detail.rows" :key="row.label" class="stack">
        <text class="muted small">{{ row.label }}</text><text>{{ row.value }}</text>
      </view></view>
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
