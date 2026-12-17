/**
 * 条件选股（screener）门户契约类型（与后端 Pydantic 模型同源）。
 * 未知字段通过宽松索引签名保留，避免把整行退化成无类型字典。
 */

/** 三视角评分嵌套块（h_short / h_mid / h_long）。 */
export interface ScreenerHorizonView {
  score?: number | null
  grade?: string | null
  label?: string | null
  plan?: string | null
  view?: string | null
  tags?: string[] | null
  missing?: string[] | null
  dims?: Array<Record<string, unknown>> | null
  [key: string]: unknown
}

/** 筛选器列表中的单只标的。 */
export interface ScreenerStockItem {
  // 基础标识
  symbol: string
  name: string
  market?: string | null
  board?: string | null
  a_board?: string | null
  currency?: string | null
  industry?: string | null
  sector_name?: string | null

  // 行情与评分
  price?: number | null
  change_pct?: number | null
  overall_score?: number | null
  tech_score?: number | null
  fund_score?: number | null
  val_score?: number | null
  rating?: string | null
  tech_signal?: string | null
  trend_status?: string | null
  risk_level?: string | null
  action_label?: string | null

  // 估值与财务
  pe_ttm?: number | null
  pb?: number | null
  dividend_yield_pct?: number | null
  roe_pct?: number | null
  profit_yoy_pct?: number | null
  market_cap_yi?: number | null
  pledge_ratio_pct?: number | null

  // 技术面指标
  rsi14?: number | null
  boll_pos_pct?: number | null
  bias20_pct?: number | null
  volume_ratio_5d?: number | null
  macd_signal?: string | null
  kdj_signal?: string | null
  boll_status?: string | null
  adx_status?: string | null
  obv_status?: string | null
  turnover_rate?: number | null

  // 策略位与提示
  st_signal?: string | null
  st_entry?: string | null
  ideal_buy_zone?: string | null
  buy_low?: number | null
  buy_high?: number | null
  target_price_base?: number | null
  support_1?: number | null
  resistance_1?: number | null
  st_stop?: number | null
  st_tp?: number | null
  upside_pct?: number | null

  // 风险与龙虎榜
  red_flags_cnt?: number | null
  lhb_times_15d?: number | null
  lhb_net_buy_yi?: number | null
  lhb_last_date?: string | null

  // 链接与摘要
  report_href?: string | null
  report_file?: string | null
  summary?: string | null

  // 三视角嵌套评分
  h_short?: ScreenerHorizonView | null
  h_mid?: ScreenerHorizonView | null
  h_long?: ScreenerHorizonView | null

  [key: string]: unknown
}

/** 筛选器页整体载荷。 */
export interface ScreenerPayload {
  schema_version?: number
  generated_at?: string | null
  data_asof?: string | null
  total: number
  stocks: ScreenerStockItem[]
  [key: string]: unknown
}
