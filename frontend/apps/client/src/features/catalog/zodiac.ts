import { computed, reactive } from 'vue'
import { offsetDate } from '../../shared/storage'

export const signs = reactive([
  {
    id: 'aries',
    name: '白羊座',
    glyph: '♈︎',
    range: '03.21 – 04.19',
    element: '火',
    planet: '火星',
    house: '第一宫',
    quality: '开创',
    prompt: '把最想开始的事拆成今天能完成的一步。',
    relationship: '直接说出目的，也给对方留一点回应时间。',
  },
  {
    id: 'taurus',
    name: '金牛座',
    glyph: '♉︎',
    range: '04.20 – 05.20',
    element: '土',
    planet: '金星',
    house: '第二宫',
    quality: '固定',
    prompt: '金牛座的文化主题是感官体验、资源与持续投入。',
    relationship: '一起安排一件有具体时间和地点的小事。',
  },
  {
    id: 'gemini',
    name: '双子座',
    glyph: '♊︎',
    range: '05.21 – 06.21',
    element: '风',
    planet: '水星',
    house: '第三宫',
    quality: '变动',
    prompt: '写下最有意思的新线索，挑一条去查证。',
    relationship: '从好奇的问题开始，让交流有来有回。',
  },
  {
    id: 'cancer',
    name: '巨蟹座',
    glyph: '♋︎',
    range: '06.22 – 07.22',
    element: '水',
    planet: '月亮',
    house: '第四宫',
    quality: '开创',
    prompt: '给自己留一段能从忙碌中恢复的时间。',
    relationship: '确认哪些话题适合谈，哪些需要一点空间。',
  },
  {
    id: 'leo',
    name: '狮子座',
    glyph: '♌︎',
    range: '07.23 – 08.22',
    element: '火',
    planet: '太阳',
    house: '第五宫',
    quality: '固定',
    prompt: '分享最近一项具体进展，听听别人的观察。',
    relationship: '把感谢落到一件对方实际做过的事上。',
  },
  {
    id: 'virgo',
    name: '处女座',
    glyph: '♍︎',
    range: '08.23 – 09.22',
    element: '土',
    planet: '水星',
    house: '第六宫',
    quality: '变动',
    prompt: '挑一个反复卡住的步骤，先修好最小的细节。',
    relationship: '商量好怎么分工，也允许彼此有自己的做法。',
  },
  {
    id: 'libra',
    name: '天秤座',
    glyph: '♎︎',
    range: '09.23 – 10.23',
    element: '风',
    planet: '金星',
    house: '第七宫',
    quality: '开创',
    prompt: '遇到两种偏好时，先想清楚自己最想保留哪项。',
    relationship: '让双方都说一个当前最看重的条件。',
  },
  {
    id: 'scorpio',
    name: '天蝎座',
    glyph: '♏︎',
    range: '10.24 – 11.22',
    element: '水',
    planet: '冥王星',
    house: '第八宫',
    quality: '固定',
    prompt: '选一件在意的事深入了解，把其余问题留到下次。',
    relationship: '从感受出发，和对方核对你们理解的是否相同。',
  },
  {
    id: 'sagittarius',
    name: '射手座',
    glyph: '♐︎',
    range: '11.23 – 12.21',
    element: '火',
    planet: '木星',
    house: '第九宫',
    quality: '变动',
    prompt: '做一次小范围的新尝试，记下真实感受。',
    relationship: '试一次共同的新体验，之后各自说说收获。',
  },
  {
    id: 'capricorn',
    name: '摩羯座',
    glyph: '♑︎',
    range: '12.22 – 01.19',
    element: '土',
    planet: '土星',
    house: '第十宫',
    quality: '开创',
    prompt: '为本周的长期目标设一个看得见的进度节点。',
    relationship: '把原先模糊的时间和责任一起说清楚。',
  },
  {
    id: 'aquarius',
    name: '水瓶座',
    glyph: '♒︎',
    range: '01.20 – 02.18',
    element: '风',
    planet: '天王星',
    house: '第十一宫',
    quality: '固定',
    prompt: '换一个角度，重新讲出自己熟悉的问题。',
    relationship: '留出独立空间，再约一次明确的交流。',
  },
  {
    id: 'pisces',
    name: '双鱼座',
    glyph: '♓︎',
    range: '02.19 – 03.20',
    element: '水',
    planet: '海王星',
    house: '第十二宫',
    quality: '变动',
    prompt: '给自己的感受起个名字，看看它和近况如何相连。',
    relationship: '听完对方的感受，再复述一次你听见的重点。',
  },
])
export const signOptions = computed(() => signs.map(sign => ({ value: sign.id, label: sign.name, description: sign.range })))

