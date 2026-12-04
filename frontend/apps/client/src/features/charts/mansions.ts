import { Solar } from 'lunar-typescript'
import { supportedCalendarDate } from '../calendar/calendar'

export const mansionRule = '二十八宿值日 · 1.0'
export const sukuyoRule = '二十七宿生日法 · 1.0'
export const sukuyoSource = 'https://21dzk.l.u-tokyo.ac.jp/SAT/ddb-sat2.php?mode=detail&useid=1299_,01,0394'
export const sukuyoRelationSource = 'https://21dzk.l.u-tokyo.ac.jp/SAT/ddb-sat2.php?mode=detail&useid=1299_,21,0391'
export type MansionMethod = 'daily28' | 'sukuyo27'
export const mansionBasis = '按当地公历日换算农历，用日支与星期查值日表。当地 00:00 换宿，28 日一轮。'
export const mansionSource = 'https://github.com/6tail/lunar-python/blob/master/lunar_python/Lunar.py#L3091'
export const mansionReference = 'https://www.shidianguji.com/zh/book/SK1619/chapter/1l9llosnxblsy'
export const mansionGroups = [
  { id: 'east', name: '东方青龙', rows: ['角木蛟', '亢金龙', '氐土貉', '房日兔', '心月狐', '尾火虎', '箕水豹'] },
  { id: 'north', name: '北方玄武', rows: ['斗木獬', '牛金牛', '女土蝠', '虚日鼠', '危月燕', '室火猪', '壁水獝'] },
  { id: 'west', name: '西方白虎', rows: ['奎木狼', '娄金狗', '胃土彘', '昴日鸡', '毕月乌', '觜火猴', '参水猿'] },
  { id: 'south', name: '南方朱雀', rows: ['井木犴', '鬼金羊', '柳土獐', '星日马', '张月鹿', '翼火蛇', '轸水蚓'] },
] as const
export const mansions = mansionGroups.flatMap(({ id, name, rows }, groupIndex) =>
  rows.map((label, index) => ({
    id: label[0]!, label, luminary: label[1]!, animal: label[2]!, group: id, groupName: name,
    order: groupIndex * 7 + index + 1,
  })))
export type Mansion = typeof mansions[number]

export const mansionGroupNotes: Record<Mansion['group'], { direction: string; meaning: string; observation: string }> = {
  east: { direction: '东', meaning: '古人把东方七宿合为青龙，角、亢、氐等宿名用于标记这一组中的位置。', observation: '沿着角、亢、氐的顺序，找出今天的宿在青龙七宿中的位置。' },
  south: { direction: '南', meaning: '古人把南方七宿合为朱雀，从井宿起，依次排到轸宿。', observation: '在图鉴中找出井和轸，再看今天的宿离哪一端更近。' },
  west: { direction: '西', meaning: '古人把西方七宿合为白虎，奎到参依次列入这一组。', observation: '在图鉴中找出今天的宿，看看它前后一宿各叫什么。' },
  north: { direction: '北', meaning: '古人把北方七宿合为玄武，斗、牛到壁各占一位。', observation: '对照玄武七宿，试着用宿名找到同组另一宿。' },
}

// 《宿曜经》卷下，按十二个月十五日的望宿前后数日。
const fullMoonMansions = [...'翼角氐心箕女室娄昴觜鬼星']
const sukuyoOrder = mansions.filter(item => item.id !== '牛')
export const sukuyoBasis = '当地公历生日换算为中国农历，从该月十五日的望宿前后推算，宿序略去牛宿。闰月沿用同名月的望宿。'
export function mansionMethodLabel(method: MansionMethod) { return method === 'sukuyo27' ? sukuyoRule : mansionRule }
export function mansionMethodBasis(method: MansionMethod) { return method === 'sukuyo27' ? sukuyoBasis : mansionBasis }

export type MansionDay = NonNullable<ReturnType<typeof mansionForDate>>

