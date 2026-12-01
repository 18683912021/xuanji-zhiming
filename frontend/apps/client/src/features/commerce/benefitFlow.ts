import { back, decodeRouteValue, destination, go, type Destination, type Query } from '../../shared/navigation'

const recordId = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i
const slug = /^[a-z][a-z0-9-]{0,39}$/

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
    return {
      origin: 'preview', originId: query.originId,
      originSource: recordId.test(query.originSource || '') ? query.originSource : undefined,
      originTopic: slug.test(query.originTopic || '') ? query.originTopic : undefined,
      originCategory: slug.test(query.originCategory || '') ? query.originCategory : undefined,
    }
  }
  return {}
}

export function benefitDestination(origin: string, id?: string, source?: string, related?: { profile?: string; report?: string; topic?: string; category?: string }) {
  return destination('commerce', origin === 'result' ? 'member' : 'index', benefitContext({
    origin, originId: id, originSource: source, originProfile: related?.profile, originReport: related?.report,
    originTopic: related?.topic, originCategory: related?.category,
  }))
}

export function benefitPaymentDestination(...args: Parameters<typeof benefitDestination>) {
  return { ...benefitDestination(...args), view: 'payment' }
}

export function benefitReturn(query: Query): { target: Destination; label: string } | undefined {
  const { origin, originId: id, originSource: source, originProfile: profile, originReport: report,
    originTopic: topic, originCategory: category } = benefitContext(query)
  if (origin === 'chat') return { target: destination('ai', 'chat', { id }), label: '返回原对话' }
  if (origin === 'new') return { target: destination('ai', 'new', { role: id, source, profile, report }), label: '返回新建对话' }
  if (origin === 'report') return { target: destination('ai', 'report', { id }), label: '返回原报告' }
  if (origin === 'preview') return { target: destination('ai', 'preview', { id, source, topic, category }), label: '返回报告预览' }
  if (origin === 'result') return { target: destination('account', 'result', { id }), label: '返回原体验' }
}

export function returnToBenefitTask(target: Destination) {
  const pages = getCurrentPages()
  const previous = pages[pages.length - 2] as (typeof pages)[number] & { options?: Query; $page?: { options?: Query } } | undefined
  const options = previous?.options || previous?.$page?.options
  const route = 'pages/' + target.section + '/index'
  if (previous?.route === route && options && decodeRouteValue(options.view) === target.view
    && (!target.query?.id || decodeRouteValue(options.id) === target.query.id)
    && (!target.query?.role || decodeRouteValue(options.role) === target.query.role)) return back(target)
  return go(target, 'replace')
}
