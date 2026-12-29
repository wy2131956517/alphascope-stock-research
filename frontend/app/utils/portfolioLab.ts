// 组合约束回测前端引擎（与后端 stock_research/strategies/portfolio_lab.py 同一口径）。
// 页面按需加载每只股票的紧凑 gzip 日线分片，浏览器内完成建仓/分批/做T/除权日波段/除权日买入不卖与 64 组参数寻优。

export type StrategyKind = 'buyhold' | 'dca' | 'grid_t' | 'ma_bias' | 'price_zone' | 'dividend'
export type Objective = 'cagr' | 'sharpe' | 'calmar' | 'mdd'
export type WeightMode = 'equal' | 'custom' | 'auto'

export interface PriceZoneConfig {
  buyPrice: number
  sellPrice: number
}

export interface UniverseItem {
  symbol: string
  name: string
  market: string
  sector: string
  industry: string
  price: number
  rows: number
  start: string
  end: string
}

export interface PortfolioLabDefaults {
  symbols: string[]
  totalCapital: number
  capPct: number
  targetCagrPct: number
  objective: Objective
}

export interface Metrics {
  totalReturnPct: number
  cagrPct: number
  maxDrawdownPct: number
  sharpe: number
  calmar: number
  annVolPct: number
  finalEquity: number
  roundTrips: number
  trades: number
  tPnl: number
  start: string
  end: string
  days: number
}

export interface CandidateResult {
  id: string
  kind: StrategyKind
  label: string
  trendMa: number
  coreRatio: number
  gridK: number
  minGapPct: number
  tranches: number
  biasPct?: number
  holdDays?: number
  priceZones?: Record<string, PriceZoneConfig>
  weightsPct?: Record<string, number>
  full: Metrics
  inSample?: Metrics
  outSample?: Metrics
}

export interface TradeRow {
  d: string
  symbol: string
  name: string
  side: 'buy' | 'sell'
  price: number
  qty: number
  amount: number
  fee: number
  reason: string
  pnl?: number
}

export interface AllocationRow {
  symbol: string
  name: string
  price: number
  targetWeightPct: number
  targetAmount: number
  targetLots: number
  firstBatchLots: number
  ma20: number | null
  ma60: number | null
  ma200: number | null
  atrPct: number
  tSellRef: number
  tBuyRef: number
}

export interface IndustryExposure {
  name: string
  value: number
  weightPct: number
}

export interface RiskMetrics {
  asOf: string
  cash: number
  cashPct: number
  investedPct: number
  topPosition?: { symbol: string; name: string; weightPct: number }
  topIndustry?: IndustryExposure
  industries: IndustryExposure[]
  avgCorrelation: number | null
  maxCorrelation: number | null
  maxCorrelationPair?: { a: string; b: string; value: number }
  currentDrawdownPct: number
  maxDrawdownPct: number
  warnings: string[]
}

export interface TradeSummary {
  buyAmount: number
  sellAmount: number
  totalFees: number
  realizedTPnl: number
  completedRoundTrips: number
  wins: number
  losses: number
  winRatePct: number | null
}

export interface WalkForwardFold {
  index: number
  trainStart: string
  trainEnd: string
  testStart: string
  testEnd: string
  selectedId: string
  selectedLabel: string
  strategyReturnPct: number
  strategyMddPct: number
  baselineReturnPct: number
  baselineMddPct: number
  excessReturnPct: number
  beatBaseline: boolean
}

export interface WalkForwardValidation {
  trainBars: number
  testBars: number
  folds: WalkForwardFold[]
  avgStrategyReturnPct: number
  avgBaselineReturnPct: number
  avgExcessReturnPct: number
  winRatePct: number
  selectedIds: string[]
  parameterStable: boolean
  note: string
}

export interface StockKline {
  dates: string[]
  /** ECharts K线顺序: [open, close, low, high] */
  values: [number, number, number, number][]
}

export interface BacktestDates {
  start: string
  end: string
  split: string
  commonStart?: string
}

export interface BacktestResult {
  config: {
    symbols: string[]
    totalCapital: number
    capPct: number
    targetCagrPct: number
  }
  dates: BacktestDates
  best: CandidateResult
  baseline?: CandidateResult
  candidates: CandidateResult[]
  equity: [string, number][]
  baselineEquity?: [string, number][]
  trades: TradeRow[]
  allocation: AllocationRow[]
  risk?: RiskMetrics
  tradeSummary?: TradeSummary
  walkForward?: WalkForwardValidation
  klineBySymbol?: Record<string, StockKline>
  optimalPriceZones?: Record<string, PriceZoneConfig>
  appliedWeightsPct?: Record<string, number>
  notes?: string[]
}

export interface PortfolioLabPayload {
  schemaVersion: number
  generatedAt: string
  dataStart: string
  dataEnd: string
  historyFormat: string
  historyDir: string
  universeCount: number
  historyBytes?: number
  defaults: PortfolioLabDefaults
  universe: UniverseItem[]
  dividends?: DividendCalendar
  notes?: string[]
  disclaimer: string
}

export interface DividendCalendar {
  updatedAt?: string
  source?: string
  /** {代码: [[除权除息日, 每股派现(元)], ...]} */
  items: Record<string, [string, number][]>
}

export interface BacktestParams {
  symbols: string[]
  totalCapital: number
  capPct: number
  targetCagrPct: number
  objective: Objective
  mode: 'auto' | 'price_zone_auto' | StrategyKind | 'dividend_hold'
  trendMa: number
  coreRatio: number
  gridK: number
  minGapPct: number
  tranches: number
  startDate?: string
  endDate?: string
  cashYieldPct?: number
  biasPct?: number
  holdDays?: number
  priceZones?: Record<string, PriceZoneConfig>
  weightMode?: WeightMode
  customWeightsPct?: Record<string, number>
}

export interface StrategySpec {
  kind: StrategyKind
  trendMa: number
  coreRatio: number
  gridK: number
  minGapPct: number
  tranches: number
  biasPct?: number
  holdDays?: number
}

export interface RawBars {
  symbol: string
  dates: string[]
  open: number[]
  high: number[]
  low: number[]
  close: number[]
}

interface StockSeries {
  open: number[]
  high: number[]
  low: number[]
  close: number[]
  prevClose: number[]
  atrPct: number[]
  ma: Record<number, number[]>
  origPos: number[]
  tradable: boolean[]
  readyPos: number
}

interface PreparedMarket {
  symbols: string[]
  names: Record<string, string>
  meta: Record<string, UniverseItem>
  calendar: string[]
  series: Record<string, StockSeries>
  /** 每只股票的除权除息日 → 每股派现（元），用于除权日尾盘策略 */
  exDates: Record<string, Map<string, number>>
  defaultStart: number
  commonStart: number
  end: number
}

interface FinalHolding {
  qty: number
  price: number
  value: number
}

interface SimOutput {
  spec: CandidateResult
  metrics: Metrics
  /** 只保存数值净值序列，避免为每组候选重复生成 [日期, 净值] 元组与日期副本。 */
  equity: number[]
  trades: TradeRow[]
  cash: number
  holdings: Record<string, FinalHolding>
}

const COMMISSION_RATE = 0.00025
const TRANSFER_RATE = 0.00001
const STAMP_RATE = 0.0005
const SLIPPAGE = 0.0005
const MIN_FEE = 5
const LOT_SIZE = 100
const WARMUP_BARS = 200
const MIN_BARS = 260
const GRID_MIN_SPACING_PCT = 0.6
const GRID_MAX_SPACING_PCT = 6.0
const TREND_OPTIONS = [0, 60, 120, 200]
const MA_COMPUTE_PERIODS = [20, 60, 120, 200]
const CORE_OPTIONS = [0.5, 0.7, 0.85]
const GRID_K_OPTIONS = [0.5, 0.7, 0.9, 1.2]
const DIVIDEND_HOLD_OPTIONS = [5, 10, 20, 40, 60]

const HISTORY_CACHE_LIMIT = 16
const historyCache = new Map<string, RawBars>()
/** 同一份原始日线只计算一次 ATR / 均线；RawBars 对象被缓存淘汰后可被垃圾回收。 */
const seriesCache = new WeakMap<RawBars, ReturnType<typeof buildSeries>>()

export const PORTFOLIO_LAB_NOTES = [
  '前复权日线，等价于现金分红自动再投资；闲置现金按所设年化收益率按交易日复利计息（默认 1.5% 近似货基/逆回购，可设为 0%）。',
  '已计入佣金（万 2.5，最低 5 元）、过户费、卖出印花税（0.05%）与 0.05% 滑点。',
  '单票权重 = min(单票上限, 1/标的数)，按整手成交；做T只使用卫星仓，不假设同日先高后低。',
  '核心—卫星做T是日线近似：只能用日内最高/最低价判断是否触价，无法还原真实成交顺序、盘口深度、涨跌停和部分成交，不能直接当作实盘信号。',
  '固定样本内/样本外按交易日 65% / 35% 切分；滚动检验另用最近 3 段、每段 60 个交易日，自动参数只允许使用对应训练窗选择。',
  '除权日尾盘策略：按东方财富分红送配记录里的「除权除息日」触发，用当日收盘价±0.05%滑点近似 14:57–15:00 尾盘竞价成交价；日线无法还原真实竞价盘口，也不含红利税差异。除权日买入不享有本次分红（股权登记日收盘持有才享有）。可选「买入后不卖（长期持有）」或「持有 N 个交易日后卖出（填权波段）」：前者只买一次并持有到回测结束，后者赚取除权后到卖出前的填权/价格波动；前复权价格已把后续现金分红视为再投资。',
]

// ---------------------------------------------------------------------------
// 基础工具
// ---------------------------------------------------------------------------

function round2(x: number): number {
  if (!Number.isFinite(x)) return 0
  return Number(x.toFixed(2))
}

function roundPrice(x: number): number {
  return Math.round((x + 1e-12) * 100) / 100
}

function buyFee(amount: number): number {
  return Math.max(MIN_FEE, amount * (COMMISSION_RATE + TRANSFER_RATE))
}

function sellFee(amount: number): number {
  return Math.max(MIN_FEE, amount * (COMMISSION_RATE + TRANSFER_RATE + STAMP_RATE))
}

function targetWeight(symbolCount: number, capPct: number): number {
  if (symbolCount <= 0) return 0
  return Math.max(0, Math.min(capPct / 100, 1 / symbolCount))
}

function resolveSymbolWeights(params: BacktestParams): Record<string, number> {
  const out: Record<string, number> = {}
  const n = params.symbols.length
  if (!n) return out
  if (params.weightMode === 'custom' && params.customWeightsPct) {
    for (const s of params.symbols) {
      out[s] = Math.max(0, Math.min(100, Number(params.customWeightsPct[s] ?? 0) || 0)) / 100
    }
    return out
  }
  const w = targetWeight(n, params.capPct)
  for (const s of params.symbols) out[s] = w
  return out
}

function resolveSymbolWeightsPct(params: BacktestParams): Record<string, number> {
  const map = resolveSymbolWeights(params)
  const out: Record<string, number> = {}
  for (const s of params.symbols) out[s] = round2((map[s] ?? 0) * 100)
  return out
}

function maxLotsForBudget(budget: number, price: number): number {
  if (budget <= 0 || price <= 0) return 0
  let lots = Math.floor((budget + 1e-9) / (price * LOT_SIZE))
  while (lots > 0) {
    const amount = price * LOT_SIZE * lots
    if (amount + buyFee(amount) <= budget + 1e-6) break
    lots -= 1
  }
  return Math.max(0, lots)
}

function dateSpanYears(start: string, end: string): number {
  const d0 = Date.parse(`${start}T00:00:00Z`)
  const d1 = Date.parse(`${end}T00:00:00Z`)
  return Math.max((d1 - d0) / 86400000 / 365.25, 1 / 365.25)
}

function dateIntToIso(n: number): string {
  const s = String(n)
  return `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)}`
}

function normalizeParams(p: BacktestParams): BacktestParams {
  const symbols: string[] = []
  for (const raw of p.symbols) {
    const code = String(raw).trim()
    if (code && !symbols.includes(code)) symbols.push(code)
  }
  return {
    ...p,
    symbols,
    totalCapital: Number(p.totalCapital) || 0,
    capPct: Math.max(0, Math.min(100, Number(p.capPct) || 0)),
    targetCagrPct: Number(p.targetCagrPct) || 0,
    coreRatio: Math.max(0, Math.min(1, Number(p.coreRatio) || 0)),
    gridK: Math.max(0.2, Math.min(3, Number(p.gridK) || 0.8)),
    minGapPct: Math.max(0, Math.min(5, Number(p.minGapPct) || 0.5)),
    tranches: Math.max(2, Math.min(6, Math.round(Number(p.tranches) || 4))),
    holdDays: Math.max(0, Math.min(120, Math.round(Number(p.holdDays ?? 20)))),
    startDate: (p.startDate || '').trim() || undefined,
    endDate: (p.endDate || '').trim() || undefined,
    cashYieldPct: Math.max(0, Math.min(10, Number(p.cashYieldPct ?? 0) || 0)),
    weightMode: p.weightMode || 'equal',
  }
}

