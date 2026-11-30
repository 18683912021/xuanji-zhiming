<script setup lang="ts">
import { ref, watch } from 'vue'
import AppIcon from '../../components/AppIcon.vue'
import NavLink from '../../components/NavLink.vue'
import SelectField from '../../components/SelectField.vue'
import SectionHeading from '../../components/SectionHeading.vue'
import { destination, go } from '../../shared/navigation'
import { apiMessage, live, requestId } from '../../shared/api'
import { deviceTimezone } from '../account/birth'
import { signById, signs } from '../catalog/zodiac'
import { findConcern } from '../catalog/concerns'
import { answerPages, dreamTopics, houses, planets, planetThemes, sample, verses } from './content'
import { castCoins, changed, hexagram, isMoving, yaoLabels, yaoNames, type Yao } from './liuyao'
import { createReading, performReading, readings, type Reading } from './records'
import { liuyaoDraft as draft } from './draft'

const props = defineProps<{ view: string; concernId?: string }>()
const concern = findConcern(props.concernId)
const oracleThemes = ['当下选择', '人际关系', '学习工作', '自我观察']
const question = ref(props.view === 'liuyao' ? draft.state.value.question : '')
const lines = ref<Yao[]>(props.view === 'liuyao' ? draft.state.value.lines : [])
const method = ref(draft.state.value.method)
const toss = ref<number[]>([])
const theme = ref(({ career: '学习工作', relationships: '人际关系' } as Record<string, string>)[props.concernId || ''] || oracleThemes[0]!)
const mood = ref('平静')
const dream = ref('')
const topic = ref(dreamTopics[0]!)
const drawnDice = ref<{ planet: number; sign: string; house: number }>()
const answer = ref('')
const captured = ref(false)
const onlinePreview = ref<Reading>()
const pending = ref(false)
const error = ref('')
let lastRequest: { data: string; id: string } | undefined

async function execute(kind: 'oracle' | 'liuyao' | 'dice' | 'book' | 'dream', payload: object) {
  if (pending.value) return
  const data = JSON.stringify([kind, payload])
  if (lastRequest?.data !== data) lastRequest = { data, id: requestId() }
  pending.value = true
  error.value = ''
  try {
    return await performReading(kind, payload, lastRequest.id, deviceTimezone())
  } catch (cause) {
    error.value = apiMessage(cause)
  } finally {
    pending.value = false
  }
}
if (props.view === 'liuyao')
  watch(
    [question, lines, method],
    () => {
      draft.write({ question: question.value, lines: [...lines.value], method: method.value })
    },
    { deep: true, flush: 'sync' },
  )

function showRecord(item: ReturnType<typeof createReading>) {
  if (item) {
    captured.value = true
    go(destination('account', 'result', { id: item.id }), 'replace')
  }
}

function addLine(value?: Yao) {
  if (lines.value.length >= 6) return
  const cast = value ? { value, coins: [] } : castCoins()
  toss.value = cast.coins
  lines.value = [...lines.value, cast.value]
}

async function resolveHexagram() {
  if (captured.value || pending.value || lines.value.length !== 6) return
  if (live) {
    const item = await execute('liuyao', { lines: [...lines.value], question: question.value.trim() })
    if (item) {
      lines.value = []
      question.value = ''
      showRecord(item)
    }
    return
  }
  const base = hexagram(lines.value)
  const moving = lines.value.flatMap((line, index) => (isMoving(line) ? [yaoNames[index]] : [])).join('、')
  const item = createReading({
    kind: 'liuyao',
    title: '六爻 · ' + base,
    topic: question.value.trim(),
    summary: moving ? base + ' → ' + hexagram(changed(lines.value)) : base + ' · 静卦',
    lines: [...lines.value],
    sections: [
      { title: '爻序与动爻', content: moving ? '动爻为' + moving + '，由下往上读取。' : '此卦无动爻。' },
      {
        title: '纳甲与六亲示例',
        content: '示例数据：初爻子水、二爻寅木。六亲按卦宫与爻的五行关系判定，世应是观测双方的位置。',
      },
      { title: '如何回看', content: '先确认记录的爻序与起卦方式，然后对照问题当时的条件。' },
    ],
    source: destination('divination', 'liuyao'),
  })
  if (item) {
    lines.value = []
    question.value = ''
    showRecord(item)
  }
}

async function drawOracle() {
  if (captured.value || pending.value) return
  if (live) {
    showRecord(await execute('oracle', { question: question.value.trim() || theme.value }))
    return
  }
  const value = sample(verses)
  showRecord(
    createReading({
      kind: 'oracle',
      title: '问签 · ' + value.title,
      topic: question.value.trim() || theme.value,
      summary: value.verse,
      sections: [
        { title: '签文释义', content: value.reading },
        { title: '出处', content: '玄机知命原创签文。' },
      ],
      source: destination('divination', 'oracle'),
    }),
  )
}

