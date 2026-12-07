import lightCopy from '../../../../../../backend/app/readings/light_deep.json'
import { bookCatalog, diceFaces } from './lightDraw'
import focusCopy from '../../../../../../backend/app/readings/liuyao_deep.json'
import { hexagram, isMoving, yaoLabels, yaoNames } from './liuyao'
import { accountStore, api, ApiError, identity } from '../../shared/api'
import type { Reading } from './records'
import type { ReportSection } from '../ai/state'
import { cardPractice, cards, spreads, tarotEditorial, tarotVersion } from './tarot'
import { usedSituation, type Situation } from './situation'

export type InterpretationPreview = { scope: string; summary: string; action: string; content_version: string }
export type Fact = { id: string; label: string; value: string; source: string; path: string; kind: string; rule: string }
export type Part = { id: string; title: string; meaning: string; scene: string; action: string; evidence_ids: string[]; scope: string; version: string }
export interface Interpretation extends InterpretationPreview {
  reading_id: string; audience: 'owner' | 'example' | 'local' | 'report' | 'public'; schema_version: number
  snapshot_version?: number | null; rules_version: string; sections: Part[]; facts: Fact[]
  notice: string; context: Situation; created_at?: string | null
  sources?: {name: string; scope: string; version?: string | null}[]
}

export function documentFor(id: string, audience: Interpretation['audience'], version: string, scope: string, summary: string, action: string): Interpretation {
  return { reading_id: id, audience, schema_version: 1, rules_version: version, content_version: 'deep-1',
    scope, summary, action, sections: [], facts: [], notice: '', context: {} }
}
export function addFact(doc: Interpretation, path: string, label: string, value: string, rule = '', kind = '记录事实', source = 'local') {
  const id = source + ':' + path
  if (!doc.facts.some(f => f.id === id)) doc.facts.push({ id, source, path, label, value, kind, rule })
  return id
}
export function addPart(doc: Interpretation, id: string, title: string, meaning: string, scene: string, action: string, evidence_ids: string[]) {
  if (evidence_ids.length && doc.sections.length < 3)
    doc.sections.push({ id, title, meaning, scene, action, evidence_ids, scope: doc.scope, version: doc.content_version })
}
export const starRecord: Reading = {
  id: 'example:star', tarotTopic: 'relationships', kind: 'tarot', title: '星星 · 正位', version: tarotVersion,
  topic: '一直想跟朋友修复关系，今天可以从哪一步开始？', situation: { relationship: '朋友' },
  summary: '此刻 · 星星正位', cards: [{ index: 17, position: '此刻', name: '星星', reversed: false, meaning: cards[17]![1] }],
  date: '', createdAt: '', note: '', saved: false, sections: [],
}

