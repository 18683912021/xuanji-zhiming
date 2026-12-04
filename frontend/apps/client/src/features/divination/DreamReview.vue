<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import InterpretationPanel from './InterpretationPanel.vue'
import { dreamInterpretation } from './privateInterpretation'
import AppSwitch from '../../components/AppSwitch.vue'
import DetailDialog from '../../components/DetailDialog.vue'
import ResultQuestion from '../ai/ResultQuestion.vue'
import NavLink from '../../components/NavLink.vue'
import { refreshAgentRoles, remoteRoles } from '../ai/remote'
import { apiMessage, identity, live } from '../../shared/api'
import { destination } from '../../shared/navigation'
import { dreamClues, type DreamContext } from './dream'
import type { Reading } from './records'

const props = defineProps<{ reading: Reading }>()
const dream = computed(() => props.reading.dream)
const fragments = computed(() => {
  const original = props.reading.topic
  const verified = dream.value?.fragments?.filter(part => part && original.includes(part)) || []
  return [...new Set(verified.length ? verified : [original.trim().slice(0, 190)].filter(Boolean))]
})
const selectableFragments = computed(() => fragments.value.map(part => part.slice(0, 190)))
const initialClues: DreamContext = {
  scenes: '',
  people: '',
  feelings: '',
  include_original: false,
  include_topic: false,
}
const savedHere = computed(() => dreamClues.state.value[props.reading.id])
const clues = reactive<DreamContext>({ ...initialClues })
const dialog = ref<InstanceType<typeof DetailDialog>>()
const canKeep = computed(() => [clues.scenes, clues.people, clues.feelings].some(value => value.trim()))
const kept = ref(false)
const consented = computed(() => dreamInterpretation(props.reading.id, clues, props.reading.topic, dream.value?.topic))
const dirty = computed(() => {
  const initial = { ...initialClues, ...savedHere.value }
  return (Object.keys(initial) as (keyof DreamContext)[]).some(field => initial[field] !== clues[field])
})
const opened = ref(false)
const evidence = ref(false)
const checkingModel = ref(false)
const activeField = ref('')
const error = ref('')
const firstQuestion = ref('')
const requestedRole = ref('dream')
const model = computed(() => remoteRoles.value.dream?.model_available)

async function checkModel() {
  if (!live || checkingModel.value) return
  checkingModel.value = true
  error.value = ''
  try { await refreshAgentRoles() }
  catch (cause) { error.value = apiMessage(cause) }
  finally { checkingModel.value = false }
}

function preview(question = '', role?: string) {
  firstQuestion.value = question
  requestedRole.value = role || 'dream'
  if (!opened.value) Object.assign(clues, initialClues, savedHere.value)
  kept.value = false
  opened.value = true
  void checkModel()
}

function includesFragment(part: string) {
  return clues.scenes.split('\n').includes(part)
}

function toggleFragment(part: string) {
  const selected = clues.scenes.split('\n').filter(Boolean)
  const next = (includesFragment(part) ? selected.filter(value => value !== part) : [...selected, part]).join('\n')
  if (next.length > 600) {
    error.value = '画面与经过最多 600 字，请先删去一段。'
    return
  }
  clues.scenes = next
  error.value = ''
}
function discard() {
  opened.value = false
  Object.assign(clues, initialClues)
  firstQuestion.value = error.value = activeField.value = ''
  requestedRole.value = 'dream'
}
function holdClues() {
  const entries = { ...dreamClues.state.value }
  if (canKeep.value) entries[props.reading.id] = { scenes: clues.scenes, people: clues.people, feelings: clues.feelings }
  else delete entries[props.reading.id]
  if (!dreamClues.write(entries)) return
  kept.value = true
  void dialog.value?.dismiss()
}

watch(() => identity.value?.id, () => { kept.value = false; discard() })
function restoreClues(values: DreamContext) {
  if (!opened.value) preview()
  Object.assign(clues, values)
}
defineExpose({ preview, restoreClues })
</script>

