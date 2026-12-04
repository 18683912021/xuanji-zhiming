<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import AppSwitch from '../../components/AppSwitch.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import { signById, signs } from '../../features/catalog/zodiac'
import CommunityAvatar from '../../features/social/CommunityAvatar.vue'
import { matchingAvailable, refreshMatchingAvailability } from '../../features/social/availability'
import { ownCommunity, publicPreview, type OwnProfile } from '../../features/social/community'
import { openRoom } from '../../features/social/remote'
import { apiMessage, identity, live, restoreIdentity } from '../../shared/api'
import { silkTexture } from '../../shared/artwork'
import { restorePageViewport, usePageAnchor } from '../../shared/listViewport'
import { confirmAction, destination, go, toast } from '../../shared/navigation'
import { chooseMatch, getMatches, getMatchPreferences, leaveMatching, putMatchPreferences, type MatchAction, type MatchCard, type MatchMode, type MatchPreferences } from './matching'
import PublicProfileEditor from './PublicProfileEditor.vue'

const props = defineProps<{ view:'matching' | 'birthday'; initialTab?: string; initialPeer?: string }>()
const mode = computed<MatchMode>(() => props.view === 'birthday' ? 'birthday' : 'discover')
const member = computed(() => Boolean(identity.value && !identity.value.is_guest))
const preferences = ref<MatchPreferences>()
const cards = ref<MatchCard[]>([])
const selectedSign = ref('')
const birthday = ref(false)
const settingsOpen = ref(false)
const tab = ref<'candidates' | 'saved'>(props.initialTab === 'saved' ? 'saved' : 'candidates')
const selectedId = ref(props.initialPeer || '')
const selected = computed(() => cards.value.find(card => card.profile.id === selectedId.value) || cards.value[0])
const setup = ref<OwnProfile>()
const ownProfile = ref<OwnProfile>()
const visibleSelf = computed(() => ownProfile.value && publicPreview(ownProfile.value, ownProfile.value.suspended))
const pending = ref(false)
const loading = ref(false)
const loaded = ref(false)
const more = ref(false)
const appendFailed = ref(false)
const scrollTo = usePageAnchor()
let pageTop = 0
let returnTop: number | undefined
let routeAnchor = props.initialPeer || ''
const error = ref('')
const justMatched = ref<MatchCard>()
let request = 0
let owner: string | undefined
const canBrowse = computed(() => Boolean(preferences.value?.available && preferences.value.public_ready && preferences.value.enabled
  && (mode.value === 'discover' || (preferences.value.birthday_enabled && preferences.value.birthday_ready))))
const signOptions = [{ value:'',label:'任意星座' }, ...signs.map(item => ({ value:item.id,label:item.name }))]
const canChoose = computed(() => !pending.value && !loading.value && !error.value)

function clearCards() {
  cards.value = []
  more.value = false
  selectedId.value = ''
}
watch(() => identity.value?.id, (value) => {
  if (value === owner) return
  owner = value
  request++
  preferences.value = undefined
  setup.value = undefined
  ownProfile.value = undefined
  justMatched.value = undefined
  settingsOpen.value = false
  pageTop = 0
  returnTop = undefined
  routeAnchor = props.initialPeer || ''
  tab.value = props.initialTab === 'saved' ? 'saved' : 'candidates'
  pending.value = false
  loaded.value = false
  error.value = ''
  clearCards()
  selectedId.value = props.initialPeer || ''
  void refresh()
}, { flush:'sync' })

