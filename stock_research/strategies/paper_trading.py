"""量化模拟盘（paper_trading.py）。

十套规则公开的 A 股策略，各用 100 万虚拟资金，覆盖短期博弈 / 中期波段 / 长期价值：
- 短期博弈：短线动量、龙虎榜精英跟单、RSI 超跌反转；
- 中期波段：中线多因子、RSRS 趋势、海龟突破、行业轮动；
- 长期价值：长线低波、行研精选、红利价值。
策略框架与风险指标借鉴 akquant、ai-trader、quant-trading、QuantDinger 等开源项目。

两套账本：
1) 历史回测：2025-12-16 ~ 最新交易日，价量策略严格按「T 日收盘出信号、T+1 开盘成交」执行，
   前复权日线、100 股整数手、佣金/印花税/过户费/滑点全部扣除；龙虎榜策略按 T+1 开盘买 / T+2 收盘卖；
   行研精选、红利价值、龙虎榜使用了当前或历史战绩快照，存在后视镜偏差，报告中单独标明；
2) 前向模拟盘：从首次运行当日收盘建立信号，下一交易日开盘按同样规则成交，并逐日持久化到
   stock_research/data/paper_state.json。没有新交易日时状态不变。

数据来源：腾讯证券前复权日线（newfqkline 接口，免密钥）。缓存到 .cache/paper/kline.pkl。
没有本地行情缓存时，build_site 会退回仓库内的 paper_snapshot.json，不阻断门户构建。
"""

from __future__ import annotations

import json
import math
import pickle
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests

from stock_research.strategies.lhb_paper import load_lhb_signals

DEFAULT_ROOT = Path(__file__).resolve().parents[2]
CACHE_SUBDIR = Path(".cache") / "paper"
DATA_SUBDIR = Path("stock_research") / "data"
STATE_PATH = DATA_SUBDIR / "paper_state.json"
SNAPSHOT_PATH = DATA_SUBDIR / "paper_snapshot.json"

FETCH_START = "2025-01-01"
HISTORY_START = "2025-12-16"
INITIAL_CAPITAL = 1_000_000.0
MAX_HOLDINGS = 5
MAX_WEIGHT = 0.20
BENCHMARK_CODE = "510300"
BENCHMARK_NAME = "沪深300ETF"

# 交易成本：佣金万 2.5（最低 5 元）、印花税卖出万 5、过户费双边十万分之一、滑点单边万 5
COMMISSION = 0.00025
MIN_COMMISSION = 5.0
STAMP_DUTY = 0.0005
TRANSFER_FEE = 0.00001
SLIPPAGE = 0.0005
RISK_FREE = 0.02
TRADING_DAYS = 252

STRATEGIES: List[Dict[str, Any]] = [
    {
        "id": "short_momentum",
        "name": "短线动量",
        "tag": "短期博弈 · 5日调仓",
        "horizon": "短线",
        "horizon_label": "短期博弈",
        "group": "核心量化策略",
        "color": "#dc2626",
        "kind": "factor",
        "rebalance_days": 5,
        "stop_loss": 0.07,
        "slots_normal": 5,
        "slots_weak": 2,
        "bench_ma": "ma20",
        "rule": "按过去 20 个交易日涨幅排序，只买涨幅为正且站上 20 日均线的股票；每 5 个交易日调仓，最多 5 只、单只上限 20%。",
        "regime_rule": "沪深300ETF 收盘跌破 20 日均线时，最多只持 2 只（仓位降到约 40%）。",
        "stop_rule": "持仓收盘价跌破成本价 7% → 次日开盘卖出；跌停卖不出则顺延到下一个交易日。",
    },
    {
        "id": "lhb_elite",
        "name": "龙虎榜精英跟单",
        "tag": "短期博弈 · T+1开盘买 / T+2收盘卖",
        "horizon": "短线",
        "horizon_label": "短期博弈",
        "group": "核心量化策略",
        "color": "#b91c1c",
        "kind": "lhb",
        "rebalance_days": 1,
        "stop_loss": 0.0,
        "slots_normal": 5,
        "slots_weak": 5,
        "bench_ma": "",
        "rule": "每日盘后读取龙虎榜：近一年战绩榜筛出的精英席位出现在活跃营业部买入名单中即为信号；T+1 开盘涨幅 0~5% 且非涨停才买入，单只 20%、最多 5 只，T+2 收盘卖出。",
        "regime_rule": "不做大盘均线过滤；若次日高开≥5%、一字涨停或没有信号则自动空仓等待。",
        "stop_rule": "不设固定止损，严格按 T+2 收盘卖出；一字涨停买不到、一字跌停卖不出则按规则跳过或顺延。",
        "bias_note": "精英席位按近一年战绩筛选，历史回测存在后视镜与幸存者偏差；该策略只做模拟复盘，不代表未来收益。",
    },
    {
        "id": "rsi_reversion",
        "name": "RSI 超跌反转",
        "tag": "短期博弈 · 5日调仓",
        "horizon": "短线",
        "horizon_label": "短期博弈",
        "group": "核心量化策略",
        "color": "#db2777",
        "kind": "factor",
        "rebalance_days": 5,
        "stop_loss": 0.08,
        "slots_normal": 4,
        "slots_weak": 2,
        "weight": 0.25,
        "bench_ma": "ma60",
        "rule": "计算 14 日 RSI 与 20 日布林带；只买 RSI≤35、收盘接近或跌破布林下轨、但仍在 120 日均线上方且 120 日动量为正的股票，按超跌程度排序，每 5 日调仓，最多 4 只。",
        "regime_rule": "沪深300ETF 收盘跌破 60 日均线时，最多只持 2 只。",
        "stop_rule": "持仓收盘价跌破成本价 8% → 次日开盘卖出。",
    },
    {
        "id": "mid_multifactor",
        "name": "中线多因子",
        "tag": "中期波段 · 10日调仓",
        "horizon": "中线",
        "horizon_label": "中期波段",
        "group": "核心量化策略",
        "color": "#2563eb",
        "kind": "factor",
        "rebalance_days": 10,
        "stop_loss": 0.10,
        "slots_normal": 5,
        "slots_weak": 3,
        "hold_buffer": 10,
        "industry_cap": 2,
        "tp1_half_exit": True,
        "inv_vol_weight": True,
        "adv_min": 30_000_000.0,
        "bench_ma": "ma60",
        "rule": "跳过近5日的60日稳健动量 35% + 60日真实交易日低波 30% + 20日趋势强度(剔除BIAS20>12%过热、近5日暴跌与日均成交<3000万) 20% + 量能配合 15%；同行业最多2只，逆波动率配权，TP1半仓锁利+Top10缓冲持有，每10日调仓。",
        "regime_rule": "沪深300ETF 收盘跌破 60 日均线时，最多只持 3 只（仓位降到约 60%）。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
    },
    {
        "id": "rsrs_trend",
        "name": "RSRS 趋势",
        "tag": "中期波段 · 10日调仓",
        "horizon": "中线",
        "horizon_label": "中期波段",
        "group": "核心量化策略",
        "color": "#7c3aed",
        "kind": "factor",
        "rebalance_days": 10,
        "stop_loss": 0.10,
        "slots_normal": 5,
        "slots_weak": 3,
        "bench_ma": "ma60",
        "rule": "借鉴开源量化框架的 RSRS 思路：对每只股票做 18 日最高价/最低价线性回归，取斜率 beta 的 120 日标准化 z 值；只买 RSRS 靠前、站上 20 日均线且 20 日动量为正的股票，每 10 日调仓。",
        "regime_rule": "沪深300ETF 收盘跌破 60 日均线时，最多只持 3 只。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
    },
    {
        "id": "turtle_breakout",
        "name": "海龟突破",
        "tag": "中期波段 · 10日调仓",
        "horizon": "中线",
        "horizon_label": "中期波段",
        "group": "核心量化策略",
        "color": "#ea580c",
        "kind": "factor",
        "rebalance_days": 10,
        "stop_loss": 0.09,
        "slots_normal": 5,
        "slots_weak": 3,
        "bench_ma": "ma60",
        "rule": "借鉴海龟交易法则：收盘价突破过去 20 个交易日最高价且站上 60 日均线；按突破强度 50% + 20 日动量 30% + 5/20 日量能 20% 排名，每 10 日调仓。",
        "regime_rule": "沪深300ETF 收盘跌破 60 日均线时，最多只持 3 只。",
        "stop_rule": "持仓收盘价跌破成本价 9% → 次日开盘卖出。",
    },
    {
        "id": "sector_rotation",
        "name": "行业轮动",
        "tag": "中期波段 · 10日调仓",
        "horizon": "中线",
        "horizon_label": "中期波段",
        "group": "核心量化策略",
        "color": "#0891b2",
        "kind": "factor",
        "rebalance_days": 10,
        "stop_loss": 0.09,
        "slots_normal": 4,
        "slots_weak": 2,
        "weight": 0.25,
        "bench_ma": "ma20",
        "rule": "按行研行业分类计算各行业成分股 20 日平均涨幅，只选最强且为正收益的 2 个行业；每个行业再选 20 日动量最强、站上 20 日均线的 2 只股票，最多 4 只，每 10 日调仓。",
        "regime_rule": "沪深300ETF 收盘跌破 20 日均线时，最多只持 2 只。",
        "stop_rule": "持仓收盘价跌破成本价 9% → 次日开盘卖出。",
    },
    {
        "id": "long_lowvol",
        "name": "长线低波",
        "tag": "长期价值 · 20日调仓",
        "horizon": "长线",
        "horizon_label": "长期价值",
        "group": "核心量化策略",
        "color": "#0f766e",
        "kind": "factor",
        "rebalance_days": 20,
        "stop_loss": 0.12,
        "slots_normal": 5,
        "slots_weak": 3,
        "hold_buffer": 12,
        "industry_cap": 2,
        "tp1_half_exit": True,
        "inv_vol_weight": True,
        "adv_min": 30_000_000.0,
        "bench_ma": "ma120",
        "rule": "120 日真实低波 45% + 120 日趋势 30% + 均线稳定性 25%（剔除近20日停牌、近5日闪崩、日均成交<3000万与单行业集中）；逆波动率配权 + TP1半仓锁利 + Top12缓冲持有，每 20 个交易日调仓。",
        "regime_rule": "沪深300ETF 收盘跌破 120 日均线时，最多只持 3 只（仓位降到约 60%）。",
        "stop_rule": "持仓收盘价跌破成本价 12% → 次日开盘卖出。",
    },
    {
        "id": "research_picks",
        "name": "行研精选",
        "tag": "长期价值 · 20日调仓",
        "horizon": "长线",
        "horizon_label": "长期价值",
        "group": "核心量化策略",
        "color": "#4338ca",
        "kind": "factor",
        "rebalance_days": 20,
        "stop_loss": 0.10,
        "slots_normal": 5,
        "slots_weak": 3,
        "bench_ma": "ma60",
        "rule": "使用本软件前面的行研/研报评分：每个行业取综合得分最高的 2 家公司组成行研池（长期 40% + 中期 35% + 综合 25%），只买站上 60 日均线且 60 日动量为正的行研池公司，每 20 日调仓。",
        "regime_rule": "沪深300ETF 收盘跌破 60 日均线时，最多只持 3 只。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
        "bias_note": "行研池和评分为当前快照，回看过去一年存在明显后视镜/入选偏差，历史收益不代表策略未来表现；只有前向模拟盘才反映真实使用效果。",
    },
    {
        "id": "dividend_value",
        "name": "红利价值",
        "tag": "长期价值 · 20日调仓",
        "horizon": "长线",
        "horizon_label": "长期价值",
        "group": "核心量化策略",
        "color": "#65a30d",
        "kind": "factor",
        "rebalance_days": 20,
        "stop_loss": 0.12,
        "slots_normal": 5,
        "slots_weak": 3,
        "bench_ma": "ma120",
        "rule": "筛选股息率≥2%、ROE≥8%、0<PE(TTM)<30 的股票，按股息率 50% + ROE 30% + 低市盈率 20% 排名；只买站上 60 日均线且 60 日动量为正的股票，每 20 日调仓，最多 5 只。",
        "regime_rule": "沪深300ETF 收盘跌破 120 日均线时，最多只持 3 只。",
        "stop_rule": "持仓收盘价跌破成本价 12% → 次日开盘卖出。",
        "bias_note": "股息率/ROE/PE 使用当前快照回填历史，存在后视镜偏差；分红或财务字段缺失的股票会被排除。",
    },
]

