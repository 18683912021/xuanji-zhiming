<script setup lang="ts">
import { computed, ref } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import { angularDistance, aspectGlyphs, astroGlyphs, degreeText, houseSystems, type AstroAspect, type AstroPlanet, type NatalResult } from '../../features/charts/astro'
import { aspectReading, planetSubjects } from './astroKnowledge'
import { signById } from '../../features/catalog/zodiac'
import { houses } from '../../features/divination/content'
import AstroTermNotes from './AstroTermNotes.vue'

const props = defineProps<{ chart: NatalResult; pane: string; selection?: string; focus?: string; focusedHouse?: number;
  evidenceLabel?: string; aspectText?: boolean }>()
const emit = defineEmits<{ inspect: [id: string]; mark: [aspect?: AstroAspect]; house: [index: number] }>()
const opened = ref<AstroAspect>()
const planet = computed(() => props.chart.planets.find(item => item.id === props.selection))
const labels = computed(() => Object.fromEntries(props.chart.planets.map(body => [body.id, body.name])))
const houseSystem = computed(() => houseSystems.find(item => item.value === props.chart.house_system)?.label)
function positionLabel(body: AstroPlanet) {
  if (body.range) {
    const range = body.range
    return degreeText(range.from, 3) + ' 至 ' + degreeText(range.to, 3) + (range.wraps_zero ? '（跨 0°）' : '')
  }
  return body.longitude !== null ? degreeText(body.longitude, 3) : '—'
}
function signLabel(body: AstroPlanet) {
  return body.range ? body.range.signs.map(id => signById(id).name).join(' / ') : body.sign ? signById(body.sign).name : '—'
}
function motion(body: AstroPlanet) {
  if (body.range) return { direct: '顺行', retrograde: '逆行', variable: '日内转向' }[body.range.motion]
  return body.retrograde == null ? '—' : body.retrograde ? '逆行' : '顺行'
}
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
  <view v-if="pane !== 'evidence'" class="stack natal-details">
    <template v-if="pane !== 'meaning'">
      <text class="panel-head">星体位置</text>
      <scroll-view scroll-x class="natal-table" aria-label="星体位置表">
        <view class="natal-grid asteroid-head"><text>星体</text><text>星座</text><text>{{ chart.time_precision === 'symbolic' ? '黄经' : '地心黄经' }}</text><text>宫位</text><text>状态</text></view>
        <button v-for="body in chart.planets" :key="body.id" class="natal-grid natal-row" :class="{ 'selected-row': (focus || selection) === body.id }"
          :aria-pressed="(focus || selection) === body.id" @tap="emit('inspect', body.id)">
          <text>{{ astroGlyphs[body.id] }} {{ body.name }}</text><text>{{ signLabel(body) }}</text><text>{{ positionLabel(body) }}</text><text>{{ body.house || '—' }}</text><text>{{ motion(body) }}</text>
        </button>
      </scroll-view>
      <template v-if="chart.cusps.length">
        <text class="panel-head">宫头 · {{ houseSystem }}</text>
        <view class="cusp-grid">
          <button v-for="(cusp, i) in chart.cusps" :key="i" class="cusp-item" :class="{ 'selected-row': focusedHouse === i + 1 }"
            :aria-pressed="focusedHouse === i + 1" @tap="emit('house', i + 1)"><text class="muted small">第 {{ i + 1 }} 宫</text><text>{{ degreeText(cusp, 3) }}</text></button>
        </view>
      </template>
      <template v-if="chart.mode !== 'date' && chart.aspects.length">
        <text class="panel-head">主要相位</text>
        <button v-for="item in chart.aspects" :key="item.first + item.second" class="row-link aspect-row" @tap="inspectAspect(item)">
          <text>{{ aspectGlyphs[item.angle] }} {{ labels[item.first] }} · {{ aspectText === false ? item.angle + '°' : item.name }} · {{ labels[item.second] }}</text>
          <text class="muted small">偏差 {{ item.orb.toFixed(2) }}°</text>
        </button>
      </template>
    </template>
    <template v-else>
      <text class="panel-head">盘面解读</text>
      <text class="muted small">星历数据提供位置与角度，解读沿用传统占星的象征含义。</text>
      <button v-for="body in chart.planets" :key="body.id" class="row-link aspect-row" @tap="emit('inspect', body.id)">
        <text>{{ body.name }} · {{ planetSubjects[body.id] }}</text><text class="gold small">查看依据</text>
      </button>
    </template>
  </view>

  <DetailDialog v-if="planet" :title="planet.name + '的位置与解读'" :category="evidenceLabel || '本命盘证据'" return-label="返回盘面"
    @close="emit('inspect', '')">
    <view class="stack">
      <text class="gold">{{ chart.time_precision === 'symbolic' ? '计算数据' : '星历数据' }}</text>
      <text>{{ signLabel(planet) }} · {{ positionLabel(planet) }} · {{ motion(planet) }}</text>
      <text v-if="planet.house">第 {{ planet.house }} 宫 · {{ houseSystem }}</text>
      <text v-if="planet.speed != null">黄经速度 {{ planet.speed.toFixed(6) }}° / 日</text>
      <text class="muted small">{{ chart.ephemeris_version || '历史星历快照' }} · {{ chart.timezone || '见原始档案' }}</text>
      <text class="gold">传统解读</text>
      <text v-if="planet.house">{{ planet.name }}常用来观察{{ planetSubjects[planet.id] }}。第 {{ planet.house }} 宫关联{{ houses[planet.house - 1] }}，可以回想这个领域中的一个具体例子。</text>
      <text v-else>{{ planet.name }}常用来观察{{ planetSubjects[planet.id] }}。<text v-if="planet.range">日期盘保留当日可能范围。</text></text>
      <AstroTermNotes :key="planet.id" :terms="[planet.id, planet.house ? 'house:' + planet.house : undefined, chart.zodiac, chart.house_system]" />
    </view>
  </DetailDialog>

  <DetailDialog v-if="opened" :title="labels[opened.first] + '与' + labels[opened.second] + ' · ' + opened.name"
    category="相位证据" return-label="返回相位表" @close="inspectAspect()">
    <view class="stack">
      <text class="gold">标准角度 {{ opened.angle }}° · 实测角距 {{ separation(opened).toFixed(4) }}°</text>
      <text>偏差 {{ opened.orb.toFixed(4) }}°<text v-if="chart.orb != null"> · 所设容许度 {{ chart.orb }}°</text></text>
      <text class="muted small">角距取两星体黄经之间的较短圆弧。</text>
      <text>{{ aspectReading(opened.angle) }}</text>
      <AstroTermNotes :key="opened.first + opened.second" :terms="['aspect:' + opened.angle, opened.first, opened.second]" />
    </view>
  </DetailDialog>