function adopt(value: MatchPreferences) {
  preferences.value = value
  selectedSign.value = value.preferred_sign || ''
  birthday.value = value.birthday_enabled && value.birthday_ready
}
async function refresh() {
  if (!live) { loaded.value = true; return }
  const tag = ++request
  const shown = cards.value.length
  loading.value = true
  try {
    await Promise.all([restoreIdentity(), refreshMatchingAvailability()])
    if (tag !== request || !member.value) return
    owner = identity.value?.id
    const account = owner
    const settings = await getMatchPreferences()
    if (tag !== request || account !== identity.value?.id) return
    if (!preferences.value || preferences.value.preferred_sign !== settings.preferred_sign
      || preferences.value.birthday_enabled !== settings.birthday_enabled
      || preferences.value.birthday_ready !== settings.birthday_ready) adopt(settings)
    else preferences.value = settings
    if (!settings.available) setup.value = undefined
    if (settings.available && settings.public_ready && (!settings.enabled || mode.value === 'birthday' && !settings.birthday_enabled)) {
      const values = await ownCommunity()
      if (tag !== request || account !== identity.value?.id) return
      ownProfile.value = values
    }
    await loadCards(false, tag, shown)
  } catch (cause) {
    if (tag === request) {
      clearCards()
      justMatched.value = undefined
      error.value = apiMessage(cause)
    }
  }
  finally { if (tag === request) { loaded.value = true; loading.value = false } }
}

async function loadCards(append = false, tag = ++request, shown = 0) {
  loading.value = true
  error.value = ''
  appendFailed.value = false
  try {
    if (!preferences.value?.available || (tab.value === 'candidates' && !canBrowse.value)) {
      clearCards()
      justMatched.value = undefined
      return
    }
    const all = append ? [...cards.value] : []
    let offset = all.length
    let next = false
    do {
      const result = await getMatches(mode.value, tab.value === 'saved', offset, routeAnchor)
      if (tag !== request) return
      all.push(...result)
      offset += result.length
      next = result.length === 12
    } while (next && offset < shown)
    cards.value = [...new Map(all.map(item => [item.profile.id,item])).values()]
    if (tab.value === 'saved' && justMatched.value
      && !cards.value.some(item => item.mutual && item.profile.id === justMatched.value?.profile.id)) {
      justMatched.value = undefined
    }
    more.value = next
  } catch (cause) {
    if (tag === request) {
      if (!append) { clearCards(); justMatched.value = undefined }
      appendFailed.value = append
      error.value = apiMessage(cause)
    }
  }
  finally { if (tag === request) loading.value = false }

  if (tag !== request || append || !routeAnchor || selected.value?.profile.id !== routeAnchor || returnTop !== undefined) return
  await nextTick()
  if (tag !== request) return
  const selector = '#match-selected-' + routeAnchor
  try { scrollTo(selector, 95) }
  catch { /* The selected card is already rendered; keep it if native positioning is unavailable. */ }
}

function selectTab(value: typeof tab.value) {
  if (tab.value === value) return
  tab.value = value
  routeAnchor = ''
  clearCards()
  void loadCards()
}

async function save(enabled: boolean, sameBirthday = birthday.value, useSavedSign = false) {
  if (pending.value || !preferences.value) return
  const account = owner
  pending.value = true
  error.value = ''
  try {
    const value = await putMatchPreferences({ enabled, birthday_enabled: sameBirthday,
      preferred_sign: useSavedSign ? preferences.value.preferred_sign : selectedSign.value || null })
    if (account !== owner) return
    adopt(value)
    if (!enabled) justMatched.value = undefined
    if (!enabled) await refresh()
    else await loadCards()
    if (account === owner) toast(enabled ? '匹配偏好已保存。' : '已暂停参与匹配。')
  } catch (cause) { if (account === owner) error.value = apiMessage(cause) }
  finally { if (account === owner) pending.value = false }
}

async function completeProfile() {
  if (!canChoose.value) return
  const account = owner
  pending.value = true
  try {
    const profile = await ownCommunity()
    if (account === owner) setup.value = profile
  } catch (cause) { if (account === owner) error.value = apiMessage(cause) }
  finally { if (account === owner) pending.value = false }
}
function profileSaved() {
  setup.value = undefined
  void refresh()
}
function findBirthday() {
  confirmAction('开始找同生日的人？',
    '参与后，符合条件的真人参与者可看到你的公开生日月日及其他已公开字段，并可在心动匹配里看到你。只有互相喜欢并保持参与后，才能通过匹配发起私聊。',
    () => {
      tab.value = 'candidates'
      routeAnchor = ''
      clearCards()
      void save(true, true, true)
    })
}

function participate() {
  confirmAction('参加真人匹配？', '参与后，你选择公开的资料会展示给符合条件的参与者。互相喜欢并保持参与时才可通过匹配私聊。', () => save(true))
}