export function mansionForDate(value: string, method: MansionMethod = 'daily28') {
  if (!supportedCalendarDate(value)) return
  const [year, month, day] = value.split('-').map(Number)
  const solar = Solar.fromYmd(year!, month!, day!)
  const lunar = solar.getLunar()
  const lunarMonth = Math.abs(lunar.getMonth())
  const lunarDay = lunar.getDay()
  const fullMoon = fullMoonMansions[lunarMonth - 1]!
  const start = sukuyoOrder.findIndex(item => item.id === fullMoon)
  const index = (start + lunarDay - 15 + sukuyoOrder.length) % sukuyoOrder.length
  const mansion = method === 'sukuyo27' ? sukuyoOrder[index] : mansions.find(item => item.id === lunar.getXiu())
  if (!mansion) return
  return {
    mansion, date: value, method, order: method === 'sukuyo27' ? index + 1 : mansion.order,
    fullMoon: method === 'sukuyo27' ? fullMoon : undefined, lunarDay, leap: lunar.getMonth() < 0,
    lunar: lunar.getMonthInChinese() + '月' + lunar.getDayInChinese(),
    weekday: '周' + solar.getWeekInChinese(),
    branch: lunar.getDayZhi(),
  }
}

export function mansionPair(first: Mansion, second: Mansion) {
  if (first.id === second.id) return {
    label: '同宿', evidence: '双方同为' + first.label + '，同属' + first.groupName + '、同配' + first.luminary + '曜。',
    prompt: '各自说一件觉得相似的事，再看看对方是否也这样理解。',
  }
  if (first.group === second.group) return {
    label: '同属四象', evidence: first.label + '与' + second.label + '都列在' + first.groupName + '。',
    prompt: '选一项共同目标，各自说说愿意先做哪一步。',
  }
  if (first.luminary === second.luminary) return {
    label: '同曜', evidence: first.label + '与' + second.label + '在配日表中都属' + first.luminary + '曜。',
    prompt: '各说一种平时习惯的沟通方式，约定下一次如何确认彼此的意思。',
  }
  return {
    label: '异象异曜',
    evidence: first.label + '属' + first.groupName + '、配' + first.luminary + '曜。'
      + second.label + '属' + second.groupName + '、配' + second.luminary + '曜。',
    prompt: '各自说出一个希望对方事先知道的偏好，再挑一个共同可接受的安排。',
  }
}

const directionalRoles = ['荣', '衰', '安', '危', '成', '坏', '友', '亲'] as const
const directionalPrompts: Record<string, string> = {
  命: '各自举一个习惯相似的例子，确认彼此的实际做法。',
  业: '对照一件重复出现的相处情境，说说各自希望怎样调整。',
  胎: '各自说说从对方学到的一件事，再核对对方的感受。',
  荣: '告诉对方哪种支持对你最有帮助，再问对方需要什么。',
  衰: '挑一次容易疲惫的相处，商量怎样为彼此留出休息时间。',
  安: '说出一种让自己安心的安排，并确认对方也愿意采用。',
  危: '遇到两人看法不同的事，先确认哪一步最需要说清楚。',
  成: '举一件合作完成的事，核对各自提供了什么帮助。',
  坏: '选一个容易打乱计划的情境，提前约定怎样提醒彼此。',
  友: '各提一个都愿意参与的活动，商量何时开始。',
  亲: '找一件彼此都重视的小事，谈谈希望怎样互相关照。',
}

export function mansionRelation(from: MansionDay, to: MansionDay) {
  const cycle = from.method === 'sukuyo27' ? 27 : 28
  const distance = (to.order - from.order + cycle) % cycle
  const direction = from.mansion.id + '宿 → ' + to.mansion.id + '宿'
  if (from.method === 'daily28') return { ...mansionPair(from.mansion, to.mansion), distance, direction }
  const position = distance % 9
  const role = position === 0 ? ['命', '业', '胎'][Math.floor(distance / 9)]! : directionalRoles[position - 1]!
  const label = role + '宿'
  return {
    label, distance, direction, prompt: directionalPrompts[role]!,
    evidence: '从' + from.mansion.id + '宿顺数 ' + distance + ' 步到' + to.mansion.id + '宿，落在第 ' + (Math.floor(distance / 9) + 1) + ' 组的第 ' + (position + 1) + ' 位，为' + label + '。',
  }
}