// ---------------------------------------------------------------------------
// 历史分片按需加载
// ---------------------------------------------------------------------------

export function normalizeBase(base: string): string {
  return base.endsWith('/') ? base : `${base}/`
}

export async function loadHistoryShard(symbol: string, baseUrl: string): Promise<RawBars> {
  const base = normalizeBase(baseUrl)
  const key = `${base}|${symbol}`
  const cached = historyCache.get(key)
  if (cached) return cached
  const resp = await fetch(`${base}data/portfolio-lab-history/${encodeURIComponent(symbol)}.json.gz`)
  if (!resp.ok) throw new Error(`加载 ${symbol} 历史行情失败（HTTP ${resp.status}）`)
  const buf = await resp.arrayBuffer()
  const u8 = new Uint8Array(buf)
  let text: string
  if (u8.length > 2 && u8[0] === 0x1f && u8[1] === 0x8b) {
    const DS = (globalThis as unknown as { DecompressionStream?: new (format: string) => TransformStream<Uint8Array, Uint8Array> }).DecompressionStream
    if (!DS) throw new Error('当前浏览器不支持 gzip 解压，请改用新版 Chrome / Edge / Safari')
    const stream = new Blob([buf]).stream().pipeThrough(new DS('gzip'))
    text = await new Response(stream).text()
  } else {
    text = new TextDecoder().decode(buf)
  }
  const shard = JSON.parse(text) as { s?: string; rows?: number[][] }
  const rows = Array.isArray(shard.rows) ? shard.rows : []
  if (!rows.length) throw new Error(`${symbol} 历史行情为空`)
  const dates: string[] = []
  const open: number[] = []
  const high: number[] = []
  const low: number[] = []
  const close: number[] = []
  for (const row of rows) {
    dates.push(dateIntToIso(row[0]!))
    open.push(row[1]!)
    high.push(row[2]!)
    low.push(row[3]!)
    close.push(row[4]!)
  }
  const bars: RawBars = { symbol, dates, open, high, low, close }
  if (historyCache.size >= HISTORY_CACHE_LIMIT) {
    const firstKey = historyCache.keys().next().value
    if (firstKey) historyCache.delete(firstKey)
  }
  historyCache.set(key, bars)
  return bars
}

export async function loadHistories(
  symbols: string[],
  baseUrl: string,
  onProgress?: (done: number, total: number) => void,
): Promise<Record<string, RawBars>> {
  const out: Record<string, RawBars> = {}
  let done = 0
  const total = symbols.length
  await Promise.all(
    symbols.map(async (sym) => {
      out[sym] = await loadHistoryShard(sym, baseUrl)
      done += 1
      onProgress?.(done, total)
    }),
  )
  return out
}

export function clearHistoryCache(): void {
  historyCache.clear()
}

// ---------------------------------------------------------------------------
// 行情对齐与指标（无未来函数：第 i 日开盘只使用 i-1 日及以前数据）
// ---------------------------------------------------------------------------

function buildSeries(bars: RawBars): {
  dates: string[]
  open: number[]
  high: number[]
  low: number[]
  close: number[]
  prevClose: number[]
  atrPct: number[]
  ma: Record<number, number[]>
} {
  const n = bars.dates.length
  const { open, high, low, close } = bars
  const prevClose = new Array<number>(n).fill(NaN)
  for (let i = 1; i < n; i += 1) prevClose[i] = close[i - 1]!
  // ATR14：先用前缀和算出逐日真实波幅，再做 14 日滑动平均，复杂度从 O(14n) 降到 O(n)。
  const tr = new Array<number>(n).fill(0)
  for (let i = 0; i < n; i += 1) {
    const pc = prevClose[i]!
    const overnightHigh = Number.isFinite(pc) ? Math.abs(high[i]! - pc) : 0
    const overnightLow = Number.isFinite(pc) ? Math.abs(low[i]! - pc) : 0
    tr[i] = Math.max(high[i]! - low[i]!, overnightHigh, overnightLow)
  }
  const trPrefix = new Array<number>(n + 1).fill(0)
  for (let i = 0; i < n; i += 1) trPrefix[i + 1] = trPrefix[i]! + tr[i]!
  const atrPct = new Array<number>(n).fill(NaN)
  for (let i = 14; i < n; i += 1) {
    const trAvg = (trPrefix[i]! - trPrefix[i - 14]!) / 14
    const pd = prevClose[i]!
    atrPct[i] = pd && !Number.isNaN(pd) ? (trAvg / pd) * 100 : NaN
  }
  const ma: Record<number, number[]> = {}
  for (const m of MA_COMPUTE_PERIODS) {
    if (m <= 0) continue
    const rolling = new Array<number>(n).fill(NaN)
    let sum = 0
    for (let i = 0; i < n; i += 1) {
      sum += close[i]!
      if (i >= m) sum -= close[i - m]!
      if (i >= m - 1) rolling[i] = sum / m
    }
    // 第 i 日开盘执行只能用 i-1 日及以前的均线，整体右移一日
    const shifted = new Array<number>(n).fill(NaN)
    for (let i = 1; i < n; i += 1) shifted[i] = rolling[i - 1]!
    ma[m] = shifted
  }
  return { dates: bars.dates, open, high, low, close, prevClose, atrPct, ma }
}

function prepareMarket(
  barsMap: Record<string, RawBars>,
  meta: Record<string, UniverseItem>,
  symbols: string[],
  dividendItems?: Record<string, [string, number][]>,
): PreparedMarket {
  const names: Record<string, string> = {}
  for (const sym of symbols) names[sym] = meta[sym]?.name || sym
  if (!symbols.length) throw new Error('股票池为空')
  for (const sym of symbols) {
    if (!barsMap[sym] || barsMap[sym].dates.length < WARMUP_BARS + 5) {
      throw new Error(`${sym} 历史日线不足 ${WARMUP_BARS + 5} 条`)
    }
  }
  const raw: Record<string, ReturnType<typeof buildSeries>> = {}
  for (const sym of symbols) {
    const bars = barsMap[sym]!
    let built = seriesCache.get(bars)
    if (!built) {
      built = buildSeries(bars)
      seriesCache.set(bars, built)
    }
    raw[sym] = built
  }
  const dateSet = new Set<string>()
  const dateIndexes: Record<string, Map<string, number>> = {}
  for (const sym of symbols) {
    const m = new Map<string, number>()
    raw[sym!]!.dates.forEach((d, i) => {
      m.set(d, i)
      dateSet.add(d)
    })
    dateIndexes[sym] = m
  }
  const calendar = Array.from(dateSet).sort()
  if (calendar.length < WARMUP_BARS + 20) {
    throw new Error('所选标的的历史交易日期不足，无法完成 200 日均线预热')
  }
  const L = calendar.length
  const series: Record<string, StockSeries> = {}
  let earliestReady = L
  let latestReady = 0
  for (const sym of symbols) {
    const r = raw[sym]!
    const idx = dateIndexes[sym]!
    const open = new Array<number>(L).fill(0)
    const high = new Array<number>(L).fill(0)
    const low = new Array<number>(L).fill(0)
    const close = new Array<number>(L).fill(0)
    const prevClose = new Array<number>(L).fill(NaN)
    const atrPct = new Array<number>(L).fill(NaN)
    const ma20 = new Array<number>(L).fill(NaN)
    const ma60 = new Array<number>(L).fill(NaN)
    const ma120 = new Array<number>(L).fill(NaN)
    const ma200 = new Array<number>(L).fill(NaN)
    const origPos = new Array<number>(L).fill(-1)
    const tradable = new Array<boolean>(L).fill(false)
    let lastKnownClose = 0
    let firstValid = L - 1
    let foundValid = false
    for (let j = 0; j < L; j += 1) {
      const oi = idx.get(calendar[j]!)
      if (oi !== undefined) {
        tradable[j] = true
        origPos[j] = oi
        open[j] = r.open[oi]!
        high[j] = r.high[oi]!
        low[j] = r.low[oi]!
        close[j] = r.close[oi]!
        lastKnownClose = r.close[oi]!
        prevClose[j] = r.prevClose[oi]!
        atrPct[j] = r.atrPct[oi]!
        ma20[j] = r.ma[20]![oi]!
        ma60[j] = r.ma[60]![oi]!
        ma120[j] = r.ma[120]![oi]!
        ma200[j] = r.ma[200]![oi]!
        if (
          !foundValid
          && oi >= WARMUP_BARS
          && !Number.isNaN(prevClose[j]!)
          && !Number.isNaN(atrPct[j]!)
          && !Number.isNaN(ma20[j]!)
          && !Number.isNaN(ma60[j]!)
          && !Number.isNaN(ma120[j]!)
          && !Number.isNaN(ma200[j]!)
        ) {
          firstValid = j
          foundValid = true
        }
      } else {
        // 停牌或尚未上市：已上市停牌沿用前收盘盯市，未上市时为 0
        close[j] = lastKnownClose
      }
    }
    const aligned: StockSeries = {
      open,
      high,
      low,
      close,
      prevClose,
      atrPct,
      ma: { 20: ma20, 60: ma60, 120: ma120, 200: ma200 },
      origPos,
      tradable,
      readyPos: firstValid,
    }
    series[sym] = aligned
    earliestReady = Math.min(earliestReady, firstValid)
    latestReady = Math.max(latestReady, firstValid)
  }
  if (earliestReady >= L - 20) throw new Error('所选标的预热后剩余交易日不足 20 天')
  const commonStart = latestReady < L - 20 ? latestReady : earliestReady
  const exDates: Record<string, Map<string, number>> = {}
  for (const sym of symbols) {
    const map = new Map<string, number>()
    for (const row of dividendItems?.[sym] || []) {
      if (row && typeof row[0] === 'string' && row[0]) map.set(row[0], Number(row[1]) || 0)
    }
    exDates[sym] = map
  }
  return { symbols, names, meta, calendar, series, exDates, defaultStart: earliestReady, commonStart, end: L }
}

function hasExEventsInRange(market: PreparedMarket, fromPos: number, toPos: number): boolean {
  const s = Math.max(0, fromPos)
  const e = Math.min(market.end, toPos)
  for (const sym of market.symbols) {
    const map = market.exDates[sym]
    if (!map || !map.size) continue
    for (let pos = s; pos < e; pos += 1) {
      if (map.has(market.calendar[pos]!)) return true
    }
  }
  return false
}

// ---------------------------------------------------------------------------
// 策略描述与单策略模拟
// ---------------------------------------------------------------------------

export function specToCandidate(spec: StrategySpec): CandidateResult {
  let id: string
  let label: string
  if (spec.kind === 'buyhold') {
    id = 'buyhold'
    label = '买入持有（等权上限仓位）'
  } else if (spec.kind === 'dca') {
    id = `dca${spec.tranches}`
    label = `${spec.tranches} 个月分批买入（每 20 个交易日一批）`
  } else if (spec.kind === 'ma_bias') {
    const maN = spec.trendMa || 60
    const bPct = spec.biasPct ?? 5
    id = `bias-ma${maN}-c${Math.round(spec.coreRatio * 100)}-b${bPct}`
    label = `均线偏离波段 · MA${maN} ±${bPct}% · 核心 ${Math.round(spec.coreRatio * 100)}%`
  } else if (spec.kind === 'price_zone') {
    id = `zone-c${Math.round(spec.coreRatio * 100)}`
    label = `指定价格区间高抛低吸 · 核心 ${Math.round(spec.coreRatio * 100)}%`
  } else if (spec.kind === 'dividend') {
    const rawHd = Math.round(Number(spec.holdDays ?? 20))
    if (rawHd <= 0) {
      id = 'div-hold'
      label = '除权除息日尾盘买入 · 买入后不卖（长期持有）'
    } else {
      const hd = Math.max(1, Math.min(120, rawHd))
      id = `div-h${hd}`
      label = `除权除息日尾盘买入 · 持有 ${hd} 个交易日`
    }
  } else {
    id = `t-ma${spec.trendMa}-c${Math.round(spec.coreRatio * 100)}-k${spec.gridK.toFixed(1)}-g${spec.minGapPct.toFixed(1)}`
    const ma = spec.trendMa ? `MA${spec.trendMa} 趋势过滤` : '无均线过滤'
    label = `核心 ${Math.round(spec.coreRatio * 100)}% + 卫星做T · ATR系数 ${spec.gridK.toFixed(1)} · ${ma}`
  }
  const dummy: Metrics = {
    totalReturnPct: 0, cagrPct: 0, maxDrawdownPct: 0, sharpe: 0, calmar: 0, annVolPct: 0,
    finalEquity: 0, roundTrips: 0, trades: 0, tPnl: 0, start: '', end: '', days: 0,
  }
  return {
    id,
    kind: spec.kind,
    label,
    trendMa: spec.trendMa,
    coreRatio: spec.coreRatio,
    gridK: spec.gridK,
    minGapPct: spec.minGapPct,
    tranches: spec.tranches,
    biasPct: spec.biasPct,
    holdDays: spec.holdDays,
    full: dummy,
  }
}

