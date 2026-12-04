<script setup lang="ts">
import InterpretationPanel from './InterpretationPanel.vue'
import type { Reading } from './records'
import { computed, ref } from 'vue'
import NavLink from '../../components/NavLink.vue'
import { account, updateAccount } from '../account/state'
import { apiMessage, identity, live } from '../../shared/api'
import { confirmAction, destination, go } from '../../shared/navigation'
import { personalityCatalog, syncPersonality, type PersonalityResult } from './personality'
import PersonalityTypeDetail from './PersonalityTypeDetail.vue'

const props = defineProps<{ value: PersonalityResult; readingId?: string; online?: boolean; example?: boolean }>()
const record = computed<Reading>(() => ({
  id: props.readingId || (props.example ? 'example:preference' : 'local:current-preference'), kind: 'mbti',
  title: '四维偏好', summary: props.value.pattern, topic: '', sections: [], version: props.value.version,
  personality: props.value, online: props.online, saved: false, date: '', createdAt: '', note: '',
}))
const expanded = ref(false)
const axisId = ref('')
const inspected = ref('')
const pending = ref(false)
const message = ref('')
const failed = ref(false)
const strongest = computed(() => props.value.axes.filter(axis => axis.preference !== 'X' && !axis.near_midline)
  .map(axis => axis.preference === axis.left ? axis.left_label : axis.right_label))
const near = computed(() => props.value.axes.filter(axis => axis.near_midline || axis.preference === 'X').map(axis => axis.name))
const percent = (score: number, total: number) => total ? Math.round(score / total * 1000) / 10 : 0
const axisColors: Record<string, [string, string]> = {
  energy: ['#ceb291', '#a798ba'],
  information: ['#b7c4a3', '#a4a5c5'],
  decision: ['#c7a0a5', '#b9b1cd'],
  pace: ['#c5ba90', '#9cb4bc'],
}

function sync() {
  if (!props.readingId || pending.value || props.value.pattern.includes('X') || (props.value.profileRelation && props.value.profileRelation !== '本人')) return
  if ((props.online && (!identity.value || identity.value.is_guest)) || (!live && !account.state.value)) {
    const query = (getCurrentPages().at(-1) as { options?: Record<string, string> } | undefined)?.options
    return void go(destination('login', undefined, { nextView: 'result', id: props.readingId,
      from: query?.from, origin: query?.origin, topic: query?.topic }))
  }
  confirmAction('写入个人资料', '只写入四字母类型，设为仅自己可见。可在个人资料中另行开启公开展示。', async () => {
    pending.value = true
    message.value = ''
    failed.value = false
    try {
      if (props.online) await syncPersonality(props.readingId!)
      else if (!await updateAccount({ mbti: props.value.pattern, publicMbti: false })) return
      message.value = '已写入个人资料，仅自己可见。'
    } catch (cause) { failed.value = true; message.value = apiMessage(cause) }
    finally { pending.value = false }
  })
}
</script>