async function rollDice() {
  if (captured.value || pending.value) return
  if (live) {
    if (onlinePreview.value) lastRequest = undefined
    const record = await execute('dice', { question: question.value.trim() })
    if (record?.dice) {
      onlinePreview.value = record
      drawnDice.value = record.dice
    }
    return
  }
  drawnDice.value = {
    planet: Math.floor(Math.random() * planets.length),
    sign: sample(signs).id,
    house: Math.floor(Math.random() * houses.length),
  }
}
function saveDice() {
  if (!drawnDice.value || captured.value || pending.value) return
  if (onlinePreview.value) return showRecord(onlinePreview.value)
  const { planet, sign, house } = drawnDice.value
  showRecord(
    createReading(
      {
        kind: 'dice',
        title: '星座骰子',
        topic: question.value.trim(),
        summary: planets[planet] + ' · ' + signById(sign).name + ' · 第' + (house + 1) + '宫',
        sections: [
          { title: '行星 · ' + planetThemes[planet], content: '把注意力放在实际影响你行动的需求。' },
          { title: '星座 · ' + signById(sign).name, content: signById(sign).relationship },
          { title: '宫位 · ' + houses[house], content: '用这个生活场景缩小问题范围，找一个适合观察的例子。' },
        ],
        source: destination('divination', 'dice'),
      },
      true,
    ),
  )
}

async function openBook() {
  if (pending.value) return
  if (live) {
    if (onlinePreview.value) lastRequest = undefined
    const record = await execute('book', { question: question.value.trim(), previous_answer: answer.value || undefined })
    if (record) {
      onlinePreview.value = record
      answer.value = record.summary
    }
    return
  }
  const options = answerPages.filter((page) => page !== answer.value)
  answer.value = sample(options)
}
function saveAnswer() {
  if (captured.value || !answer.value || pending.value) return
  if (onlinePreview.value) return showRecord(onlinePreview.value)
  showRecord(
    createReading(
      {
        kind: 'book',
        title: '答案之书',
        topic: question.value.trim(),
        summary: answer.value,
        sections: [{ title: '留给自己', content: '这句话让你最先想到哪件眼下可以尝试的事？' }],
        source: destination('divination', 'book'),
      },
      true,
    ),
  )
}

async function saveDream() {
  if (captured.value || pending.value || !dream.value.trim()) return
  if (live) {
    showRecord(await execute('dream', { text: dream.value.trim(), mood: mood.value }))
    return
  }
  showRecord(
    createReading(
      {
        kind: 'dream',
        title: '梦境记录',
        topic: dream.value.trim(),
        summary: '醒来的感受 · ' + mood.value,
        sections: [
          { title: '象征性解读 · Mock', content: topic.value.note },
          { title: '资料出处', content: '玄机知命梦境观察示例 · ' + topic.value.name },
        ],
        source: destination('divination', 'dream'),
      },
      true,
    ),
  )
}

function selectDream(item: (typeof dreamTopics)[number]) {
  topic.value = item
  dream.value = item.text
}
</script>

