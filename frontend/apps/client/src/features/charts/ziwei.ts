export interface ZiweiStar { key: string; name: string; brightness: string; transformation: string }
export interface ZiweiPalace {
  index: number; name: string; branch: string; stem: string; body: boolean; soul: boolean
  major: ZiweiStar[]; minor: ZiweiStar[]; other: ZiweiStar[]; decade: [number, number]; opposite: number; trines: [number, number]
}
export interface ZiweiTransformation { kind: string; star: string; key: string; palace: number | null }
export interface ZiweiLayer {
  stem: string; branch: string; index: number; palace_names: string[]; stars: string[][]
  transformations: ZiweiTransformation[]; age_range?: [number, number]
}
export interface ZiweiPeriod {
  date: string; year: number; nominal_age: number; year_start: string; year_end: string
  decadal: ZiweiLayer | null; yearly: ZiweiLayer
}
export interface ZiweiResult {
  version: string; profile_name?: string; lunar: string; palace_month: number; year_stem: string; year_branch: string
  lunar_parts?: { isLeap: boolean; lunarDay: number; lunarMonth: number; lunarYear: number }
  input: { date: string; effective_date: string; local_clock: string; utc: string; timezone: string; hour_index: number
    time_precision?: 'minute' | 'second'; hour_branch: string; chart_hour_index: number; gender: 'male' | 'female'; calendar: string; input_leap: boolean; input_date: string }
  rules: { school: string; day_boundary: string; leap_policy: string; year_start: string; age: string; clock: string }
  soul_palace: number; body_palace: number; soul_star: string; body_star: string; element: string
  decade_start_age: number; direction: string; palaces: ZiweiPalace[]; transformations: ZiweiTransformation[]; period: ZiweiPeriod
}

export const palaceThemes: Record<string, string> = {
  命宫: '个人习惯和自我表达', 兄弟: '手足同辈与互助', 夫妻: '亲密关系与承诺',
  子女: '养育、照顾与传承', 财帛: '收入与资源管理', 疾厄: '生活作息与感受',
  迁移: '外出和新环境', 仆役: '朋友圈与协作', 交友: '朋友圈与协作', 官禄: '工作角色和职责',
  田宅: '居住环境与家庭资源', 福德: '休息方式与心绪', 父母: '长辈与家庭支持',
}

export const palaceObservations: Record<string, string> = {
  命宫: '回想最近一次需要自己拍板的事，你是先试一步，还是先把条件列清楚？',
  兄弟: '回想最近一次互相帮忙，哪一句开口让对方更容易接住？',
  夫妻: '拿一件最近共同决定的事，核对双方当时理解的约定。',
  子女: '回看一次照顾或带领他人的经历，哪一步适合让对方自己完成？',
  财帛: '翻看一笔最近的日常支出，确认它对应的实际用途。',
  疾厄: '记下一天的睡眠时间和醒后感受，观察两者有没有同向变化。',
  迁移: '回想最近到过的陌生环境，哪条事前信息最能帮你适应？',
  仆役: '回看一次协作，确认哪项任务有明确负责人。',
  交友: '回看一次协作，确认哪项任务有明确负责人。',
  官禄: '选一项正在做的工作，写清交付结果和谁来确认。',
  田宅: '留意家里最常用的一处空间，有哪件东西可以放得更顺手？',
  福德: '比较两次休息后的感受，找出哪种安排更容易放松。',
  父母: '想起长辈最近一次提供的帮助，确认哪些部分是你现在需要的。',
}

export function ziweiPalaceName(value: string) {
  if (!value) return '宫名未记录'
  return value.endsWith('宫') ? value : value + '宫'
}
