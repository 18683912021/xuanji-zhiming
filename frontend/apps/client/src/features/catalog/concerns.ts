import { destination, type Destination, type Query } from '../../shared/navigation'
import { accountStore } from '../../shared/api'

interface ConcernAction {
  title: string
  description: string
  glyph: string
  to: Destination
}

interface Concern {
  id: string
  title: string
  description: string
  keywords: string
  glyph: string
  question: string
  guidance: string
  report: string
  tarotSpread: string
  actions: ConcernAction[]
}

export const concerns: Concern[] = [
  {
    id: 'love', tarotSpread: 'relationship', title: '爱情', glyph: '♡', description: '看看亲密关系里，你真正想确认什么',
    keywords: '感情 恋爱 婚恋 伴侣 暧昧', question: '这段关系里，我最在意什么？有哪件事适合直接和对方聊？',
    guidance: '先想起一件你在意的具体小事，试着说出你希望对方怎么回应。', report: 'love-style',
    actions: [
      { title: '抽一组关系牌', description: '梳理自己在意什么、想向对方确认什么，以及可以怎样开口。', glyph: '✧', to: destination('divination', 'tarot', { spread: 'relationship', topic: 'love' }) },
      { title: '八字合盘', description: '选两份出生档案，查看双方四柱与关系观察', glyph: '☯', to: destination('charts','bazi',{chapter:'relations',scene:'伴侣'}) },
      { title: '星座配对', description: '选两个星座，看看相处风格与沟通差异', glyph: '♈', to: destination('explore', 'compatibility') },
    ],
  },
  {
    id: 'career', tarotSpread: 'review', title: '事业', glyph: '☯', description: '梳理工作变化和下一步打算',
    keywords: '职场 工作 跳槽 升职 学业 求职', question: '面对工作上的变化，哪些条件已经成熟？我现在能试哪一步？',
    guidance: '选一件一周内能试做的任务，写下一个看得见的成果和回看时间。', report: 'career-direction',
    actions: [
      { title: '做一次阶段回顾', description: '把已有进展、当前阻力和这周能试的一步摆在一起。', glyph: '✧', to: destination('divination', 'tarot', { spread: 'review', topic: 'career' }) },
      { title: '八字事业流年', description: '查看所选年份的事业主题与盘面依据', glyph: '☯', to: destination('charts','bazi',{chapter:'annual',topic:'career'}) },
      { title: '工作问签', description: '带着一个工作或学习上的具体问题抽签', glyph: '籤', to: destination('divination', 'oracle', { topic: 'career' }) },
    ],
  },
  {
    id: 'relationships', tarotSpread: 'relationship', title: '人际', glyph: '◎', description: '理清相处边界和沟通卡点',
    keywords: '同事 朋友 家人 沟通 社交 关系', question: '这次沟通是从哪里卡住的？我可以先确认哪一点？',
    guidance: '先问一句「刚才我们理解的是同一件事吗？」再说你希望怎样一起处理。', report: 'social-boundary',
    actions: [
      { title:'看看相处线索', description:'双人或组内对照需要至少两份出生档案，也可以先看公开例盘。', glyph:'☯', to:destination('charts','bazi',{chapter:'relations',scene:'朋友'}) },
      { title: '沟通关系牌阵', description: '适合朋友、同事或家人之间的相处问题', glyph: '✧', to: destination('divination', 'tarot', { spread: 'relationship', topic: 'relationships' }) },
      { title: '西洋合盘', description: '选择两份出生档案，打开双方星盘对照', glyph: '⊙', to: destination('charts', 'match-astro') },
    ],
  },
  {
    id: 'choices', tarotSpread: 'choices', title: '选择', glyph: '䷀', description: '把两个选项摆开，看看各自的取舍',
    keywords: '决定 决策 纠结 两难 问事', question: '在选项 A 和 B 之间，我最需要比较的条件是什么？',
    guidance: '先给两个选项用同一个标准，再各找一条能在现实中验证的信息。', report: 'choice-clarity',
    actions: [
      { title: '开始对照两个选项', description: '分别读选项 A、选项 B 和共同的决策线索。', glyph: '✧', to: destination('divination', 'tarot', { spread: 'choices', topic: 'choices' }) },
      { title: '六爻问事', description: '围绕一件具体的事起卦，记录问题和卦象', glyph: '䷀', to: destination('divination', 'liuyao', { topic: 'choices' }) },
      { title: '占卜问签', description: '写下当下最想厘清的事，读一张原创签文', glyph: '籤', to: destination('divination', 'oracle', { topic: 'choices' }) },
    ],
  },
  {
    id: 'self', tarotSpread: 'single', title: '自我探索', glyph: '☽', description: '从梦境、性格和出生盘认识自己',
    keywords: '自我 成长 性格 梦境 潜意识', question: '什么样的做事节奏更适合我？',
    guidance: '回想一个既能专注又有余力的日子，从你当时的具体做法找线索。', report: 'self-pattern',
    actions: [
      { title: '做一次性格测验', description: '从 28 道日常情境题观察你在四个维度上的偏好。', glyph: '▦', to: destination('divination', 'mbti', { start: '1' }) },
      { title: 'AI 解梦', description: '记录梦里印象最深的情节和醒来的感受', glyph: '☽', to: destination('divination', 'dream') },
      { title: '看我的八字', description: '用一份出生档案回顾做事习惯与阶段变化', glyph: '☯', to: destination('charts', 'bazi', { chapter: 'natal' }) },
      { title: '西洋本命盘', description: '用出生资料查看星体、宫位和相位', glyph: '⊙', to: destination('charts', 'astro') },
    ],
  },
  {
    id: 'daily', tarotSpread: 'single', title: '今日指引', glyph: '☼', description: '给今天找一个值得留意的方向',
    keywords: '今天 每日 塔罗 星座 运势 日签', question: '今天有什么值得我留意？',
    guidance: '挑一件今天就能试的小事，晚上记一句实际发生了什么。', report: 'today-focus',
    actions: [
      { title: '每日塔罗', description: '翻开当日一张牌，回看今天的记录', glyph: '✧', to: destination('divination', 'daily') },
      { title: '今日观察牌阵', description: '围绕一件具体的事抽牌，找一个今天可试的行动', glyph: '✧', to: destination('divination', 'tarot', { spread: 'single', topic: 'daily' }) },
      { title: '星座运势', description: '用常看的星座查看当天的关系与工作提示', glyph: '♈', to: destination('today', 'fortune') },
      { title: '看今年的八字', description: '用默认档案查看今年所处的大运与流年', glyph: '☯', to: destination('charts','bazi',{chapter:'annual'}) },
    ],
  },
]

export const concernDestination = (id: string) => destination('explore', 'concern', { id })
export const findConcern = (id?: string) => concerns.find((concern) => concern.id === id)
const questions = accountStore<Record<string, string>>('concern-questions', {})

export function concernQuestion(id?: string) {
  const concern = findConcern(id)
  if (concern) return questions.state.value[concern.id] ?? concern.question
}

export function saveConcernQuestion(id: string, question: string) {
  if (findConcern(id)) questions.write({ ...questions.state.value, [id]: question.slice(0, 160) })
}

export function concernOrigin(query: Query): Query | undefined {
  if (query.from === 'concern' && findConcern(query.topic)) return { from: 'concern', topic: query.topic }
}

export function concernReturn(query: Query) {
  if (concernOrigin(query)) return concernDestination(query.topic!)
}
