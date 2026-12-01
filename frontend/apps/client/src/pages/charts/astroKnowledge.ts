import { houses } from '../../features/divination/content'
import { aspectGlyphs, astroGlyphs, houseSystems } from '../../features/charts/astro'

export const planetSubjects: Record<string, string> = {
  sun: '行动动力与自我表达', moon: '情绪反应与稳定感', mercury: '信息处理与沟通',
  venus: '偏好和相处方式', mars: '推动事情与设立边界', jupiter: '扩展经验和建立信念',
  saturn: '规则、长期责任与熟练度', uranus: '变化、自由度与尝试', neptune: '想象、共鸣和界限',
  pluto: '权力、深入反思和变化', chiron: '脆弱感及支持方式', true_node: '发展方向的象征', mean_node: '发展方向的象征',
}
export const planetNames: Record<string, string> = {
  sun: '太阳', moon: '月亮', mercury: '水星', venus: '金星', mars: '火星', jupiter: '木星',
  saturn: '土星', uranus: '天王星', neptune: '海王星', pluto: '冥王星', chiron: '凯龙星', true_node: '真北交点', mean_node: '平均北交点',
}
const aspectTopics = [
  [0, '合相', '两种主题常同时出现，可以观察它们如何加强彼此。'],
  [60, '六合', '传统上视为可以通过练习或主动联系发挥的协调关系。'],
  [90, '刑相', '两个需求可能互相牵制，可以观察自己的取舍方式。'],
  [120, '拱相', '传统上对应较容易兼顾的两种主题，留意哪些能力已经熟练。'],
  [180, '对冲', '传统上用来反思两端如何协商，尤其是反复拉扯的情境。'],
] as const
export function aspectReading(angle: number) {
  return aspectTopics.find(item => item[0] === angle)?.[2] || ''
}

export const natalAtlas = [
  { id: 'planet', title: '星体', rows: Object.entries(planetSubjects).map(([id, body]) => ({ id, title: astroGlyphs[id] + ' ' + planetNames[id], body })) },
  { id: 'house', title: '十二宫', rows: houses.map((body, index) => ({ id: 'house:' + (index + 1), title: '第 ' + (index + 1) + ' 宫', body: '传统占星观察领域 · ' + body })) },
  { id: 'aspect', title: '相位', rows: aspectTopics.map(([angle, name, body]) => ({ id: 'aspect:' + angle, title: aspectGlyphs[angle] + ' ' + name + ' · ' + angle + '°', body })) },
  { id: 'zodiac', title: '黄道制', rows: [
    { id: 'tropical', title: '回归黄道', body: '以春分点为白羊座 0°，按等分 30° 划分十二个黄道星座。' },
    { id: 'sidereal', title: '恒星黄道 · Lahiri', body: '从回归黄经减去计算时刻的 Lahiri 岁差值，再划分十二个区间。换算后可能得到不同的星座标签。' },
  ] },
  { id: 'system', title: '宫位制', rows: houseSystems.map(({ value, label }) => ({ id: value, title: label, body: {
    placidus: '按天体日周运动时间比例划分。高纬地点须选择可适用的其他宫位制。',
    equal: '由上升点起，每 30° 一宫。天顶与第十宫起点可以分开。',
    whole_sign: '上升点所在星座的 0° 为第一宫起点，每个完整星座对应一宫。',
  }[value] || '' })) },
]