EXTENDED_STRATEGIES: List[Dict[str, Any]] = [
    # ---- 策略库：价格类 6 套（可历史回测）----
    {
        "id": "lib_momentum", "name": "策略库·60日动量", "tag": "价格类 · 20日调仓",
        "horizon": "中期", "horizon_label": "中期波段", "group": "策略库·价格类",
        "color": "#2563eb", "kind": "factor", "rebalance_days": 20, "stop_loss": 0.10,
        "slots_normal": 5, "slots_weak": 5, "bench_ma": "", "weight": 0.20,
        "rule": "按过去 60 个交易日涨幅排序，买最强的 5 只，单只 20%，每 20 个交易日调仓。",
        "regime_rule": "按策略库原版规则，不叠加沪深300均线择时。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
    },
    {
        "id": "lib_reversal", "name": "策略库·20日反转", "tag": "价格类 · 20日调仓",
        "horizon": "中期", "horizon_label": "中期波段", "group": "策略库·价格类",
        "color": "#0891b2", "kind": "factor", "rebalance_days": 20, "stop_loss": 0.10,
        "slots_normal": 5, "slots_weak": 5, "bench_ma": "", "weight": 0.20,
        "rule": "按过去 20 个交易日跌幅排序（超跌优先），买超跌最强的 5 只，单只 20%，每 20 个交易日调仓。",
        "regime_rule": "按策略库原版规则，不叠加沪深300均线择时。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
    },
    {
        "id": "lib_lowvol", "name": "策略库·60日低波", "tag": "价格类 · 20日调仓",
        "horizon": "中期", "horizon_label": "中期波段", "group": "策略库·价格类",
        "color": "#0f766e", "kind": "factor", "rebalance_days": 20, "stop_loss": 0.10,
        "slots_normal": 5, "slots_weak": 5, "bench_ma": "", "weight": 0.20,
        "rule": "按过去 60 个交易日收益率波动率升序排序，买波动最低的 5 只，单只 20%，每 20 个交易日调仓。",
        "regime_rule": "按策略库原版规则，不叠加沪深300均线择时。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
    },
    {
        "id": "lib_breakout", "name": "策略库·20日突破", "tag": "价格类 · 20日调仓",
        "horizon": "中期", "horizon_label": "中期波段", "group": "策略库·价格类",
        "color": "#ea580c", "kind": "factor", "rebalance_days": 20, "stop_loss": 0.10,
        "slots_normal": 5, "slots_weak": 5, "bench_ma": "", "weight": 0.20,
        "rule": "计算收盘价相对过去 20 日最高价的突破强度，买突破最强的 5 只，单只 20%，每 20 个交易日调仓。",
        "regime_rule": "按策略库原版规则，不叠加沪深300均线择时。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
    },
    {
        "id": "lib_ma_dev", "name": "策略库·20日均线偏离", "tag": "价格类 · 20日调仓",
        "horizon": "中期", "horizon_label": "中期波段", "group": "策略库·价格类",
        "color": "#7c3aed", "kind": "factor", "rebalance_days": 20, "stop_loss": 0.10,
        "slots_normal": 5, "slots_weak": 5, "bench_ma": "", "weight": 0.20,
        "rule": "按收盘价相对 20 日均线的偏离度排序，买偏离最强的 5 只，单只 20%，每 20 个交易日调仓。",
        "regime_rule": "按策略库原版规则，不叠加沪深300均线择时。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
    },
    {
        "id": "lib_combo3", "name": "策略库·三因子组合", "tag": "价格类 · 20日调仓",
        "horizon": "中期", "horizon_label": "中期波段", "group": "策略库·价格类",
        "color": "#9333ea", "kind": "factor", "rebalance_days": 20, "stop_loss": 0.10,
        "slots_normal": 5, "slots_weak": 3, "bench_ma": "ma60", "weight": 0.20,
        "hold_buffer": 10, "industry_cap": 2, "tp1_half_exit": True, "inv_vol_weight": True, "adv_min": 30_000_000.0,
        "rule": "跳过近5日的60日稳健动量、60日真实低波、20日突破三因子等权合成（过滤日均成交<3000万、近5日闪崩、BIAS20>12%过热与单行业集中）；逆波动率配权 + TP1半仓锁利 + Top10缓冲，每 20 个交易日调仓。",
        "regime_rule": "沪深300ETF 收盘跌破 60 日均线时，最多只持 3 只（仓位降至约 60%）。",
        "stop_rule": "持仓收盘价跌破成本价 10% 止损；盈利达 +1.2R 先锁利半仓，剩半仓扛波段至 +2.5R。",
    },
    # ---- 策略库：财务与事件类 9 套（仅前向）----
    {
        "id": "lib_quality_value", "name": "策略库·质量价值", "tag": "财务信号 · 20日调仓",
        "horizon": "中期", "horizon_label": "中期波段", "group": "策略库·财务与事件",
        "color": "#4338ca", "kind": "factor", "rebalance_days": 20, "stop_loss": 0.10,
        "slots_normal": 5, "slots_weak": 5, "bench_ma": "", "weight": 0.20, "history": False,
        "rule": "ROE≥12%、0<PE≤20、PB≤3，按 ROE/PE 排名取前 5 只，单只 20%，每 20 个交易日调仓。",
        "regime_rule": "按策略库原版规则，不做大盘择时。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
        "bias_note": "过滤条件依赖当前财务快照，缺少历史财务数据库，不能回填历史；只从首次运行日起做真实前向模拟。",
    },
    {
        "id": "lib_graham", "name": "策略库·格雷厄姆", "tag": "财务信号 · 20日调仓",
        "horizon": "长线", "horizon_label": "长期价值", "group": "策略库·财务与事件",
        "color": "#4f46e5", "kind": "factor", "rebalance_days": 20, "stop_loss": 0.10,
        "slots_normal": 5, "slots_weak": 5, "bench_ma": "", "weight": 0.20, "history": False,
        "rule": "0<PE×PB≤22.5 的价值筛选，按 PE×PB 从低到高取前 5 只，单只 20%，每 20 个交易日调仓。",
        "regime_rule": "按策略库原版规则，不做大盘择时。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
        "bias_note": "依赖当前 PE/PB 快照，仅做前向模拟，不回填历史。",
    },
    {
        "id": "lib_dividend", "name": "策略库·高股息", "tag": "财务信号 · 20日调仓",
        "horizon": "长线", "horizon_label": "长期价值", "group": "策略库·财务与事件",
        "color": "#65a30d", "kind": "factor", "rebalance_days": 20, "stop_loss": 0.10,
        "slots_normal": 5, "slots_weak": 5, "bench_ma": "", "weight": 0.20, "history": False,
        "rule": "股息率≥4% 的股票按股息率从高到低取前 5 只，单只 20%，每 20 个交易日调仓。",
        "regime_rule": "按策略库原版规则，不做大盘择时。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
        "bias_note": "依赖当前股息率快照，仅做前向模拟，不回填历史。",
    },
    {
        "id": "lib_piotroski", "name": "策略库·F分数", "tag": "财务信号 · 20日调仓",
        "horizon": "中期", "horizon_label": "中期波段", "group": "策略库·财务与事件",
        "color": "#16a34a", "kind": "factor", "rebalance_days": 20, "stop_loss": 0.10,
        "slots_normal": 5, "slots_weak": 5, "bench_ma": "", "weight": 0.20, "history": False,
        "rule": "Piotroski F 分数≥7，按 F 分数与 ROE 综合得分取前 5 只，单只 20%，每 20 个交易日调仓。",
        "regime_rule": "按策略库原版规则，不做大盘择时。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
        "bias_note": "依赖当前财报 F 分数快照，仅做前向模拟，不回填历史。",
    },
    {
        "id": "lib_oversold", "name": "策略库·超跌反转", "tag": "技术信号 · 5日调仓",
        "horizon": "短线", "horizon_label": "短期博弈", "group": "策略库·财务与事件",
        "color": "#be185d", "kind": "factor", "rebalance_days": 5, "stop_loss": 0.08,
        "slots_normal": 5, "slots_weak": 5, "bench_ma": "", "weight": 0.20, "history": False,
        "rule": "RSI14≤35 且 20 日 BIAS≤-8%，按 BIAS 由低到高取前 5 只，单只 20%，每 5 个交易日调仓。",
        "regime_rule": "按策略库原版规则，不做大盘择时。",
        "stop_rule": "持仓收盘价跌破成本价 8% → 次日开盘卖出。",
        "bias_note": "筛选阈值取自当前技术指标快照；价格类指标此后会随行情变化，但本账户只做前向模拟，不回填历史。",
    },
    {
        "id": "lib_volume_price", "name": "策略库·量价齐升", "tag": "技术信号 · 5日调仓",
        "horizon": "短线", "horizon_label": "短期博弈", "group": "策略库·财务与事件",
        "color": "#db2777", "kind": "factor", "rebalance_days": 5, "stop_loss": 0.08,
        "slots_normal": 5, "slots_weak": 5, "bench_ma": "", "weight": 0.20, "history": False,
        "rule": "5 日量比≥1.8 且 20 日涨幅>0，按量比从高到低取前 5 只，单只 20%，每 5 个交易日调仓。",
        "regime_rule": "按策略库原版规则，不做大盘择时。",
        "stop_rule": "持仓收盘价跌破成本价 8% → 次日开盘卖出。",
        "bias_note": "量比使用当前快照字段，只做前向模拟，不回填历史。",
    },
    {
        "id": "lib_small_cap", "name": "策略库·小市值", "tag": "规模因子 · 20日调仓",
        "horizon": "中期", "horizon_label": "中期波段", "group": "策略库·财务与事件",
        "color": "#b45309", "kind": "factor", "rebalance_days": 20, "stop_loss": 0.10,
        "slots_normal": 10, "slots_weak": 10, "bench_ma": "", "weight": 0.10, "history": False,
        "rule": "ROE>0 且 PE>0，按总市值升序取前 10 只，单只 10%，每 20 个交易日调仓。",
        "regime_rule": "按策略库原版规则，不做大盘择时。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
        "bias_note": "依赖当前市值/财务快照，仅做前向模拟，不回填历史。",
    },
    {
        "id": "lib_lhb_chase", "name": "策略库·龙虎榜净买", "tag": "事件信号 · 10日调仓",
        "horizon": "短线", "horizon_label": "短期博弈", "group": "策略库·财务与事件",
        "color": "#dc2626", "kind": "factor", "rebalance_days": 10, "stop_loss": 0.08,
        "slots_normal": 5, "slots_weak": 5, "bench_ma": "", "weight": 0.20, "history": False,
        "rule": "近 15 日龙虎榜上榜次数>0 且净买入额>0，按净买入额从高到低取前 5 只，单只 20%，每 10 个交易日调仓。",
        "regime_rule": "按策略库原版规则，不做大盘择时。",
        "stop_rule": "持仓收盘价跌破成本价 8% → 次日开盘卖出。",
        "bias_note": "龙虎榜字段为当前快照，只做前向模拟，不回填历史。",
    },
    {
        "id": "lib_sector_rotation", "name": "策略库·板块轮动", "tag": "板块信号 · 10日调仓",
        "horizon": "中期", "horizon_label": "中期波段", "group": "策略库·财务与事件",
        "color": "#0d9488", "kind": "factor", "rebalance_days": 10, "stop_loss": 0.10,
        "slots_normal": 5, "slots_weak": 5, "bench_ma": "", "weight": 0.20, "history": False,
        "rule": "按 60 日板块平均涨幅选出最强板块，在板块内按综合评分取前 5 只，单只 20%，每 10 个交易日调仓。",
        "regime_rule": "按策略库原版规则，不做大盘择时。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
        "bias_note": "板块内综合评分为当前研报快照，仅做前向模拟，不回填历史。",
    },
    # ---- 三视角评分 3 套（仅前向）----
    {
        "id": "hz_short", "name": "三视角·短期评分", "tag": "三视角评分 · 10日调仓",
        "horizon": "短线", "horizon_label": "短期博弈", "group": "三视角评分",
        "color": "#ef4444", "kind": "factor", "rebalance_days": 10, "stop_loss": 0.08,
        "slots_normal": 10, "slots_weak": 10, "bench_ma": "", "weight": 0.10, "history": False,
        "rule": "取三视角短期评分最高且为 A 级的前 10 只，等权（单只 10%），每 10 个交易日调仓。",
        "regime_rule": "不叠加大盘择时，直接跟踪评分榜。",
        "stop_rule": "持仓收盘价跌破成本价 8% → 次日开盘卖出。",
        "bias_note": "三视角评分为当前快照且由同一套模型生成，未通过显著性检验；只能做前向观察，不能回填历史证明有效。",
    },
    {
        "id": "hz_mid", "name": "三视角·中期评分", "tag": "三视角评分 · 20日调仓",
        "horizon": "中期", "horizon_label": "中期波段", "group": "三视角评分",
        "color": "#f59e0b", "kind": "factor", "rebalance_days": 20, "stop_loss": 0.10,
        "slots_normal": 10, "slots_weak": 10, "bench_ma": "", "weight": 0.10, "history": False,
        "rule": "取三视角中期评分最高且为 A 级的前 10 只，等权（单只 10%），每 20 个交易日调仓。",
        "regime_rule": "不叠加大盘择时，直接跟踪评分榜。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
        "bias_note": "三视角评分为当前快照，只做前向观察，不回填历史。",
    },
    {
        "id": "hz_long", "name": "三视角·长期评分", "tag": "三视角评分 · 20日调仓",
        "horizon": "长线", "horizon_label": "长期价值", "group": "三视角评分",
        "color": "#10b981", "kind": "factor", "rebalance_days": 20, "stop_loss": 0.12,
        "slots_normal": 10, "slots_weak": 10, "bench_ma": "", "weight": 0.10, "history": False,
        "rule": "取三视角长期评分最高且为 A 级的前 10 只，等权（单只 10%），每 20 个交易日调仓。",
        "regime_rule": "不叠加大盘择时，直接跟踪评分榜。",
        "stop_rule": "持仓收盘价跌破成本价 12% → 次日开盘卖出。",
        "bias_note": "三视角评分为当前快照，只做前向观察，不回填历史。",
    },
    # ---- 首页联动策略 2 套（仅前向）----
    {
        "id": "home_today_buy", "name": "首页·今日精选买入", "tag": "首页联动 · 每日调仓",
        "horizon": "短线", "horizon_label": "短期博弈", "group": "首页联动策略",
        "color": "#e11d48", "kind": "factor", "rebalance_days": 1, "stop_loss": 0.08,
        "slots_normal": 5, "slots_weak": 5, "bench_ma": "", "weight": 0.20, "history": False,
        "industry_cap": 2,
        "rule": "完整复刻首页「今日精选买入」规则：剔除跌破短线止损、减持评级、触及止盈或短线过热股后，按综合分 45% + 估值空间 25% + 回测胜率加成 + 买区/右侧低吸加成排序，取 Top5（同一一级行业最多 2 只），单只 20%，每交易日按最新名单调仓。",
        "regime_rule": "不额外叠加指数择时，首页规则里的止损/过热/减持过滤本身就是风控。",
        "stop_rule": "持仓收盘价跌破成本价 8% → 次日开盘卖出；同时名单每日重算，跌出 Top5 次日调出。",
        "bias_note": "依赖首页当前行情和评分快照，只从新增日起做前向模拟，不回填历史；首页本身是辅助工具，历史胜率未证明。",
    },
    {
        "id": "hz_action_buy", "name": "首页·三视角可买区", "tag": "首页联动 · 回踩到位才买",
        "horizon": "中线", "horizon_label": "中期波段", "group": "首页联动策略",
        "color": "#be123c", "kind": "factor", "rebalance_days": 10, "stop_loss": 0.08,
        "slots_normal": 10, "slots_weak": 10, "bench_ma": "", "weight": 0.10, "history": False,
        "industry_cap": 2,
        "rule": "从首页三视角评分中筛选 A 级且当前价已进入对应操作买点的股票：短期/中期要求现价回踩到计划区间上沿以内（允许 0.5% 误差），长期要求处于长期配置区且可分批建仓；同一只股票取达标周期最高分，按分数取前 10 只（同一一级行业最多 2 只）等权，每 10 个交易日调仓。",
        "regime_rule": "不叠加大盘择时，用三视角各自的操作计划过滤「评分高但还没回踩到位」的股票。",
        "stop_rule": "持仓收盘价跌破成本价 8% → 次日开盘卖出。",
        "bias_note": "三视角评分和操作计划均为当前快照，只做前向模拟，不回填历史；计划价来自首页文本解析，后续首页规则变化需同步；行业分散约束从下一次调仓信号起生效，2026-12-16 已生成的首批信号不重写。",
    },
    # ---- 因子验证三方案（仅前向）----
    {
        "id": "opt_return_top10", "name": "安全度·收益Top10", "tag": "收益优先 · 60日调仓",
        "horizon": "中期", "horizon_label": "中期波段", "group": "因子验证三方案",
        "color": "#7c3aed", "kind": "factor", "rebalance_days": 60, "stop_loss": 0.10,
        "slots_normal": 10, "slots_weak": 10, "bench_ma": "", "weight": 0.10, "history": False,
        "rule": "财务安全度最高的前 10 只等权（单只 10%），每 60 个交易日调仓，对应收益优先方案。",
        "regime_rule": "不叠加大盘择时。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
        "bias_note": "财务安全度来自当前研报快照，无历史快照；只做前向验证，不能回填历史。",
    },
    {
        "id": "opt_win_top20", "name": "安全度·胜率Top20", "tag": "胜率优先 · 60日调仓",
        "horizon": "中期", "horizon_label": "中期波段", "group": "因子验证三方案",
        "color": "#6d28d9", "kind": "factor", "rebalance_days": 60, "stop_loss": 0.10,
        "slots_normal": 20, "slots_weak": 20, "bench_ma": "", "weight": 0.05, "history": False,
        "rule": "财务安全度最高的前 20 只等权（单只 5%），每 60 个交易日调仓，对应胜率优先方案。",
        "regime_rule": "不叠加大盘择时。",
        "stop_rule": "持仓收盘价跌破成本价 10% → 次日开盘卖出。",
        "bias_note": "财务安全度来自当前研报快照，只做前向验证，不回填历史。",
    },
    {
        "id": "opt_long_top30", "name": "安全度·长期Top30", "tag": "长期稳健 · 120日调仓",
        "horizon": "长线", "horizon_label": "长期价值", "group": "因子验证三方案",
        "color": "#5b21b6", "kind": "factor", "rebalance_days": 120, "stop_loss": 0.12,
        "slots_normal": 30, "slots_weak": 30, "bench_ma": "", "weight": 1.0 / 30.0, "history": False,
        "rule": "财务安全度最高的前 30 只等权（单只约 3.3%），每 120 个交易日调仓，对应长期方案。",
        "regime_rule": "不叠加大盘择时。",
        "stop_rule": "持仓收盘价跌破成本价 12% → 次日开盘卖出。",
        "bias_note": "财务安全度来自当前研报快照，只做前向验证，不回填历史。",
    },
    # ---- 固定大资金方案（仅前向）----
    {
        "id": "capital_3000w", "name": "3000万四股组合", "tag": "固定四股 · 20日再平衡",
        "horizon": "长线", "horizon_label": "长期价值", "group": "固定大资金方案",
        "color": "#b45309", "kind": "factor", "rebalance_days": 20, "stop_loss": 0.045,
        "slots_normal": 4, "slots_weak": 4, "bench_ma": "", "weight": 0.20, "history": False,
        "rebalance_trim": True,
        "rule": "贵州茅台、中国海油、光大银行、邮储银行四只标的，单只上限 20%（合计 80%），保留 20% 现金；每 20 个交易日再平衡，单只收盘跌破成本 4.5% 止损。",
        "regime_rule": "不按指数择时，按固定四股规则执行。",
        "stop_rule": "持仓收盘价跌破成本价 4.5% → 次日开盘卖出。",
        "bias_note": "简化前向版本：按次日开盘等权买入四只标的，不做盘中做T、不逐日复刻分批建仓与分红再投资；不能据此认为不会亏损。",
    },
]
STRATEGIES = STRATEGIES + EXTENDED_STRATEGIES

