import { periodEventTitle, type PersonalPeriod } from '../charts/personalPeriod'
import { addFact, addPart, documentFor } from '../divination/interpretation'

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
