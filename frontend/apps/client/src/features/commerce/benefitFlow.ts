import { back, decodeRouteValue, destination, go, type Destination, type Query } from '../../shared/navigation'

const recordId = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i
const slug = /^[a-z][a-z0-9-]{0,39}$/
const chapterId = /^chapter-[1-9][0-9]{0,2}$/
const reportCategory = /^[\u3400-\u9fffA-Za-z-]{1,16}$/
const date = /^\d{4}-\d{2}-\d{2}$/
const favorite = /^(?:reading|report):[0-9a-f-]{36}$/i
const fact = /^\/[A-Za-z0-9_~/-]{1,120}$/
const citation = /^[A-Za-z0-9._#:/~-]{1,160}$/

function field(value: string | undefined, pattern: RegExp) {
  const decoded = decodeRouteValue(value)
  return pattern.test(decoded || '') ? decoded : undefined
}

export function benefitContext(query: Query): Query {
  const id = field(query.originId, recordId)
  if (id && query.origin === 'chat') return {
    origin: 'chat', originId: id, originMessage: field(query.originMessage, recordId),
  }
  if (id && query.origin === 'report') return {
    origin: 'report', originId: id, originChapter: field(query.originChapter, chapterId),
    originAnchor: query.originAnchor === 'report-actions' ? query.originAnchor : undefined,
  }
  if (id && query.origin === 'result') return {
    origin: 'result', originId: id, originFrom: field(query.originFrom, slug),
    originReport: field(query.originReport, recordId), originChapter: field(query.originChapter, chapterId),
    originAnchor: query.originAnchor === 'original-reading' ? query.originAnchor : undefined,
    originChat: field(query.originChat, recordId), originMessage: field(query.originMessage, recordId),
    originTemplate: field(query.originTemplate, slug), originTopic: field(query.originTopic, slug),
    originCategory: field(query.originCategory, reportCategory), originFavorite: field(query.originFavorite, favorite),
    originJournalDay: field(query.originJournalDay, date), originJournalView: field(query.originJournalView, slug),
    originFact: field(query.originFact, fact), originCitation: field(query.originCitation, citation),
  }
  if (query.origin === 'new') return {
    origin: 'new', originId: field(query.originId, /^[a-z0-9][a-z0-9-]{0,39}$/),
    originSource: field(query.originSource, recordId), originProfile: field(query.originProfile, recordId),
    originReport: field(query.originReport, recordId),
  }
  if (query.origin === 'preview' && field(query.originId, slug)) return {
    origin: 'preview', originId: field(query.originId, slug), originSource: field(query.originSource, recordId),
    originTopic: field(query.originTopic, slug), originCategory: field(query.originCategory, reportCategory),
    originFrom: query.originFrom === 'report-catalog' ? query.originFrom : undefined,
  }
  return {}
}

export function benefitDestination(origin: string, id?: string, source?: string, related?: Query) {
  return destination('commerce', origin === 'result' ? 'member' : 'index', benefitContext({
    origin, originId: id, originSource: source, originProfile: related?.profile, originReport: related?.report,
    originTopic: related?.topic, originCategory: related?.category, originFrom: related?.from,
    originChapter: related?.chapter, originMessage: related?.message, originAnchor: related?.anchor,
  }))
}

export function benefitResultDestination(id: string, query: Query) {
  return destination('commerce', 'member', benefitContext({
    origin: 'result', originId: id, originFrom: query.from, originReport: query.report,
    originChapter: query.reportChapter, originAnchor: query.reportAnchor, originChat: query.chat,
    originMessage: query.message, originTemplate: query.reportTemplate, originTopic: query.reportTopic,
    originCategory: query.reportCategory, originFavorite: query.favorite, originJournalDay: query.journalDay,
    originJournalView: query.journalView, originFact: query.fact, originCitation: query.citation,
  }))
}

export function benefitPaymentDestination(...args: Parameters<typeof benefitDestination>) {
  return { ...benefitDestination(...args), view: 'payment' }
}

export function benefitReturn(query: Query): { target: Destination; label: string } | undefined {
  const context = benefitContext(query)
  const { origin, originId: id, originSource: source, originProfile: profile, originReport: report,
    originTopic: topic, originCategory: category, originMessage: message, originChapter: chapter,
    originAnchor: anchor, originFrom: from } = context
  if (origin === 'chat') return { target: destination('ai', 'chat', { id, message }), label: message ? '返回原问题' : '返回原对话' }
  if (origin === 'new') return { target: destination('ai', 'new', { role: id, source, profile, report }), label: '返回新建对话' }
  if (origin === 'report') return { target: destination('ai', 'report', { id, chapter, anchor }), label: chapter ? '返回报告原章' : '返回原报告' }
  if (origin === 'preview') return { target: destination('ai', 'preview', { id, source, topic, category, from }), label: '返回报告预览' }
  if (origin === 'result') return {
    target: destination('account', 'result', {
      id, from, report, reportChapter: chapter, reportAnchor: anchor, chat: context.originChat, message,
      reportTemplate: context.originTemplate, reportTopic: topic, reportCategory: category, favorite: context.originFavorite,
      journalDay: context.originJournalDay, journalView: context.originJournalView,
      fact: context.originFact, citation: context.originCitation,
    }),
    label: '返回原记录',
  }
}

export function returnToBenefitTask(target: Destination) {
  const pages = getCurrentPages()
  const route = 'pages/' + target.section + '/index'
  for (let delta = 1; delta < pages.length; delta++) {
    const previous = pages.at(-1 - delta) as (typeof pages)[number] & { options?: Query; $page?: { options?: Query } }
    const options = previous.options || previous.$page?.options
    const matches = (key: string) => !target.query?.[key] || decodeRouteValue(options?.[key]) === target.query[key]
    const source = decodeRouteValue(options?.source)
    if (previous.route === route && options && (decodeRouteValue(options.view) || 'index') === target.view
      && matches('id') && matches('role') && (!source || matches('source'))) {
      return delta === 1 ? back(target) : uni.navigateBack({ delta })
    }
    if (previous.route !== 'pages/commerce/index') break
  }
  return go(target, 'replace')
}
