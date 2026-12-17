/**
 * 资金计划契约类型（与后端 Pydantic 模型同源）。
 * 未知嵌套字段允许宽松保留，避免把整个载荷退化成无类型字典。
 */

/** 个股分批建仓条目（stocks[].batches[]）。 */
export interface CapitalBatchItem {
  name?: string | null
  price?: number | null
  lots?: number | null
}

/** 个股做T计划（stocks[].t）。 */
export interface CapitalTPlan {
  anchor?: number | null
  k_atr?: number | null
  atr14?: number | null
  tick?: number | null
  step?: number | null
  step_pct?: number | null
  buy_price?: number | null
  sell_price?: number | null
  lots?: number | null
  shares?: number | null
  amount?: number | null
  amount_local?: number | null
  gross?: number | null
  gross_local?: number | null
  cost?: number | null
  net?: number | null
  net_pct_on_t?: number | null
  cost_rate_pct?: number | null
}

/** 资金计划个股条目（capital_plan.stocks[]）。 */
export interface CapitalStockItem {
  symbol?: string | null
  name?: string | null
  price?: number | null
  total_lots?: number | null
  dividend_yield_pct?: number | null
  stop_loss?: number | null
  batches?: CapitalBatchItem[]
  t?: CapitalTPlan | null
}

/** 做T情景测算条目（capital_plan.t_scenarios[]）。 */
export interface CapitalTScenario {
  label?: string | null
  per_month?: number | null
  t_annual?: number | null
  defensive?: number | null
  defensive_pct?: number | null
  need_price?: number | null
  need_price_pct_total?: number | null
  need_price_pct_invested?: number | null
}

/** 组合汇总指标（capital_plan.summary）。 */
export interface CapitalPlanSummary {
  total_capital?: number | null
  invested?: number | null
  invested_pct?: number | null
  cash?: number | null
  cash_pct?: number | null
  annual_dividend?: number | null
  annual_dividend_pct_total?: number | null
  weighted_div_yield?: number | null
  cash_income?: number | null
  target_income?: number | null
  avg_t_net?: number | null
  avg_t_amount?: number | null
  max_stop_loss?: number | null
  stop_loss_pct_of_total?: number | null
  target_upside_avg_pct?: number | null
}

/** 计划假设参数（capital_plan.assumptions）。 */
export interface CapitalPlanAssumptions {
  total_capital?: number | null
  max_weight_pct?: number | null
  target_annual_pct?: number | null
  t_atr_k?: number | null
  t_position_frac?: number | null
  cost_rate_pct?: number | null
  cash_yield_pct?: number | null
  div_tax_note?: string | null
}

/** 资金计划整块（capital_plan）。 */
export interface CapitalPlanBlock {
  ok?: boolean | null
  reason?: string | null
  summary?: CapitalPlanSummary | null
  assumptions?: CapitalPlanAssumptions | null
  stocks?: CapitalStockItem[]
  t_scenarios?: CapitalTScenario[]
}

/** 资金计划载荷（capital.json）。 */
export interface CapitalPlanPayload {
  schema_version?: number
  generated_at?: string | null
  data_asof?: string | null
  capital_plan?: CapitalPlanBlock | null
  [key: string]: unknown
}
