/**
 * 验证门户（validation）契约类型（与后端 stock_research/schemas/validation.py 同源）。
 * 未知嵌套字段通过索引签名宽松保留，避免把整个载荷退化成无类型字典。
 */

/** 验证分档汇总（validation.summary）。 */
export interface ValidationSummary {
  total?: number | null
  testable?: number | null
  pass?: number | null
  watch?: number | null
  weak_watch?: number | null
  drop?: number | null
  untestable?: number | null
  forward_days?: number | null
  forward_days_needed?: number | null
  future_leak_ok?: boolean | null
  future_leak_checks?: number | null
  future_leak_failed?: number | null
  [key: string]: unknown
}

/** 基准统计（validation.benchmark.stats）。 */
export interface ValidationBenchmarkStats {
  total_ret?: number | null
  ann_ret?: number | null
  max_dd?: number | null
  vol?: number | null
  sharpe?: number | null
  final_equity?: number | null
  days?: number | null
  [key: string]: unknown
}

/** 基准摘要（validation.benchmark）。 */
export interface ValidationBenchmark {
  code?: string | null
  name?: string | null
  stats?: ValidationBenchmarkStats | null
  [key: string]: unknown
}

/** 未来函数审计（validation.future_leak）。 */
export interface ValidationFutureLeak {
  ok?: boolean | null
  total_checks?: number | null
  failed_checks?: number | null
  [key: string]: unknown
}

/** 短名单条目（validation.shortlist[]）。 */
export interface ValidationShortlistItem {
  id?: string | null
  name?: string | null
  score?: number | null
  group?: string | null
  horizon?: string | null
  [key: string]: unknown
}

/** 验证块（validation）。 */
export interface ValidationBlock {
  ok?: boolean | null
  asof?: string | null
  generated_at?: string | null
  summary?: ValidationSummary | null
  current_stage?: number | null
  current_stage_name?: string | null
  current_capital?: number | null
  target_capital?: number | null
  shortlist?: ValidationShortlistItem[]
  benchmark?: ValidationBenchmark | null
  future_leak?: ValidationFutureLeak | null
  [key: string]: unknown
}

/** 验证门户载荷（validation.json / GET /api/v1/validation）。 */
export interface ValidationPayload {
  schema_version?: number
  generated_at?: string | null
  data_asof?: string | null
  validation?: ValidationBlock | null
  [key: string]: unknown
}
