"""研报库索引（reports）分层契约回归测试（标准库 unittest，无额外依赖、不联网）。

运行：
    .venv\\Scripts\\python.exe -m unittest tests.test_reports_contract -v
    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stock_research.api.routers import reports as reports_router  # noqa: E402
from stock_research.repositories.portal import PortalRepository  # noqa: E402
from stock_research.schemas.reports import ReportIndexItem, ReportIndexPayload  # noqa: E402
from stock_research.services.reports import ReportIndexService  # noqa: E402


@unittest.skipUnless((ROOT / "docs" / "manifest.json").exists(), "缺少 docs/manifest.json")
class TestReportsContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.repo = PortalRepository(root_dir=ROOT)
        cls.service = ReportIndexService(cls.repo)
        cls.payload = cls.service.get_payload(force=True)
        cls.manifest = json.loads((ROOT / "docs" / "manifest.json").read_text(encoding="utf-8"))
        cls.manifest_stocks = [s for s in cls.manifest["stocks"] if isinstance(s, dict)]
        cls.reports_dir = ROOT / "docs" / "reports"

    # ------------------------------------------------------------ 真实快照校验
    def test_payload_shape(self) -> None:
        self.assertIsInstance(self.payload, ReportIndexPayload)
        self.assertEqual(self.payload.report_index.total, 644)
        self.assertEqual(len(self.payload.report_index.items), len(self.manifest_stocks))
        self.assertEqual(self.payload.report_index.total, len(self.payload.report_index.items))
        self.assertEqual(self.payload.generated_at, self.manifest.get("generated_at"))
        self.assertEqual(self.payload.data_asof, self.manifest.get("data_asof"))

    def test_market_counts(self) -> None:
        by_market = {m.market: m.count for m in self.payload.report_index.by_market}
        self.assertEqual(by_market, {"A": 603, "HK": 25, "US": 16})

    def test_sector_count(self) -> None:
        by_sector = self.payload.report_index.by_sector
        self.assertEqual(len(by_sector), 22)
        total = sum(s.count for s in by_sector)
        self.assertEqual(total, self.payload.report_index.total)

    def test_all_reports_exist(self) -> None:
        items = self.payload.report_index.items
        missing = [it.symbol for it in items if not it.exists]
        # 真实快照：644 份研报产物应全部存在；若个别缺失，这里如实列出符号便于排查。
        self.assertEqual(len(missing), 0, f"缺失研报：{missing}")

    def test_report_href_format_and_file_exists(self) -> None:
        for it in self.payload.report_index.items:
            if it.exists:
                self.assertTrue(it.report_file)
                self.assertTrue(str(it.report_href).startswith("reports/"))
                fname = str(it.report_href).split("/", 1)[1]
                self.assertEqual(fname, it.report_file)
                self.assertTrue((self.reports_dir / fname).is_file())
            else:
                self.assertIsNone(it.report_href)
                self.assertFalse(it.exists)

    def test_market_and_sector_keys_complete(self) -> None:
        market_map = {m.market: m.count for m in self.payload.report_index.by_market}
        sector_map = {s.sector_id: s.count for s in self.payload.report_index.by_sector}
        market_items: dict = {}
        sector_items: dict = {}
        for it in self.payload.report_index.items:
            mk = it.market or "未知"
            market_items[mk] = market_items.get(mk, 0) + 1
            sk = it.sector_id or ""
            sector_items[sk] = sector_items.get(sk, 0) + 1
        for key, n in market_items.items():
            self.assertEqual(market_map[key], n)
        for key, n in sector_items.items():
            self.assertEqual(sector_map[key], n)
        # 板块条目均带展示名称
        for sector in self.payload.report_index.by_sector:
            self.assertIsNotNone(sector.sector_name)

    # ------------------------------------------------------------ 键集合与精简口径
    def test_dump_keeps_index_fields(self) -> None:
        """条目只携带索引字段（不搬运整行），且与 manifest 逐条对齐。"""
        expected = (
            "symbol",
            "name",
            "market",
            "board",
            "industry",
            "sector_id",
            "sector_name",
            "rating",
            "overall_score",
            "trade_date",
            "report_file",
            "report_href",
            "exists",
        )
        dumped = self.payload.report_index.model_dump()
        for key in ("total", "by_market", "by_sector", "items"):
            self.assertIn(key, dumped)
        self.assertEqual(len(dumped["items"]), len(self.manifest_stocks))
        for dumped_item, man_item in zip(dumped["items"], self.manifest_stocks):
            for key in expected:
                self.assertIn(key, dumped_item, key)
            self.assertEqual(dumped_item["symbol"], man_item["symbol"])
            self.assertEqual(dumped_item["name"], man_item["name"])
            self.assertEqual(dumped_item["report_file"], man_item["report_file"])
            # 精简口径：不搬运 manifest 整行其余 ~100 个字段
            self.assertEqual(set(dumped_item.keys()), set(expected))

    # ------------------------------------------------------------ 服务与路由
    def test_service_is_cached(self) -> None:
        a = self.service.get_payload()
        b = self.service.get_payload()
        self.assertIs(a, b)

    def test_force_rebuild_returns_new_object(self) -> None:
        fresh = self.service.get_payload(force=True)
        self.assertIsNot(fresh, self.payload)
        self.assertEqual(fresh.report_index.total, self.payload.report_index.total)
        self.assertEqual(len(fresh.report_index.items), len(self.payload.report_index.items))

    def test_router_returns_same_model(self) -> None:
        got = reports_router.get_report_index(self.service)
        self.assertIsInstance(got, ReportIndexPayload)
        self.assertEqual(got.report_index.total, self.payload.report_index.total)
        self.assertEqual(len(got.report_index.items), len(self.payload.report_index.items))
        self.assertEqual(got.report_index.items[0].symbol, self.payload.report_index.items[0].symbol)

    def test_router_dependency_builds_service(self) -> None:
        service = reports_router.get_report_index_service()
        self.assertIsInstance(service, ReportIndexService)
        payload = service.get_payload()
        self.assertIsInstance(payload, ReportIndexPayload)
        self.assertEqual(payload.report_index.total, len(self.manifest_stocks))

    # ------------------------------------------------------------ 缺报告样例
    def test_missing_report_file_entry_kept_with_flag(self) -> None:
        sample = ReportIndexItem.model_validate(
            {
                "symbol": "TEST",
                "name": "样例标的",
                "market": "A",
                "report_file": None,
                "report_href": None,
                "exists": False,
            }
        )
        self.assertFalse(sample.exists)
        self.assertIsNone(sample.report_href)
        self.assertEqual(sample.symbol, "TEST")


if __name__ == "__main__":
    unittest.main()