export function candidateSpecs(): StrategySpec[] {
  const specs: StrategySpec[] = [
    { kind: 'buyhold', trendMa: 0, coreRatio: 1, gridK: 0.8, minGapPct: 0.5, tranches: 1 },
    { kind: 'dca', trendMa: 0, coreRatio: 1, gridK: 0.8, minGapPct: 0.5, tranches: 4 },
  ]
  for (const ma of TREND_OPTIONS) {
    for (const core of CORE_OPTIONS) {
      for (const k of GRID_K_OPTIONS) {
        specs.push({ kind: 'grid_t', trendMa: ma, coreRatio: core, gridK: k, minGapPct: 0.5, tranches: 1 })
      }
    }
  }
  for (const ma of [20, 60]) {
    for (const core of [0.5, 0.7]) {
      for (const biasPct of [4, 6]) {
        specs.push({ kind: 'ma_bias', trendMa: ma, coreRatio: core, gridK: 0.8, minGapPct: 0.5, tranches: 1, biasPct })
      }
    }
  }
  for (const holdDays of DIVIDEND_HOLD_OPTIONS) {
    specs.push({ kind: 'dividend', trendMa: 0, coreRatio: 0, gridK: 0.8, minGapPct: 0.5, tranches: 1, holdDays })
  }
  // holdDays = 0 表示除权日尾盘买入后一直持有不卖
  specs.push({ kind: 'dividend', trendMa: 0, coreRatio: 0, gridK: 0.8, minGapPct: 0.5, tranches: 1, holdDays: 0 })
  return specs
}

export function objectiveSortKey(m: Metrics, objective: Objective): [number, number] {
  if (objective === 'sharpe') return [m.sharpe, m.cagrPct]
  if (objective === 'calmar') return [m.calmar, m.cagrPct]
  if (objective === 'mdd') return [m.maxDrawdownPct, m.sharpe]
  return [m.cagrPct, m.sharpe]
}

export function sortCandidates(candidates: CandidateResult[], objective: Objective): CandidateResult[] {
  return [...candidates].sort((a, b) => {
    const ka = objectiveSortKey(a.full, objective)
    const kb = objectiveSortKey(b.full, objective)
    if (kb[0] !== ka[0]) return kb[0] - ka[0]
    return kb[1] - ka[1]
  })
}

function trendOn(ser: StockSeries, pos: number, trendMa: number): boolean {
  if (trendMa <= 0) return true
  const ma = ser.ma[trendMa]
  if (!ma) return true
  const pc = ser.prevClose[pos]!
  const mv = ma[pos]!
  if (Number.isNaN(pc) || Number.isNaN(mv)) return false
  return pc > mv
}

function computeMetrics(
  equity: number[],
  startDate: string,
  endDate: string,
  totalCapital: number,
  roundTrips: number,
  trades: number,
  tPnl: number,
): Metrics {
  const n = equity.length
  if (!n) {
    return {
      totalReturnPct: 0, cagrPct: 0, maxDrawdownPct: 0, sharpe: 0, calmar: 0, annVolPct: 0,
      finalEquity: totalCapital, roundTrips, trades, tPnl: round2(tPnl), start: '', end: '', days: 0,
    }
  }
  const finalEq = equity[n - 1]!
  const totalRet = totalCapital > 0 ? finalEq / totalCapital - 1 : 0
  const years = dateSpanYears(startDate, endDate)
  const cagr = finalEq > 0 && totalCapital > 0 ? (finalEq / totalCapital) ** (1 / years) - 1 : -1
  let peak = equity[0]!
  let mdd = 0
  // Welford 在线算法累计收益率均值与方差，避免为每次模拟再建一条收益率数组
  let meanR = 0
  let m2 = 0
  let retCount = 0
  for (let i = 0; i < n; i += 1) {
    const v = equity[i]!
    if (v > peak) peak = v
    const dd = peak > 0 ? v / peak - 1 : 0
    if (dd < mdd) mdd = dd
    if (i > 0) {
      const prev = equity[i - 1]!
      if (prev > 0) {
        const r = v / prev - 1
        retCount += 1
        const delta = r - meanR
        meanR += delta / retCount
        m2 += delta * (r - meanR)
      }
    }
  }
  const stdR = retCount > 1 ? Math.sqrt(Math.max(0, m2 / (retCount - 1))) : 0
  const annVol = stdR > 0 ? stdR * Math.sqrt(252) : 0
  const sharpe = stdR > 1e-12 ? (meanR / stdR) * Math.sqrt(252) : 0
  const calmar = mdd < -1e-12 ? cagr / Math.abs(mdd) : 0
  return {
    totalReturnPct: round2(totalRet * 100),
    cagrPct: round2(cagr * 100),
    maxDrawdownPct: round2(mdd * 100),
    sharpe: round2(sharpe),
    calmar: round2(calmar),
    annVolPct: round2(annVol * 100),
    finalEquity: round2(finalEq),
    roundTrips,
    trades,
    tPnl: round2(tPnl),
    start: startDate,
    end: endDate,
    days: n,
  }
}

