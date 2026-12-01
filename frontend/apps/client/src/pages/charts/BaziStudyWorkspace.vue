<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import StudyCard from './StudyCard.vue'
import { displayDate } from '../../shared/storage'
import AppIcon from '../../components/AppIcon.vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import { refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { openChartProfileEditor } from '../../features/account/profileFlow'
import { api, ApiError, apiMessage, identity, requireVisitor, restoreIdentity } from '../../shared/api'
import { destination, go, toast, type Query } from '../../shared/navigation'
import { fetchReading, readings, updateReading } from '../../features/divination/records'
import { prepareAttempt, readingAttempts, submitAttempt } from '../../features/divination/readingAttempts'
import ReadingEvidence from '../../features/divination/ReadingEvidence.vue'
import { baziProfileLongitude, parseLongitude } from '../../features/charts/astro'
import { baziBoundaryChoices } from '../../features/charts/bazi'
import BaziPicker from './BaziPicker.vue'
import StudyPersonal from './StudyPersonal.vue'
import StudyRelations from './StudyRelations.vue'
import StudyEvidence from './StudyEvidence.vue'
import {
  chapters,
  sampleProfiles,
  maxRelationMembers,
  scenes,
  studyQuery,
  topics,
  type Chapter,
  type Insight,
  type Pair,
  type Study,
} from '../../features/charts/study'

