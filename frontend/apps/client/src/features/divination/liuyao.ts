export type Yao = 6 | 7 | 8 | 9
export type Coin = 2 | 3
export type CoinRound = [Coin, Coin, Coin]
export type CastMethod = 'coins' | 'manual'
export type RecordedMethod = CastMethod | 'mixed'
export type CastCoins = (CoinRound | null)[]
export interface LiuyaoResult {
  lines: Yao[]
  coins?: CastCoins
  method?: RecordedMethod
  hexagram: string
  changedHexagram: string | null
  moving: number[]
  analysis?: LiuyaoAnalysis
}
export function castMethodLabel(result?: LiuyaoResult) {
  if (result?.method === 'mixed') return '投钱与手录'
  if (result?.method === 'manual') return '手动录入'
  return result?.coins?.some(Boolean) ? '三钱模拟' : '按原记录回看'
}

export const yaoNames = ['初爻', '二爻', '三爻', '四爻', '五爻', '上爻'] as const
export const yaoLabels: Record<Yao, string> = { 6: '老阴', 7: '少阳', 8: '少阴', 9: '老阳' }
export const isYin = (value: Yao) => value % 2 === 0
export const isMoving = (value: Yao) => value === 6 || value === 9

export const liuyaoTopics = [
  { value: 'general', label: '一般问题' }, { value: 'career', label: '职位与任用' },
  { value: 'money', label: '财物与资源' }, { value: 'documents', label: '文书与凭证' },
  { value: 'peers', label: '手足与同辈' }, { value: 'children', label: '子女与后辈' },
] as const

export interface LiuyaoLine {
  position: number
  name: string
  yin: boolean
  moving: boolean
  stem: string
  branch: string
  element: string
  kin: string
  kin_basis: string
  role: '世' | '应' | null
  trigram: string
  inner: boolean
  marks: { label: string; detail: string; source: string; field: string }[]
}

export interface LiuyaoAnalysis {
  version: string
  calendar_version: string
  time: {
    utc: string; local: string; timezone: string; day_boundary: 'midnight' | 'late_zi'
    day_pillar: string; month_pillar: string; void_branches: string[]
    terms: { name: string; time: string }[]
  }
  base: LiuyaoTable
  changed: LiuyaoTable | null
  focus: { topic: string; label: string; kin: string | null; reason: string; positions: number[] }
  sources: { title: string; url: string; sections: string }[]
}

interface LiuyaoTable {
  name: string; upper: string; lower: string
  palace: { name: string; element: string; stage: string; order: number; shi: number; ying: number }
  lines: LiuyaoLine[]
}

export interface LiuyaoWireResult {
  hexagram: string
  changed_hexagram: string | null
  moving_lines: number[]
  lines: { name: string; value: Yao }[]
  coins?: CastCoins | null
  analysis?: LiuyaoAnalysis
}

const patterns = ['111', '110', '101', '100', '011', '010', '001', '000']
const names = [
  ['乾', '履', '同人', '无妄', '姤', '讼', '遁', '否'],
  ['夬', '兑', '革', '随', '大过', '困', '咸', '萃'],
  ['大有', '睽', '离', '噬嗑', '鼎', '未济', '旅', '晋'],
  ['大壮', '归妹', '丰', '震', '恒', '解', '小过', '豫'],
  ['小畜', '中孚', '家人', '益', '巽', '涣', '渐', '观'],
  ['需', '节', '既济', '屯', '井', '坎', '蹇', '比'],
  ['大畜', '损', '贲', '颐', '蛊', '蒙', '艮', '剥'],
  ['泰', '临', '明夷', '复', '升', '师', '谦', '坤'],
] as const

export function hexagram(lines: Yao[]) {
  const pattern = (part: Yao[]) => patterns.indexOf(part.map((v) => (isYin(v) ? '0' : '1')).join(''))
  return names[pattern(lines.slice(3, 6))]?.[pattern(lines.slice(0, 3))] ?? '未成卦'
}

export function changed(lines: Yao[]): Yao[] {
  return lines.map((v) => (v === 6 ? 7 : v === 9 ? 8 : v))
}

export function castCoins() {
  const toss = (): Coin => Math.random() < 0.5 ? 2 : 3
  const coins: CoinRound = [toss(), toss(), toss()]
  return { coins, value: coins.reduce<number>((sum, coin) => sum + coin, 0) as Yao }
}

export function basicLiuyao(lines: Yao[], method?: RecordedMethod, coins?: CastCoins): LiuyaoResult {
  const moving = lines.flatMap((value, index) => isMoving(value) ? [index + 1] : [])
  return { lines, coins, method, moving, hexagram: hexagram(lines), changedHexagram: moving.length ? hexagram(changed(lines)) : null }
}
