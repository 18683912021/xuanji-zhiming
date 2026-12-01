<script setup lang="ts">
import { computed } from 'vue'
import { angularDistance, astroGlyphs, type AstroAspect, type AstroPlanet } from '../../features/charts/astro'
import { signs } from '../../features/catalog/zodiac'

const props = defineProps<{
  planets: AstroPlanet[]; cusps?: number[]; ascendant?: number | null; midheaven?: number | null; aspects?: AstroAspect[]
  transit?: AstroPlanet[]; highlight?: { first: string; second: string; angle?: number; transit?: boolean }
  selection?: { id: string; moving?: boolean }; selectedHouse?: number
}>()
const emit = defineEmits<{ planet: [id: string, moving: boolean]; house: [index: number] }>()
const center = computed(() => props.ascendant ?? 0)
function point(degree: number, radius: number) {
  const angle = (180 - degree + center.value) * Math.PI / 180
  return [50 + radius * Math.cos(angle), 50 + radius * Math.sin(angle)] as const
}
function place(degree: number, radius: number) {
  const [left, top] = point(degree, radius)
  return { left: left + '%', top: top + '%' }
}
function segment(from: readonly [number, number], to: readonly [number, number]) {
  const dx = to[0] - from[0], dy = to[1] - from[1]
  return { left: from[0] + '%', top: from[1] + '%', width: Math.hypot(dx, dy) + '%',
    transform: 'rotate(' + Math.atan2(dy, dx) + 'rad)' }
}
function positions(items: AstroPlanet[], firstRadius: number, laneWidth: number) {
  const finished: { planet: AstroPlanet; degree: number; lane: number }[] = []
  const sorted = items.filter(item => item.longitude !== null).sort((a,b) => a.longitude! - b.longitude!)
  for (const planet of sorted) {
    const degree = planet.longitude!
    const occupied = finished.filter(item => angularDistance(item.degree, degree) < 9).map(item => item.lane)
    const lane = [0,1,2,3].find(value => !occupied.includes(value)) ?? 3
    finished.push({ planet, degree, lane })
  }
  return finished.map(item => ({ ...item, radius: firstRadius - item.lane * laneWidth }))
}
const natalPoints = computed(() => positions(props.planets, props.transit ? 28 : 34, 5.6))
const movingPoints = computed(() => positions(props.transit || [], 36, 3.2))
const axes = computed(() => [
  { label: '上升', opposite: '下降', value: props.ascendant },
  { label: '天顶', opposite: '天底', value: props.midheaven },
].flatMap(axis => axis.value == null ? [] : [
  { label: axis.label, degree: axis.value }, { label: axis.opposite, degree: axis.value + 180 },
]))
const connections = computed(() => {
  const select = props.highlight
  const aspects: { first: string; second: string; angle?: number }[] = select ? [select] : props.aspects?.slice(0, 26) || []
  return aspects.flatMap(item => {
    const first = (select?.transit ? movingPoints.value : natalPoints.value).find(planet => planet.planet.id === item.first)
    const second = natalPoints.value.find(planet => planet.planet.id === item.second)
    return first && second ? [{ id: item.first + item.second, angle: item.angle, style: segment(point(first.degree, select?.transit ? 30 : 21), point(second.degree, 21)) }] : []
  })
})
</script>

