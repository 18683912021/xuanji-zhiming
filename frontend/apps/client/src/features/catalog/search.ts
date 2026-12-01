import { concerns } from './concerns'
import { tools, toolCollections, type Tool } from './tools'
import { urlFor, type Destination } from '../../shared/navigation'

const collectionNames = new Map(toolCollections.map(collection => [collection.id, collection.title]))
const normalize = (value: string) => value.normalize('NFKC').toLowerCase().trim()

export function catalogDestinationKey(target: Destination) {
  const { from, resume, ...query } = target.query || {}
  let view = target.view
  if (target.section === 'charts') {
    if (view === 'match-bazi') { view = 'bazi'; query.chapter = 'relations' }
    if (view === 'bazi' && query.chapter === 'natal') delete query.chapter
    if (view === 'mansion' && query.mode === 'day') delete query.mode
  }
  return urlFor({ ...target, view, query: Object.fromEntries(Object.keys(query).sort().map(key => [key, query[key]])) })
}

const byDestination = new Map(tools.map(tool => [catalogDestinationKey(tool.to), tool]))

export function catalogWords(query: string) {
  return [...new Set(normalize(query).split(/[\s,，、。；;／/]+/).filter(Boolean))]
}

export function catalogTool(target: Destination) {
  const exact = byDestination.get(catalogDestinationKey(target))
  if (exact) return exact
  if (target.section === 'charts' && target.view === 'bazi' && target.query?.chapter === 'relations') {
    return tools.find(tool => tool.to.section === 'charts' && tool.to.view === 'match-bazi')
  }
  return tools.find(tool => tool.to.section === target.section && tool.to.view === target.view)
}

function score(words: string[], title: string, aliases: string[], fields: (string | undefined)[]) {
  const terms = [title, ...aliases].map(normalize)
  const body = fields.filter(Boolean).map(field => normalize(field!))
  const phrase = words.join(' ')
  if (phrase && terms[0] === phrase) return 1000
  if (phrase && terms.includes(phrase)) return 500
  let rank = 0
  for (const word of words) {
    if (terms[0] === word) rank += 10
    else if (terms.includes(word)) rank += 8
    else if (terms.some(term => term.includes(word))) rank += 5
    else if (body.some(field => field.includes(word))) rank += 2
    else return -1
  }
  return rank
}

export function searchConcerns(words: string[]) {
  return concerns.filter(item => score(words, item.title, [], [item.description, item.keywords]) >= 0)
}

export function searchTools(words: string[], collections: string[], accepts: (tool: Tool) => boolean = () => true) {
  const entries: { tool: Tool; context?: string }[] = tools.map(tool => ({ tool }))
  if (words.length) {
    for (const concern of concerns) {
      for (const action of concern.actions) {
        const base = catalogTool(action.to)
        if (!base) continue
        entries.push({ tool: { ...base, ...action }, context: concern.title + ' ' + concern.keywords })
      }
    }
  }
  const seen = new Set<string>()
  return entries.flatMap(({ tool, context }, index) => {
    if (!tool.collection || !collections.includes(tool.collection) || !accepts(tool)) return []
    const rank = score(words, tool.title, tool.aliases || [], [tool.description, tool.keywords, tool.subtitle, tool.needs, context, collectionNames.get(tool.collection)])
    return rank < 0 ? [] : [{ tool, rank, index, key: catalogDestinationKey(tool.to) }]
  }).sort((a, b) => b.rank - a.rank || Number(a.tool.status === '示例') - Number(b.tool.status === '示例')
    || (a.tool.priority ?? 100) - (b.tool.priority ?? 100) || a.index - b.index)
    .filter(({ key }) => {
      if (seen.has(key)) return false
      seen.add(key)
      return true
    }).map(({ tool }) => tool)
}