function simulate(
  market: PreparedMarket,
  params: BacktestParams,
  spec: StrategySpec,
  startPos = market.defaultStart,
  endPos = market.end,
  collectTrades = true,
): SimOutput {
  const start = Math.max(0, startPos)
  const end = Math.min(market.end, endPos)
  if (end - start < 5) throw new Error('回测区间过短（不足 5 个交易日）')
  const symbols = params.symbols
  const n = symbols.length
  const defaultWeight = targetWeight(n, params.capPct)
  const weightsMap = resolveSymbolWeights(params)
  const tranches = spec.kind === 'dca' ? Math.max(2, Math.min(6, Math.round(spec.tranches || 4))) : 1
  const holdDays = spec.kind === 'dividend'
    ? Math.max(0, Math.min(120, Math.round(Number(spec.holdDays ?? 20))))
    : 1

  let cash = params.totalCapital
  const shares: Record<string, number> = {}
  const satLots: Record<string, number> = {}
  const satHeld: Record<string, number> = {}
  const lastSell: Record<string, number | null> = {}
  const entered: Record<string, boolean> = {}
  const dcaDone: Record<string, number> = {}
  const dcaNext: Record<string, number> = {}
  const divSellPos: Record<string, number> = {}
  const divCost: Record<string, number> = {}
  for (const s of symbols) {
    shares[s] = 0
    satLots[s] = 0
    satHeld[s] = 0
    lastSell[s] = null
    entered[s] = false
    dcaDone[s] = 0
    dcaNext[s] = start
    divSellPos[s] = -1
    divCost[s] = 0
  }

  const trades: TradeRow[] = []
  const equity: number[] = []
  let roundTrips = 0
  let tPnlTotal = 0
  let tradesCount = 0
  const dailyCashRate = (params.cashYieldPct || 0) > 0 ? (1 + (params.cashYieldPct || 0) / 100) ** (1 / 252) - 1 : 0

  const logTrade = (day: string, sym: string, side: 'buy' | 'sell', price: number, qty: number, amount: number, fee: number, reason: string) => {
    tradesCount += 1
    if (!collectTrades) return
    trades.push({
      d: day, symbol: sym, name: market.names[sym] || sym, side,
      price: round2(price), qty, amount: round2(amount), fee: round2(fee), reason,
    })
  }

  const buyLots = (sym: string, pos: number, inputLots: number, reason: string, limitPrice?: number, execPrice?: number): [number, number] => {
    let lots = inputLots
    if (lots <= 0) return [0, 0]
    const day = market.calendar[pos]!
    const baseOpen = execPrice && execPrice > 0 ? execPrice : market.series[sym]!.open[pos]!
    const rawPx = limitPrice && limitPrice > 0 ? Math.min(baseOpen, limitPrice) : baseOpen
    const px = roundPrice(rawPx * (1 + SLIPPAGE))
    let qty = lots * LOT_SIZE
    let amount = px * qty
    let fee = buyFee(amount)
    let total = amount + fee
    if (total > cash + 1e-6) {
      while (lots > 0) {
        qty = lots * LOT_SIZE
        amount = px * qty
        fee = buyFee(amount)
        total = amount + fee
        if (total <= cash + 1e-6) break
        lots -= 1
      }
      if (lots <= 0) return [0, 0]
    }
    cash -= total
    shares[sym] = (shares[sym] ?? 0) + qty
    logTrade(day, sym, 'buy', px, qty, amount, fee, reason)
    return [lots, total]
  }

  const sellLots = (sym: string, pos: number, price: number, lots: number, reason: string): number => {
    const qty = lots * LOT_SIZE
    const amount = price * qty
    const fee = sellFee(amount)
    cash += amount - fee
    shares[sym] = (shares[sym] ?? 0) - qty
    logTrade(market.calendar[pos]!, sym, 'sell', price, qty, amount, fee, reason)
    return fee
  }

  for (let pos = start; pos < end; pos += 1) {
    if (pos > start && dailyCashRate > 0 && cash > 0) {
      cash *= 1 + dailyCashRate
    }
    for (const sym of symbols) {
      const ser = market.series[sym]!
      if (pos < ser.readyPos || !ser.tradable[pos]) continue
      const symWeight = weightsMap[sym] ?? defaultWeight
      if (symWeight <= 1e-6) continue
      const targetAmount = params.totalCapital * symWeight
      if (spec.kind === 'buyhold') {
        if (!entered[sym]) {
          const px = roundPrice(ser.open[pos]! * (1 + SLIPPAGE))
          const lots = maxLotsForBudget(targetAmount, px)
          if (lots > 0) {
            const [got] = buyLots(sym, pos, lots, '首次建仓（上限仓位）')
            if (got > 0) entered[sym] = true
          }
        }
      } else if (spec.kind === 'dca') {
        const nextPos = Math.max(dcaNext[sym] ?? start, ser.readyPos)
        if ((dcaDone[sym] ?? 0) < tranches && pos >= nextPos) {
          const budget = targetAmount / tranches
          const px = roundPrice(ser.open[pos]! * (1 + SLIPPAGE))
          const lots = maxLotsForBudget(budget, px)
          const done = dcaDone[sym] ?? 0
          if (lots > 0) buyLots(sym, pos, lots, `分批买入 ${done + 1}/${tranches}`)
          dcaDone[sym] = done + 1
          dcaNext[sym] = pos + 20
        }
      } else if (spec.kind === 'ma_bias') {
        const maN = spec.trendMa || 60
        const band = Math.max(1, spec.biasPct ?? 5) / 100
        const maArr = ser.ma[maN] || ser.ma[60]!
        const maRef = maArr[pos]!
        if (!entered[sym]) {
          const pxEntry = roundPrice(ser.open[pos]! * (1 + SLIPPAGE))
          const lots = maxLotsForBudget(targetAmount, pxEntry)
          if (lots > 0) {
            const [got] = buyLots(sym, pos, lots, '底仓建仓（均线偏离策略）')
            if (got > 0) {
              entered[sym] = true
              const core = Math.min(got, Math.max(0, Math.floor(got * Math.max(0, Math.min(1, spec.coreRatio)) + 1e-9)))
              satLots[sym] = got - core
              satHeld[sym] = got - core
            }
          }
          continue
        }
        if ((satLots[sym] ?? 0) <= 0 || Number.isNaN(maRef) || maRef <= 0) continue
        const held = satHeld[sym] ?? 0
        if (held > 0) {
          const sellTrigger = maRef * (1 + band)
          if (ser.high[pos]! >= sellTrigger) {
            const fill = roundPrice(Math.max(ser.open[pos]!, sellTrigger))
            sellLots(sym, pos, fill, held, `偏离MA${maN}+${(band * 100).toFixed(0)}%高抛`)
            satHeld[sym] = 0
            lastSell[sym] = fill
          }
        } else if (lastSell[sym] !== null && lastSell[sym] !== undefined) {
          const last = lastSell[sym] as number
          const buyTrigger = maRef * (1 - band)
          if (ser.low[pos]! <= buyTrigger) {
            const fill = roundPrice(Math.min(ser.open[pos]!, buyTrigger) * (1 + SLIPPAGE))
            const lotsToBuy = satLots[sym] ?? 0
            const qty = lotsToBuy * LOT_SIZE
            const amount = fill * qty
            const fee = buyFee(amount)
            if (amount + fee <= cash + 1e-6) {
              const beforeCash = cash
              const [got] = buyLots(sym, pos, lotsToBuy, `偏离MA${maN}-${(band * 100).toFixed(0)}%低吸`, buyTrigger)
              if (got > 0) {
                const sellAmount = last * qty
                const pnl = sellAmount - sellFee(sellAmount) - (beforeCash - cash)
                satHeld[sym] = (satHeld[sym] ?? 0) + got
                roundTrips += 1
                tPnlTotal += pnl
                const lastTrade = trades[trades.length - 1]
                if (lastTrade) {
                  lastTrade.pnl = round2(pnl)
                  lastTrade.reason = `做T买回（MA${maN}低吸·第${roundTrips}轮）`
                }
                lastSell[sym] = null
              }
            }
          }
        }
      } else if (spec.kind === 'price_zone') {
        const zone = params.priceZones?.[sym]
        const buyTarget = zone && zone.buyPrice > 0 ? zone.buyPrice : 0
        const sellTarget = zone && zone.sellPrice > 0 ? zone.sellPrice : 0
        if (!entered[sym]) {
          const triggered = buyTarget <= 0 || ser.low[pos]! <= buyTarget
          if (triggered) {
            const basePx = buyTarget > 0 ? Math.min(ser.open[pos]!, buyTarget) : ser.open[pos]!
            const pxEntry = roundPrice(basePx * (1 + SLIPPAGE))
            const lots = maxLotsForBudget(targetAmount, pxEntry)
            if (lots > 0) {
              const [got] = buyLots(
                sym,
                pos,
                lots,
                buyTarget > 0 ? `触及目标买价 ${buyTarget.toFixed(2)} 建仓` : '区间策略建仓',
                buyTarget > 0 ? buyTarget : undefined,
              )
              if (got > 0) {
                entered[sym] = true
                const core = Math.min(got, Math.max(0, Math.floor(got * Math.max(0, Math.min(1, spec.coreRatio)) + 1e-9)))
                satLots[sym] = got - core
                satHeld[sym] = got - core
              }
            }
          }
          continue
        }
        if ((satLots[sym] ?? 0) <= 0) continue
        const held = satHeld[sym] ?? 0
        if (held > 0 && sellTarget > 0 && ser.high[pos]! >= sellTarget) {
          const fill = roundPrice(Math.max(ser.open[pos]!, sellTarget))
          sellLots(sym, pos, fill, held, `触及目标卖价 ${sellTarget.toFixed(2)} 卖出`)
          satHeld[sym] = 0
          lastSell[sym] = fill
        } else if (held === 0 && lastSell[sym] !== null && lastSell[sym] !== undefined && buyTarget > 0 && ser.low[pos]! <= buyTarget) {
          const last = lastSell[sym] as number
          const fill = roundPrice(Math.min(ser.open[pos]!, buyTarget) * (1 + SLIPPAGE))
          const lotsToBuy = satLots[sym] ?? 0
          const qty = lotsToBuy * LOT_SIZE
          const amount = fill * qty
          const fee = buyFee(amount)
          if (amount + fee <= cash + 1e-6) {
            const beforeCash = cash
            const [got] = buyLots(sym, pos, lotsToBuy, `做T买回（目标价 ${buyTarget.toFixed(2)}）`, buyTarget)
            if (got > 0) {
              const sellAmount = last * qty
              const pnl = sellAmount - sellFee(sellAmount) - (beforeCash - cash)
              satHeld[sym] = (satHeld[sym] ?? 0) + got
              roundTrips += 1
              tPnlTotal += pnl
              const lastTrade = trades[trades.length - 1]
              if (lastTrade) {
                lastTrade.pnl = round2(pnl)
                lastTrade.reason = `做T买回（目标价 ${buyTarget.toFixed(2)}·第${roundTrips}轮）`
              }
              lastSell[sym] = null
            }
          }
        }
      } else if (spec.kind === 'dividend') {
        const exMap = market.exDates[sym]
        if (!exMap || !exMap.size) continue
        const day = market.calendar[pos]!
        const heldLots = Math.floor((shares[sym] ?? 0) / LOT_SIZE)
        // holdDays > 0：到期卖出（填权波段）；holdDays === 0：买入后一直持有不卖
        if (holdDays > 0 && heldLots > 0 && (divSellPos[sym] ?? -1) >= 0 && pos >= (divSellPos[sym] ?? 0)) {
          const rawCloseSell = ser.close[pos]!
          if (rawCloseSell > 0) {
            const fill = roundPrice(rawCloseSell * (1 - SLIPPAGE))
            const beforeCash = cash
            sellLots(sym, pos, fill, heldLots, `持有 ${holdDays} 个交易日到期 · 收盘卖出（除权后填权波段）`)
            const proceeds = cash - beforeCash
            const cost = divCost[sym] ?? 0
            const pnl = proceeds - cost
            roundTrips += 1
            tPnlTotal += pnl
            const lastTrade = trades[trades.length - 1]
            if (lastTrade) lastTrade.pnl = round2(pnl)
            divCost[sym] = 0
            divSellPos[sym] = -1
          }
        }
        // 除权除息日尾盘竞价买入：用当日收盘价 + 滑点近似，除权日买入不享有本次分红
        if ((shares[sym] ?? 0) === 0 && exMap.has(day)) {
          const rawClose = ser.close[pos]!
          if (!(rawClose > 0)) continue
          const px = roundPrice(rawClose * (1 + SLIPPAGE))
          const lots = maxLotsForBudget(targetAmount, px)
          if (lots > 0) {
            const dps = exMap.get(day) || 0
            const holdText = holdDays > 0 ? '' : '·买入后不卖'
            const reason = `除权除息日尾盘竞价买入（收盘价近似，10派${(dps * 10).toFixed(2)}元${holdText}）`
            const [got, total] = buyLots(sym, pos, lots, reason, undefined, rawClose)
            if (got > 0) {
              divCost[sym] = total
              divSellPos[sym] = holdDays > 0 ? pos + holdDays : -1
            }
          }
        }
      } else {
        if (!entered[sym]) {
          if (trendOn(ser, pos, spec.trendMa)) {
            const pxEntry = roundPrice(ser.open[pos]! * (1 + SLIPPAGE))
            const lots = maxLotsForBudget(targetAmount, pxEntry)
            if (lots > 0) {
              const [got] = buyLots(sym, pos, lots, '底仓建仓（策略目标仓位）')
              if (got > 0) {
                entered[sym] = true
                let core = Math.floor(got * Math.max(0, Math.min(1, spec.coreRatio)) + 1e-9)
                core = Math.min(got, Math.max(0, core))
                satLots[sym] = got - core
                satHeld[sym] = got - core
              }
            }
          }
          continue
        }
        if ((satLots[sym] ?? 0) <= 0 || !trendOn(ser, pos, spec.trendMa)) continue
        const pc = ser.prevClose[pos]!
        const atr = ser.atrPct[pos]!
        if (Number.isNaN(pc) || Number.isNaN(atr) || pc <= 0) continue
        const spacingPct = Math.min(GRID_MAX_SPACING_PCT, Math.max(GRID_MIN_SPACING_PCT, spec.gridK * atr))
        const spacing = spacingPct / 100
        const held = satHeld[sym] ?? 0
        if (held > 0) {
          const sellTrigger = pc * (1 + spacing)
          if (ser.high[pos]! >= sellTrigger) {
            const fill = roundPrice(Math.max(ser.open[pos]!, sellTrigger))
            sellLots(sym, pos, fill, held, '做T卖出（卫星仓）')
            satHeld[sym] = 0
            lastSell[sym] = fill
          }
        } else if (lastSell[sym] !== null && lastSell[sym] !== undefined) {
          const last = lastSell[sym] as number
          const limitBuy = pc * (1 - spacing)
          const gap = Math.max(spec.minGapPct / 100, spacing * 0.5)
          const targetBuy = Math.min(limitBuy, last * (1 - gap))
          if (ser.low[pos]! <= targetBuy) {
            const fill = roundPrice(Math.min(ser.open[pos]!, targetBuy))
            const lotsToBuy = satLots[sym] ?? 0
            const qty = lotsToBuy * LOT_SIZE
            const amount = fill * qty
            const fee = buyFee(amount)
            if (amount + fee <= cash + 1e-6) {
              const beforeCash = cash
              const [got] = buyLots(sym, pos, lotsToBuy, '做T买回（卫星仓）')
              if (got > 0) {
                const sellAmount = last * qty
                const pnl = sellAmount - sellFee(sellAmount) - (beforeCash - cash)
                satHeld[sym] = (satHeld[sym] ?? 0) + got
                roundTrips += 1
                tPnlTotal += pnl
                const lastTrade = trades[trades.length - 1]
                if (lastTrade) {
                  lastTrade.pnl = round2(pnl)
                  lastTrade.reason = `做T买回（第 ${roundTrips} 轮）`
                }
                lastSell[sym] = null
              }
            }
          }
        }
      }
    }
    let eq = cash
    for (const sym of symbols) eq += (shares[sym] ?? 0) * market.series[sym]!.close[pos]!
    equity.push(eq)
  }

  const specCand = specToCandidate(spec)
  const lastPos = Math.max(start, end - 1)
  const holdings: Record<string, FinalHolding> = {}
  for (const sym of symbols) {
    const qty = shares[sym] ?? 0
    const price = market.series[sym]!.close[lastPos] ?? 0
    holdings[sym] = { qty, price: round2(price), value: round2(qty * price) }
  }
  return {
    spec: specCand,
    metrics: computeMetrics(
      equity,
      market.calendar[start] || '',
      market.calendar[end - 1] || '',
      params.totalCapital,
      roundTrips,
      tradesCount,
      tPnlTotal,
    ),
    equity,
    trades,
    cash: round2(cash),
    holdings,
  }
}

function downsampleCurve(
  equity: number[],
  calendar: string[],
  startPos: number,
  limit = 180,
): [string, number][] {
  const total = equity.length
  if (!total) return []
  const point = (i: number): [string, number] => [
    calendar[startPos + i] || '',
    round2(equity[i] ?? 0),
  ]
  if (total <= limit) {
    const out: [string, number][] = new Array(total)
    for (let i = 0; i < total; i += 1) out[i] = point(i)
    return out
  }
  const step = (total - 1) / (limit - 1)
  const seen = new Set<number>()
  const out: [string, number][] = []
  for (let i = 0; i < limit; i += 1) {
    const idx = Math.round(i * step)
    if (seen.has(idx)) continue
    seen.add(idx)
    out.push(point(idx))
  }
  return out
}

function buildKlineBySymbol(market: PreparedMarket, startPos: number, endPos: number): Record<string, StockKline> {
  const out: Record<string, StockKline> = {}
  for (const sym of market.symbols) {
    const ser = market.series[sym]!
    const dates: string[] = []
    const values: [number, number, number, number][] = []
    for (let i = startPos; i < endPos; i += 1) {
      if (!ser.tradable[i]) continue
      dates.push(market.calendar[i]!)
      values.push([
        roundPrice(ser.open[i]!),
        roundPrice(ser.close[i]!),
        roundPrice(ser.low[i]!),
        roundPrice(ser.high[i]!),
      ])
    }
    out[sym] = { dates, values }
  }
  return out
}