const props = defineProps<{
  query: Query
  boundaryDefault: string
  solarDefault: boolean
  currentScroll: () => number
}>()
const q = studyQuery(props.query)
const relation = q.view === 'match-bazi' || q.chapter === 'relations'
const chapter = ref<Chapter>(
  relation
    ? 'relations'
    : q.chapter === 'decade' || q.period === '大运'
      ? 'decade'
      : q.chapter === 'annual' || q.view === 'cycles'
        ? 'annual'
        : 'natal',
)
const topic = ref(topics.some((t) => t.key === q.topic) ? q.topic || '' : '')
const scene = ref(scenes.includes(q.scene || '') ? q.scene! : scenes[0]!)
const demo = ref(q.sample === '1')
let restart = q.restart === '1'
const profiles = computed(() => (demo.value ? sampleProfiles : savedProfiles.value))
const members = ref<string[]>([])
const selectedYear = ref<number>()
const selectedCycle = ref('')
const mobileRailOpen = ref(false)
const detail = ref(false)
const rulesOpen = ref(false)
const boundary = ref(props.boundaryDefault)
const solar = ref(props.solarDefault)
const longitudes = ref<Record<string, string>>({})
const loading = ref(true)
const error = ref('')
const study = shallowRef<Study>()
const reportId = ref('')
const snapshot = ref('')
const inspect = ref<Insight>()
const pairPreview = shallowRef<Pair>()
const filter = ref('')
type Frame = {
  scroll: number
  study: Study
  reportId: string
  snapshot: string
  filter: string
  detailed: boolean
  topic: string
}
const history = shallowRef<Frame[]>([])
let generation = 0
const relationMode = computed(() => chapter.value === 'relations')
const isLocked = computed(() => Boolean(snapshot.value || history.value.length))
const activeProfiles = computed(() =>
  members.value.map((id) => profiles.value.find((p) => p.id === id)).filter((p) => !!p),
)
const readyCount = computed(() => members.value.length >= (relationMode.value ? 2 : 1))
const savedRecord = computed(() => readings.state.value.find((r) => r.id === reportId.value))
const saved = computed(() => savedRecord.value?.saved)
const ruleLabel = computed(() => baziBoundaryChoices.find((o) => o.value === boundary.value)?.label || '')
const relationStatus = computed(() => demo.value ? '公开示例' : history.value.length ? '从原盘查看' : snapshot.value ? '历史快照' : '当前解读')
const pageTitle = computed(() => (study.value ? study.value.members.map((m) => m.name).join('、') : ''))
const pendingLongitude = computed(
  () => !isLocked.value && solar.value && activeProfiles.value.some((p) => longitudeFor(p.id) === undefined),
)
const queryYear = Number(q.year || (q.date && q.date.slice(0, 4)))
function longitudeFor(id: string) {
  const saved = profiles.value.find((p) => p.id === id)
  const typed = longitudes.value[id]?.trim()
  return typed ? parseLongitude(typed) : saved ? baziProfileLongitude(saved) : undefined
}
function resetResult() {
  generation++
  loading.value = false
  study.value = undefined
  reportId.value = ''
  inspect.value = undefined
  pairPreview.value = undefined
  error.value = ''
}
function useStudy(value: Study, id = '') {
  study.value = value
  reportId.value = id
  members.value = value.members.map((m) => m.id)
  chapter.value = value.chapter
  scene.value = value.scene
  if (value.chapter === 'annual') selectedYear.value = value.year
  if (value.chapter === 'decade') selectedCycle.value = value.period?.start || ''
}
async function read() {
  resetResult()
  if (!readyCount.value || pendingLongitude.value) return
  const turn = generation
  loading.value = true
  const opts = {
    members: [...members.value],
    chapter: chapter.value,
    scene: scene.value,
    boundary: boundary.value,
    year: chapter.value === 'annual' ? selectedYear.value : undefined,
    cycle: chapter.value === 'decade' ? selectedCycle.value || undefined : undefined,
    source_id: !demo.value && snapshot.value ? snapshot.value : undefined,
    longitudes:
      solar.value && (demo.value || !snapshot.value)
        ? Object.fromEntries(members.value.map((id) => [id, longitudeFor(id)]))
        : {},
  }
  try {
    if (demo.value) {
      const value = await api<Study>('/bazi/example', { method: 'POST', body: opts })
      if (turn === generation) useStudy(value)
    } else {
      const account = await requireVisitor()
      if (turn !== generation) return
      const prior = readingAttempts.state.value['bazi-study']
      const attempt = !restart && prior && JSON.stringify(prior.payload) === JSON.stringify(opts)
        ? prior : prepareAttempt('bazi-study', opts)
      restart = false
      const record = await submitAttempt('bazi-study', attempt, account.id)
      if (!record.study) throw new Error('study')
      if (turn === generation && identity.value?.id === account.id) useStudy(record.study, record.id)
    }
  } catch (cause) {
    if (turn !== generation) return
    if (
      opts.year &&
      cause instanceof ApiError &&
      ['year_before_birth', 'year_out_of_range'].includes(cause.code)
    ) {
      selectedYear.value = undefined
      await read()
      toast('原选年份超出此档案范围，已定位到可读流年。')
    } else error.value = apiMessage(cause)
  } finally {
    if (turn === generation) loading.value = false
  }
}
async function init(useSample = demo.value, fromLink = true, retain?: string[]) {
  resetResult()
  const turn = generation
  loading.value = true
  demo.value = useSample
  history.value = []
  filter.value = ''
  snapshot.value = ''
  solar.value = demo.value ? false : props.solarDefault
  boundary.value = props.boundaryDefault
  try {
    if (!demo.value) {
      await restoreIdentity()
      await refreshBirthProfiles()
      if (generation !== turn) return
      if (fromLink && q.resume === '1') {
        const attempt = readingAttempts.state.value['bazi-study']
        if (attempt && identity.value) {
          const saved = await submitAttempt('bazi-study', attempt, identity.value.id)
          if (turn === generation && saved.study) {
            snapshot.value = saved.id
            useStudy(saved.study, saved.id)
          }
          return
        }
      }
      if (fromLink && q.snapshot) {
        await fetchReading(q.snapshot)
        if (generation !== turn) return
        const archive = readings.state.value.find((r) => r.id === q.snapshot)
        if (!archive?.study) {
          error.value = '这份历史解读不可用。'
          return
        }
        snapshot.value = archive.id
        useStudy(archive.study, archive.id)
        const pair = archive.study.pairs.find((p) => 'pair:' + p.ids.join(',') === q.insight)
        if (pair) {
          await drill(pair.ids)
          inspect.value = study.value?.cards[0]
        } else if (q.insight)
          inspect.value = [
            ...archive.study.cards,
            ...archive.study.segments.flatMap((s) => s.cards),
            ...archive.study.groups.map((g) => g.insight),
          ].find((c) => c?.id === q.insight)
        return
      }
    }
    if (turn !== generation) return
    const requested = fromLink
      ? q.members
        ? q.members.split(/[,~]/)
        : [q.id, q.second].filter((k): k is string => !!k)
      : retain || []
    const chosen = [...new Set(requested)].filter((k) => profiles.value.some((p) => p.id === k))
    if ((fromLink || retain) && requested.some((id) => !chosen.includes(id))) {
      members.value = retain ? chosen : []
      error.value = '所选档案已不可用，可从档案列表重新选择。'
      return
    }
    if (relationMode.value && (requested.length > maxRelationMembers || requested.length !== new Set(requested).size)) {
      members.value = chosen.slice(0, maxRelationMembers)
      error.value = '请选择两至' + maxRelationMembers + '份不同档案。'
      return
    }
    members.value = chosen.length
      ? relationMode.value
        ? chosen
        : chosen.slice(0, 1)
      : profiles.value.slice(0, 1).map((p) => p.id)
    selectedYear.value =
      fromLink && Number.isInteger(queryYear) && queryYear >= 1900 && queryYear <= 2199
        ? queryYear
        : undefined
    selectedCycle.value = fromLink ? q.cycle || '' : ''
    if (readyCount.value && (!relationMode.value || chosen.length >= 2)) await read()
  } catch (cause) {
    if (turn === generation) error.value = apiMessage(cause)
  } finally {
    if (turn === generation) loading.value = false
  }
}
onMounted(() => init())
watch(() => identity.value?.id, (current, previous) => {
  if (previous && current !== previous && !demo.value) {
    members.value = []
    void init(false, false)
  }
})
onUnmounted(() => {
  generation++
})
function setMode(value: 'natal' | 'relations') {
  if ((value === 'relations') === relationMode.value && !isLocked.value) return
  resetResult()
  history.value = []
  snapshot.value = ''
  filter.value = ''
  chapter.value = value
  topic.value = ''
  selectedYear.value = undefined
  selectedCycle.value = ''
  members.value = profiles.value
    .filter((p) => members.value.includes(p.id))
    .slice(0, 1)
    .map((p) => p.id)
  if (!members.value.length) members.value = profiles.value.slice(0, 1).map((p) => p.id)
  if (value === 'natal') void read()
}
function changeChapter(next: Chapter, year?: number) {
  chapter.value = next
  if (year !== undefined) selectedYear.value = year
  if (next === 'decade') selectedCycle.value = ''
  void read()
}
function openCycle(start: string) {
  selectedCycle.value = start
  void read()
}
function chooseProfile(id: string) {
  members.value = [id]
  selectedCycle.value = ''
  void read()
}
function toggleMember(id: string) {
  if (!members.value.includes(id) && members.value.length >= maxRelationMembers) return
  resetResult()
  filter.value = ''
  members.value = members.value.includes(id) ? members.value.filter((k) => k !== id) : [...members.value, id]
}
function changeScene(s: string) {
  if (scene.value === s) return
  scene.value = s
  if (readyCount.value && (study.value || loading.value)) void read()
}
function openPair(pair: Pair) {
  if (pair.overview?.length) pairPreview.value = pair
  else void drill(pair.ids)
}

