import { beijingStamp, timeZoneLabel } from './beijingTime'

const sourceLabels: Record<string, string> = {
  'x-iztro · iztro 默认天盘': '按出生日期和时辰排出的紫微天盘',
  'iztro 默认天盘': '按出生日期和时辰排出的紫微天盘',
  'lunar-python 历法库': '公历、农历与节气换算',
  'lunar-python': '公历、农历与节气换算',
  'Lunar 中国农历': '中国农历',
  '采用 UTC+08:00 公历自然日。日宜忌使用历法库的日级节月口径（sect=1）。': '按北京时间查当天的宜忌。遇到节气交接，按交节当天划分月份。',
  'Lunar 节气时刻（原表 UTC+08:00）': '二十四节气时刻（北京时间）',
  'pyephemera 星历库': '按星历计算的天体位置',
  'pyephemera 日月视黄经差求根': '根据太阳和月亮的位置计算月相',
  'pyephemera · 回归黄道 · 星体间视黄经差求根': '根据两颗星体之间的角度确定相位出现的时刻',
  'pyephemera · 回归黄道 · 星体跨黄道 30° 边界': '根据星体在黄道上的位置确定它何时进入下一个星座',
  'pyephemera · 回归黄道 · 黄经速度变号': '根据星体在天空中的移动方向判断顺行和逆行的转折时刻',
  GeoNames: '地名与经纬度资料',
}
export function readingSource(value: string) {
  return value.split('、').map(name => typeof sourceLabels[name] === 'string' ? sourceLabels[name] : name).join('、')
}

export function entryNumber(value?: string) {
  const match = /^(Q|b)(\d+)$/i.exec(value || '')
  return match ? '第 ' + Number(match[2]) + (match[1]!.toUpperCase() === 'Q' ? ' 签' : ' 页') : ''
}

const fieldLabels: Record<string, Record<string, string>> = {
  house_system: { whole_sign: '整宫制', placidus: '普拉西德分宫制', equal: '等宫制' },
  zodiac: { tropical: '回归黄道', sidereal: '恒星黄道' },
  gender: { male: '男', female: '女' },
  time_precision: { day: '只知道日期', minute: '精确到分钟', second: '精确到秒', approximate: '大致时辰', unknown: '时辰不详' },
  day_boundary: { local_23: '晚上十一点换日', late_zi: '晚上十一点换日', midnight: '午夜换日', local_midnight: '当地午夜换日' },
  leap_policy: { split_after_15: '闰月十六日起按下月计算', same_month: '闰月按本月计算' },
}

export function readingScope(scope?: string) {
  return (scope || '').split(' · ').map(part => {
    if (/^(?:Etc|Asia|Europe|America|Pacific|Africa|Australia)\//.test(part)) return timeZoneLabel(part)
    if (/^\d{4}-\d\d-\d\dT.*(?:Z|[+-]\d\d:\d\d)$/.test(part)) return beijingStamp(part) + '（北京时间）'
    return entryNumber(part) || part
  }).join(' · ')
}

// An older six-line reading could print the missing kinship value in this generated sentence.
export function readingScene(section: { id: string; scene: string }) {
  if (section.id !== 'focus') return section.scene
  return section.scene.replace(/^((?:(?:初|二|三|四|五|上)爻、?)+)同属None，(?:都可用来观察[^。]*|均列作观察候选)。$/, '这次可以先看$1，分别记下与问题有关、能确认的情况。')
}

type Evidence = { label: string; path: string; value: string }

// Format a copy so saved evidence and the original links still use their original values.
export function readableFact<T extends Evidence>(fact: T): T | undefined {
  const field = fact.path.split('/').pop() || ''
  if (/(?:^|_)(?:version|revision)$|[a-z]Version$/.test(field)) return
  if (/^(?:签库|短句|题库|星历|映射|来源|本命来源|规则|题库与计分)版本$/.test(fact.label)) return

  let label = fact.label.replace(/UTC\+08:00/g, '北京时间')
  let value = fact.value
  if (['timezone', 'zone', 'solar_term_basis'].includes(field)) value = timeZoneLabel(value)
  else if (field === 'school') value = readingSource(value)
  else if (['id', 'entry_id', 'entryId'].includes(field)) value = entryNumber(value) || value
  else value = fieldLabels[field]?.[value] || value

  const utc = /\bUTC\b/.test(label)
  const timestamp = /^\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:\d\d)?$/i.test(value)
  if (timestamp && (utc || /(?:Z|[+-]\d\d:\d\d)$/i.test(value))) {
    const stamp = beijingStamp(value, utc, true)
    if (/^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$/.test(stamp)) {
      value = stamp
      if (utc) label = label.replace(/UTC\b/g, '北京时间')
      else if (!label.includes('北京时间')) label += '（北京时间）'
    }
  }
  return { ...fact, label: label.replace(/\bUTC\b/g, '世界标准时间'), value }
}

export function readableFacts<T extends Evidence>(facts: readonly T[]) {
  return facts.flatMap(fact => readableFact(fact) || [])
}

export function reportEvidenceRows<T extends { path?: string | null; label: string; excerpt: string }>(rows?: readonly T[]) {
  return (rows || []).flatMap(row => {
    const fact = readableFact({ path: row.path || '', label: row.label, value: row.excerpt })
    return fact ? [{ ...row, label: fact.label, excerpt: fact.value }] : []
  })
}

export function reportSectionText(section?: { title: string; content: string }) {
  if (!section) return ''
  if (section.title === '大运') return section.content.replace('交运日按 UTC+08:00 列出。', '交运日期按北京时间列出。')
  if (section.title === '资料范围') {
    const range = /^出生当地一天的星体活动范围（UTC (\S+) 至 (\S+)）。$/.exec(section.content)
    if (range) return '按出生地的一整天计算。换算成北京时间，是 ' + beijingStamp(range[1], true, true) + ' 至 ' + beijingStamp(range[2], true, true) + '。'
  }
  return section.content
}
