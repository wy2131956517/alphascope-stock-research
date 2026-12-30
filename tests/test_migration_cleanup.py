"""旧工具页迁移收口回归测试：旧 HTML 不再生成、导出器不再回读旧 HTML、同步清单完整。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


class ToolJsonExportTests(unittest.TestCase):
    def test_write_tool_json_writes_and_mirrors(self) -> None:
        from stock_research.web import export_tools

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            docs = tmp / "docs"
            (tmp / "frontend").mkdir()
            with mock.patch.object(export_tools, "ROOT", tmp):
                out = export_tools.write_tool_json(docs, "demo", {"ok": True, "n": 1})
            self.assertTrue(out.exists())
            self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["n"], 1)
            mirror = tmp / "frontend" / "public" / "data" / "demo.json"
            self.assertTrue(mirror.exists())
            self.assertEqual(mirror.read_bytes(), out.read_bytes())

    def test_write_tool_json_can_skip_mirror(self) -> None:
        from stock_research.web import export_tools

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            docs = tmp / "docs"
            with mock.patch.object(export_tools, "ROOT", tmp):
                out = export_tools.write_tool_json(docs, "demo", {"ok": True}, mirror=False)
            self.assertTrue(out.exists())
            self.assertFalse((tmp / "frontend").exists())

    def test_exporters_no_longer_read_old_html(self) -> None:
        src = (ROOT / "stock_research" / "web" / "export_tools.py").read_text(encoding="utf-8")
        self.assertNotIn("_extract_embedded", src)
        self.assertNotIn("old_html", src)
        self.assertNotIn("const SC =", src)
        self.assertNotIn("window.THS_BOOT", src)


class LegacyRenderCleanupTests(unittest.TestCase):
    def test_site_builder_no_longer_writes_migrated_html(self) -> None:
        src = (ROOT / "stock_research" / "reporting" / "site_builder.py").read_text(encoding="utf-8")
        banned = [
            '(out_root / "screener.html").write_text',
            '(out_root / "strategies.html").write_text',
            '(out_root / "horizons.html").write_text',
            '(out_root / "capital.html").write_text',
            '(out_root / "paper.html").write_text',
            '(out_root / "portfolio.html").write_text',
            '(out_root / "valuation_map.html").write_text',
            '(out_root / "optimizer.html").write_text',
            '(out_root / "stock_calc.html").write_text',
            '(out_root / "stock_opt.html").write_text',
            '(out_root / "lhb.html").write_text',
            '(out_root / "history.html").write_text',
            '(out_root / "cloud_report.html").write_text',
            '(out_root / "build_plan.html").write_text',
            "def _render_portal_index",
        ]
        for token in banned:
            self.assertNotIn(token, src, f"site_builder 仍包含旧页面生成代码：{token}")
        # 仍在维护的仅剩 AI 建仓完整交互计算器（旧版大文件）
        self.assertIn('(out_root / "ai_plan.html").write_text', src)

    def test_quant_center_writer_only_updates_manifest(self) -> None:
        from stock_research.reporting import quant_center_site

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            docs = root / "docs"
            docs.mkdir(parents=True)
            data_dir = root / "stock_research" / "data"
            data_dir.mkdir(parents=True)
            (data_dir / "realtime_paper_state.json").write_text(
                json.dumps({"totals": {"equity": 123.0}, "updated_at": "2026-12-17 10:00:00"}),
                encoding="utf-8",
            )
            (data_dir / "validation_snapshot.json").write_text(
                json.dumps({"summary": {"pass": 2, "total": 5, "forward_days": 7, "forward_days_needed": 60}}),
                encoding="utf-8",
            )
            (docs / "manifest.json").write_text(json.dumps({"generated_at": "x"}), encoding="utf-8")
            out = quant_center_site.write_quant_center(root, docs_dir=docs, update_manifest=True)
            self.assertFalse((docs / "quant_center.html").exists())
            manifest = json.loads((docs / "manifest.json").read_text(encoding="utf-8"))
            qc = manifest.get("quant_center") or {}
            self.assertEqual(qc.get("page"), "quant-center")
            self.assertEqual(qc.get("validation_pass"), 2)
            self.assertEqual(qc.get("validation_total"), 5)
            self.assertEqual(out.name, "manifest.json")

    def test_refresh_scripts_do_not_write_old_html(self) -> None:
        for filename in ("refresh_paper.py", "refresh_validation.py", "refresh_ths_free.py", "broker.py"):
            src = (ROOT / filename).read_text(encoding="utf-8")
            # 只检查没有把页面写回旧 HTML 路径
            for bad in (
                '(docs / "paper.html").write_text',
                '(docs / "validation.html").write_text',
                'DOCS_PATH.write_text',
                '(DOCS / "broker.html")',
            ):
                self.assertNotIn(bad, src, f"{filename} 仍在写旧页面：{bad}")


class PortalOutputTests(unittest.TestCase):
    def test_sync_page_map_covers_migrated_routes(self) -> None:
        src = (ROOT / "frontend" / "scripts" / "sync-to-docs.mjs").read_text(encoding="utf-8")
        expected_targets = [
            "stock_calc.html",
            "stock_opt.html",
            "valuation_map.html",
            "sectors/index.html",
            "lhb.html",
            "history.html",
            "optimizer.html",
            "portfolio.html",
            "realtime_paper.html",
            "ths_data.html",
            "company_data.html",
            "broker.html",
            "cloud_report.html",
            "build_plan.html",
            "tools.html",
        ]
        for target in expected_targets:
            self.assertIn(f"target: '{target}'", src, f"sync-to-docs 缺少旧文件名接管：{target}")

    def test_tool_pages_and_json_exist_in_docs(self) -> None:
        tool_pages = [
            "stock_calc.html",
            "stock_opt.html",
            "valuation_map.html",
            "sectors/index.html",
            "lhb.html",
            "history.html",
            "optimizer.html",
            "portfolio.html",
            "realtime_paper.html",
            "ths_data.html",
            "company_data.html",
            "broker.html",
            "cloud_report.html",
            "build_plan.html",
            "tools.html",
        ]
        for rel in tool_pages:
            p = ROOT / "docs" / rel
            self.assertTrue(p.exists(), f"缺少新门户页面：docs/{rel}")
            text = p.read_text(encoding="utf-8")
            is_nuxt = "_nuxt/" in text
            is_spa_redirect = ("AlphaScope" in text) and ("location.replace" in text)
            self.assertTrue(
                is_nuxt or is_spa_redirect,
                f"docs/{rel} 既不是 Nuxt 产物也不是 AlphaScope SPA 跳转壳",
            )
            self.assertNotIn("window.THS_BOOT", text, f"docs/{rel} 仍残留旧版 THS_BOOT")
            self.assertNotIn("const SC =", text, f"docs/{rel} 仍残留旧版 const SC")
        self.assertFalse((ROOT / "docs" / "stock_opt_data").exists(), "旧 stock_opt_data 目录应已删除")
        details = list((ROOT / "docs" / "sectors").glob("*.html"))
        self.assertEqual([p.name for p in details], ["index.html"], "旧板块详情页应已删除")

        json_required = {
            "stock-calc.json": ("plans",),
            "stock-opt.json": ("items",),
            "valuation-map.json": ("rows",),
            "sectors.json": ("sectors",),
            "lhb.json": ("today",),
            "history.json": ("summary",),
            "optimizer.json": ("report",),
            "portfolio.json": ("report",),
            "realtime-paper.json": ("accounts",),
            "ths-data.json": ("stocks", "reports", "news", "wencai"),
        }
        for name, keys in json_required.items():
            p = ROOT / "docs" / "data" / name
            self.assertTrue(p.exists(), f"缺少 docs/data/{name}")
            payload = json.loads(p.read_text(encoding="utf-8"))
            for key in keys:
                self.assertIn(key, payload, f"{name} 缺少字段 {key}")

    def test_home_uses_nuxt_shell_and_groups_tools(self) -> None:
        html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<div id="root"></div>', html)
        self.assertIn("./assets/index-", html)
        self.assertIn(".js", html)
        self.assertIn(".css", html)
        self.assertNotIn('id="pp-sector"', html)
        vue = (ROOT / "frontend" / "app" / "pages" / "index.vue").read_text(encoding="utf-8")
        self.assertIn("flow-grid", vue)
        self.assertIn("market-bar", vue)
        self.assertIn("/stock-calc?symbol=", vue)
        self.assertEqual(vue.count("已迁移页面"), 0)

    def test_large_tool_data_are_sharded_for_lazy_loading(self) -> None:
        """列表首屏只加载索引，单股明细与公司行情按分片懒加载。"""
        data = ROOT / "docs" / "data"

        calc = json.loads((data / "stock-calc.json").read_text(encoding="utf-8"))
        self.assertGreater(calc.get("detail_shard_count", 0), 0)
        self.assertTrue(calc["plans"])
        self.assertNotIn("batches", calc["plans"][0], "建仓索引不应携带分批明细")
        calc_symbols = {p["symbol"] for p in calc["plans"]}
        full_calc = []
        for i in range(calc["detail_shard_count"]):
            shard = json.loads((data / "stock-calc-details" / f"shard_{i:03d}.json").read_text(encoding="utf-8"))
            full_calc.extend(shard)
        self.assertEqual({p["symbol"] for p in full_calc}, calc_symbols)
        self.assertTrue(all("batches" in p and "t" in p for p in full_calc))

        opt = json.loads((data / "stock-opt.json").read_text(encoding="utf-8"))
        self.assertGreater(opt.get("detail_shard_count", 0), 0)
        self.assertTrue(opt["items"])
        self.assertNotIn("verdict", opt["items"][0], "回测索引不应携带长结论")
        opt_symbols = {p["symbol"] for p in opt["items"]}
        full_opt = []
        for i in range(opt["detail_shard_count"]):
            shard = json.loads((data / "stock-opt-details" / f"shard_{i:03d}.json").read_text(encoding="utf-8"))
            full_opt.extend(shard)
        self.assertEqual({p["symbol"] for p in full_opt}, opt_symbols)
        self.assertTrue(all("verdict" in p and "data" in p for p in full_opt))

        idx = json.loads((data / "companies" / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(idx.get("quote_fields"), ["price", "pct", "mcap", "pe"])
        self.assertNotIn("price", idx["fields"], "公司核心索引不应内联行情列")
        self.assertGreater(len(idx["items"]), 1000)
        qdir = data / "companies" / "quotes"
        quote_files = sorted(qdir.glob("shard_*.json"))
        self.assertGreater(len(quote_files), 0)
        total_quotes = 0
        for f in quote_files:
            rows = json.loads(f.read_text(encoding="utf-8"))
            self.assertTrue(all(len(r) == 4 for r in rows))
            total_quotes += len(rows)
        self.assertEqual(total_quotes, len(idx["items"]))

    def test_site_essentials_and_ci_exist(self) -> None:
        self.assertTrue((ROOT / ".github" / "workflows" / "ci.yml").exists())
        self.assertTrue((ROOT / "frontend" / "public" / "robots.txt").exists())
        self.assertTrue((ROOT / "frontend" / "public" / "sitemap.xml").exists())
        sync = (ROOT / "frontend" / "scripts" / "sync-data.mjs").read_text(encoding="utf-8")
        self.assertIn("stock-calc-details", sync)
        self.assertIn("stock-opt-details", sync)
        sync_docs = (ROOT / "frontend" / "scripts" / "sync-to-docs.mjs").read_text(encoding="utf-8")
        self.assertIn("robots.txt", sync_docs)
        self.assertIn("404.html", sync_docs)

    def test_ai_plan_page_has_no_placeholder_scripts(self) -> None:
        from stock_research.reporting.ai_plan_site import render_ai_plan_page

        with tempfile.TemporaryDirectory() as td:
            docs = Path(td)
            html = render_ai_plan_page({"meta": {"updated_at": "2026-12-17"}}, "2026-12-17", [], docs_dir=docs)
            self.assertNotIn("__PRELUDE__", html)
            self.assertNotIn("__APP_JS__", html)
            self.assertNotIn("window.__BP_DATA=", html)
            self.assertIn('src="assets/ai_plan_boot.js"', html)
            self.assertIn('src="assets/ai_plan_app.js"', html)
            self.assertIn('rel="icon"', html)
            self.assertTrue((docs / "assets" / "ai_plan_boot.js").exists())
            self.assertTrue((docs / "assets" / "ai_plan_app.js").exists())
            self.assertTrue((docs / "assets" / "ai_plan_app.css").exists())
        # 仓库内实际产物同样不能残留占位符
        real = (ROOT / "docs" / "ai_plan.html").read_text(encoding="utf-8")
        self.assertNotIn("__PRELUDE__", real)
        self.assertNotIn("__APP_JS__", real)
        self.assertNotIn("window.__BP_DATA=", real)
        # AlphaScope 重定向壳与主 SPA 预加载检查
        company = (ROOT / "docs" / "company_data.html").read_text(encoding="utf-8")
        self.assertIn("#/companies", company)
        index_html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertIn('rel="modulepreload"', index_html)
        self.assertTrue((ROOT / "docs" / "favicon.svg").exists())


if __name__ == "__main__":
    unittest.main()