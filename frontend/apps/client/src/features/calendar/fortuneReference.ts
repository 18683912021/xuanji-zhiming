export interface FortuneDimension {
  id: string; label: string; value: number | null; reason: string; action: string; bodies: string[]
  events: { id: string; label: string; local?: string; angle: number; weight: number; angle_weight: number }[]
}

export interface FortuneReferenceIndex {
  version: string; source: string; start: string; end: string; orb_limit: number | null; exact: boolean
  overall: number | null; coverage: number; dimensions: FortuneDimension[]
}

export interface FortuneCulture {
  color?: string; color_hex?: string; flower?: string; stone?: string; number?: number; direction?: string
  version?: string; source?: string; sign?: string; date?: string
}
