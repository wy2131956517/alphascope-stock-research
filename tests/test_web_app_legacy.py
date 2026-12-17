"""旧动态端 web_app 收敛后的兼容回归测试（标准库 unittest，不联网、不整站重建）。

覆盖：
- 导入 web_app 不触发整站重建；``create_app(build_on_start=False)`` 不重建，
  ``build_on_start=True`` 恰好调用一次重建回调；
- ``/`` 重定向到 ``/portal/``，``/portal`` 静态挂载存在；
- ``/view/{filename}`` 校验通过后重定向 ``/reports/<file>``，路径穿越 / 非 html /
  不存在文件返回 404，且响应不含任何注入脚本；
- ``/api/research``：空 query → 400；合法 fake 输入 → 200 结构且落盘 html/md/json、
  重建回调调用一次；解析失败 → 404；
- ``/api/manifest``：正常读取 JSON；缺失时先触发重建回调；
- ``/api/search``：返回候选列表结构。

运行：
    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import HTTPException  # noqa: E402
from fastapi.responses import FileResponse, RedirectResponse  # noqa: E402

from stock_research.api.routers.research import (  # noqa: E402
    ResearchRequest,
    build_research_router,
)
from stock_research.models import ResolvedTicker  # noqa: E402
from stock_research.services import research as research_mod  # noqa: E402
from stock_research.services.research import (  # noqa: E402
    ResearchResolveError,
    ResearchService,
)


# --------------------------------------------------------------------------- #
# fake 依赖
# --------------------------------------------------------------------------- #


def _make_ticker(symbol: str = "600519", name: str = "贵州茅台", market: str = "A") -> ResolvedTicker:
    return ResolvedTicker(
        query=symbol,
        symbol=symbol,
        name=name,
        market=market,
        exchange="SH" if market == "A" else "US",
        currency="CNY" if market == "A" else "USD",
        eastmoney_secid=f"1.{symbol}",
        tencent_code=f"sh{symbol}",
        yahoo_symbol=f"{symbol}.SS",
    )


class _FakeQuote:
    price: float = 12.34


class _FakeReport:
    """最小研报对象：只承载服务编排与响应结构所需字段。"""

    def __init__(self, ticker: ResolvedTicker) -> None:
        self.ticker = ticker
        self.quote = _FakeQuote()
        self.overall_score = 72.5
        self.rating = "建议买入"

    def to_dict(self) -> Dict[str, Any]:
        return {"ticker": self.ticker.symbol, "price": self.quote.price}


class _FakeResolver:
    def __init__(self, tickers: List[ResolvedTicker], fail: bool = False) -> None:
        self._tickers = tickers
        self._fail = fail

    def resolve(self, query: str) -> ResolvedTicker:
        if self._fail:
            raise RuntimeError("无法解析标的")
        return self._tickers[0]

    def resolve_with_siblings(self, query: str) -> List[ResolvedTicker]:
        if self._fail:
            raise RuntimeError("无法解析标的")
        return list(self._tickers)

    def search_candidates(self, query: str, limit: int = 8) -> List[ResolvedTicker]:
        return list(self._tickers[:limit])


class _FakeAggregator:
    def __init__(self, tickers: List[ResolvedTicker], fail: bool = False) -> None:
        self.resolver = _FakeResolver(tickers, fail=fail)
        self.fetched: List[ResolvedTicker] = []

    def fetch_bundle_for_ticker(self, ticker: ResolvedTicker, use_cache: bool = True) -> Dict[str, Any]:
        self.fetched.append(ticker)
        return {"ticker": ticker}


class _FakeSynthesizer:
    def __init__(self, ticker: ResolvedTicker) -> None:
        self._ticker = ticker

    def analyze(self, bundle: Dict[str, Any]) -> _FakeReport:
        return _FakeReport(self._ticker)


class _FakeConfig:
    """轻量配置桩：满足服务/工厂对 config 属性的读取。"""

    def __init__(self, root_dir: Path, output_dir: Path, timeout: int = 5) -> None:
        self.root_dir = root_dir
        self.output_dir = output_dir
        self.timeout = timeout


class _Sandbox:
    """临时目录 + fake 依赖 + 重建回调计数的组装件。"""

    def __init__(self, fail_resolve: bool = False) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.root_dir = base / "site"
        self.docs_dir = self.root_dir / "docs"
        self.output_dir = base / "reports"
        self.docs_dir.mkdir(parents=True)
        self.output_dir.mkdir(parents=True)
        (self.docs_dir / "index.html").write_text("<html><title>portal</title></html>", encoding="utf-8")

        self.ticker = _make_ticker()
        self.aggregator = _FakeAggregator([self.ticker], fail=fail_resolve)
        self.synthesizer = _FakeSynthesizer(self.ticker)
        self.config = _FakeConfig(self.root_dir, self.output_dir)
        self.rebuild_count = 0

        def rebuilder() -> None:
            self.rebuild_count += 1

        self.rebuilder = rebuilder
        self.service = ResearchService(
            aggregator=self.aggregator,
            synthesizer=self.synthesizer,
            config=self.config,
            site_rebuilder=rebuilder,
            fx_fetcher=lambda timeout: {"USD": 7.2, "HKD": 0.92},
        )

    def cleanup(self) -> None:
        self._tmp.cleanup()


def _make_app(sandbox: _Sandbox, build_on_start: bool = False):
    """在沙箱上构建应用；需要外部计数器时由测试自行 patch web_app.build_static_site。"""
    import web_app  # noqa: PLC0415

    return web_app.create_app(
        config=sandbox.config,
        aggregator=sandbox.aggregator,
        synthesizer=sandbox.synthesizer,
        service=sandbox.service,
        build_on_start=build_on_start,
    )


def _route_endpoint(app, path: str, method: Optional[str] = None):
    for route in app.routes:
        if getattr(route, "path", None) != path:
            continue
        if method is None or getattr(route, "methods", None) is None or method in route.methods:
            return route.endpoint
    raise LookupError(f"未找到路由 {path}")


# --------------------------------------------------------------------------- #
# 用例
# --------------------------------------------------------------------------- #


class TestAppFactory(unittest.TestCase):
    def setUp(self) -> None:
        self.sandbox = _Sandbox()

    def tearDown(self) -> None:
        self.sandbox.cleanup()

    def test_create_app_does_not_build_site(self) -> None:
        import web_app  # noqa: PLC0415

        calls: List[int] = []
        original = web_app.build_static_site
        web_app.build_static_site = lambda cfg: calls.append(1)  # type: ignore[assignment]
        try:
            app = _make_app(self.sandbox, build_on_start=False)
            self.assertEqual(len(calls), 0)
            self.assertIsNotNone(app)
        finally:
            web_app.build_static_site = original

    def test_build_on_start_invokes_rebuilder_once(self) -> None:
        import web_app  # noqa: PLC0415

        calls: List[int] = []
        original = web_app.build_static_site
        web_app.build_static_site = lambda cfg: calls.append(1)  # type: ignore[assignment]
        try:
            app = _make_app(self.sandbox, build_on_start=True)
            self.assertEqual(len(calls), 1)
        finally:
            web_app.build_static_site = original

    def test_home_redirects_to_portal(self) -> None:
        app = _make_app(self.sandbox)
        endpoint = _route_endpoint(app, "/")
        resp = endpoint()
        self.assertIsInstance(resp, RedirectResponse)
        self.assertEqual(resp.status_code, 307)
        self.assertEqual(resp.headers["location"], "/portal/")
        self.assertEqual(resp.body, b"")

    def test_portal_mount_exists(self) -> None:
        app = _make_app(self.sandbox)
        mounted = [
            getattr(r, "name", "")
            for r in app.routes
            if getattr(r, "path", None) == "/portal"
        ]
        self.assertIn("portal", mounted)

    def test_view_existing_html_serves_file_directly(self) -> None:
        html_file = self.sandbox.output_dir / "600519_A_20261217.html"
        html_file.write_text("<html>report</html>", encoding="utf-8")
        app = _make_app(self.sandbox)
        endpoint = _route_endpoint(app, "/view/{filename}")
        resp = endpoint("600519_A_20261217.html")
        self.assertIsInstance(resp, FileResponse)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/html", resp.media_type)
        self.assertEqual(Path(resp.path), html_file)
        self.assertNotIn("location", {k.lower() for k in resp.headers.keys()})

    def test_view_rejects_traversal_non_html_and_missing(self) -> None:
        app = _make_app(self.sandbox)
        endpoint = _route_endpoint(app, "/view/{filename}")
        # 路径穿越：目录分量被 Path.name 剥离，目标文件不存在 → 404
        with self.assertRaises(HTTPException) as ctx:
            endpoint("../secret.html")
        self.assertEqual(ctx.exception.status_code, 404)
        # 非 html 后缀 → 404
        with self.assertRaises(HTTPException) as ctx:
            endpoint("note.md")
        self.assertEqual(ctx.exception.status_code, 404)
        # 不存在的 html → 404
        with self.assertRaises(HTTPException) as ctx:
            endpoint("nope.html")
        self.assertEqual(ctx.exception.status_code, 404)

    def test_view_response_is_not_injected(self) -> None:
        html_file = self.sandbox.output_dir / "A.html"
        html_file.write_text("<html>report</html>", encoding="utf-8")
        app = _make_app(self.sandbox)
        endpoint = _route_endpoint(app, "/view/{filename}")
        resp = endpoint("A.html")
        self.assertIsInstance(resp, FileResponse)
        # 直出挂载：不附加跳转 Location，正文逐字节一致性由 E2E 用例校验。
        self.assertNotIn("location", {k.lower() for k in resp.headers.keys()})


class TestResearchService(unittest.TestCase):
    def setUp(self) -> None:
        self.sandbox = _Sandbox()
        # 隔离真实渲染器：测试只校验编排与落盘，不跑 HTML/Markdown 模板。
        self._patches = [
            (research_mod, "render_html_report", lambda rep: "<html>rendered</html>"),
            (research_mod, "render_markdown_report", lambda rep: "# rendered"),
            (research_mod, "render_comparison_html", lambda **kw: "<cmp>"),
            (research_mod, "render_comparison_markdown", lambda **kw: "# cmp"),
        ]
        self._originals = []
        for mod, name, fake in self._patches:
            self._originals.append((mod, name, getattr(mod, name)))
            setattr(mod, name, fake)

    def tearDown(self) -> None:
        for mod, name, original in self._originals:
            setattr(mod, name, original)
        self.sandbox.cleanup()

    def test_research_empty_query_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            self.sandbox.service.run_research("   ")

    def test_research_ok_writes_three_files_and_rebuilds(self) -> None:
        payload = self.sandbox.service.run_research("600519", include_cross=True, no_cache=False)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["primary_url"], payload["items"][0]["report_url"])
        item = payload["items"][0]
        self.assertTrue(item["report_url"].startswith("/view/"))
        self.assertEqual(item["symbol"], "600519")
        self.assertEqual(item["market"], "A")
        self.assertEqual(item["currency"], "CNY")
        self.assertEqual(item["price"], 12.34)

        files = [p.name for p in self.sandbox.output_dir.iterdir()]
        self.assertTrue(any(f.endswith(".html") for f in files))
        self.assertTrue(any(f.endswith(".md") for f in files))
        self.assertTrue(any(f.endswith(".json") for f in files))
        self.assertEqual(self.sandbox.rebuild_count, 1)

    def test_research_resolve_failure_raises(self) -> None:
        failing = _Sandbox(fail_resolve=True)
        try:
            with self.assertRaises(ResearchResolveError):
                failing.service.run_research("不存在的标的")
        finally:
            failing.cleanup()

    def test_manifest_reads_json(self) -> None:
        manifest = {"stocks": [{"symbol": "600519"}], "generated_at": "2026-12-17"}
        (self.sandbox.docs_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
        )
        data = self.sandbox.service.read_manifest()
        self.assertEqual(data["stocks"][0]["symbol"], "600519")
        self.assertEqual(self.sandbox.rebuild_count, 0)

    def test_manifest_missing_triggers_rebuilder(self) -> None:
        def write_manifest() -> None:
            self.sandbox.rebuild_count += 1
            (self.sandbox.docs_dir / "manifest.json").write_text(
                json.dumps({"stocks": []}, ensure_ascii=False), encoding="utf-8"
            )

        self.sandbox.service._site_rebuilder = write_manifest  # noqa: SLF001
        data = self.sandbox.service.read_manifest()
        self.assertEqual(self.sandbox.rebuild_count, 1)
        self.assertEqual(data["stocks"], [])

    def test_search_candidates_structure(self) -> None:
        cands = self.sandbox.service.search_candidates("茅台", limit=8)
        self.assertEqual(len(cands), 1)
        self.assertEqual(
            set(cands[0].keys()), {"symbol", "name", "market", "currency"}
        )


class TestLegacyRouter(unittest.TestCase):
    def setUp(self) -> None:
        self.sandbox = _Sandbox()
        self.router = build_research_router(self.sandbox.service, self.sandbox.aggregator)

    def tearDown(self) -> None:
        self.sandbox.cleanup()

    def _endpoint(self, path: str):
        for route in self.router.routes:
            if route.path == path:
                return route.endpoint
        raise LookupError(path)

    def test_research_empty_returns_400(self) -> None:
        endpoint = self._endpoint("/api/research")
        with self.assertRaises(HTTPException) as ctx:
            endpoint(ResearchRequest(query=""))
        self.assertEqual(ctx.exception.status_code, 400)

    def test_research_resolve_failure_returns_404(self) -> None:
        failing = _Sandbox(fail_resolve=True)
        router = build_research_router(failing.service, failing.aggregator)
        try:
            endpoint = next(r.endpoint for r in router.routes if r.path == "/api/research")
            with self.assertRaises(HTTPException) as ctx:
                endpoint(ResearchRequest(query="不存在的标的"))
            self.assertEqual(ctx.exception.status_code, 404)
        finally:
            failing.cleanup()

    def test_search_returns_candidate_list(self) -> None:
        endpoint = self._endpoint("/api/search")
        resp = endpoint(q="茅台")
        data = json.loads(resp.body.decode("utf-8"))
        self.assertIsInstance(data, list)
        self.assertEqual(data[0]["symbol"], "600519")


# --------------------------------------------------------------------------- #
# 可选：httpx 可用时的 TestClient 端到端小用例
# --------------------------------------------------------------------------- #

try:  # pragma: no cover - 取决于环境是否安装 httpx
    import httpx  # noqa: F401

    HAS_HTTPX = True
except ImportError:  # pragma: no cover
    HAS_HTTPX = False


@unittest.skipUnless(HAS_HTTPX, "httpx 未安装，跳过 TestClient 端到端用例")
class TestLegacyAppE2E(unittest.TestCase):
    def setUp(self) -> None:
        from fastapi.testclient import TestClient  # noqa: PLC0415

        self.sandbox = _Sandbox()
        self.app = _make_app(self.sandbox)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.sandbox.cleanup()

    def test_root_redirects_to_portal(self) -> None:
        resp = self.client.get("/", follow_redirects=False)
        self.assertEqual(resp.status_code, 307)
        self.assertEqual(resp.headers["location"], "/portal/")

    def test_portal_index_served(self) -> None:
        resp = self.client.get("/portal/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("portal", resp.text)

    def test_clean_route_without_extension_maps_to_html(self) -> None:
        """本地预览时 /portal/screener 应能命中 docs/screener.html（不再 404）。"""
        (self.sandbox.docs_dir / "screener.html").write_text("<html>screener page</html>", encoding="utf-8")
        for path in ("/portal/screener", "/alphascope-stock-research/screener"):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200)
            self.assertIn("screener page", resp.text)

    def test_clean_route_payload_served(self) -> None:
        """SSG 预渲染页会请求 <route>/_payload.json，本地路由目录也必须可访问。"""
        route_dir = self.sandbox.docs_dir / "screener"
        route_dir.mkdir(parents=True, exist_ok=True)
        (route_dir / "_payload.json").write_text('{"ok": true}', encoding="utf-8")
        resp = self.client.get("/alphascope-stock-research/screener/_payload.json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"ok": True})

    def test_health_endpoint(self) -> None:
        resp = self.client.get("/api/v1/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "ok")

    def test_view_serves_original_html_byte_identical(self) -> None:
        raw = "<html><body>original 研报</body></html>"
        (self.sandbox.output_dir / "A.html").write_text(raw, encoding="utf-8")
        resp = self.client.get("/view/A.html")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/html", resp.headers["content-type"])
        self.assertEqual(resp.content, raw.encode("utf-8"))
        self.assertNotIn(b"live-form", resp.content)
        self.assertNotIn(b"<script", resp.content)

    def test_reports_mount_still_serves_file(self) -> None:
        (self.sandbox.output_dir / "B.html").write_text("<html>reports</html>", encoding="utf-8")
        resp = self.client.get("/reports/B.html")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/html", resp.headers["content-type"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
