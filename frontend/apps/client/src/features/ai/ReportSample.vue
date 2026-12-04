<script setup lang="ts">
import InterpretationPanel from '../divination/InterpretationPanel.vue'
import { reportInterpretation } from '../divination/interpretation'
import { computed, ref } from 'vue'
import DetailDialog from '../../components/DetailDialog.vue'
import { displayDate } from '../../shared/storage'
import ReportChapters from './ReportChapters.vue'
import type { loadReportExample } from './reports'

const props = defineProps<{ example: Awaited<ReturnType<typeof loadReportExample>>; participation?: string; generationLink?: boolean }>()
const emit = defineEmits<{ conditions: [] }>()
const expanded = ref(false)
const evidenceOpen = ref(false)
const opening = computed(() => props.example.sections[0])
const action = computed(() => props.example.source.next_action
  || props.example.sections.find(part => ['这件事可以怎么做', '下一步'].includes(part.title))?.content)
const chapters = computed(() => props.example.sections.slice(1).filter(part => part.content !== action.value))
</script>

<template>
  <view class="stack report-sample">
    <view class="panel reading-panel stack sample-opening">
      <text class="section-title">公开样章</text>
      <text v-if="example.source.template_version" class="muted small">样章版本 V{{ example.source.template_version }}</text>
      <text v-if="example.source.reading_day" class="muted small">日签日期 · {{ displayDate(example.source.reading_day) }}</text>
      <text v-if="opening" class="panel-head">{{ opening.title }}</text>
      <text class="sample-copy">{{ opening?.content || example.source.summary }}</text>
      <view v-if="action && action !== opening?.content" class="sample-action">
        <text class="gold small">可以做的一步</text>
        <text>{{ action }}</text>
      </view>
      <InterpretationPanel :document="reportInterpretation('example:report', example.sections, example.source.version || '', action || '', true)" button-only label="深入读这份公开样例" />
      <view class="actions">
        <button v-if="opening?.evidence?.length" class="link sample-control" hover-class="brand-text-press" role="button" tabindex="0" aria-haspopup="dialog"
          @tap="evidenceOpen = true" @keydown.enter.prevent="evidenceOpen = true"
          @keydown.space.prevent="evidenceOpen = true">看样例依据</button>
        <button v-if="chapters.length" class="link sample-control" role="button" tabindex="0" :aria-expanded="expanded"
          @tap="expanded = !expanded" @keydown.enter.prevent="expanded = !expanded" @keydown.space.prevent="expanded = !expanded">
          {{ expanded ? '收起其余样例章节' : '继续读样例' }}
        </button>
      </view>
      <text v-if="participation" class="muted small">{{ participation }}</text>
    </view>
    <ReportChapters v-if="expanded" :sections="chapters" :version="example.source.version" expand-all />
    <button v-if="expanded && generationLink" class="link sample-control" @tap="emit('conditions')">查看生成条件</button>
    <DetailDialog v-if="evidenceOpen && opening" :title="opening.title" category="公开样例依据" return-label="返回样例"
      @close="evidenceOpen = false">
      <view class="stack">
        <text class="muted small">来源规则 {{ example.source.version }}</text>
        <view v-for="item in opening.evidence" :key="item.id" class="stack sample-fact">
          <text class="gold">{{ item.label }}</text><text selectable>{{ item.excerpt }}</text>
        </view>
      </view>
    </DetailDialog>
  </view>
</template>

<style scoped>
.sample-opening { gap: 10px; }
.sample-control { display: inline-flex; min-height: 44px; align-items: center; padding-inline: 6px; }
.sample-copy, .sample-fact { white-space: pre-line; line-height: 1.6; overflow-wrap: anywhere; }
.sample-action { display: grid; gap: 4px; padding: 9px 12px; border-left: 2px solid #bd995d; background: #140e1c79; }
.sample-fact { padding: 10px 12px; border-left: 2px solid #ad8c60; background: #140e1c79; }
</style>