GITHUB_REFERENCES = [
    {
        "repo": "akfamily/akquant",
        "url": "https://github.com/akfamily/akquant",
        "learned": "A股 T+1、100股整手、涨跌停与交易费用建模；与基准对比、最大回撤/夏普等风险指标；括号单式止盈止损与多策略资金曲线。",
    },
    {
        "repo": "whchien/ai-trader",
        "url": "https://github.com/whchien/ai-trader",
        "learned": "配置化多策略（海龟突破、RSRS 阻力支撑轮动、RSI、布林带、双均线等）；按日信号调度与止损风险控制。",
    },
    {
        "repo": "je-suis-tm/quant-trading",
        "url": "https://github.com/je-suis-tm/quant-trading",
        "learned": "RSI 形态、布林带均值回归、Dual Thrust 等公开策略实现方式，按统一口径做回测对照。",
    },
    {
        "repo": "OpenByteInc/QuantDinger",
        "url": "https://github.com/OpenByteInc/QuantDinger",
        "learned": "纯信号模拟账户记录固定佣金/滑点、权益曲线、成交明细，并提示回测需区分样本内外与交易成本压力测试。",
    },
    {
        "repo": "ZhuLinsen/alphasift",
        "url": "https://github.com/ZhuLinsen/alphasift",
        "learned": "选股结果做一级行业分桶、同行业设上限避免押注单一行业；逐笔核对开盘成交可买性，按 T+5/T+20 公开前向账本，回测样本少、成本低于 25bp 或前后半段方向不一致时不可当真。",
    },
    {
        "repo": "shy3130/tick-stock-panel",
        "url": "https://github.com/shy3130/tick-stock-panel",
        "learned": "统一快照与策略版本保证回测可复现；用多个时间截点删除未来数据、对比选股结果检查未来函数；把证据报告、样本外验证和风险提示一起存档。",
    },
    {
        "repo": "wbh604/UZI-Skill",
        "url": "https://github.com/wbh604/UZI-Skill",
        "learned": "缺少数据的维度按弃权处理，不能当作 0 分或利空；先过数据质量闸门再做评分，并用证据分层区分有数据支撑和有逻辑但无数据的故事。",
    },
    {
        "repo": "CarlsonJiang/dragon-tiger-tracker",
        "url": "https://github.com/CarlsonJiang/dragon-tiger-tracker",
        "learned": "龙虎榜席位胜率/平均收益/回撤画像与协同网络，次日开盘买、N 日后收盘卖的幂等回测，叠加缓存、限流重试和字段漂移保护。",
    },
    {
        "repo": "kunkundi/niuone",
        "url": "https://github.com/kunkundi/niuone",
        "learned": "A 股模拟交易工作台：账户快照可恢复、交易日历驱动、每笔委托记录决策依据、成交落库后再发通知。",
    },
    {
        "repo": "hugo2046/QuantsPlaybook",
        "url": "https://github.com/hugo2046/QuantsPlaybook",
        "learned": "券商金工研报复现库，适合查阅 RSRS 择时、市场宽度、量价因子等公开规则；项目无明确许可证，只学习方法不回填或照搬代码。",
    },
]

ASSUMPTIONS = [
    "信号在 T 日收盘后生成，价量类与行研策略统一在 T+1 开盘价附近成交；龙虎榜策略同样 T+1 开盘买、T+2 收盘卖（模拟盘由系统自动执行）。",
    "价格使用腾讯证券前复权日线；按 100 股一手取整，单只股票最多投入账户权益的 20%，同一策略最多同时持 5 只（行业轮动等策略按各自规则），不加杠杆、不做空。",
    "成本按佣金万 2.5（单笔最低 5 元）、卖出印花税万 5、过户费双边十万分之一、单边滑点万 5 计算，全部从虚拟账户扣除。",
    "一字涨停买不到、一字跌停卖不出、停牌或缺少开盘价的订单当日自动放弃；涨停/跌停用开盘价相对前收盘判断；龙虎榜买入额外要求 T+1 开盘涨幅在 0~5% 区间。",
    "价量类策略只使用截至当日可得的价量数据；行研精选、红利价值使用当前研报/财务快照，龙虎榜使用历史战绩席位筛选，均存在后视镜/幸存者偏差，已在对应策略卡片单独标注。",
    "当前全量模拟盘覆盖 34 套可执行规则：核心量化 10 套 + 策略库价格类 6 套 + 策略库财务与事件 9 套 + 三视角评分 3 套 + 首页联动策略 2 套 + 财务安全度三方案 3 套 + 3000万四股组合 1 套，每套独立 100 万元虚拟账户，按同一交易日历自动推进。",
    "其中 16 套有同一口径的历史回测，另外 18 套依赖当前财务/评分/首页快照（或固定组合），缺少历史快照，严禁回填历史，只从首次运行日起做前向模拟并在页面标注“仅前向”。",
    "前向模拟盘从首次运行日（2026-12-16）收盘建立首批信号，后续新增策略会在新增当日收盘生成下一交易日指令，不影响原有策略账户；历史回测不代表未来收益。",
    "首页联动两套策略增加「同一一级行业最多 2 只」的分散约束，避免单押一个行业；其余策略仍按各自规则执行。",
]


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------


def _safe_float(v: Any, default: float = 0.0) -> float:
    try:
        f = float(v)
        if math.isnan(f) or math.isinf(f):
            return default
        return f
    except Exception:
        return default


def _r(v: Any, nd: int = 2) -> Optional[float]:
    if v is None:
        return None
    try:
        f = float(v)
    except Exception:
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, nd)


def _atomic_write_json(path: Path, obj: Any) -> bool:
    txt = json.dumps(obj, ensure_ascii=False, indent=2)
    if path.exists():
        try:
            if path.read_text(encoding="utf-8") == txt:
                return False
        except Exception:
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(txt, encoding="utf-8")
    tmp.replace(path)
    return True


def _load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _limit_pct(code: str, name: Optional[str] = None) -> float:
    c = str(code or "").strip().zfill(6)
    if c.startswith(("92", "8", "4")):
        return 30.0
    if c.startswith(("300", "301", "302", "688", "689")):
        return 20.0
    if name and "ST" in str(name).upper():
        return 5.0
    return 10.0


def _tx_symbol(code: str) -> str:
    c = str(code).zfill(6)
    if c.startswith(("92", "8", "4")):
        return "bj" + c
    if c.startswith(("6", "9", "5", "7")):
        return "sh" + c
    return "sz" + c


# ---------------------------------------------------------------------------
# 股票池与行情缓存
# ---------------------------------------------------------------------------


def _num_or_none(v: Any) -> Optional[float]:
    try:
        f = float(v)
        if math.isnan(f) or math.isinf(f):
            return None
        return f
    except Exception:
        return None


_PULLBACK_RE = re.compile(r"回踩\s*([0-9]+(?:\.[0-9]+)?)(?:\s*[~～\-—－]\s*([0-9]+(?:\.[0-9]+)?))?")


def _parse_pullback_ceiling(plan: Any) -> Optional[float]:
    """从首页三视角计划文本中解析回踩区间上沿，例如「回踩 11.76 ~ 12.00」→ 12.00。"""
    m = _PULLBACK_RE.search(str(plan or ""))
    if not m:
        return None
    v = _num_or_none(m.group(2) or m.group(1))
    return v if v and v > 0 else None


def _home_today_buy_conv(u: Dict[str, Any], px: float) -> Optional[float]:
    """与首页 evaluateMonitorSignals() 同口径：返回今日精选买入的优先级分；不符合返回 None。"""
    if px <= 0:
        return None
    sc = _num_or_none(u.get("overall_score"))
    if sc is None:
        return None
    b20 = _num_or_none(u.get("bias20_pct"))
    rsi = _num_or_none(u.get("rsi14"))
    j = _num_or_none(u.get("kdj_j"))
    b20 = 0.0 if b20 is None else b20
    rsi = 50.0 if rsi is None else rsi
    j = 50.0 if j is None else j
    st_stop = _num_or_none(u.get("st_stop")) or _num_or_none(u.get("stop_loss_price"))
    st_tp = _num_or_none(u.get("st_tp"))
    bh = _num_or_none(u.get("buy_high"))
    bl = _num_or_none(u.get("buy_low"))
    rating = str(u.get("rating") or "")
    is_good = rating in ("强烈推荐", "建议买入", "逢低关注") or sc >= 58.0
    is_sell = rating in ("谨慎减持", "回避")
    if st_stop is not None and px <= st_stop:
        return None
    if is_sell:
        return None
    if st_tp is not None and px >= st_tp * 0.992:
        return None
    if b20 >= 14.0 or rsi >= 74.0 or j >= 100.0:
        return None
    bt = _num_or_none(u.get("bt_win_10d"))
    bt_bonus = bt * 0.35 if bt is not None else 15.0
    up = _num_or_none(u.get("upside_pct"))
    up_val = min(45.0, max(-10.0, up)) if up is not None else 0.0
    if is_good and bh is not None and px <= bh * 1.015:
        in_zone = bl is not None and px >= bl * 0.985 and px <= bh * 1.005
        return sc * 0.45 + up_val * 0.25 + bt_bonus + (14.0 if in_zone else 7.0) + (5.0 if j <= 10.0 else 0.0)
    if is_good and (
        "右侧趋势低吸" in str(u.get("st_signal") or "")
        or (str(u.get("top_pattern_sig") or "") == "偏多" and b20 < 10.0)
    ):
        return sc * 0.45 + up_val * 0.25 + bt_bonus + 5.0
    return None


def _hz_action_score(u: Dict[str, Any], px: float) -> Optional[float]:
    """三视角可买区：A 级且现价已到该周期计划买点，返回达标周期的最高分。"""
    if px <= 0:
        return None
    best: Optional[float] = None
    for hz in ("short", "mid", "long"):
        if str(u.get(f"h_{hz}_grade") or "") != "A":
            continue
        score = _num_or_none(u.get(f"h_{hz}_score"))
        if score is None:
            continue
        label = str(u.get(f"h_{hz}_label") or "")
        plan = str(u.get(f"h_{hz}_plan") or "")
        if hz == "long":
            ok = ("可分批建仓" in plan) and ("长期配置" in label or "长期配置" in plan or "合理中枢" in plan)
        else:
            ceil = _parse_pullback_ceiling(plan)
            ok = ceil is not None and px <= ceil * 1.005
        if ok:
            best = score if best is None else max(best, score)
    return best


def _report_extras(root: Path, code: str, report_file: Any) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """从最新研报 JSON 读取财务安全度、Piotroski F 分数与估值性价比；缺失返回 None。"""
    roots = [Path(root) / "reports", Path(root) / "docs" / "reports"]
    p: Optional[Path] = None
    fname = str(report_file).replace(".html", ".json") if report_file else ""
    if fname:
        for d in roots:
            cand = d / fname
            if cand.exists():
                p = cand
                break
    if p is None:
        for d in roots:
            matches = sorted(d.glob(f"{code}_A_*.json")) if d.exists() else []
            if matches:
                p = matches[-1]
                break
    if p is None:
        return None, None, None
    doc = _load_json(p, {}) or {}
    safety = None
    valuation_score = None
    if isinstance(doc.get("pillar_scores"), dict):
        ps = doc.get("pillar_scores") or {}
        safety = _num_or_none(ps.get("财务安全度"))
        valuation_score = _num_or_none(ps.get("估值性价比"))
    f_score = None
    if isinstance(doc.get("fundamental"), dict):
        f_score = _num_or_none((doc.get("fundamental") or {}).get("piotroski_f_score"))
    return safety, f_score, valuation_score


def load_universe(root: Path) -> Dict[str, Dict[str, Any]]:
    """读取 docs/manifest.json 的 A 股池，剔除 ST / 退市整理股，并保留行研/红利/评分字段。"""
    manifest = _load_json(Path(root) / "docs" / "manifest.json", {}) or {}
    out: Dict[str, Dict[str, Any]] = {}
    for s in manifest.get("stocks") or []:
        if s.get("market") != "A":
            continue
        code = str(s.get("symbol") or "").zfill(6)
        name = str(s.get("name") or code)
        if not code.isdigit() or len(code) != 6:
            continue
        if "ST" in name.upper() or "退" in name:
            continue
        hs = s.get("h_short") or {}
        hm = s.get("h_mid") or {}
        hl = s.get("h_long") or {}
        hs_score = _num_or_none(hs.get("score") if isinstance(hs, dict) else None)
        hm_score = _num_or_none(hm.get("score") if isinstance(hm, dict) else None)
        hl_score = _num_or_none(hl.get("score") if isinstance(hl, dict) else None)
        overall = _num_or_none(s.get("overall_score"))
        research_score = None
        if hl_score is not None and hm_score is not None and overall is not None:
            research_score = round(0.40 * hl_score + 0.35 * hm_score + 0.25 * overall, 2)
        div_y = _num_or_none(s.get("dividend_yield_pct"))
        roe = _num_or_none(s.get("roe_pct"))
        pe = _num_or_none(s.get("pe_ttm"))
        pb = _num_or_none(s.get("pb"))
        dividend_score = None
        if div_y is not None and roe is not None and pe is not None and div_y >= 2.0 and roe >= 8.0 and 0 < pe < 30:
            dividend_score = round(div_y * 0.5 + roe * 0.3 + (100.0 / pe) * 0.2, 2)
        rating = str(s.get("rating") or "")
        safety_score, f_score, valuation_score = _report_extras(Path(root), code, s.get("report_file"))
        out[code] = {
            "code": code,
            "name": name,
            "sector_name": str(s.get("sector_name") or s.get("industry") or ""),
            "industry": str(s.get("industry") or ""),
            "report_href": str(s.get("report_href") or ""),
            "score": overall,
            "overall_score": overall,
            "rating": rating,
            "h_short_score": hs_score,
            "h_mid_score": hm_score,
            "h_long_score": hl_score,
            "h_short_grade": str(hs.get("grade") or "") if isinstance(hs, dict) else "",
            "h_mid_grade": str(hm.get("grade") or "") if isinstance(hm, dict) else "",
            "h_long_grade": str(hl.get("grade") or "") if isinstance(hl, dict) else "",
            "h_short_label": str(hs.get("label") or "") if isinstance(hs, dict) else "",
            "h_mid_label": str(hm.get("label") or "") if isinstance(hm, dict) else "",
            "h_long_label": str(hl.get("label") or "") if isinstance(hl, dict) else "",
            "h_short_plan": str(hs.get("plan") or "") if isinstance(hs, dict) else "",
            "h_mid_plan": str(hm.get("plan") or "") if isinstance(hm, dict) else "",
            "h_long_plan": str(hl.get("plan") or "") if isinstance(hl, dict) else "",
            # 首页「今日精选买入 / 今日最强」同口径字段
            "price": _num_or_none(s.get("price")),
            "buy_high": _num_or_none(s.get("buy_high")),
            "buy_low": _num_or_none(s.get("buy_low")),
            "stop_loss_price": _num_or_none(s.get("stop_loss_price")),
            "st_stop": _num_or_none(s.get("st_stop")),
            "st_tp": _num_or_none(s.get("st_tp")),
            "upside_pct": _num_or_none(s.get("upside_pct")),
            "bt_win_10d": _num_or_none(s.get("bt_win_10d")),
            "kdj_j": _num_or_none(s.get("kdj_j")),
            "st_signal": str(s.get("st_signal") or ""),
            "top_pattern_sig": str(s.get("top_pattern_sig") or ""),
            "research_score": research_score,
            "research_eligible": bool(research_score is not None and rating in ("强烈推荐", "建议买入", "逢低关注")),
            "dividend_yield_pct": div_y,
            "roe_pct": roe,
            "pe_ttm": pe,
            "pb": pb,
            "rsi14": _num_or_none(s.get("rsi14")),
            "bias20_pct": _num_or_none(s.get("bias20_pct")),
            "volume_ratio_5d": _num_or_none(s.get("volume_ratio_5d")),
            "market_cap_yi": _num_or_none(s.get("market_cap_yi")),
            "lhb_times_15d": _num_or_none(s.get("lhb_times_15d")),
            "lhb_net_buy_yi": _num_or_none(s.get("lhb_net_buy_yi")),
            "safety_score": safety_score,
            "valuation_score": valuation_score,
            "f_score": f_score,
            "dividend_score": dividend_score,
            "dividend_eligible": bool(dividend_score is not None),
        }
    return out


FINANCIAL_COVERAGE_FIELDS: Dict[str, Tuple[str, ...]] = {
    "lib_quality_value": ("roe_pct", "pe_ttm", "pb"),
    "lib_graham": ("pe_ttm", "pb"),
    "lib_dividend": ("dividend_yield_pct",),
    "lib_piotroski": ("f_score", "roe_pct"),
    "lib_small_cap": ("roe_pct", "pe_ttm", "market_cap_yi"),
    "opt_return_top10": ("safety_score",),
    "opt_win_top20": ("safety_score",),
    "opt_long_top30": ("safety_score",),
    "capital_3000w": ("safety_score",),
    "research_picks": ("h_long_score", "h_mid_score", "overall_score"),
    "dividend_value": ("dividend_yield_pct", "roe_pct", "pe_ttm"),
}


