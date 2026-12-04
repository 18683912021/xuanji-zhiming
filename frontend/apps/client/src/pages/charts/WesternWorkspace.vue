<script setup lang="ts">
import NavLink from '../../components/NavLink.vue'
import { computed, nextTick, onMounted, ref, shallowRef, watch } from 'vue'
import BirthProfilePicker from '../../features/account/BirthProfilePicker.vue'
import { openChartProfileEditor, syncProfileLocation } from '../../features/account/profileFlow'
import { refreshBirthProfiles, savedProfiles } from '../../features/account/state'
import { synastryDestination } from '../../features/charts/synastry'
import type { NatalBasis } from '../../features/charts/astro'
import { apiMessage, identity, live, restoreIdentity } from '../../shared/api'
import { destination, type Query } from '../../shared/navigation'
import NatalWorkspace from './NatalWorkspace.vue'
import TransitWorkspace from './TransitWorkspace.vue'

type Tab = 'natal' | 'sky' | 'transit'
const props = defineProps<{ query: Query; defaults: { zodiac: string; house: string; extras: boolean; orb: string; text: boolean } }>()
const tabs: { id: Tab; label: string }[] = [
  { id: 'natal', label: '本命' }, { id: 'sky', label: '实时天象' }, { id: 'transit', label: '行运' },
]
const initial: Tab = props.query.view !== 'transit' ? 'natal'
  : props.query.natal || props.query.personal === '1' || props.query.snapshot ? 'transit' : 'sky'
const active = ref<Tab>(initial)
const mounted = ref<Tab[]>([initial])
const selected = ref(props.query.id || props.query.profile || '')
const sample = ref(!live && props.query.sample === '1' && !savedProfiles.value.length)
const workspace = ref<InstanceType<typeof NatalWorkspace>>()
const picker = ref<InstanceType<typeof BirthProfilePicker>>()
const archivedNatal = initial === 'natal' ? props.query.snapshot : props.query.natal
const archivedTransit = initial === 'transit' ? props.query.snapshot : undefined
const basis = shallowRef<NatalBasis>()
const checking = ref(live)
const profileIssue = ref('')
const profile = computed(() => sample.value || archivedNatal || archivedTransit ? undefined
  : selected.value ? savedProfiles.value.find(item => item.id === selected.value) : savedProfiles.value[0])
const natalQuery = computed(() => ({
  ...props.query, snapshot: archivedNatal, sample: sample.value ? '1' : undefined,
}))
const advancedTarget = computed(() => {
  const chart = basis.value?.chart
  const id = basis.value?.profileId || profile.value?.id
  return destination('charts', 'advanced', {
    ...workspace.value?.focusQuery(), method: 'secondary', id, originFirst: id, basis: basis.value?.id,
    from: id ? 'advanced-natal' : undefined, house: chart?.house_system || undefined, zodiac: chart?.zodiac,
    orb: chart?.orb?.toString(), extras: chart && chart.planets.length > 10 ? '1' : undefined, node: chart?.node_type || undefined,
  })
})
const pairTarget = computed(() => {
  const id = basis.value?.profileId || profile.value?.id
  if (!id) return destination('charts', 'match-astro')
  const chart = basis.value?.chart
  return synastryDestination(id, {
    ...workspace.value?.focusQuery(),
    zodiac: chart?.zodiac, house: chart?.house_system || undefined,
    orb: chart?.orb?.toString(), extras: chart ? (chart.planets.length > 10 ? '1' : '0') : undefined,
    node: chart?.node_type || undefined,
  }, basis.value?.id)
})
const accountKey = computed(() => identity.value?.id || 'visitor')
const workingDefaults = computed(() => archivedNatal || archivedTransit || sample.value ? '' : JSON.stringify(props.defaults))
let profileLoad = 0

async function loadProfiles() {
  const run = ++profileLoad
  checking.value = true
  profileIssue.value = ''
  try {
    if (live) { await restoreIdentity(); await refreshBirthProfiles() }
    if (run === profileLoad && !archivedNatal && !archivedTransit) sample.value = !selected.value && !savedProfiles.value.length
  }
  catch (error) { if (run === profileLoad) profileIssue.value = apiMessage(error) }
  finally { if (run === profileLoad) checking.value = false }
}
onMounted(loadProfiles)
watch(() => identity.value?.id, (next, before) => {
  if (before && next !== before) {
    basis.value = undefined
    selected.value = ''
    if (live) void loadProfiles()
  }
})

function onTabKey(event: KeyboardEvent, tab: Tab) {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    chooseTab(tab)
  }
}

function chooseProfile(id: string) {
  basis.value = undefined
  sample.value = !id && !savedProfiles.value.length
  selected.value = id
  syncProfileLocation(currentTarget())
}

const scrolls: Partial<Record<Tab, number>> = {}
function chooseTab(tab: Tab) {
  if (active.value === tab) return
  scrolls[active.value] = propsScroll
  active.value = tab
  if (!mounted.value.includes(tab)) mounted.value.push(tab)
  if (tab === 'transit' && !archivedTransit && !archivedNatal && !mounted.value.includes('natal')) mounted.value.push('natal')
  const scrollTop = scrolls[tab] || 0
  void nextTick(() => uni.pageScrollTo({ scrollTop, duration: 0 }))
}
let propsScroll = 0
function updateScroll(top: number) { propsScroll = top }
defineExpose({ updateScroll })

