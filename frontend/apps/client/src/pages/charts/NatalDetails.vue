<script setup lang="ts">
import { timeZoneLabel } from '../../shared/beijingTime'
import { usePageAnchor } from '../../shared/listViewport'
import ScrollRegion from '../../components/ScrollRegion.vue'
import { computed, nextTick, ref, watch, type ComponentPublicInstance } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import { angularDistance, aspectGlyphs, astroGlyphs, degreeText, houseSystems, type AstroAspect, type NatalResult } from '../../features/charts/astro'
import { aspectReading, planetSubjects } from './astroKnowledge'
import { motion, planetPosition, positionLabel, signLabel, type NatalTable } from '../../features/charts/natal'
import { houses } from '../../features/divination/content'
import AstroTermNotes from './AstroTermNotes.vue'

const props = defineProps<{ chart: NatalResult; pane: string; selection?: string; focus?: string; focusedHouse?: number;
  evidenceLabel?: string; aspectText?: boolean; table?: NatalTable; context?: string; emptyHouses?: string }>()
const emit = defineEmits<{ inspect: [id: string]; mark: [aspect?: AstroAspect]; house: [index: number]; locate: [id: string] }>()
const opened = ref<AstroAspect>()
const content = ref<ComponentPublicInstance>()
const anchor = usePageAnchor()
async function revealPlanet(id: string) {
  if (!props.chart.planets.some(body => body.id === id)) return
  await nextTick()
  // #ifdef H5
  const root = content.value?.$el as HTMLElement | undefined
  const row = root?.querySelector<HTMLElement>('#natal-planet-' + CSS.escape(id))
  row?.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'instant' })
  // #endif
  // #ifdef MP-WEIXIN
  anchor('#natal-planet-' + id, Math.min(280, uni.getWindowInfo().windowHeight / 3))
  // #endif
}
defineExpose({ revealPlanet })
const planet = computed(() => props.chart.planets.find(item => item.id === props.selection))
const labels = computed(() => Object.fromEntries(props.chart.planets.map(body => [body.id, body.name])))
const houseSystem = computed(() => houseSystems.find(item => item.value === props.chart.house_system)?.label)
const observations = computed(() => props.table
  ? ['sun', 'moon', 'venus'].flatMap(id => props.chart.planets.filter(body => body.id === id))
  : props.chart.planets)
watch(() => props.chart, () => { opened.value = undefined })
function separation(item: AstroAspect) {
  const first = props.chart.planets.find(body => body.id === item.first)?.longitude
  const second = props.chart.planets.find(body => body.id === item.second)?.longitude
  return item.separation ?? (first != null && second != null ? angularDistance(first, second) : item.angle)
}
function inspectAspect(item?: AstroAspect) {
  opened.value = item
  emit('mark', item)
}
</script>