def build_financial_coverage(universe: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """统计财务类策略的字段覆盖率和缺失弃权数量；缺失不再按 0 分参与排序。"""
    total = len(universe)
    out: Dict[str, Dict[str, Any]] = {}
    for sid, fields in FINANCIAL_COVERAGE_FIELDS.items():
        missing_by_field = {f: 0 for f in fields}
        complete = 0
        for item in universe.values():
            missing = []
            for f in fields:
                if _num_or_none(item.get(f)) is None:
                    missing.append(f)
            if missing:
                for f in missing:
                    missing_by_field[f] += 1
            else:
                complete += 1
        missing_n = total - complete
        out[sid] = {
            "required_fields": list(fields),
            "total": int(total),
            "complete": int(complete),
            "missing": int(missing_n),
            "abstained": int(missing_n),
            "coverage_pct": round((complete / total * 100.0) if total else 0.0, 1),
            "missing_by_field": missing_by_field,
            "rule": "任一必需财务字段缺失即弃权，不按 0 分参与排序",
        }
    return out


_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36"
_TL = threading.local()


def _session() -> requests.Session:
    s = getattr(_TL, "session", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": _UA, "Connection": "close"})
        _TL.session = s
    return s


def fetch_tencent_qfq(code: str, start_date: str = FETCH_START, end_date: Optional[str] = None) -> List[Dict[str, Any]]:
    """腾讯证券前复权日线（newfqkline 接口）。返回 [{date,open,close,high,low,volume}]。"""
    sym = _tx_symbol(code)
    end_date = end_date or datetime.now().strftime("%Y-%m-%d")
    start_year = int(start_date[:4])
    end_year = int(end_date[:4]) + 1
    params = {
        "_var": f"kline_dayqfq{start_year}",
        "param": f"{sym},day,{start_date},{end_year}-12-31,640,qfq",
        "r": "0.8205512681390605",
    }
    last_err: Optional[Exception] = None
    for attempt in range(3):
        try:
            r = _session().get(
                "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get",
                params=params,
                timeout=12,
            )
            text = r.text or ""
            pos = text.find("={")
            if pos < 0:
                raise ValueError("bad response")
            payload = json.loads(text[pos + 1 :])
            data = ((payload or {}).get("data") or {}).get(sym) or {}
            arr = data.get("qfqday") or data.get("day") or data.get("hfqday") or []
            rows: List[Dict[str, Any]] = []
            for row in arr:
                if not isinstance(row, (list, tuple)) or len(row) < 6:
                    continue
                d = str(row[0])
                if d < start_date or d > end_date:
                    continue
                try:
                    op, cl, hi, lo = float(row[1]), float(row[2]), float(row[3]), float(row[4])
                    vol = float(row[5]) * 100.0
                except Exception:
                    continue
                if op <= 0 or cl <= 0 or hi <= 0 or lo <= 0:
                    continue
                rows.append(
                    {
                        "date": d,
                        "open": round(op, 4),
                        "close": round(cl, 4),
                        "high": round(hi, 4),
                        "low": round(lo, 4),
                        "volume": vol,
                    }
                )
            rows.sort(key=lambda x: x["date"])
            return rows
        except Exception as exc:  # 网络抖动重试
            last_err = exc
            time.sleep(0.4 * (attempt + 1))
    if last_err:
        return []
    return []


def _cache_dir(root: Path) -> Path:
    return Path(root) / CACHE_SUBDIR


def ensure_price_cache(root: Path, refresh: bool = False) -> Tuple[Dict[str, List[Dict[str, Any]]], Dict[str, Any]]:
    """加载/更新行情缓存。refresh=False 只读本地；refresh=True 重新抓取全池。"""
    root = Path(root)
    cdir = _cache_dir(root)
    kpath = cdir / "kline.pkl"
    mpath = cdir / "meta.json"
    if not refresh:
        if not kpath.exists():
            raise FileNotFoundError("paper kline cache missing")
        try:
            data = pickle.loads(kpath.read_bytes())
        except Exception as exc:
            raise RuntimeError(f"paper kline cache unreadable: {exc}")
        meta = _load_json(mpath, {}) or {}
        return data or {}, meta

    old: Dict[str, List[Dict[str, Any]]] = {}
    old_meta: Dict[str, Any] = {}
    if kpath.exists():
        try:
            old = pickle.loads(kpath.read_bytes()) or {}
            old_meta = _load_json(mpath, {}) or {}
        except Exception:
            old = {}
            old_meta = {}

    universe = load_universe(root)
    lhb_doc = load_lhb_signals(root)
    lhb_codes = {str(r.get("code") or "").zfill(6) for rows in (lhb_doc.get("days") or {}).values() for r in (rows or [])}
    lhb_codes = {c for c in lhb_codes if c.isdigit() and len(c) == 6}
    codes = sorted(set(universe.keys()) | {BENCHMARK_CODE} | lhb_codes)
    today = datetime.now().strftime("%Y-%m-%d")
    result: Dict[str, List[Dict[str, Any]]] = {}
    failed: List[str] = []
    print(f"[paper] 拉取 {len(codes)} 只标的（A股池 {len(universe)} + 龙虎榜信号扩展 {len(lhb_codes)}）前复权日线（{FETCH_START} ~ {today}）...")
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(fetch_tencent_qfq, c, FETCH_START, today): c for c in codes}
        done = 0
        for fut in as_completed(futs):
            c = futs[fut]
            done += 1
            try:
                rows = fut.result()
            except Exception:
                rows = []
            if rows:
                result[c] = rows
            else:
                failed.append(c)
            if done % 100 == 0:
                print(f"[paper] 已抓取 {done}/{len(codes)}，成功 {len(result)}")
    # 失败但旧缓存里有的，沿用旧数据
    for c in failed:
        if c in old:
            result[c] = old[c]
    if len(result) < max(10, int(len(codes) * 0.5)) and old:
        print("[paper] 本次抓取成功率过低，沿用旧缓存")
        return old, old_meta
    all_dates = [r["date"] for rows in result.values() for r in rows]
    end = max(all_dates) if all_dates else today
    meta = {
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "start": FETCH_START,
        "end": end,
        "codes": len(result),
        "failed": len(failed),
        "benchmark": BENCHMARK_CODE,
        "source": "腾讯证券前复权日线",
    }
    cdir.mkdir(parents=True, exist_ok=True)
    tmp = kpath.with_suffix(".pkl.tmp")
    tmp.write_bytes(pickle.dumps(result, protocol=4))
    tmp.replace(kpath)
    _atomic_write_json(mpath, meta)
    print(f"[paper] 行情更新完成：{len(result)} 只，最新 {end}，失败 {len(failed)}，耗时 {time.time() - t0:.1f}s")
    return result, meta


# ---------------------------------------------------------------------------
# 市场上下文与因子
# ---------------------------------------------------------------------------


class MarketContext:
    def __init__(
        self,
        data: Dict[str, List[Dict[str, Any]]],
        universe: Dict[str, Dict[str, Any]],
        meta: Dict[str, Any],
        lhb_signals: Optional[Dict[str, Any]] = None,
        start_date: Optional[str] = None,
    ):
        self.universe = universe
        self.meta = meta
        self.lhb_signals = lhb_signals or {"days": {}, "latest": []}
        self.start_date = str(start_date or FETCH_START)
        extra_codes = {
            str(r.get("code") or "").zfill(6)
            for rows in (self.lhb_signals.get("days") or {}).values()
            for r in (rows or [])
        }
        wanted = set(universe.keys()) | {BENCHMARK_CODE} | {c for c in extra_codes if c.isdigit() and len(c) == 6}
        codes_all = sorted(c for c in wanted if c in data and data.get(c))
        rows_by: Dict[str, pd.DataFrame] = {}
        for c in codes_all:
            rows = data.get(c) or []
            if not rows:
                continue
            df = pd.DataFrame(rows)
            df = df.drop_duplicates("date", keep="last").set_index("date").sort_index()
            rows_by[c] = df
        if not rows_by:
            raise RuntimeError("行情缓存为空")
        dates = sorted({d for df in rows_by.values() for d in df.index})
        dates = [d for d in dates if d >= self.start_date]
        self.dates: List[str] = dates
        self.date_to_i = {d: i for i, d in enumerate(dates)}
        self.codes: List[str] = [c for c in universe if c in rows_by]
        cols = [c for c in sorted(rows_by.keys()) if c != BENCHMARK_CODE]
        if BENCHMARK_CODE in rows_by:
            cols.append(BENCHMARK_CODE)
        self.quote_codes: List[str] = cols

        def _mat(field: str) -> pd.DataFrame:
            ser = {}
            for c in cols:
                df = rows_by[c]
                if field in df.columns:
                    s = df[field].reindex(dates)
                    s.index = dates
                    ser[c] = pd.to_numeric(s, errors="coerce")
            return pd.DataFrame(ser, index=dates)

        self.open = _mat("open")
        self.close_raw = _mat("close")
        self.high = _mat("high")
        self.low = _mat("low")
        self.volume = _mat("volume")
        self.close = self.close_raw.ffill()
        self.prev_close = self.close.shift(1)

        # 价量因子（全部使用截至当日的收盘价与成交量，无未来数据）
        # 波动率必须使用真实交易日收益（close_raw）而非 ffill 填充价，避免停牌期间收益=0 污染低波策略！
        ret1_raw = self.close_raw.pct_change(fill_method=None)
        ret1_raw = ret1_raw.where(self.volume > 0)
        self.mom20 = self.close.pct_change(20, fill_method=None)
        self.mom60 = self.close.pct_change(60, fill_method=None)
        self.mom120 = self.close.pct_change(120, fill_method=None)
        self.vol20 = ret1_raw.rolling(20, min_periods=15).std()
        self.vol60 = ret1_raw.rolling(60, min_periods=45).std()
        self.vol120 = ret1_raw.rolling(120, min_periods=90).std()
        # 近 20 日实际有成交交易天数、20 日均成交额（元）与近 5 日最差单日跌幅，防停牌/小流动性/闪崩飞刀陷阱
        self.active20 = ((self.close_raw.notna()) & (self.volume > 0)).rolling(20, min_periods=1).sum()
        self.adv20 = (self.close_raw * self.volume).rolling(20, min_periods=5).mean()
        self.min_ret5 = ret1_raw.rolling(5, min_periods=1).min()
        self.ma20 = self.close.rolling(20, min_periods=20).mean()
        self.ma60 = self.close.rolling(60, min_periods=60).mean()
        self.ma120 = self.close.rolling(120, min_periods=120).mean()
        prior_high20 = self.close.shift(1).rolling(20, min_periods=20).max()
        self.breakout20 = self.close / prior_high20 - 1.0
        v5 = self.volume.rolling(5, min_periods=5).mean()
        v20 = self.volume.rolling(20, min_periods=20).mean()
        self.vol_ratio = v5 / v20
        self.bar_count = self.close_raw.notna().cumsum()

        # RSI(14)：Wilder 平滑（开源策略常用口径）
        delta = self.close.diff()
        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)
        avg_gain = gain.ewm(alpha=1.0 / 14.0, adjust=False, min_periods=14).mean()
        avg_loss = loss.ewm(alpha=1.0 / 14.0, adjust=False, min_periods=14).mean()
        rs = avg_gain / avg_loss.replace(0.0, np.nan)
        self.rsi14 = 100.0 - 100.0 / (1.0 + rs)
        self.rsi14 = self.rsi14.where(~((avg_loss <= 0) & (avg_gain > 0)), 100.0)
        std20 = self.close.rolling(20, min_periods=20).std()
        self.boll_lower = self.ma20 - 2.0 * std20

        # RSRS：18 日 high/low 回归斜率 × R²（右偏修正），再做 120 日 z-score 标准化
        low = self.low
        high = self.high
        m_low = low.rolling(18, min_periods=18).mean()
        m_high = high.rolling(18, min_periods=18).mean()
        cov_hl = (high * low).rolling(18, min_periods=18).mean() - m_high * m_low
        var_l = (low * low).rolling(18, min_periods=18).mean() - m_low * m_low
        var_h = (high * high).rolling(18, min_periods=18).mean() - m_high * m_high
        beta = cov_hl / var_l.replace(0.0, np.nan)
        r2 = (cov_hl * cov_hl) / (var_l * var_h).replace(0.0, np.nan)
        r2 = r2.clip(lower=0.0, upper=1.0)
        b_mean = beta.rolling(120, min_periods=120).mean()
        b_std = beta.rolling(120, min_periods=120).std().replace(0.0, np.nan)
        self.rsrs = ((beta - b_mean) / b_std) * r2 * beta.clip(lower=0.0, upper=3.0)
        # 跳过近 5 日的 60 日稳健动量（规避 A 股 5 日短期反转噪音）
        self.mom60_skip5 = self.close.shift(5) / self.close.shift(60) - 1.0

        # 行研池：每个行业按行研综合分取前 2 家（长期/中期/综合加权）
        self.sector_map: Dict[str, str] = {}
        sector_rows: Dict[str, List[Tuple[float, str]]] = {}
        self.research_scores: Dict[str, float] = {}
        self.dividend_scores: Dict[str, float] = {}
        for code, u in universe.items():
            sec = str(u.get("sector_name") or "").strip() or "未分类"
            self.sector_map[code] = sec
            rs = _num_or_none(u.get("research_score"))
            if rs is not None and u.get("research_eligible") and code in rows_by:
                self.research_scores[code] = rs
                sector_rows.setdefault(sec, []).append((rs, code))
            ds = _num_or_none(u.get("dividend_score"))
            if ds is not None and u.get("dividend_eligible") and code in rows_by:
                self.dividend_scores[code] = ds
        self.research_pool: set = set()
        for sec, items in sector_rows.items():
            items.sort(key=lambda x: (-x[0], x[1]))
            for _, code in items[:2]:
                self.research_pool.add(code)
        self.dividend_pool: set = set(self.dividend_scores.keys())

        self.has_bench = BENCHMARK_CODE in self.close.columns
        if self.has_bench:
            bc = self.close[BENCHMARK_CODE]
            self.bench_close = bc
            self.bench_ma20 = bc.rolling(20, min_periods=20).mean()
            self.bench_ma60 = bc.rolling(60, min_periods=60).mean()
            self.bench_ma120 = bc.rolling(120, min_periods=120).mean()
        else:
            self.bench_close = pd.Series(dtype=float)
            self.bench_ma20 = self.bench_ma60 = self.bench_ma120 = pd.Series(dtype=float)

    def date_index(self, date: str) -> Optional[int]:
        return self.date_to_i.get(date)

    def latest_index(self) -> int:
        return len(self.dates) - 1

    def close_at(self, i: int, code: str) -> float:
        if code not in self.close.columns:
            return 0.0
        try:
            v = self.close.iat[i, self.close.columns.get_loc(code)]
            return _safe_float(v, 0.0)
        except Exception:
            return 0.0

    def open_at(self, i: int, code: str) -> float:
        if code not in self.open.columns:
            return 0.0
        try:
            v = self.open.iat[i, self.open.columns.get_loc(code)]
            return _safe_float(v, 0.0)
        except Exception:
            return 0.0


def _clean_num(series: pd.Series) -> pd.Series:
    out = pd.to_numeric(series, errors="coerce")
    return out.replace([np.inf, -np.inf], np.nan)


