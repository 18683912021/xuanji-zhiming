import { addFact, addPart, documentFor } from './interpretation'
import type { DreamContext } from './dream'
import type { Wish } from '../../pages/divination/wishes'
import { cultureAtlas, type AtlasKind } from './cultureCatalog'

export function dreamInterpretation(id: string, clues: DreamContext, original?: string, topic?: string) {
  const doc = documentFor('dream:' + id, 'local', 'dream-clues-1', '本次勾选的线索', '先从愿意留下的片段开始。', '记下醒来后最先想到的一件小事。')
  const fields = [
    ['scenes', '画面与经过', clues.scenes.trim()], ['people', '人物称呼', clues.people.trim()],
    ['feelings', '醒来感受', clues.feelings.trim()], ['original', '同意使用的完整原文', clues.include_original ? original : ''],
    ['topic', '同意使用的主题', clues.include_topic ? topic : ''],
  ] as const
  const selected = fields.flatMap(([key,label,value])=>value ? [addFact(doc, '/' + key, label, value, '本人在此次整理中选用。','本人自述','selection')] : [])
  if (!selected.length) return
  if (clues.feelings) addPart(doc,'feeling','醒来感受','你选择了「' + clues.feelings + '」。','回想醒来的头一分钟，身体和心情有什么变化？','记一句当时的感觉。',selected.filter(id=>id.endsWith('/feelings')))
  const scene = clues.scenes.trim().split('\n')[0] || clues.people.trim() || (clues.include_topic && topic) || (clues.include_original && original?.slice(0,60))
  if (scene) addPart(doc,'association','可能想到哪件事','回到「' + scene + '」这一处。','它让你想到最近哪一次经历？也可以记下暂时没有联想。','把联想记为一个待核实的问题。',selected.filter(id=>!id.endsWith('/feelings')))
  addPart(doc,'note','值得记下的一件事','下次想起这段梦时，你希望留住哪一个细节？','','用自己的话写一行，日后再与今天的感受对照。',selected)
  doc.summary = fields.filter(([, ,v])=>v).map(([,label])=>label).join('、') + '已选入这次整理。'
  return doc
}

export function atlasInterpretation(kind: AtlasKind, id: string) {
  const atlas = cultureAtlas[kind]
  const index = atlas.entries.findIndex(item=>item.id === id)
  const e = atlas.entries[index]
  if (!e) return
  const doc = documentFor('atlas:'+kind+':'+id, 'example', 'culture-atlas-1', atlas.title, e.term + '位于' + e.place + '。','先在示意图找到这个部位，再和旧图的图注对照。')
  const path = '/'+kind+'/entries/'+index
  const location = addFact(doc,path+'/place',e.name,e.place,'位置按本图的文字标注。','图中位置','catalog')
  const term = addFact(doc,path+'/term','旧称或位置名称',e.term,'','文化术语','catalog')
  const source = addFact(doc,path+'/source',e.source.title,e.source.url,'此出处用于核对名称与位置。','馆藏或文字出处','catalog')
  addPart(doc,'where','在图中找到这个位置',doc.summary,e.detail,doc.action,[location,term])
  addPart(doc,'source','对照旧图与文字',e.source.title,'留意版本之间图注与线条的差异。','按此出处查同一部位的名称。',[term,source])
  return doc
}

export function wishInterpretation(w: Wish) {
  const doc = documentFor('wish:'+w.id, 'owner', 'wish-review-1', '本人这封愿望', w.body,
    w.action ? '把「' + w.action + '」拆成今天十分钟内可以完成的一步。' : '选一件十分钟内能做的事，从愿望里圈出一个动词。')
  const body = addFact(doc,'/body','本人愿望',w.body,'','本人自述','wish')
  const refs = [body]
  if (w.action) refs.push(addFact(doc,'/action','自己写下的小事',w.action,'','本人选择','wish'))
  addPart(doc,'step','从愿望里拆出一步',doc.action,'完成时留下一个能看见的痕迹，例如记下一次尝试的时间。','',refs)
  if (w.review_on) {
    const day = addFact(doc,'/review_on','本人选择的回看日',w.review_on,'','本人选择','wish')
    addPart(doc,'review','到回看日再问自己','在 '+w.review_on+' 对照今天写下的愿望。','','写下已做的一步和下一次想调整的地方。',[body,day])
  } else doc.notice = '这封愿望还没有设回看日，可以在编辑时自行选择。'
  return doc
}