export type Zodiac = (typeof signs)[number] & { editorial_version?: string }
export const zodiacEditorialVersion = '1.0.0'
export function signById(id?: string): Zodiac {
  return signs.find((sign) => sign.id === id) ?? signs[0]!
}

export function birthdaySign(value: string) {
  const monthDay = Number(value.slice(5).replace('-', ''))
  const boundaries = [321, 420, 521, 622, 723, 823, 923, 1024, 1123, 1222, 120, 219]
  const ordered = boundaries
    .map((boundary, index) => ({ boundary, sign: signs[index]! }))
    .sort((a, b) => b.boundary - a.boundary)
  return ordered.find((item) => monthDay >= item.boundary)?.sign ?? signs[9]!
}

export function birthdayCandidates(day: string) {
  return [...new Set([-2, 0, 2].map(delta => birthdaySign(offsetDate(day, delta)).id))]
}

export const pairEditorialVersion = '1.1.0'
const angleNotes = [
  { name: '同座', theme: '表达方式相近，容易用自己的经验猜对方的意思。', action: '面对同一件事，各自说一句「我最在意的是……」，听完再找共识。' },
  { name: '半六合', theme: '两种相邻的表达方式接触频繁，切入点往往不同。', action: '先各自说出希望从哪里开始，再选一个能够兼顾的开头。' },
  { name: '六合', theme: '容易找到合作切口，可以用不同方式推进同一件事。', action: '选一件共同想做的事，各自认领一个小步骤，并约好回顾时间。' },
  { name: '四分相', theme: '两种做法容易在优先级上相遇，需要让分歧变得具体。', action: '把争论改成两个可观察的方案，约好用同一个标准各试一次。' },
  { name: '三分相', theme: '容易理解彼此的表达，熟悉感也可能让重要细节被省略。', action: '各自补一句平时容易略过的条件，确认对方听到的意思。' },
  { name: '梅花相', theme: '双方习惯的节奏不同，很多默契需要明确说出来。', action: '把期待改写成一个有时间和场景的请求，再请对方复述。' },
  { name: '对分相', theme: '看法常分处同一主题的两端，可以从各自看重的条件找交集。', action: '先让每个人把优先事项说完整，再写下一项双方愿意尝试的安排。' },
] as const
const conversations = [
  { common: '你们容易理解彼此熟悉的做法。', friction: '做法类似时，容易把自己的想法当成对方的想法。', line: '这件事你最在意什么？我想先听你怎么想。' },
  { common: '两种视角可以补上同一件事的不同细节。', friction: '切入点不同，容易在要从哪里开始上卡住。', line: '你想从哪里开始？我们先找都能接受的第一步。' },
  { common: '容易找到一件能用不同方式共同推进的事。', friction: '觉得好配合时，谁负责哪一步可能还没说清。', line: '这件事我先做哪一步，你愿意接哪一步？' },
  { common: '双方都能帮对方看到自己容易忽略的一面。', friction: '如果优先级不同，彼此催促可能让分歧更难说明。', line: '我们最想保住的是同一个结果吗？先定一个试法吧。' },
  { common: '你们较容易听懂彼此熟悉的表达方式。', friction: '太习惯对方的做法时，容易略过重要条件。', line: '我可能漏了一个条件。你听到的需要是什么？' },
  { common: '同一件事可以借两种节奏多一种处理办法。', friction: '双方觉得合适的时机不同，默契容易落空。', line: '我希望在什么时候谈这件事。你在什么情况下会更自在？' },
  { common: '虽然重心不同，你们关注的常是同一个主题。', friction: '想让对方先让步时，彼此看重的条件反而说不完整。', line: '我们各说一个最想保留的条件，再看有没有交集。' },
] as const

export function zodiacPair(a: Zodiac, b: Zodiac) {
  const first = signs.findIndex(sign => sign.id === a.id)
  const second = signs.findIndex(sign => sign.id === b.id)
  const direct = Math.abs(first - second)
  const distance = Math.min(direct, signs.length - direct)
  return { ...angleNotes[distance]!, ...conversations[distance]!, angle: distance * 30,
    sameElement: a.element === b.element, sameQuality: a.quality === b.quality }
}
