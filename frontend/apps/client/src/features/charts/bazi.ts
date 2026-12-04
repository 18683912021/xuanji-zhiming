import { BEIJING_TIME_ZONE, BEIJING_OFFSET_MS } from '../../shared/beijingTime'
import { Lunar, LunarUtil, LunarYear, Solar } from 'lunar-typescript'

export type Calendar = 'solar' | 'lunar'
export type BaziGender = 'male' | 'female'

export interface BaziInput {
  calendar: Calendar
  date: string
  time: string
  leapMonth: boolean
  timeUnknown: boolean
  lateZi: boolean
  splitZi?: boolean
  timezone?: string
  occurrence?: string
  longitude?: number
  gender?: BaziGender
}

export const pillarKeys = ['year', 'month', 'day', 'hour'] as const
const pillarNames = ['年柱', '月柱', '日柱', '时柱']
export const baziElements = ['木', '火', '土', '金', '水'] as const
export type PillarKey = typeof pillarKeys[number]
type Element = typeof baziElements[number]
type Term = { name: string; time: string }
export type MajorCycles =
  | { status: 'need_birth_time' | 'need_gender' }
  | {
      status: 'ready'
      direction: 'forward' | 'backward'
      age: [number, number, number, number]
      periods: { ganzhi: string; start: string; end: string }[]
    }

type WirePillar = {
  ganzhi: string
  elements: string
  hidden_stems?: string[]
  stem_ten_god: string | null
  branch_ten_gods?: string[] | null
  nayin: string
  void: string
  growth_stage?: string | null
  self_stage?: string
}

type BaziBirthSnapshot = {
  calendar?: string; birth_time?: string | null
  year?: number; month?: number; day?: number; leap_month?: boolean; fold?: number | null
}

export type BaziWireResult = {
  pillar_rule_version?: string
  birth_gender?: string | null
  solar_date: string
  timezone: string
  day_boundary: string
  solar_term_basis?: string
  birth_snapshot?: BaziBirthSnapshot
  time_precision?: 'minute' | 'second' | 'unknown'
  hour_stem_basis?: 'day_stem' | 'split_zi'
  pillars: Record<PillarKey, WirePillar | null>
  elements?: Record<Element, number>
  day_master?: string | null
  candidates?: Partial<Record<PillarKey, string[]>>
  month_terms?: Term[] | null
  clock_basis?: 'apparent_solar' | 'civil'
  effective_time?: string | null
  clock_shift_seconds?: number | null
  longitude?: number | null
  birth_city?: string | null
  place_source?: import('./chartBirth').PlaceSource | null
  major_cycles?: MajorCycles
}

export type BaziReading = {
  pillars: {
    label: string
    text: string
    elements: string
    hidden: string
    deity?: string
    hiddenDeities?: string[]
    sound?: string
    void?: string
    stage?: string
    selfStage?: string
  }[]
  solarDate: string
  calendar: string
  lateZi: boolean
  timezone?: string
  birthTime?: string
  birthDate?: string
  birthCity?: string
  occurrence?: number
  timePrecision?: 'minute' | 'second' | 'unknown'
  splitZi?: boolean
  dayMaster?: string
  elements?: Record<Element, number>
  candidates?: Partial<Record<PillarKey, string[]>>
  terms?: Term[]
  solarTime?: boolean
  effectiveTime?: string
  shiftSeconds?: number
  longitude?: number
  majorCycles?: MajorCycles
}

type ChartResult = { ok: true; reading: BaziReading } | { ok: false; error: string; needsOccurrence?: boolean }

