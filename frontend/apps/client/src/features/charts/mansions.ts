import { Solar } from 'lunar-typescript'
import { supportedCalendarDate } from '../calendar/calendar'

export const mansionRule = '值日宿序 · 1.0'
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

export function mansionForDate(value: string) {
  if (!supportedCalendarDate(value)) return
  const [year, month, day] = value.split('-').map(Number)
  const solar = Solar.fromYmd(year!, month!, day!)
  const lunar = solar.getLunar()
  const mansion = mansions.find(item => item.id === lunar.getXiu())
  if (!mansion) return
  return {
    mansion,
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