def select_candidates(ctx: MarketContext, strategy: Dict[str, Any], i: int) -> Tuple[pd.DataFrame, int, bool]:
    """在截至第 i 个交易日收盘时选股。返回 (候选表, 本日最多持仓数, 大盘是否正常)。"""
    codes = [c for c in ctx.codes if c in ctx.close.columns]
    empty = pd.DataFrame(columns=["code", "score", "close"])
    if not codes:
        return empty, 0, True

    close_i = ctx.close.iloc[i].reindex(codes)
    raw_close_i = ctx.close_raw.iloc[i].reindex(codes)
    open_i = ctx.open.iloc[i].reindex(codes)
    vol_i = ctx.volume.iloc[i].reindex(codes)
    valid = (
        raw_close_i.notna()
        & (raw_close_i > 0)
        & open_i.notna()
        & (open_i > 0)
        & vol_i.notna()
        & (vol_i > 0)
        & close_i.notna()
        & (close_i > 0)
    )

    bench_ok = True
    bma_key = str(strategy.get("bench_ma") or "")
    if ctx.has_bench and bma_key:
        bma = getattr(ctx, f"bench_{bma_key}", None)
        if bma is not None and len(bma) > i and pd.notna(ctx.bench_close.iloc[i]) and pd.notna(bma.iloc[i]):
            bench_ok = bool(ctx.bench_close.iloc[i] > bma.iloc[i])
    slots = int(strategy["slots_normal"] if bench_ok else strategy["slots_weak"])

    sid = strategy["id"]
    if sid == "sector_rotation":
        mom = _clean_num(ctx.mom20.iloc[i].reindex(codes))
        ma = _clean_num(ctx.ma20.iloc[i].reindex(codes))
        sectors = pd.Series([ctx.sector_map.get(c, "未分类") for c in codes], index=codes, dtype=object)
        tmp = pd.DataFrame(
            {
                "code": codes,
                "sector": sectors.values,
                "mom": mom.values,
                "close": close_i.values,
                "ma": ma.values,
                "valid": valid.values,
            }
        ).set_index("code")
        tmp = tmp[tmp["valid"] & tmp["mom"].notna() & np.isfinite(tmp["mom"].astype(float))]
        if tmp.empty:
            return empty, slots, bench_ok
        sec_mom = tmp.groupby("sector")["mom"].mean()
        top_secs = sec_mom[sec_mom > 0].nlargest(2)
        picks: List[Dict[str, Any]] = []
        for secname, sm in top_secs.items():
            g = tmp[
                (tmp["sector"] == secname)
                & (tmp["mom"] > 0)
                & tmp["ma"].notna()
                & (tmp["close"] > tmp["ma"])
            ].sort_values("mom", ascending=False).head(2)
            for code, row in g.iterrows():
                picks.append(
                    {
                        "code": code,
                        "score": round(0.5 * float(sm) + 0.5 * float(row["mom"]), 6),
                        "close": float(row["close"]),
                    }
                )
        cand = pd.DataFrame(picks, columns=["code", "score", "close"])
        if not cand.empty:
            cand = cand.sort_values(["score", "code"], ascending=[False, True]).reset_index(drop=True)
        return cand, slots, bench_ok

    bc = ctx.bar_count.iloc[i].reindex(codes)
    if sid == "short_momentum":
        mom = _clean_num(ctx.mom20.iloc[i].reindex(codes))
        ma = _clean_num(ctx.ma20.iloc[i].reindex(codes))
        score = mom
        mask = valid & score.notna() & (score > 0) & ma.notna() & (close_i > ma)
    elif sid == "mid_multifactor":
        mom = _clean_num(ctx.mom60_skip5.iloc[i].reindex(codes))
        v60 = _clean_num(ctx.vol60.iloc[i].reindex(codes))
        brk = _clean_num(ctx.breakout20.iloc[i].reindex(codes))
        vr = _clean_num(ctx.vol_ratio.iloc[i].reindex(codes)).clip(lower=0, upper=10)
        ma20 = _clean_num(ctx.ma20.iloc[i].reindex(codes))
        ma = _clean_num(ctx.ma60.iloc[i].reindex(codes))
        act20 = _clean_num(ctx.active20.iloc[i].reindex(codes))
        bias20 = close_i / ma20 - 1.0
        score = (
            mom.rank(pct=True) * 0.35
            + (-v60).rank(pct=True) * 0.30
            + brk.rank(pct=True) * 0.20
            + vr.rank(pct=True) * 0.15
        )
        # 剔除 BIAS20 > 12% 短线过热股、近 20 日停牌股、近 5 日单日暴跌股与低流动性小票
        adv_min = float(strategy.get("adv_min") or 0.0)
        adv_ok = (_clean_num(ctx.adv20.iloc[i].reindex(codes)) >= adv_min) if (adv_min > 0 and hasattr(ctx, "adv20")) else True
        no_crash = (_clean_num(ctx.min_ret5.iloc[i].reindex(codes)) > -0.095) if hasattr(ctx, "min_ret5") else True
        mask = (
            valid & score.notna() & (mom > 0) & ma.notna() & (close_i > ma)
            & bias20.notna() & (bias20 <= 0.12) & (act20 >= 18) & (bc >= 121)
            & adv_ok & no_crash
        )
    elif sid == "long_lowvol":
        v120 = _clean_num(ctx.vol120.iloc[i].reindex(codes))
        mom = _clean_num(ctx.mom120.iloc[i].reindex(codes))
        ma = _clean_num(ctx.ma120.iloc[i].reindex(codes))
        act20 = _clean_num(ctx.active20.iloc[i].reindex(codes))
        stability = _clean_num(close_i / ma)
        score = (
            (-v120).rank(pct=True) * 0.45
            + mom.rank(pct=True) * 0.30
            + stability.rank(pct=True) * 0.25
        )
        # 剔除近 20 日停牌超过 2 天的复牌股、近 5 日暴跌股与低流动性标的
        adv_min = float(strategy.get("adv_min") or 0.0)
        adv_ok = (_clean_num(ctx.adv20.iloc[i].reindex(codes)) >= adv_min) if (adv_min > 0 and hasattr(ctx, "adv20")) else True
        no_crash = (_clean_num(ctx.min_ret5.iloc[i].reindex(codes)) > -0.095) if hasattr(ctx, "min_ret5") else True
        mask = valid & score.notna() & (mom > 0) & ma.notna() & (close_i > ma) & (bc >= 130) & (act20 >= 18) & adv_ok & no_crash
    elif sid == "rsrs_trend":
        rsrs = _clean_num(ctx.rsrs.iloc[i].reindex(codes))
        mom = _clean_num(ctx.mom20.iloc[i].reindex(codes))
        ma = _clean_num(ctx.ma20.iloc[i].reindex(codes))
        score = rsrs
        mask = valid & score.notna() & (mom > 0) & ma.notna() & (close_i > ma) & (bc >= 138)
    elif sid == "turtle_breakout":
        brk = _clean_num(ctx.breakout20.iloc[i].reindex(codes))
        mom = _clean_num(ctx.mom20.iloc[i].reindex(codes))
        vr = _clean_num(ctx.vol_ratio.iloc[i].reindex(codes)).clip(lower=0, upper=10)
        ma = _clean_num(ctx.ma60.iloc[i].reindex(codes))
        score = brk.rank(pct=True) * 0.50 + mom.rank(pct=True) * 0.30 + vr.rank(pct=True) * 0.20
        mask = valid & score.notna() & (brk >= 0) & (mom > 0) & ma.notna() & (close_i > ma) & (bc >= 61)
    elif sid == "rsi_reversion":
        rsi = _clean_num(ctx.rsi14.iloc[i].reindex(codes))
        boll_l = _clean_num(ctx.boll_lower.iloc[i].reindex(codes))
        ma120 = _clean_num(ctx.ma120.iloc[i].reindex(codes))
        mom120 = _clean_num(ctx.mom120.iloc[i].reindex(codes))
        score = 35.0 - rsi
        # 修复不等号：必须收盘价接近或跌破布林下轨（<= boll_l * 1.01），同时处于 120 日长趋势上方
        mask = (
            valid
            & rsi.notna()
            & (rsi <= 35.0)
            & boll_l.notna()
            & (close_i <= boll_l * 1.01)
            & ma120.notna()
            & (close_i > ma120)
            & mom120.notna()
            & (mom120 > 0)
            & (bc >= 130)
        )
    elif sid == "research_picks":
        score = pd.Series(ctx.research_scores, dtype=float).reindex(codes)
        ma = _clean_num(ctx.ma60.iloc[i].reindex(codes))
        mom = _clean_num(ctx.mom60.iloc[i].reindex(codes))
        in_pool = pd.Series([c in ctx.research_pool for c in codes], index=codes)
        mask = valid & score.notna() & in_pool & (mom > 0) & ma.notna() & (close_i > ma) & (bc >= 61)
    elif sid == "dividend_value":
        score = pd.Series(ctx.dividend_scores, dtype=float).reindex(codes)
        ma = _clean_num(ctx.ma60.iloc[i].reindex(codes))
        mom = _clean_num(ctx.mom60.iloc[i].reindex(codes))
        in_pool = pd.Series([c in ctx.dividend_pool for c in codes], index=codes)
        mask = valid & score.notna() & in_pool & (mom > 0) & ma.notna() & (close_i > ma) & (bc >= 61)
    elif sid == "lib_sector_rotation":
        mom60 = _clean_num(ctx.mom60.iloc[i].reindex(codes))
        sectors = pd.Series([ctx.sector_map.get(c, "未分类") for c in codes], index=codes, dtype=object)
        tmp = pd.DataFrame({"sector": sectors.values, "mom": mom60.values, "valid": valid.values}, index=codes)
        tmp = tmp[tmp["valid"] & tmp["mom"].notna()]
        if tmp.empty:
            return empty, slots, bench_ok
        sec_mom = tmp.groupby("sector")["mom"].mean()
        top_sec = str(sec_mom.idxmax())
        score = _clean_num(pd.Series([ctx.universe.get(c, {}).get("overall_score") for c in codes], index=codes, dtype=float))
        in_sec = sectors == top_sec
        mask = valid & in_sec & score.notna()
    elif sid == "lib_momentum":
        score = _clean_num(ctx.mom60.iloc[i].reindex(codes))
        mask = valid & score.notna()
    elif sid == "lib_reversal":
        mom20 = _clean_num(ctx.mom20.iloc[i].reindex(codes))
        score = -mom20
        mask = valid & mom20.notna()
    elif sid == "lib_lowvol":
        vol60 = _clean_num(ctx.vol60.iloc[i].reindex(codes))
        act20 = _clean_num(ctx.active20.iloc[i].reindex(codes))
        score = -vol60
        mask = valid & vol60.notna() & (act20 >= 18)
    elif sid == "lib_breakout":
        brk = _clean_num(ctx.breakout20.iloc[i].reindex(codes))
        score = brk
        mask = valid & brk.notna()
    elif sid == "lib_ma_dev":
        # 对齐 library.py 口径：温和站上 MA20 约 +4% 最优，拒绝 >12% 高位追涨
        ma20 = _clean_num(ctx.ma20.iloc[i].reindex(codes))
        bias = close_i / ma20 - 1.0
        score = -(bias - 0.04).abs()
        mask = valid & ma20.notna() & bias.notna() & (bias > 0.0) & (bias <= 0.12)
    elif sid == "lib_combo3":
        mom = _clean_num(ctx.mom60_skip5.iloc[i].reindex(codes))
        vol60 = _clean_num(ctx.vol60.iloc[i].reindex(codes))
        brk = _clean_num(ctx.breakout20.iloc[i].reindex(codes))
        ma20 = _clean_num(ctx.ma20.iloc[i].reindex(codes))
        act20 = _clean_num(ctx.active20.iloc[i].reindex(codes))
        bias20 = close_i / ma20 - 1.0
        adv_min = float(strategy.get("adv_min") or 0.0)
        adv_ok = (_clean_num(ctx.adv20.iloc[i].reindex(codes)) >= adv_min) if (adv_min > 0 and hasattr(ctx, "adv20")) else True
        no_crash = (_clean_num(ctx.min_ret5.iloc[i].reindex(codes)) > -0.095) if hasattr(ctx, "min_ret5") else True
        score = mom.rank(pct=True) + (-vol60).rank(pct=True) + brk.rank(pct=True)
        mask = (
            valid & mom.notna() & vol60.notna() & brk.notna()
            & (act20 >= 18) & bias20.notna() & (bias20 <= 0.12)
            & adv_ok & no_crash
        )
    elif sid in (
        "lib_quality_value", "lib_graham", "lib_dividend", "lib_piotroski",
        "lib_oversold", "lib_volume_price", "lib_small_cap", "lib_lhb_chase",
        "hz_short", "hz_mid", "hz_long", "home_today_buy", "hz_action_buy",
        "opt_return_top10", "opt_win_top20", "opt_long_top30",
        "capital_3000w",
    ):
        def _u(field: str) -> pd.Series:
            return _clean_num(pd.Series([ctx.universe.get(c, {}).get(field) for c in codes], index=codes, dtype=float))

        if sid == "lib_quality_value":
            roe, pe, pb = _u("roe_pct"), _u("pe_ttm"), _u("pb")
            score = roe / pe
            mask = valid & roe.notna() & pe.notna() & pb.notna() & (roe >= 12.0) & (pe > 0) & (pe <= 20.0) & (pb > 0) & (pb <= 3.0)
        elif sid == "lib_graham":
            pe, pb = _u("pe_ttm"), _u("pb")
            g = pe * pb
            score = -g
            mask = valid & pe.notna() & pb.notna() & (pe > 0) & (pb > 0) & (g > 0) & (g <= 22.5)
        elif sid == "lib_dividend":
            dy = _u("dividend_yield_pct")
            score = dy
            mask = valid & dy.notna() & (dy >= 4.0)
        elif sid == "lib_piotroski":
            f, roe = _u("f_score"), _u("roe_pct")
            # 财务字段缺失按弃权处理，不再把缺失 ROE 当成 0 分
            score = f + roe * 0.01
            mask = valid & f.notna() & roe.notna() & (f >= 7.0)
        elif sid == "lib_oversold":
            rsi, bias = _u("rsi14"), _u("bias20_pct")
            score = -bias
            mask = valid & rsi.notna() & bias.notna() & (rsi <= 35.0) & (bias <= -8.0)
        elif sid == "lib_volume_price":
            vr = _u("volume_ratio_5d")
            mom20 = _clean_num(ctx.mom20.iloc[i].reindex(codes))
            score = vr
            mask = valid & vr.notna() & (vr >= 1.8) & mom20.notna() & (mom20 > 0)
        elif sid == "lib_small_cap":
            roe, pe, cap = _u("roe_pct"), _u("pe_ttm"), _u("market_cap_yi")
            score = -cap
            mask = valid & roe.notna() & pe.notna() & cap.notna() & (roe > 0) & (pe > 0) & (cap > 0)
        elif sid == "lib_lhb_chase":
            times, netbuy = _u("lhb_times_15d"), _u("lhb_net_buy_yi")
            score = netbuy
            mask = valid & times.notna() & netbuy.notna() & (times > 0) & (netbuy > 0)
        elif sid == "hz_short":
            score = _u("h_short_score")
            grade = pd.Series([str(ctx.universe.get(c, {}).get("h_short_grade") or "") for c in codes], index=codes, dtype=object)
            mask = valid & score.notna() & (grade == "A")
        elif sid == "hz_mid":
            score = _u("h_mid_score")
            grade = pd.Series([str(ctx.universe.get(c, {}).get("h_mid_grade") or "") for c in codes], index=codes, dtype=object)
            mask = valid & score.notna() & (grade == "A")
        elif sid == "hz_long":
            score = _u("h_long_score")
            grade = pd.Series([str(ctx.universe.get(c, {}).get("h_long_grade") or "") for c in codes], index=codes, dtype=object)
            mask = valid & score.notna() & (grade == "A")
        elif sid == "home_today_buy":
            vals = {}
            for c in codes:
                px = _safe_float(close_i.get(c), 0.0)
                vals[c] = _home_today_buy_conv(ctx.universe.get(c, {}), px)
            score = pd.Series(vals, dtype=float).reindex(codes)
            mask = valid & score.notna() & (score > 0)
        elif sid == "hz_action_buy":
            vals = {}
            for c in codes:
                px = _safe_float(close_i.get(c), 0.0)
                vals[c] = _hz_action_score(ctx.universe.get(c, {}), px)
            score = pd.Series(vals, dtype=float).reindex(codes)
            mask = valid & score.notna() & (score > 0)
        elif sid in ("opt_return_top10", "opt_win_top20", "opt_long_top30"):
            # 对齐实证正 IC 主因子（估值性价比 65% + 财务安全度 35%；若缺估值分则回退财务安全度）
            val_s = _u("valuation_score")
            saf_s = _u("safety_score")
            score = (val_s * 0.65 + saf_s * 0.35).where(val_s.notna() & saf_s.notna(), val_s.combine_first(saf_s))
            mask = valid & score.notna()
        else:  # capital_3000w
            score = _u("safety_score")
            codes4 = set(getattr(ctx, "capital_codes", []) or [])
            mask = valid & pd.Series([c in codes4 for c in codes], index=codes)
    else:
        return empty, slots, bench_ok

    df = pd.DataFrame({"code": codes, "score": pd.Series(score, index=codes).values, "close": close_i.values})
    df = df[mask.fillna(False).values & df["score"].notna()].copy()
    df = df.sort_values(["score", "code"], ascending=[False, True])
    return df, slots, bench_ok


# ---------------------------------------------------------------------------
# 模拟成交与账户
# ---------------------------------------------------------------------------


def _mark_equity(ctx: MarketContext, account: Dict[str, Any], i: int) -> float:
    total = float(account.get("cash") or 0.0)
    for code, pos in (account.get("positions") or {}).items():
        px = ctx.close_at(i, code)
        if px <= 0:
            px = _safe_float(pos.get("cost_price"), 0.0)
        total += float(pos.get("shares") or 0) * px
    return total


def _asset_weight(strategy: Dict[str, Any]) -> float:
    try:
        w = float(strategy.get("weight") or MAX_WEIGHT)
    except Exception:
        w = MAX_WEIGHT
    if w <= 0:
        w = MAX_WEIGHT
    # 允许策略显式配置单股上限（如 4 只均分 25%），但总硬上限不超过 30%
    cap = max(MAX_WEIGHT, min(0.30, float(strategy.get("weight") or MAX_WEIGHT)))
    return min(w, cap)


def _industry_bucket(meta: Dict[str, Any]) -> str:
    """把行业归到一级行业，用于控制单行业集中度（如 有色金属·工业金属 -> 有色金属）。"""
    raw = str(meta.get("industry") or meta.get("sector_name") or "").strip()
    if not raw:
        return "其他"
    for sep in ("·", "-", "/", "—"):
        if sep in raw:
            raw = raw.split(sep, 1)[0]
            break
    return raw.strip() or "其他"


