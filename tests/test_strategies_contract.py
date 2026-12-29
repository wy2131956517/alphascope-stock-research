"""策略榜单（strategies）分层契约回归测试（标准库 unittest，无额外依赖、不联网）。

运行：
    .venv\\Scripts\\python.exe -m unittest tests.test_strategies_contract -v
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

from stock_research.api.routers import strategies as strategies_router  # noqa: E402
from stock_research.repositories.portal import PortalRepository  # noqa: E402
from stock_research.schemas.strategies import StrategiesPayload  # noqa: E402
from stock_research.services.strategies import StrategiesService  # noqa: E402


@unittest.skipUnless((ROOT / "docs" / "manifest.json").exists(), "缺少 docs/manifest.json")
class TestStrategiesContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.repo = PortalRepository(root_dir=ROOT)
        cls.service = StrategiesService(cls.repo)
        cls.payload = cls.service.get_payload(force=True)
        manifest = json.loads((ROOT / "docs" / "manifest.json").read_text(encoding="utf-8"))
        cls.manifest_strategies = manifest["strategies"]

    # ------------------------------------------------------------ 真实快照校验
    def test_payload_validates_against_real_manifest(self) -> None:
        """真实 manifest 可被契约模型直接校验。"""
        StrategiesPayload.model_validate(
            {
                "generated_at": None,
                "data_asof": None,
                "strategies": self.manifest_strategies,
            }
        )
        self.assertIsInstance(self.payload, StrategiesPayload)

    def test_real_value_summary(self) -> None:
        block = self.payload.strategies
        self.assertTrue(block.ok)
        self.assertEqual(block.price_count, 6)
        self.assertEqual(block.signal_count, 9)
        self.assertEqual(len(block.top), 3)
        self.assertEqual(len(block.signals), 9)

    # ------------------------------------------------------------ 键集合无丢失
    def test_block_keys_match_manifest(self) -> None:
        dumped = self.payload.strategies.model_dump()
        self.assertEqual(set(dumped.keys()), set(self.manifest_strategies.keys()))

    def test_top_item_keys_match_manifest(self) -> None:
        dumped_top = [item.model_dump() for item in self.payload.strategies.top]
        for dumped, man_item in zip(dumped_top, self.manifest_strategies["top"]):
            self.assertEqual(set(dumped.keys()), set(man_item.keys()))

    def test_signal_item_keys_match_manifest(self) -> None:
        dumped_signals = [item.model_dump() for item in self.payload.strategies.signals]
        allowed_enriched = {"symbols", "rule", "source", "hits"}
        for dumped, man_item in zip(dumped_signals, self.manifest_strategies["signals"]):
            self.assertTrue(set(man_item.keys()).issubset(set(dumped.keys())))
            self.assertTrue(set(dumped.keys()) - set(man_item.keys()) <= allowed_enriched)

    # ------------------------------------------------------------ 服务与路由
    def test_service_is_cached(self) -> None:
        a = self.service.get_payload()
        b = self.service.get_payload()
        self.assertIs(a, b)

    def test_router_returns_same_model_as_service(self) -> None:
        got = strategies_router.get_strategies(self.service)
        self.assertIsInstance(got, StrategiesPayload)
        self.assertIs(got, self.service.get_payload())
        self.assertEqual(got.strategies.price_count, self.payload.strategies.price_count)
        self.assertEqual(got.strategies.signal_count, self.payload.strategies.signal_count)

    def test_module_local_dependency_wraps_repository(self) -> None:
        svc = strategies_router.get_strategies_service()
        self.assertIsInstance(svc, StrategiesService)
        # 本地依赖与直接 new 的服务共享同一仓库单例口径
        self.assertIs(svc.repo, strategies_router.get_strategies_service().repo)

    # ------------------------------------------------------------ ok=False 样例
    def test_ok_false_minimal_sample_validates(self) -> None:
        sample = {
            "strategies": {
                "ok": False,
                "reason": "暂无价格与信号数据",
                "price_count": None,
                "signal_count": None,
                "top": [],
                "signals": [],
            }
        }
        payload = StrategiesPayload.model_validate(sample)
        self.assertFalse(payload.strategies.ok)
        self.assertEqual(payload.strategies.reason, "暂无价格与信号数据")
        self.assertEqual(payload.strategies.top, [])
        self.assertEqual(payload.strategies.signals, [])


if __name__ == "__main__":
    unittest.main()
