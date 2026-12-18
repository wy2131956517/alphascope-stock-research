"""AI 建仓测算（ai_plan）分层契约回归测试（标准库 unittest，无额外依赖、不联网）。

运行：
    .venv\\Scripts\\python.exe -m unittest tests.test_ai_plan_contract -v
    .venv\\Scripts\\python.exe -m unittest discover -s tests -v

真实数据用例直接调用 ``build_plan_universe`` 构建一次快照（实测约 15 秒，可接受）；
资金 / 做 T 计划加载器通过注入桩件替换，避免重复跑约 20 秒的全量资金计划计算。
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stock_research.api.routers import ai_plan as ai_plan_router  # noqa: E402
from stock_research.repositories.portal import PortalRepository  # noqa: E402
from stock_research.schemas.ai_plan import AiPlanPayload  # noqa: E402
from stock_research.services.ai_plan import AiPlanService  # noqa: E402


_LONG_KLINE_DIR = ROOT / ".cache" / "long_kline"
_HAS_LONG_KLINE = _LONG_KLINE_DIR.is_dir() and any(_LONG_KLINE_DIR.glob("A_*.json"))


@unittest.skipUnless(
    (ROOT / "docs" / "manifest.json").exists() and _HAS_LONG_KLINE,
    "缺少 docs/manifest.json 或本地长历史缓存 .cache/long_kline（干净 CI 环境跳过真实快照用例）",
)
class TestAiPlanContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.repo = PortalRepository(root_dir=ROOT)
        cls.stocks = cls.repo.get_stocks()
        cls.reports_dir = ROOT / "reports"

        # 原始快照（不经模型校验），用于键集合与数值对照
        from stock_research.strategies.build_plan import build_plan_universe

        cls.raw = build_plan_universe(cls.stocks, cls.reports_dir, ROOT, None)

        # 注入空加载器：与原始快照同口径，避免重复跑全量资金 / 做 T 计划
        cls.calc_calls: List[Any] = []

        def stub_calc_loader(
            stocks: List[Dict[str, Any]], reports_dir: Path, root: Path
        ) -> Dict[str, Any]:
            cls.calc_calls.append((stocks, reports_dir, root))
            return {"ok": True, "plans": []}

        cls.service = AiPlanService(cls.repo, calc_report_loader=stub_calc_loader)
        cls.payload = cls.service.get_payload(force=True)
        cls.manifest = json.loads((ROOT / "docs" / "manifest.json").read_text(encoding="utf-8"))

    # ------------------------------------------------------------ 真实快照校验
    def test_payload_shape(self) -> None:
        self.assertIsInstance(self.payload, AiPlanPayload)
        # generated_at 取本次构建 meta.updated_at；与原始快照分属两次构建，分钟戳可能漂移
        self.assertEqual(self.payload.generated_at, self.payload.ai_plan.meta.updated_at)
        self.assertEqual(self.payload.data_asof, self.manifest.get("data_asof"))
        self.assertIsNotNone(self.payload.ai_plan)

    def test_real_count_matches_raw(self) -> None:
        plans = self.payload.ai_plan.plans
        n = len(plans)
        self.assertEqual(n, self.raw["meta"]["count"])
        self.assertEqual(n, len(self.raw["plans"]))
        self.assertEqual(n, self.payload.ai_plan.meta.count)
        # 全量口径下应在 500 条以上、不超过 manifest 自选股数（2026-12-17 快照为 598）
        self.assertGreater(n, 500)
        self.assertLessEqual(n, len(self.stocks))

    def test_meta_keys_match_raw(self) -> None:
        dumped_meta = self.payload.ai_plan.meta.model_dump(mode="json")
        self.assertTrue(
            set(self.raw["meta"].keys()).issubset(set(dumped_meta.keys())),
            f"meta 丢失字段：{sorted(set(self.raw['meta'].keys()) - set(dumped_meta.keys()))}",
        )

    def test_plan_keys_no_loss(self) -> None:
        dumped_plans = [p.model_dump(mode="json") for p in self.payload.ai_plan.plans]
        for raw_item, dumped in zip(self.raw["plans"], dumped_plans):
            self.assertTrue(
                set(raw_item.keys()).issubset(set(dumped.keys())),
                f"条目丢失字段：{sorted(set(raw_item.keys()) - set(dumped.keys()))}",
            )

    def test_spot_check_types(self) -> None:
        item = self.payload.ai_plan.plans[0]
        self.assertIsInstance(item.s, str)
        self.assertIsInstance(item.n, str)
        self.assertIsInstance(item.rating, str)
        self.assertIsInstance(item.industry, str)
        self.assertIsInstance(item.sector, str)
        self.assertIsInstance(item.div5_ok, bool)
        self.assertIsInstance(item.div5_n, int)
        self.assertIsInstance(item.soe, bool)
        self.assertIsInstance(item.tech, bool)
        self.assertIsInstance(item.hist_start, str)
        self.assertIsInstance(item.hist, list)
        self.assertIsNotNone(item.t)
        self.assertIsNotNone(item.stats)
        for num_field in (
            "price", "chg", "dy", "dps", "pe", "pb", "score", "long",
            "zl", "zh", "stop", "ma5", "ma20", "ma60", "atr", "atr_pct",
            "target", "start_def", "cost_def", "div_growth5", "np_yoy", "roe",
        ):
            value = getattr(item, num_field)
            self.assertTrue(value is None or isinstance(value, (int, float)), num_field)
        self.assertTrue(item.next_unex is None or isinstance(item.next_unex.ex, str))

    def test_nested_blocks_present(self) -> None:
        item = self.payload.ai_plan.plans[0]
        for num_field in ("step", "step_pct", "tpm", "amp120", "cost_rate"):
            value = getattr(item.t, num_field)
            self.assertTrue(value is None or isinstance(value, (int, float)), num_field)
        for num_field in ("cagr1", "cagr3", "cagr5", "mdd1y", "vol1y", "rl_pass"):
            value = getattr(item.stats, num_field)
            self.assertTrue(value is None or isinstance(value, (int, float)), num_field)
        self.assertTrue(item.stats.rl_n is None or isinstance(item.stats.rl_n, int))

    # ------------------------------------------------------------ 服务与路由
    def test_service_is_cached(self) -> None:
        a = self.service.get_payload()
        b = self.service.get_payload()
        self.assertIs(a, b)

    def test_router_returns_same_model_as_service(self) -> None:
        got = ai_plan_router.get_ai_plan(self.service)
        self.assertIsInstance(got, AiPlanPayload)
        self.assertIs(got, self.service.get_payload())
        self.assertEqual(len(got.ai_plan.plans), len(self.payload.ai_plan.plans))

    def test_module_local_dependency_wraps_repository(self) -> None:
        svc = ai_plan_router.get_ai_plan_service()
        self.assertIsInstance(svc, AiPlanService)
        self.assertIs(svc.repo, ai_plan_router.get_ai_plan_service().repo)

    def test_calc_loader_injected_and_forwarded(self) -> None:
        self.assertEqual(len(self.calc_calls), 1)
        stocks_arg, reports_arg, root_arg = self.calc_calls[0]
        self.assertEqual(stocks_arg, self.stocks)
        self.assertEqual(reports_arg, self.reports_dir)
        self.assertEqual(root_arg, ROOT)

    # ------------------------------------------------------------ 轻量样例校验
    def test_synthetic_minimal_sample_validates(self) -> None:
        sample: Dict[str, Any] = {
            "schema_version": 1,
            "generated_at": "2026-12-17 10:00",
            "data_asof": "2026-12-16 收盘",
            "ai_plan": {
                "meta": {"updated_at": "2026-12-17 10:00", "count": 1, "data_note": "样例"},
                "plans": [
                    {
                        "s": "600000",
                        "n": "样例股份",
                        "price": 10.0,
                        "chg": 0.5,
                        "dy": 3.2,
                        "dps": 0.32,
                        "lot": 100,
                        "pe": 8.4,
                        "pb": 1.1,
                        "score": 72.0,
                        "long": 66.0,
                        "rating": "建议买入",
                        "industry": "银行",
                        "sector": "金融",
                        "zl": 9.7,
                        "zh": 9.95,
                        "stop": 9.55,
                        "ma5": 10.1,
                        "ma20": 10.0,
                        "ma60": 9.8,
                        "atr": 0.21,
                        "atr_pct": 2.1,
                        "target": 12.0,
                        "start_def": 9.55,
                        "cost_def": 9.23,
                        "div_years": [[2022, 0.3, 3.0], [2023, 0.32, 3.2]],
                        "div5_ok": True,
                        "div5_n": 5,
                        "div_growth5": 4.1,
                        "next_unex": None,
                        "soe": True,
                        "soe_label": "央企",
                        "tech": False,
                        "np_yoy": 8.0,
                        "roe": 11.0,
                        "t": {"step": 0.1, "step_pct": 1.0, "tpm": 1.2, "amp120": 3.0, "cost_rate": 0.14},
                        "stats": {"cagr1": 5.0, "cagr3": 6.0, "cagr5": 7.0, "mdd1y": -10.0, "vol1y": 18.0, "rl_pass": 80.0, "rl_n": 200},
                        "hist": [9.8, 10.0, 10.1],
                        "hist_start": "2024-12",
                        # 未知伴随字段：extra=allow 必须原样保留
                        "legacy_note": "样例保留字段",
                    }
                ],
            },
        }
        payload = AiPlanPayload.model_validate(sample)
        dumped = payload.model_dump(mode="json")
        item = dumped["ai_plan"]["plans"][0]
        self.assertEqual(item["legacy_note"], "样例保留字段")
        self.assertTrue(item["div5_ok"])
        self.assertEqual(item["stats"]["cagr5"], 7.0)


if __name__ == "__main__":
    unittest.main()
