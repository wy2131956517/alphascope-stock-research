"""终端 Rich 彩色决策看板渲染器（高可读、一眼看懂核心结论与操作纪律）。"""

from __future__ import annotations

import sys
from typing import Any, Dict, List, Optional

from rich import box
from rich.columns import Columns
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from ..models import ResearchReport


def _make_console() -> Console:
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    return Console(force_terminal=None, soft_wrap=False)


def _fmt_num(val: Optional[float], suffix: str = "", digits: int = 2, signed: bool = False) -> str:
    if val is None:
        return "-"
    fmt = f"{val:+.{digits}f}" if signed else f"{val:.{digits}f}"
    return f"{fmt}{suffix}"


def _fmt_cap(val: Optional[float], currency: str = "") -> str:
    if val is None or val <= 0:
        return "-"
    if val >= 1e12:
        return f"{val / 1e12:.2f}万亿 {currency}".strip()
    if val >= 1e8:
        return f"{val / 1e8:.1f}亿 {currency}".strip()
    return f"{val / 1e4:.1f}万 {currency}".strip()


def _rating_color(rating: str) -> str:
    return {
        "强烈推荐": "bold green",
        "建议买入": "bold bright_green",
        "逢低关注": "bold cyan",
        "中性观望": "bold yellow",
        "谨慎减持": "bold dark_orange",
        "回避": "bold red",
    }.get(rating, "bold white")


def _score_bar(score: float, width: int = 18) -> str:
    filled = int(round(max(0.0, min(100.0, score)) / 100.0 * width))
    return "█" * filled + "░" * (width - filled)


def print_terminal_dashboard(report: ResearchReport, saved_paths: Optional[Dict[str, str]] = None) -> None:
    """在终端输出结构化彩色投研决策看板。"""
    console = _make_console()
    tk = report.ticker
    q = report.quote
    plan = report.action_plan

    # 1. 顶部核心结论卡片
    chg_color = "red" if (q.change_pct or 0) >= 0 else "green"
    if tk.market == "US":
        chg_color = "green" if (q.change_pct or 0) >= 0 else "red"

    header = Text()
    header.append(f"{tk.name} ({tk.symbol} · {tk.market}股)  ", style="bold white")
    header.append(f"{q.price:.2f} {tk.currency}  ", style="bold yellow")
    if q.change_pct is not None:
        header.append(f"({q.change_pct:+.2f}%)  ", style=f"bold {chg_color}")
    header.append(f"市值: {_fmt_cap(q.market_cap, tk.currency)}\n", style="dim")
    header.append("综合评分: ", style="bold")
    header.append(f"{report.overall_score:.1f}/100  ", style=_rating_color(report.rating))
    header.append(f"【{report.rating}】  ", style=_rating_color(report.rating))
    header.append(f"策略: {plan.action_label}  |  风险等级: {report.risk.risk_level}\n\n", style="bold cyan")
    header.append(report.executive_summary, style="white")

    console.print(Panel(header, title="[bold cyan]AlphaScope 股票深度调研决策看板[/bold cyan]", border_style="cyan", box=box.ROUNDED))

    # 2. 五维量化得分 + 操作计划双栏
    t_pillar = Table(title="五维量化评分", box=box.SIMPLE_HEAVY, show_header=True, header_style="bold cyan")
    t_pillar.add_column("维度", style="bold")
    t_pillar.add_column("得分", justify="right")
    t_pillar.add_column("可视化条", no_wrap=True)
    for dim, sc in report.pillar_scores.items():
        c = "green" if sc >= 65 else ("yellow" if sc >= 45 else "red")
        t_pillar.add_row(dim, f"[{c}]{sc:.1f}[/{c}]", f"[{c}]{_score_bar(sc)}[/{c}]")

    t_plan = Table(title="可执行投资操作计划", box=box.SIMPLE_HEAVY, show_header=False)
    t_plan.add_column("项目", style="bold cyan", width=14)
    t_plan.add_column("建议方案", style="white")
    t_plan.add_row("投资评级", f"[{_rating_color(report.rating)}]{report.rating} ({plan.action_label})[/{_rating_color(report.rating)}]")
    t_plan.add_row("理想买入区间", f"[bold green]{plan.ideal_buy_zone}[/bold green]")
    t_plan.add_row("风控止损价", f"[bold red]{_fmt_num(plan.stop_loss_price, ' ' + tk.currency)}[/bold red] ({_fmt_num(report.risk.stop_loss_pct, '%', 1, True)})")
    t_plan.add_row("保守/乐观目标", f"{_fmt_num(plan.target_price_conservative)} / {_fmt_num(plan.target_price_optimistic)} {tk.currency}")
    t_plan.add_row("建议仓位上限", f"{plan.suggested_position_pct}（风控上限 {report.risk.recommended_max_position_pct:.1f}%）")
    t_plan.add_row("潜在盈亏比", f"{plan.risk_reward_ratio:.2f} : 1" if plan.risk_reward_ratio is not None else "-")
    t_plan.add_row("持仓周期", plan.horizon)

    console.print(Columns([t_pillar, t_plan], expand=True))

    # 3. 交易纪律检查清单
    t_chk = Table(title="交易纪律检查清单 (daily_stock_analysis 范式)", box=box.ROUNDED, expand=True)
    t_chk.add_column("状态", width=4, justify="center")
    t_chk.add_column("检查项", style="bold", width=16)
    t_chk.add_column("当前状态值", width=24)
    t_chk.add_column("纪律解读")
    for item in report.checklist:
        color = {"pass": "green", "warn": "yellow", "fail": "red"}.get(item.status, "white")
        t_chk.add_row(f"[{color}]{item.symbol}[/{color}]", item.name, f"[{color}]{item.value}[/{color}]", item.detail)
    console.print(t_chk)

    # 4. 投资大师委员会投票
    t_master = Table(title="投资大师委员会投票 (ai-hedge-fund 多流派范式)", box=box.ROUNDED, expand=True)
    t_master.add_column("投资大师", style="bold", width=16)
    t_master.add_column("流派标签", style="dim", width=18)
    t_master.add_column("信号", width=6, justify="center")
    t_master.add_column("评分", justify="right", width=6)
    t_master.add_column("核心评语")
    for m in report.masters:
        mc = "green" if m.signal == "看多" else ("red" if m.signal == "看空" else "yellow")
        t_master.add_row(m.master_name, m.style_tag, f"[{mc}]{m.signal}[/{mc}]", f"[{mc}]{m.score:.1f}[/{mc}]", m.summary)
    console.print(t_master)

    # 5. 多空辩论双栏
    bull_txt = "\n".join(f"• {b}" for b in report.bull_case)
    bear_txt = "\n".join(f"• {b}" for b in report.bear_case)
    console.print(
        Columns(
            [
                Panel(bull_txt, title="[bold green]多头核心论据 (Bull Case)[/bold green]", border_style="green"),
                Panel(bear_txt, title="[bold red]空头风险与证伪点 (Bear Case)[/bold red]", border_style="red"),
            ],
            equal=True,
            expand=True,
        )
    )

    if saved_paths:
        lines = [f"[bold]{k.upper()}[/bold]: {v}" for k, v in saved_paths.items()]
        console.print(Panel("\n".join(lines), title="[bold cyan]已生成可视化研报文件[/bold cyan]", border_style="blue"))