<template>
  <view class="dream-review stack">
    <view v-if="fragments.length" class="stack">
      <text class="gold small">原文摘录</text>
      <text class="dream-line dream-first-excerpt">{{ fragments[0] }}</text>
    </view>
    <text class="notice">醒来后，哪个画面让你最想停下来想一想？它让你想到最近的哪件事？</text>
    <view class="actions">
      <button class="btn primary dream-preview" role="button" tabindex="0" aria-haspopup="dialog" :aria-expanded="opened" @tap="preview()"
        @keydown.enter.prevent="preview()" @keydown.space.prevent="preview()">{{ savedHere ? '继续已保留的线索' : '继续解读' }}</button>
      <button class="link" aria-haspopup="dialog" @tap="evidence = true">查看整理依据</button>
      <NavLink class="link" :to="destination('account', 'journal-edit', { source: reading.id })">关联私人日记</NavLink>
    </view>
    <text v-if="kept" class="muted small" role="status">{{ savedHere ? '线索已保留在本机。稍后可从这份记录继续。' : '本机保留的线索已清除。' }}</text>
    <DetailDialog v-if="evidence" title="梦境整理依据" return-label="返回梦境整理" @close="evidence = false">
      <view class="stack">
        <text class="gold small">来自本次原文 · {{ reading.version }}</text>
        <text v-for="part in fragments" :key="part" class="dream-line">{{ part }}</text>
        <text v-if="dream?.mood">你填写的感受 · {{ dream.mood }}</text>
        <text v-if="dream?.topic">你选择的主题 · {{ dream.topic }}</text>
        <text v-if="dream?.people?.length">原文中的人物称呼 · {{ dream.people.join('、') }}</text>
      </view>
    </DetailDialog>
    <DetailDialog v-if="opened" ref="dialog" title="选择这次想读的梦境线索" return-label="返回梦境整理" :dirty="dirty" :active-field="activeField" @close="discard">
      <view class="stack">
        <text class="muted small">勾选这次愿意使用的片段，也可以自己填写。</text>
        <button v-for="part in selectableFragments" :key="part" class="chip dream-fragment" :class="{ selected: includesFragment(part) }"
          role="checkbox" tabindex="0" :aria-checked="includesFragment(part)" @tap="toggleFragment(part)"
          @keydown.enter.prevent="toggleFragment(part)" @keydown.space.prevent="toggleFragment(part)">
          {{ includesFragment(part) ? '已选' : '未选' }} · {{ part }}
        </button>
        <view id="dream-field-scenes"><text class="field-label">画面与经过</text><textarea v-model="clues.scenes" @focus="activeField = 'dream-field-scenes'" class="field area dream-scenes" aria-label="画面与经过" maxlength="600" :adjust-position="false" /></view>
        <view v-if="dream?.people?.length" class="chips"><button v-for="person in dream.people" :key="person" class="chip" :aria-pressed="clues.people.split('、').includes(person)" @tap="clues.people = (clues.people.split('、').includes(person) ? clues.people.split('、').filter(v=>v && v !== person) : [...clues.people.split('、').filter(Boolean), person]).join('、')">{{ person }}</button></view>
        <view id="dream-field-people"><text class="field-label">人物</text><input v-model="clues.people" @focus="activeField = 'dream-field-people'" class="field dream-people" aria-label="人物" maxlength="160" :adjust-position="false" /></view>
        <button v-if="dream?.mood" class="link" :aria-pressed="clues.feelings === dream.mood" @tap="clues.feelings = clues.feelings === dream.mood ? '' : dream.mood">选用醒来感受 · {{ dream.mood }}</button>
        <view id="dream-field-feelings"><text class="field-label">感受</text><input v-model="clues.feelings" @focus="activeField = 'dream-field-feelings'" class="field dream-feelings" aria-label="感受" maxlength="120" :adjust-position="false" /></view>
        <view class="row"><text>同时使用完整梦境原文</text><AppSwitch label="同时使用完整梦境原文" :checked="clues.include_original" @change="clues.include_original = $event" /></view>
        <text v-if="clues.include_original" class="dream-line">{{ reading.topic }}</text>
        <view v-if="dream?.topic" class="row"><text>同时使用主题「{{ dream.topic }}」</text><AppSwitch label="同时使用梦境主题" :checked="clues.include_topic" @change="clues.include_topic = $event" /></view>
        <view v-if="consented" class="stack"><text class="gold small">本次采用</text><text v-for="f in consented.facts" :key="f.id">{{ f.label }} · {{ f.value }}</text>
          <InterpretationPanel :document="consented" button-only label="读我选中的梦境线索" /></view>
        <text v-if="error" class="notice error" role="alert">{{ error }}</text>
        <button v-if="error && model === undefined" class="link" @tap="checkModel">重新检查解梦服务</button>
        <text v-else-if="checkingModel" class="muted small" role="status">正在检查解梦服务…</text>
        <view v-else-if="model === false" class="stack" role="status">
          <text class="muted small">解梦模型暂不可用。基础整理与私人记录可继续查看。</text>
          <button class="link" @tap="checkModel">重新检查解梦服务</button>
        </view>
        <text class="muted small">可以就已选线索提问；发送前可核对本次采用的内容。</text>
      </view>
      <template #footer>
        <button v-if="canKeep || savedHere" class="btn dream-hold-clues" @tap="holdClues">{{ canKeep ? '保留线索，稍后继续' : '清除已保留的线索' }}</button>
        <ResultQuestion v-if="reading.online && consented && model === true" :reading-id="reading.id" :role-id="requestedRole"
          :scope="consented.facts.map(f => f.label).join('、')" :initial="firstQuestion" :clues="{ ...clues }" />
      </template>
    </DetailDialog>
  </view>
</template>

<style scoped>
.dream-review { border-top: 1px solid #b9916660; padding-top: 16px; }
.dream-line { white-space: pre-wrap; overflow-wrap: anywhere; }
.dream-first-excerpt { font-size: 18px; line-height: 1.5; }
.dream-fragment { min-height: 44px; margin: 0; padding: 6px 9px; text-align: left; white-space: normal; }
.dream-scenes { min-height: 104px; }
.dream-start { margin: 0; }
</style>
