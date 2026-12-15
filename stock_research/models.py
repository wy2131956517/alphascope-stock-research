"""股票调研系统标准化数据模型。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ResolvedTicker:
    """标准化后的跨市场标的代码。"""
    query: str                    # 用户原始输入（如 "茅台" / "600519" / "00700" / "AAPL"）
    symbol: str                   # 展示主代码（如 600519 / 00700 / AAPL）
    name: str                     # 中文或英文名称
    market: str                   # "A" | "HK" | "US"
    exchange: str                 # "SH" | "SZ" | "BJ" | "HK" | "US"
    currency: str                 # "CNY" | "HKD" | "USD"
    eastmoney_secid: str          # 如 "1.600519", "116.00700", "105.AAPL"
    tencent_code: str             # 如 "sh600519", "hk00700", "usAAPL"
    yahoo_symbol: str             # 如 "600519.SS", "0700.HK", "AAPL"
    baostock_code: str = ""       # 如 "sh.600519"（仅A股）
    industry: str = ""
    sector: str = ""


@dataclass
class QuoteData:
    """实时/最新交易行情快照。"""
    price: float
    prev_close: Optional[float] = None
    open_price: Optional[float] = None
    high: Optional[float] = None
    low: Optional[float] = None
    change: Optional[float] = None
    change_pct: Optional[float] = None
    volume: Optional[float] = None
    amount: Optional[float] = None
    turnover_rate: Optional[float] = None      # 换手率 (%)
    market_cap: Optional[float] = None         # 总市值（原币种）
    float_market_cap: Optional[float] = None   # 流通市值（原币种）
    total_shares: Optional[float] = None
    a_shares: Optional[float] = None           # A股总股本（用于计算A+H加权真实市值2）
    h_shares: Optional[float] = None           # H股总股本（用于计算A+H加权真实市值2）
    pe_ttm: Optional[float] = None
    forward_pe: Optional[float] = None
    pb: Optional[float] = None
    ps_ttm: Optional[float] = None
    peg: Optional[float] = None
    ev_to_ebitda: Optional[float] = None
    dividend_yield_pct: Optional[float] = None # 股息率 (%)
    eps: Optional[float] = None
    bps: Optional[float] = None
    week52_high: Optional[float] = None
    week52_low: Optional[float] = None
    beta: Optional[float] = None
    roe_pct: Optional[float] = None            # ROE (%)
    roa_pct: Optional[float] = None            # ROA (%)
    gross_margin_pct: Optional[float] = None   # 毛利率 (%)
    net_margin_pct: Optional[float] = None     # 净利率 (%)
    debt_to_asset_pct: Optional[float] = None  # 资产负债率 (%)
    debt_to_equity_pct: Optional[float] = None # 产权比率/负债权益比 (%)
    current_ratio: Optional[float] = None      # 流动比率
    quick_ratio: Optional[float] = None        # 速动比率
    revenue_yoy_pct: Optional[float] = None    # 营收同比 (%)
    profit_yoy_pct: Optional[float] = None     # 归母净利润同比 (%)
    operating_cashflow: Optional[float] = None
    free_cashflow: Optional[float] = None
    total_revenue: Optional[float] = None
    net_income: Optional[float] = None
    target_mean_price: Optional[float] = None
    target_high_price: Optional[float] = None
    target_low_price: Optional[float] = None
    analyst_count: Optional[int] = None
    analyst_recommendation: str = ""
    company_summary: str = ""
    industry: str = ""
    sector: str = ""
    quote_time: str = ""
    source: str = ""


@dataclass
class FinancialPeriod:
    """单期财报核心数据（统一口径）。"""
    period: str                                # 如 "2026三季报" / "2025年报" / "2025-12-31"
    report_date: str                           # YYYY-MM-DD
    notice_date: str = ""                      # 公告日 YYYY-MM-DD（点时间回测的前视闸门，缺失时回退 report_date）
    report_type: str = "annual"                # "annual" | "quarterly" | "interim"
    revenue: Optional[float] = None
    net_profit: Optional[float] = None
    revenue_yoy_pct: Optional[float] = None
    net_profit_yoy_pct: Optional[float] = None
    eps: Optional[float] = None
    bps: Optional[float] = None
    roe_pct: Optional[float] = None
    roa_pct: Optional[float] = None
    roic_pct: Optional[float] = None
    gross_margin_pct: Optional[float] = None
    net_margin_pct: Optional[float] = None
    debt_to_asset_pct: Optional[float] = None
    current_ratio: Optional[float] = None
    quick_ratio: Optional[float] = None
    operating_cashflow: Optional[float] = None
    free_cashflow: Optional[float] = None
    ocf_to_net_profit: Optional[float] = None
    total_assets: Optional[float] = None
    total_equity: Optional[float] = None


@dataclass
class CapitalFlowItem:
    """主力资金流向（A股日度）。"""
    date: str
    main_net: float            # 主力净流入（元）
    main_pct: float            # 主力净占比 (%)
    super_large_net: float = 0.0
    large_net: float = 0.0
    medium_net: float = 0.0
    small_net: float = 0.0


@dataclass
class NewsItem:
    """新闻、公告或舆情条目。"""
    title: str
    date: str
    source: str
    category: str = "news"     # "news" | "announcement" | "research"
    url: str = ""
    sentiment: str = "neutral" # "positive" | "negative" | "neutral"


@dataclass
class BrokerReport:
    """机构/券商研报摘要。"""
    title: str
    org_name: str
    publish_date: str
    rating: str = ""
    predict_eps_this_year: Optional[float] = None
    predict_eps_next_year: Optional[float] = None
    predict_pe_this_year: Optional[float] = None
    predict_pe_next_year: Optional[float] = None


@dataclass
class ValuationHistory:
    """多年历史估值分位点（来自 Baostock 或估算）。"""
    years: int = 0
    sample_days: int = 0
    pe_current: Optional[float] = None
    pe_percentile: Optional[float] = None      # 0~100
    pe_min: Optional[float] = None
    pe_median: Optional[float] = None
    pe_max: Optional[float] = None
    pb_current: Optional[float] = None
    pb_percentile: Optional[float] = None      # 0~100
    pb_min: Optional[float] = None
    pb_median: Optional[float] = None
    pb_max: Optional[float] = None
    dates: List[str] = field(default_factory=list)
    pe_series: List[Optional[float]] = field(default_factory=list)
    pb_series: List[Optional[float]] = field(default_factory=list)


@dataclass
class ResearchBundle:
    """聚合后的完整原始调研数据包。"""
    ticker: ResolvedTicker
    fetched_at: str
    quote: QuoteData
    kline_records: List[Dict[str, Any]] = field(default_factory=list)
    financials: List[FinancialPeriod] = field(default_factory=list)
    capital_flows: List[CapitalFlowItem] = field(default_factory=list)
    valuation_history: Optional[ValuationHistory] = None
    news: List[NewsItem] = field(default_factory=list)
    announcements: List[NewsItem] = field(default_factory=list)
    broker_reports: List[BrokerReport] = field(default_factory=list)
    benchmark_name: str = ""
    benchmark_records: List[Dict[str, Any]] = field(default_factory=list)
    sentiment_extras: Dict[str, Any] = field(default_factory=dict)  # 市场温度/两融/质押/解禁/增减持/人气
    sources_used: Dict[str, str] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)


@dataclass
class TechnicalAnalysisResult:
    score: float
    trend_status: str                          # "多头排列" | "空头排列" | "震荡整理" | "弱势反弹"
    signal: str                                # "看多" | "中性" | "看空"
    ma5: Optional[float] = None
    ma10: Optional[float] = None
    ma20: Optional[float] = None
    ma60: Optional[float] = None
    ma120: Optional[float] = None
    ma250: Optional[float] = None
    bias5_pct: Optional[float] = None
    bias10_pct: Optional[float] = None
    bias20_pct: Optional[float] = None
    macd_dif: Optional[float] = None
    macd_dea: Optional[float] = None
    macd_hist: Optional[float] = None
    macd_signal: str = ""
    macd_hist_trend: str = ""                  # "红柱放大" | "红柱缩短" | "绿柱缩短" | "绿柱放大"
    macd_cross_days: Optional[int] = None      # >0 金叉第N日, <0 死叉第N日
    candle_desc: str = ""                      # 最新单根K线实体/影线结构解读
    rsi14: Optional[float] = None
    rsi_status: str = ""
    kdj_k: Optional[float] = None
    kdj_d: Optional[float] = None
    kdj_j: Optional[float] = None
    kdj_signal: str = ""                       # KDJ 金叉/死叉/超买/超卖状态
    cci14: Optional[float] = None              # CCI(14) 顺势指标
    wr14: Optional[float] = None               # WR(14) 威廉超买超卖指标 (0-100)
    boll_upper: Optional[float] = None
    boll_mid: Optional[float] = None
    boll_lower: Optional[float] = None
    boll_pos_pct: Optional[float] = None       # 价格在布林带位置 (0~100%)
    boll_width_pct: Optional[float] = None     # 布林带宽 (%)，衡量收口变盘或开口发散
    boll_status: str = ""                      # 布林通道位置与收口变盘状态
    atr14: Optional[float] = None
    atr_pct: Optional[float] = None
    adx14: Optional[float] = None              # Wilder ADX(14) 趋势强度
    plus_di: Optional[float] = None            # +DI 多头动向
    minus_di: Optional[float] = None           # -DI 空头动向
    adx_status: str = ""                       # 单边强趋势 vs 箱体震荡
    obv_status: str = ""                       # OBV 能量潮趋势与量价配合/背离
    vwap20: Optional[float] = None             # 20日成交量加权平均成本 VWAP
    volume_ratio_5d: Optional[float] = None    # 量比（当日/近5日均量）
    ret_5d_pct: Optional[float] = None
    ret_20d_pct: Optional[float] = None
    ret_60d_pct: Optional[float] = None
    ret_250d_pct: Optional[float] = None
    dist_52w_high_pct: Optional[float] = None
    dist_52w_low_pct: Optional[float] = None
    support_levels: List[float] = field(default_factory=list)
    resistance_levels: List[float] = field(default_factory=list)
    chip_profile: Dict[str, Any] = field(default_factory=dict)           # 筹码/成交量分布 CYQ (借鉴 go-stock / InStock)
    td_sequential: Dict[str, Any] = field(default_factory=dict)          # 神奇九转 TD Sequential
    patterns_detected: List[Dict[str, str]] = field(default_factory=list) # K线形态与背离信号 (借鉴 tk-trade / InStock)
    fibonacci_levels: Dict[str, float] = field(default_factory=dict)     # 120日斐波那契回撤关键位
    trend_story: Dict[str, Any] = field(default_factory=dict)          # 短/中/长多周期K线走势结构与量价诊断
    beginner_guide: List[Dict[str, str]] = field(default_factory=list) # 结合本股实盘数据的K线/指标小白实战教学
    signal_backtest: Dict[str, Any] = field(default_factory=dict)     # 近1年历史技术信号实盘回测胜率与均值收益
    highlights: List[str] = field(default_factory=list)
    chart_series: Dict[str, List[Any]] = field(default_factory=dict)


@dataclass
class FundamentalAnalysisResult:
    score: float
    health_score: float                        # 财务安全与排雷得分 (0-100)
    piotroski_f_score: int                     # 0-9
    piotroski_max_available: int               # 可验证项数
    piotroski_details: List[str] = field(default_factory=list)
    quality_grade: str = "B"                   # A+ / A / B+ / B / C / D
    roe_pct: Optional[float] = None
    roa_pct: Optional[float] = None
    roic_pct: Optional[float] = None
    gross_margin_pct: Optional[float] = None
    net_margin_pct: Optional[float] = None
    revenue_yoy_pct: Optional[float] = None
    profit_yoy_pct: Optional[float] = None
    debt_to_asset_pct: Optional[float] = None
    current_ratio: Optional[float] = None
    ocf_to_net_profit: Optional[float] = None
    fcf_yield_pct: Optional[float] = None
    altman_z_score: Optional[float] = None     # Altman Z''-Score 破产/信用风险模型 (借鉴 FinanceToolkit)
    altman_zone: str = ""
    accrual_ratio_pct: Optional[float] = None  # Sloan/Beneish TATA 应计盈余质量 (%)
    accrual_status: str = ""
    dupont: Dict[str, Optional[float]] = field(default_factory=dict)
    red_flags: List[str] = field(default_factory=list)
    strengths: List[str] = field(default_factory=list)


@dataclass
class ValuationAnalysisResult:
    score: float
    status: str                                # "明显低估" | "合理偏低" | "基本合理" | "合理偏高" | "明显高估"
    current_price: float
    pe_ttm: Optional[float] = None
    forward_pe: Optional[float] = None
    pb: Optional[float] = None
    ps_ttm: Optional[float] = None
    peg: Optional[float] = None
    ev_to_ebitda: Optional[float] = None
    dividend_yield_pct: Optional[float] = None
    graham_number: Optional[float] = None
    dcf_intrinsic_value: Optional[float] = None
    pe_multiple_value: Optional[float] = None
    analyst_target_mean: Optional[float] = None
    analyst_target_low: Optional[float] = None
    analyst_target_high: Optional[float] = None
    fair_value_low: Optional[float] = None
    fair_value_mid: Optional[float] = None
    fair_value_high: Optional[float] = None
    upside_pct: Optional[float] = None         # 相对综合合理估值中枢的上涨空间 (%)
    margin_of_safety_pct: Optional[float] = None
    pe_percentile: Optional[float] = None
    pb_percentile: Optional[float] = None
    cyclical_status: str = ""                  # "" | "高点警惕" | "低位复苏"
    cyclical_note: str = ""                    # 周期股景气位置与低PE防陷阱提示
    models_used: Dict[str, Optional[float]] = field(default_factory=dict)
    highlights: List[str] = field(default_factory=list)


@dataclass
class RiskAnalysisResult:
    risk_level: str                            # "低风险" | "中低风险" | "中等风险" | "中高风险" | "高风险"
    annual_volatility_pct: Optional[float] = None
    max_drawdown_1y_pct: Optional[float] = None
    sharpe_ratio_1y: Optional[float] = None
    sortino_ratio_1y: Optional[float] = None   # 索提诺比率 (借鉴 QuantStats)
    calmar_ratio_1y: Optional[float] = None    # 卡玛比率 (借鉴 QuantStats)
    win_rate_daily_pct: Optional[float] = None # 日度胜率 (%)
    var_95_daily_pct: Optional[float] = None
    beta: Optional[float] = None
    benchmark_name: str = ""                   # 市场基准名称 (沪深300 / 恒生指数 / 标普500)
    stock_return_1y_pct: Optional[float] = None
    benchmark_return_1y_pct: Optional[float] = None
    alpha_1y_pct: Optional[float] = None       # 相对基准超额收益 Alpha (%)
    correlation_1y: Optional[float] = None     # 与大盘基准相关系数
    monthly_returns: List[Dict[str, Any]] = field(default_factory=list)  # 月度收益热力图数据
    equity_curve: Dict[str, List[Any]] = field(default_factory=dict)     # 个股 vs 基准累计净值曲线
    recommended_max_position_pct: float = 10.0
    stop_loss_price: Optional[float] = None
    stop_loss_pct: Optional[float] = None
    warnings: List[str] = field(default_factory=list)


@dataclass
class MasterVerdict:
    """投资大师委员会单名成员评估（借鉴 ai-hedge-fund）。"""
    master_id: str
    master_name: str
    style_tag: str
    score: float                               # 0-100
    signal: str                                # "看多" | "中性" | "看空"
    conviction_pct: int                        # 0-100
    summary: str
    reasons: List[str] = field(default_factory=list)


@dataclass
class ChecklistItem:
    """交易纪律与风控检查项（借鉴 daily_stock_analysis）。"""
    name: str
    status: str                                # "pass" | "warn" | "fail"
    symbol: str                                # "✓" | "⚠️" | "❌"
    value: str
    detail: str


@dataclass
class ActionPlan:
    """可执行操作计划与价位锚点。"""
    rating: str                                # "强烈推荐" | "建议买入" | "逢低关注" | "中性观望" | "谨慎减持" | "回避"
    action_label: str                          # "分批建仓" | "回调低吸" | "持有观察" | "逢高减仓" | "空仓回避"
    suggested_position_pct: str                # 如 "10% ~ 15%"
    ideal_buy_zone: str                        # 如 "1480.00 ~ 1525.00"
    stop_loss_price: Optional[float] = None
    target_price_conservative: Optional[float] = None
    target_price_optimistic: Optional[float] = None
    risk_reward_ratio: Optional[float] = None
    horizon: str = "中长期 (6-12个月)"
    execution_notes: List[str] = field(default_factory=list)
    long_term_plan: Dict[str, Any] = field(default_factory=dict)       # 中长期投资建议（基本面+估值+周期）
    short_term_plan: Dict[str, Any] = field(default_factory=dict)      # 短线交易建议（K线技术+市场情绪+板块轮动）


@dataclass
class SentimentFlowResult:
    score: float
    signal: str                                # "偏多" | "中性" | "偏空"
    main_flow_5d: Optional[float] = None       # 近5日主力净流入（A股，元）
    main_flow_20d: Optional[float] = None
    news_positive_cnt: int = 0
    news_negative_cnt: int = 0
    news_neutral_cnt: int = 0
    broker_buy_cnt: int = 0
    broker_total_cnt: int = 0
    highlights: List[str] = field(default_factory=list)
    event_alerts: List[str] = field(default_factory=list)           # 质押/解禁/大股东减持/人气拥挤等事件预警
    extras: Dict[str, Any] = field(default_factory=dict)            # 市场温度/两融/人气/质押/解禁/增减持明细


@dataclass
class ResearchReport:
    """最终完整研报对象（可一键序列化为 JSON / Markdown / HTML / Terminal）。"""
    generated_at: str
    ticker: ResolvedTicker
    quote: QuoteData
    overall_score: float
    rating: str
    pillar_scores: Dict[str, float]
    fundamental: FundamentalAnalysisResult
    valuation: ValuationAnalysisResult
    technical: TechnicalAnalysisResult
    sentiment_flow: SentimentFlowResult
    risk: RiskAnalysisResult
    masters: List[MasterVerdict]
    checklist: List[ChecklistItem]
    bull_case: List[str]
    bear_case: List[str]
    action_plan: ActionPlan
    executive_summary: str
    quick_takeaways: List[str] = field(default_factory=list)             # 速读三句话
    stress_scenarios: List[Dict[str, Any]] = field(default_factory=list) # 情景敏感性测算（含临界点）
    stress_note: str = ""
    invalidation_conditions: List[str] = field(default_factory=list)     # 结论失效条件（证伪红线）
    tracking_checklist: List[str] = field(default_factory=list)          # 后续高频跟踪清单
    deep_dive_notes: Dict[str, Any] = field(default_factory=dict)        # 专题深度复核扩展内容
    data_audit: Dict[str, Any] = field(default_factory=dict)             # 数据自检与可信度审计 (借鉴 virattt/dexter)
    ai_commentary: str = ""
    financial_periods: List[FinancialPeriod] = field(default_factory=list)
    capital_flows: List[CapitalFlowItem] = field(default_factory=list)
    valuation_history: Optional[ValuationHistory] = None
    news: List[NewsItem] = field(default_factory=list)
    announcements: List[NewsItem] = field(default_factory=list)
    broker_reports: List[BrokerReport] = field(default_factory=list)
    benchmark_name: str = ""
    benchmark_records: List[Dict[str, Any]] = field(default_factory=list)
    sentiment_extras: Dict[str, Any] = field(default_factory=dict)  # 市场温度/两融/质押/解禁/增减持/人气
    sources_used: Dict[str, str] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