function tarotParts(doc: Interpretation, r: Reading) {
  const spread = r.source?.query?.spread || 'single'
  const rows = (r.cards || []).flatMap((card, i) => {
    const practice = cardPractice(card.index, card.reversed)
    const entry = cards[card.index]
    if (!entry || !practice || typeof card.reversed !== 'boolean' || (card.name && card.name !== entry[0])) return []
    const meaning = card.meaning || r.sections[i]?.content || entry[card.reversed ? 2 : 1]!
    const ref = addFact(doc, '/cards/' + i, card.position, entry[0] + ' · ' + (card.reversed ? '逆位' : '正位'),
      meaning + practice.limit, '保存的牌面', r.online || doc.audience === 'example' ? 'result' : 'local')
    return [{ ...practice, name: entry[0], ...card, meaning, ref }]
  })
  if (!rows.length) return
  const [a, b, c] = rows
  if (!a) return
  const scene = (tarotEditorial.scenes as Record<string,string>)[r.tarotTopic || ''] || ''
  const refs = rows.map(row => row.ref)
  const recipe = spreads.find(s => s.id === spread)
  doc.scope = [doc.audience === 'example' ? '公开示例' : '', r.kind === 'daily' ? r.date + ' · 每日一牌' : recipe?.name].filter(Boolean).join(' · ')
  doc.summary = r.dailyText?.insight || a.meaning
  doc.action = r.dailyText?.action || a.action
  if (recipe && rows.length < recipe.positions.length) doc.notice = '只保留了部分牌位，以下按已确认的牌解读。'
  if (!b || !c) {
    const friend = r.situation?.relationship === '朋友' || r.topic.includes('朋友')
    const repair = a.name === '星星' && !a.reversed && friend && /联系|修复|和好|开口/.test(r.topic)
    if (repair) {
      doc.summary = '今天可以先恢复一次轻松的联系，给彼此留出慢慢熟悉的空间。'
      doc.action = '发一句「刚想起你，最近怎么样？」让对方自己选择何时回应。'
      refs.push(addFact(doc, r.online || doc.audience === 'example' ? '/question' : '/topic', '这次想问的事', r.topic, '', '本人自述', r.online || doc.audience === 'example' ? 'request' : 'local'))
    } else if (r.tarotTopic === 'career') doc.action = '选工作里一件尚未完成的小事。' + a.action
    else if (['relationships','love'].includes(r.tarotTopic || '')) doc.action = '从最近一次交流开始。' + a.action
    addPart(doc, 'position', a.position + ' · ' + a.theme, doc.summary, repair ? '如果回得慢，先观察几次真实交流，再决定要不要谈上次的不愉快。' : scene, doc.action, refs)
    return
  }
  let titles = [a.position, b.position, c.position]
  if (spread === 'choices') {
    const [one, two] = r.tarotChoices || [a.position, b.position]
    doc.summary = (r.tarotCriterion ? '按「' + r.tarotCriterion + '」' : '用同一项标准') + '比较「' + one + '」的' + a.theme + '和「' + two + '」的' + b.theme + '。'
    doc.action = '两边各试相同的时长，记下投入，再对照「' + c.theme + '」。'
    titles = [one, two, '用同一把尺衡量']
    if (r.tarotChoices) r.tarotChoices.forEach((name, i) => refs.push(addFact(doc, '/tarotChoices/' + i, '方案 ' + (i ? 'B' : 'A'), name)))
    if (r.tarotCriterion) refs.push(addFact(doc, '/tarotCriterion', '共同标准', r.tarotCriterion))
  } else if (spread === 'relationship') {
    doc.summary = '先说清自己在「' + a.theme + '」上的需要，再向对方核实「' + b.theme + '」是否也是关注点。'
    doc.action = '围绕「' + c.theme + '」问一句「你希望我们先从哪件小事说起？」'
  } else if (spread === 'timeline') {
    doc.summary = '从过去的「' + a.theme + '」出发，眼下先调整「' + b.theme + '」。'
    doc.action = b.action
  } else {
    doc.summary = '回想「' + a.theme + '」带来的一次进展，再看看阻力和「' + b.theme + '」是否有关。'
    doc.action = c.action
  }
  const contrast = a.reversed === b.reversed ? '前两张方向相同，可以从两种角度核对同一件事。' : '前两张方向不同，一处可动手，另一处值得先核实条件。'
  addPart(doc, 'first', titles[0]!, a.meaning, scene, a.action, [a.ref, ...refs.slice(3)])
  addPart(doc, 'second', titles[1]!, spread === 'relationship' ? '可以问问这条线索是否贴近对方的经验。' : b.meaning, contrast + a.theme + '与' + b.theme + '分别落在哪件事上？', b.action, refs.slice(0,2))
  addPart(doc, 'together', titles[2]!, doc.summary, spread === 'timeline' ? '若延续当前做法，下次观察「' + c.theme + '」是否出现变化。' : c.meaning, doc.action, refs)
}

