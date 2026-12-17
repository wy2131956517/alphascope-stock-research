"""调研业务服务层：把旧 ``web_app.py`` 中 ``/api/research`` 的编排逻辑下沉为纯业务代码。

本模块不依赖 FastAPI / 路由层；站点重建、汇率拉取等外部副作用均通过构造函数
注入可替换的回调，便于在单元测试中以 fake 替代，且不会在导入模块时触发整站重建。
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from ..analysis import ResearchSynthesizer
from ..models import ResearchReport, ResolvedTicker
from ..providers import DataAggregator
from ..providers.fx import fetch_fx_rates_to_cny
from ..reporting import (
    render_comparison_html,
    render_comparison_markdown,
    render_html_report,
    render_markdown_report,
)
from ..reporting.site_builder import build_static_site

#: 查询分隔符：空白 / 中英文逗号 / 分号
_QUERY_SPLIT_RE = re.compile(r"[\s,，;；]+")


class ResearchResolveError(Exception):
    """标的解析失败（路由器据此映射为 404）。"""


def _default_site_rebuilder(cfg: Any) -> None:
    build_static_site(cfg)


def _default_fx_fetcher(timeout: int) -> Dict[str, float]:
    return fetch_fx_rates_to_cny(timeout=timeout)


class ResearchService:
    """单次调研编排：解析标的 → 拉取数据包 → 综合分析 → 落盘 html/md/json → 重建站点。"""

    def __init__(
        self,
        aggregator: DataAggregator,
        synthesizer: ResearchSynthesizer,
        config: Any,
        site_rebuilder: Optional[Callable[[], None]] = None,
        fx_fetcher: Optional[Callable[[int], Dict[str, float]]] = None,
    ) -> None:
        self._aggregator = aggregator
        self._synthesizer = synthesizer
        self._cfg = config
        self._output_dir: Path = Path(config.output_dir)
        # 默认回调绑定到真实 config；测试可注入 fake 计数函数。
        self._site_rebuilder: Callable[[], None] = (
            site_rebuilder if site_rebuilder is not None else lambda: _default_site_rebuilder(config)
        )
        self._fx_fetcher: Callable[[int], Dict[str, float]] = (
            fx_fetcher if fx_fetcher is not None else _default_fx_fetcher
        )

    # ------------------------------------------------------------------ #
    # 只读属性
    # ------------------------------------------------------------------ #

    @property
    def output_dir(self) -> Path:
        return self._output_dir

    @property
    def manifest_path(self) -> Path:
        return Path(self._cfg.root_dir) / "docs" / "manifest.json"

    # ------------------------------------------------------------------ #
    # 业务方法
    # ------------------------------------------------------------------ #

    def read_manifest(self) -> Dict[str, Any]:
        """读取 docs/manifest.json；缺失时先触发站点重建，再读取。"""
        path = self.manifest_path
        if not path.exists():
            self._site_rebuilder()
        return json.loads(path.read_text(encoding="utf-8"))

    def search_candidates(self, query: str, limit: int = 8) -> List[Dict[str, str]]:
        """候选标的检索，返回与旧版一致的轻量结构。"""
        cands = self._aggregator.resolver.search_candidates(query, limit=limit)
        return [
            {"symbol": c.symbol, "name": c.name, "market": c.market, "currency": c.currency}
            for c in cands
        ]

    def save_report_files(self, report: ResearchReport) -> Dict[str, str]:
        """把单份研报落盘为 html / md / json 三个文件，返回文件名映射。"""
        stamp = datetime.now().strftime("%Y%m%d")
        safe_sym = report.ticker.symbol.replace("/", "_").replace(".", "_")
        stem = f"{safe_sym}_{report.ticker.market}_{stamp}"

        html_name = f"{stem}.html"
        md_name = f"{stem}.md"
        json_name = f"{stem}.json"

        (self._output_dir / html_name).write_text(render_html_report(report), encoding="utf-8")
        (self._output_dir / md_name).write_text(render_markdown_report(report), encoding="utf-8")
        (self._output_dir / json_name).write_text(
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return {"html": html_name, "md": md_name, "json": json_name}

    def run_research(self, query: str, include_cross: bool = True, no_cache: bool = False) -> Dict[str, Any]:
        """执行一次调研，返回结构与旧版 ``/api/research`` 完全一致。

        返回键：``ok`` / ``primary_url`` / ``count`` / ``items``。
        空输入抛 :class:`ValueError`；解析不到标的抛 :class:`ResearchResolveError`。
        """
        if not query or not query.strip():
            raise ValueError("请输入至少一个股票代码或中文简称")

        raw_items = [x.strip() for x in _QUERY_SPLIT_RE.split(query.strip()) if x.strip()]
        if not raw_items:
            raise ValueError("请输入至少一个股票代码或中文简称")

        queue: List[ResolvedTicker] = []
        seen = set()
        same_company_label = ""
        tag = "compare"

        for raw in raw_items:
            try:
                sibs = (
                    self._aggregator.resolver.resolve_with_siblings(raw)
                    if include_cross
                    else [self._aggregator.resolver.resolve(raw)]
                )
            except Exception as exc:  # 解析层异常统一转为业务 404 语义
                raise ResearchResolveError(str(exc)) from exc

            if len(sibs) > 1 and len(raw_items) == 1:
                same_company_label = sibs[0].name
                tag = f"cross_{sibs[0].symbol}"

            for tk in sibs:
                key = (tk.market, tk.symbol.upper())
                if key not in seen:
                    seen.add(key)
                    queue.append(tk)

        reports: List[ResearchReport] = []
        html_links: Dict[str, str] = {}
        items_out: List[Dict[str, Any]] = []

        for tk in queue:
            bundle = self._aggregator.fetch_bundle_for_ticker(tk, use_cache=not no_cache)
            rep = self._synthesizer.analyze(bundle)
            saved = self.save_report_files(rep)
            reports.append(rep)
            html_links[f"{rep.ticker.market}:{rep.ticker.symbol}"] = saved["html"]
            items_out.append(
                {
                    "name": rep.ticker.name,
                    "symbol": rep.ticker.symbol,
                    "market": rep.ticker.market,
                    "price": rep.quote.price,
                    "currency": rep.ticker.currency,
                    "overall_score": rep.overall_score,
                    "rating": rep.rating,
                    "report_url": f"/view/{saved['html']}",
                }
            )

        primary_url = items_out[0]["report_url"]
        if len(reports) >= 2:
            fx = self._fx_fetcher(self._cfg.timeout)
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            cmp_html = f"{tag}_{stamp}.html"
            cmp_md = f"{tag}_{stamp}.md"
            (self._output_dir / cmp_html).write_text(
                render_comparison_html(
                    reports,
                    report_links=html_links,
                    fx_to_cny=fx,
                    same_company_label=same_company_label,
                ),
                encoding="utf-8",
            )
            (self._output_dir / cmp_md).write_text(
                render_comparison_markdown(
                    reports, fx_to_cny=fx, same_company_label=same_company_label
                ),
                encoding="utf-8",
            )
            primary_url = f"/view/{cmp_html}"

        # 调研完成后同步刷新 docs/ 静态站点（测试中可被 fake 替换）。
        self._site_rebuilder()

        return {
            "ok": True,
            "primary_url": primary_url,
            "count": len(items_out),
            "items": items_out,
        }

    #: 兼容别名：与旧服务编排习惯一致的入口名。
    def run(self, query: str, include_cross: bool = True, no_cache: bool = False) -> Dict[str, Any]:
        return self.run_research(query, include_cross=include_cross, no_cache=no_cache)