function latestAllocation(
  market: PreparedMarket,
  params: BacktestParams,
  spec: StrategySpec,
  endPos = market.end,
): AllocationRow[] {
  const defaultWeight = targetWeight(params.symbols.length, params.capPct)
  const weightsMap = resolveSymbolWeights(params)
  const end = Math.max(0, endPos - 1)
  const rows: AllocationRow[] = []
  for (const sym of params.symbols) {
    const weight = weightsMap[sym] ?? defaultWeight
    const targetAmount = params.totalCapital * weight
    const ser = market.series[sym]!
    const close = ser.close[end] ?? 0
    const ma20 = ser.close.slice(Math.max(0, end - 19), end + 1).reduce((a, b) => a + b, 0) / Math.min(20, end + 1)
    const ma60 = ser.close.slice(Math.max(0, end - 59), end + 1).reduce((a, b) => a + b, 0) / Math.min(60, end + 1)
    const ma200 = ser.close.slice(Math.max(0, end - 199), end + 1).reduce((a, b) => a + b, 0) / Math.min(200, end + 1)
    const atr = ser.atrPct[end] ?? 2.0
    const atrVal = Number.isNaN(atr) ? 2.0 : atr
    const px = roundPrice(close)
    const lots = maxLotsForBudget(targetAmount, px)
    const firstLots = lots ? Math.max(1, Math.round(lots * 0.5)) : 0
    const k = spec.kind === 'grid_t' ? spec.gridK : 0.8
    const spacingPct = Math.min(GRID_MAX_SPACING_PCT, Math.max(GRID_MIN_SPACING_PCT, k * atrVal))
    rows.push({
      symbol: sym,
      name: market.names[sym] || sym,
      price: px,
      targetWeightPct: round2(weight * 100),
      targetAmount: round2(targetAmount),
      targetLots: lots,
      firstBatchLots: firstLots,
      ma20: end >= 19 ? round2(ma20) : null,
      ma60: end >= 59 ? round2(ma60) : null,
      ma200: end >= 199 ? round2(ma200) : null,
      atrPct: round2(atrVal),
      tSellRef: roundPrice(px * (1 + spacingPct / 100)),
      tBuyRef: roundPrice(px * (1 - spacingPct / 100)),
    })
  }
  return rows
}

function resolveRange(market: PreparedMarket, params: BacktestParams): { start: number; end: number } {
  let start = market.defaultStart
  let end = market.end
  if (params.startDate) {
    const idx = market.calendar.findIndex((d, i) => i >= market.defaultStart && d >= params.startDate!)
    if (idx < 0) throw new Error(`所选开始日期 ${params.startDate} 晚于全部共同交易日`)
    start = idx
  }
  if (params.endDate) {
    let idx = -1
    for (let i = market.end - 1; i >= start; i -= 1) {
      if (market.calendar[i]! <= params.endDate!) {
        idx = i
        break
      }
    }
    if (idx < 0) throw new Error(`所选结束日期 ${params.endDate} 早于起始交易日`)
    end = idx + 1
  }
  if (end - start < 20) {
    throw new Error('所选回测区间有效交易日不足 20 天，请放宽起止日期')
  }
  return { start, end }
}

function splitPosition(start: number, end: number): number {
  const totalDays = end - start
  const split = start + Math.max(10, Math.floor(totalDays * 0.65))
  return Math.min(split, end - 10)
}

function currentDrawdownPct(equity: number[]): number {
  if (!equity.length) return 0
  let peak = equity[0]!
  let dd = 0
  for (const value of equity) {
    if (value > peak) peak = value
    dd = Math.min(dd, peak > 0 ? value / peak - 1 : 0)
  }
  return round2(dd * 100)
}

function correlation(a: number[], b: number[]): number | null {
  const n = Math.min(a.length, b.length)
  if (n < 30) return null
  const ra = a.slice(a.length - n)
  const rb = b.slice(b.length - n)
  const ma = ra.reduce((x, y) => x + y, 0) / n
  const mb = rb.reduce((x, y) => x + y, 0) / n
  let cov = 0
  let va = 0
  let vb = 0
  for (let i = 0; i < n; i += 1) {
    const da = ra[i]! - ma
    const db = rb[i]! - mb
    cov += da * db
    va += da * da
    vb += db * db
  }
  if (va <= 1e-12 || vb <= 1e-12) return null
  return cov / Math.sqrt(va * vb)
}

export function summarizeTrades(trades: TradeRow[]): TradeSummary {
  let buyAmount = 0
  let sellAmount = 0
  let totalFees = 0
  let realizedTPnl = 0
  let completedRoundTrips = 0
  let wins = 0
  let losses = 0
  for (const trade of trades) {
    totalFees += trade.fee || 0
    if (trade.side === 'buy') buyAmount += trade.amount || 0
    if (trade.side === 'sell') sellAmount += trade.amount || 0
    if (trade.pnl !== undefined && Number.isFinite(trade.pnl)) {
      realizedTPnl += trade.pnl
      completedRoundTrips += 1
      if (trade.pnl > 0) wins += 1
      if (trade.pnl < 0) losses += 1
    }
  }
  return {
    buyAmount: round2(buyAmount),
    sellAmount: round2(sellAmount),
    totalFees: round2(totalFees),
    realizedTPnl: round2(realizedTPnl),
    completedRoundTrips,
    wins,
    losses,
    winRatePct: completedRoundTrips ? round2((wins / completedRoundTrips) * 100) : null,
  }
}

function buildRiskMetrics(
  market: PreparedMarket,
  output: SimOutput,
  equity: number[],
): RiskMetrics {
  const asOf = market.calendar[market.end - 1] || ''
  const values = Object.values(output.holdings)
  const holdingValue = values.reduce((sum, h) => sum + h.value, 0)
  const totalEquity = Math.max(1, output.cash + holdingValue)
  const holdings = market.symbols
    .map((symbol) => {
      const h = output.holdings[symbol] || { qty: 0, price: 0, value: 0 }
      return {
        symbol,
        name: market.names[symbol] || symbol,
        value: h.value,
        weightPct: round2((h.value / totalEquity) * 100),
      }
    })
    .filter((row) => row.value > 1)
    .sort((a, b) => b.value - a.value)

  const industryMap = new Map<string, IndustryExposure>()
  for (const row of holdings) {
    const item = market.meta[row.symbol]
    const name = item?.industry || item?.sector || '未分类'
    const current = industryMap.get(name) || { name, value: 0, weightPct: 0 }
    current.value += row.value
    current.weightPct = round2((current.value / totalEquity) * 100)
    industryMap.set(name, current)
  }
  const industries = Array.from(industryMap.values()).sort((a, b) => b.value - a.value)

  const heldSymbols = holdings.map((h) => h.symbol)
  const correlations: { a: string; b: string; value: number }[] = []
  for (let i = 0; i < heldSymbols.length; i += 1) {
    for (let j = i + 1; j < heldSymbols.length; j += 1) {
      const a = heldSymbols[i]!
      const b = heldSymbols[j]!
      const closesA = market.series[a]!.close.slice(-121)
      const closesB = market.series[b]!.close.slice(-121)
      const ra: number[] = []
      const rb: number[] = []
      for (let k = 1; k < closesA.length; k += 1) {
        if (closesA[k - 1]! > 0 && closesB[k - 1]! > 0) {
          ra.push(closesA[k]! / closesA[k - 1]! - 1)
          rb.push(closesB[k]! / closesB[k - 1]! - 1)
        }
      }
      const value = correlation(ra, rb)
      if (value !== null) correlations.push({ a, b, value })
    }
  }
  const avgCorrelation = correlations.length
    ? round2(correlations.reduce((sum, x) => sum + x.value, 0) / correlations.length)
    : null
  const maxCorrelationItem = correlations.sort((a, b) => b.value - a.value)[0]
  const maxCorrelation = maxCorrelationItem ? round2(maxCorrelationItem.value) : null

  const currentDd = currentDrawdownPct(equity)
  const maxDd = output.metrics.maxDrawdownPct
  const cashPct = round2((output.cash / totalEquity) * 100)
  const investedPct = round2(100 - cashPct)
  const topPosition = holdings[0]
    ? { symbol: holdings[0].symbol, name: holdings[0].name, weightPct: holdings[0].weightPct }
    : undefined
  const topIndustry = industries[0]

  const warnings: string[] = []
  if (!holdings.length) {
    warnings.push('期末没有股票持仓，组合接近全现金；这可能是趋势过滤或做T未买回造成的，不代表全程低风险。')
  } else if (holdings.length <= 2) {
    warnings.push('期末持仓不超过 2 只，个股集中度较高，单只股票利空会明显影响组合。')
  }
  if (topPosition && topPosition.weightPct >= 25) {
    warnings.push(`第一大持仓 ${topPosition.name} 占总资产 ${topPosition.weightPct}%，高于 25% 的集中度提示线。`)
  }
  if (topIndustry && topIndustry.weightPct >= 30) {
    warnings.push(`第一大行业「${topIndustry.name}」占总资产 ${topIndustry.weightPct}%，行业暴露集中。`)
  }
  if (avgCorrelation !== null && avgCorrelation >= 0.7) {
    warnings.push(`持仓近 120 日平均相关性 ${avgCorrelation}，同涨同跌较强，分散效果有限。`)
  }
  if (maxCorrelationItem && maxCorrelationItem.value >= 0.85) {
    warnings.push(`${market.names[maxCorrelationItem.a]} 与 ${market.names[maxCorrelationItem.b]} 相关性达到 ${round2(maxCorrelationItem.value)}，可能是重复暴露。`)
  }
  if (maxDd <= -20) {
    warnings.push(`回测最大回撤 ${maxDd}%，超过 -20% 的风险提示线；历史回撤不代表未来下限。`)
  }
  if (currentDd <= -15) {
    warnings.push(`期末净值距区间高点仍回撤 ${currentDd}%，策略尚未修复前期亏损。`)
  }
  if (!warnings.length) warnings.push('按当前阈值未发现明显的行业、相关性或回撤集中信号，但样本期较短，不代表没有尾部风险。')

  return {
    asOf,
    cash: output.cash,
    cashPct,
    investedPct,
    topPosition,
    topIndustry,
    industries: industries.slice(0, 8),
    avgCorrelation,
    maxCorrelation,
    maxCorrelationPair: maxCorrelationItem
      ? {
          a: maxCorrelationItem.a,
          b: maxCorrelationItem.b,
          value: round2(maxCorrelationItem.value),
        }
      : undefined,
    currentDrawdownPct: currentDd,
    maxDrawdownPct: maxDd,
    warnings,
  }
}

function resolveSpecFromParams(params: BacktestParams): StrategySpec {
  if (params.mode === 'dca') {
    return { kind: 'dca', trendMa: 0, coreRatio: 1, gridK: params.gridK, minGapPct: params.minGapPct, tranches: params.tranches }
  }
  if (params.mode === 'ma_bias') {
    return {
      kind: 'ma_bias',
      trendMa: params.trendMa || 60,
      coreRatio: params.coreRatio,
      gridK: params.gridK,
      minGapPct: params.minGapPct,
      tranches: 1,
      biasPct: params.biasPct ?? 5,
    }
  }
  if (params.mode === 'price_zone') {
    return {
      kind: 'price_zone',
      trendMa: 0,
      coreRatio: params.coreRatio,
      gridK: params.gridK,
      minGapPct: params.minGapPct,
      tranches: 1,
    }
  }
  if (params.mode === 'dividend' || params.mode === 'dividend_hold') {
    return {
      kind: 'dividend',
      trendMa: 0,
      coreRatio: 0,
      gridK: params.gridK,
      minGapPct: params.minGapPct,
      tranches: 1,
      holdDays: params.mode === 'dividend_hold' ? 0 : (params.holdDays ?? 20),
    }
  }
  if (params.mode === 'grid_t') {
    return {
      kind: 'grid_t',
      trendMa: params.trendMa,
      coreRatio: params.coreRatio,
      gridK: params.gridK,
      minGapPct: params.minGapPct,
      tranches: 1,
    }
  }
  return { kind: 'buyhold', trendMa: 0, coreRatio: 1, gridK: 0.8, minGapPct: 0.5, tranches: 1 }
}

