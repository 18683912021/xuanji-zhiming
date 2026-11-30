import { api, identity, live } from '../../shared/api'
import { readingContext, reports, type Report } from './state'
import type { Reading } from '../divination/records'

interface ApiReport {
  id: string
  reading_id: string | null
  template: string
  title: string
  category: string
  sections: Report['sections']
  created_at: string
}

export const onlineTemplates = ['astro', 'bazi', 'match-bazi', 'review']

export function baziReportSections(reading: Reading, template: string): Report['sections'] | undefined {
  if (template === 'bazi' && reading.bazi) {
    const chart = reading.bazi
    return [
      { title: '命盘概览', content: '日主 ' + (chart.dayMaster || '待确定') },
      { title: '四柱结构', content: chart.pillars.map((item) => item.label + ' ' + item.text + ' · 藏干 ' + item.hidden).join('\n') },
      { title: '五行统计', content: Object.entries(chart.elements || {}).map(([name, count]) => name + ' ' + count).join('、')
        || '当前记录尚无五行统计。' },
      ...(chart.majorCycles?.status === 'ready' ? [{
        title: '大运',
        content: chart.majorCycles.periods.map((period) => period.ganzhi + ' 自 ' + period.start.slice(0, 10)).join('、')
          + '。交运日按 UTC+08:00 列出。',
      }] : []),
    ]
  }
  if (template === 'match-bazi' && reading.baziPair) {
    const pair = reading.baziPair
    return [
      ...[pair.first, pair.second].map((side, index) => ({
        title: index ? '乙方命盘' : '甲方命盘',
        content: side.name + ' · 日主 ' + (side.chart.dayMaster || '待确定') + '\n'
          + side.chart.pillars.map((item) => item.label + ' ' + item.text).join('、'),
      })),
      { title: '双方干支对照', content: pair.relations.map((item) =>
        item.type + ' · ' + item.pair + '（甲方' + item.left + '与乙方' + item.right + '）').join('\n')
        || '已确定的柱中未找到本报告列示的合、冲、害。' },
    ]
  }
}

function project(value: ApiReport): Report {
  return {
    id: value.id, template: value.template, title: value.title, category: value.category,
    source: readingContext(value.reading_id || undefined),
    sections: value.sections, createdAt: value.created_at.slice(0, 10), online: true,
  }
}

function remember(item: Report) {
  reports.write([item, ...reports.state.value.filter((value) => value.id !== item.id)])
  return item
}

export async function refreshReports() {
  const user = identity.value
  if (!live || !user || user.is_guest) return
  const result = await api<ApiReport[]>('/reports?limit=100')
  if (identity.value?.id === user.id)
    reports.write([...result.map(project), ...reports.state.value.filter((item) => !item.online)])
}

export async function hydrateReport(id: string) {
  const user = identity.value
  if (!live || !user || user.is_guest || !/^[a-f0-9-]{36}$/i.test(id)) return
  const item = project(await api<ApiReport>('/reports/' + id))
  if (identity.value?.id === user.id) remember(item)
}

export async function generateRemoteReport(template: string, readingId: string, key: string) {
  return remember(project(await api<ApiReport>('/reports', {
    method: 'POST', body: { template, reading_id: readingId }, key,
  })))
}

export async function deleteRemoteReport(id: string) {
  await api('/reports/' + id, { method: 'DELETE' })
  reports.write(reports.state.value.filter((item) => item.id !== id))
}
