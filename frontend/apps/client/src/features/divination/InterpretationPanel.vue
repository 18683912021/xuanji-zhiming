<script setup lang="ts">
import { readingSource, readableFacts, readingScope, readingScene } from '../../shared/readingText'
import { computed, ref, shallowRef, watch } from 'vue'
import { beijingStamp } from '../../shared/beijingTime'
import DetailDialog from '../../components/DetailDialog.vue'
import { api, apiMessage, ApiError, identity, live } from '../../shared/api'
import QuestionSituation from './QuestionSituation.vue'
import { localInterpretation, readInterpretation, type Interpretation, type Part } from './interpretation'
import type { Reading } from './records'
import type { Situation } from './situation'

const props = defineProps<{ reading?: Reading; document?: Interpretation; label?: string; buttonOnly?: boolean; example?: boolean; title?: string }>()
const base = computed(() => props.document || (props.reading && localInterpretation(props.reading, props.example)))
const first = computed(() => props.reading?.preview || base.value)
const opened = ref(false), loading = ref(false), editing = ref(false)
const loaded = shallowRef<Interpretation>(), inspected = ref<Part>()
const showMetadata = ref(false)
const revision = ref<Situation>({}), error = ref('')
const facts = computed(() => readableFacts(inspected.value?.evidence_ids.flatMap(id => loaded.value?.facts.find(f => f.id === id) || []) || []))
let request = 0
function close() { request++; opened.value = false; loaded.value = undefined; inspected.value = undefined; showMetadata.value = false; editing.value = false; error.value = ''; loading.value = false }
watch([() => props.reading?.id, () => props.document?.reading_id, () => identity.value?.id], close)

async function open(context?: Situation) {
  if (loading.value) return
  const seq = ++request
  opened.value = true; editing.value = false; loading.value = true; error.value = ''
  try {
    let value = base.value
    if (props.example && live && ['example:star','example:liuyao'].includes(props.reading?.id || ''))
      value = await api<Interpretation>('/readings/examples/' + props.reading!.id.slice(8) + '/interpretation')
    else if (props.reading?.online) value = await readInterpretation(props.reading, context)
    if (seq === request) loaded.value = value
  } catch (cause) {
    if (seq !== request) return
    const restricted = cause instanceof ApiError && [401, 403, 404].includes(cause.status)
    loaded.value = restricted ? undefined : base.value
    error.value = restricted ? apiMessage(cause) : '在线解读暂不可用，当前可回看已保存的内容。'
  } finally { if (seq === request) loading.value = false }
}
</script>
<template>
  <view v-if="first" class="deep-entry stack">
    <template v-if="!buttonOnly">
      <text class="gold small">{{ title || '这次怎么看' }}</text><text class="deep-meaning">{{ first.summary }}</text>
      <text class="deep-step"><text class="gold">可以先做的一步　</text>{{ first.action }}</text>
    </template>
    <view class="actions">
      <slot name="actions" />
      <button class="btn deep-trigger" aria-haspopup="dialog" @tap="open()">{{ label || '结合我的问题深入看' }}</button>
    </view>
    <DetailDialog v-if="opened" :title="label || '结合我的问题深入看'" :category="readingScope(base?.scope)" return-label="返回原结果" @close="close">
      <view class="stack">
        <text v-if="loading" role="status">正在读取这份解读…</text>
        <view v-if="error" class="stack"><text class="notice" role="status">{{ error }}</text><button class="link" @tap="open()">重试</button></view>
        <template v-if="loaded && !loading">
          <view class="stack">
            <text class="gold small">这件事可以先怎么做</text>
            <text class="deep-meaning">{{ loaded.action }}</text>
          </view>
          <text v-if="loaded.notice" class="notice">{{ loaded.notice }}</text>
          <view v-for="part in loaded.sections" :key="part.id" class="deep-section stack">
            <text class="panel-head">{{ part.title }}</text><text selectable>{{ part.meaning }}</text>
            <text v-if="part.scene">{{ readingScene(part) }}</text><text v-if="part.action" class="deep-step">{{ part.action }}</text>
            <button class="link deep-why" :aria-label="'为什么这样读 · ' + part.title" aria-haspopup="dialog" @tap="inspected = part">为什么这样读</button>
          </view>
          <button class="link deep-why" :aria-expanded="showMetadata" @tap="showMetadata = !showMetadata">排盘资料</button>
          <view v-if="showMetadata" class="muted small">{{ readingScope(loaded.scope) }}<text v-if="loaded.created_at"> · 解读时间 {{ beijingStamp(loaded.created_at, true) }}（北京时间）</text></view>
          <template v-if="reading?.online && ['tarot','liuyao'].includes(reading.kind)">
            <button v-if="!editing" class="link" @tap="revision = { ...loaded.context }; editing = true">换个情境再看</button>
            <view v-else class="stack"><QuestionSituation v-model="revision" /><button class="btn" @tap="open(revision)">按此情境另存解读</button></view>
          </template>
          <slot name="evidence" />
        </template>
      </view>
    </DetailDialog>
    <DetailDialog v-if="inspected" :title="inspected.title" category="为什么这样读" return-label="返回这条解释" @close="inspected = undefined">
      <view class="stack">
        <view v-for="f in facts" :key="f.id" class="deep-fact stack"><text class="gold">{{ f.label }}</text>
          <text selectable>{{ f.value }}</text><text v-if="f.rule">{{ f.rule }}</text>
          <text v-if="showMetadata" class="muted small">{{ f.kind }}</text></view>
        <text v-if="!facts.length" class="muted small">这条解读保留了原文，当时没有逐项记录依据。</text>
        <text v-for="s in loaded?.sources" :key="s.name" class="muted small">{{ readingSource(s.name) }} · {{ s.scope }}</text>
      </view>
    </DetailDialog>
  </view>
</template>
<style scoped>
.deep-entry { min-width:0; gap:9px; }
.deep-meaning { font:600 clamp(calc(1.125 * var(--reader-unit)),2vw,calc(1.5 * var(--reader-unit)))/1.55 var(--serif); color:#f6e6c9; }
.deep-step,.deep-fact { padding:8px 12px; border-left:2px solid #a98555; line-height:1.6; }
.deep-trigger,.deep-why { font-size:var(--reader-label); justify-self:start; min-height: var(--control-height); }
.deep-section { padding:12px 0; border-bottom:1px solid #ad92613b; line-height:1.65; }
.deep-fact { overflow-wrap:anywhere; white-space:pre-wrap; }
</style>
