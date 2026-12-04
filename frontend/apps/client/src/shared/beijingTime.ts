export const BEIJING_TIME_ZONE = 'Etc/GMT-8'
export const BEIJING_OFFSET_MS = 8 * 60 * 60 * 1000

export function beijingDay(instant = new Date()) {
  return new Date(instant.getTime() + BEIJING_OFFSET_MS).toISOString().slice(0, 10)
}

// MySQL UTC datetime fields from the older API may have no offset. Supply that
// legacy contract at the call site. Civil dates and unknown wall times stay as saved.
export function beijingStamp(value: string, legacyUtc = false) {
  if (!/^\d{4}-\d\d-\d\d[T ]\d\d:\d\d/.test(value)) return value
  const timestamp = value.replace(' ', 'T')
  const hasOffset = /(?:Z|[+-]\d\d:\d\d)$/i.test(timestamp)
  if (!hasOffset && !legacyUtc) return value
  const instant = Date.parse(hasOffset ? timestamp : timestamp + 'Z')
  return Number.isFinite(instant)
    ? new Date(instant + BEIJING_OFFSET_MS).toISOString().slice(0, 16).replace('T', ' ')
    : value
}
