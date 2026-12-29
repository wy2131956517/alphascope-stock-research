/**
 * 门户数据契约类型（与后端 Pydantic 模型同源）。
 * 未知嵌套字段允许宽松保留，避免把整个载荷退化成无类型字典。
 */

/** 门户首页概览（对应后端 PortalOverview / GET /api/v1/overview）。 */
export interface PortalOverview {
  schema_version: number
  total: number
  generated_at: string | null
  data_asof: string | null
  /** 市场 -> 标的数量，键为 manifest 中的市场代码，例如 { "A": 603, "HK": 25, "US": 16 } */
  markets: Record<string, number>
  market_breadth?: Record<string, any> | null
  limit_up?: Record<string, any> | null
}

/* ---------------- 量化中心 quant-center ---------------- */

/** 量化中心概览摘要（嵌套在 quant_center 下）。 */
export interface QuantCenterSummary {
  page?: string | null
  generated_at?: string | null
  realtime_equity?: number | null
  realtime_updated_at?: string | null
  validation_pass?: number | null
  validation_total?: number | null
  forward_days?: number | null
  forward_days_needed?: number | null
  live_connected?: boolean | null
}

/** 验证分档汇总（validation.summary）。 */
export interface QuantValidationSummary {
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
}

/** 基准统计（validation.benchmark.stats）。 */
export interface BenchmarkStats {
  total_ret?: number | null
  ann_ret?: number | null
  max_dd?: number | null
  vol?: number | null
  sharpe?: number | null
  final_equity?: number | null
  days?: number | null
}

/** 基准摘要（validation.benchmark）。 */
export interface QuantValidationBenchmark {
  code?: string | null
  name?: string | null
  stats?: BenchmarkStats | null
}

/** 未来函数审计（validation.future_leak）。 */
export interface FutureLeakBlock {
  ok?: boolean | null
  total_checks?: number | null
  failed_checks?: number | null
}

/** 验证块（validation）。 */
export interface QuantValidationBlock {
  ok?: boolean | null
  asof?: string | null
  generated_at?: string | null
  summary?: QuantValidationSummary | null
  current_stage?: number | null
  current_stage_name?: string | null
  current_capital?: number | null
  target_capital?: number | null
  shortlist?: Array<Record<string, unknown>>
  benchmark?: QuantValidationBenchmark | null
  future_leak?: FutureLeakBlock | null
}

/** 策略榜单条目（strategies.top）。 */
export interface StrategyTopItem {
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
export interface StrategySignal {
  id?: string | null
  name?: string | null
  total?: number | null
}

/** 策略块（strategies）。 */
export interface QuantStrategiesBlock {
  ok?: boolean | null
  reason?: string | null
  price_count?: number | null
  signal_count?: number | null
  top?: StrategyTopItem[]
  signals?: StrategySignal[]
}

/** 单股策略优选假设（stock_opt.assumptions）。 */
export interface StockOptAssumptions {
  cost_round_trip_pct?: number | null
  cash_annual_pct?: number | null
  train_days?: number | null
  test_days?: number | null
  warmup_days?: number | null
  min_test_tail?: number | null
  target_vol_pct?: number | null
  risk_budget_pct?: number | null
  stop_atr_mult?: number | null
  score_formula?: string | null
  strategy_meta?: Record<string, Record<string, unknown>>
  strategy_order?: string[]
}

/** 单股优选 A 档条目（stock_opt.top_a）。 */
export interface StockOptTopA {
  symbol?: string | null
  name?: string | null
  tier?: string | null
  best_strategy?: string | null
  best_ann_pct?: number | null
  best_mdd_pct?: number | null
  best_exposure_pct?: number | null
  best_return_strategy?: string | null
  best_return_ann_pct?: number | null
  buyhold_ann_pct?: number | null
  current_action?: string | null
  current_weight_pct?: number | null
}

/** 单股策略优选块（stock_opt）。 */
export interface StockOptBlock {
  ok?: boolean | null
  reason?: string | null
  count?: number | null
  a?: number | null
  b?: number | null
  c?: number | null
  skipped?: string[]
  assumptions?: StockOptAssumptions | null
  top_a?: StockOptTopA[]
}

/** 量化中心载荷（quant-center.json）。 */
export interface QuantCenterPayload {
  schema_version?: number
  generated_at?: string | null
  data_asof?: string | null
  quant_center?: QuantCenterSummary | null
  validation?: QuantValidationBlock | null
  strategies?: QuantStrategiesBlock | null
  stock_opt?: StockOptBlock | null
  [key: string]: unknown
}

/* ---------------- 纸面交易 paper-trading ---------------- */

/** 回测窗口（window）。 */
export interface PaperWindow {
  start?: string | null
  end?: string | null
  trading_days?: number | null
}

/** 实盘汇总（live_summary）。 */
export interface PaperLiveSummary {
  initial_total?: number | null
  equity?: number | null
  total_ret?: number | null
  strategy_count?: number | null
  history_backtest_count?: number | null
  forward_only_count?: number | null
  created_date?: string | null
  last_update_date?: string | null
  pending_orders?: number | null
}

/** 基准指标（benchmark.metrics）。 */
export interface PaperBenchmarkMetrics {
  total_ret?: number | null
  ann_ret?: number | null
  max_dd?: number | null
  vol?: number | null
  sharpe?: number | null
  final_equity?: number | null
  days?: number | null
  code?: string | null
  name?: string | null
}

/** 基准摘要（benchmark）。 */
export interface PaperBenchmark {
  code?: string | null
  name?: string | null
  metrics?: PaperBenchmarkMetrics | null
}

/** 策略历史回测指标（history）。 */
export interface PaperStrategyHistory {
  total_ret?: number | null
  ann_ret?: number | null
  max_dd?: number | null
  vol?: number | null
  sharpe?: number | null
  final_equity?: number | null
  days?: number | null
  trades?: number | null
  trade_records?: number | null
  win_rate?: number | null
  profit_factor?: number | null
  avg_pnl_pct?: number | null
  avg_hold?: number | null
}

/** 策略实盘状态（live）。 */
export interface PaperStrategyLive {
  equity?: number | null
  pending_orders?: number | null
  positions?: number | null
  total_ret?: number | null
}

/** 单条策略（strategies[]）。 */
export interface PaperStrategyItem {
  id?: string | null
  name?: string | null
  tag?: string | null
  group?: string | null
  horizon?: string | null
  history_available?: boolean | null
  forward_only?: boolean | null
  history?: PaperStrategyHistory | null
  live?: PaperStrategyLive | null
}

/** 纸面交易载荷（paper-trading.json）。 */
export interface PaperTradingPayload {
  schema_version?: number
  ok?: boolean | null
  degraded?: boolean | null
  asof?: string | null
  generated_at?: string | null
  window?: PaperWindow | null
  live_summary?: PaperLiveSummary | null
  benchmark?: PaperBenchmark | null
  strategies?: PaperStrategyItem[]
  [key: string]: unknown
}
