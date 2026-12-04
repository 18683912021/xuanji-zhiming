export const BEIJING_TIME_ZONE = 'Etc/GMT-8'
export const BEIJING_OFFSET_MS = 8 * 60 * 60 * 1000

export function beijingDay(instant = new Date()) {
  return new Date(instant.getTime() + BEIJING_OFFSET_MS).toISOString().slice(0, 10)
}

// MySQL UTC datetime fields from the older API may have no offset. Supply that
// legacy contract at the call site. Civil dates and unknown wall times stay as saved.
export function beijingStamp(value?: string | null, legacyUtc = false, seconds = false) {
  if (!value) return '未记录'
  if (!/^\d{4}-\d\d-\d\d[T ]\d\d:\d\d/.test(value)) return value
  const timestamp = value.replace(' ', 'T')
  const hasOffset = /(?:Z|[+-]\d\d:\d\d)$/i.test(timestamp)
  if (!hasOffset && !legacyUtc) return value
  const instant = Date.parse(hasOffset ? timestamp : timestamp + 'Z')
  return Number.isFinite(instant)
    ? new Date(instant + BEIJING_OFFSET_MS).toISOString().slice(0, seconds ? 19 : 16).replace('T', ' ')
    : value
}

export function timeZoneLabel(zone?: string | null) {
  if (!zone) return ''
  if (['Asia/Shanghai', 'Asia/Chongqing', 'PRC', BEIJING_TIME_ZONE, 'UTC+08:00'].includes(zone)) return '北京时间'
  if (['UTC', 'Etc/UTC', 'GMT', 'Etc/GMT'].includes(zone)) return '世界标准时间'
  const fixed = /^Etc\/GMT([+-])(\d{1,2})$/.exec(zone)
  if (fixed) return '世界标准时间' + (fixed[1] === '+' ? '减' : '加') + Number(fixed[2]) + '小时'
  try {
    const parts = new Intl.DateTimeFormat('zh-CN', { timeZone: zone, timeZoneName: 'longGeneric' }).formatToParts(0)
    return parts.find(part => part.type === 'timeZoneName')?.value || '当地时间'
  } catch { return '当地时间' }
}
