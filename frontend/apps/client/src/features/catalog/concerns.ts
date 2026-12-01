import { destination, type Destination } from '../../shared/navigation'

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
  tarotSpread: string
  actions: ConcernAction[]
}

export const concerns: Concern[] = [
  {
    id: 'love', tarotSpread: 'relationship', title: '爱情', glyph: '♡', description: '看看亲密关系里，你真正想确认什么',
    keywords: '感情 恋爱 婚恋 伴侣 暧昧', question: '这段关系里，我最在意什么？有哪件事适合直接和对方聊？',
    actions: [
      { title: '关系牌阵', description: '梳理自己的在意、对方可能在意的事和沟通方式', glyph: '✧', to: destination('divination', 'tarot', { spread: 'relationship', topic: 'love' }) },
      { title: '八字合盘', description: '选两份出生档案，查看双方四柱与关系观察', glyph: '☯', to: destination('charts','bazi',{chapter:'relations',scene:'伴侣'}) },
      { title: '星座配对', description: '选两个星座，看看相处风格与沟通差异', glyph: '♈', to: destination('explore', 'compatibility') },
    ],
  },
  {
    id: 'career', tarotSpread: 'review', title: '事业', glyph: '☯', description: '梳理工作变化和下一步打算',
    keywords: '职场 工作 跳槽 升职 学业 求职', question: '面对工作上的变化，哪些条件已经成熟？我现在能试哪一步？',
    actions: [
      { title: '阶段回顾牌阵', description: '梳理已有进展、当前阻力和下一步行动', glyph: '✧', to: destination('divination', 'tarot', { spread: 'review', topic: 'career' }) },
      { title: '八字事业流年', description: '查看所选年份的事业主题与盘面依据', glyph: '☯', to: destination('charts','bazi',{chapter:'annual',topic:'career'}) },
      { title: '工作问签', description: '带着一个工作或学习上的具体问题抽签', glyph: '籤', to: destination('divination', 'oracle', { topic: 'career' }) },
    ],
  },
  {
    id: 'relationships', tarotSpread: 'relationship', title: '人际', glyph: '◎', description: '理清相处边界和沟通卡点',
    keywords: '同事 朋友 家人 沟通 社交 关系', question: '这次沟通是从哪里卡住的？我可以先确认哪一点？',
    actions: [
      { title:'八字看关系', description:'选家人或朋友，逐对查看相处线索', glyph:'☯', to:destination('charts','bazi',{chapter:'relations',scene:'朋友'}) },
      { title: '沟通关系牌阵', description: '适合朋友、同事或家人之间的相处问题', glyph: '✧', to: destination('divination', 'tarot', { spread: 'relationship', topic: 'relationships' }) },
      { title: '西洋合盘', description: '选择两份出生档案，打开双方星盘对照', glyph: '⊙', to: destination('charts', 'match-astro') },
    ],
  },
  {
    id: 'choices', tarotSpread: 'choices', title: '选择', glyph: '䷀', description: '把两个选项摆开，看看各自的取舍',
    keywords: '决定 决策 纠结 两难 问事', question: '在选项 A 和 B 之间，我最需要比较的条件是什么？',
    actions: [
      { title: '两难选择牌阵', description: '分别看选项 A、选项 B 和决策依据', glyph: '✧', to: destination('divination', 'tarot', { spread: 'choices', topic: 'choices' }) },
      { title: '六爻问事', description: '围绕一件具体的事起卦，记录问题和卦象', glyph: '䷀', to: destination('divination', 'liuyao', { topic: 'choices' }) },
      { title: '占卜问签', description: '写下当下最想厘清的事，读一张原创签文', glyph: '籤', to: destination('divination', 'oracle', { topic: 'choices' }) },
    ],
  },
  {
    id: 'self', tarotSpread: 'single', title: '自我探索', glyph: '☽', description: '从梦境、性格和出生盘认识自己',
    keywords: '自我 成长 性格 梦境 潜意识', question: '最近反复出现的感受是什么？它可能和哪件现实中的事有关？',
    actions: [
      { title: '当下一张', description: '带着一个感受抽一张牌，找一个可以观察的小行动', glyph: '✧', to: destination('divination', 'tarot', { spread: 'single', topic: 'self' }) },
      { title: 'AI 解梦', description: '记录梦里印象最深的情节和醒来的感受', glyph: '☽', to: destination('divination', 'dream') },
      { title: '西洋本命盘', description: '用出生资料查看星体、宫位和相位', glyph: '⊙', to: destination('charts', 'astro') },
      { title: 'MBTI 测试', description: '通过情境题了解自己的性格偏好', glyph: '▦', to: destination('divination', 'mbti') },
    ],
  },
  {
    id: 'daily', tarotSpread: 'single', title: '今日指引', glyph: '☼', description: '给今天找一个值得留意的方向',
    keywords: '今天 每日 塔罗 星座 运势 日签', question: '今天有什么值得我留意？',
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

export function concernTarotTarget(concern: Concern) {
  return destination('divination', 'tarot', { spread: concern.tarotSpread, topic: concern.id })
}
