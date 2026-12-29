/**
 * 策略榜单页面数据契约类型（与后端 Pydantic 模型同源）。
 * 未知嵌套字段允许宽松保留，避免把整个载荷退化成无类型字典。
 */

/** 策略 Top 榜单条目（strategies.top）。 */
export interface StrategiesTopItem {
  name?: string | null
  total_return_pct?: number | null
  excess_pct?: number | null
  index_total_pct?: number | null
  vs_index_pct?: number | null
  periods?: number | null
  win_rate_pct?: number | null
  max_drawdown_pct?: number | null
}

/** 信号条目（strategies.signals）。 */
export interface StrategiesSignalItem {
  id?: string | null
  name?: string | null
  total?: number | null
  rule?: string | null
  source?: string | null
  symbols?: string[] | null
  hits?: Array<Record<string, any>> | null
}

/** 策略块（strategies）。 */
export interface StrategiesBlock {
  ok?: boolean | null
  reason?: string | null
  price_count?: number | null
  signal_count?: number | null
  top?: StrategiesTopItem[]
  signals?: StrategiesSignalItem[]
}

/** 策略榜单载荷（strategies.json / GET /api/v1/strategies）。 */
export interface StrategiesPayload {
  schema_version?: number
  generated_at?: string | null
  data_asof?: string | null
  strategies?: StrategiesBlock | null
  [key: string]: unknown
}