function runWalkForward(
  market: PreparedMarket,
  params: BacktestParams,
  rangeStart: number,
  rangeEnd: number,
  fixedSpec?: StrategySpec,
): WalkForwardValidation | undefined {
  const testBars = 60
  const trainBars = 240
  const foldCount = 3
  const totalBars = rangeEnd - rangeStart
  if (totalBars < testBars + 60) return undefined

  const folds: WalkForwardFold[] = []
  const firstTestStart = rangeEnd - foldCount * testBars
  for (let i = 0; i < foldCount; i += 1) {
    const testStart = firstTestStart + i * testBars
    const testEnd = Math.min(testStart + testBars, rangeEnd)
    const trainStart = Math.max(rangeStart, testStart - trainBars)
    if (testStart < rangeStart + 60 || testEnd - testStart < 20) continue

    let spec = fixedSpec
    let selectedId = fixedSpec ? specToCandidate(fixedSpec).id : ''
    let selectedLabel = fixedSpec ? specToCandidate(fixedSpec).label : ''
    if (!spec) {
      // 训练窗只用指标做选参，不收集交易明细，也不生成净值元组
      let selected: CandidateResult | undefined
      for (const candidateSpec of candidateSpecs()) {
        if (candidateSpec.kind === 'dividend' && !hasExEventsInRange(market, trainStart, testStart)) continue
        const run = simulate(market, params, candidateSpec, trainStart, testStart, false)
        const cand: CandidateResult = { ...run.spec, full: run.metrics }
        if (!selected) {
          selected = cand
        } else {
          const kc = objectiveSortKey(cand.full, params.objective)
          const ks = objectiveSortKey(selected.full, params.objective)
          if (kc[0] > ks[0] || (kc[0] === ks[0] && kc[1] > ks[1])) selected = cand
        }
      }
      if (selected) {
        selectedId = selected.id
        selectedLabel = selected.label
        spec = candidateSpecs().find((item) => specToCandidate(item).id === selectedId)
      }
    }
    if (!spec) continue

    const strategyRun = simulate(market, params, spec, testStart, testEnd, false)
    const baselineSpec: StrategySpec = { kind: 'buyhold', trendMa: 0, coreRatio: 1, gridK: 0.8, minGapPct: 0.5, tranches: 1 }
    const baselineRun = simulate(market, params, baselineSpec, testStart, testEnd, false)
    const strategyReturnPct = strategyRun.metrics.totalReturnPct
    const baselineReturnPct = baselineRun.metrics.totalReturnPct
    folds.push({
      index: i + 1,
      trainStart: market.calendar[trainStart]!,
      trainEnd: market.calendar[testStart - 1]!,
      testStart: market.calendar[testStart]!,
      testEnd: market.calendar[testEnd - 1]!,
      selectedId,
      selectedLabel,
      strategyReturnPct,
      strategyMddPct: strategyRun.metrics.maxDrawdownPct,
      baselineReturnPct,
      baselineMddPct: baselineRun.metrics.maxDrawdownPct,
      excessReturnPct: round2(strategyReturnPct - baselineReturnPct),
      beatBaseline: strategyReturnPct > baselineReturnPct,
    })
  }

  if (!folds.length) return undefined
  const avg = (values: number[]) => round2(values.reduce((a, b) => a + b, 0) / values.length)
  const selectedIds = folds.map((f) => f.selectedId)
  const stable = new Set(selectedIds).size === 1
  return {
    trainBars,
    testBars,
    folds,
    avgStrategyReturnPct: avg(folds.map((f) => f.strategyReturnPct)),
    avgBaselineReturnPct: avg(folds.map((f) => f.baselineReturnPct)),
    avgExcessReturnPct: avg(folds.map((f) => f.excessReturnPct)),
    winRatePct: round2((folds.filter((f) => f.beatBaseline).length / folds.length) * 100),
    selectedIds,
    parameterStable: stable,
    note: `每段测试约 ${testBars} 个交易日，训练窗最多 ${trainBars} 日；滚动段数少，只用于发现明显过拟合，不能替代更长样本和前向模拟。`,
  }
}

function runOptimization(market: PreparedMarket, params: BacktestParams): BacktestResult {
  const { start, end } = resolveRange(market, params)
  const splitPos = splitPosition(start, end)
  const specsAll = candidateSpecs()
  const dividendUsable = hasExEventsInRange(market, start, end)
  const specs = dividendUsable ? specsAll : specsAll.filter((s) => s.kind !== 'dividend')
  const candidates: CandidateResult[] = []
  // 复用循环里买入持有基准的数值净值，不再为基准线重复模拟一次
  let buyholdCurve: number[] | null = null
  for (const spec of specs) {
    const full = simulate(market, params, spec, start, end, false)
    const ins = simulate(market, params, spec, start, splitPos, false)
    const oos = simulate(market, params, spec, splitPos, end, false)
    if (spec.kind === 'buyhold') buyholdCurve = full.equity
    candidates.push({ ...full.spec, full: full.metrics, inSample: ins.metrics, outSample: oos.metrics })
  }
  const sorted = sortCandidates(candidates, params.objective)
  const best = sorted[0]!
  const bestSpec = specs.find((s) => specToCandidate(s).id === best.id) as StrategySpec
  const bestRun = simulate(market, params, bestSpec, start, end, true)
  const baseline = candidates.find((c) => c.id === 'buyhold')
  let baselineEquity: [string, number][]
  if (best.id === 'buyhold') {
    baselineEquity = downsampleCurve(bestRun.equity, market.calendar, start)
  } else if (buyholdCurve) {
    baselineEquity = downsampleCurve(buyholdCurve, market.calendar, start)
  } else {
    const baseSpec: StrategySpec = { kind: 'buyhold', trendMa: 0, coreRatio: 1, gridK: 0.8, minGapPct: 0.5, tranches: 1 }
    baselineEquity = downsampleCurve(
      simulate(market, params, baseSpec, start, end, false).equity,
      market.calendar,
      start,
    )
  }
  return {
    config: {
      symbols: params.symbols,
      totalCapital: params.totalCapital,
      capPct: params.capPct,
      targetCagrPct: params.targetCagrPct,
    },
    dates: {
      start: market.calendar[start]!,
      end: market.calendar[end - 1]!,
      split: market.calendar[splitPos]!,
      commonStart: market.calendar[market.commonStart],
    },
    best,
    baseline,
    candidates,
    equity: downsampleCurve(bestRun.equity, market.calendar, start),
    baselineEquity,
    trades: bestRun.trades,
    allocation: latestAllocation(market, params, bestSpec, end),
    risk: buildRiskMetrics(market, bestRun, bestRun.equity),
    tradeSummary: summarizeTrades(bestRun.trades),
    walkForward: runWalkForward(market, params, start, end),
    klineBySymbol: buildKlineBySymbol(market, start, end),
    notes: [...PORTFOLIO_LAB_NOTES],
  }
}

function runSingle(market: PreparedMarket, params: BacktestParams, spec: StrategySpec, includeBaseline: boolean): BacktestResult {
  const { start, end } = resolveRange(market, params)
  const splitPos = splitPosition(start, end)
  const full = simulate(market, params, spec, start, end, true)
  const ins = simulate(market, params, spec, start, splitPos, false)
  const oos = simulate(market, params, spec, splitPos, end, false)
  const cand: CandidateResult = { ...full.spec, full: full.metrics, inSample: ins.metrics, outSample: oos.metrics }
  const result: BacktestResult = {
    config: {
      symbols: params.symbols,
      totalCapital: params.totalCapital,
      capPct: params.capPct,
      targetCagrPct: params.targetCagrPct,
    },
    dates: {
      start: market.calendar[start]!,
      end: market.calendar[end - 1]!,
      split: market.calendar[splitPos]!,
      commonStart: market.calendar[market.commonStart],
    },
    best: cand,
    candidates: [cand],
    equity: downsampleCurve(full.equity, market.calendar, start),
    trades: full.trades,
    allocation: latestAllocation(market, params, spec, end),
    risk: buildRiskMetrics(market, full, full.equity),
    tradeSummary: summarizeTrades(full.trades),
    walkForward: runWalkForward(market, params, start, end, spec),
    klineBySymbol: buildKlineBySymbol(market, start, end),
    notes: [...PORTFOLIO_LAB_NOTES],
  }
  if (includeBaseline && spec.kind !== 'buyhold') {
    const baseSpec: StrategySpec = { kind: 'buyhold', trendMa: 0, coreRatio: 1, gridK: 0.8, minGapPct: 0.5, tranches: 1 }
    const bf = simulate(market, params, baseSpec, start, end, false)
    const bi = simulate(market, params, baseSpec, start, splitPos, false)
    const bo = simulate(market, params, baseSpec, splitPos, end, false)
    result.baseline = { ...bf.spec, full: bf.metrics, inSample: bi.metrics, outSample: bo.metrics }
    result.baselineEquity = downsampleCurve(bf.equity, market.calendar, start)
  }
  return result
}

// ---------------------------------------------------------------------------
// 对页面暴露的执行入口
// ---------------------------------------------------------------------------

function metaFromPayload(payload: PortfolioLabPayload): Record<string, UniverseItem> {
  const meta: Record<string, UniverseItem> = {}
  for (const item of payload.universe || []) meta[item.symbol] = item
  return meta
}

async function prepareForParams(
  params: BacktestParams,
  payload: PortfolioLabPayload,
  baseUrl: string,
  onProgress?: (done: number, total: number) => void,
): Promise<{ market: PreparedMarket; params: BacktestParams }> {
  const norm = normalizeParams(params)
  if (!norm.symbols.length) throw new Error('请至少选择 1 只标的')
  if (!(norm.totalCapital > 0)) throw new Error('总资金需大于 0')
  if (norm.weightMode === 'custom') {
    const sumPct = norm.symbols.reduce((acc, s) => acc + Math.max(0, Number(norm.customWeightsPct?.[s] ?? 0) || 0), 0)
    if (sumPct <= 0) throw new Error('自定义各股仓位合计需大于 0%')
    if (sumPct > 100.01) throw new Error(`自定义各股仓位合计 ${round2(sumPct)}% 超过 100%，请调低后再运行`)
  }
  const barsMap = await loadHistories(norm.symbols, baseUrl, onProgress)
  const market = prepareMarket(barsMap, metaFromPayload(payload), norm.symbols, payload.dividends?.items)
  return { market, params: norm }
}

function quantileSorted(sorted: number[], q: number): number {
  if (!sorted.length) return 0
  const idx = Math.min(sorted.length - 1, Math.max(0, Math.floor(q * (sorted.length - 1))))
  return roundPrice(sorted[idx]!)
}

function collectSortedPrices(ser: StockSeries, fromPos: number, toPos: number): number[] {
  const arr: number[] = []
  const s = Math.max(fromPos, ser.readyPos)
  for (let i = s; i < toPos; i += 1) {
    if (ser.tradable[i] && ser.close[i]! > 0) {
      arr.push(ser.low[i]!, ser.close[i]!, ser.high[i]!)
    }
  }
  if (!arr.length) {
    // 若该窗口内标的尚未上市，回退取其最早可交易段用于构造不崩溃的默认区间（该段内不会成交）
    for (let i = ser.readyPos; i < Math.min(ser.close.length, ser.readyPos + 120); i += 1) {
      if (ser.tradable[i] && ser.close[i]! > 0) arr.push(ser.close[i]!)
    }
  }
  arr.sort((a, b) => a - b)
  return arr
}

function buildQuantileZones(
  market: PreparedMarket,
  fromPos: number,
  toPos: number,
  qBuy: number,
  qSell: number,
  sortedCache?: Record<string, number[]>,
): Record<string, PriceZoneConfig> {
  const zones: Record<string, PriceZoneConfig> = {}
  for (const sym of market.symbols) {
    const sorted = sortedCache?.[sym] || collectSortedPrices(market.series[sym]!, fromPos, toPos)
    const buyPrice = quantileSorted(sorted, qBuy)
    const rawSell = quantileSorted(sorted, qSell)
    const sellPrice = roundPrice(Math.max(rawSell, buyPrice * 1.03))
    zones[sym] = { buyPrice, sellPrice }
  }
  return zones
}

const ZONE_BUY_QUANTILES = [0.15, 0.25, 0.35, 0.45]
const ZONE_SELL_QUANTILES = [0.60, 0.72, 0.82, 0.92]
const ZONE_CORE_RATIOS = [0, 0.5, 0.7]