function pause() {
  confirmAction('暂停参与匹配？', '暂停后会隐藏你的候选卡，通过匹配发起的私聊将暂停发送。此前授予的合盘访问权限可在邀请中单独撤回。',
    () => save(false, Boolean(preferences.value?.birthday_enabled), true))
}

function exitMatching() {
  confirmAction('退出真人匹配？', '候选卡将隐藏，双方已有的匹配许可会撤回。重新参与后，需要双方再次互相喜欢。', async () => {
    const account = owner
    if (pending.value) return
    pending.value = true
    error.value = ''
    try {
      const value = await leaveMatching()
      if (account !== owner) return
      adopt(value)
      clearCards()
      tab.value = 'candidates'
      routeAnchor = ''
      justMatched.value = undefined
      settingsOpen.value = false
      toast('已退出匹配并撤回匹配许可。')
    } catch (cause) { if (account === owner) error.value = apiMessage(cause) }
    finally { if (account === owner) pending.value = false }
  })
}

function rememberPosition() {
  returnTop = pageTop
  // #ifdef H5
  returnTop = window.scrollY
  // #endif
}
async function resume() {
  if (loading.value || pending.value) return
  const top = returnTop
  if (!loaded.value) return
  await refresh()
  if (top !== undefined && returnTop === top) {
    returnTop = undefined
    await restorePageViewport(top)
  }
}

function decide(card: MatchCard, action: MatchAction) {
  const apply = async () => {
    if (!canChoose.value) return
    const account = owner
    pending.value = true
    error.value = ''
    try {
      const result = await chooseMatch(card.profile.id, action, mode.value)
      if (account !== owner) return
      if (result.mutual) {
        justMatched.value = { ...card, mutual:true }
        tab.value = 'saved'
        routeAnchor = ''
        selectedId.value = card.profile.id
      }
      if (action === 'withdraw' && justMatched.value?.profile.id === card.profile.id) justMatched.value = undefined
      await loadCards()
      if (account === owner) toast(result.mutual ? '已互相喜欢。' : {like:'已送出喜欢。',skip:'已跳过。',withdraw:'已撤回喜欢。'}[action])
    } catch (cause) { if (account === owner) error.value = apiMessage(cause) }
    finally { if (account === owner) pending.value = false }
  }
  if (action === 'withdraw') confirmAction('撤回对这位用户的喜欢？', '撤回后，通过这次匹配开启的私聊将暂停发送。', apply)
  else void apply()
}

async function chat(card: MatchCard) {
  if (!card.mutual || !canChoose.value) return
  const account = owner
  pending.value = true
  error.value = ''
  try {
    const room = await openRoom({ peer_id:card.profile.id, via: 'matching' })
    if (account !== owner) return
    if (room.can_send) { rememberPosition(); void go(destination('social', 'chat', { id:room.id, from:props.view, matchTab:tab.value, matchPeer:card.profile.id })) }
    else error.value = '当前匹配已暂停，请刷新后查看。'
  } catch (cause) { if (account === owner) error.value = apiMessage(cause) }
  finally { if (account === owner) pending.value = false }
}
function label(card: MatchCard) { return card.profile.nickname || '观星人 · ' + card.profile.id.slice(-4) }

onMounted(() => void refresh())
defineExpose({ refresh, resume, rememberPosition, rememberScroll: (top: number) => { pageTop = top } })
</script>

