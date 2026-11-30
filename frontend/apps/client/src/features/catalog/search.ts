import { concerns } from './concerns'
import { tools, toolCollections, type Tool } from './tools'
import { urlFor, type Destination } from '../../shared/navigation'

const byDestination = new Map(tools.map(tool => [urlFor(tool.to), tool]))
const collectionNames = new Map(toolCollections.map(collection => [collection.id, collection.title]))
const normalize = (value: string) => value.normalize('NFKC').toLowerCase().trim()

export function catalogWords(query: string) {
  return [...new Set(normalize(query).split(/[\s,，、。；;／/]+/).filter(Boolean))]
}

export function catalogTool(target: Destination) {
  const exact = byDestination.get(urlFor(target))
  if (exact) return exact
  if (target.section === 'charts' && target.view === 'bazi' && target.query?.chapter === 'relations') {
    return tools.find(tool => tool.to.section === 'charts' && tool.to.view === 'match-bazi')
  }
  return tools.find(tool => tool.to.section === target.section && tool.to.view === target.view)
}

function score(words: string[], title: string, aliases: string[], fields: (string | undefined)[]) {
  const terms = [title, ...aliases].map(normalize)
  const body = fields.filter(Boolean).map(field => normalize(field!))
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

export function searchTools(words: string[], collections: string[]) {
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
    if (!tool.collection || !collections.includes(tool.collection)) return []
    const rank = score(words, tool.title, tool.aliases || [], [tool.description, tool.keywords, context, collectionNames.get(tool.collection)])
    return rank < 0 ? [] : [{ tool, rank, index, key: urlFor(tool.to) }]
  }).sort((a, b) => Number(a.tool.status === '示例') - Number(b.tool.status === '示例') || b.rank - a.rank || a.index - b.index)
    .filter(({ key }) => {
      if (seen.has(key)) return false
      seen.add(key)
      return true
    }).map(({ tool }) => tool)
}