async function drill(ids: string[]) {
  if (!study.value) return
  history.value = [
    ...history.value,
    {
      study: study.value,
      scroll: props.currentScroll(),
      reportId: reportId.value,
      snapshot: snapshot.value,
      filter: filter.value,
      detailed: detail.value,
      topic: topic.value,
    },
  ]
  snapshot.value = reportId.value || snapshot.value
  members.value = ids
  chapter.value = ids.length === 1 ? 'natal' : 'relations'
  selectedCycle.value = ''
  selectedYear.value = undefined
  detail.value = false
  topic.value = ''
  filter.value = ''
  uni.pageScrollTo({ scrollTop: 0, duration: 0 })
  await read()
}
function returnToParent() {
  const previous = history.value.at(-1)
  if (!previous) return
  resetResult()
  history.value = history.value.slice(0, -1)
  snapshot.value = previous.snapshot
  filter.value = previous.filter
  detail.value = previous.detailed
  topic.value = previous.topic
  useStudy(previous.study, previous.reportId)
  void nextTick(() => uni.pageScrollTo({ scrollTop: previous.scroll, duration: 0 }))
}
function edit(id?: string) {
  if (demo.value) return toast('当前为示例档案。切换到个人档案后可编辑。')
  if (id && !profiles.value.some((p) => p.id === id)) return toast('原档案已删除，这份历史解读仍可查看。')
  const target = destination('charts', q.view === 'match-bazi' ? 'match-bazi' : 'bazi', {
    chapter: chapter.value,
    year: selectedYear.value ? String(selectedYear.value) : undefined,
    topic: topic.value,
    scene: scene.value,
    members: members.value.join('~'),
  })
  void openChartProfileEditor(target, 'first', (savedId) => {
    if (relationMode.value) members.value = [...new Set([...members.value, savedId])].slice(0, maxRelationMembers)
    else members.value = [savedId]
    if (readyCount.value) void read()
    else resetResult()
  }, id)
}
async function bookmark() {
  if (!reportId.value) return
  try {
    await updateReading(reportId.value, { saved: !saved.value })
    toast(saved.value ? '已收藏这份解读' : '已取消收藏')
  } catch (cause) {
    toast(apiMessage(cause))
  }
}
function goToSelection() {
  uni.pageScrollTo({ selector: '#study-selection', duration: 0 })
}
function applyRules() {
  rulesOpen.value = false
  if (readyCount.value) void read()
}
function resetForMode() {
  chapter.value = 'natal'
  detail.value = false
  void init(!demo.value, false)
}
</script>
<template>
  <view class="study-space content-width" :class="{ 'has-personal-result': study && !relationMode }">
    <view class="study-mast"
      ><view class="mast-mark"><AppIcon :name="relationMode ? 'match' : 'bazi'" /></view
      ><view
        ><text class="mast-title">八字运势</text
        ><text class="mast-sub">读自己的命盘，也看彼此怎样相处。</text></view
      ></view
    >
    <view v-if="study && study.chapter !== 'relations'" class="study-mobile-actions">
      <button class="rail-btn" :aria-expanded="mobileRailOpen" @tap="mobileRailOpen = !mobileRailOpen">
        {{ mobileRailOpen ? '收起档案与设置' : '档案与计算设置' }}
      </button>
      <button v-if="!isLocked" class="rail-btn" @tap="setMode('relations')">看关系</button>
    </view>
    <view class="study-layout" :class="{ 'relations-ready': relationMode && study && !loading }">
      <view id="study-selection" class="study-rail"
        :class="{ 'mobile-rail-collapsed': study && study.chapter !== 'relations' && !mobileRailOpen }">
        <view class="rail-head"
          ><text class="rail-caption">{{ demo ? '示例档案' : '出生档案' }}</text
          ><button v-if="demo || profiles.length" class="link-action" @tap="resetForMode">
            {{ demo ? '使用个人档案' : '看示例' }}
          </button></view
        >
        <view v-if="!isLocked" class="mode-switch"
          ><button class="mode-solo" :class="{ chosen: !relationMode }" @tap="setMode('natal')">看个人</button
          ><button class="mode-rel" :class="{ chosen: relationMode }" @tap="setMode('relations')">
            看关系
          </button></view
        >
        <template v-if="isLocked">
          <text class="snapshot-names">{{ pageTitle || '档案快照' }}</text>
          <button v-if="history.length" class="rail-btn return-parent" @tap="returnToParent">
            {{ history[history.length - 1]!.study.members.length > 2 ? '返回整组' : '返回双人对照' }}
          </button>
          <button v-else class="rail-btn" @tap="init(false, false, [...members])">用当前档案重新查看</button>
        </template>
        <template v-else-if="profiles.length">
          <BirthProfilePicker
            v-if="!relationMode"
            label="当前档案" compact
            :show-manage="!demo"
            :model-value="members[0] || ''"
            :items="profiles"
            @update:model-value="chooseProfile"
          />
          <view v-else class="member-selection">
            <text class="rail-caption">选参与者 · {{ members.length }} / {{ maxRelationMembers }} 人</text>
            <button
              v-for="p in profiles"
              :key="p.id"
              class="member-choice"
              :class="{ chosen: members.includes(p.id) }"
              :aria-pressed="members.includes(p.id)"
              :disabled="members.length >= maxRelationMembers && !members.includes(p.id)"
              @tap="toggleMember(p.id)"
            >
              <text>{{ p.name }}</text><text>{{ members.includes(p.id) ? '已选' : '选择' }}</text>
            </button>
          </view>
          <button v-if="!demo" class="link-action add-profile" @tap="edit()">添加档案</button>
          <template v-if="relationMode">
            <text class="rail-caption">相处场景</text
            ><view class="scene-row"
              ><button
                v-for="s in scenes"
                :key="s"
                class="scene"
                :class="{ chosen: s === scene }"
                @tap="changeScene(s)"
              >
                {{ s }}
              </button></view
            >
            <button
              class="btn primary calculate-rel"
              :disabled="!readyCount || loading || pendingLongitude"
              @tap="read"
            >
              {{ members.length > 2 ? '查看整组关系' : '查看双人对照' }}
            </button>
          </template>
          <button class="link-action" @tap="rulesOpen = !rulesOpen">计算口径</button>
          <view v-if="rulesOpen || pendingLongitude" class="rules-box"
            ><BaziPicker
              label="子时规则"
              :display="ruleLabel"
              :value="boundary"
              :options="baziBoundaryChoices"
              @update:model-value="boundary = $event"
            />
            <button class="rail-btn" @tap="solar = !solar">
              {{ solar ? '真太阳时（近似）' : '出生地民用时间' }} · 切换
            </button>
            <view v-if="solar" v-for="p in activeProfiles" :key="p.id"
              ><text class="rail-caption">{{ p.name }}出生地经度</text
              ><input
                class="field"
                v-model="longitudes[p.id]"
                :placeholder="String(baziProfileLongitude(p) ?? '东经为正，西经为负')"
            /></view>
            <button class="rail-btn" :disabled="pendingLongitude" @tap="applyRules">按此口径重排</button>
          </view>
        </template>
      </view>
      <view class="study-paper">
        <button v-if="history.length" class="rail-btn mobile-rel-action" @tap="returnToParent">
          {{ history[history.length - 1]!.study.members.length > 2 ? '返回整组' : '返回双人对照' }}
        </button>
        <button v-else-if="relationMode && study && !isLocked" class="rail-btn mobile-rel-action" @tap="goToSelection">调整参与者与场景</button>
        <view v-if="!relationMode && (profiles.length || isLocked)" class="chapter-tabs">
          <button
            v-for="tab in chapters"
            :key="tab.key"
            class="study-tab"
            :class="{ chosen: chapter === tab.key }"
            @tap="changeChapter(tab.key)"
          >
            <text>{{ tab.label }}</text><text>{{ tab.title }}</text>
          </button>
        </view>
        <view v-if="loading" class="state-box" role="status"><text>正在排盘…</text></view>
        <view v-else-if="error" class="state-box"
          ><text class="error">{{ error }}</text
          ><button class="rail-btn" @tap="readyCount ? read() : init()">重试</button></view
        >
        <view v-else-if="!profiles.length && !isLocked" class="state-box"
          ><text class="state-title">用谁的档案来看？</text
          ><text>只需先填姓名和出生日期，时辰可稍后补充。</text
          ><button class="btn primary" @tap="edit()">
            {{ identity && !identity.is_guest ? '添加出生档案' : '登录并添加档案' }}</button
          ><button class="rail-btn see-demo" @tap="init(true, false)">先看示例</button></view
        >
        <view v-else-if="!study" class="state-box"
          ><text class="state-title">{{ pendingLongitude ? '补充计算口径' : '想看谁和谁的相处？' }}</text
          ><text>{{
            pendingLongitude
              ? '填写所选成员的出生地经度，或切换为民用时间。'
              : '选两人看双向对照，选三人及以上看整组关系。'
          }}</text></view
        >
        <template v-else>
          <view v-if="study.members.length <= 2" class="reading-tools" :class="{ 'desktop-reading-tools': study.chapter !== 'relations' }"
            ><button class="link-action toggle-details" :aria-expanded="detail" @tap="detail = !detail">
              {{ detail ? '收起详版' : '查看详版' }}
            </button></view
          >
          <StudyPersonal
            v-if="study.chapter !== 'relations'"
            :key="[study.members[0]?.id, study.chapter, study.year].join(':')"
            :result="study"
            :sample="demo"
            :detailed="detail"
            :topic="topic"
            @inspect="inspect = $event"
            @toggle-detail="detail = !detail"
            @topic="topic = $event"
            @year="changeChapter('annual', $event)"
            @cycle="openCycle"
            @edit="edit(members[0])"
          />
          <text v-if="study.chapter === 'relations'" class="relation-version">{{ relationStatus }}<text v-if="savedRecord"> · {{ displayDate(savedRecord.date) }}</text> · {{ study.version }}</text>
          <StudyRelations
            v-if="study.chapter === 'relations'"
            :key="members.join(',')"
            :result="study"
            :filter="filter"
            :detailed="detail"
            @inspect="inspect = $event"
            @pair="openPair"
            @member="drill([$event])"
            @filter="filter = $event"
          />
          <view v-if="reportId" class="record-actions"
            ><button class="rail-btn" @tap="bookmark">{{ saved ? '已收藏' : '收藏这份解读' }}</button
            ><button
              v-if="members.length <= 2"
              class="rail-btn"
              @tap="go(destination('ai', 'new', { role: 'report', source: reportId }))"
            >
              带着这份盘追问
            </button>
            <ReadingEvidence v-if="savedRecord" :reading="savedRecord" />
          </view
          >
        </template>
      </view>
    </view>
    <DetailDialog v-if="pairPreview && !inspect" :title="pairPreview.names.join(' × ')" category="组内双人对照" side
      return-label="返回整组" @close="pairPreview = undefined">
      <view class="stack">
        <text v-if="pairPreview.partial" class="muted small">有柱位待定，依据采用可确认的柱位。</text>
        <StudyCard v-for="item in pairPreview.overview" :key="item.id" :insight="item" @inspect="inspect = $event" />
        <button class="btn" @tap="drill(pairPreview.ids)">打开完整双人对照</button>
      </view>
    </DetailDialog>
    <StudyEvidence
      v-if="inspect && study"
      :key="inspect.id"
      :insight="inspect"
      :members="study.members"
      @close="inspect = undefined"
    />
  </view>