export function projectBazi(result: BaziWireResult, recordedBirth?: BaziBirthSnapshot): BaziReading {
  const birth = result.birth_snapshot ?? recordedBirth
  const birthDate = birth?.year && birth.month && birth.day
    ? [birth.year, birth.month, birth.day].map((value) => String(value).padStart(2, '0')).join('-')
    : undefined
  const pillars = pillarKeys.map((key, index) => {
    const data = result.pillars[key]
    return {
      label: pillarNames[index]!,
      text: data?.ganzhi || (key === 'hour' && !birth?.birth_time ? '时辰不详' : '待确定'),
      elements: data?.elements || '—',
      hidden: data?.hidden_stems?.join('、') || '—',
      deity: data?.stem_ten_god || undefined,
      hiddenDeities: data?.branch_ten_gods || undefined,
      sound: data?.nayin,
      void: data?.void,
      stage: data?.growth_stage || undefined,
      selfStage: data?.self_stage,
    }
  })
  return {
    pillars,
    solarDate: result.solar_date,
    calendar: birth?.calendar === 'lunar' ? '农历输入' : '公历输入',
    lateZi: result.day_boundary === 'local_23',
    timezone: result.timezone,
    birthTime: result.time_precision === 'second' ? birth?.birth_time || undefined : birth?.birth_time?.slice(0, 5),
    birthDate: birthDate && birth?.calendar === 'lunar' ? '农历 ' + (birth.leap_month ? '闰 ' : '') + birthDate : birthDate,
    birthCity: result.birth_city || undefined,
    occurrence: birth?.fold ?? undefined,
    timePrecision: result.time_precision,
    splitZi: result.hour_stem_basis === 'split_zi',
    dayMaster: result.day_master || undefined,
    elements: result.elements,
    candidates: result.candidates,
    terms: result.month_terms || undefined,
    solarTime: result.clock_basis === 'apparent_solar',
    effectiveTime: result.effective_time?.replace('T', ' '),
    shiftSeconds: result.clock_shift_seconds ?? undefined,
    longitude: result.longitude ?? undefined,
    majorCycles: result.major_cycles,
  }
}

export function baziClockConvention(lateZi: boolean, splitZi?: boolean) {
  if (lateZi) return '子初换日（23:00）'
  return splitZi ? '早晚子时（00:00 换日，23:00 起次日子时）' : '午夜换日（00:00，按本日日干起时）'
}

export const baziBoundaryChoices = [
  { value: 'midnight', label: baziClockConvention(false) },
  { value: 'late', label: baziClockConvention(true) },
  { value: 'split', label: baziClockConvention(false, true) },
]

export function baziStemRelation(dayStem: string, pillar: string) {
  return LunarUtil.SHI_SHEN[dayStem + pillar.charAt(0)]
}

export function baziGender(value?: string): BaziGender | undefined {
  return value === '男' ? 'male' : value === '女' ? 'female' : undefined
}

export function lunarDateToSolar(date: string, leap: boolean) {
  const [year, month, day] = date.split('-').map(Number)
  return Lunar.fromYmd(year!, leap ? -month! : month!, day!).getSolar().toYmd()
}

export function solarDateToLunar(date: string) {
  const [year, month, day] = date.split('-').map(Number)
  const lunar = Solar.fromYmd(year!, month!, day!).getLunar()
  return { year: lunar.getYear(), month: lunar.getMonth(), day: lunar.getDay() }
}

export function lunarMonthsIn(year: number) {
  return LunarYear.fromYear(year).getMonthsInYear()
}

const dayMS = 86_400_000
const minuteMS = 60_000
const growthStart = '亥午寅酉寅酉巳子申卯'
const rad = Math.PI / 180
const wrap = (value: number, size: number) => ((value % size) + size) % size