def print_comparison_dashboard(reports: List[ResearchReport], saved_paths: Optional[Dict[str, str]] = None) -> None:
    """在终端打印多股横向对比排名表。"""
    console = _make_console()
    ranked = sorted(reports, key=lambda r: r.overall_score, reverse=True)
    tbl = Table(title="多股横向调研对比排名", box=box.ROUNDED, expand=True)
    tbl.add_column("排名", justify="center", no_wrap=True)
    tbl.add_column("标的", style="bold", no_wrap=True)
    tbl.add_column("市场", justify="center", no_wrap=True)
    tbl.add_column("最新价", justify="right", no_wrap=True)
    tbl.add_column("综合分", justify="right", no_wrap=True)
    tbl.add_column("评级", justify="center", no_wrap=True)
    tbl.add_column("ROE%", justify="right", no_wrap=True)
    tbl.add_column("PE-TTM", justify="right", no_wrap=True)
    tbl.add_column("估值空间", justify="right", no_wrap=True)
    tbl.add_column("趋势", justify="center", no_wrap=True)
    tbl.add_column("风险", justify="center", no_wrap=True)
    for idx, r in enumerate(ranked, 1):
        rc = _rating_color(r.rating)
        tbl.add_row(
            str(idx),
            f"{r.ticker.name} ({r.ticker.symbol})",
            r.ticker.market,
            f"{r.quote.price:.2f} {r.ticker.currency}",
            f"[{rc}]{r.overall_score:.1f}[/{rc}]",
            f"[{rc}]{r.rating}[/{rc}]",
            _fmt_num(r.fundamental.roe_pct, "%", 1),
            _fmt_num(r.valuation.pe_ttm, "x", 1),
            _fmt_num(r.valuation.upside_pct, "%", 1, True),
            r.technical.trend_status,
            r.risk.risk_level,
        )
    console.print(tbl)
    if saved_paths:
        lines = [f"[bold]{k.upper()}[/bold]: {v}" for k, v in saved_paths.items()]
        console.print(Panel("\n".join(lines), title="[bold cyan]已生成对比看板文件[/bold cyan]", border_style="blue"))


def print_health_table(checks: List[Dict[str, Any]]) -> None:
    """打印数据源与扩展接口健康检查表。"""
    console = _make_console()
    tbl = Table(title="数据接口与扩展配置健康检查", box=box.ROUNDED, expand=True)
    tbl.add_column("接口名称", style="bold")
    tbl.add_column("覆盖能力")
    tbl.add_column("密钥要求", width=16)
    tbl.add_column("状态", justify="center", width=12)
    tbl.add_column("延迟", justify="right", width=10)
    for c in checks:
        st = c["status"]
        color = "green" if st in ("OK", "CONFIGURED") else ("yellow" if st == "NOT_SET" else "red")
        label = {"OK": "✓ 正常", "CONFIGURED": "✓ 已配置", "NOT_SET": "○ 未配置", "FAIL": "✗ 异常"}.get(st, st)
        lat = f"{c['latency_ms']} ms" if c.get("latency_ms") else "-"
        tbl.add_row(c["name"], c["scope"], c["key_required"], f"[{color}]{label}[/{color}]", lat)
    console.print(tbl)