<template>
  <view class="content-width stack">
    <text v-if="error" class="notice error">{{ error }}</text>
    <template v-if="view === 'liuyao'">
      <view class="split">
        <view class="panel stack">
          <view
            ><text class="field-label">问事主题</text
            ><textarea
              v-model="question"
              class="field area"
              maxlength="160"
              :placeholder="concern?.question || '可以写下问题，方便稍后回看'"
            />
          </view>
          <view class="chips"
            ><button class="chip" :class="{ selected: method === 'coins' }" @tap="method = 'coins'">
              三钱模拟</button
            ><button class="chip" :class="{ selected: method === 'manual' }" @tap="method = 'manual'">
              手动录爻
            </button></view
          >
          <button
            v-if="method === 'coins'"
            class="btn primary"
            :disabled="lines.length >= 6"
            @tap="addLine()"
          >
            投三枚铜钱
          </button>
          <view v-else class="chips"
            ><button
              v-for="n in [6, 7, 8, 9] as const"
              :key="n"
              class="chip"
              :disabled="lines.length >= 6"
              @tap="addLine(n)"
            >
              {{ yaoLabels[n] }}
            </button></view
          >
          <text v-if="toss.length" class="gold">最近投掷 · {{ toss.join('　') }}</text>
        </view>
        <view class="panel stack">
          <text class="panel-head">起卦进度 {{ lines.length }} / 6</text>
          <view v-for="(name, index) in yaoNames" :key="name" class="row">
            <text>{{ name }}</text
            ><text class="gold">{{
              lines[index] ? yaoLabels[lines[index]!] + (isMoving(lines[index]!) ? ' · 动爻' : '') : '待录入'
            }}</text>
          </view>
          <text class="muted small">由初爻到上爻录入，可返回继续已有草稿。</text>
          <view class="actions"
            ><button class="btn primary" :disabled="lines.length !== 6 || pending" @tap="resolveHexagram">
              核对并查看卦象
            </button>
            <button class="btn" :disabled="!lines.length" @tap="lines = lines.slice(0, -1)">
              撤销上一爻
            </button></view
          >
        </view>
      </view>
    </template>
    <template v-else-if="view === 'oracle'">
      <view class="split"
        ><view class="panel stack">
          <SelectField
            v-model="theme"
            label="处境主题"
            :options="oracleThemes.map((value) => ({ value, label: value }))"
          />
          <view
            ><text class="field-label">想问的事（可选）</text
            ><textarea
              v-model="question"
              class="field area"
              maxlength="160"
              :placeholder="concern?.question || '把你关心的事写下来'"
            />
          </view> </view
        ><view class="panel stack draw-panel"
          ><AppIcon name="oracle" class="reading-art" /><text class="panel-head">一签一问</text
          ><text class="muted">抽一则原创短签，看看值得追问的地方。</text
          ><button class="btn primary"  :disabled="pending" @tap="drawOracle">抽一支签</button></view
        ></view
      >
    </template>
    <template v-else-if="view === 'dice' || view === 'book'">
      <view class="split"
        ><view class="panel stack">
          <text class="panel-head">留一个问题（可选）</text
          ><textarea v-model="question" class="field area" maxlength="160" placeholder="你也可以在心中默念" />
          <button v-if="view === 'dice'" class="btn primary" :disabled="pending" @tap="rollDice">
            {{ drawnDice ? '再掷一次' : '掷三颗星骰' }}
          </button>
          <button v-else class="btn primary" :disabled="pending" @tap="openBook">
            {{ answer ? '再翻一页' : '翻开答案之书' }}
          </button> </view
        ><view class="panel stack draw-panel">
          <AppIcon :name="view === 'dice' ? 'dice' : 'book'" class="reading-art" />
          <template v-if="drawnDice"
            ><text class="panel-head"
              >{{ planets[drawnDice.planet] }} · {{ signById(drawnDice.sign).name }} · 第{{
                drawnDice.house + 1
              }}宫</text
            >
            <text
              >{{ planetThemes[drawnDice.planet] }} / {{ signById(drawnDice.sign).element }}象 /
              {{ houses[drawnDice.house] }}</text
            ><button class="btn" @tap="saveDice">{{ live ? '查看结果' : '保存并展开解读' }}</button></template
          >
          <template v-else-if="answer"
            ><text class="panel-head">{{ answer }}</text
            ><button class="btn" @tap="saveAnswer">{{ live ? '查看结果' : '保存这一页' }}</button></template
          >
          <text v-else class="muted">结果会在这里展开。</text>
        </view></view
      >
    </template>
    <template v-else-if="view === 'dream'">
      <view class="split"
        ><view class="panel stack">
          <view
            ><text class="field-label">梦里的场景</text
            ><textarea
              v-model="dream"
              class="field area"
              maxlength="1000"
              placeholder="记下梦里的情绪、人物或几个关键画面"
            />
          </view>
          <SelectField
            v-model="mood"
            label="醒来时的感受"
            :options="['平静', '好奇', '紧张', '欣喜', '困惑'].map((value) => ({ value, label: value }))"
          />
          <button class="btn primary" :disabled="!dream.trim() || pending" @tap="saveDream">
            {{ live ? '保存梦境' : '保存并查看示例解读' }}
          </button> </view
        ><view class="panel stack"
          ><SectionHeading title="常见梦境" />
          <button v-for="item in dreamTopics" :key="item.name" class="row" @tap="selectDream(item)">
            <text>{{ item.name }}</text
            ><text class="gold">使用示例</text>
          </button>
        </view></view
      >
    </template>
  </view>
</template>

<style scoped>
.draw-panel {
  justify-items: center;
  text-align: center;
  min-height: 230px;
  align-content: center;
  padding-top: 28px;
  padding-bottom: 28px;
  background:
    radial-gradient(ellipse at 50% 5%, #63417261, #21152f00 74%), linear-gradient(145deg, #291a35, #1b1228);
}
</style>