function currentTarget() {
  return destination('charts', initial === 'natal' ? 'astro' : 'transit', {
    ...props.query, ...workspace.value?.focusQuery(), id: profile.value?.id, profile: undefined, sample: sample.value ? '1' : undefined, tab: active.value,
  })
}
function editProfile(field?: 'clock' | 'place', useExisting = false) {
  return openChartProfileEditor(currentTarget(), 'first', chooseProfile, field ? profile.value?.id : undefined, undefined, { field, useExisting })
}
function useOwnProfile() {
  if (savedProfiles.value.length > 1) return picker.value?.open()
  if (savedProfiles.value.length === 1) return chooseProfile(savedProfiles.value[0]!.id)
  return editProfile(undefined, true)
}
function showSample() {
  if (savedProfiles.value.length) return useOwnProfile()
  basis.value = undefined
  sample.value = true
  chooseTab('natal')
}
if (initial === 'transit' && !archivedTransit && !archivedNatal) mounted.value.push('natal')
if (props.query.tab === 'sky' || props.query.tab === 'transit') chooseTab(props.query.tab)
</script>

<template>
  <view class="content-width western-workspace" :class="{ 'natal-first': active === 'natal' && (profile || sample || archivedNatal) }">
    <view class="panel western-navigation">
      <BirthProfilePicker ref="picker" v-if="savedProfiles.length && !archivedNatal && !archivedTransit"
        :items="savedProfiles" :model-value="profile?.id || ''" empty-label="选择出生档案"
        :show-manage="false" allow-add name-only @add="editProfile()" @update:model-value="chooseProfile" />
      <text v-else-if="sample" class="gold small">公开本命例盘</text>
      <text v-else-if="archivedNatal || archivedTransit" class="gold small">历史星盘快照</text>
      <text v-else-if="checking" class="muted small" role="status">正在读取档案…</text>
      <view v-else-if="profileIssue" class="stack">
        <text class="muted small">{{ profileIssue }}</text><button class="link" @tap="loadProfiles">重试读档案</button>
      </view>
      <text v-else-if="selected && !profile" class="notice small">原档案无法读取。请选择当前账号的档案。</text>
      <view class="western-tabs" role="tablist" aria-label="西洋星盘盘型">
        <button v-for="item in tabs" :key="item.id" class="chip compact-chip" role="tab" tabindex="0"
          :aria-selected="active === item.id" :class="{ selected: active === item.id }"
          @tap="chooseTab(item.id)" @keydown="onTabKey($event, item.id)">{{ item.label }}</button>
      </view>
    </view>
    <view class="western-content">
      <view v-if="mounted.includes('natal')" v-show="active === 'natal'">
        <NatalWorkspace ref="workspace" :key="sample && !archivedNatal ? 'public-natal' : [accountKey, archivedNatal || profile?.id || 'empty'].join(':')"
          :query="natalQuery" :defaults="defaults" :profile="profile" :checking="checking"
          @basis="basis = $event" @transit="chooseTab('transit')" @add="editProfile()" @own="useOwnProfile" @complete="editProfile" @sample="showSample" />
      </view>
      <view v-if="mounted.includes('sky')" v-show="active === 'sky'">
        <TransitWorkspace :key="accountKey + ':sky'" :query="query" mode="sky" />
      </view>
      <view v-if="mounted.includes('transit')" v-show="active === 'transit'">
        <TransitWorkspace :key="[accountKey, archivedTransit || archivedNatal || profile?.id || (sample ? 'sample' : 'empty'), workingDefaults].join(':')"
          :query="query" mode="transit" :basis="basis" :profile-name="profile?.name" @natal="chooseTab('natal')" />
      </view>
    </view>
    <view v-if="!archivedTransit && (!archivedNatal || basis?.profileId)" class="actions western-tools">
      <NavLink class="link" :to="pairTarget">双人比较</NavLink>
      <NavLink class="link" :to="advancedTarget">进阶星盘</NavLink>
      <NavLink v-if="!archivedNatal" class="link" :to="destination('charts', 'settings', { ...currentTarget().query, from: 'western' })">西洋排盘设置</NavLink>
    </view>
  </view>
</template>

<style scoped>
.western-workspace { display: grid; grid-template-columns: minmax(0, 1fr); align-items: start; gap: 14px; }
.western-navigation {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  align-self: stretch;
  gap: 6px 10px;
  padding: 8px 12px;
  border-color: #c8a36e71;
  background: #261a32;
}
.western-tabs { display: grid; flex: 1 1 190px; min-width: 0; grid-template-columns: minmax(0, 1fr) minmax(max-content, 1fr) minmax(0, 1fr); gap: 6px; }
.western-content { min-width: 0; }
.western-tools { padding-inline: 8px; }
@media (max-width: 1000px) {
  .western-workspace { grid-template-columns: minmax(0, 1fr); gap: 10px; }
}
@media (max-width:767px) {
  .western-navigation { padding: 6px 8px; }
  .western-workspace.natal-first { display:flex; flex-direction:column; }
  .natal-first .western-content { order:-1; }
}
</style>