function runPriceZoneOptimization(market: PreparedMarket, params: BacktestParams): BacktestResult {
  const { start, end } = resolveRange(market, params)
  const splitPos = splitPosition(start, end)

  const fullSorted: Record<string, number[]> = {}
  const trainSorted: Record<string, number[]> = {}
  for (const sym of market.symbols) {
    fullSorted[sym] = collectSortedPrices(market.series[sym]!, start, end)
    trainSorted[sym] = collectSortedPrices(market.series[sym]!, start, splitPos)
  }

  const baseSpec: StrategySpec = { kind: 'buyhold', trendMa: 0, coreRatio: 1, gridK: 0.8, minGapPct: 0.5, tranches: 1 }
  const bf = simulate(market, params, baseSpec, start, end, false)
  const bi = simulate(market, params, baseSpec, start, splitPos, false)
  const bo = simulate(market, params, baseSpec, splitPos, end, false)
  const baselineCand: CandidateResult = { ...bf.spec, full: bf.metrics, inSample: bi.metrics, outSample: bo.metrics }

  const candidates: CandidateResult[] = [baselineCand]
  const isSingleStock = market.symbols.length === 1
  const onlySym = market.symbols[0] || ''

  for (const core of ZONE_CORE_RATIOS) {
    const corePct = Math.round(core * 100)
    const spec: StrategySpec = { kind: 'price_zone', trendMa: 0, coreRatio: core, gridK: 0.8, minGapPct: 0.5, tranches: 1 }
    for (const qb of ZONE_BUY_QUANTILES) {
      for (const qs of ZONE_SELL_QUANTILES) {
        const zonesFull = buildQuantileZones(market, start, end, qb, qs, fullSorted)
        const zonesTrain = buildQuantileZones(market, start, splitPos, qb, qs, trainSorted)
        const fullRun = simulate(market, { ...params, priceZones: zonesFull }, spec, start, end, false)
        const insRun = simulate(market, { ...params, priceZones: zonesTrain }, spec, start, splitPos, false)
        const oosRun = simulate(market, { ...params, priceZones: zonesTrain }, spec, splitPos, end, false)
        const qbTag = Math.round(qb * 100)
        const qsTag = Math.round(qs * 100)
        const z0 = zonesFull[onlySym]
        const label = isSingleStock && z0
          ? `买 ≤ ${z0.buyPrice.toFixed(2)} / 卖 ≥ ${z0.sellPrice.toFixed(2)} · 核心 ${corePct}%（P${qbTag}~P${qsTag}）`
          : `区间箱体 P${qbTag} 买 / P${qsTag} 卖 · 核心 ${corePct}%`
        candidates.push({
          ...fullRun.spec,
          id: `zone-c${corePct}-b${qbTag}-s${qsTag}`,
          label,
          priceZones: zonesFull,
          full: fullRun.metrics,
          inSample: insRun.metrics,
          outSample: oosRun.metrics,
        })
      }
    }
  }

  // 多股组合时：额外为每只股票独立寻优其自身最佳买卖上下限，再合成为「各股独立最优上下限」候选
  if (market.symbols.length > 1) {
    const weight = targetWeight(market.symbols.length, params.capPct)
    const singleCap = Math.max(10000, params.totalCapital * weight)
    for (const core of ZONE_CORE_RATIOS) {
      const corePct = Math.round(core * 100)
      const spec: StrategySpec = { kind: 'price_zone', trendMa: 0, coreRatio: core, gridK: 0.8, minGapPct: 0.5, tranches: 1 }
      const indepFull: Record<string, PriceZoneConfig> = {}
      const indepTrain: Record<string, PriceZoneConfig> = {}
      for (const sym of market.symbols) {
        const subMarket: PreparedMarket = {
          ...market,
          symbols: [sym],
        }
        const subBase: BacktestParams = { ...params, symbols: [sym], totalCapital: singleCap, capPct: 100 }
        let bestFullKey: [number, number] | null = null
        let bestTrainKey: [number, number] | null = null
        for (const qb of ZONE_BUY_QUANTILES) {
          for (const qs of ZONE_SELL_QUANTILES) {
            const zf = {
              buyPrice: quantileSorted(fullSorted[sym]!, qb),
              sellPrice: roundPrice(Math.max(quantileSorted(fullSorted[sym]!, qs), quantileSorted(fullSorted[sym]!, qb) * 1.03)),
            }
            const rf = simulate(subMarket, { ...subBase, priceZones: { [sym]: zf } }, spec, start, end, false)
            const kf = objectiveSortKey(rf.metrics, params.objective)
            if (!bestFullKey || kf[0] > bestFullKey[0] || (kf[0] === bestFullKey[0] && kf[1] > bestFullKey[1])) {
              bestFullKey = kf
              indepFull[sym] = zf
            }
            const zt = {
              buyPrice: quantileSorted(trainSorted[sym]!, qb),
              sellPrice: roundPrice(Math.max(quantileSorted(trainSorted[sym]!, qs), quantileSorted(trainSorted[sym]!, qb) * 1.03)),
            }
            const rt = simulate(subMarket, { ...subBase, priceZones: { [sym]: zt } }, spec, start, splitPos, false)
            const kt = objectiveSortKey(rt.metrics, params.objective)
            if (!bestTrainKey || kt[0] > bestTrainKey[0] || (kt[0] === bestTrainKey[0] && kt[1] > bestTrainKey[1])) {
              bestTrainKey = kt
              indepTrain[sym] = zt
            }
          }
        }
      }
      const fullRun = simulate(market, { ...params, priceZones: indepFull }, spec, start, end, false)
      const insRun = simulate(market, { ...params, priceZones: indepTrain }, spec, start, splitPos, false)
      const oosRun = simulate(market, { ...params, priceZones: indepTrain }, spec, splitPos, end, false)
      candidates.push({
        ...fullRun.spec,
        id: `zone-indep-c${corePct}`,
        label: `各股独立最优买卖上下限 · 核心 ${corePct}%`,
        priceZones: indepFull,
        full: fullRun.metrics,
        inSample: insRun.metrics,
        outSample: oosRun.metrics,
      })
    }
  }

  // 只在区间策略候选内部选最优（保留 buyhold 作为 baseline 对照）
  const zoneOnly = candidates.filter((c) => c.kind === 'price_zone')
  const sortedZones = sortCandidates(zoneOnly, params.objective)
  const sortedAll = sortCandidates(candidates, params.objective)
  const best = sortedZones[0] || baselineCand
  const bestParams: BacktestParams = { ...params, priceZones: best.priceZones || params.priceZones }
  const bestSpec: StrategySpec = {
    kind: best.kind,
    trendMa: best.trendMa,
    coreRatio: best.coreRatio,
    gridK: best.gridK,
    minGapPct: best.minGapPct,
    tranches: best.tranches,
    biasPct: best.biasPct,
    holdDays: best.holdDays,
  }
  const bestRun = simulate(market, bestParams, bestSpec, start, end, true)

  return {
    config: {
      symbols: params.symbols,
      totalCapital: params.totalCapital,
      capPct: params.capPct,
      targetCagrPct: params.targetCagrPct,
    },
    dates: {
      start: market.calendar[start]!,
      end: market.calendar[end - 1]!,
      split: market.calendar[splitPos]!,
      commonStart: market.calendar[market.commonStart],
    },
    best,
    baseline: baselineCand,
    candidates: sortedAll,
    equity: downsampleCurve(bestRun.equity, market.calendar, start),
    baselineEquity: downsampleCurve(bf.equity, market.calendar, start),
    trades: bestRun.trades,
    allocation: latestAllocation(market, bestParams, bestSpec, end),
    risk: buildRiskMetrics(market, bestRun, bestRun.equity),
    tradeSummary: summarizeTrades(bestRun.trades),
    klineBySymbol: buildKlineBySymbol(market, start, end),
    optimalPriceZones: best.priceZones,
    notes: [
      ...PORTFOLIO_LAB_NOTES,
      '⚠️ 价格区间上下限寻优提示：全区间最优买/卖价使用了该区间历史价格分位（属事后箱体复盘）；请重点对照「样本外」一列（仅用前 65% 历史选出价位，在后 35% 实测）检验稳健性。',
    ],
  }
}

function projectBoundedWeightsPct(
  symbols: string[],
  rawScores: Record<string, number>,
  targetTotalPct: number,
  capPct: number,
): Record<string, number> {
  const n = symbols.length
  const cap = Math.max(1, Math.min(100, Math.round(capPct)))
  const maxPossible = Math.min(100, n * cap)
  const target = Math.max(1, Math.min(maxPossible, Math.round(targetTotalPct)))
  const scores: Record<string, number> = {}
  let posSum = 0
  for (const s of symbols) {
    const v = Math.max(0, Number(rawScores[s] ?? 0) || 0)
    scores[s] = v
    posSum += v
  }
  if (posSum <= 1e-12) {
    for (const s of symbols) scores[s] = 1
  }
  // 水位填充投影到 0 <= w_i <= cap 且 sum == target
  const out: Record<string, number> = {}
  const free = new Set(symbols)
  let rem = target
  for (let iter = 0; iter < n + 2 && free.size > 0 && rem > 0; iter += 1) {
    let freeScore = 0
    for (const s of free) freeScore += scores[s]!
    if (freeScore <= 1e-12) {
      const eq = rem / free.size
      let cappedAny = false
      for (const s of Array.from(free)) {
        if (eq >= cap) {
          out[s] = cap
          rem -= cap
          free.delete(s)
          cappedAny = true
        }
      }
      if (!cappedAny) {
        for (const s of free) out[s] = eq
        rem = 0
        break
      }
      continue
    }
    let cappedAny = false
    for (const s of Array.from(free)) {
      const share = (rem * scores[s]!) / freeScore
      if (share >= cap) {
        out[s] = cap
        rem -= cap
        free.delete(s)
        cappedAny = true
      }
    }
    if (!cappedAny) {
      for (const s of free) out[s] = (rem * scores[s]!) / freeScore
      rem = 0
      break
    }
  }
  // 整数化为 1% 刻度并修正尾差
  const rounded: Record<string, number> = {}
  let rSum = 0
  for (const s of symbols) {
    const v = Math.max(0, Math.min(cap, Math.round(out[s] ?? 0)))
    rounded[s] = v
    rSum += v
  }
  let diff = target - rSum
  const byScore = [...symbols].sort((a, b) => (scores[b] ?? 0) - (scores[a] ?? 0))
  while (diff > 0) {
    let moved = false
    for (const s of byScore) {
      if (rounded[s]! < cap && diff > 0) {
        rounded[s]! += 1
        diff -= 1
        moved = true
      }
    }
    if (!moved) break
  }
  while (diff < 0) {
    let moved = false
    for (const s of [...byScore].reverse()) {
      if (rounded[s]! > 0 && diff < 0) {
        rounded[s]! -= 1
        diff += 1
        moved = true
      }
    }
    if (!moved) break
  }
  return rounded
}

function weightsSignature(symbols: string[], w: Record<string, number>): string {
  return symbols.map((s) => `${s}:${Math.round(w[s] ?? 0)}`).join('|')
}

function formatWeightsBrief(market: PreparedMarket, symbols: string[], w: Record<string, number>): string {
  return symbols
    .filter((s) => (w[s] ?? 0) > 0)
    .map((s) => `${market.names[s] || s}${Math.round(w[s] ?? 0)}%`)
    .join(' / ')
}

