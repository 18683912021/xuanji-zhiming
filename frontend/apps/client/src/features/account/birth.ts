import type { BirthProfile } from './state'
import type { Calendar } from '../charts/bazi'

import { BEIJING_TIME_ZONE } from '../../shared/beijingTime'
export { BEIJING_TIME_ZONE }
export function profileTimePrecision(profile: Pick<BirthProfile, 'time' | 'approximateTime'>) {
  if (profile.approximateTime) return 'approximate'
  if (!profile.time) return 'unknown'
  return profile.time.length > 5 ? 'second' : 'minute'
}

export function profileTimeLabel(profile: Pick<BirthProfile, 'time' | 'approximateTime'>) {
  switch (profileTimePrecision(profile)) {
    case 'approximate': return '约 ' + profile.approximateTime
    case 'unknown': return '时辰不详'
    case 'second': return '时刻到秒'
    case 'minute': return '时刻到分钟'
  }
}

export function birthPurpose(view?: string, chapter?: string) {
  switch (view) {
    case 'mbti': return '档案用来标记作答人。四维得分根据本次 28 道题的答案计算。'
    case 'bazi': case 'cycles': case 'match-bazi':
      return chapter === 'decade' ? '大运顺逆采用所选人的排盘口径，起运时间还需出生时刻。'
        : '八字可先看日期能确定的柱。时柱需当地时刻，真太阳时另需出生地经度；交节或跨日时显示候选。'
    case 'ziwei': return '紫微用出生时辰安命宫和身宫，用本次男命或女命口径确定大限走向。'
    case 'astro': case 'transit': case 'personal': case 'advanced': case 'match-astro': case 'match':
      return '西洋日期盘可看行星当天的范围。宫位、上升和天顶还需出生时刻、出生地经纬度和当地时区。'
    case 'mansion': return '本宿取当地出生日期。两人关系分别使用各自档案的日期。'
    default: return '先填昵称与出生日期即可建档。测算时可以选择本人、家人或朋友。'
  }
}
const oldZones: Record<string, string> = {
  'UTC+08:00': BEIJING_TIME_ZONE,
  'UTC+00:00': 'Etc/UTC',
  'UTC+09:00': 'Asia/Tokyo',
  'UTC-05:00': 'Etc/GMT+5',
}
function normalizeBirthTimezone(timezone: string) {
  return (oldZones[timezone] || timezone) || BEIJING_TIME_ZONE
}

export function birthTimezoneLabel(timezone: string) {
  const zone = normalizeBirthTimezone(timezone)
  return [BEIJING_TIME_ZONE, 'Asia/Shanghai'].includes(zone) ? '北京时间' : zone
}

export const clockOccurrences = [
  { value: '', label: '默认（未重复）' },
  { value: '0', label: '第一次出现' },
  { value: '1', label: '第二次出现' },
]

export function birthInput(date: string, time: string, timezone: string, calendar: Calendar = 'solar', leap = false, occurrence = '') {
  const [year, month, day] = date.split('-').map(Number)
  const fold = time && (occurrence === '0' || occurrence === '1') ? Number(occurrence) : undefined
  return { year, month, day, birth_time: time || null, timezone: normalizeBirthTimezone(timezone), calendar, leap_month: leap, fold }
}