function liuyaoParts(doc: Interpretation, r: Reading) {
  const chart = r.liuyao
  const lines = chart?.lines || r.lines
  if (lines?.length !== 6 || !lines.every(v => [6,7,8,9].includes(v))) return
  const analysis = chart?.analysis
  const focus = analysis?.focus
  const remote = r.online || r.id.startsWith('example:')
  const source = remote ? 'result' : 'local'
  const prefix = remote ? '/analysis' : '/liuyao/analysis'
  const positions = focus?.positions || []
  const moving = lines.map((v,i) => isMoving(v) ? i : -1).filter(i => i >= 0)
  const refs = lines.map((v,i) => addFact(doc, '/lines/' + i, yaoNames[i]!, v + ' · ' + yaoLabels[v],
    '由初到上记录。6 与 9 翻转阴阳。', '保存的爻值', source))
  const copy = (focusCopy as Record<string, string[] | undefined>)[focus?.topic || r.castContext?.topic || '']
  const base = chart?.hexagram || hexagram(lines)
  const movingNames = moving.map(i => yaoNames[i]).join('、')
  doc.scope = [focus?.label, base].filter(Boolean).join(' · ')
  doc.content_version = 'deep-3'
  const field = focus?.kin ? 'kin' : 'role'
  const names: string[] = []
  const candidates = [...new Set(positions)].flatMap(n => {
    const line = analysis?.base?.lines?.[n-1]
    if (!line || !refs[n-1]) return []
    const value = line[field]
    if (!value || (field === 'kin' ? value !== focus?.kin : !['世','应'].includes(value))) return []
    names.push(field === 'kin' ? line.name : line.name + '（' + value + '）')
    return [refs[n-1]!, addFact(doc, prefix + '/base/lines/' + (n-1) + '/' + field,
      line.name + (field === 'kin' ? '六亲' : '所处位置'), value, focus?.reason, field === 'kin' ? '传统取用' : '世应', source)]
  })
  const category = focus ? [addFact(doc, prefix + '/focus/topic', '所问事项', focus.label, focus.reason, '传统取用', source)] : []
  doc.summary = names.length ? '本次起得' + base + '，先看' + names.join('、') + '与所问事项的关系。'
    : focus?.kin ? base + '里未找到与本次所问对应的' + focus.kin + '爻。'
    : '本次起得' + base + '，' + (movingNames ? movingNames + '动。' : '六爻均静。')
  doc.action = names.length && copy ? copy.join('')
    : names.length ? '用' + names.join('和') + '作为两个观察位置。先说清自己已确认的一项条件，再问对方是否同意这一点。'
    : movingNames ? '先核对' + movingNames + '在记录里的原值和变化，再考虑把哪一项现实条件重新确认一遍。'
    : '先核对保存的六爻记录，确认由初爻到上爻的顺序。'
  const notice = names.length && focus?.kin
    ? names.join('、') + '同属' + focus.kin + '，均列作观察候选。'
    : names.length ? '先看本卦的' + names.join('和') + '。把手里能确认的事实与需要进一步核实的条件分开记录。'
    : focus?.kin ? '本卦没有这类明现候选。' : '这份记录能还原六个爻值及其动静，缺少可核对的世应位置。'
  addPart(doc, 'focus', '这件事主要看哪里', doc.summary, notice, '', candidates.length ? [...category, ...candidates] : [...category, ...refs])
  const roles = (analysis?.base.lines || []).flatMap((l,i) => l.role ? [addFact(doc, prefix + '/base/lines/' + i + '/role', l.name + '所处位置', l.role, '世应区分两个观察位置。', '世应', source)] : [])
  const change = movingNames ? movingNames + '动' + (chart?.changedHexagram ? '，之' + chart.changedHexagram : '') + '。' : '这次是静卦，六个位置保持原阴阳。'
  addPart(doc, 'change', '发生变化的部分', change, '', '', [...(moving.length ? moving.map(i=>refs[i]!) : refs), ...roles])
  if (!analysis?.time?.day_pillar) doc.notice = '没有完整日月数据，只读已保存的爻值与变化。'
  const time = r.castContext
  const contextRefs = time ? Object.entries(time).filter(([,v])=>v).map(([k,v])=>addFact(doc,'/castContext/'+k,({topic:'所问事项',at:'起卦时刻',zone:'所选时区'} as Record<string,string>)[k]!, v!)) : []
  addPart(doc, 'verify', '现在能核实什么', doc.action, '', '', [...(candidates.length ? candidates : refs), ...roles, ...contextRefs])
}