<template>
  <view v-if="pane !== 'evidence'" ref="content" class="stack natal-details">
    <template v-if="pane !== 'meaning'">
      <template v-if="!table || table === 'planets'">
      <text class="panel-head">星体位置</text>
      <text v-if="chart.mode === 'date'" class="muted small">黄经为出生当天的范围。精确时刻和地点决定落宫。</text>
      <ScrollRegion axis="x" class="natal-table" label="星体位置表">
        <view class="natal-grid asteroid-head"><text class="first-cell">星体</text><text>星座</text><text>{{ chart.time_precision === 'symbolic' ? '黄经' : '地心黄经' }}</text><text>宫位</text><text>状态</text></view>
        <button v-for="body in chart.planets" :key="body.id" class="natal-grid natal-row" :id="table ? 'natal-planet-' + body.id : undefined" :data-planet="body.id" :class="{ 'selected-row': (focus || selection) === body.id }"
          :aria-pressed="(focus || selection) === body.id" @tap="emit('inspect', body.id)">
          <text class="first-cell">{{ astroGlyphs[body.id] }} {{ body.name }}</text><text>{{ signLabel(body) }}</text><text>{{ positionLabel(body) }}</text><text>{{ body.house || '—' }}</text><text>{{ motion(body) }}</text>
        </button>
      </ScrollRegion>
      </template>
      <template v-if="(!table || table === 'houses') && chart.cusps.length">
        <text class="panel-head">宫头 · {{ houseSystem }}</text>
        <view class="cusp-grid">
          <button v-for="(cusp, i) in chart.cusps" :key="i" class="cusp-item" :class="{ 'selected-row': focusedHouse === i + 1 }"
            :aria-pressed="focusedHouse === i + 1" @tap="emit('house', i + 1)"><text class="first-cell muted small">第 {{ i + 1 }} 宫</text><text>{{ degreeText(cusp, 3) }}</text></button>
        </view>
      </template>
      <text v-else-if="table === 'houses'" class="notice">{{ emptyHouses || '宫头、上升与天顶需要出生时刻和经纬度。' }}</text>
      <template v-if="(!table || table === 'aspects') && chart.mode !== 'date' && chart.aspects.length">
        <text class="panel-head">主要相位</text>
        <button v-for="item in chart.aspects" :key="item.first + item.second" class="row-link aspect-row" @tap="inspectAspect(item)">
          <text>{{ aspectGlyphs[item.angle] }} {{ labels[item.first] }} · {{ aspectText === false ? item.angle + '°' : item.name }} · {{ labels[item.second] }}</text>
          <text class="muted small">偏差 {{ item.orb.toFixed(2) }}°</text>
        </button>
      </template>
      <text v-else-if="table === 'aspects'" class="notice">{{ chart.mode === 'date' ? '时刻未知，日期盘只展示星体日内范围。' : '当前容许度内没有主要相位。' }}</text>
    </template>
    <template v-else>
      <text class="panel-head">盘面解读</text>
      <text class="muted small">星历数据提供位置与角度，解读沿用传统占星的象征含义。</text>
      <button v-for="body in observations" :key="body.id" class="row-link aspect-row observation" :data-planet="body.id" @tap="emit('inspect', body.id)">
        <view class="stack"><text>{{ body.name }} · {{ planetSubjects[body.id] }}</text><text v-if="table" class="muted small">{{ planetPosition(body) }}</text></view><text class="gold small">查看依据</text>
      </button>
    </template>
  </view>

  <DetailDialog v-if="planet" :title="planet.name + '的位置与解读'" :category="evidenceLabel || '本命盘证据'" return-label="返回盘面"
    @close="emit('inspect', '')">
    <view class="stack">
      <text class="gold">{{ chart.time_precision === 'symbolic' ? '计算数据' : '星历数据' }}</text>
      <text class="planet-evidence" :data-planet="planet.id">{{ planetPosition(planet) }}</text>
      <text v-if="planet.house">第 {{ planet.house }} 宫 · {{ houseSystem }}</text>
      <text v-if="planet.speed != null">黄经速度 {{ planet.speed.toFixed(6) }}° / 日</text>
      <text class="muted small">星体位置按出生资料计算 · {{ timeZoneLabel(chart.timezone) || '时区见原始档案' }}</text>
      <text class="gold">传统解读</text>
      <text v-if="planet.house">{{ planet.name }}常用来观察{{ planetSubjects[planet.id] }}。第 {{ planet.house }} 宫关联{{ houses[planet.house - 1] }}，可以回想这个领域中的一个具体例子。</text>
      <text v-else>{{ planet.name }}常用来观察{{ planetSubjects[planet.id] }}。<text v-if="planet.range">日期盘保留当日可能范围。</text></text>
      <button v-if="context && planet.longitude != null" class="btn locate-planet" @tap="emit('locate', planet.id)">在盘面定位{{ planet.name }}</button>
      <AstroTermNotes :key="planet.id" :context="context ? context + ' · ' + planetPosition(planet) : undefined" :terms="[planet.id, planet.house ? 'house:' + planet.house : undefined, chart.zodiac, chart.house_system]" />
    </view>
  </DetailDialog>

  <DetailDialog v-if="opened" :title="labels[opened.first] + '与' + labels[opened.second] + ' · ' + opened.name"
    category="相位证据" return-label="返回相位表" @close="inspectAspect()">
    <view class="stack">
      <text class="gold">标准角度 {{ opened.angle }}° · 实测角距 {{ separation(opened).toFixed(4) }}°</text>
      <text>偏差 {{ opened.orb.toFixed(4) }}°<text v-if="chart.orb != null"> · 所设容许度 {{ chart.orb }}°</text></text>
      <text class="muted small">角距取两星体黄经之间的较短圆弧。</text>
      <text>{{ aspectReading(opened.angle) }}</text>
      <AstroTermNotes :key="opened.first + opened.second" :context="context ? context + ' · ' + labels[opened.first] + '与' + labels[opened.second] + ' · ' + opened.name + ' · ' + separation(opened).toFixed(4) + '°' : undefined" :terms="['aspect:' + opened.angle, opened.first, opened.second]" />
    </view>
  </DetailDialog>
</template>

<style scoped>
.natal-table { width: 100%; }
.natal-grid { display:grid; min-width:max(290px, 21em); grid-template-columns:minmax(3.65em,.95fr) minmax(3.2em,.8fr) minmax(4.8em,1.27fr) 2.15em 2.36em; gap:7px; width:100%; text-align:left; padding:9px 4px; font-size:var(--dense-type); margin:0; border-radius:0; }
.asteroid-head { background:#2f223b; color:#f4db9e; font-weight:700; }
.natal-grid > .first-cell { position:sticky; left:0; z-index:1; align-self:stretch; background:var(--reading-surface); }
.asteroid-head > .first-cell { background:#2f223b; }
.selected-row > .first-cell { background:#382b38; }
.natal-row { overflow:visible; min-height:44px; border-bottom:1px solid #80628852; background:transparent; color:inherit; line-height:1.5; }
.natal-row:hover { background:#a4826525; }
.natal-row.selected-row { background:#a4826535; color:#ffe1aa; }
.aspect-row { display:flex; align-items:center; justify-content:space-between; width:100%; min-height:44px; padding:9px 10px; text-align:left; gap:8px; margin:0; font-size:var(--dense-type); line-height:1.45; color:#f0eaf6; background:#271a33; border:1px solid #9b748438; border-radius:7px; }
.aspect-row:hover { background:#3c2946; border-color:#c7a16983; }
.cusp-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:6px; }
.cusp-item { display:grid; margin:0; line-height:1.45; color:inherit; background:#251932; padding:5px; border:1px solid #987b613e; border-radius:5px; }
@media (max-width:767px) { .natal-grid { min-width:max(372px, 24em); } }
</style>
