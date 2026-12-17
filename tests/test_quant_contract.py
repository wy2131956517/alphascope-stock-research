"""量化中心 / 纸面交易 / 门户概览契约回归测试（标准库 unittest，无额外依赖）。

运行：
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

import typing  # noqa: E402

from stock_research.api.routers import paper as paper_router  # noqa: E402
from stock_research.api.routers import quant as quant_router  # noqa: E402
from stock_research.repositories.portal import PortalRepository  # noqa: E402
from stock_research.schemas.horizons import PortalOverview  # noqa: E402
from stock_research.schemas.paper import PaperBenchmarkMetrics, PaperTradingPayload  # noqa: E402
from stock_research.schemas.quant import (  # noqa: E402
    QuantCenterPayload,
    StockOptAssumptions,
    StockOptStrategyMetaItem,
    ValidationBlock,
    ValidationShortlistItem,
)
from stock_research.services.paper import PaperTradingService  # noqa: E402
from stock_research.services.portal import PortalService  # noqa: E402
from stock_research.services.quant_center import QuantCenterService  # noqa: E402


@unittest.skipUnless((ROOT / "docs" / "manifest.json").exists(), "缺少 docs/manifest.json")
class TestQuantCenterContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.repo = PortalRepository(root_dir=ROOT)
        cls.service = QuantCenterService(cls.repo)
        cls.payload = cls.service.get_payload(force=True)

    def test_payload_shape(self) -> None:
        self.assertIsInstance(self.payload, QuantCenterPayload)
        self.assertEqual(self.payload.validation.summary.total, 34)
        self.assertEqual(self.payload.validation.summary.testable, 13)
        self.assertEqual(len(self.payload.strategies.top), 3)
        self.assertEqual(len(self.payload.strategies.signals), 9)
        self.assertIsNotNone(self.payload.stock_opt)
        self.assertEqual(len(self.payload.stock_opt.top_a), 10)
        self.assertEqual(self.payload.quant_center.validation_pass, 0)
        self.assertEqual(self.payload.quant_center.validation_total, 34)

    def test_service_is_cached(self) -> None:
        a = self.service.get_payload()
        b = self.service.get_payload()
        self.assertIs(a, b)

    def test_router_returns_same_model(self) -> None:
        got = quant_router.get_quant_center(self.service)
        self.assertIsInstance(got, QuantCenterPayload)
        self.assertEqual(got.validation.summary.total, self.payload.validation.summary.total)

    def test_static_export_matches_service(self) -> None:
        from stock_research.web.export_json import (
            build_quant_center_payload,
            export_quant_center,
        )

        out = export_quant_center(ROOT / "docs")
        exported = json.loads(out.read_text(encoding="utf-8"))
        fresh = build_quant_center_payload(ROOT / "docs")
        exported.pop("generated_at", None)
        fresh.pop("generated_at", None)
        self.assertEqual(exported, fresh)
        # 导出文件可被契约模型直接校验
        QuantCenterPayload.model_validate(json.loads(out.read_text(encoding="utf-8")))

    def test_assumptions_explicit_model(self) -> None:
        so = self.payload.stock_opt
        self.assertIsInstance(so.assumptions, StockOptAssumptions)
        self.assertTrue(so.assumptions.strategy_meta)
        for meta in so.assumptions.strategy_meta.values():
            self.assertIsInstance(meta, StockOptStrategyMetaItem)
        self.assertIsInstance(so.assumptions.strategy_order, list)
        self.assertTrue(all(isinstance(x, str) for x in so.assumptions.strategy_order))

    def test_export_keeps_all_manifest_keys(self) -> None:
        from stock_research.web.export_json import build_quant_center_payload

        manifest = json.loads((ROOT / "docs" / "manifest.json").read_text(encoding="utf-8"))
        fresh = build_quant_center_payload(ROOT / "docs")
        # 顶层四块：键集合与 manifest 一致，字段不得被模型吃掉
        for block in ("quant_center", "validation", "strategies", "stock_opt"):
            self.assertEqual(set(fresh[block].keys()), set(manifest[block].keys()), block)
        # 校验摘要 / 基准统计
        self.assertEqual(
            set(fresh["validation"]["summary"].keys()),
            set(manifest["validation"]["summary"].keys()),
        )
        self.assertEqual(
            set(fresh["validation"]["benchmark"]["stats"].keys()),
            set(manifest["validation"]["benchmark"]["stats"].keys()),
        )
        # 优化假设与策略元信息
        fresh_a = fresh["stock_opt"]["assumptions"]
        man_a = manifest["stock_opt"]["assumptions"]
        self.assertEqual(set(fresh_a.keys()), set(man_a.keys()))
        for sid, meta in man_a["strategy_meta"].items():
            self.assertEqual(set(fresh_a["strategy_meta"][sid].keys()), set(meta.keys()), sid)
        # 策略 Top / signals 条目键
        for fresh_item, man_item in zip(fresh["strategies"]["top"], manifest["strategies"]["top"]):
            self.assertEqual(set(fresh_item.keys()), set(man_item.keys()))
        for fresh_item, man_item in zip(fresh["strategies"]["signals"], manifest["strategies"]["signals"]):
            self.assertEqual(set(fresh_item.keys()), set(man_item.keys()))

    def test_shortlist_item_model(self) -> None:
        sample = {
            "id": "600428",
            "name": "中远海特",
            "score": 82.5,
            "group": "A",
            "horizon": "短期",
        }
        block = ValidationBlock.model_validate({"shortlist": [sample]})
        item = block.shortlist[0]
        self.assertIsInstance(item, ValidationShortlistItem)
        self.assertEqual(item.id, "600428")
        self.assertEqual(item.name, "中远海特")
        self.assertEqual(item.score, 82.5)
        # 空短名单仍是 List[ValidationShortlistItem]，不退化成 Any
        self.assertEqual(ValidationBlock().shortlist, [])
        annotation = ValidationBlock.model_fields["shortlist"].annotation
        self.assertIs(typing.get_origin(annotation), list)
        self.assertIs(typing.get_args(annotation)[0], ValidationShortlistItem)


@unittest.skipUnless((ROOT / "docs" / "manifest.json").exists(), "缺少 docs/manifest.json")
class TestPaperTradingContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.repo = PortalRepository(root_dir=ROOT)
        cls.service = PaperTradingService(cls.repo)
        cls.payload = cls.service.get_payload(force=True)

    def test_payload_shape(self) -> None:
        self.assertIsInstance(self.payload, PaperTradingPayload)
        self.assertTrue(self.payload.ok)
        self.assertEqual(len(self.payload.strategies), 34)
        self.assertEqual(self.payload.live_summary.strategy_count, 34)
        self.assertTrue(self.payload.window.start)
        self.assertTrue(self.payload.window.end)

    def test_service_is_cached(self) -> None:
        a = self.service.get_payload()
        b = self.service.get_payload()
        self.assertIs(a, b)

    def test_router_returns_same_model(self) -> None:
        got = paper_router.get_paper_trading(self.service)
        self.assertIsInstance(got, PaperTradingPayload)
        self.assertEqual(len(got.strategies), len(self.payload.strategies))

    def test_static_export_matches_service(self) -> None:
        from stock_research.web.export_json import (
            build_paper_trading_payload,
            export_paper_trading,
        )

        out = export_paper_trading(ROOT / "docs")
        exported = json.loads(out.read_text(encoding="utf-8"))
        fresh = build_paper_trading_payload(ROOT / "docs")
        exported.pop("generated_at", None)
        fresh.pop("generated_at", None)
        self.assertEqual(exported, fresh)
        PaperTradingPayload.model_validate(json.loads(out.read_text(encoding="utf-8")))

    def test_benchmark_metrics_explicit_model(self) -> None:
        from stock_research.web.export_json import build_paper_trading_payload

        self.assertIsInstance(self.payload.benchmark.metrics, PaperBenchmarkMetrics)
        manifest = json.loads((ROOT / "docs" / "manifest.json").read_text(encoding="utf-8"))
        fresh = build_paper_trading_payload(ROOT / "docs")
        self.assertEqual(
            set(fresh["benchmark"]["metrics"].keys()),
            set(manifest["paper_trading"]["benchmark"]["metrics"].keys()),
        )
        self.assertEqual(
            set(fresh["live_summary"].keys()),
            set(manifest["paper_trading"]["live_summary"].keys()),
        )

    def test_strategy_history_live_fields(self) -> None:
        from stock_research.web.export_json import build_paper_trading_payload

        self.assertGreaterEqual(len(self.payload.strategies), 33)
        manifest = json.loads((ROOT / "docs" / "manifest.json").read_text(encoding="utf-8"))
        fresh = build_paper_trading_payload(ROOT / "docs")
        self.assertEqual(len(fresh["strategies"]), len(manifest["paper_trading"]["strategies"]))
        for fresh_s, man_s in zip(fresh["strategies"], manifest["paper_trading"]["strategies"]):
            # 模型不得吃掉 manifest 已有字段；历史不可用的策略 history 为空字典，
            # 显式模型会把未声明的空槽位序列化为 null，属预期补全。
            self.assertTrue(set(man_s["history"].keys()).issubset(set(fresh_s["history"].keys())))
            self.assertTrue(set(man_s["live"].keys()).issubset(set(fresh_s["live"].keys())))


@unittest.skipUnless((ROOT / "docs" / "manifest.json").exists(), "缺少 docs/manifest.json")
class TestOverviewContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.service = PortalService(PortalRepository(root_dir=ROOT))

    def test_overview_shape(self) -> None:
        overview = self.service.get_overview()
        self.assertIsInstance(overview, PortalOverview)
        self.assertEqual(overview.total, 644)
        self.assertEqual(overview.markets.get("A"), 603)
        self.assertEqual(overview.markets.get("HK"), 25)
        self.assertEqual(overview.markets.get("US"), 16)

    def test_static_export_matches_service(self) -> None:
        from stock_research.web.export_json import build_overview_payload, export_overview

        out = export_overview(ROOT / "docs")
        exported = json.loads(out.read_text(encoding="utf-8"))
        fresh = build_overview_payload(ROOT / "docs")
        self.assertEqual(exported, fresh)
        self.assertEqual(exported["total"], 644)
        PortalOverview.model_validate(exported)


@unittest.skipUnless((ROOT / "docs" / "manifest.json").exists(), "缺少 docs/manifest.json")
class TestSchemaExtraAllow(unittest.TestCase):
    """契约扩展性：门户层模型必须保留快照未来新增字段（extra="allow"）。"""

    MODULES = ("quant", "paper", "strategies", "validation", "capital", "screener")

    def test_strategy_signal_keeps_extra(self) -> None:
        from stock_research.schemas.quant import StrategySignal

        sig = StrategySignal.model_validate(
            {"id": "quality_value", "name": "质量价值", "total": 12, "future_field": "keep", "extra_num": 3.5}
        )
        self.assertEqual(sig.id, "quality_value")
        self.assertEqual(sig.total, 12)
        dumped = sig.model_dump()
        self.assertEqual(dumped["future_field"], "keep")
        self.assertEqual(dumped["extra_num"], 3.5)

    def test_quant_models_keep_extra(self) -> None:
        from stock_research.schemas.quant import (
            QuantCenterBlock,
            QuantCenterPayload,
            StrategyTopItem,
            StrategiesBlock,
            ValidationBenchmark,
            ValidationBlock,
            ValidationShortlistItem,
        )

        for model, sample in (
            (QuantCenterBlock, {"page": "x", "new_key": 1}),
            (ValidationBenchmark, {"code": "510300", "new_key": 2}),
            (ValidationShortlistItem, {"id": "600428", "new_key": 3}),
            (ValidationBlock, {"ok": True, "new_key": 4}),
            (StrategiesBlock, {"ok": True, "new_key": 5}),
            (StrategyTopItem, {"name": "x", "new_key": 6}),
        ):
            obj = model.model_validate(sample)
            self.assertEqual(obj.model_dump()["new_key"], sample["new_key"], model.__name__)
        payload = QuantCenterPayload.model_validate(
            {
                "quant_center": {},
                "validation": {},
                "strategies": {"signals": [{"id": "s1", "name": "n1", "total": 1, "added": True}]},
                "top_extra": "keep",
            }
        )
        self.assertEqual(payload.model_dump()["top_extra"], "keep")
        self.assertTrue(payload.model_dump()["strategies"]["signals"][0]["added"])

    def test_all_portal_models_allow_extra(self) -> None:
        import importlib
        import inspect

        from pydantic import BaseModel

        for mod_name in self.MODULES:
            mod = importlib.import_module(f"stock_research.schemas.{mod_name}")
            for name, obj in vars(mod).items():
                if inspect.isclass(obj) and issubclass(obj, BaseModel) and obj.__module__ == mod.__name__:
                    self.assertEqual(
                        obj.model_config.get("extra"),
                        "allow",
                        f"{mod_name}.{name} 未开启 extra='allow'",
                    )

    def test_export_unchanged_after_extra_allow(self) -> None:
        """已知键导出结果不因 extra=allow 变化（与 manifest 键集合仍相等）。"""
        from stock_research.web.export_json import build_quant_center_payload

        manifest = json.loads((ROOT / "docs" / "manifest.json").read_text(encoding="utf-8"))
        fresh = build_quant_center_payload(ROOT / "docs")
        for block in ("quant_center", "validation", "strategies", "stock_opt"):
            self.assertEqual(set(fresh[block].keys()), set(manifest[block].keys()), block)


if __name__ == "__main__":
    unittest.main()
