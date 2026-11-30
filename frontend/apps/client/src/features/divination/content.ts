export const verses = [
  {
    title: '云开见月',
    verse: '云行山未动，静水自明月。',
    reading: '把已知和仍需验证的事分开，先核实一个有答案的疑问。',
  },
  {
    title: '松间缓行',
    verse: '松间有微径，缓步到清泉。',
    reading: '把大问题拆成小行动，选一项最容易开始且可以复盘的。',
  },
  {
    title: '潮退见岸',
    verse: '静候一潮落，方知岸几重。',
    reading: '先记录当下的情绪，允许信息多一点时再做判断。',
  },
  {
    title: '晨光入窗',
    verse: '不待长夜尽，微光已入窗。',
    reading: '先找一个已经可用的人、物或时间段，再试一个小变化。',
  },
]

export const planets = ['太阳', '月亮', '水星', '金星', '火星', '木星', '土星', '天王星', '海王星', '冥王星']
export const houses = [
  '自我',
  '资源',
  '交流',
  '家庭',
  '创造',
  '日常',
  '关系',
  '共享',
  '远行',
  '事业',
  '社群',
  '内省',
]

export function sample<T>(items: readonly T[]): T {
  return items[Math.floor(Math.random() * items.length)]!
}

export const dreamTopics = [
  {
    name: '在路上',
    text: '我走在一条没见过的路上，越走越安静。',
    note: '可以把道路看成场景转换，记录这段路让你想靠近什么。',
  },
  {
    name: '水与雨',
    text: '窗外一直下雨，我在等一个人敲门。',
    note: '先留意水带来的身体感受。醒来后最先想到的事情，可能能提示这个梦对你的意义。',
  },
  {
    name: '飞翔',
    text: '我好像在低空飞，能看见屋顶和树梢。',
    note: '试着分辨飞起时更接近轻松、兴奋，还是控制感的变化。',
  },
]