def make_orders(
    ctx: MarketContext,
    account: Dict[str, Any],
    strategy: Dict[str, Any],
    i: int,
    universe: Dict[str, Dict[str, Any]],
    rebalance: bool,
    *,
    pending_codes: Optional[Dict[str, set[str]]] = None,
) -> List[Dict[str, Any]]:
    """在 T 日收盘后生成 T+1 开盘要执行的模拟委托。"""
    date = ctx.dates[i]
    positions: Dict[str, Dict[str, Any]] = account.get("positions") or {}
    pending_sells = (pending_codes or {}).get("SELL") or set()
    pending_buys = (pending_codes or {}).get("BUY") or set()
    equity = _mark_equity(ctx, account, i)
    stop_ratio = float(strategy["stop_loss"])
    use_tp1_half = bool(strategy.get("tp1_half_exit", False))
    stops: Dict[str, str] = {}
    partial_sells: Dict[str, Dict[str, Any]] = {}
    for code, pos in positions.items():
        if code in pending_sells:
            continue
        px = ctx.close_at(i, code)
        cost = _safe_float(pos.get("cost_price"), 0.0)
        # 追踪最高收盘价，启用移动止盈保护：盈利超 +15% 后若自高点回撤 >= max(stop_ratio, 0.10) 则锁定利润
        peak_px = max(_safe_float(pos.get("peak_price"), cost), cost, px)
        pos["peak_price"] = peak_px
        if px > 0 and cost > 0 and stop_ratio > 0:
            if px <= cost * (1.0 - stop_ratio):
                stops[code] = f"止损：收盘 {px:.2f} 跌破成本 {cost:.2f} 的 -{stop_ratio * 100:.0f}%"
            elif use_tp1_half:
                # TP1 半仓锁利模式：到 +1.2R 先卖一半；剩半仓保留原止损扛到 +2.5R（TP2）或调仓退出
                # 注意：不在下单前修改 pos["tp1_done"]，待真实成交后由 execute_orders 标记，避免跌停/停牌未成交导致永久跳过
                tp1_px = cost * (1.0 + 1.2 * stop_ratio)
                tp2_px = cost * (1.0 + 2.5 * stop_ratio)
                if px >= tp2_px:
                    stops[code] = f"TP2 止盈：收盘 {px:.2f} 达到成本 {cost:.2f} 的 +{2.5 * stop_ratio * 100:.1f}%"
                elif (not pos.get("tp1_done")) and px >= tp1_px and int(pos.get("shares") or 0) >= 200:
                    half_shares = (int(pos.get("shares") or 0) // 200) * 100
                    if half_shares >= 100:
                        partial_sells[code] = {
                            "side": "SELL",
                            "code": code,
                            "name": pos.get("name") or universe.get(code, {}).get("name") or code,
                            "shares": half_shares,
                            "tp1_partial": True,
                            "reason": f"TP1 半仓锁利：收盘 {px:.2f} 达到 +{1.2 * stop_ratio * 100:.1f}%",
                            "signal_date": date,
                            "price_hint": _r(px, 2),
                            "est_amount": _r(half_shares * px, 2),
                        }
            elif peak_px >= cost * 1.15:
                trail = max(stop_ratio, 0.10)
                if px <= peak_px * (1.0 - trail):
                    stops[code] = f"移动止盈：收盘 {px:.2f} 自高点 {peak_px:.2f} 回撤超 -{trail * 100:.0f}%"

    orders: List[Dict[str, Any]] = []
    if not rebalance:
        for code, order in partial_sells.items():
            if code not in stops:
                orders.append(order)
        for code, reason in stops.items():
            pos = positions[code]
            orders.append(
                {
                    "side": "SELL",
                    "code": code,
                    "name": pos.get("name") or universe.get(code, {}).get("name") or code,
                    "shares": int(pos.get("shares") or 0),
                    "reason": reason,
                    "signal_date": date,
                    "price_hint": _r(ctx.close_at(i, code), 2),
                    "est_amount": _r(float(pos.get("shares") or 0) * ctx.close_at(i, code), 2),
                }
            )
        return orders

    cand, slots, bench_ok = select_candidates(ctx, strategy, i)
    target_codes: List[Dict[str, Any]] = []
    score_map: Dict[str, Any] = {}
    industry_cap = int(strategy.get("industry_cap") or 0)
    hold_buffer = int(strategy.get("hold_buffer") or 0)
    bucket_used: Dict[str, int] = {}
    if not cand.empty:
        records = cand.to_dict("records")
        # 缓冲带降换手：已持仓标的只要仍在候选 Top(hold_buffer) 内且未触发止损，优先保留
        if hold_buffer > slots:
            buf_rows = records[:hold_buffer]
            for row in buf_rows:
                code = str(row.get("code") or "")
                if code in positions and code not in stops:
                    if industry_cap > 0:
                        bucket = _industry_bucket(universe.get(code) or {})
                        if bucket_used.get(bucket, 0) >= industry_cap:
                            continue
                        bucket_used[bucket] = bucket_used.get(bucket, 0) + 1
                    target_codes.append({"code": code, "score": _r(row.get("score"), 4)})
                    if len(target_codes) >= slots:
                        break
        existing_set = {x["code"] for x in target_codes}
        for row in records:
            if len(target_codes) >= slots:
                break
            code = str(row.get("code") or "")
            if code in stops or code in existing_set:
                continue
            if industry_cap > 0:
                bucket = _industry_bucket(universe.get(code) or {})
                if bucket_used.get(bucket, 0) >= industry_cap:
                    continue
                bucket_used[bucket] = bucket_used.get(bucket, 0) + 1
            target_codes.append({"code": code, "score": _r(row.get("score"), 4)})
            existing_set.add(code)
    target_set = {x["code"] for x in target_codes}
    score_map = {x["code"]: x.get("score") for x in target_codes}

    full_sell_codes: set[str] = set()
    for code, pos in positions.items():
        if code in pending_sells:
            continue
        if code in stops:
            reason = stops[code]
        elif code not in target_set:
            reason = "定期调仓：不再满足策略条件" if cand is not None else "调出组合"
        else:
            continue
        full_sell_codes.add(code)
        orders.append(
            {
                "side": "SELL",
                "code": code,
                "name": pos.get("name") or universe.get(code, {}).get("name") or code,
                "shares": int(pos.get("shares") or 0),
                "reason": reason,
                "signal_date": date,
                "price_hint": _r(ctx.close_at(i, code), 2),
                "est_amount": _r(float(pos.get("shares") or 0) * ctx.close_at(i, code), 2),
            }
        )

    # 仅对留存持仓发出 TP1 半仓锁利卖单，杜绝与清仓调出形成双卖
    for code, order in partial_sells.items():
        if code not in full_sell_codes:
            orders.append(order)

    # 定期再平衡超重减仓（如 capital_3000w）：单一持仓市值超过目标权重 1.25 倍时自动修剪回目标权重
    base_w = _asset_weight(strategy)
    if strategy.get("rebalance_trim") and equity > 0:
        for code, pos in positions.items():
            if code in full_sell_codes or code in partial_sells or code in pending_sells or code not in target_set:
                continue
            px = ctx.close_at(i, code)
            shares = int(pos.get("shares") or 0)
            if px <= 0 or shares < 200:
                continue
            cur_val = shares * px
            target_val = equity * base_w
            if cur_val > target_val * 1.25:
                trim_shares = int((cur_val - target_val) // (px * 100)) * 100
                if 100 <= trim_shares < shares:
                    orders.append(
                        {
                            "side": "SELL",
                            "code": code,
                            "name": pos.get("name") or universe.get(code, {}).get("name") or code,
                            "shares": trim_shares,
                            "reason": f"定期再平衡减仓：权重超目标 25% 兑现至 {base_w * 100:.0f}%",
                            "signal_date": date,
                            "price_hint": _r(px, 2),
                            "est_amount": _r(trim_shares * px, 2),
                        }
                    )

    # 账户级回撤降仓 + 连亏降仓闸门（仅缩放新开仓 BUY 预算，不影响止损 SELL）
    peak_eq = max(_safe_float(account.get("peak_equity"), INITIAL_CAPITAL), equity, INITIAL_CAPITAL)
    account["peak_equity"] = peak_eq
    dd_ratio = (equity / peak_eq - 1.0) if peak_eq > 0 else 0.0
    risk_scale = 1.0
    if dd_ratio <= -0.15:
        risk_scale = 0.50
    elif dd_ratio <= -0.10:
        risk_scale = 0.70
    recent_sells = [t for t in reversed(account.get("trades") or []) if t.get("side") == "SELL" and t.get("pnl_pct") is not None]
    loss_streak = 0
    for tr in recent_sells[:6]:
        if _safe_float(tr.get("pnl_pct"), 0.0) < 0:
            loss_streak += 1
        else:
            break
    if loss_streak >= 3:
        risk_scale = min(risk_scale, 0.50)

    # 逆波动率定仓（对启用 inv_vol_weight 的策略按 60 日波动率反比分配预算，抑制高波标的过度占比）
    inv_vol_weights: Dict[str, float] = {}
    if strategy.get("inv_vol_weight") and hasattr(ctx, "vol60") and target_codes:
        raw_iv: Dict[str, float] = {}
        for item in target_codes:
            c = item["code"]
            v = None
            try:
                v = float(ctx.vol60.iloc[i].get(c))
            except Exception:
                v = None
            if v is None or math.isnan(v) or v <= 0.005:
                v = 0.025
            raw_iv[c] = 1.0 / max(0.01, min(0.08, v))
        iv_sum = sum(raw_iv.values())
        if iv_sum > 0:
            total_target_w = min(1.0, base_w * len(target_codes))
            for c, iv in raw_iv.items():
                inv_vol_weights[c] = min(base_w, max(base_w * 0.5, total_target_w * (iv / iv_sum)))

    for item in target_codes:
        code = item["code"]
        if code in positions or code in pending_buys:
            continue
        meta = universe.get(code) or {}
        slot_w = inv_vol_weights.get(code, base_w) * risk_scale
        orders.append(
            {
                "side": "BUY",
                "code": code,
                "name": meta.get("name") or code,
                "amount": _r(equity * slot_w, 2),
                "reason": (
                    f"定期调仓买入（策略排名前 {slots}"
                    + (f" · 风控降仓{int(risk_scale * 100)}%" if risk_scale < 1.0 else "")
                    + "）"
                ),
                "signal_date": date,
                "score": score_map.get(code),
                "price_hint": _r(ctx.close_at(i, code), 2),
                "bench_ok": bench_ok,
            }
        )
    return orders


def execute_orders(
    ctx: MarketContext,
    account: Dict[str, Any],
    orders: List[Dict[str, Any]],
    i: int,
    universe: Dict[str, Dict[str, Any]],
    cost_mult: float = 1.0,
    extra_cost_bps: float = 0.0,
) -> List[Dict[str, Any]]:
    """在 T+1 开盘执行委托；返回本次成交记录（跳过/失败的订单不伪造成交）。cost_mult/extra_cost_bps 用于成本压力测试。"""
    if not orders:
        return []
    cm = 1.0 if cost_mult is None else max(0.0, float(cost_mult))
    extra_rate = max(0.0, float(extra_cost_bps or 0.0)) / 10000.0
    date = ctx.dates[i]
    row_open = ctx.open.iloc[i]
    row_vol = ctx.volume.iloc[i]
    row_prev = ctx.prev_close.iloc[i]
    traded: List[Dict[str, Any]] = []
    positions: Dict[str, Dict[str, Any]] = account.setdefault("positions", {})
    trades: List[Dict[str, Any]] = account.setdefault("trades", [])

    ordered = [o for o in orders if o.get("side") == "SELL"] + [o for o in orders if o.get("side") == "BUY"]
    for o in ordered:
        code = str(o.get("code") or "")
        if not code or code not in ctx.open.columns:
            continue
        side = str(o.get("side") or "").upper()
        try:
            opx = float(row_open.get(code))
            vol = float(row_vol.get(code))
            pclose = float(row_prev.get(code))
        except Exception:
            continue
        if not (opx > 0) or not (vol > 0) or math.isnan(opx) or math.isnan(vol):
            continue
        name = o.get("name") or universe.get(code, {}).get("name") or code
        limit = _limit_pct(code, name) / 100.0

        if side == "SELL":
            pos = positions.get(code)
            if not pos:
                continue
            total_shares = int(pos.get("shares") or 0)
            if total_shares <= 0:
                continue
            req_shares = int(o.get("shares") or total_shares)
            shares = min(req_shares, total_shares)
            if shares <= 0:
                continue
            # 跌停封死卖不出（除非开盘价不在跌停附近）
            if not math.isnan(pclose) and pclose > 0 and opx <= pclose * (1.0 - limit + 0.002):
                continue
            px = opx * (1.0 - SLIPPAGE * cm)
            gross = shares * px
            fee = (max(gross * COMMISSION, MIN_COMMISSION) + gross * STAMP_DUTY + gross * TRANSFER_FEE) * cm + gross * extra_rate
            net = gross - fee
            cost_basis = shares * _safe_float(pos.get("cost_price"), 0.0)
            pnl = net - cost_basis
            pnl_pct = (pnl / cost_basis * 100.0) if cost_basis > 0 else 0.0
            account["cash"] = _safe_float(account.get("cash"), 0.0) + net
            entry_date = str(pos.get("entry_date") or "")
            hold_days = max(0, i - ctx.date_to_i.get(entry_date, i)) if entry_date else None
            trade = {
                "date": date,
                "entry_date": entry_date or None,
                "side": "SELL",
                "code": code,
                "name": name,
                "price": _r(px, 3),
                "shares": shares,
                "amount": _r(gross, 2),
                "fee": _r(fee, 2),
                "pnl": _r(pnl, 2),
                "pnl_pct": _r(pnl_pct, 2),
                "hold_days": hold_days,
                "reason": o.get("reason") or "调出",
                "signal_date": o.get("signal_date") or "",
            }
            traded.append(trade)
            trades.append(trade)
            if shares >= total_shares:
                del positions[code]
            else:
                pos["shares"] = total_shares - shares
                if o.get("tp1_partial"):
                    pos["tp1_done"] = True
        else:
            # 涨停封死买不到
            if not math.isnan(pclose) and pclose > 0 and opx >= pclose * (1.0 + limit - 0.002):
                continue
            # 龙虎榜等事件策略可限定开盘涨幅区间（如 0~5%）
            if not math.isnan(pclose) and pclose > 0:
                gap = opx / pclose - 1.0
                if o.get("gap_min") is not None and gap < float(o.get("gap_min")):
                    continue
                if o.get("gap_max") is not None and gap >= float(o.get("gap_max")):
                    continue
            px = opx * (1.0 + SLIPPAGE * cm)
            budget = min(_safe_float(o.get("amount"), 0.0), _safe_float(account.get("cash"), 0.0))
            if budget < px * 100:
                continue
            shares = int(budget // (px * 100)) * 100
            if shares <= 0:
                continue
            while shares > 0:
                gross = shares * px
                fee = (max(gross * COMMISSION, MIN_COMMISSION) + gross * TRANSFER_FEE) * cm + gross * extra_rate
                total = gross + fee
                if total <= _safe_float(account.get("cash"), 0.0) + 1e-6:
                    break
                shares -= 100
            if shares <= 0:
                continue
            gross = shares * px
            fee = (max(gross * COMMISSION, MIN_COMMISSION) + gross * TRANSFER_FEE) * cm + gross * extra_rate
            total = gross + fee
            account["cash"] = _safe_float(account.get("cash"), 0.0) - total
            old = positions.get(code)
            if old and int(old.get("shares") or 0) > 0:
                old_shares = int(old.get("shares") or 0)
                old_cost = old_shares * _safe_float(old.get("cost_price"), 0.0)
                new_shares = old_shares + int(shares)
                old["shares"] = new_shares
                old["cost_price"] = round((old_cost + total) / new_shares, 4)
                old["signal_date"] = o.get("signal_date") or old.get("signal_date") or ""
            else:
                positions[code] = {
                    "code": code,
                    "name": name,
                    "shares": int(shares),
                    "cost_price": round(total / shares, 4),
                    "entry_date": date,
                    "signal_date": o.get("signal_date") or "",
                }
            trade = {
                "date": date,
                "side": "BUY",
                "code": code,
                "name": name,
                "price": _r(px, 3),
                "shares": int(shares),
                "amount": _r(gross, 2),
                "fee": _r(fee, 2),
                "pnl": None,
                "pnl_pct": None,
                "hold_days": None,
                "reason": o.get("reason") or "调仓买入",
                "signal_date": o.get("signal_date") or "",
            }
            traded.append(trade)
            trades.append(trade)
    return traded


# ---------------------------------------------------------------------------
# 历史回测
# ---------------------------------------------------------------------------


def _equity_stats(equity_values: List[float], initial: float = INITIAL_CAPITAL) -> Dict[str, Any]:
    if not equity_values:
        return {}
    eq = pd.Series([float(x) for x in equity_values], dtype=float)
    total_ret = (eq.iloc[-1] / initial - 1.0) * 100.0
    n_steps = max(len(eq) - 1, 1)
    ann = ((eq.iloc[-1] / initial) ** (TRADING_DAYS / n_steps) - 1.0) * 100.0 if eq.iloc[-1] > 0 else -100.0
    daily = eq.pct_change().dropna()
    vol = float(daily.std(ddof=1) * math.sqrt(TRADING_DAYS) * 100.0) if len(daily) > 1 else 0.0
    sharpe = ((ann / 100.0 - RISK_FREE) / (vol / 100.0)) if vol > 1e-9 else None
    peak = eq.cummax()
    dd = eq / peak - 1.0
    max_dd = float(dd.min() * 100.0)
    return {
        "total_ret": round(total_ret, 2),
        "ann_ret": round(ann, 2),
        "max_dd": round(max_dd, 2),
        "vol": round(vol, 2),
        "sharpe": round(sharpe, 2) if sharpe is not None else None,
        "final_equity": round(float(eq.iloc[-1]), 2),
        "days": int(len(eq)),
    }


def _trade_stats(trades: List[Dict[str, Any]]) -> Dict[str, Any]:
    sells = [t for t in trades if t.get("side") == "SELL" and t.get("pnl") is not None]
    if not sells:
        return {"trades": 0, "win_rate": None, "avg_pnl_pct": None, "profit_factor": None, "avg_hold": None}
    pnls = [float(t.get("pnl") or 0.0) for t in sells]
    pcts = [float(t.get("pnl_pct") or 0.0) for t in sells]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    pf = (sum(wins) / abs(sum(losses))) if losses else None
    holds = [float(t["hold_days"]) for t in sells if t.get("hold_days") is not None]
    return {
        "trades": len(sells),
        "win_rate": round(len(wins) / len(sells) * 100.0, 1),
        "avg_pnl_pct": round(sum(pcts) / len(pcts), 2),
        "profit_factor": round(pf, 2) if pf is not None else None,
        "avg_hold": round(sum(holds) / len(holds), 1) if holds else None,
    }


def _monthly_returns(equity_history: List[Dict[str, Any]], initial: float = INITIAL_CAPITAL) -> List[Dict[str, Any]]:
    if not equity_history:
        return []
    df = pd.DataFrame(equity_history)
    if "date" not in df.columns or "equity" not in df.columns:
        return []
    df["month"] = df["date"].astype(str).str.slice(0, 7)
    month_end = df.groupby("month", sort=True)["equity"].last()
    out: List[Dict[str, Any]] = []
    prev = initial
    for m, val in month_end.items():
        ret = (float(val) / prev - 1.0) * 100.0 if prev > 0 else 0.0
        out.append({"month": str(m), "ret": round(ret, 2)})
        prev = float(val)
    return out


def _benchmark_curve(ctx: MarketContext, start_i: int, end_i: int) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    if not ctx.has_bench:
        return [], {}
    base = None
    curve: List[Dict[str, Any]] = []
    eq_values: List[float] = []
    for i in range(start_i, end_i + 1):
        px = ctx.close_at(i, BENCHMARK_CODE)
        if px <= 0:
            continue
        if base is None:
            base = px
        nav = px / base
        curve.append({"date": ctx.dates[i], "nav": round(nav, 4)})
        eq_values.append(nav * INITIAL_CAPITAL)
    stats = _equity_stats(eq_values, INITIAL_CAPITAL) if eq_values else {}
    return curve, stats


def _lhb_signals_for_date(ctx: MarketContext, date: str) -> List[Dict[str, Any]]:
    doc = ctx.lhb_signals or {}
    days = doc.get("days") or {}
    rows = days.get(date)
    if rows is None and str(doc.get("asof") or "")[:10] == date:
        rows = doc.get("latest") or []
    return list(rows or [])


def make_lhb_orders(
    ctx: MarketContext,
    account: Dict[str, Any],
    i: int,
    universe: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """T 日收盘：把当日龙虎榜精英席位信号转成 T+1 开盘的条件买单。"""
    date = ctx.dates[i]
    signals = _lhb_signals_for_date(ctx, date)
    if not signals:
        return []
    positions = account.get("positions") or {}
    slots = max(0, MAX_HOLDINGS - len(positions))
    if slots <= 0:
        return []
    equity = _mark_equity(ctx, account, i)

    def _priority(s: Dict[str, Any]) -> Tuple[float, float, str]:
        return (-float(s.get("nseat") or 0), -_safe_float(s.get("net_ratio"), -999.0), str(s.get("code") or ""))

    orders: List[Dict[str, Any]] = []
    seen = set(positions.keys())
    for s in sorted(signals, key=_priority):
        if s.get("is_st"):
            continue
        code = str(s.get("code") or "").zfill(6)
        if not code or code in seen or code not in ctx.open.columns:
            continue
        px = ctx.close_at(i, code)
        if px <= 0:
            continue
        seats = [str(x) for x in (s.get("seats") or []) if x]
        seat_txt = "、".join(seats[:2]) if seats else "精英席位"
        nseat = int(s.get("nseat") or len(seats) or 1)
        name = s.get("name") or universe.get(code, {}).get("name") or code
        orders.append(
            {
                "side": "BUY",
                "code": code,
                "name": name,
                "amount": _r(equity * MAX_WEIGHT, 2),
                "reason": f"龙虎榜精英席位 {nseat} 席：{seat_txt[:24]}（T+1 高开 0~5% 才买，T+2 收盘卖）",
                "signal_date": date,
                "score": nseat,
                "price_hint": _r(px, 2),
                "gap_min": 0.0,
                "gap_max": 0.05,
                "bench_ok": True,
            }
        )
        seen.add(code)
        if len(orders) >= slots:
            break
    return orders


def _sell_lhb_due(ctx: MarketContext, account: Dict[str, Any], i: int, cost_mult: float = 1.0, extra_cost_bps: float = 0.0) -> List[Dict[str, Any]]:
    """龙虎榜持仓在买入后的下一个交易日收盘卖出（T+1 开盘买 → T+2 收盘卖）。"""
    cm = 1.0 if cost_mult is None else max(0.0, float(cost_mult))
    extra_rate = max(0.0, float(extra_cost_bps or 0.0)) / 10000.0
    positions: Dict[str, Dict[str, Any]] = account.setdefault("positions", {})
    trades: List[Dict[str, Any]] = account.setdefault("trades", [])
    sold: List[Dict[str, Any]] = []
    date = ctx.dates[i]
    # 龙虎榜真实卖出约束：停牌/无成交/一字跌停封死时顺延至下一交易日，不得穿透卖出
    row_raw_close = ctx.close_raw.iloc[i]
    row_vol = ctx.volume.iloc[i]
    row_prev = ctx.prev_close.iloc[i]
    for code in list(positions.keys()):
        pos = positions.get(code) or {}
        entry_date = str(pos.get("entry_date") or "")
        entry_i = ctx.date_to_i.get(entry_date, i)
        if i <= entry_i:
            continue  # A股 T+1：买入当日不能卖
        try:
            px_close = float(row_raw_close.get(code))
            vol = float(row_vol.get(code))
            pclose = float(row_prev.get(code))
        except Exception:
            continue
        if not (px_close > 0) or not (vol > 0) or math.isnan(px_close) or math.isnan(vol):
            continue  # 停牌顺延
        limit = _limit_pct(code, pos.get("name")) / 100.0
        if not math.isnan(pclose) and pclose > 0 and px_close <= pclose * (1.0 - limit + 0.002):
            continue  # 收盘跌停封死卖不出，顺延至下一交易日
        shares = int(pos.get("shares") or 0)
        if shares <= 0:
            del positions[code]
            continue
        px = px_close * (1.0 - SLIPPAGE * cm)
        gross = shares * px
        fee = (max(gross * COMMISSION, MIN_COMMISSION) + gross * STAMP_DUTY + gross * TRANSFER_FEE) * cm + gross * extra_rate
        net = gross - fee
        cost_basis = shares * _safe_float(pos.get("cost_price"), 0.0)
        pnl = net - cost_basis
        pnl_pct = (pnl / cost_basis * 100.0) if cost_basis > 0 else 0.0
        account["cash"] = _safe_float(account.get("cash"), 0.0) + net
        trade = {
            "date": date,
            "side": "SELL",
            "code": code,
            "name": pos.get("name") or code,
            "price": _r(px, 3),
            "shares": shares,
            "amount": _r(gross, 2),
            "fee": _r(fee, 2),
            "pnl": _r(pnl, 2),
            "pnl_pct": _r(pnl_pct, 2),
            "hold_days": max(0, i - entry_i),
            "reason": "龙虎榜规则：T+2 收盘卖出",
            "signal_date": pos.get("signal_date") or "",
        }
        sold.append(trade)
        trades.append(trade)
        del positions[code]
    return sold


def simulate_lhb_history(
    ctx: MarketContext,
    strategy: Dict[str, Any],
    start_date: str = HISTORY_START,
    cost_mult: float = 1.0,
    include_trades: bool = False,
    extra_cost_bps: float = 0.0,
) -> Dict[str, Any]:
    """龙虎榜策略历史回测：T 日收盘信号、T+1 开盘买、T+2 收盘卖。"""
    start_i = next((k for k, d in enumerate(ctx.dates) if d >= start_date), None)
    if start_i is None:
        raise RuntimeError(f"no trading date >= {start_date}")
    last_i = len(ctx.dates) - 1
    account: Dict[str, Any] = {"cash": INITIAL_CAPITAL, "positions": {}, "trades": [], "pending_orders": []}
    equity_history: List[Dict[str, Any]] = []
    idxs = list(range(start_i, last_i + 1))
    for j, i in enumerate(idxs):
        if j > 0 and account["pending_orders"]:
            execute_orders(ctx, account, account["pending_orders"], i, ctx.universe, cost_mult=cost_mult, extra_cost_bps=extra_cost_bps)
            account["pending_orders"] = []
        _sell_lhb_due(ctx, account, i, cost_mult=cost_mult, extra_cost_bps=extra_cost_bps)
        equity = _mark_equity(ctx, account, i)
        equity_history.append(
            {
                "date": ctx.dates[i],
                "equity": round(equity, 2),
                "cash": round(_safe_float(account.get("cash")), 2),
                "positions": len(account.get("positions") or {}),
            }
        )
        if j == len(idxs) - 1:
            break
        account["pending_orders"] = make_lhb_orders(ctx, account, i, ctx.universe)

    eq_values = [p["equity"] for p in equity_history]
    stats = _equity_stats(eq_values, INITIAL_CAPITAL)
    stats.update(_trade_stats(account["trades"]))
    stats["trade_records"] = len(account["trades"])
    nav_curve = [{"date": p["date"], "nav": round(p["equity"] / INITIAL_CAPITAL, 4)} for p in equity_history]
    recent = account["trades"][-16:][::-1]
    out = {
        "metrics": stats,
        "equity": nav_curve,
        "monthly": _monthly_returns(equity_history),
        "recent_trades": recent,
        "trade_count": len(account["trades"]),
        "equity_history": equity_history,
    }
    if include_trades:
        out["all_trades"] = list(account["trades"])
    return out


def _advance_lhb_live(
    ctx: MarketContext,
    acc: Dict[str, Any],
    last_i: int,
    latest_i: int,
    universe: Dict[str, Dict[str, Any]],
) -> None:
    for i in range(last_i + 1, latest_i + 1):
        date = ctx.dates[i]
        if acc.get("pending_orders"):
            execute_orders(ctx, acc, acc["pending_orders"], i, universe)
            acc["pending_orders"] = []
        _sell_lhb_due(ctx, acc, i)
        eq = _mark_equity(ctx, acc, i)
        acc.setdefault("equity_history", []).append(
            {
                "date": date,
                "equity": round(eq, 2),
                "cash": round(_safe_float(acc.get("cash")), 2),
                "positions": len(acc.get("positions") or {}),
            }
        )
        acc["pending_orders"] = make_lhb_orders(ctx, acc, i, universe)


def simulate_history(
    ctx: MarketContext,
    strategy: Dict[str, Any],
    start_date: str = HISTORY_START,
    cost_mult: float = 1.0,
    include_trades: bool = False,
    extra_cost_bps: float = 0.0,
    delay_days: int = 0,
) -> Dict[str, Any]:
    if str(strategy.get("kind") or "factor") == "lhb":
        return simulate_lhb_history(ctx, strategy, start_date, cost_mult=cost_mult, include_trades=include_trades, extra_cost_bps=extra_cost_bps)
    start_i = None
    for i, d in enumerate(ctx.dates):
        if d >= start_date:
            start_i = i
            break
    if start_i is None:
        raise RuntimeError(f"no trading date >= {start_date}")
    last_i = len(ctx.dates) - 1
    account: Dict[str, Any] = {"cash": INITIAL_CAPITAL, "positions": {}, "trades": [], "pending_orders": []}
    delay = max(0, int(delay_days or 0))
    delayed_queue: List[Tuple[int, List[Dict[str, Any]]]] = []
    equity_history: List[Dict[str, Any]] = []
    idxs = list(range(start_i, last_i + 1))
    for j, i in enumerate(idxs):
        if j > 0:
            due_orders: List[Dict[str, Any]] = []
            if delay > 0:
                still_waiting: List[Tuple[int, List[Dict[str, Any]]]] = []
                for exec_i, batch in delayed_queue:
                    if i >= exec_i:
                        due_orders.extend(batch)
                    else:
                        still_waiting.append((exec_i, batch))
                delayed_queue = still_waiting
            elif account["pending_orders"]:
                due_orders = account["pending_orders"]
                account["pending_orders"] = []
            if due_orders:
                execute_orders(ctx, account, due_orders, i, ctx.universe, cost_mult=cost_mult, extra_cost_bps=extra_cost_bps)
        equity = _mark_equity(ctx, account, i)
        equity_history.append(
            {
                "date": ctx.dates[i],
                "equity": round(equity, 2),
                "cash": round(_safe_float(account.get("cash")), 2),
                "positions": len(account.get("positions") or {}),
            }
        )
        if j == len(idxs) - 1:
            break
        rebalance = j % int(strategy["rebalance_days"]) == 0
        queued_map: Optional[Dict[str, set[str]]] = None
        if delay > 0 and delayed_queue:
            queued_map = {"BUY": set(), "SELL": set()}
            for _exec_i, batch in delayed_queue:
                for qo in batch:
                    s_side = str(qo.get("side") or "").upper()
                    s_code = str(qo.get("code") or "")
                    if s_side in queued_map and s_code:
                        queued_map[s_side].add(s_code)
        new_orders = make_orders(ctx, account, strategy, i, ctx.universe, rebalance, pending_codes=queued_map)
        if delay > 0:
            if new_orders:
                delayed_queue.append((i + 1 + delay, new_orders))
        else:
            account["pending_orders"] = new_orders

    eq_values = [p["equity"] for p in equity_history]
    stats = _equity_stats(eq_values, INITIAL_CAPITAL)
    stats.update(_trade_stats(account["trades"]))
    stats["trade_records"] = len(account["trades"])
    nav_curve = [{"date": p["date"], "nav": round(p["equity"] / INITIAL_CAPITAL, 4)} for p in equity_history]
    recent = account["trades"][-16:][::-1]
    out = {
        "metrics": stats,
        "equity": nav_curve,
        "monthly": _monthly_returns(equity_history),
        "recent_trades": recent,
        "trade_count": len(account["trades"]),
        "equity_history": equity_history,
    }
    if include_trades:
        out["all_trades"] = list(account["trades"])
    return out


# ---------------------------------------------------------------------------
# 前向模拟盘状态
# ---------------------------------------------------------------------------


def _new_live_strategy() -> Dict[str, Any]:
    return {
        "cash": INITIAL_CAPITAL,
        "positions": {},
        "pending_orders": [],
        "trades": [],
        "equity_history": [],
    }


def _init_live_account(ctx: MarketContext, st: Dict[str, Any], latest_i: int) -> Dict[str, Any]:
    acc = _new_live_strategy()
    latest_date = ctx.dates[latest_i]
    acc["created_date"] = latest_date
    acc["equity_history"] = [
        {"date": latest_date, "equity": INITIAL_CAPITAL, "cash": INITIAL_CAPITAL, "positions": 0}
    ]
    if str(st.get("kind") or "factor") == "lhb":
        acc["pending_orders"] = make_lhb_orders(ctx, acc, latest_i, ctx.universe)
    else:
        acc["pending_orders"] = make_orders(ctx, acc, st, latest_i, ctx.universe, rebalance=True)
    return acc


def _state_path(root: Path) -> Path:
    return Path(root) / STATE_PATH


def _snapshot_path(root: Path) -> Path:
    return Path(root) / SNAPSHOT_PATH


def update_live_state(
    ctx: MarketContext,
    state: Dict[str, Any],
    latest_i: int,
) -> Dict[str, Any]:
    """从上次更新的下一个交易日开始逐日推进模拟盘；新策略只从新增当日开始，不回填历史。"""
    latest_date = ctx.dates[latest_i]
    if not state or not isinstance(state.get("strategies"), dict) or not state.get("strategies"):
        state = {
            "version": 2,
            "created_date": latest_date,
            "last_update_date": latest_date,
            "strategies": {},
        }
        for st in STRATEGIES:
            state["strategies"][st["id"]] = _init_live_account(ctx, st, latest_i)
        return state

    last_date = str(state.get("last_update_date") or "")
    created_date = str(state.get("created_date") or last_date)
    last_i = ctx.date_to_i.get(last_date)
    created_i = ctx.date_to_i.get(created_date)
    if created_i is None:
        created_i = latest_i
        state["created_date"] = latest_date

    # 向后兼容：老状态原有策略保留账户和待执行委托；新策略在最新收盘建立账户与首批信号
    strategies_state = state.setdefault("strategies", {})
    new_ids = set()
    for st in STRATEGIES:
        sid = st["id"]
        if sid not in strategies_state or not isinstance(strategies_state.get(sid), dict):
            strategies_state[sid] = _init_live_account(ctx, st, latest_i)
            new_ids.add(sid)
        else:
            acc = strategies_state[sid]
            acc.setdefault("created_date", ctx.dates[created_i] if 0 <= created_i < len(ctx.dates) else latest_date)
    state["version"] = 2

    if last_i is None:
        state["last_update_date"] = latest_date
        state["created_date"] = state.get("created_date") or latest_date
        return state
    if last_i >= latest_i:
        # 同日重跑时，若新账户尚未成交且无委托（例如修复字段后重建），刷新首批信号
        for st in STRATEGIES:
            acc = strategies_state.get(st["id"])
            if not isinstance(acc, dict):
                continue
            if not acc.get("trades") and not acc.get("positions") and not acc.get("pending_orders") and str(acc.get("created_date") or "") == latest_date:
                if str(st.get("kind") or "factor") == "lhb":
                    acc["pending_orders"] = make_lhb_orders(ctx, acc, latest_i, ctx.universe)
                else:
                    acc["pending_orders"] = make_orders(ctx, acc, st, latest_i, ctx.universe, rebalance=True)
        return state

    for st in STRATEGIES:
        sid = st["id"]
        if sid in new_ids:
            continue  # 新策略从最新交易日收盘起步，不能拿最新信号去回填过去
        acc = strategies_state[sid]
        acc_created_date = str(acc.get("created_date") or ctx.dates[created_i])
        acc_created_i = ctx.date_to_i.get(acc_created_date, created_i)
        if str(st.get("kind") or "factor") == "lhb":
            _advance_lhb_live(ctx, acc, last_i, latest_i, ctx.universe)
            continue
        for i in range(last_i + 1, latest_i + 1):
            date = ctx.dates[i]
            if acc.get("pending_orders"):
                execute_orders(ctx, acc, acc["pending_orders"], i, ctx.universe)
                acc["pending_orders"] = []
            eq = _mark_equity(ctx, acc, i)
            acc.setdefault("equity_history", []).append(
                {
                    "date": date,
                    "equity": round(eq, 2),
                    "cash": round(_safe_float(acc.get("cash")), 2),
                    "positions": len(acc.get("positions") or {}),
                }
            )
            j = i - acc_created_i
            rebalance = j % int(st["rebalance_days"]) == 0
            acc["pending_orders"] = make_orders(ctx, acc, st, i, ctx.universe, rebalance)
    state["last_update_date"] = latest_date
    return state


def _live_view(ctx: MarketContext, st: Dict[str, Any], acc: Dict[str, Any], latest_i: int, universe: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    eq = _mark_equity(ctx, acc, latest_i)
    cash = _safe_float(acc.get("cash"), 0.0)
    positions_view: List[Dict[str, Any]] = []
    for code, pos in (acc.get("positions") or {}).items():
        px = ctx.close_at(latest_i, code) or _safe_float(pos.get("cost_price"), 0.0)
        shares = int(pos.get("shares") or 0)
        cost = _safe_float(pos.get("cost_price"), 0.0)
        mv = shares * px
        pnl_pct = ((px / cost - 1.0) * 100.0) if cost > 0 else 0.0
        positions_view.append(
            {
                "code": code,
                "name": pos.get("name") or universe.get(code, {}).get("name") or code,
                "shares": shares,
                "cost_price": _r(cost, 2),
                "price": _r(px, 2),
                "market_value": _r(mv, 2),
                "pnl_pct": _r(pnl_pct, 2),
                "weight": _r((mv / eq * 100.0) if eq > 0 else 0.0, 1),
                "entry_date": pos.get("entry_date") or "",
                "hold_days": (latest_i - ctx.date_to_i.get(str(pos.get("entry_date") or ""), latest_i))
                if pos.get("entry_date") else None,
            }
        )
    positions_view.sort(key=lambda x: -(x.get("market_value") or 0))
    pending = []
    for o in acc.get("pending_orders") or []:
        item = dict(o)
        code = str(item.get("code") or "")
        if item.get("side") == "BUY" and not item.get("est_amount"):
            item["est_amount"] = item.get("amount")
        if item.get("side") == "SELL" and not item.get("est_amount"):
            item["est_amount"] = _r(float(item.get("shares") or 0) * ctx.close_at(latest_i, code), 2)
        if not item.get("price_hint"):
            item["price_hint"] = _r(ctx.close_at(latest_i, code), 2)
        pending.append(item)
    hist = acc.get("equity_history") or []
    stats = _equity_stats([p.get("equity") for p in hist], INITIAL_CAPITAL) if hist else {}
    stats.update(_trade_stats(acc.get("trades") or []))
    stats["total_ret"] = stats.get("total_ret", 0.0)
    return {
        "cash": round(cash, 2),
        "equity": round(eq, 2),
        "initial_capital": INITIAL_CAPITAL,
        "total_ret": round((eq / INITIAL_CAPITAL - 1.0) * 100.0, 2),
        "max_dd": stats.get("max_dd", 0.0),
        "positions": positions_view,
        "pending_orders": pending,
        "trades_recent": (acc.get("trades") or [])[-16:][::-1],
        "trade_count": len(acc.get("trades") or []),
        "equity_history": hist[-120:],
        "created_date": str(acc.get("created_date") or ""),
    }


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------


def _load_snapshot_degraded(root: Path, reason: str) -> Dict[str, Any]:
    snap = _load_json(_snapshot_path(root))
    if isinstance(snap, dict) and snap.get("ok"):
        out = dict(snap)
        out["degraded"] = True
        out["degraded_reason"] = reason
        return out
    return {"ok": False, "reason": reason, "degraded": True}


def build_paper_report(root: Optional[Path] = None, refresh: bool = False) -> Dict[str, Any]:
    """构建量化模拟盘完整报告。refresh=False 不联网，缓存缺失时退回仓库快照。"""
    root = Path(root) if root else DEFAULT_ROOT
    try:
        if not refresh:
            kpath = _cache_dir(root) / "kline.pkl"
            if not kpath.exists():
                return _load_snapshot_degraded(root, "本地行情缓存不存在")
        data, meta = ensure_price_cache(root, refresh=refresh)
        universe = load_universe(root)
        if not universe:
            raise RuntimeError("A 股池为空")
        coverage_map = build_financial_coverage(universe)
        lhb_doc = load_lhb_signals(root)
        ctx = MarketContext(data, universe, meta, lhb_signals=lhb_doc)
        manifest_doc = _load_json(Path(root) / "docs" / "manifest.json", {}) or {}
        cap_stocks = (manifest_doc.get("capital_plan") or {}).get("stocks") or []
        ctx.capital_codes = [
            str(s.get("symbol") or "").zfill(6)
            for s in cap_stocks
            if str(s.get("symbol") or "").isdigit() and len(str(s.get("symbol") or "")) == 6
        ] or ["600519", "600938", "601818", "601658"]
        latest_i = ctx.latest_index()
        latest_date = ctx.dates[latest_i]
        start_i = next((i for i, d in enumerate(ctx.dates) if d >= HISTORY_START), latest_i)

        bench_curve, bench_stats = _benchmark_curve(ctx, start_i, latest_i)
        bench_stats["code"] = BENCHMARK_CODE
        bench_stats["name"] = BENCHMARK_NAME

        hist_results: Dict[str, Any] = {}
        for st in STRATEGIES:
            if st.get("history", True):
                hist_results[st["id"]] = simulate_history(ctx, st)
            else:
                hist_results[st["id"]] = None

        state_path = _state_path(root)
        state = _load_json(state_path, {}) or {}
        state_before = json.dumps(state, ensure_ascii=False, sort_keys=True) if state else ""
        state = update_live_state(ctx, state, latest_i)
        state_after = json.dumps(state, ensure_ascii=False, sort_keys=True)
        if state_after != state_before:
            _atomic_write_json(state_path, state)

        strategies_out: List[Dict[str, Any]] = []
        for st in STRATEGIES:
            sid = st["id"]
            hr = hist_results[sid]
            acc = (state.get("strategies") or {}).get(sid) or _new_live_strategy()
            live = _live_view(ctx, st, acc, latest_i, universe)
            history_available = hr is not None
            if history_available:
                history_payload: Dict[str, Any] = {
                    "available": True,
                    "metrics": hr["metrics"],
                    "equity": hr["equity"],
                    "monthly": hr["monthly"],
                    "recent_trades": hr["recent_trades"],
                    "trade_count": hr["trade_count"],
                }
            else:
                history_payload = {
                    "available": False,
                    "metrics": {},
                    "equity": [],
                    "monthly": [],
                    "recent_trades": [],
                    "trade_count": 0,
                    "note": "依赖当前快照/评分，仅从首次运行日起做前向模拟，不回填历史。",
                }
            strategies_out.append(
                {
                    "id": sid,
                    "name": st["name"],
                    "tag": st["tag"],
                    "horizon": st["horizon"],
                    "horizon_label": st.get("horizon_label") or st["horizon"],
                    "group": st.get("group") or st.get("horizon_label") or st["horizon"],
                    "color": st["color"],
                    "kind": st.get("kind") or "factor",
                    "rule": st["rule"],
                    "regime_rule": st["regime_rule"],
                    "stop_rule": st["stop_rule"],
                    "bias_note": st.get("bias_note") or "",
                    "rebalance_days": st["rebalance_days"],
                    "stop_loss": st["stop_loss"],
                    "weight": _asset_weight(st),
                    "top_n": st["slots_normal"],
                    "history_available": history_available,
                    "forward_only": not history_available,
                    "history": history_payload,
                    "live": live,
                    "coverage": coverage_map.get(sid),
                }
            )

        lhb_days = lhb_doc.get("days") or {}
        lhb_rows = sum(len(v or []) for v in lhb_days.values())
        lhb_codes = len({str(r.get("code") or "") for v in lhb_days.values() for r in (v or []) if r.get("code")})
        total_live = sum(float(s["live"]["equity"]) for s in strategies_out)
        rep: Dict[str, Any] = {
            "ok": True,
            "degraded": False,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "asof": latest_date,
            "history_start": ctx.dates[start_i],
            "window": {
                "start": ctx.dates[start_i],
                "end": latest_date,
                "trading_days": int(latest_i - start_i + 1),
            },
            "universe": {
                "total": len(universe),
                "used": len(ctx.codes),
                "quote_codes": len(ctx.quote_codes),
                "lhb_signal_codes": lhb_codes,
                "lhb_signal_rows": lhb_rows,
                "st_excluded": True,
                "source": "docs/manifest.json A股池 + 龙虎榜精英信号扩展行情",
            },
            "benchmark": {
                "code": BENCHMARK_CODE,
                "name": BENCHMARK_NAME,
                "close": _r(ctx.close_at(latest_i, BENCHMARK_CODE), 2),
                "metrics": bench_stats,
                "curve": bench_curve,
            },
            "data": {
                "source": "腾讯证券前复权日线",
                "updated_at": (meta or {}).get("updated_at"),
                "end": (meta or {}).get("end") or latest_date,
                "codes": (meta or {}).get("codes") or len(data),
                "lhb_signal_asof": lhb_doc.get("asof") or "",
            },
            "github_references": list(GITHUB_REFERENCES),
            "live_summary": {
                "initial_total": round(INITIAL_CAPITAL * len(STRATEGIES), 2),
                "equity": round(total_live, 2),
                "total_ret": round((total_live / (INITIAL_CAPITAL * len(STRATEGIES)) - 1.0) * 100.0, 2),
                "strategy_count": len(STRATEGIES),
                "history_backtest_count": sum(1 for s in strategies_out if s.get("history_available")),
                "forward_only_count": sum(1 for s in strategies_out if s.get("forward_only")),
                "created_date": state.get("created_date"),
                "last_update_date": state.get("last_update_date"),
                "pending_orders": sum(len(s["live"].get("pending_orders") or []) for s in strategies_out),
            },
            "strategies": strategies_out,
            "data_coverage": {
                "field_rule": "财务类策略必需字段缺失即弃权，不按 0 分参与排序",
                "by_strategy": coverage_map,
            },
            "assumptions": list(ASSUMPTIONS),
        }
        # 基于已算好的历史净值做滚动样本外策略优选（失败不影响主报告）
        try:
            from .strategy_selector import build_selector_report
            rep["strategy_selector"] = build_selector_report(rep)
        except Exception as exc:
            rep["strategy_selector"] = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}
        # 公开前向账本：记录每次买入信号的次日开盘参考价与 T+5/T+20 收益（失败不影响主报告）
        try:
            from .forward_ledger import build_forward_ledger
            rep["forward_ledger"] = build_forward_ledger(root, ctx, state, STRATEGIES)
        except Exception as exc:
            rep["forward_ledger"] = {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}
        return rep
    except Exception as exc:
        return _load_snapshot_degraded(root, f"{type(exc).__name__}: {exc}")


def paper_manifest_summary(rep: Dict[str, Any]) -> Dict[str, Any]:
    if not rep or not rep.get("ok"):
        return {"ok": False, "reason": (rep or {}).get("reason"), "degraded": True}
    return {
        "ok": True,
        "degraded": bool(rep.get("degraded")),
        "asof": rep.get("asof"),
        "generated_at": rep.get("generated_at"),
        "window": rep.get("window") or {},
        "live_summary": rep.get("live_summary") or {},
        "benchmark": {
            "code": (rep.get("benchmark") or {}).get("code"),
            "name": (rep.get("benchmark") or {}).get("name"),
            "metrics": (rep.get("benchmark") or {}).get("metrics") or {},
        },
        "strategies": [
            {
                "id": s.get("id"),
                "name": s.get("name"),
                "tag": s.get("tag"),
                "group": s.get("group"),
                "horizon": s.get("horizon_label") or s.get("horizon"),
                "history_available": bool(s.get("history_available")),
                "forward_only": bool(s.get("forward_only")),
                "history": (s.get("history") or {}).get("metrics") or {},
                "live": {
                    "equity": (s.get("live") or {}).get("equity"),
                    "total_ret": (s.get("live") or {}).get("total_ret"),
                    "positions": len((s.get("live") or {}).get("positions") or []),
                    "pending_orders": len((s.get("live") or {}).get("pending_orders") or []),
                },
            }
            for s in (rep.get("strategies") or [])
        ],
    }


def write_paper_snapshot(report: Dict[str, Any], root: Optional[Path] = None) -> bool:
    root = Path(root) if root else DEFAULT_ROOT
    if not report or not report.get("ok") or report.get("degraded"):
        return False
    # 去掉可能让快照膨胀的重复字段（保留页面所需全部内容）
    return _atomic_write_json(_snapshot_path(root), report)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="AlphaScope 量化模拟盘")
    parser.add_argument("--refresh", action="store_true", help="重新抓取全池前复权日线")
    parser.add_argument("--snapshot", action="store_true", help="写入 stock_research/data/paper_snapshot.json")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    rep = build_paper_report(DEFAULT_ROOT, refresh=args.refresh)
    if args.snapshot and rep.get("ok"):
        write_paper_snapshot(rep, DEFAULT_ROOT)
    if not args.quiet:
        if rep.get("ok"):
            print(f"[paper] asof={rep.get('asof')} degraded={rep.get('degraded')}")
            for s in rep.get("strategies") or []:
                m = (s.get("history") or {}).get("metrics") or {}
                lv = s.get("live") or {}
                print(
                    f"  {s['name']}: 历史 {m.get('total_ret')}% / 年化 {m.get('ann_ret')}% / 回撤 {m.get('max_dd')}% / "
                    f"胜率 {m.get('win_rate')}% / 交易 {m.get('trades')}；模拟盘 {lv.get('equity')} 元，待执行 {len(lv.get('pending_orders') or [])} 单"
                )
        else:
            print("[paper] failed:", rep.get("reason"))