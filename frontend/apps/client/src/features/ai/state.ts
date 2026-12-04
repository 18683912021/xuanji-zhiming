import { accountStore, live } from '../../shared/api'
import { computed } from 'vue'
import { localStore, makeId, dateKey, readPreviousWebData } from '../../shared/storage'
import { destination, type Destination } from '../../shared/navigation'
import { readings, type ReadingSection } from '../divination/records'
import { savedProfiles } from '../account/state'
import type { ReportSource } from './reports'

export interface Role {
  id: string
  name: string
  glyph: string
  specialty: string
  opening: string
  questions: string[]
  persona?: string
  privateRole?: boolean
  domain?: string
  portrait?: string
  version?: number
}
export const officialRoles: Role[] = [
  {
    id: 'tarot',
    name: '拾光',
    glyph: '✧',
    specialty: '从牌阵里理清一件在意的事',
    opening: '你最想弄清这件事的哪一部分？',
    questions: ['怎么把问题问具体？', '这张牌在这个位置怎么读？'],
    persona: '拾光在烛光牌桌边收集塔罗图像。有牌时先问牌在什么位置，没抽牌时陪你把问题说具体。',
  },
  {
    id: 'astrologer',
    name: '观澜',
    glyph: '⊙',
    specialty: '分清平时的反应与近期变化',
    opening: '你想先看平时的反应，还是最近这段时间的变化？',
    questions: ['本命和行运怎么区分？', '我的星盘可以先看哪里？'],
    persona: '观澜是守着夜窗与星图的星象记录员。讨论一段变化前，会先核对盘面、日期和所在时区。',
  },
  {
    id: 'diviner',
    name: '问舟',
    glyph: '䷀',
    specialty: '用六爻、签文或星骰梳理一个选择',
    opening: '你是在找方向，还是在两个选项之间犹豫？',
    questions: ['怎么比较两个选项？', '这卦的动爻怎么理解？'],
    persona: '问舟的桌上放着铜钱和罗盘。先问你要比较什么，有卦时再解释本卦、变卦和动爻。',
  },
  {
    id: 'dream',
    name: '夜语',
    glyph: '☾',
    specialty: '整理梦里记得的画面和醒后的感受',
    opening: '醒来时，哪个细节还记得最清楚？',
    questions: ['醒来后可以记下什么？', '帮我整理这段梦的线索。'],
    persona: '夜语在雨窗旁记下梦里的片段。会先复述你愿意提供的画面，再邀请你想想醒后感受。',
  },
  {
    id: 'report',
    name: '知微',
    glyph: '▧',
    specialty: '把报告里的话对回原始资料',
    opening: '报告里哪句话让你想看看它从哪里来？',
    questions: ['怎么看报告的依据和版本？', '这份报告的结论从哪来？'],
    persona: '知微整理纸卷和索引。核对一条结论时，从对应章节回到原始记录和所用规则。',
  },
]
export const privateRoles = accountStore<Role[]>('roles', [])
export const syncedRoles = accountStore<Role[]>('synced-roles', [])
export const roles = computed(() => [...officialRoles, ...(live ? syncedRoles : privateRoles).state.value])

export const firstConversation = accountStore<{
  key: string; role: string; source?: string; profile?: string; report?: string; question: string; conversationId?: string
} | null>('ai-first-conversation', null)

export function questionUsesReading(question: string) {
  return /刚才.{0,8}(?:牌|卦|盘|梦)|(?:本次|当次|这次).{0,5}(?:抽牌|卦|梦|排盘)|这[张组三].{0,2}牌|我的(?:星盘|命盘|本命|卦|报告)/.test(question)
}
export function roleForReading(kind?: string) {
  if (kind === 'daily' || kind === 'tarot') return 'tarot'
  if (kind === 'oracle' || kind === 'liuyao' || kind === 'book' || kind === 'dice') return 'diviner'
  if (kind === 'dream') return 'dream'
  if (kind === 'bazi' || kind === 'ziwei' || kind === 'match-bazi' || kind === 'bazi-study' || kind === 'advanced-astro' || kind === 'mbti') return 'report'
  return 'astrologer'
}

