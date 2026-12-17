"""资金计划契约回归测试（标准库 unittest，无额外依赖）。

运行：
    .venv\\Scripts\\python.exe -m unittest tests.test_capital_contract -v
    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import sys
import typing
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stock_research.api.routers import capital as capital_router  # noqa: E402
from stock_research.repositories.portal import PortalRepository  # noqa: E402
from stock_research.schemas.capital import (  # noqa: E402
    CapitalBatchItem,
    CapitalPlanAssumptions,
    CapitalPlanBlock,
    CapitalPlanPayload,
    CapitalPlanSummary,
    CapitalStockItem,
    CapitalTPlan,
    CapitalTScenario,
)
from stock_research.services.capital import CapitalService  # noqa: E402


@unittest.skipUnless((ROOT / "docs" / "manifest.json").exists(), "缺少 docs/manifest.json")
class TestCapitalPlanContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.repo = PortalRepository(root_dir=ROOT)
        cls.service = CapitalService(cls.repo)
        cls.payload = cls.service.get_payload(force=True)
        manifest = json.loads((ROOT / "docs" / "manifest.json").read_text(encoding="utf-8"))
        cls.manifest = manifest
        cls.cp = manifest["capital_plan"]

    def test_payload_is_model(self) -> None:
        self.assertIsInstance(self.payload, CapitalPlanPayload)
        self.assertIsInstance(self.payload.capital_plan, CapitalPlanBlock)
        self.assertIsInstance(self.payload.capital_plan.summary, CapitalPlanSummary)
        self.assertIsInstance(self.payload.capital_plan.assumptions, CapitalPlanAssumptions)

    def test_counts_match_manifest(self) -> None:
        plan = self.payload.capital_plan
        self.assertEqual(len(plan.stocks), len(self.cp["stocks"]))
        self.assertEqual(len(plan.t_scenarios), len(self.cp["t_scenarios"]))

    def test_keys_kept_no_field_loss(self) -> None:
        """模型不得吃掉 manifest 已有字段：各层级键集合与原始一致。"""
        plan = self.payload.capital_plan
        self.assertEqual(set(plan.summary.model_dump().keys()), set(self.cp["summary"].keys()))
        self.assertEqual(
            set(plan.assumptions.model_dump().keys()), set(self.cp["assumptions"].keys())
        )
        for stock, raw in zip(plan.stocks, self.cp["stocks"]):
            self.assertEqual(set(stock.model_dump().keys()), set(raw.keys()))
            for batch, raw_batch in zip(stock.batches, raw.get("batches", [])):
                self.assertEqual(set(batch.model_dump().keys()), set(raw_batch.keys()))
            if stock.t is not None and raw.get("t"):
                self.assertEqual(set(stock.t.model_dump().keys()), set(raw["t"].keys()))
        for scenario, raw in zip(plan.t_scenarios, self.cp["t_scenarios"]):
            self.assertEqual(set(scenario.model_dump().keys()), set(raw.keys()))

    def test_model_types(self) -> None:
        plan = self.payload.capital_plan
        self.assertIsInstance(plan.ok, bool)
        self.assertIsInstance(plan.summary.total_capital, float)
        self.assertIsInstance(plan.assumptions.max_weight_pct, float)
        for stock in plan.stocks:
            self.assertIsInstance(stock, CapitalStockItem)
            self.assertIsInstance(stock.symbol, str)
            self.assertIsInstance(stock.name, str)
            self.assertIsInstance(stock.total_lots, int)
            self.assertIsInstance(stock.batches, list)
            for batch in stock.batches:
                self.assertIsInstance(batch, CapitalBatchItem)
                self.assertIsInstance(batch.lots, int)
            if stock.t is not None:
                self.assertIsInstance(stock.t, CapitalTPlan)
                self.assertIsInstance(stock.t.lots, int)
                self.assertIsInstance(stock.t.shares, int)
        for scenario in plan.t_scenarios:
            self.assertIsInstance(scenario, CapitalTScenario)
            self.assertIsInstance(scenario.per_month, int)

    def test_nested_list_annotations(self) -> None:
        ann_stocks = CapitalPlanBlock.model_fields["stocks"].annotation
        self.assertIs(typing.get_origin(ann_stocks), list)
        self.assertIs(typing.get_args(ann_stocks)[0], CapitalStockItem)
        ann_batches = CapitalStockItem.model_fields["batches"].annotation
        self.assertIs(typing.get_origin(ann_batches), list)
        self.assertIs(typing.get_args(ann_batches)[0], CapitalBatchItem)
        ann_scenarios = CapitalPlanBlock.model_fields["t_scenarios"].annotation
        self.assertIs(typing.get_origin(ann_scenarios), list)
        self.assertIs(typing.get_args(ann_scenarios)[0], CapitalTScenario)

    def test_service_is_cached(self) -> None:
        a = self.service.get_payload()
        b = self.service.get_payload()
        self.assertIs(a, b)

    def test_router_returns_same_model(self) -> None:
        got = capital_router.get_capital_plan(self.service)
        self.assertIsInstance(got, CapitalPlanPayload)
        self.assertEqual(len(got.capital_plan.stocks), len(self.payload.capital_plan.stocks))
        self.assertEqual(
            len(got.capital_plan.t_scenarios), len(self.payload.capital_plan.t_scenarios)
        )
        self.assertEqual(
            got.capital_plan.summary.total_capital,
            self.payload.capital_plan.summary.total_capital,
        )

    def test_module_local_dependency_wraps_repository(self) -> None:
        svc = capital_router.get_capital_service()
        self.assertIsInstance(svc, CapitalService)
        # 本地依赖与直接 new 的服务共享同一仓库单例口径
        self.assertIs(svc.repo, capital_router.get_capital_service().repo)

    def test_minimal_failed_plan_validates(self) -> None:
        sample = {"ok": False, "reason": "研报缺失，方案未生成"}
        payload = CapitalPlanPayload.model_validate({"capital_plan": sample})
        plan = payload.capital_plan
        self.assertFalse(plan.ok)
        self.assertEqual(plan.reason, "研报缺失，方案未生成")
        self.assertEqual(plan.stocks, [])
        self.assertEqual(plan.t_scenarios, [])
        self.assertIsInstance(plan.summary, CapitalPlanSummary)
        self.assertIsInstance(plan.assumptions, CapitalPlanAssumptions)

    def test_empty_input_validates(self) -> None:
        payload = CapitalPlanPayload.model_validate({})
        self.assertIsInstance(payload, CapitalPlanPayload)
        self.assertIsInstance(payload.capital_plan, CapitalPlanBlock)
        self.assertFalse(payload.capital_plan.ok)
        self.assertEqual(payload.capital_plan.stocks, [])
        self.assertEqual(payload.capital_plan.t_scenarios, [])

    def test_partial_nested_fields_default(self) -> None:
        sample = {
            "ok": True,
            "stocks": [
                {
                    "symbol": "600519",
                    "name": "贵州茅台",
                    "batches": [{"name": "第 1 批 · 试仓", "price": 1506.45, "lots": 12}],
                }
            ],
        }
        payload = CapitalPlanPayload.model_validate({"capital_plan": sample})
        stock = payload.capital_plan.stocks[0]
        self.assertEqual(stock.price, None)
        self.assertEqual(stock.total_lots, None)
        self.assertIsNone(stock.t)
        self.assertEqual(stock.batches[0].lots, 12)


if __name__ == "__main__":
    unittest.main()
