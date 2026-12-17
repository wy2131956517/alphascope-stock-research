"""条件选股筛选器契约回归测试（标准库 unittest，无额外依赖）。

运行：
    .venv\\Scripts\\python.exe -m unittest tests.test_screener_contract -v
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

from stock_research.api.routers import screener as screener_router  # noqa: E402
from stock_research.repositories.portal import PortalRepository  # noqa: E402
from stock_research.schemas.screener import ScreenerPayload, ScreenerStockItem  # noqa: E402
from stock_research.services.screener import ScreenerService  # noqa: E402


@unittest.skipUnless((ROOT / "docs" / "manifest.json").exists(), "缺少 docs/manifest.json")
class TestScreenerContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.repo = PortalRepository(root_dir=ROOT)
        cls.service = ScreenerService(cls.repo)
        cls.payload = cls.service.get_payload(force=True)
        cls.manifest = json.loads((ROOT / "docs" / "manifest.json").read_text(encoding="utf-8"))
        cls.manifest_stocks = [s for s in cls.manifest["stocks"] if isinstance(s, dict)]

    def test_payload_shape(self) -> None:
        self.assertIsInstance(self.payload, ScreenerPayload)
        self.assertEqual(self.payload.total, 644)
        self.assertEqual(len(self.payload.stocks), len(self.manifest_stocks))
        self.assertEqual(self.payload.total, len(self.payload.stocks))
        self.assertEqual(self.payload.generated_at, self.manifest.get("generated_at"))
        self.assertEqual(self.payload.data_asof, self.manifest.get("data_asof"))

    def test_stock_item_types(self) -> None:
        item = self.payload.stocks[0]
        self.assertIsInstance(item, ScreenerStockItem)
        sample = self.manifest_stocks[0]
        # 显式声明字段：字符串列保持文本，数值列为数值或 None
        self.assertIsInstance(item.symbol, str)
        self.assertIsInstance(item.name, str)
        self.assertTrue(item.market is None or isinstance(item.market, str))
        self.assertTrue(item.sector_name is None or isinstance(item.sector_name, str))
        self.assertTrue(item.rating is None or isinstance(item.rating, str))
        self.assertTrue(item.tech_signal is None or isinstance(item.tech_signal, str))
        for num_field in (
            "price",
            "change_pct",
            "overall_score",
            "pe_ttm",
            "pb",
            "dividend_yield_pct",
            "roe_pct",
            "profit_yoy_pct",
            "market_cap_yi",
            "rsi14",
            "turnover_rate",
        ):
            value = getattr(item, num_field)
            self.assertTrue(value is None or isinstance(value, (int, float)), num_field)
        self.assertTrue(item.red_flags_cnt is None or isinstance(item.red_flags_cnt, int))
        self.assertTrue(item.lhb_times_15d is None or isinstance(item.lhb_times_15d, int))
        # 嵌套三视角块：score 为数值或 None，grade 为字符串或 None
        for hk in ("h_short", "h_mid", "h_long"):
            block = getattr(item, hk)
            if block is not None:
                self.assertTrue(block.score is None or isinstance(block.score, (int, float)))
                self.assertTrue(block.grade is None or isinstance(block.grade, str))
        # 快照原始值与模型值不冲突（数值列两侧同为 None 或数值）
        self.assertEqual(item.symbol, sample["symbol"])
        if sample.get("overall_score") is not None:
            self.assertEqual(item.overall_score, sample["overall_score"])

    def test_dump_keeps_all_manifest_keys(self) -> None:
        dumped = self.payload.model_dump()
        # 顶层契约键齐全
        for key in ("schema_version", "generated_at", "data_asof", "total", "stocks"):
            self.assertIn(key, dumped)
        self.assertEqual(dumped["total"], len(self.manifest_stocks))
        # 每行模型 dump 的键集合必须是 manifest 该行键集合的超集，字段不得被模型吃掉
        for dumped_item, man_item in zip(dumped["stocks"], self.manifest_stocks):
            self.assertTrue(
                set(man_item.keys()).issubset(set(dumped_item.keys())),
                f"丢失字段：{sorted(set(man_item.keys()) - set(dumped_item.keys()))}",
            )

    def test_service_is_cached(self) -> None:
        a = self.service.get_payload()
        b = self.service.get_payload()
        self.assertIs(a, b)

    def test_force_rebuild_returns_new_object(self) -> None:
        fresh = self.service.get_payload(force=True)
        self.assertIsNot(fresh, self.payload)
        self.assertEqual(fresh.total, self.payload.total)
        self.assertEqual(len(fresh.stocks), len(self.payload.stocks))

    def test_router_returns_same_model(self) -> None:
        got = screener_router.get_screener(self.service)
        self.assertIsInstance(got, ScreenerPayload)
        self.assertEqual(got.total, self.payload.total)
        self.assertEqual(len(got.stocks), len(self.payload.stocks))
        self.assertEqual(got.stocks[0].symbol, self.payload.stocks[0].symbol)

    def test_router_dependency_builds_service(self) -> None:
        service = screener_router.get_screener_service()
        self.assertIsInstance(service, ScreenerService)
        payload = service.get_payload()
        self.assertIsInstance(payload, ScreenerPayload)
        self.assertEqual(payload.total, len(self.manifest_stocks))


if __name__ == "__main__":
    unittest.main()