export interface Context {
  id: string
  kind: 'reading' | 'profile' | 'report'
  title: string
  summary: string
  evidence?: ReadingSection
  object?: string
  provenance?: string
  to: Destination
}
export interface Message {
  id: string
  question: string
  answer?: string
  partial?: string
  lastSeq?: number
  context?: Context
  status: 'sending' | 'running' | 'unconfirmed' | 'complete' | 'stopped' | 'failed'
  attempt?: string
  serverId?: string
  errorCode?: string | null
  remote?: boolean
  updated?: string
  task?: 'general' | 'reading'
  referenceId?: string | null
  referenceReportId?: string | null
  citations?: Citation[]
  points?: { text: string; source_ids: string[] }[]
  followUp?: string | null
  needsInput?: boolean
}
export interface Citation {
  id: string
  title: string
  source: string
  version: string
  reading_id?: string | null
  report_id?: string | null
  pointer?: string | null
  excerpt?: string | null
  method?: string | null
}
export interface Session {
  id: string
  roleId: string
  roleName: string
  roleSnapshot?: Role
  title: string
  context?: Context
  messages: Message[]
  updated: string
  latestMessage?: string
  online?: boolean
  archived?: boolean
  readingId?: string
  reportId?: string
  dreamSourceRemoved?: boolean
  hasOlder?: boolean
}
function previousSessions(): Session[] {
  const previous = readPreviousWebData<
    { id: string; experienceId: string; createdAt: string; questions: string[] }[]
  >('conversations', [])
  if (!Array.isArray(previous)) return []
  return previous.flatMap((item): Session[] => {
    if (!item?.id || !Array.isArray(item.questions)) return []
    const result = readings.state.value.find((entry) => entry.id === item.experienceId)
    const context = readingContext(item.experienceId)
    const roleId = roleForReading(result?.kind)
    return [
      {
        id: item.id,
        roleId,
        roleName: officialRoles.find((role) => role.id === roleId)!.name,
        title: context?.title || '原有解读对话',
        context,
        updated: item.createdAt || dateKey(),
        messages: item.questions.map((question, index) => ({
          id: item.id + '-' + index,
          question,
          context,
          status: 'stopped',
        })),
      },
    ]
  })
}

export const sessions = accountStore<Session[]>('sessions', live ? [] : previousSessions())
export const credits = accountStore('credits', { day: dateKey(), ai: 8, reports: 3 })
export const remaining = computed(() =>
  credits.state.value.day === dateKey()
    ? credits.state.value
    : {
        day: dateKey(),
        ai: 8,
        reports: 3,
      },
)

export interface ReportEvidence {
  id: string
  label: string
  excerpt: string
  path?: string | null
  insight_id?: string | null
}
export interface ReportSection extends ReadingSection {
  id?: string
  evidence?: ReportEvidence[]
}
export interface Report {
  id: string
  template: string
  title: string
  category: string
  source?: Context
  sections: ReportSection[]
  sourceMeta?: ReportSource
  polish?: { text: string; evidence_ids: string[] }[]
  createdAt: string
  createdTime?: string
  online?: boolean
}
export const reports = accountStore<Report[]>('reports', [])

export function readingContext(id?: string): Context | undefined {
  const item = readings.state.value.find((reading) => reading.id === id)
  if (!item) return
  return {
    id: item.id,
    kind: 'reading',
    title: item.title,
    summary: item.summary,
    evidence: item.sections[0],
    object: item.personalPeriod?.subject.name || item.profileName || item.snapshot?.configuration.profile_name
      || (item.natal ? '本次保存的本命对象' : undefined),
    provenance: [item.date, item.snapshot?.input_source || item.inputSource, item.version].filter(Boolean).join(' · '),
    to: destination('account', 'result', { id: item.id }),
  }
}
export function profileContext(id?: string): Context | undefined {
  const item = savedProfiles.value.find((profile) => profile.id === id)
  if (!item) return
  return {
    id: item.id,
    kind: 'profile',
    title: item.name + ' · 出生档案',
    summary: '已选择一份出生档案',
    to: destination('account', 'profile', { id: item.id }),
  }
}
export function reportContext(id?: string): Context | undefined {
  const item = reports.state.value.find((report) => report.id === id)
  if (!item) return
  return {
    id: item.id,
    kind: 'report',
    title: item.title,
    summary: item.sections[0]?.content || '',
    evidence: item.sections[1],
    to: destination('ai', 'report', { id: item.id }),
  }
}

export function newSession(role: Role, context?: Context) {
  const session: Session = {
    id: makeId(),
    roleId: role.id,
    roleName: role.name,
    roleSnapshot: role.privateRole ? { ...role } : undefined,
    title: context?.title || role.name + ' · 新对话',
    context,
    messages: [],
    updated: new Date().toISOString(),
  }
  return sessions.write([session, ...sessions.state.value]) ? session : undefined
}
export function updateSession(id: string, change: Partial<Session>) {
  return sessions.write(
    sessions.state.value.map((item) =>
      item.id === id ? { ...item, ...change, updated: change.updated || new Date().toISOString() } : item,
    ),
  )
}

export function mockReply(
  role: Role | undefined,
  question: string,
  context?: Context,
  history: Message[] = [],
) {
  const prior = history.filter((item) => item.status === 'complete').at(-1)
  const lead = '关于「' + question.slice(0, 72) + '」，'
  if (!context) {
    return (
      lead +
      (role?.id === 'astrologer'
        ? '可以先把占星概念拆成行星、星座与宫位来理解。个人盘面问题需要先关联一份命盘或出生档案。'
        : '可以先说出你最想看清的一个条件。若问题涉及某次测算，请先关联那份结果，就能一起看其中的依据。')
    )
  }
  const fact = context.evidence
    ? '「' + context.evidence.title + '」的记录是：' + context.evidence.content
    : '当前关联的是「' +
      context.title +
      '」。' +
      (context.kind === 'profile' ? '可先打开档案排一张盘，再用对应的行星或宫位验证问题。' : context.summary)
  return (
    lead +
    fact +
    (prior ? '\n上一次你问了「' + prior.question.slice(0, 45) + '」。可以对照两次问题共有的一条线索。' : '') +
    '\n下一步，可以挑出一件今天能够观察或核对的事。'
  )
}