<template>
  <view class="stack matching-workspace">
    <text v-if="!live" class="notice">连接账号服务后可使用真人匹配。</text>
    <text v-else-if="!loaded" class="muted" role="status">正在读取匹配设置…</text>
    <view v-else-if="!member && !matchingAvailable" class="panel stack matching-panel">
      <text>真人匹配当前暂停开放。</text>
      <NavLink class="btn" :to="destination('social', 'feed')">浏览公开动态</NavLink>
    </view>
    <view v-else-if="!member" class="panel stack matching-panel">
      <text>登录并选择参与后，才能浏览真人候选。</text>
      <NavLink class="btn primary" :to="destination('login',undefined,{next:'social',nextView:view})">登录后继续</NavLink>
    </view>
    <view v-if="error" class="notice stack" role="alert">
      <text>{{ error }}</text>
      <button class="link" :disabled="pending || loading" @tap="appendFailed ? loadCards(true) : refresh()">重新读取</button>
    </view>
    <PublicProfileEditor v-if="setup" :key="setup.account_id" :original="setup" birthday-setup @saved="profileSaved" @cancel="setup = undefined" />
    <view v-else-if="member && preferences && !preferences.available" class="panel stack matching-panel">
      <text>真人匹配当前暂停开放。</text>
      <NavLink class="link" :to="destination('social', 'feed')">浏览公开动态</NavLink>
    </view>
    <view v-else-if="member && preferences" class="matching-grid">
      <view v-if="!canBrowse && visibleSelf" class="panel stack matching-panel consent-preview">
        <text class="gold small">参与者会看到</text>
        <view class="matching-byline"><CommunityAvatar :avatar="visibleSelf.avatar" /><text>{{ visibleSelf.nickname || '观星人' }}</text></view>
        <text v-if="visibleSelf.bio">{{ visibleSelf.bio }}</text>
        <text v-if="visibleSelf.sign || visibleSelf.birthday || visibleSelf.personality" class="muted small">
          {{ [visibleSelf.sign ? signById(visibleSelf.sign).name : '', visibleSelf.birthday ? '生日 ' + visibleSelf.birthday : '', visibleSelf.personality].filter(Boolean).join(' · ') }}
        </text>
        <text class="muted small">由你决定是否参加。加入后可随时在匹配设置暂停。</text>
      </view>
      <view v-if="view === 'birthday'" class="panel stack matching-sidebar matching-panel birthday-entry">
        <view class="badge"><AppIcon name="match" /> 真人匹配</view>
        <text class="panel-head">{{ canBrowse ? '已参与同生日匹配' : '尚未参与同生日匹配' }}</text>
        <text v-if="!preferences.public_ready || !preferences.birthday_ready" class="notice">
          {{ !preferences.public_ready ? '待确认开放个人主页' : '已开放个人主页' }} · {{ !preferences.birthday_ready ? '待确认公开公历生日月日' : '已公开公历生日月日' }}
        </text>
        <text v-if="!canBrowse" class="muted">参与需要开放主页并公开公历生日月日。候选按月日筛选。符合条件的参与者和主页访客可看到你授权的月日及已公开的昵称、头像、签名、星座或类型。出生年份、时刻与地点留在私人档案。</text>
        <text v-else class="muted">候选按双方公开的公历生日月日筛选。</text>
        <button v-if="!preferences.public_ready || !preferences.birthday_ready" class="btn primary" :disabled="!canChoose"
          @tap="completeProfile">补齐公开资料</button>
        <button v-else-if="!canBrowse" class="btn primary" :disabled="!canChoose"
          @tap="findBirthday">找同生日的人</button>
        <button v-if="preferences.enabled" class="link" :disabled="pending || loading" @tap="pause">暂停真人匹配</button>
        <view class="actions">
          <NavLink class="link" :to="destination('social','matching')">心动匹配设置</NavLink>
          <NavLink class="link" :to="destination('social','profile-edit',{ from:view, matchTab:tab })">编辑公开资料</NavLink>
        </view>
      </view>
      <view v-else class="panel stack matching-sidebar matching-panel" :class="{ 'matching-settings-open': settingsOpen || !preferences.enabled || !preferences.public_ready }">
        <view class="section-heading"><text class="section-title">匹配设置</text>
          <button v-if="preferences.enabled && preferences.public_ready && preferences.available" class="link matching-settings-toggle" :aria-expanded="settingsOpen"
            @tap="settingsOpen = !settingsOpen">{{ settingsOpen ? '收起设置' : '展开设置' }}</button>
        </view>
        <view class="chips">
          <NavLink class="btn" :to="destination('social','birthday')">找同生日的人</NavLink>
          <NavLink class="link" :to="destination('social','profile-edit',{ from:view, matchTab:tab })">编辑公开资料</NavLink>
        </view>
        <view class="stack matching-settings">
          <text v-if="!preferences.public_ready" class="muted">先开放个人主页，再选择参与匹配。</text>
          <template v-else>
            <SelectField v-model="selectedSign" label="心动星座偏好" :options="signOptions" />
            <view class="switch-row"><view><text class="field-label">参与同生日匹配</text>
              <text class="muted small">{{ preferences.birthday_ready ? '符合条件的参与者会看到已公开的公历生日月日及其他授权字段。' : '请先在公开资料设置生日月日。' }}</text></view>
              <AppSwitch label="参与同生日匹配" :checked="birthday" :disabled="!preferences.birthday_ready"
                @change="birthday = $event" /></view>
            <view class="actions">
              <button v-if="!preferences.enabled" class="btn primary" :disabled="pending" @tap="participate">同意并参与</button>
              <template v-else>
                <button class="btn primary" :disabled="pending" @tap="save(true)">保存偏好</button>
                <button class="link" :disabled="pending" @tap="pause">暂停匹配</button>
              </template>
            </view>
          </template>
        </view>
      </view>

      <view class="stack matching-results">
        <view class="section-heading">
          <view class="chips">
            <button class="chip" :class="{selected:tab === 'candidates'}" :disabled="pending" @tap="selectTab('candidates')">{{ mode === 'birthday' ? '同生日候选' : '心动候选' }}</button>
            <button class="chip" :class="{selected:tab === 'saved'}" :disabled="pending" @tap="selectTab('saved')">我的心动</button>
          </view>
        </view>
        <button v-if="tab === 'saved' && cards.length" class="link matching-exit" :disabled="pending" @tap="exitMatching">退出并撤回匹配许可</button>
        <view v-if="justMatched" class="panel stack matching-panel match-result">
          <text class="section-title">你和{{ label(justMatched) }}互相喜欢了</text>
          <view class="actions"><button class="btn primary" :disabled="!canChoose" @tap="chat(justMatched)">打开真人私聊</button>
            <button class="link" @tap="justMatched = undefined">稍后再聊</button></view>
        </view>
        <text v-if="loading && !cards.length" class="muted">正在查找候选…</text>
        <view v-else-if="!cards.length && !error" class="panel stack matching-panel">
          <text class="panel-head">{{ tab === 'saved' ? '还没有心动记录' : '暂无候选' }}</text>
          <text class="muted" v-if="tab === 'candidates'">{{ !preferences.enabled
            ? '开启参与后会在这里看到候选。'
            : mode === 'birthday' && !canBrowse ? '公开生日月日并开启同生日匹配后可以浏览。'
            : mode === 'birthday' ? '目前没有待查看的同生日候选。可以稍后再查，也可以暂停参与。'
            : '可以调整星座偏好，或稍后再看。' }}</text>
          <button v-if="tab === 'candidates' && canBrowse" class="link match-profile" :disabled="pending" @tap="refresh">重新查找</button>
          <button v-if="tab === 'candidates' && canBrowse && mode === 'discover'" class="link" @tap="settingsOpen = true">调整匹配偏好</button>
          <button v-if="preferences.enabled" class="link matching-exit" :disabled="pending" @tap="exitMatching">退出并撤回匹配许可</button>
          <NavLink v-if="tab === 'candidates'" class="link" :to="destination('explore')">返回探索</NavLink>
        </view>
        <view v-if="selected" :id="'match-selected-' + selected.profile.id" class="matching-cards">
          <view class="panel stack matching-panel match-list">
            <text class="muted small">显示 {{ cards.length }} 位{{ tab === 'candidates' ? '候选' : '' }}</text>
            <view class="match-list-scroll">
              <button v-for="card in cards" :key="card.profile.id" class="match-list-item"
                :class="{selected:selected.profile.id === card.profile.id}" :aria-pressed="selected.profile.id === card.profile.id"
                @tap="selectedId = card.profile.id">
                <CommunityAvatar :avatar="card.profile.avatar" />
                <view class="match-list-text"><text class="block">{{ label(card) }}</text>
                  <text class="gold small">{{ card.reason }}</text></view>
              </button>
            </view>
            <button v-if="more" class="btn" :disabled="!canChoose" @tap="loadCards(true)">加载更多</button>
          </view>
          <view class="panel stack matching-panel matching-card">
            <image :src="silkTexture" class="matching-paper" mode="aspectFill" aria-hidden="true" />
            <view class="matching-byline">
              <CommunityAvatar :avatar="selected.profile.avatar" large />
              <view><text class="panel-head block">{{ label(selected) }}</text>
                <text class="gold small">{{ selected.reason }}</text></view>
            </view>
            <view class="chips"><text v-if="selected.profile.sign" class="muted">{{ signById(selected.profile.sign).name }}</text>
              <text v-if="selected.profile.birthday" class="muted">公历生日 {{ selected.profile.birthday }}</text>
              <text v-if="selected.profile.personality" class="muted">{{ selected.profile.personality }}</text></view>
            <text v-if="selected.profile.bio" class="matching-bio">{{ selected.profile.bio }}</text>
            <NavLink v-if="preferences.enabled && !loading && !error" class="link match-profile" :to="destination('social','person',{ id:selected.profile.id, from:view, matchTab:tab, matchPeer:selected.profile.id })" @tap="rememberPosition()" @click="rememberPosition()">看公开主页</NavLink>
            <view class="actions">
              <template v-if="tab === 'candidates'">
                <button class="btn" :disabled="!canChoose" @tap="decide(selected,'skip')">跳过</button>
                <button class="btn primary" :disabled="!canChoose" @tap="decide(selected,'like')">喜欢</button>
              </template>
              <template v-else>
                <button v-if="selected.mutual" class="btn primary" :disabled="!canChoose" @tap="chat(selected)">打开真人私聊</button>
                <NavLink v-if="selected.mutual && canChoose" class="btn"
                  :to="destination('social','invite',{ recipient:selected.profile.id, from:view, matchTab:tab, matchPeer:selected.profile.id })">发起授权合盘</NavLink>
                <button class="link" :disabled="!canChoose" @tap="decide(selected,'withdraw')">撤回喜欢</button>
              </template>
            </view>
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<style scoped>
.matching-grid,.matching-cards { display:grid; gap:16px; align-items:start; }
.consent-preview { grid-column:1 / -1; }
.matching-panel { border-color:#aa885d6b; background:linear-gradient(145deg,#30203ade,#1a1225ed); box-shadow:inset 0 1px #f5d49b30,0 10px 25px #0b071265; }
.matching-card { position:relative; isolation:isolate; overflow:hidden; background:radial-gradient(ellipse at 14% 14%,#5b406485,transparent 70%),linear-gradient(145deg,#281c36e5,#1c1325e0); }
.matching-paper { position:absolute; inset:0; width:100%; height:100%; opacity:.24; z-index:-1; pointer-events:none; }
.matching-byline { display:flex; align-items:center; gap:13px; min-width:0; }
.matching-bio { white-space:pre-wrap; overflow-wrap:anywhere; }
.match-result { border-color:#ddc17b99; }
.birthday-entry .badge,.match-list-item { display:flex; align-items:center; gap:9px; }
.matching-results,.matching-cards,.match-list,.match-list-scroll { min-width:0; }
.match-list-item { width:100%; min-height:62px; padding:5px 8px; margin:0; text-align:left; background:transparent; color:inherit; border-radius:8px; }
.match-list-item.selected { background:#b090d232; }
.match-list-text { min-width:0; overflow-wrap:anywhere; }
.match-profile { justify-self:start; }
.matching-settings { display:none; }
.matching-settings-open .matching-settings { display:grid; }
/* #ifdef H5 */
@media (min-width:768px) {
  .matching-grid { grid-template-columns:minmax(240px,.72fr) minmax(0,1.85fr); }
  .matching-sidebar { position:sticky; top:calc(var(--shell-header-height) + 16px); }
  .matching-cards { grid-template-columns:minmax(150px,.83fr) minmax(0,1.35fr); }
  .match-list-scroll { max-height: 248px; overflow-y: auto; overscroll-behavior: contain; }
  .matching-sidebar .matching-settings { display:grid; }
  .matching-settings-toggle { display:none; }
}
/* #endif */
</style>
