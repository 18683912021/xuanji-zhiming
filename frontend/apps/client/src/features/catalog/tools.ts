import { destination, type Destination } from '../../shared/navigation'

export const toolCollections = [
  { id: 'bazi', title: '八字运势', description: '命盘、大运、流年与多人关系', glyph: '☯' },
  { id: 'zodiac', title: '星座指南', description: '星座运势、图鉴与配对', glyph: '♈' },
  { id: 'tarot', title: '塔罗指引', description: '塔罗占卜、每日塔罗与牌义', glyph: '✧' },
  { id: 'divination', title: '占卜问事', description: '六爻、问签、星骰与答案之书', glyph: '䷀' },
  { id: 'astrology', title: '星盘解读', description: '西洋本命盘与关系合盘', glyph: '⊙' },
  { id: 'eastern', title: '紫微与星宿', description: '紫微斗数与二十八星宿', glyph: '⋇' },
  { id: 'self', title: '解梦与性格', description: '解梦、测验与传统相学', glyph: '☽' },
  { id: 'connections', title: '缘分交友', description: '心动匹配与同生日匹配', glyph: '♡' },
] as const

export type ToolCollection = typeof toolCollections[number]
export function collectionDestination(id: ToolCollection['id']) {
  if (id === 'tarot') return destination('divination','tarot')
  return id === 'bazi' ? destination('charts','bazi') : destination('explore', 'collection', { id })
}

export type Tool = {
  title: string
  description: string
  glyph: string
  to: Destination
  collection?: ToolCollection['id']
  keywords?: string
}

export const tools: Tool[] = [
  {
    title: '八字命盘',
    description: '排四柱，查五行与藏干',
    glyph: '☯',
    to: destination('charts', 'bazi'),
    collection: 'bazi',
    keywords: '生辰 四柱',
  },
  {
    title: '塔罗占卜',
    description: '选牌阵，翻开当次牌面',
    glyph: '✧',
    to: destination('divination', 'tarot'),
    collection: 'tarot',
  },
  {
    title: '六爻问事',
    description: '三钱起卦或手动录爻',
    glyph: '䷀',
    to: destination('divination', 'liuyao'),
    collection: 'divination',
  },
  {
    title: '占卜问签',
    description: '抽一则原创签文',
    glyph: '籤',
    to: destination('divination', 'oracle'),
    collection: 'divination',
  },
  {
    title: '十二星座',
    description: '查属性、守护星和象征',
    glyph: '♈',
    to: destination('explore', 'zodiac'),
    collection: 'zodiac',
  },
  {
    title: '星座运势',
    description: '查看每日与近期主题',
    glyph: '☾',
    to: destination('today', 'fortune'),
    collection: 'zodiac',
  },
  {
    title: '西洋星盘',
    description: '在一张盘里查看行星与宫位',
    glyph: '⊙',
    to: destination('charts', 'astro'),
    collection: 'astrology',
    keywords: '本命盘 本命 行运',
  },
  {
    title: '紫微斗数',
    description: '查看十二宫、四化与大限',
    glyph: '✦',
    to: destination('charts', 'ziwei'),
    collection: 'eastern',
  },
  {
    title: '二十八星宿',
    description: '查本命、值日和星宿关系',
    glyph: '⋇',
    to: destination('charts', 'mansion'),
    collection: 'eastern',
  },
  {
    title: '八字流年',
    description: '按年查看原局、十年大运与流年',
    glyph: '☯',
    to: destination('charts','bazi',{chapter:'annual'}),
    collection: 'bazi',
    keywords: '八字流盘 八字六盘 年度 大运',
  },
  {
    title: '八字合盘',
    description: '两人双向对照，三人及以上逐对查看',
    glyph: '◇',
    to: destination('charts', 'match-bazi'),
    collection: 'bazi',
  },
  {
    title: '西洋合盘',
    description: '比较盘、组合盘和关系相位',
    glyph: '◎',
    to: destination('charts', 'match-astro'),
    collection: 'astrology',
  },
  {
    title: '缘分合盘',
    description: '查看互动维度与沟通建议',
    glyph: '❋',
    to: destination('charts', 'match'),
    collection: 'astrology',
  },
  {
    title: '星座配对',
    description: '比较两个星座或查看排行',
    glyph: '♡',
    to: destination('explore', 'compatibility'),
    collection: 'zodiac',
  },
  {
    title: '心动匹配',
    description: '认识有共同话题的朋友',
    glyph: '♡',
    to: destination('social', 'matching'),
    collection: 'connections',
  },
  {
    title: '同生日匹配',
    description: '发现同一天生日的朋友',
    glyph: '♧',
    to: destination('social', 'birthday'),
    collection: 'connections',
  },
  {
    title: '星座骰子',
    description: '掷出行星、星座与宫位',
    glyph: '⚄',
    to: destination('divination', 'dice'),
    collection: 'divination',
  },
  {
    title: '答案之书',
    description: '翻一页，得到一句反思提示',
    glyph: '▤',
    to: destination('divination', 'book'),
    collection: 'divination',
  },
  {
    title: '每日塔罗',
    description: '翻开今天的塔罗日签',
    glyph: '☼',
    to: destination('divination', 'daily'),
    collection: 'tarot',
  },
  {
    title: '塔罗牌义图鉴',
    description: '按牌系查找 78 张牌的正逆位牌义',
    glyph: '▤',
    to: destination('divination', 'deck'),
    collection: 'tarot',
  },
  {
    title: '许愿与接好运',
    description: '写下愿望，给彼此一点回应',
    glyph: '✹',
    to: destination('divination', 'wishes'),
    collection: 'self',
  },
  {
    title: 'AI 解梦',
    description: '记录梦境和醒来的感受',
    glyph: '☽',
    to: destination('divination', 'dream'),
    collection: 'self',
  },
  {
    title: '手相',
    description: '看传统手纹释义示例',
    glyph: '掌',
    to: destination('divination', 'palm'),
    collection: 'self',
  },
  {
    title: '面相',
    description: '看传统面部文化条目',
    glyph: '相',
    to: destination('divination', 'face'),
    collection: 'self',
  },
  {
    title: 'MBTI 测试',
    description: '28 道题，回顾四组偏好',
    glyph: '▦',
    to: destination('divination', 'mbti'),
    collection: 'self',
  },
  {
    title: '八字生辰设置',
    description: '设置默认换日口径与真太阳时',
    glyph: '⚙',
    to: destination('charts', 'settings', { scope: 'bazi' }),
    collection: 'bazi',
  },
  {
    title: '八字报告',
    description: '从已有命盘查看四柱、五行与大运',
    glyph: '▧',
    to: destination('charts','bazi'),
    collection: 'bazi',
  },
  {
    title: '深度报告',
    description: '从盘面和实际结果展开阅读',
    glyph: '▧',
    to: destination('ai', 'reports'),
    keywords: '报告中心 八字报告 星盘报告',
  },
]