<template>
  <view class="astro-wheel" aria-label="按黄经绘制的星盘">
    <view class="astro-ring rim-ring" /><view class="astro-ring sign-ring" /><view class="astro-ring inner-ring" />
    <view v-if="transit" class="astro-ring transit-ring" />
    <view v-for="tick in 72" :key="'tick' + tick" class="wheel-tick" :class="{ major: tick % 6 === 0 }"
      :style="segment(point(tick * 5, 48), point(tick * 5, tick % 6 === 0 ? 42 : 46))" />
    <view v-for="(cusp,index) in cusps || []" :key="'house' + index" class="house-spoke" :class="{ angular: index % 3 === 0 }"
      :style="segment(point(cusp, 44), point(cusp, 23))" />
    <view v-for="axis in axes" :key="axis.label" class="wheel-axis" :style="segment(point(axis.degree, 42), point(axis.degree, 23))" />
    <text v-for="axis in axes" :key="axis.label" class="wheel-axis-label" :style="place(axis.degree, 39)">{{ axis.label }}</text>
    <button v-for="(cusp, index) in cusps || []" :key="'label' + index" class="wheel-house-label"
      :class="{ selected: selectedHouse === index + 1 }" :aria-pressed="selectedHouse === index + 1"
      :aria-label="'第 ' + (index + 1) + ' 宫'" :style="place(cusp + (((cusps?.[(index + 1) % 12] || 0) - cusp + 360) % 360) / 2, 18)"
      @tap="emit('house', index + 1)" @keydown.enter.prevent="emit('house', index + 1)">{{ index + 1 }}</button>
    <text v-for="(sign,index) in signs" :key="sign.id" class="sign-glyph" :style="place(index * 30 + 15, 44)">{{ sign.glyph.replace(/[\uFE0E\uFE0F]/g,'') + '\uFE0E' }}</text>
    <view v-for="link in connections" :key="link.id" class="aspect-connector" :class="{ highlighted: !!highlight, tense: link.angle === 90 || link.angle === 180, harmonic: link.angle === 60 || link.angle === 120 }" :style="link.style" />
    <view v-for="item in natalPoints" :key="'n' + item.planet.id">
      <text class="point-core" :style="place(item.degree, 22)" />
      <button class="planet-marker" :class="{ selected: (selection?.id === item.planet.id && !selection.moving) || highlight?.second === item.planet.id || (!highlight?.transit && highlight?.first === item.planet.id) }"
        :aria-label="item.planet.name" :aria-pressed="selection?.id === item.planet.id && !selection.moving"
        :style="place(item.degree, item.radius)" @tap="emit('planet', item.planet.id, false)" @keydown.enter.prevent="emit('planet', item.planet.id, false)">
        {{ astroGlyphs[item.planet.id] || item.planet.name }}<text v-if="item.planet.retrograde" class="motion-mark">R</text>
      </button>
    </view>
    <button v-for="item in movingPoints" :key="'t' + item.planet.id" class="planet-marker transit-marker"
      :class="{ selected: (selection?.id === item.planet.id && selection.moving) || (highlight?.transit && highlight.first === item.planet.id) }"
      :aria-label="'行运' + item.planet.name" :aria-pressed="selection?.id === item.planet.id && Boolean(selection.moving)"
      :style="place(item.degree, item.radius)" @tap="emit('planet', item.planet.id, true)" @keydown.enter.prevent="emit('planet', item.planet.id, true)">
      {{ astroGlyphs[item.planet.id] || item.planet.name }}<text v-if="item.planet.retrograde" class="motion-mark">R</text>
    </button>
  </view>
</template>

<style scoped>
.astro-wheel { position:relative; width:100%; max-width:520px; aspect-ratio:1; margin:0 auto; border:1px solid #e2bb7870; border-radius:50%; background:radial-gradient(circle at 42% 24%, #593b6265, #21132dcc 61%, #171021e0); box-shadow:inset 0 0 32px #0a0613b0,0 18px 38px #0a061385; }
.astro-ring { position:absolute; border:1px solid #c39b6570; border-radius:50%; pointer-events:none; }
.rim-ring { inset:2%; }.sign-ring { inset:11%; }.inner-ring { inset:28%; border-color:#82657f; }.transit-ring { inset:13%; border-style:dashed; border-color:#ae92ce; }
.wheel-tick,.house-spoke,.aspect-connector { position:absolute; height:1px; transform-origin:left center; pointer-events:none; }
.wheel-tick { background:#c9a66d80; }.wheel-tick.major { background:#e5bf83; }.house-spoke { background:#8e726b88; }.house-spoke.angular { background:#d3ac75a8; }
.aspect-connector { background:#b497bc44; }.aspect-connector.highlighted { height:2px; background:#f5ce83; box-shadow:0 0 5px #e6b56e; }
.wheel-axis { position:absolute; height:2px; background:#e6b974a8; transform-origin:left center; pointer-events:none; }
.wheel-axis-label,.wheel-house-label { position:absolute; transform:translate(-50%,-50%); font-size:10px; color:#ffe3a3; white-space:nowrap; }
.wheel-axis-label { pointer-events:none; }
.wheel-house-label { display:grid; place-items:center; margin:0; padding:0; width:19px; height:19px; min-height:0; border-radius:50%; background:#2b1c37; line-height:1; }
.aspect-connector.tense { background:repeating-linear-gradient(90deg, #d88487 0 4px, transparent 4px 7px); }
.aspect-connector.harmonic { background:#90bbb272; }
.wheel-house-label.selected { outline: 1px solid #ffe3a4; }
.sign-glyph,.planet-marker,.point-core { position:absolute; transform:translate(-50%,-50%); }
.sign-glyph { color:#eed49c; font:400 clamp(12px,2.6vw,27px)/1 "Times New Roman",serif; pointer-events:none; }
.planet-marker { display:grid; place-items:center; width:31px; height:31px; min-height:0; border-radius:50%; padding:0; margin:0; color:#ffdda0; font:400 17px/1 "Times New Roman",serif; background:#30213c; border:1px solid #bb986bab; box-shadow:0 3px 8px #0f081a9c; }
.planet-marker.transit-marker { color:#e2c8fa; border-color:#a88cc5; background:#39274e; }.planet-marker.selected { border-color:#ffe3a4; color:#fff3d3; box-shadow:0 0 11px #edbc7d90; z-index:3; }
.point-core { width:3px; height:3px; background:#d9b778b0; border-radius:50%; pointer-events:none; }
.motion-mark { position:absolute; right:-1px; bottom:-1px; font:650 8px/1 sans-serif; color:#efafc4; background:#24182d; border-radius:2px; }
@media (max-width: 767px) { .planet-marker { width:25px; height:25px; font-size:15px; } }
</style>
