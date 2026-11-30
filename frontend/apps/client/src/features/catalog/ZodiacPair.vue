<script setup lang="ts">
import { computed, ref } from 'vue'
import SelectField from '../../components/SelectField.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import ZodiacBadge from './ZodiacBadge.vue'
import { pairEditorialVersion, signById, signs, zodiacPair } from './zodiac'

const props = defineProps<{ initial?: string }>()
const first = ref(signById(props.initial).id)
const second = ref('libra')
const compared = ref(false)
const evidence = ref(false)
const a = computed(() => signById(first.value))
const b = computed(() => signById(second.value))
const options = computed(() => signs.map(({ id, name }) => ({ value: id, label: name })))
const result = computed(() => zodiacPair(a.value, b.value))

function swap() {
  const previous = first.value
  first.value = second.value
  second.value = previous
}
</script>

<template>
  <view class="stack">
    <view class="panel stack">
      <view class="pair-inputs">
        <view class="pair-input">
          <ZodiacBadge :sign="a" />
          <SelectField v-model="first" label="第一位星座" :options="options" />
        </view>
        <view class="pair-input">
          <ZodiacBadge :sign="b" />
          <SelectField v-model="second" label="第二位星座" :options="options" />
        </view>
      </view>
      <view class="actions">
        <button class="btn primary" @tap="compared = true">查看配对</button>
        <button class="btn" @tap="swap">互换双方</button>
      </view>
    </view>
    <template v-if="compared">
      <view class="panel stack">
        <text class="panel-head">{{ a.name }} × {{ b.name }}</text>
        <text>{{ result.theme }}</text>
        <view class="notice stack"><text class="gold small">可以试一次</text><text>{{ result.action }}</text></view>
        <button class="link pair-evidence" aria-haspopup="dialog" @tap="evidence = true">查看共同点、差异与依据</button>
      </view>
      <view class="pair-perspectives">
        <view v-for="(sign, index) in [a, b]" :key="index" class="panel stack">
          <text class="panel-head">{{ index === 0 ? '第一位' : '第二位' }} · {{ sign.name }}</text>
          <text class="muted small">{{ sign.element }}象 · {{ sign.quality }}</text>
          <text>{{ sign.relationship }}</text>
        </view>
      </view>
    </template>
    <DetailDialog v-if="evidence" title="配对依据" category="传统星座编辑参考" return-label="返回配对" @close="evidence = false">
      <view class="stack">
        <text class="gold">{{ result.name }} · {{ result.angle }}°</text>
        <text>用十二星座在回归黄道上每段 30° 的起点计算最短角距，用来讨论星座之间的象征关系。</text>
        <text>{{ result.sameElement ? '共同元素 · ' + a.element + '象' : '元素差异 · ' + a.name + a.element + '象、' + b.name + b.element + '象' }}</text>
        <text>{{ result.sameQuality ? '共同属性 · ' + a.quality : '属性差异 · ' + a.name + ' ' + a.quality + '、' + b.name + ' ' + b.quality }}</text>
        <text class="muted small">玄机知命星座配对编辑规则 · {{ pairEditorialVersion }}。个人星体相位以实际星盘为准。</text>
      </view>
    </DetailDialog>
  </view>
</template>
<style scoped>
.pair-inputs, .pair-perspectives { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.pair-input { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 14px; align-items: center; }
.pair-evidence { justify-self: start; text-align: left; }
@media (max-width: 767px) {
  .pair-inputs, .pair-perspectives { grid-template-columns: minmax(0, 1fr); }
  .pair-input { padding: 4px 0; }
}
</style>
