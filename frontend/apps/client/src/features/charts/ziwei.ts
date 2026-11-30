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
  input: { date: string; effective_date: string; local_clock: string; utc: string; timezone: string; hour_index: number
    hour_branch: string; chart_hour_index: number; gender: 'male' | 'female'; calendar: string; input_leap: boolean; input_date: string }
  rules: { school: string; day_boundary: string; leap_policy: string; year_start: string; age: string; clock: string }
  soul_palace: number; body_palace: number; soul_star: string; body_star: string; element: string
  decade_start_age: number; direction: string; palaces: ZiweiPalace[]; transformations: ZiweiTransformation[]; period: ZiweiPeriod
}

export const palaceThemes: Record<string, string> = {
  命宫: '个人习惯和自我表达', 兄弟: '手足同辈与互助', 夫妻: '亲密关系与承诺',
  子女: '养育、照顾与传承', 财帛: '收入与资源管理', 疾厄: '生活作息与感受',
  迁移: '外出和新环境', 仆役: '朋友圈与协作', 官禄: '工作角色和职责',
  田宅: '居住环境与家庭资源', 福德: '休息方式与心绪', 父母: '长辈与家庭支持',
}