</template>

<style scoped>
.natal-table { width: 100%; }
.natal-grid { display:grid; min-width:290px; grid-template-columns:minmax(51px,.95fr) minmax(45px,.8fr) minmax(67px,1.27fr) 30px 33px; gap:7px; width:100%; text-align:left; padding:9px 4px; font-size:13px; margin:0; border-radius:0; }
.asteroid-head { background:#2f223b; color:#f4db9e; font-weight:700; }
.natal-row { min-height:43px; border-bottom:1px solid #80628852; background:transparent; color:inherit; line-height:1.5; }
.natal-row:hover { background:#a4826525; }
.natal-row.selected-row { background:#a4826535; color:#ffe1aa; }
.aspect-row { display:flex; align-items:center; justify-content:space-between; width:100%; min-height:44px; padding:9px 10px; text-align:left; gap:8px; margin:0; font-size:14px; line-height:1.45; color:#f0eaf6; background:#271a33; border:1px solid #9b748438; border-radius:7px; }
.aspect-row:hover { background:#3c2946; border-color:#c7a16983; }
.cusp-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:6px; }
.cusp-item { display:grid; margin:0; line-height:1.45; color:inherit; background:#251932; padding:5px; border:1px solid #987b613e; border-radius:5px; }
@media (max-width:767px) { .natal-grid { min-width:372px; } }
</style>
