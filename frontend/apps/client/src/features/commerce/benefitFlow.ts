import { destination, type Destination, type Query } from '../../shared/navigation'

const recordId = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i

export function benefitContext(query: Query): Query {
  const id = recordId.test(query.originId || '') ? query.originId : undefined
  if (id && ['chat', 'report', 'result'].includes(query.origin || '')) return { origin: query.origin, originId: id }
  if (query.origin === 'new') return {
    origin: 'new', originId: /^[a-z0-9][a-z0-9-]{0,39}$/.test(query.originId || '') ? query.originId : undefined,
    originSource: recordId.test(query.originSource || '') ? query.originSource : undefined,
    originProfile: recordId.test(query.originProfile || '') ? query.originProfile : undefined,
    originReport: recordId.test(query.originReport || '') ? query.originReport : undefined,
  }
  if (query.origin === 'preview' && /^[a-z][a-z0-9-]{0,31}$/.test(query.originId || '')) {
    return { origin: 'preview', originId: query.originId, originSource: recordId.test(query.originSource || '') ? query.originSource : undefined }
  }
  return {}
}

export function benefitDestination(origin: string, id?: string, source?: string, related?: { profile?: string; report?: string }) {
  return destination('commerce', 'member', benefitContext({ origin, originId: id, originSource: source, originProfile: related?.profile, originReport: related?.report }))
}

export function benefitReturn(query: Query): { target: Destination; label: string } | undefined {
  const { origin, originId: id, originSource: source, originProfile: profile, originReport: report } = benefitContext(query)
  if (origin === 'chat') return { target: destination('ai', 'chat', { id }), label: '返回原对话' }
  if (origin === 'new') return { target: destination('ai', 'new', { role: id, source, profile, report }), label: '返回新建对话' }
  if (origin === 'report') return { target: destination('ai', 'report', { id }), label: '返回原报告' }
  if (origin === 'preview') return { target: destination('ai', 'preview', { id, source }), label: '返回报告预览' }
  if (origin === 'result') return { target: destination('account', 'result', { id }), label: '返回原体验' }
}