function optimizeWeightsOnWindow(
  market: PreparedMarket,
  params: BacktestParams,
  spec: StrategySpec,
  fromPos: number,
  toPos: number,
): { bestWeightsPct: Record<string, number>; schemes: { name: string; weightsPct: Record<string, number>; metrics: Metrics }[] } {
  const symbols = market.symbols
  const n = symbols.length
  const cap = Math.max(1, Math.min(100, Math.round(params.capPct || 100)))
  const maxTotal = Math.min(100, n * cap)
  const minTotal = Math.min(maxTotal, Math.max(20, Math.round(maxTotal * 0.5)))

  const candidatesList: { name: string; weightsPct: Record<string, number> }[] = []
  const seen = new Set<string>()
  const pushScheme = (name: string, w: Record<string, number>) => {
    const sig = weightsSignature(symbols, w)
    if (seen.has(sig)) return
    seen.add(sig)
    candidatesList.push({ name, weightsPct: w })
  }

  if (n === 1) {
    const only = symbols[0]!
    for (const pct of [20, 35, 50, 65, 80, 100]) {
      const clipped = Math.min(cap, Math.max(minTotal, pct))
      pushScheme(`单股仓位 ${clipped}%（现金 ${100 - clipped}%）`, { [only]: clipped })
    }
  } else {
    const soloMetrics: Record<string, Metrics> = {}
    for (const s of symbols) {
      const subMarket: PreparedMarket = { ...market, symbols: [s] }
      const subParams: BacktestParams = {
        ...params,
        symbols: [s],
        totalCapital: Math.max(50000, params.totalCapital / n),
        capPct: 100,
        weightMode: 'equal',
      }
      soloMetrics[s] = simulate(subMarket, subParams, spec, fromPos, toPos, false).metrics
    }

    const eqScores: Record<string, number> = {}
    const invVol: Record<string, number> = {}
    const invDd: Record<string, number> = {}
    const sharpe1: Record<string, number> = {}
    const sharpe2: Record<string, number> = {}
    const calmar1: Record<string, number> = {}
    const cagrPos: Record<string, number> = {}
    for (const s of symbols) {
      const m = soloMetrics[s]!
      eqScores[s] = 1
      invVol[s] = 1 / Math.max(m.annVolPct, 5)
      invDd[s] = 1 / Math.max(Math.abs(m.maxDrawdownPct), 4)
      sharpe1[s] = Math.max(0.05, m.sharpe) ** 1.5
      sharpe2[s] = Math.max(0, m.sharpe) ** 2.2
      calmar1[s] = Math.max(0.05, m.calmar) ** 1.5
      cagrPos[s] = Math.max(0, m.cagrPct) ** 1.5
    }

    for (const tot of [maxTotal, Math.max(minTotal, Math.round(maxTotal * 0.8)), minTotal]) {
      pushScheme(`等权配置（总仓 ${tot}%）`, projectBoundedWeightsPct(symbols, eqScores, tot, cap))
      pushScheme(`逆波动风险平价（总仓 ${tot}%）`, projectBoundedWeightsPct(symbols, invVol, tot, cap))
      pushScheme(`低回撤防守加权（总仓 ${tot}%）`, projectBoundedWeightsPct(symbols, invDd, tot, cap))
      pushScheme(`夏普优选倾斜（总仓 ${tot}%）`, projectBoundedWeightsPct(symbols, sharpe1, tot, cap))
      pushScheme(`高夏普集中倾斜（总仓 ${tot}%）`, projectBoundedWeightsPct(symbols, sharpe2, tot, cap))
      pushScheme(`卡玛收益回撤倾斜（总仓 ${tot}%）`, projectBoundedWeightsPct(symbols, calmar1, tot, cap))
      pushScheme(`高年化动量倾斜（总仓 ${tot}%）`, projectBoundedWeightsPct(symbols, cagrPos, tot, cap))
    }

    const ranked = [...symbols].sort((a, b) => {
      const ka = objectiveSortKey(soloMetrics[a]!, params.objective)
      const kb = objectiveSortKey(soloMetrics[b]!, params.objective)
      return kb[0] !== ka[0] ? kb[0] - ka[0] : kb[1] - ka[1]
    })
    for (const topK of [1, 2, 3]) {
      if (topK >= n) continue
      const scores: Record<string, number> = {}
      for (let i = 0; i < n; i += 1) scores[ranked[i]!] = i < topK ? (topK - i + 1) : 0
      pushScheme(`优选前 ${topK} 只集中配置`, projectBoundedWeightsPct(symbols, scores, maxTotal, cap))
    }
  }

  const evalWeights = (w: Record<string, number>): Metrics =>
    simulate(
      market,
      { ...params, weightMode: 'custom', customWeightsPct: w },
      spec,
      fromPos,
      toPos,
      false,
    ).metrics

  const schemes: { name: string; weightsPct: Record<string, number>; metrics: Metrics }[] = []
  let bestW = candidatesList[0]!.weightsPct
  let bestM = evalWeights(bestW)
  let bestK = objectiveSortKey(bestM, params.objective)
  for (const item of candidatesList) {
    const m = evalWeights(item.weightsPct)
    schemes.push({ name: item.name, weightsPct: item.weightsPct, metrics: m })
    const k = objectiveSortKey(m, params.objective)
    if (k[0] > bestK[0] || (k[0] === bestK[0] && k[1] > bestK[1])) {
      bestK = k
      bestM = m
      bestW = item.weightsPct
    }
  }

  // 5% 步长坐标精调（保持单只 <= cap、总仓位于 [minTotal, maxTotal]）
  let cur = { ...bestW }
  const step = 5
  for (let pass = 0; pass < 2; pass += 1) {
    let improved = false
    for (let i = 0; i < n; i += 1) {
      const si = symbols[i]!
      const curTotal = symbols.reduce((acc, s) => acc + (cur[s] ?? 0), 0)
      // 增减现金
      if (cur[si]! + step <= cap && curTotal + step <= maxTotal) {
        const trial = { ...cur, [si]: cur[si]! + step }
        const sig = weightsSignature(symbols, trial)
        if (!seen.has(sig)) {
          seen.add(sig)
          const m = evalWeights(trial)
          const k = objectiveSortKey(m, params.objective)
          if (k[0] > bestK[0] || (k[0] === bestK[0] && k[1] > bestK[1])) {
            bestK = k
            bestM = m
            cur = trial
            improved = true
          }
        }
      }
      if (cur[si]! - step >= 0 && curTotal - step >= minTotal) {
        const trial = { ...cur, [si]: cur[si]! - step }
        const sig = weightsSignature(symbols, trial)
        if (!seen.has(sig)) {
          seen.add(sig)
          const m = evalWeights(trial)
          const k = objectiveSortKey(m, params.objective)
          if (k[0] > bestK[0] || (k[0] === bestK[0] && k[1] > bestK[1])) {
            bestK = k
            bestM = m
            cur = trial
            improved = true
          }
        }
      }
      // 两股之间腾挪 5%
      for (let j = 0; j < n; j += 1) {
        if (i === j) continue
        const sj = symbols[j]!
        if (cur[si]! + step <= cap && cur[sj]! - step >= 0) {
          const trial = { ...cur, [si]: cur[si]! + step, [sj]: cur[sj]! - step }
          const sig = weightsSignature(symbols, trial)
          if (!seen.has(sig)) {
            seen.add(sig)
            const m = evalWeights(trial)
            const k = objectiveSortKey(m, params.objective)
            if (k[0] > bestK[0] || (k[0] === bestK[0] && k[1] > bestK[1])) {
              bestK = k
              bestM = m
              cur = trial
              improved = true
            }
          }
        }
      }
    }
    if (!improved) break
  }

  if (weightsSignature(symbols, cur) !== weightsSignature(symbols, bestW)) {
    schemes.unshift({ name: '坐标精调最优仓位', weightsPct: cur, metrics: bestM })
    bestW = cur
  }
  return { bestWeightsPct: bestW, schemes }
}

function applyAutoWeightOptimization(
  market: PreparedMarket,
  params: BacktestParams,
  baseResult: BacktestResult,
): BacktestResult {
  const { start, end } = resolveRange(market, params)
  const splitPos = splitPosition(start, end)
  const symbols = market.symbols

  // 挑出最具代表性的前 4 个候选策略联合调优各股仓位（单策略模式下只有 1 个）
  const pool: CandidateResult[] = []
  const pushUnique = (c?: CandidateResult) => {
    if (c && !pool.some((x) => x.id === c.id)) pool.push(c)
  }
  pushUnique(baseResult.best)
  for (const c of sortCandidates(baseResult.candidates, params.objective)) {
    if (pool.length >= 4) break
    pushUnique(c)
  }

  const enrichedCandidates: CandidateResult[] = []
  for (const cand of pool) {
    const spec: StrategySpec = {
      kind: cand.kind,
      trendMa: cand.trendMa,
      coreRatio: cand.coreRatio,
      gridK: cand.gridK,
      minGapPct: cand.minGapPct,
      tranches: cand.tranches,
      biasPct: cand.biasPct,
      holdDays: cand.holdDays,
    }
    const candParams: BacktestParams = cand.priceZones ? { ...params, priceZones: cand.priceZones } : params
    const fullOpt = optimizeWeightsOnWindow(market, candParams, spec, start, end)
    const trainOpt = optimizeWeightsOnWindow(market, candParams, spec, start, splitPos)

    const fullRun = simulate(
      market,
      { ...candParams, weightMode: 'custom', customWeightsPct: fullOpt.bestWeightsPct },
      spec,
      start,
      end,
      false,
    )
    const insRun = simulate(
      market,
      { ...candParams, weightMode: 'custom', customWeightsPct: trainOpt.bestWeightsPct },
      spec,
      start,
      splitPos,
      false,
    )
    const oosRun = simulate(
      market,
      { ...candParams, weightMode: 'custom', customWeightsPct: trainOpt.bestWeightsPct },
      spec,
      splitPos,
      end,
      false,
    )

    const brief = formatWeightsBrief(market, symbols, fullOpt.bestWeightsPct)
    enrichedCandidates.push({
      ...cand,
      id: `${cand.id}-aw`,
      label: `${cand.label} · 配仓[${brief}]`,
      weightsPct: fullOpt.bestWeightsPct,
      full: fullRun.metrics,
      inSample: insRun.metrics,
      outSample: oosRun.metrics,
    })

    // 若用户只测单一策略，把不同经典配仓方案一并放进候选列表供直观横向对比
    if (pool.length === 1) {
      for (let idx = 0; idx < Math.min(8, fullOpt.schemes.length); idx += 1) {
        const sc = fullOpt.schemes[idx]!
        if (weightsSignature(symbols, sc.weightsPct) === weightsSignature(symbols, fullOpt.bestWeightsPct)) continue
        const insSc = simulate(market, { ...candParams, weightMode: 'custom', customWeightsPct: sc.weightsPct }, spec, start, splitPos, false)
        const oosSc = simulate(market, { ...candParams, weightMode: 'custom', customWeightsPct: sc.weightsPct }, spec, splitPos, end, false)
        enrichedCandidates.push({
          ...cand,
          id: `${cand.id}-w${idx}`,
          label: `${sc.name} · [${formatWeightsBrief(market, symbols, sc.weightsPct)}]`,
          weightsPct: sc.weightsPct,
          full: sc.metrics,
          inSample: insSc.metrics,
          outSample: oosSc.metrics,
        })
      }
    }
  }

  const mergedAll = sortCandidates(
    [...enrichedCandidates, ...baseResult.candidates],
    params.objective,
  )
  const winner = sortCandidates(enrichedCandidates, params.objective)[0] || baseResult.best
  const winWeights = winner.weightsPct || resolveSymbolWeightsPct(params)
  const winParams: BacktestParams = {
    ...params,
    ...(winner.priceZones ? { priceZones: winner.priceZones } : {}),
    weightMode: 'custom',
    customWeightsPct: winWeights,
  }
  const winSpec: StrategySpec = {
    kind: winner.kind,
    trendMa: winner.trendMa,
    coreRatio: winner.coreRatio,
    gridK: winner.gridK,
    minGapPct: winner.minGapPct,
    tranches: winner.tranches,
    biasPct: winner.biasPct,
    holdDays: winner.holdDays,
  }
  const winRun = simulate(market, winParams, winSpec, start, end, true)
  return {
    ...baseResult,
    best: winner,
    candidates: mergedAll,
    equity: downsampleCurve(winRun.equity, market.calendar, start),
    trades: winRun.trades,
    allocation: latestAllocation(market, winParams, winSpec, end),
    risk: buildRiskMetrics(market, winRun, winRun.equity),
    tradeSummary: summarizeTrades(winRun.trades),
    optimalPriceZones: winner.priceZones || baseResult.optimalPriceZones,
    appliedWeightsPct: winWeights,
    notes: [
      ...(baseResult.notes || PORTFOLIO_LAB_NOTES),
      '⚖️ 自动仓位寻优说明：已在单只上限约束内搜索各股最优配比；「样本外」列严格仅用前 65% 历史拟合仓位并在后 35% 检验，防止事后重仓牛股的后视镜偏差。',
    ],
  }
}

export async function executeBacktest(
  paramsInput: BacktestParams,
  payload: PortfolioLabPayload,
  baseUrl: string,
  onProgress?: (done: number, total: number) => void,
): Promise<BacktestResult> {
  const { market, params } = await prepareForParams(paramsInput, payload, baseUrl, onProgress)
  let res: BacktestResult
  if (params.mode === 'auto') res = runOptimization(market, params)
  else if (params.mode === 'price_zone_auto') res = runPriceZoneOptimization(market, params)
  else {
    if (params.mode === 'dividend' || params.mode === 'dividend_hold') {
      const { start, end } = resolveRange(market, params)
      if (!hasExEventsInRange(market, start, end)) {
        throw new Error('所选标的在回测区间内没有除权除息记录（或缺少分红日历数据），无法运行除权日策略')
      }
    }
    res = runSingle(market, params, resolveSpecFromParams(params), params.mode !== 'buyhold')
  }

  if (params.weightMode === 'auto') {
    return applyAutoWeightOptimization(market, params, res)
  }
  res.appliedWeightsPct = resolveSymbolWeightsPct(params)
  return res
}

export async function executeCandidate(
  paramsInput: BacktestParams,
  candidate: CandidateResult,
  payload: PortfolioLabPayload,
  baseUrl: string,
): Promise<BacktestResult> {
  const { market, params } = await prepareForParams(paramsInput, payload, baseUrl)
  let mergedParams: BacktestParams = candidate.priceZones
    ? { ...params, priceZones: candidate.priceZones }
    : params
  if (candidate.weightsPct) {
    mergedParams = {
      ...mergedParams,
      weightMode: 'custom',
      customWeightsPct: candidate.weightsPct,
    }
  }
  const spec: StrategySpec = {
    kind: candidate.kind,
    trendMa: candidate.trendMa,
    coreRatio: candidate.coreRatio,
    gridK: candidate.gridK,
    minGapPct: candidate.minGapPct,
    tranches: candidate.tranches,
    biasPct: candidate.biasPct,
    holdDays: candidate.holdDays,
  }
  const result = runSingle(market, mergedParams, spec, candidate.kind !== 'buyhold')
  result.best.label = candidate.label
  result.best.id = candidate.id
  if (candidate.priceZones) {
    result.best.priceZones = candidate.priceZones
    result.optimalPriceZones = candidate.priceZones
  }
  if (candidate.weightsPct) {
    result.best.weightsPct = candidate.weightsPct
    result.appliedWeightsPct = candidate.weightsPct
  } else {
    result.appliedWeightsPct = resolveSymbolWeightsPct(mergedParams)
  }
  // 保留完整候选列表供页面排行表继续使用（由页面自行合并，这里只返回单策略明细）
  return result
}