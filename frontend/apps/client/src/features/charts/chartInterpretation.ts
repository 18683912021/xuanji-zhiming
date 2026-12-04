import guides from '../../../../../../backend/app/readings/chart_guides.json'
import { addFact, addPart, documentFor } from '../divination/interpretation'
import { signs } from '../catalog/zodiac'
import { mansionBasis, mansionGroupNotes, mansionMethodBasis, mansionMethodLabel, mansionRelation, mansionRule, type Mansion, type MansionDay } from './mansions'

export function fieldAt(value: unknown, path: string): unknown {
  for (const key of path.slice(1).split('/')) {
    if (!value || typeof value !== 'object' || !Object.prototype.hasOwnProperty.call(value,key)) return
    value = (value as Record<string,unknown>)[key]
  }
  return value
}
function display(value: unknown): string {
  if (Array.isArray(value)) return value.map(display).filter(Boolean).join('、') || '无'
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (typeof value === 'number') return String(Number(value.toFixed(5)))
  if (typeof value === 'string') return signs.find(s=>s.id===value)?.name || value
  return ''
}
type Options = { id?: string; scope?: string; sample?: boolean; summary?: string; action?: string; version?: string; indices?: Record<string,number>; extra?: string[][] }
type Recipe = {title: string; summary: string; action: string; fields: string[][]}
export function chartGuide(recipeKey: string, data: unknown, opts: Options = {}) {
  const recipe = (guides as Record<string,Recipe>)[recipeKey]
  if (!data || !recipe) return
  const index = { planet:0, event:0, overlay:0, palace:0, transform:-1, period:-1, ...opts.indices } as Record<string,number>
  let summary = recipe.summary
  const version = String(opts.version || fieldAt(data,'/version') || fieldAt(data,'/ephemeris_version') || 'chart-guide-1')
  const doc = documentFor(opts.id || 'preview:'+recipeKey, opts.sample ? 'example' : 'owner', version, opts.scope || recipe.title,'',opts.action || recipe.action)
  const refs: string[] = []
  for (const [label, pointer] of [...recipe.fields, ...opts.extra || []]) {
    if (!label || !pointer) continue
    const path = pointer.replace(/@(\w+)/g, (_,name:string) => String(index[name] ?? -1))
    const value = display(fieldAt(data,path))
    if (!value) continue
    summary = summary.split('{'+label+'}').join(value)
    refs.push(addFact(doc,path,label,value,'','盘面取值',opts.id && !opts.sample ? 'result' : 'preview'))
  }
  doc.summary = opts.summary || (summary.includes('{') ? '按这份盘中仍可核对的字段，回看「'+recipe.title+'」。' : summary)
  addPart(doc,recipeKey,recipe.title,doc.summary,'',doc.action,[...new Set(refs)])
  if (!refs.length) doc.notice = '这份旧盘没有保存相应的参数，可以回原盘查看当时的文字。'
  return doc
}

export function mansionGuide(mode: 'day'|'natal'|'pair'|'atlas', first: MansionDay | Mansion, zone = '', second?: MansionDay) {
  const day = 'mansion' in first ? first : undefined
  const star = 'mansion' in first ? first.mansion : first
  const scope = {day:'所选日值宿',natal:'本命星宿',pair:'两人生日映射',atlas:'二十八宿图鉴'}[mode]
  const basis = day ? mansionMethodBasis(day.method) : mansionBasis
  const doc = documentFor('mansion:'+mode+':'+star.id+':'+(day?.date || ''), mode === 'natal' || mode === 'pair' ? 'owner' : 'example',day ? mansionMethodLabel(day.method) : mansionRule,scope,
    star.label+'位列'+star.groupName+'，在所选宿序中排第 '+(day?.order || star.order)+'。',mansionGroupNotes[star.group].observation)
  const origin = mode === 'atlas' ? 'catalog' : 'calculation'
  const prefix = day ? '/mansion' : ''
  const add = (path:string,label:string,value:string, rule='') => addFact(doc,path,label,value,rule,'本次取值',origin)
  const refs = [add(prefix+'/label','宿名',star.label),add(prefix+'/groupName','四象',star.groupName),add(prefix+'/order','宿序',String(day?.order || star.order))]
  if (day) {
    refs.push(add('/date','所取公历日',day.date), add('/lunar','农历日期',day.lunar))
    if (day.fullMoon) refs.push(add('/fullMoon', '同名农历月望宿', day.fullMoon + '宿', basis))
    else refs.push(add('/weekday','星期',day.weekday), add('/branch','日支',day.branch,basis))
    doc.scope += ' · '+day.date+(zone ? ' · '+zone : '')
  }
  if (second && day) {
    const pair = mansionRelation(day,second)
    doc.summary = pair.evidence; doc.action = pair.prompt
    refs.push(addFact(doc,'/mansion/label','另一人的生日宿',second.mansion.label,second.date+' · '+second.lunar,'另一份生日计算','second'))
  }
  addPart(doc,mode,scope,doc.summary,day ? basis : mansionGroupNotes[star.group].meaning,doc.action,refs)
  return doc
}
