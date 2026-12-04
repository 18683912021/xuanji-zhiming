import { beijingStamp } from '../../shared/beijingTime'
import { reportSectionText } from '../../shared/readingText'
import { api, ApiError, identity, live } from '../../shared/api'
import { natalDestination } from '../charts/natal'
import { destination, type Page } from '../../shared/navigation'
import type { Reading } from '../divination/records'
import type { Context } from './state'
import { reports, type Report, type ReportEvidence, type ReportSection } from './state'

export interface ReportSource {
  kind: string
  title: string
  summary: string
  version: string
  template_version?: string
  reading_id?: string
  reading_created_at?: string
  reading_day?: string | null
  object?: string | null
  input_source?: string | null
  next_action?: string | null
  topic?: string | null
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
  delivery?: string
  chapters?: string[]
  base_available: boolean
  ai_available: boolean
}
export interface ReportParticipation {
  version: string
  generated: Partial<Record<string, number>>
  feedback: Partial<Record<string, { respondents: number; helpful: number }>>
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
  return ['astro', 'bazi', 'match-bazi', 'tarot', 'liuyao', 'ziwei'].includes(kind) ? kind : 'review'
}

export function allowsReport(template: ReportTemplate, item: Reading) {
  const source = template.source_kind || template.id
  if (!item.online) return false
  if (source === 'daily') return item.kind === 'daily'
  return source === 'review' ? item.saved : templateForReading(item) === source
}

export function reportEvidenceTarget(source: Context, reportId?: string, evidence?: ReportEvidence, insight?: string, chapter?: string, anchor?: 'original-reading') {
  const section = chapter || (evidence && 'chapter-' + evidence.id.split('.')[0])
  const back = { report: reportId, reportChapter: section, reportAnchor: anchor }
  const insightId = evidence?.insight_id || insight
  if (insightId) return destination('charts', 'bazi', { snapshot: source.id, insight: insightId, ...back })
  const planet = /^\/planets\/(\d+)(?:\/range)?$/.exec(evidence?.path || '')
  if (planet) return natalDestination({ kind: 'snapshot', id: source.id }, { ...back, planetIndex: planet[1], pane: 'data', table: 'planets' })
  const palace = /^\/palaces\/(\d+)(?:\/|$)/.exec(evidence?.path || '')
  if (palace) return destination('charts', 'ziwei', { snapshot: source.id, tab: 'natal', palace: palace[1], ...back })
  return destination('account', 'result', { id: source.id, ...back, fact: evidence?.path || undefined, citation: evidence?.id })
}

export interface ChapterFact {
  title: string; label: string; excerpt: string; original: string | null; path: string | null; reading_id: string | null
}
export function getChapterFact(report: string, chapter: string, citation: string) {
  return api<ChapterFact>('/reports/' + encodeURIComponent(report) + '/chapters/' + encodeURIComponent(chapter)
    + '/evidence/' + encodeURIComponent(citation))
}

export const loadReportTemplates = () => api<ReportTemplate[]>('/reports/templates')
export const loadReportParticipation = () => api<ReportParticipation>('/reports/participation')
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
    sections: value.sections.map(part => ({ ...part, content: reportSectionText(part) })),
    createdAt: beijingStamp(value.created_at, true).slice(0, 10),
    createdTime: value.created_at, online: true,
  }
}

function remember(item: Report, owner?: string) {
  if (identity.value?.id === owner) {
    reports.write([item, ...reports.state.value.filter((value) => value.id !== item.id)]
      .sort((a, b) => (b.createdTime || b.createdAt).localeCompare(a.createdTime || a.createdAt)))
    return item
  }
}

export const reportPageSize = 24
export async function loadReportHistory(search: string, category: string, offset: number, limit = reportPageSize) {
  const query = `?limit=${limit}&offset=${offset}`
    + (search ? '&search=' + encodeURIComponent(search) : '') + (category ? '&category=' + encodeURIComponent(category) : '')
  return (await api<ApiReport[]>('/reports' + query)).map(project)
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

export async function loadMatchingReports(template: string, readingId: string) {
  const query = '?template=' + encodeURIComponent(template) + '&reading_id=' + encodeURIComponent(readingId)
  return (await api<ApiReport[]>('/reports/matching' + query)).map(project)
}

export async function generateRemoteReport(template: string, version: string, readingId: string, key: string) {
  const owner = identity.value?.id
  return remember(project(await api<ApiReport>('/reports', {
    method: 'POST', body: { template, template_version: version, reading_id: readingId, reuse_existing: true }, key,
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