function clocksForZone(zone: string, date: number) {
  if (zone === BEIJING_TIME_ZONE) return {
    wall: (instant: number) => instant + BEIJING_OFFSET_MS,
    candidatesFor: (clock: number) => [clock - BEIJING_OFFSET_MS],
  }
  const formatter = new Intl.DateTimeFormat('en-GB', {
    timeZone: zone, hourCycle: 'h23', calendar: 'gregory', numberingSystem: 'latn',
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit',
  })
  function wall(instant: number) {
    const values = Object.fromEntries(formatter.formatToParts(new Date(instant)).map((part) => [part.type, Number(part.value)]))
    return Date.UTC(values.year!, values.month! - 1, values.day!, values.hour! % 24, values.minute!, values.second!)
  }
  const offsets = [...new Set([-2, -1, 0, 1, 2].map((days) => {
    const instant = date + days * dayMS
    return wall(instant) - instant
  }))]
  return {
    wall,
    candidatesFor: (clock: number) => offsets
      .map((offset) => clock - offset)
      .filter((instant) => wall(instant) === clock)
      .sort((a, b) => a - b),
  }
}

function effectiveClock(instant: number, local: number, longitude?: number) {
  if (longitude === undefined) return local
  const days = (instant - Date.UTC(2000, 0, 1, 12)) / dayMS
  const anomaly = wrap(357.529 + 0.98560028 * days, 360) * rad
  const meanLongitude = wrap(280.459 + 0.98564736 * days, 360)
  const sunLongitude = (meanLongitude + 1.915 * Math.sin(anomaly) + 0.020 * Math.sin(2 * anomaly)) * rad
  const tilt = (23.439 - 0.00000036 * days) * rad
  const rightAscension = Math.atan2(Math.cos(tilt) * Math.sin(sunLongitude), Math.cos(sunLongitude)) / rad
  const equationDegrees = wrap(meanLongitude - rightAscension + 180, 360) - 180
  const correction = Math.round((longitude + equationDegrees) * 240) * 1000
  const shift = wrap(instant + correction - local + dayMS / 2, dayMS) - dayMS / 2
  return local + shift
}

function chartAt(clock: number, lateZi = false) {
  const date = new Date(clock)
  const chart = Solar.fromYmdHms(
    date.getUTCFullYear(), date.getUTCMonth() + 1, date.getUTCDate(),
    date.getUTCHours(), date.getUTCMinutes(), date.getUTCSeconds(),
  ).getLunar().getEightChar()
  chart.setSect(lateZi ? 1 : 2)
  return chart
}

function majorCycles(chart: ReturnType<typeof chartAt> | undefined, gender: BaziGender | undefined): MajorCycles {
  if (!chart) return { status: 'need_birth_time' }
  if (!gender) return { status: 'need_gender' }
  const yun = chart.getYun(gender === 'male' ? 1 : 0, 2)
  const start = yun.getStartSolar()
  return {
    status: 'ready',
    direction: yun.isForward() ? 'forward' : 'backward',
    age: [yun.getStartYear(), yun.getStartMonth(), yun.getStartDay(), yun.getStartHour()],
    periods: yun.getDaYun(11).slice(1).map((period, index) => ({
      ganzhi: period.getGanZhi(),
      start: start.nextYear(index * 10).toYmdHms(),
      end: start.nextYear((index + 1) * 10).toYmdHms(),
    })),
  }
}

function growthStage(stem: string, branch: string) {
  const stemIndex = LunarUtil.GAN.indexOf(stem) - 1
  const distance = LunarUtil.ZHI.indexOf(branch) - LunarUtil.ZHI.indexOf(growthStart[stemIndex]!)
  return LunarUtil.CHANG_SHENG[wrap(distance * (stemIndex % 2 === 0 ? 1 : -1), 12)]
}

function pillar(ganzhi: string | null, dayStem: string | undefined, key: PillarKey): WirePillar | null {
  if (!ganzhi) return null
  const stem = ganzhi.charAt(0)
  const branch = ganzhi.charAt(1)
  const hidden = LunarUtil.ZHI_HIDE_GAN[branch]!
  return {
    ganzhi, elements: LunarUtil.WU_XING_GAN[stem]! + LunarUtil.WU_XING_ZHI[branch]!,
    hidden_stems: hidden,
    stem_ten_god: dayStem ? (key === 'day' ? '日主' : baziStemRelation(dayStem, stem)!) : null,
    branch_ten_gods: dayStem ? hidden.map((value) => LunarUtil.SHI_SHEN[dayStem + value]!) : null,
    nayin: LunarUtil.NAYIN[ganzhi]!,
    void: LunarUtil.getXunKong(ganzhi),
    growth_stage: dayStem ? growthStage(dayStem, branch) : null,
    self_stage: growthStage(stem, branch),
  }
}

