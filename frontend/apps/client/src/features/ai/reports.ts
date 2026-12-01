import { api, ApiError, identity, live } from '../../shared/api'
import { destination, type Page } from '../../shared/navigation'
import type { Reading } from '../divination/records'
import { reports, type Report, type ReportSection } from './state'

export interface ReportSource {
  kind: string
  title: string
  summary: string
  version: string
  template_version?: string
  reading_id?: string
  reading_created_at?: string
}
export interface ReportTemplate {
  id: string
  name: string
  category: string
  description: string
  requires: string
  section: Page
  view: string
  version: string
  source_kind?: string
  topic?: string | null
  sample_summary?: string | null
  quota: string
  base_available: boolean
  ai_available: boolean
}
interface ApiReport {
  id: string
  reading_id: string | null
  template: string
  title: string
  category: string
  source: ReportSource
  sections: ReportSection[]
  created_at: string
  polish?: { notes: NonNullable<Report['polish']> } | null
}

export function templateForReading(item: Reading) {
  const kind = item.kind === 'bazi-study'
    ? (item.studyChapter === 'relations' ? 'match-bazi' : 'bazi')
    : item.kind === 'daily' ? 'tarot' : item.kind
  return ['astro', 'bazi', 'match-bazi', 'tarot', 'liuyao'].includes(kind) ? kind : 'review'
}

export function allowsReport(template: ReportTemplate, item: Reading) {
  const source = template.source_kind || template.id
  if (!item.online) return false
  if (source === 'daily') return item.kind === 'daily'
  return source === 'review' || templateForReading(item) === source
}

export const loadReportTemplates = () => api<ReportTemplate[]>('/reports/templates')
export const loadReportExample = (id: string) =>
  api<{ source: ReportSource; sections: ReportSection[] }>('/reports/templates/' + id + '/example')

function project(value: ApiReport): Report {
  return {
    id: value.id, template: value.template, title: value.title, category: value.category,
    source: value.reading_id ? {
      id: value.reading_id, kind: 'reading', title: value.source.title, summary: value.source.summary,
      to: destination('account', 'result', { id: value.reading_id }),
    } : undefined,
    sourceMeta: value.source,
    polish: value.polish?.notes,
    sections: value.sections, createdAt: value.created_at.slice(0, 10), online: true,
  }
}

function remember(item: Report, owner?: string) {
  if (identity.value?.id === owner) {
    reports.write([item, ...reports.state.value.filter((value) => value.id !== item.id)])
    return item
  }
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
  try {
    return remember(project(await api<ApiReport>('/reports/' + id)), user.id)
  } catch (cause) {
    if (cause instanceof ApiError && cause.status === 404 && identity.value?.id === user.id)
      reports.write(reports.state.value.filter(item => item.id !== id))
    throw cause
  }
}

export async function generateRemoteReport(template: ReportTemplate, readingId: string, key: string) {
  const owner = identity.value?.id
  return remember(project(await api<ApiReport>('/reports', {
    method: 'POST', body: { template: template.id, template_version: template.version, reading_id: readingId }, key,
  })), owner)
}

export async function polishRemoteReport(report: Report) {
  const owner = identity.value?.id
  const result = await api<{ notes: NonNullable<Report['polish']> }>('/reports/' + report.id + '/polish', { method: 'POST' })
  return remember({ ...report, polish: result.notes }, owner)
}

export async function deleteRemoteReport(id: string) {
  const owner = identity.value?.id
  await api('/reports/' + id, { method: 'DELETE' })
  if (identity.value?.id === owner) reports.write(reports.state.value.filter((item) => item.id !== id))
}
