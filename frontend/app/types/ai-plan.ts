/**
 * AI 建仓测算页面数据契约类型（与后端 Pydantic 模型同源）。
 * 未知嵌套字段允许宽松保留（索引签名透传 extra 字段），避免把整个载荷退化成无类型字典。
 */

/** 尚未除息的下一期待分红记录（next_unex）。 */
export interface AiPlanNextUnex {
  ex?: string | null
  dps?: number | null
  [key: string]: unknown
}

/** 做 T 节奏嵌套块（t）。 */
export interface AiPlanTDynamics {
  step?: number | null
  step_pct?: number | null
  tpm?: number | null
  amp120?: number | null
  cost_rate?: number | null
  [key: string]: unknown
}

/** 长历史统计嵌套块（stats）。 */
export interface AiPlanHistStats {
  cagr1?: number | null
  cagr3?: number | null
  cagr5?: number | null
  mdd1y?: number | null
  vol1y?: number | null
  rl_pass?: number | null
  rl_n?: number | null
  [key: string]: unknown
}

/** 年度分红记录：[年份, 每股分红, 年度股息率%]。 */
export type AiPlanDivYear = [number, number | null, number | null]

/** 测算包内单只标的（ai_plan.plans 条目，紧凑键与旧站内联快照一致）。 */
export interface AiPlanItem {
  s: string
  n: string
  industry?: string | null
  sector?: string | null
  rating?: string | null

  price?: number | null
  chg?: number | null
  dy?: number | null
  dps?: number | null
  lot?: number | null
  pe?: number | null
  pb?: number | null
  score?: number | null
  long?: number | null

  zl?: number | null
  zh?: number | null
  stop?: number | null
  ma5?: number | null
  ma20?: number | null
  ma60?: number | null
  atr?: number | null
  atr_pct?: number | null
  target?: number | null
  start_def?: number | null
  cost_def?: number | null

  div_years?: AiPlanDivYear[]
  div5_ok?: boolean
  div5_n?: number | null
  div_growth5?: number | null
  next_unex?: AiPlanNextUnex | null
  soe?: boolean
  soe_label?: string | null
  tech?: boolean
  np_yoy?: number | null
  roe?: number | null

  t?: AiPlanTDynamics | null
  stats?: AiPlanHistStats | null
  hist?: number[]
  hist_start?: string

  [key: string]: unknown
}

/** 测算包元信息（ai_plan.meta）。 */
export interface AiPlanMeta {
  updated_at?: string | null
  count?: number
  data_note?: string | null
  [key: string]: unknown
}

/** AI 建仓测算块：元信息 + 计划条目列表。 */
export interface AiPlanBlock {
  meta?: AiPlanMeta | null
  plans?: AiPlanItem[]
  [key: string]: unknown
}

/** 测算页整体载荷（ai-plan.json / GET /api/v1/ai-plan）。 */
export interface AiPlanPayload {
  schema_version?: number
  generated_at?: string | null
  data_asof?: string | null
  ai_plan?: AiPlanBlock | null
  [key: string]: unknown
}
