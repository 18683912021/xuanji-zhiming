import { Solar } from 'lunar-typescript'
import { offsetDate, parseDate } from '../../shared/storage'

function civilSolar(date: string) {
  const instant = parseDate(date)
  return Solar.fromYmd(instant.getUTCFullYear(), instant.getUTCMonth() + 1, instant.getUTCDate())
}

export function calendarDay(date: string) {
  const solar = civilSolar(date)
  const lunar = solar.getLunar()
  const phase = ['新月', '娥眉月', '上弦月', '盈凸月', '满月', '亏凸月', '下弦月', '残月'][
    Math.floor(((lunar.getDay() - 1) * 8) / 30)
  ]!
  return {
    lunar: lunar.getMonthInChinese() + '月' + lunar.getDayInChinese(),
    term: lunar.getJieQi(),
    mansion: lunar.getXiu(),
    season: lunar.getJieQi() || lunar.getPrevJieQi(true).getName(),
    moon: phase,
    yi: lunar.getDayYi().slice(0, 8),
    ji: lunar.getDayJi().slice(0, 8),
    zodiac: lunar.getDayShengXiao(),
    duty: { name: lunar.getDayTianShen(), type: lunar.getDayTianShenType(), fortune: lunar.getDayTianShenLuck() },
    holiday: [...new Set([...lunar.getFestivals(), ...solar.getFestivals()])].join('、'),
    weekday: ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][parseDate(date).getUTCDay()]!,
  }
}

export function monthDays(value: string) {
  const date = parseDate(value)
  const year = date.getUTCFullYear()
  const month = date.getUTCMonth()
  const first = new Date(Date.UTC(year, month, 1, 12))
  const delta = (first.getUTCDay() + 6) % 7
  const size = new Date(Date.UTC(year, month + 1, 0)).getUTCDate()
  const firstKey = first.toISOString().slice(0, 10)
  return Array.from({ length: Math.ceil((size + delta) / 7) * 7 }, (_, index) => {
    const day = offsetDate(firstKey, index - delta)
    const solar = civilSolar(day)
    const lunar = solar.getLunar()
    return {
      day,
      number: Number(day.slice(-2)),
      current: day.slice(0, 7) === value.slice(0, 7),
      festival: [...new Set([...lunar.getFestivals(), ...solar.getFestivals()])].join('、'),
      description: lunar.getDay() === 1 ? lunar.getMonthInChinese() + '月' : lunar.getDayInChinese(),
    }
  })
}

export function monthOffset(date: string, amount: number) {
  const current = parseDate(date)
  return new Date(Date.UTC(current.getUTCFullYear(), current.getUTCMonth() + amount, 1)).toISOString().slice(0, 10)
}

export function supportedCalendarDate(value?: string): value is string {
  return !!value && /^\d{4}-\d{2}-\d{2}$/.test(value) && value >= '1901-01-01' && value <= '2099-12-31'
    && Number.isFinite(parseDate(value).getTime()) && parseDate(value).toISOString().slice(0, 10) === value
}
