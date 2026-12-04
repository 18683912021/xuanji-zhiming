<script lang="ts">
type Shelf = 'tools' | 'roles' | 'reports'
interface DirectoryState { search: string; filter: string; shelf: Shelf; topic: string; top: number; left: number; trigger?: string; anchor?: string }
const directoryMemory = new Map<string, DirectoryState>()
</script>

<script setup lang="ts">
import { computed, nextTick, onActivated, onMounted, ref, watch, type ComponentPublicInstance } from 'vue'
import ScrollRegion from '../../components/ScrollRegion.vue'
import ArtworkThumbnail from '../../components/ArtworkThumbnail.vue'
import { refreshAgentRoles, remoteRoles } from '../../features/ai/remote'
import { officialRoles } from '../../features/ai/state'
import { concerns } from '../../features/catalog/concerns'
import AppIcon from '../../components/AppIcon.vue'
import NavLink from '../../components/NavLink.vue'
import SectionHeading from '../../components/SectionHeading.vue'
import { preferences, refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { allowsReport, loadReportTemplates, type ReportTemplate } from '../../features/ai/reports'
import ConcernGrid from '../../features/catalog/ConcernGrid.vue'
import TopicsList from '../../features/catalog/TopicsList.vue'
import { catalogWords, searchConcerns, searchTools } from '../../features/catalog/search'
import { collectionDestination, toolCollections, type Tool, type ToolCollection } from '../../features/catalog/tools'
import { matchingTopics } from '../../features/divination/lightDraw'
import { useDailyTarot } from '../../features/divination/dailyTarot'
import { readings } from '../../features/divination/records'
import { matchingAvailable, refreshMatchingAvailability } from '../../features/social/availability'
import { identity, live, restoreIdentity } from '../../shared/api'
import { reportArtwork, reportPlaceholder, rolePortrait, silkTexture } from '../../shared/artwork'
import { restorePageViewport } from '../../shared/listViewport'
import { destination, urlFor } from '../../shared/navigation'
import { useReducedMotion } from '../../shared/reducedMotion'

const props = defineProps<{
  view: string; title: string; collection?: ToolCollection; appearance?: number
  readScroll?: () => number; initialSearch?: string; initialShelf?: string
}>()
const shortcuts: Record<string, ToolCollection['id'][]> = {
  relationships: ['bazi', 'connections'],
  divination: ['tarot', 'divination'],
}
const directoryHome = computed(() => props.view === 'index' || props.view === 'directory')
const key = computed(() => [props.view, props.collection?.id, props.initialShelf].join(':'))
const shelves = [{ id: 'tools', title: '更多工具' }, { id: 'roles', title: 'AI 角色' }, { id: 'reports', title: '推荐报告' }] as const
const stored = directoryMemory.get(key.value)
const search = ref(props.initialSearch ?? stored?.search ?? '')
const filter = ref(stored?.filter || '')
const shelf = ref<Shelf>(stored?.shelf || (props.initialShelf === 'reports' ? 'reports' : 'tools'))
const topic = ref(stored?.topic || '')
let railLeft = stored?.left || 0
const railRestore = ref(railLeft)
const searchFocused = ref(false)
const frame = ref<ComponentPublicInstance>()
const reducedMotion = useReducedMotion()
const profilesChecked = ref(!live)
async function checkProfiles() {
  if (!live) return
  profilesChecked.value = false
  try {
    await restoreIdentity(false, true)
    await refreshBirthProfiles()
    profilesChecked.value = true
  } catch { /* The tools are still usable while profile details are unavailable. */ }
}
const showExamples = computed(() => profilesChecked.value && !savedProfiles.value.length)
const { action: dailyAction } = useDailyTarot(!props.collection || props.collection.id === 'tarot')

const words = computed(() => catalogWords(search.value))
const toolsVisible = computed(() => !directoryHome.value || shelf.value === 'tools' || !!words.value.length)
const independentChat = destination('ai', 'new', { from: 'explore' })
const activeCollection = computed(() => props.collection?.id || filter.value)
const collections = computed(() => {
  const allowed = props.collection ? [props.collection.id] : shortcuts[props.view]
  return toolCollections.filter(item => !allowed || allowed.includes(item.id))
})
const visibleCollections = computed(() => collections.value.filter(item => !filter.value || item.id === filter.value))

function includeTool(tool: Tool) {
  if (props.view === 'relationships' && !tool.relationship) return false
  if (tool.status === '示例' && !showExamples.value) return false
  if (tool.to.section === 'social' && ['matching', 'birthday'].includes(tool.to.view || '')) return matchingAvailable.value
  if (tool.to.section === 'social' && tool.to.view === 'invite') return live
  if (toolStatus(tool) === '暂不开放') return false
  return true
}

const allMatches = computed(() => searchTools(words.value, collections.value.map(item => item.id), includeTool))
const matches = computed(() => allMatches.value.filter(item => !filter.value || item.collection === filter.value))
const results = computed<{ id: string; title?: string; collection?: ToolCollection; tools: Tool[] }[]>(() =>
  words.value.length || props.view === 'relationships'
    ? [{ id: 'results', title: words.value.length ? '匹配工具' : undefined, tools: matches.value }]
    : visibleCollections.value.map(item => ({
      id: item.id, title: props.collection ? undefined : item.title,
      collection: item, tools: matches.value.filter(tool => tool.collection === item.id),
    })).filter(item => item.tools.length))
const matchingConcerns = computed(() => directoryHome.value || props.collection
  ? searchConcerns(words.value).map(item => item.id) : [])
const topicScope = computed(() => {
  const selected = activeCollection.value
  return selected === 'tarot' || selected === 'divination' ? selected : undefined
})
const showTopics = computed(() => Boolean(topicScope.value) || (!filter.value && (directoryHome.value || props.view === 'divination')))
const hasTopics = computed(() => showTopics.value && matchingTopics(search.value, topicScope.value).length > 0)
const suggestions = ['跳槽', '生日', '今天']
const counts = computed(() => Object.fromEntries(collections.value.map(category => [category.id, allMatches.value.filter(item => item.collection === category.id).length])))

const examples = [
  { category: 'bazi', label: '看例盘里的 2027 年交运', to: destination('charts', 'bazi', { sample: '1', chapter: 'annual', year: '2027' }) },
  { category: 'tarot', label: '读星星正位的朋友关系例牌', to: destination('account', 'result', { sample: 'tarot' }) },
  { category: 'divination', label: '读家人之贲的财物例卦', to: destination('divination', 'liuyao', { example: '1' }) },
  { category: 'astrology', label: '试读公开本命盘', to: destination('charts', 'astro', { sample: '1' }) },
  { category: 'eastern', label: '试读紫微子时例盘', to: destination('charts', 'ziwei', { sample: 'rat' }) },
]
const activeExample = computed(() => showExamples.value && !words.value.length && examples.find(item => item.category === activeCollection.value))
const templates = ref<ReportTemplate[]>([])
const reportFailed = ref(false)
const reportPending = ref(false)
const reportDirectory = computed(() => activeCollection.value === 'reports')
const sampleTemplate = computed(() => templates.value.find(item => item.id === 'love-style') || templates.value[0])
const reportTopics = computed(() => concerns.filter(group => templates.value.some(item => item.topic === group.id)))
const reportList = computed(() => templates.value.filter(item => !topic.value || item.topic === topic.value))
async function refreshReports() {
  if (!live || reportPending.value) return
  reportPending.value = true
  reportFailed.value = false
  try {
    templates.value = (await loadReportTemplates()).filter(item => item.base_available)
  } catch {
    reportFailed.value = true
  } finally { reportPending.value = false }
}
watch(() => reportDirectory.value || shelf.value === 'reports', show => {
  if (show && !templates.value.length) void refreshReports()
}, { immediate: true })
const rolesPending = ref(false)
const rolesFailed = ref(false)
const availableRoles = computed(() => officialRoles.filter(role => !live || remoteRoles.value[role.id]?.model_available))
async function refreshRoles() {
  if (!live || rolesPending.value) return
  rolesPending.value = true
  rolesFailed.value = false
  try { await refreshAgentRoles() }
  catch { rolesFailed.value = true }
  finally { rolesPending.value = false }
}
watch(shelf, value => {
  if (value === 'roles') void refreshRoles()
}, { immediate: true })
function reportLink(item: ReportTemplate) {
  const record = readings.state.value.find(record => record.saved && allowsReport(item, record))
  return destination('ai', 'preview', { id: item.id, topic: item.topic || undefined, source: record?.id, from: 'explore-reports' })
}
function roleLink(id: string) {
  return destination('ai', 'new', { role: id, from: 'explore' })
}
const reportSource = computed(() => {
  const template = sampleTemplate.value
  return template && readings.state.value.find(item => allowsReport(template, item))
})

function toolTarget(tool: Tool) {
  const to = tool.to
  const sign = preferences.state.value.sign
  if (to.section === 'divination' && !to.query?.from) return destination('divination', to.view, { ...to.query, from: 'explore' })
  if (!sign) return to
  if (to.section === 'today' && to.view === 'fortune') return destination('today', 'fortune', { ...to.query, sign })
  if (to.section === 'explore' && ['zodiac', 'compatibility'].includes(to.view || '') && to.query?.lookup !== '1')
    return destination('explore', to.view, { ...to.query, id: to.query?.id || sign })
  return to
}

function toolStatus(tool: Tool) {
  return !live && tool.to.view === 'advanced' ? '暂不开放' : tool.status
}

function rowAction(tool: Tool) {
  if (toolStatus(tool) === '暂不开放') return '查看说明'
  if (tool.to.view === 'daily') return dailyAction.value
  return tool.action || '打开工具'
}

function remember(trigger?: string, anchor?: string) {
  let top = props.readScroll?.() || 0
  // #ifdef H5
  top = window.scrollY
  // #endif
  // #ifdef H5
  const rail = frame.value?.$el.querySelector('.directory-rail') as HTMLElement | null
  railLeft = rail?.scrollLeft ?? railLeft
  // #endif
  directoryMemory.set(key.value, { search: search.value, filter: filter.value, shelf: shelf.value, topic: topic.value, top, left: railLeft, trigger, anchor })
}

function rememberDeparture(top?: number) {
  const previous = directoryMemory.get(key.value)
  if (previous?.trigger) return
  remember()
  if (top !== undefined) directoryMemory.get(key.value)!.top = top
}
defineExpose({ rememberDeparture })

function rememberTap(event: Event) {
  // #ifdef H5
  const link = event.target instanceof Element ? event.target.closest('a.nav-link[href^="/"]') : null
  if (link) remember(link.getAttribute('href') || undefined, link.id)
  // #endif

}

async function restore() {
  const previous = directoryMemory.get(key.value)
  if (!previous) return
  // #ifdef H5
  await nextTick()
  requestAnimationFrame(() => requestAnimationFrame(() => {
    const root = (frame.value?.$el || frame.value) as HTMLElement | undefined
    if (!root?.isConnected) return
    const rail = root.querySelector<HTMLElement>('.directory-rail')
    if (rail) rail.scrollLeft = previous.left
    window.scrollTo(0, previous.top)
    if (previous.trigger) {
      const link = (previous.anchor && root.querySelector('#' + CSS.escape(previous.anchor))) || Array.from(root.querySelectorAll('a[href]')).find(item => item.getAttribute('href') === previous.trigger)
      if (link instanceof HTMLElement) link.focus({ preventScroll: true })
    }
  }))
  // #endif
  // #ifndef H5
  railRestore.value = previous.left
  await restorePageViewport(previous.top)
  // #endif
}

watch([key, () => props.initialSearch], () => {
  const existing = directoryMemory.get(key.value)
  search.value = props.initialSearch ?? existing?.search ?? ''
  filter.value = existing?.filter || ''
  shelf.value = existing?.shelf || (props.initialShelf === 'reports' ? 'reports' : 'tools')
  topic.value = existing?.topic || ''
  railRestore.value = railLeft = existing?.left || 0
  void restore()
})
watch([search, filter, shelf, topic], () => remember())
function selectShelf(id: Shelf) {
  search.value = ''
  shelf.value = id
  railRestore.value = railLeft = 0
}
function appear() {
  void restore()
  void refreshMatchingAvailability()
  void checkProfiles()
}

watch(() => props.appearance, appear)
watch(() => identity.value?.id, () => { void checkProfiles() })
onMounted(appear)
onActivated(restore)

async function showResults(selector = '#explore-results') {
  // #ifdef MP-WEIXIN
  uni.hideKeyboard()
  // #endif
  await nextTick()
  uni.pageScrollTo({ selector, duration: reducedMotion.value ? 0 : 250 })
}

function chooseCollection(id: string) {
  filter.value = id
  void showResults(matchingConcerns.value.length ? '#explore-concerns-start' : '#explore-results')
}

function suggest(value: string) {
  filter.value = ''
  search.value = value
  void showResults()
}
</script>

<template>
  <view class="explore-directory" :class="{ 'explore-detail': collection, 'reduce-motion': reducedMotion }">
    <view ref="frame" class="explore-frame content-width" @click.capture="rememberTap" @tap="rememberTap">
      <view class="explore-intro">
        <text class="explore-title content-title" role="heading" aria-level="1">{{ title }}</text>
        <text v-if="collection" class="explore-description">{{ collection.description }}</text>
        <view class="explore-search" :class="{ 'is-focused': searchFocused }">
          <view class="explore-search-icon" aria-hidden="true" />
          <input v-model="search" class="explore-search-input" placeholder="搜索抽牌、起卦、生日等"
            placeholder-style="color: #c8b9d3" maxlength="60" aria-label="搜索主题或功能" confirm-type="search"
            @focus="searchFocused = true" @blur="searchFocused = false" @confirm="showResults()" />
          <button v-if="search" class="explore-clear" role="button" tabindex="0" aria-label="清空搜索"
            @tap="search = ''" @keydown.enter.prevent="search = ''" @keydown.space.prevent="search = ''">×</button>
        </view>
      </view>

      <view v-if="directoryHome" class="shelf-navigation">
        <view class="chips"><button v-for="item in shelves" :key="item.id" class="chip" :class="{ selected: shelf === item.id && !words.length }"
          :aria-pressed="shelf === item.id && !words.length" @tap="selectShelf(item.id)">{{ item.title }}</button></view>
        <NavLink class="btn primary shelf-chat" :to="independentChat" @tap="remember(urlFor(independentChat))"><AppIcon name="ai" />问一件事 · AI 对话</NavLink>
      </view>

      <view v-if="directoryHome && !toolsVisible && shelf === 'roles'" class="shelf-list">
        <SectionHeading title="AI 角色" />
        <button v-if="rolesFailed" class="btn" @tap="refreshRoles">重新读取 AI 角色</button>
        <text v-else-if="!availableRoles.length" role="status" class="notice">{{ rolesPending ? '正在读取角色…' : '当前没有开放对话的角色。' }}</text>
        <NavLink v-for="role in availableRoles" :key="role.id" class="panel shelf-row" :to="roleLink(role.id)" @tap="remember(urlFor(roleLink(role.id)))">
          <ArtworkThumbnail round :src="rolePortrait(role.id)"><AppIcon :glyph="role.glyph" /></ArtworkThumbnail>
          <view class="shelf-copy"><text class="explore-tool-name content-title">{{ role.name }}</text><text>{{ role.specialty }}</text></view>
          <text class="explore-row-action">开始对话</text>
        </NavLink>
      </view>
      <view v-if="directoryHome && !toolsVisible && shelf === 'reports'" class="shelf-list">
        <SectionHeading title="推荐报告" />
        <ScrollRegion axis="x" class="directory-rail" label="报告主题" :left="railRestore" @horizontal="railLeft = $event">
          <view class="report-topic-items">
            <button class="chip" :class="{ selected: !topic }" :aria-pressed="!topic" @tap="topic = ''">全部主题</button>
            <button v-for="group in reportTopics" :key="group.id" class="chip" :class="{ selected: topic === group.id }"
              :aria-pressed="topic === group.id" @tap="topic = group.id">{{ group.title }}</button>
          </view>
        </ScrollRegion>
        <text v-if="reportPending && !templates.length" class="notice" role="status">正在读取报告目录…</text>
        <button v-else-if="reportFailed" class="btn" @tap="refreshReports">重新读取报告目录</button>
        <text v-else-if="!reportList.length" class="notice" role="status">当前没有开放的推荐报告。</text>
        <NavLink v-for="item in reportList" :key="item.id" class="panel shelf-row" :id="'report-' + item.id" :to="reportLink(item)" @tap="remember(urlFor(reportLink(item)), 'report-' + item.id)">
          <ArtworkThumbnail :src="reportArtwork(item.topic) || reportPlaceholder"><AppIcon name="note" /></ArtworkThumbnail>
          <view class="shelf-copy"><text class="explore-tool-name content-title">{{ item.name }}</text><text>{{ item.description }}</text></view>
          <text class="explore-row-action">查看报告</text>
        </NavLink>
      </view>

      <view v-if="toolsVisible && matchingConcerns.length" class="explore-concerns">
        <view id="explore-concerns-start" class="page-scroll-anchor" aria-hidden="true" />
        <SectionHeading title="你想了解什么？" />
        <ConcernGrid :ids="matchingConcerns" compact />
      </view>

      <view v-if="toolsVisible" class="explore-results">
        <view id="explore-results" class="page-scroll-anchor" aria-hidden="true" />
        <view class="explore-layout" :class="{ 'without-filters': collection || view === 'relationships' }">
          <ScrollRegion v-if="!collection && view !== 'relationships'" axis="both" class="explore-filters directory-rail" label="工具分类" :left="railRestore" @horizontal="railLeft = $event">
            <view class="explore-filter-items">
            <button class="chip explore-filter" :class="{ selected: !filter }"
              :aria-pressed="!filter" role="button" tabindex="0" @tap="chooseCollection('')" @keydown.enter.prevent="chooseCollection('')">全部工具</button>
            <button v-for="group in collections" :key="group.id" class="chip explore-filter"
              :class="{ selected: filter === group.id || collection }" :aria-pressed="filter === group.id || !!collection"
              role="button" tabindex="0" @tap="chooseCollection(group.id)" @keydown.enter.prevent="chooseCollection(group.id)">
              <AppIcon :glyph="group.glyph" /><text>{{ group.title }}</text><text v-if="words.length" class="small">{{ counts[group.id] }}</text>
            </button>
            </view>
          </ScrollRegion>
          <view class="explore-body stack">
            <text v-if="!matchingAvailable && (view === 'relationships' || (collection?.id || filter) === 'connections')" class="notice">心动和同生日匹配当前暂停开放。</text>
            <NavLink v-if="activeExample" class="link" :to="activeExample.to"
              @tap="remember(urlFor(activeExample.to))">{{ activeExample.label }}</NavLink>
            <NavLink v-if="reportDirectory && !words.length && sampleTemplate" class="panel stack explore-report" :to="destination('ai', 'preview', { id: sampleTemplate.id, source: reportSource?.id, topic: sampleTemplate.topic || undefined })">
              <text class="explore-tool-name content-title">{{ sampleTemplate.name }}</text>
              <text>{{ sampleTemplate.description }}</text>
              <text class="explore-meta">所需资料 · {{ sampleTemplate.requires }}。生成前可查看所需额度。</text>
              <text class="explore-row-action">{{ reportSource ? '使用已有记录' : '查看所需资料' }}</text>
            </NavLink>
            <view v-if="matches.length" class="explore-sections">
              <view v-for="result in results" :key="result.id">
                <view v-if="result.title" class="explore-section-heading">
                  <text class="explore-section-title content-title" role="heading" aria-level="2">{{ result.title }}</text>
                  <text v-if="result.collection" class="explore-category-purpose">{{ result.collection.description }}</text>
                  <NavLink v-if="result.collection" class="link" :to="collectionDestination(result.collection.id)">打开目录</NavLink>
                </view>
                <view class="explore-tool-grid">
                  <NavLink v-for="(tool, index) in result.tools" :key="urlFor(tool.to)" class="explore-card-link" :id="'tool-' + result.id + '-' + index" :to="toolTarget(tool)"
                    @tap="remember(urlFor(toolTarget(tool)), 'tool-' + result.id + '-' + index)">
                    <view class="explore-tool" hover-class="explore-pressed">
                      <image class="explore-tool-texture" :src="silkTexture" mode="aspectFill" aria-hidden="true" />
                      <view class="explore-tool-icon"><AppIcon :glyph="tool.glyph" /></view>
                      <view class="explore-tool-copy">
                        <text class="explore-tool-name content-title">{{ tool.title }}</text>
                        <text v-if="tool.subtitle && tool.subtitle !== tool.description" class="explore-tool-subtitle">{{ tool.subtitle }}</text>
                        <text class="explore-tool-description">{{ tool.description }}</text>
                        <text class="explore-meta">{{ [toolStatus(tool), tool.needs || (!toolStatus(tool) ? '可直接体验' : '')].filter(Boolean).join(' · ') }}</text>
                      </view>
                      <text class="explore-row-action">{{ rowAction(tool) }}</text>
                    </view>
                  </NavLink>
                </view>
              </view>
            </view>
            <view v-else-if="!hasTopics && words.length && (!matchingConcerns.length || activeCollection)" class="explore-empty" role="status">
              <text>{{ activeCollection ? '当前分类没有' : '没有找到' }}与「{{ search.trim() }}」匹配的功能</text>
              <view class="chips">
                <button v-for="item in suggestions" :key="item" class="chip" @tap="suggest(item)">{{ item }}</button>
              </view>
              <button class="link" @tap="suggest('')">清空搜索</button>
            </view>
            <TopicsList v-if="showTopics" :search="search" :scope="topicScope" />
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.explore-directory {
  min-height: min(100vh, 730px);
  padding-bottom: 6px;
}
.explore-frame { position: relative; }
.shelf-navigation { display:grid; justify-items:start; gap:10px; margin:0 0 18px; }
.shelf-chat { box-sizing: border-box; padding: 0 12px; }
.shelf-chat .app-icon { width: 18px; height: 18px; }
.shelf-list { display:grid; gap:10px; }
.shelf-row { display:flex; align-items:center; gap:12px; background:#251a30ee; }
.shelf-copy { display:grid; flex:1; gap:5px; min-width:0; font-size:var(--reader-label); overflow-wrap:anywhere; }
.shelf-row .explore-row-action { flex:none; }
.report-topic-items { display:flex; gap:6px; width:max-content; padding:3px 1px; }
.report-topic-items .chip { flex:none; min-height: var(--control-height); }
.explore-concerns { position: relative; display: grid; grid-template-columns: minmax(0, 1fr); row-gap: 8px; margin-bottom: 12px; }
.explore-shortcuts { margin: 0 0 12px; }
.explore-intro {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 15px;
  max-width: 590px;
  padding: 0 0 12px;
}
.explore-title {
  margin-left: -.04em;
  color: #fff2e8;
  font: 700 clamp(49px, 6.2vw, 87px)/1.08 var(--serif);
  letter-spacing: .085em;

}
.explore-description {
  color: #e1d5e9;
  max-width: 440px;
  font-size: 16px;
  text-shadow: 0 1px 6px #100b1c, 0 0 13px #100b1c;
}
.explore-search {
  display: flex;
  align-items: center;
  width: min(100%, 468px);
  min-height: 54px;
  margin-top: 7px;
  padding: 0 0 0 17px;
  gap: 13px;
  color: #e9c788;
  border: 1px solid #bb935d9c;
  border-radius: 11px;
  background: linear-gradient(145deg, #1b12288f, #2b1c389e);
  box-shadow: inset 0 2px 10px #08050db6, 0 10px 25px #08050c75;
  transition: border-color 170ms ease, box-shadow 170ms ease;
}
.explore-search.is-focused {
  border-color: #e9c788;
  box-shadow: inset 0 2px 10px #08050d99, 0 0 0 3px #c5b6e235, 0 10px 25px #08050c75;
}
.explore-search-icon {
  position: relative;
  flex: 0 0 15px;
  width: 15px;
  height: 15px;
  border: 1.5px solid currentColor;
  border-radius: 50%;
}
.explore-search-icon::after {
  content: '';
  position: absolute;
  right: -5px;
  bottom: -3px;
  width: 7px;
  height: 1.5px;
  transform: rotate(45deg);
  background: currentColor;
  border-radius: 1px;
}
.explore-search-input { flex: 1; min-width: 0; height: 50px; padding-right: 12px; font-size: 15px; color: #fff5f7; }
.explore-clear {
  display: grid;
  flex-shrink: 0;
  width: 46px;
  height: 48px;
  place-items: center;
  background: transparent;
  color: #ebcd9b;
  font-size: 24px;
}
.explore-clear:active { color: #fff1c8; }
.explore-results { position: relative; }
.explore-tool-grid { display: grid; gap: 13px; }
.explore-tool-grid { grid-template-columns: minmax(0, 1fr); }
.explore-sections { display: grid; gap: 25px; }
.explore-section-heading { margin-bottom: 11px; display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 12px; }
.explore-detail .explore-intro { min-height: 0; }
.explore-category-purpose { color: #e4d7ec; font-size: 13px; }
.explore-section-title {
  color: #fff3eb;
  font: 700 25px/1.24 var(--serif);
  letter-spacing: .045em;

}
.explore-tool {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  color: #faedf7;
  border: 1px solid #b6937359;
  border-radius: 10px;
  background: #21172deb;
  box-shadow: inset 0 1px 0 #f5c99026, inset 0 -2px 0 #0c081269, 0 7px 17px #0a06117d;
  transition: transform 170ms ease, border-color 170ms ease, box-shadow 170ms ease;
  display: grid;
  grid-template-columns: 50px minmax(0, 1fr) auto;
  align-items: start;
  min-height: 105px;
  height: 100%;
  gap: 11px;
  padding: 13px 11px;
}
.explore-tool-texture {
  position: absolute;
  z-index: -1;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: .24;
  pointer-events: none;
}
.explore-card-link { display: block; min-width: 0; }
.explore-tool-icon {
  display: grid;
  place-items: center;
  width: 50px;
  height: 50px;
  border-radius: 10px;
  border: 1px solid #cb9f636e;
  background: radial-gradient(ellipse at 68% 15%, #be926338, #37233a7a 58%, #100b1c96);
  box-shadow: inset 0 1px #efd4a139, inset 0 -3px 6px #08050963, 0 5px 12px #10091470;
}
.explore-tool-icon .app-icon { width: 35px; height: 35px; }
.explore-tool-copy { display: grid; grid-template-columns: minmax(0, 1fr); gap: 4px; overflow-wrap:anywhere; }
.explore-tool-name {
  color: #fff0e6;
  font: 700 18px/1.27 var(--serif);

}
.explore-tool-description { color:#e4d7ec; max-width:42em; font-size:14px; line-height:1.55; text-shadow:0 1px 6px #0b0712; }
.explore-tool-subtitle { color: #e4d7ec; font-size: 12px; }
.explore-row-action { align-self:center; color:#f0d19a; font-weight:650; font-size:13px; text-decoration:underline; text-underline-offset:3px; }
.explore-report { background: #21172df5; }
.explore-tool:active, .explore-pressed {
  transform: translateY(2px);
  border-color: #cdaa74b5;
  box-shadow: inset 0 1px 6px #0c071694, 0 3px 7px #0b0615;
}
@media (hover: hover) {
  .explore-tool:hover {
    transform: translateY(-3px);
    border-color: #e3bd7ab6;
    box-shadow: inset 0 1px #ffdab94a, 0 14px 25px #0906129e;
  }
}
.explore-card-link:focus-visible, .explore-clear:focus-visible {
  outline: 2px solid #c5b6e2;
  outline-offset: 2px;
}
.explore-empty {
  display: grid;
  justify-items: center;
  gap: 9px;
  min-height: 182px;
  align-content: center;
  border: 1px solid #ae8d6466;
  border-radius: 10px;
  color: #e2d5ea;
  background: #21152f83;
}
.reduce-motion .explore-tool { transition: none; }
.reduce-motion .explore-tool:hover { transform: none; }
@media (prefers-reduced-motion: reduce) {
  .explore-search, .explore-tool { transition: none; }
  .explore-tool:hover { transform: none; }
}
@media (max-width: 767px) {
  .explore-intro { gap: 7px; padding-bottom: 10px; }
  .explore-title { font-size: clamp(34px, 9vw, 48px); }
  .explore-description { width: 100%; max-width: 276px; font-size: 14px; }
  .explore-search { width: 100%; margin-top: 2px; min-height: 49px; }
  .explore-search-input { height: 47px; font-size: 14px; }
  .explore-search-icon { flex-basis: 13px; width: 13px; height: 13px; }
  .explore-clear { height: 44px; }
  .explore-section-title { font-size: 22px; }
  .explore-tool-grid { grid-template-columns: minmax(0, 1fr); gap: 8px; }
  .explore-tool { grid-template-columns: 34px minmax(0, 1fr); gap: 5px 8px; min-height: 94px; padding: 8px; }
  .explore-tool > .explore-row-action { grid-column: 2; }
  .explore-tool-icon { grid-row: 1 / span 2; align-self: start; }
  .explore-tool-icon { width: 34px; height: 36px; border-radius: 6px; }
  .explore-tool-icon .app-icon { width: 26px; height: 26px; }
  .explore-tool-name { font-size: 16px; }
  .explore-tool-description { font-size:13px; }
}
.explore-layout { display: grid; grid-template-columns: minmax(170px, 218px) minmax(0, 1fr); gap: 18px; align-items: start; }
.explore-layout.without-filters { grid-template-columns: minmax(0, 1fr); }
.explore-filters {
  position: sticky; top: calc(var(--shell-header-height) + 12px); align-self: start;
  display: grid; gap: 5px; max-height: calc(100vh - var(--shell-header-height) - 32px);
  overflow: auto; padding: 7px; border: 1px solid #bd956755; border-radius: 11px; background: #21162cee;
}
.explore-filter-items { display:grid; gap:5px; }
.explore-filter { min-height: var(--control-height); padding:4px 8px; display:flex; align-items:center; gap:8px; text-align:left; justify-content:flex-start; }
.explore-filter .app-icon { width: 23px; height: 23px; }
.explore-filter.selected { background: #533a47; border-color: #dfb575; color: #fff1ca; }
.explore-meta { color: #e8ca98; font-size: 12px; overflow-wrap: anywhere; }
.explore-results-title { margin-bottom: 9px; }
.explore-body { min-width: 0; }
@media (max-width: 767px) {
  .explore-layout { grid-template-columns: minmax(0, 1fr); gap: 10px; }
  .explore-filters { position:static; display:block; max-height:none; padding:4px; }
  .explore-filter-items { display:flex; width:max-content; flex-wrap:nowrap; }
  .explore-filter { flex: 0 0 auto; min-height: var(--control-height); white-space: nowrap; }
  .explore-tool { min-height: 82px; }
}

.explore-directory { font-size:var(--reader-unit); }
.explore-tool-name { font-size:var(--reader-unit); }
.explore-tool-description, .explore-filter, .explore-search-input { font-size:var(--reader-label); }
</style>