function lightParts(doc: Interpretation, r: Reading) {
  const source = r.online ? 'result' : 'local'
  const fact = (online: string, local: string, label: string, value?: string, rule = '') => value
    ? [addFact(doc, r.online ? online : local, label, value, rule, '保存的取值', source)] : []
  if (r.kind === 'book' && r.summary) {
    const id = r.book?.entryId
    const page = bookCatalog.entries.find(p=>p.id === id && p.text === r.summary)
    const notes = page && (lightCopy.book as Record<string,string[]>)[page.id]
    doc.action = notes?.[1] || ''
    if (!page) doc.notice = '这页保留了原句，条目或版本无法完整核对。'
    addPart(doc,'question', notes ? '读完再问自己一句' : '保存的原句', notes?.[0] || r.summary,'',doc.action,[
      ...fact('/answer','/summary','保存的原句',r.summary), ...fact('/entry_id','/book/entryId','条目编号',id),
      ...fact('/content_version','/book/contentVersion','短句版本',r.book?.contentVersion)])
  } else if (r.kind === 'oracle' && r.oracle) {
    const o = r.oracle
    doc.summary = o.reading || o.verse
    doc.action = o.reflection ? '写下自己的回答：' + o.reflection : ''
    const refs = [...fact('/id','/oracle/id','签号',o.id), ...fact('/verse','/oracle/verse','本签原文',o.verse),
      ...fact('/reading','/oracle/reading','白话释义',o.reading), ...fact('/topic_label','/oracle/topic_label','主题',o.topic_label)]
    addPart(doc,'verse','把签文放回这件事',doc.summary,o.verse,doc.action,refs)
    addPart(doc,'source','这支签出自哪里',o.source,'','',[...fact('/source','/oracle/source','原创签库',o.source),
      ...fact('/library_version','/oracle/library_version','版本',o.library_version)])
  } else if (r.dice) {
    const faces = diceFaces(r.dice)
    if (!faces.length) { doc.notice = '旧记录缺少三面映射，只显示原来保存的文字。'; return }
    const [p,s,h] = faces
    if (!p || !s || !h) return
    doc.summary = '从' + p.meaning.split('。')[0] + '入手，把注意力放到' + h.meaning.split('。')[0] + '。'
    doc.action = p.id === 'mercury' && s.id === 'virgo' && String(h.id) === '3' ? '把没说清的事拆成一个具体问题，约对方确认下一步。' : s.meaning
    const refs = faces.map((f,i) => addFact(doc,r.online ? ['/planet','/sign_name','/house'][i]! : ['/dice/planet','/dice/sign','/dice/house'][i]!,
      ['动力','表达方式','生活场景'][i]!,f.label,f.meaning,'骰面与项目映射', source))
    addPart(doc,'three-faces','三面合起来怎么试',doc.summary,s.meaning,doc.action,refs)
  } else if (r.personality) {
    const v = r.personality
    const ranked = v.axes.map((a,i)=>({a,i})).sort((x,y)=>Math.abs(y.a.left_score-y.a.right_score)-Math.abs(x.a.left_score-x.a.right_score))
    if (!ranked.length) return
    const a = ranked[0]!.a
    doc.scope = (v.review?.length || 0) + ' 道答题 · ' + (doc.audience === 'example' ? '示例答卷' : '本人答卷')
    doc.summary = a.preference === 'X' ? '两侧选择接近，可以按实际场景对照。' : '本次在「' + a.name + '」上较偏向' + (a.preference === a.left ? a.left_label : a.right_label) + '。'
    doc.action = '选下次同类小事，试一次较少用的做法，再记下哪种更顺手。'
    for (const near of [false,true]) {
      const group = ranked.filter(row => row.a.near_midline === near)
      const refs: string[] = [], scenes: string[] = []
      for (const {a,i} of group) {
        const score = a.left + ' ' + a.left_score + ' / ' + a.right + ' ' + a.right_score
        refs.push(...fact('/axes/'+i,'/personality/axes/'+i,a.name,score,'按本次原题和计分权重统计。'))
        const cues = (lightCopy.axes as Record<string,string[]>)[a.id] || [a.left_label,a.right_label]
        scenes.push(cues.join('与') + '可以分别试一次。')
        v.review?.forEach((q,j)=>{ if(q.axis===a.id) refs.push(...fact('/review/'+j,'/personality/review/'+j,q.prompt,q.options[q.answer],q.award+' 侧 +'+q.weight+' 分。')) })
      }
      addPart(doc,near?'near':'habit',near?'接近分界时对照两种场景':'日常较常用的做法',group.map(({a})=>a.name+' · '+a.left+' '+a.left_score+' / '+a.right+' '+a.right_score).join('，'),scenes.join(''),near?doc.action:'',refs)
    }
  }
}