<template>
  <view class="stack preference-results">
    <view class="preference-heading">
      <text class="field-label">{{ example ? '示例结果 · 合成答卷' : '本次四维偏好' }}</text>
      <text v-if="value.profileName" class="muted">作答档案 · {{ value.profileName }}</text>
      <text class="preference-pattern">{{ value.pattern }}</text>
      <text v-if="value.pattern.includes('X')" class="muted">X 表示该维两侧并列，本次结果保留并列。</text>
      <text v-if="example" class="muted small">用一组示例答案展示分数、并列和计分依据。</text>
      <text v-if="!value.pattern.includes('X')" class="gold">{{ personalityCatalog.types[value.pattern]?.title }}</text>
      <text v-if="strongest.length" class="preference-plain">这次选择较集中在「{{ strongest.join('」「') }}」。</text>
      <text v-if="near.length" class="muted">接近分界的维度有{{ near.join('、') }}，可以对照两个方向的描述。</text>
    </view>
    <view v-for="axis in value.axes" :key="axis.id" class="stack preference-axis">
      <view class="preference-row">
        <text>{{ axis.symbol }} · {{ axis.name }}</text>
        <text class="muted small">{{ axis.preference === 'X' ? '并列' : axis.near_midline ? '接近中线' : '偏向 ' + axis.preference }} · 0–{{ axis.total }} 分</text>
      </view>
      <view class="preference-meter" aria-hidden="true">
        <view class="left-pole" :style="{ width: axis.left_score / axis.total * 100 + '%', backgroundColor: axisColors[axis.id]?.[0] }" />
        <view class="right-pole" :style="{ width: axis.right_score / axis.total * 100 + '%', backgroundColor: axisColors[axis.id]?.[1] }" />
      </view>
      <view class="preference-row pole-labels">
        <view class="preference-pole"><text>{{ axis.left_label }}</text><text>{{ axis.left_score }}/{{ axis.total }} · {{ percent(axis.left_score, axis.total) }}%</text></view>
        <view class="preference-pole"><text>{{ axis.right_label }}</text><text>{{ axis.right_score }}/{{ axis.total }} · {{ percent(axis.right_score, axis.total) }}%</text></view>
      </view>
      <button class="link preference-axis-detail" :aria-expanded="axisId === axis.id"
        @tap="axisId = axisId === axis.id ? '' : axis.id">{{ axisId === axis.id ? '收起' : '查看' }}{{ axis.name }}计分依据</button>
      <view v-if="axisId === axis.id" class="stack">
        <view v-for="item in value.review.filter(row => row.axis === axis.id)" :key="item.id" class="stack preference-audit">
          <text>{{ item.prompt }}</text><text class="gold">已选 · {{ item.options[item.answer] }}</text>
          <text class="muted small">{{ item.award }} 侧 +{{ item.weight }} 分 · {{ item.reverse ? '反向排列' : '正向排列' }}</text>
        </view>
      </view>
    </view>
    <InterpretationPanel :reading="record" :example="example" :title="example ? '这份示例答卷怎么看' : '这次答题怎么看'" label="从日常习惯看这份答卷" />
    <text class="muted small">百分比为本次该侧得分占该维总分的比例。题库 {{ value.version }}。两侧分差在 {{ value.near_margin }} 分以内标为接近分界。</text>
    <view class="stack">
      <text class="field-label">{{ value.candidates.length > 1 ? '可对照的类型' : '查看对应类型' }}</text>
      <view class="chips">
        <button v-for="code in value.candidates" :key="code" class="chip preference-type" role="button" tabindex="0"
          @tap="inspected = code" @keydown.enter.prevent="inspected = code" @keydown.space.prevent="inspected = code">{{ code }}</button>
      </view>
    </view>
    <view class="actions">
      <button class="btn preference-evidence" role="button" tabindex="0" :aria-expanded="expanded"
        @tap="expanded = !expanded" @keydown.enter.prevent="expanded = !expanded">{{ expanded ? '收起原题与计分' : '查看原题与计分' }}</button>
      <NavLink class="btn" :to="destination('divination', 'mbti', { mode: 'atlas' })">16 型图鉴</NavLink>
      <button v-if="readingId && (!live || online) && !value.pattern.includes('X') && (!value.profileRelation || value.profileRelation === '本人')" class="btn preference-sync"
        :disabled="pending" @tap="sync">写入私人资料</button>
    </view>
    <text v-if="message" class="small" :class="failed ? 'error' : 'gold'" role="status">{{ message }}</text>
    <NavLink v-if="live && message && !failed" class="link" :to="destination('social', 'profile-edit')">设置公开四维类型</NavLink>
    <view v-if="expanded" class="stack">
      <view v-for="(item, index) in value.review" :key="item.id" class="stack preference-audit">
        <text>{{ index + 1 }}. {{ item.prompt }}</text>
        <text v-for="(label, choice) in item.options" :key="choice" :class="choice === item.answer ? 'gold' : 'muted'">
          {{ choice === item.answer ? '已选 · ' : '' }}{{ label }}
        </text>
        <text class="muted small">{{ item.award }} 侧 +{{ item.weight }} 分 · {{ item.reverse ? '反向排列' : '正向排列' }}</text>
      </view>
    </view>
    <PersonalityTypeDetail v-if="inspected" :code="inspected" @close="inspected = ''" />
  </view>
</template>

<style scoped>
.preference-heading { display: grid; gap: 5px; justify-items: start; }
.preference-pattern { font: 46px/1 var(--font-title, serif); color: #f0ce9a; letter-spacing: .1em; }
.preference-axis { gap: 6px; }
.preference-plain { font-size: 17px; line-height: 1.5; }
.preference-row { display: flex; justify-content: space-between; gap: 10px; }
.pole-labels { font-size: 12px; color: var(--muted); }
.preference-pole { display: grid; gap: 2px; }
.preference-pole:last-child { text-align: right; }
.preference-meter { position: relative; display: flex; overflow: hidden; height: 10px; border-radius: 10px; }
.preference-meter::after { content:''; position:absolute; top:0; bottom:0; left:50%; border-left:1px solid #faf5e5; }
.left-pole { background: #e2b87d; }.right-pole { background: #9e78bf; }
.preference-audit { gap: 5px; padding: 12px 0; border-top: 1px solid #c49c6344; }
</style>
