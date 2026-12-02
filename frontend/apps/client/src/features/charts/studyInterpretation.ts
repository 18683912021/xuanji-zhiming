import { addFact, addPart, documentFor } from '../divination/interpretation'
import type { Insight, Study } from './study'

const pillarName = { year: '年柱', month: '月柱', day: '日柱', hour: '时柱' }
export function studyInterpretation(study: Study, items: (Insight | undefined)[], id: string, sample = false, original = study) {
  const paths = new Map<Insight, string>()
  const index = (list: Insight[] | undefined, base: string) => list?.forEach((c,i)=>paths.set(c,base+'/'+i))
  index(original.cards,'/cards')
  original.segments.forEach((s,i)=>index(s.cards,'/segments/'+i+'/cards'))
  original.pairs.forEach((p,i)=>{ index(p.cards,'/pairs/'+i+'/cards'); index(p.overview,'/pairs/'+i+'/overview') })
  original.groups.forEach((g,i)=>paths.set(g.insight,'/groups/'+i+'/insight'))
  if (original.next_insight) paths.set(original.next_insight,'/next_insight')
  const selected = [...new Set(items.filter((c): c is Insight=>!!c))].slice(0,3)
  if (!selected.length) return
  const who = study.members.map(m=>m.name).join('、')
  const scope = [sample ? '公开示例' : '', who, study.year, study.title, study.chapter === 'relations' ? study.scene : ''].filter(Boolean).join(' · ')
  const doc = documentFor(id || 'example:bazi:'+study.chapter+':'+who, sample ? 'example' : 'owner', study.version,
    scope, selected[0]!.text, study.group_action || selected.find(c=>c.id==='ask')?.text || selected[0]!.advice)
  for (const card of selected) {
    const path = paths.get(card), refs: string[] = []
    for (const [i,f] of card.evidence.entries()) {
      if (path) refs.push(addFact(doc,path+'/evidence/'+i+'/value',f.rule,f.value,f.source,'规则依据','result'))
      for (const loc of f.refs) {
        const n = original.members.findIndex(m=>m.id===loc.member), m = original.members[n]
        const value = m?.chart.pillars[loc.pillar]?.ganzhi
        if (m && value) refs.push(addFact(doc,'/members/'+n+'/chart/pillars/'+loc.pillar+'/ganzhi',m.name+' · '+pillarName[loc.pillar],value,f.source,'保存的柱位','result'))
      }
    }
    let scene = ''
    const segment = original.segments.findIndex(s=>s.cards.includes(card))
    if (segment >= 0) {
      const s = original.segments[segment]!
      scene = s.start + ' 至 ' + s.end + '（北京时间）'
      for(const field of ['start','end'] as const) refs.push(addFact(doc,'/segments/'+segment+'/'+field, field==='start'?'分段起点':'分段终点',s[field],'','时间范围','result'))
    }
    if (study.chapter === 'decade') {
      const next = card === original.next_insight
      const period = next ? original.next_period : original.period
      if (period) { scene = period.start + ' 至 ' + period.end
        refs.push(addFact(doc,(next?'/next_period':'/period')+'/ganzhi','本段运柱',period.ganzhi,scene,'运柱','result')) }
    }
    addPart(doc,path || card.id,card.title,card.text,scene,card.advice,[...new Set(refs)])
  }
  if (!doc.sections.length) doc.notice = '这份旧记录缺少可定位的柱位，请回原盘核对当时的文字。'
  return doc
}
