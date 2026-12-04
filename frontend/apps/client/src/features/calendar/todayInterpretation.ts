import type { Fortune } from '../catalog/remote'
import { signById } from '../catalog/zodiac'
import { aspectTitle, type PersonalDaily } from '../charts/personalDaily'
import { periodEventTitle, type PersonalPeriod } from '../charts/personalPeriod'
import { addFact, addPart, documentFor } from '../divination/interpretation'

const periodNames = { today: '今日', tomorrow: '明日', week: '本周', month: '本月', year: '今年' }

export function fortuneReading(f: Fortune) {
  const published = f.availability === 'published'
  const scope = [signById(f.sign).name, periodNames[f.period], published ? '本期星座运势' : '星座基础图鉴'].join(' · ')
  const doc = documentFor([f.sign, f.period, f.start_date, f.timezone, f.content_version, f.revision].join('/'),
    'public', f.content_version, scope, f.summary, f.action || '')
  const fact = (path: string, label: string, value: string) => addFact(doc, path, label, value, '', '编辑来源', 'fortune')
  const source = fact('/source', '稿件来源', f.source)
  const dates = [fact('/start_date', '本期开始', f.start_date), fact('/end_date', '本期结束', f.end_date),
    fact('/timezone', '查询时区', f.timezone)]
  if (!published) doc.notice = '查询区间暂无已发布稿件，以下文字来自常驻星座图鉴。'
  addPart(doc, 'edition', published ? '本期怎样使用这条建议' : '图鉴里的日常观察', f.summary, f.basis || '', f.action || '',
    [source, ...dates, fact('/summary', '编辑原文', f.summary), ...(f.revision ? [fact('/revision', '稿件版次', String(f.revision))] : [])])
  const index = f.sections.findIndex(section => section.id === f.primary_topic)
  const section = f.sections[index]
  if (section) addPart(doc, 'topic', section.title, section.content, '', '',
    [fact('/sections/' + index + '/content', section.title, section.content), source])
  if (f.review_points?.length) {
    const points = f.review_points
    addPart(doc, 'review', '按本期节奏回看', points.map(p => p.label + ' · ' + p.content).join('\n'), '', '',
      points.map((p, i) => fact('/review_points/' + i + '/content', p.label, p.content)))
  }
  return doc
}

export function dailyReading(day: PersonalDaily, name: string) {
  const doc = documentFor([name, day.day, day.timezone, day.source_revision].join('/'), day.sample ? 'example' : 'owner',
    day.rules_version, [name, day.day, day.timezone].join(' · '), day.editorial.theme, day.editorial.focus)
  const fact = (path: string, label: string, value: string) => addFact(doc, path, label, value, '', '本次日行运', 'result')
  const refs = [fact('/day_start', '当地日开始 · UTC', day.day_start), fact('/day_end', '当地日结束 · UTC', day.day_end),
    ...(day.facts.natal.mode ? [fact('/facts/natal/mode', '本命资料精度', day.facts.natal.mode)] : []), fact('/facts/total', '当天相位条数', String(day.facts.total))]
  addPart(doc, 'day', '当天的观察范围', day.editorial.theme, day.editorial.focus, '', refs)
  const first = day.facts.events[0]
  if (first) addPart(doc, 'aspect', aspectTitle(first), day.editorial.note || aspectTitle(first),
    '当地观测时刻 ' + first.observed_local, '', [fact('/facts/events/0/observed_local', '当地观测', first.observed_local),
      fact('/facts/events/0/orb', '相位偏差', first.orb + '°'), fact('/ephemeris_version', '星历版本', day.ephemeris_version)])
  return doc
}

export function periodReading(p: PersonalPeriod) {
  const doc = documentFor([p.subject.id, p.subject.revision, p.start, p.period, p.timezone].join('/'),
    p.subject.kind === 'sample' ? 'example' : 'owner', p.version,
    [p.subject.name, p.start + ' 至 ' + p.end, p.timezone].join(' · '), p.theme, p.action)
  const fact = (path: string, label: string, value: string) => addFact(doc, path, label, value, '', '本期计算', 'result')
  addPart(doc, 'scope', '这段时间可以观察什么', p.summary, p.scope, p.action, [
    fact('/subject/revision', '本命来源版本', p.subject.revision), fact('/utc_start', '计算开始 · UTC', p.utc_start),
    fact('/utc_end', '计算结束 · UTC', p.utc_end), fact('/count', '本期精确相位数', String(p.count))])
  const event = p.events[0]
  if (event) addPart(doc, 'event', periodEventTitle(event), '这次相位在当地 ' + event.local + ' 达到精确。',
    '可打开相位条目回看这一天的变化。', '', [fact('/events/0/local', '当地精确时刻', event.local),
      fact('/events/0/exact_at', '精确时刻 · UTC', event.exact_at), fact('/ephemeris_version', '星历版本', p.ephemeris_version)])
  return doc
}