export function calculateBazi(input: BaziInput): ChartResult {
  const [year, month, day] = input.date.split('-').map(Number)
  if (!year || !month || !day || year < 1901 || year > 2099 || month > 12 || day > 31) {
    return { ok: false, error: '请选择 1901–2099 年范围内的有效出生日期。' }
  }
  const [hour, minute, second] = input.time.split(':').map(Number)
  const precision = input.timeUnknown ? 'unknown' : second === undefined ? 'minute' : 'second'
  if (input.lateZi && input.splitZi) return { ok: false, error: '请在子初换日与早晚子时中选择一种口径。' }
  if (!input.timeUnknown && (!/^\d{2}:\d{2}(?::\d{2})?$/.test(input.time) || hour! > 23 || minute! > 59 || second! > 59)) {
    return { ok: false, error: '请选择出生时间，或标记时辰不详。' }
  }
  if (input.longitude !== undefined && (!Number.isFinite(input.longitude) || Math.abs(input.longitude) > 180)) {
    return { ok: false, error: '请输入 −180 至 180 度之间的经度。' }
  }

  try {
    let date = Date.UTC(year, month - 1, day)
    if (input.calendar === 'lunar') {
      const lunarMonth = input.leapMonth ? -month : month
      const selected = lunarMonthsIn(year).find((item) => item.getMonth() === lunarMonth)
      if (!selected || day > selected.getDayCount()) return { ok: false, error: '所选农历日期或闰月无效。' }
      const solar = Lunar.fromYmd(year, lunarMonth, day).getSolar()
      date = Date.UTC(solar.getYear(), solar.getMonth() - 1, solar.getDay())
    } else if (new Date(date).getUTCDate() !== day) {
      return { ok: false, error: '这个公历月份没有该日期，请重新选择。' }
    }
    const solarDate = new Date(date).toISOString().slice(0, 10)
    const timezone = input.timezone === 'UTC+08:00' ? BEIJING_TIME_ZONE : input.timezone || BEIJING_TIME_ZONE
    const { candidatesFor, wall } = clocksForZone(timezone, date)
    const candidates: BaziWireResult['candidates'] = {}
    const ganzhi: Record<PillarKey, string | null> = { year: null, month: null, day: null, hour: null }
    let effective: number | undefined
    let shift: number | undefined
    let terms: Term[] | undefined
    let birthTermChart: ReturnType<typeof chartAt> | undefined

    if (!input.timeUnknown) {
      const clock = date + (hour! * 60 + minute!) * minuteMS + (second ?? 0) * 1000
      const occurrences = candidatesFor(clock)
      if (!occurrences.length) return { ok: false, error: '所选出生时间落在夏令时跳过的区间。' }
      if (occurrences.length > 1 && input.occurrence !== '0' && input.occurrence !== '1') {
        return { ok: false, error: '所选出生时间出现两次，请选择第一次或第二次。', needsOccurrence: true }
      }
      const instant = occurrences[Number(input.occurrence)] ?? occurrences[0]!
      function at(moment: number, local: number) {
        const active = effectiveClock(moment, local, input.longitude)
        const termChart = chartAt(moment + 8 * 60 * minuteMS)
        const chart = chartAt(active, input.lateZi)
        const day = chart.getDay()
        const hourDay = input.splitZi && new Date(active).getUTCHours() === 23 ? chartAt(active, true).getDay() : day
        const branch = chart.getTimeZhi()
        const dayIndex = LunarUtil.GAN.indexOf(hourDay[0]!) - 1
        const branchIndex = LunarUtil.ZHI.indexOf(branch) - 1
        const hour = LunarUtil.GAN[(dayIndex % 5 * 2 + branchIndex) % 10 + 1]! + branch
        return { active, termChart, year: termChart.getYear(), month: termChart.getMonth(), day, hour }
      }
      const exact = at(instant, clock)
      effective = exact.active
      shift = (effective - clock) / 1000
      const latestInstant = precision === 'minute'
        ? Array.from({ length: 59 }, (_, index) => instant + (59 - index) * 1000)
          .find((moment) => Math.floor(wall(moment) / minuteMS) === Math.floor(clock / minuteMS))
        : undefined
      const latest = latestInstant === undefined ? exact : at(latestInstant, wall(latestInstant))
      for (const key of pillarKeys) {
        if (exact[key] === latest[key]) ganzhi[key] = exact[key]
        else candidates[key] = [exact[key], latest[key]]
      }
      if (!candidates.month) {
        birthTermChart = exact.termChart
        const termLunar = exact.termChart.getLunar()
        terms = [termLunar.getPrevJie(), termLunar.getNextJie()]
          .map((term) => ({ name: term.getName(), time: term.getSolar().toYmdHms() }))
      }
    } else {
      let start = date
      let end = date + dayMS - 1000
      let first = candidatesFor(start)
      let last = candidatesFor(end)
      while (!first.length && start < end) first = candidatesFor(start += minuteMS)
      while (!last.length && end > start) last = candidatesFor(end -= minuteMS)
      if (!first.length || !last.length) return { ok: false, error: '出生地时区跳过了这个日期。' }
      const bounds = [first[0]!, last[last.length - 1]!]
      const termCharts = bounds.map((instant) => chartAt(instant + 8 * 60 * minuteMS))
      const dayCharts = bounds.map((instant, index) => chartAt(effectiveClock(instant, index ? end : start, input.longitude), input.lateZi))
      const possibilities = {
        year: termCharts.map((chart) => chart.getYear()),
        month: termCharts.map((chart) => chart.getMonth()),
        day: dayCharts.map((chart) => chart.getDay()),
      }
      for (const key of ['year', 'month', 'day'] as const) {
        const options = [...new Set(possibilities[key])]
        if (options.length === 1) ganzhi[key] = options[0]!
        else candidates[key] = options
      }
    }

    const dayMaster = ganzhi.day?.[0]
    const pillars = Object.fromEntries(pillarKeys.map((key) => [key, pillar(ganzhi[key], dayMaster, key)])) as BaziWireResult['pillars']
    const known = Object.values(pillars).map((item) => item?.elements || '').join('')
    const elements = Object.fromEntries(baziElements.map((element) => [element, [...known].filter((value) => value === element).length])) as Record<Element, number>
    return {
      ok: true,
      reading: projectBazi({
        solar_date: solarDate, timezone, day_boundary: input.lateZi ? 'local_23' : 'local_midnight',
        birth_snapshot: {
          calendar: input.calendar, birth_time: input.timeUnknown ? null : input.time,
          year, month, day, leap_month: input.leapMonth, fold: input.occurrence ? Number(input.occurrence) : null,
        },
        hour_stem_basis: input.splitZi ? 'split_zi' : 'day_stem',
        time_precision: precision,
        pillars, candidates, elements, day_master: dayMaster, month_terms: terms,
        clock_basis: input.longitude !== undefined ? 'apparent_solar' : 'civil',
        effective_time: effective === undefined ? undefined : new Date(effective).toISOString().slice(0, 19),
        clock_shift_seconds: shift, longitude: input.longitude,
        major_cycles: majorCycles(birthTermChart, input.gender),
      }),
    }
  } catch {
    return { ok: false, error: '无法计算该出生日期与时区，请核对输入后重试。' }
  }
}
