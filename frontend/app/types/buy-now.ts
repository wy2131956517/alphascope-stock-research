/**
 * 今日精选立即买（buy-now.json）前端契约类型。
 * 对应后端 stock_research/strategies/buy_now.py 导出结构。
 */

export interface BuyNowReason {
  dim: string
  text: string
}

export interface BuyNowSubScores {
  valuation: number
  timing: number
  quality_rr: number
  resonance: number
}

export interface BuyNowExecution {
  price_nd: number
  currency: string
  fx_to_cny: number
  lot_size: number
  lot_unit: string
  zone_low: number
  zone_high: number
  zone_gap_pct: number
  first_buy_price: number
  stop_loss: number
  stop_dist_pct: number
  tp1_price?: number | null
  tp1_pct?: number | null
  tp2_price?: number | null
  tp2_pct?: number | null
  target_price: number
  upside_pct: number
  rr_ratio: number
  atr_pct?: number | null
  suggested_weight_pct: number
}

export interface BuyNowPick {
  symbol: string
  name: string
  market: string
  sector_name: string
  industry?: string
  rating: string
  report_href?: string
  action_tier: 'buy_now' | 'limit_wait'
  action_badge: string
  buy_score: number
  value_style_score: number
  swing_style_score: number
  sub_scores: BuyNowSubScores
  price: number
  price_source: 'live' | 'snapshot'
  change_pct?: number | null
  overall_score?: number | null
  val_score?: number | null
  pe_ttm?: number | null
  pb?: number | null
  pe_percentile?: number | null
  roe_pct?: number | null
  dividend_yield_pct?: number | null
  bias20_pct?: number | null
  rsi14?: number | null
  trend_status?: string
  regime?: string
  h_short?: number | null
  h_mid?: number | null
  h_long?: number | null
  strategy_hits: string[]
  paper_buys: string[]
  paper_held_count: number
  headline: string
  reasons: BuyNowReason[]
  risks: string[]
  execution: BuyNowExecution
}

export interface BuyNowMarketStance {
  label: string
  level: 'ok' | 'warn' | 'danger'
  regime_label: string
  up_ratio_pct?: number | null
  suggested_total_pos: string
  kill_switch: boolean
}

export interface BuyNowSummary {
  scanned: number
  buy_now_count: number
  limit_wait_count: number
  rejected_count: number
  reject_breakdown: Record<string, number>
}

export interface BuyNowMethodology {
  weights: Array<{ name: string; pct: number; desc: string }>
  gates: string[]
}

export type BuyNowBucketKey = 'balanced' | 'value_div' | 'swing_trend' | 'limit_wait' | 'all_markets'

export interface BuyNowPayload {
  schema_version: number
  generated_at: string
  data_asof: string
  quote_asof: string
  market_stance: BuyNowMarketStance
  summary: BuyNowSummary
  methodology: BuyNowMethodology
  picks: Record<BuyNowBucketKey, BuyNowPick[]>
}