export function localInterpretation(r: Reading, example = false) {
  const doc = documentFor(r.id, example ? 'example' : r.online ? 'owner' : 'local', r.version,
    example ? '公开示例' : r.online ? '本次保存的结果' : '本机保存的结果', r.summary, '')
  doc.context = r.situation || {}
  if (r.snapshot) {
    doc.snapshot_version = r.snapshot.schema_version
    doc.sources = r.snapshot.sources
  }
  if (r.cards?.length) tarotParts(doc, r)
  if (r.kind === 'liuyao') liuyaoParts(doc, r)
  if (['oracle','dice','book','mbti'].includes(r.kind)) lightParts(doc,r)
  if (doc.sections.length) return doc
  const refs = (r.snapshot?.evidence || []).map(f => addFact(doc, f.path, f.label, f.value, '', '快照事实', 'result'))
  if (!refs.length) {
    for (const [index, part] of r.sections.entries()) if (part.content)
      refs.push(addFact(doc, '/sections/' + index + '/content', part.title, part.content))
    if (!refs.length && r.summary) refs.push(addFact(doc, '/summary', '保存的摘要', r.summary))
    doc.notice = '按当时留下的字段回读。缺少来源的部分可在原结果中核对。'
  }
  if (!refs.length) doc.notice = '这条记录缺少可核对的原始字段。'
  else {
    doc.summary ||= doc.facts.find(fact => fact.id === refs[0])?.value || ''
    addPart(doc, 'saved', '当时保留的结果', doc.summary, '', '', refs.slice(0, 6))
  }
  return doc
}

export function reportInterpretation(id: string, sections: ReportSection[], version: string, action: string, example = false) {
  const doc = documentFor(id, example ? 'example' : 'report', version, example ? '公开报告示例' : '本人这份报告',
    sections[0]?.content || '', action)
  for (const [index, part] of sections.entries()) {
    if (doc.sections.length === 3) break
    const refs = (part.evidence || []).map((f, i) => addFact(doc, f.path || '/sections/' + index + '/evidence/' + i,
      f.label, f.excerpt, '取自本章节生成时保存的依据。', '章节引用', f.path ? 'result' : 'report'))
    if (!refs.length && part.content) refs.push(addFact(doc, '/sections/' + index + '/content', part.title, part.content, '', '报告原文', 'report'))
    addPart(doc, 'chapter-' + index, part.title, part.content, '', '', refs)
  }
  return doc
}

const cache = accountStore<Record<string, Interpretation>>('interpretations-v1', {})
const pending = new Map<string, Promise<Interpretation>>()
export function forgetInterpretation(id: string) {
  cache.write(Object.fromEntries(Object.entries(cache.state.value).filter(([, doc]) => doc.reading_id !== id)))
}
export function cachedInterpretation(id: string) {
  return Object.values(cache.state.value).find(doc => doc.reading_id === id)
}
export async function readInterpretation(r: Reading, situation?: Situation): Promise<Interpretation> {
  const owner = identity.value?.id
  if (!owner) throw new ApiError(401, 'session_required', '请重新打开所属账号的体验记录。')
  const context = usedSituation(situation === undefined ? r.situation : situation) || {}
  const key = JSON.stringify([r.id, r.version, r.snapshot?.schema_version, r.preview?.content_version, context])
  const flight = owner + key
  let job = pending.get(flight)
  if (!job) {
    job = api<Interpretation>('/readings/' + r.id + '/interpretation', { method: 'POST', body: situation === undefined ? {} : { situation: context } })
      .then(doc => {
        if (identity.value?.id !== owner) throw new ApiError(403, 'account_changed', '账号已经切换。')
        cache.write(Object.fromEntries([[key, doc], ...Object.entries(cache.state.value).filter(([id]) => id !== key)].slice(0, 30)))
        return doc
      }).catch(error => {
        if (identity.value?.id !== owner) throw error
        if (error instanceof ApiError && [401, 403, 404].includes(error.status)) { forgetInterpretation(r.id); throw error }
        const saved = cache.state.value[key]
        if (saved && (!(error instanceof ApiError) || error.status >= 500 || error.status === 0))
          return { ...saved, notice: '连接暂不可用，显示上次保存的解读。' }
        throw error
      }).finally(() => pending.delete(flight))
    pending.set(flight, job)
  }
  return job
}