</template>
<style scoped>
.mobile-rel-action { display: none; }
.relation-version { display: block; color: #d0bcae; font-size: 12px; margin-bottom: 10px; }
.study-space {
  padding-top: 10px;
  padding-bottom: 56px;
  color: #f0eaf6;
}
.study-mast {
  display: flex;
  align-items: center;
  gap: 17px;
  margin: 15px 0 27px;
}
.mast-mark {
  width: 60px;
  height: 60px;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 1px solid #aa8b554f;
  border-radius: 50%;
  box-shadow:
    inset 0 0 17px #9e794924,
    0 5px 20px #0c071a70;
}
.mast-mark :deep(.app-icon) {
  width: 46px;
  height: 46px;
}
.mast-title,
.mast-sub,
.rail-caption,
.snapshot-names {
  display: block;
}
.mast-title {
  font-size: clamp(34px, 4.2vw, 57px);
  color: #f7e6cf;
  font-family: var(--serif);
  letter-spacing: 0.08em;
  line-height: 1.22;
  text-shadow:
    0 3px 3px #0b0610,
    0 0 14px #0c0614;
}
.mast-sub {
  font-size: 15px;
  color: #decfe0;
  margin-top: 6px;
  text-shadow: 0 2px 6px #0c0614;
}
.study-layout {
  display: grid;
  grid-template-columns: minmax(220px, 280px) minmax(0, 1fr);
  gap: 24px;
  align-items: start;
}
.study-rail,
.study-paper {
  border: 1px solid #98785962;
  border-radius: 15px;
  background: linear-gradient(135deg, rgba(47, 31, 55, 0.83), rgba(24, 15, 34, 0.68));
  box-shadow:
    inset 0 1px 0 #f1dbaa19,
    0 10px 30px #10081552;
  min-width: 0;
}
.study-rail {
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  position: sticky;
  top: 90px;
}
.study-paper {
  padding: clamp(16px, 2.4vw, 32px);
}
.rail-head,
.member-choice,
.reading-tools,
.record-actions,
.scene-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.rail-head,
.member-choice {
  justify-content: space-between;
}
.rail-caption,
.link-action,
.scene,
.rail-btn {
  font-size: 13px;
  line-height: 1.55;
}
.rail-caption {
  color: #cbbba5;
}
.link-action,
.rail-btn,
.scene,
.member-choice,
.mode-switch button,
.study-tab {
  background: transparent;
  color: #d9c6d9;
  margin: 0;
  line-height: 1.5;
}
.link-action {
  color: #e4c891;
  padding: 4px 0;
  align-self: flex-start;
}
.mode-switch,
.chapter-tabs {
  display: flex;
  border: 1px solid #a78a5a50;
  background: #160e2280;
  border-radius: 10px;
  padding: 3px;
}
.mode-switch button,
.study-tab {
  flex: 1;
  min-width: 0;
  padding: 8px 3px;
  border-radius: 7px;
  font-size: 15px;
}
.chosen,
.mode-switch .chosen,
.chapter-tabs .chosen {
  color: #ffe5a8;
  border-color: #bb975b94;
  background: linear-gradient(140deg, #8c6d453a, #5e466237);
  box-shadow: inset 0 1px 0 #e6c08e3a;
}
.chapter-tabs {
  margin-bottom: 14px;
}
.study-tab text {
  display: block;
}
.study-tab text:first-child {
  font-size: 17px;
}
.study-tab text:last-child {
  font-size: 11px;
  opacity: 0.85;
}
.reading-tools {
  justify-content: flex-end;
  margin-bottom: 2px;
}
.member-selection,
.rules-box,
.state-box {
  display: flex;
  flex-direction: column;
  gap: 9px;
}
.member-choice,
.scene,
.rail-btn {
  padding: 7px 11px;
  border: 1px solid #a590634d;
  border-radius: 7px;
}
.member-choice {
  width: 100%;
  font-size: 15px;
}
.member-choice text:last-child {
  color: #d6bd85;
  font-size: 12px;
}
.scene-row,
.record-actions {
  flex-wrap: wrap;
}
.scene {
  padding: 5px 8px;
}
.state-box {
  align-items: flex-start;
  justify-content: center;
  min-height: 170px;
  color: #c6b6cc;
}
.state-title,
.snapshot-names {
  font-size: 21px;
  color: #f4dfb2;
}
.record-actions {
  border-top: 1px solid #c2a46a43;
  padding-top: 15px;
  margin-top: 18px;
}
.study-mobile-actions { display: none; }
@media (max-width: 767px) {
  .study-mobile-actions { display: flex; gap: 8px; margin-bottom: 8px; }
  .study-mobile-actions .rail-btn { min-height: 36px; }
  .study-rail.mobile-rail-collapsed { display: none; }
  .has-personal-result .study-mast { display: none; }
  .desktop-reading-tools { display: none; }
  .study-mast {
    margin: 3px 0 14px;
    gap: 10px;
  }
  .mast-mark {
    width: 42px;
    height: 42px;
  }
  .mast-mark :deep(.app-icon) {
    width: 33px;
    height: 33px;
  }
  .mast-sub {
    font-size: 13px;
  }
  .study-layout {
    display: flex;
    flex-direction: column;
    gap: 12px;
    align-items: stretch;
  }
  .study-rail {
    position: static;
    padding: 14px;
    gap: 9px;
  }
  .relations-ready .study-paper { order: -1; }
  .relations-ready .mobile-rel-action { display: inline-flex; align-self: flex-start; margin-bottom: 9px; }
  .relations-ready .study-rail .return-parent { display: none; }
  .study-paper {
    padding: 15px;
  }
  .member-selection {
    display: flex;
    flex-direction: row;
    flex-wrap: wrap;
    align-items: center;
  }
  .member-selection > .rail-caption {
    width: 100%;
  }
  .member-choice {
    width: auto;
    gap: 5px;
  }
  .study-space {
    padding-bottom: 28px;
  }
  .state-box {
    min-height: 125px;
  }
}
</style>
