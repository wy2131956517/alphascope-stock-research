export interface LiveQuote {
  tc: string
  code: string
  name: string
  price: number
  prev: number
  open: number
  high: number
  low: number
  pct: number
  change: number
  time: string
  date: string
  quoteTime: string
  volume: number
  amount: number
  turnover: number
  amplitude: number
  volRatio: number
  avg: number
  limitUp: number
  limitDown: number
  outer: number
  inner: number
  bids: { price: number; volume: number }[]
  asks: { price: number; volume: number }[]
}

export interface RealtimePosition {
  tc: string
  name: string
  shares: number
  available_shares: number
  cost_price: number
  price: number
  prev_close: number
  entry_date?: string
  signal_date?: string
}

export interface AccountHistoryPoint {
  date: string
  equity: number
  cash: number
  market_value: number
  positions: number
}

export interface BacktestData {
  available: boolean
  total_ret?: number
  ann_ret?: number
  max_dd?: number
  vol?: number
  sharpe?: number
  days?: number
  trades?: number
  win_rate?: number
  profit_factor?: number
  avg_pnl_pct?: number
  avg_hold?: number
  curve?: [string, number][]
}

export interface RealtimeAccount {
  name: string
  horizon_label: string
  horizon?: string
  group?: string
  kind?: string
  color: string
  tag: string
  rule: string
  stop_rule?: string
  regime_rule?: string
  bias_note?: string
  rebalance_days?: number | null
  stop_loss?: number | null
  cash: number
  initial: number
  equity?: number
  market_value?: number
  day_start_equity: number
  day_pnl?: number
  day_ret_pct?: number
  total_ret_pct?: number
  last_signal_date?: string
  orders_today?: number
  trades_today?: number
  history?: AccountHistoryPoint[]
  positions: Record<string, RealtimePosition>
  backtest?: BacktestData
}

export interface RealtimeOrder {
  order_id?: string
  date: string
  time: string
  signal_date?: string
  sid: string
  sname: string
  side: string
  code: string
  name: string
  status: string
  fill_price?: number | null
  fill_shares?: number | null
  order_shares?: number | null
  amount?: number | null
  order_amount?: number | null
  fee?: number | null
  price_hint?: number | null
  reason?: string
  skip_reason?: string
  price_basis?: string
  pnl?: number | null
  pnl_pct?: number | null
}

export interface RealtimeTrade {
  trade_id?: string
  date: string
  time: string
  signal_date?: string
  sid: string
  sname: string
  side: string
  code: string
  name: string
  price?: number | null
  shares?: number | null
  amount?: number | null
  fee?: number | null
  pnl?: number | null
  pnl_pct?: number | null
  reason?: string
}

export interface RealtimeTotals {
  cash?: number
  market_value?: number
  equity?: number
  day_start_equity?: number
  day_pnl?: number
  day_ret_pct?: number
  total_pnl?: number
  total_ret_pct?: number
  initial?: number
  positions_count?: number
  orders_today?: number
  trades_today?: number
}

export interface RealtimeAggregateRow {
  code: string
  tencent_code?: string
  name: string
  shares: number
  cost_price: number
  price: number
  prev_close: number
  chg_pct: number
  market_value: number
  pnl: number
  pnl_pct: number
  today_pnl: number
  strategy_count: number
  strategies: string[]
}

export interface RealtimePaperPayload {
  schema_version?: number
  initial: number
  session_date: string
  market_status: string
  day?: {
    date?: string
    day_start_equity?: number
    intraday?: { t: string; equity: number; day_ret?: number }[]
    closed?: boolean
    executed_at?: string
    high?: number
    low?: number
  }
  totals: RealtimeTotals
  accounts: Record<string, RealtimeAccount>
  aggregate: RealtimeAggregateRow[]
  orders: RealtimeOrder[]
  trades?: RealtimeTrade[]
  bench?: {
    code?: string
    name?: string
    price?: number
    prev_close?: number
    open?: number
    pct?: number
    quote_date?: string
    quote_time?: string
  }
  config?: Record<string, number>
  daily_history?: { date: string; day_start_equity: number; close_equity: number; day_ret_pct: number }[]
  backtest_asof?: string
  backtest_window?: { start?: string; end?: string; trading_days?: number }
  benchmark_backtest?: {
    code?: string
    name?: string
    metrics?: { total_ret?: number; ann_ret?: number; max_dd?: number; vol?: number; sharpe?: number; days?: number }
    curve?: [string, number][]
  }
  last_quote_time?: string
  last_cycle_at?: string
  last_error?: string
  updated_at?: string
}

export interface PositionView {
  code: string
  tc: string
  name: string
  shares: number
  available_shares: number
  cost_price: number
  price: number
  prev_close: number
  market_value: number
  pnl: number
  pnl_pct: number
  today_pnl: number
  chg_pct: number
  live: boolean
}

export interface AccountView {
  id: string
  name: string
  alias: string
  displayName: string
  color: string
  group: string
  horizon_label: string
  horizon: string
  kind: string
  tag: string
  rule: string
  stop_rule: string
  regime_rule: string
  bias_note: string
  rebalance_days?: number | null
  stop_loss?: number | null
  cash: number
  initial: number
  day_start_equity: number
  market_value: number
  equity: number
  day_pnl: number
  day_pct: number
  total_pnl: number
  total_pct: number
  cash_ratio: number
  position_ratio: number
  positions: PositionView[]
  position_count: number
  orders_today: number
  trades_today: number
  orders: RealtimeOrder[]
  trades: RealtimeTrade[]
  history: AccountHistoryPoint[]
  last_signal_date: string
  note: string
}

export interface StockFallback {
  code: string
  name: string
  price: number
  prev_close: number
  pct: number
}
