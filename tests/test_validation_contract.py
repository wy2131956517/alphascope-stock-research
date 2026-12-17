"""验证门户（validation）契约回归测试（标准库 unittest，无额外依赖、不联网）。

运行：
    .venv\\Scripts\\python.exe -m unittest tests.test_validation_contract -v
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

from stock_research.api.routers import validation as validation_router  # noqa: E402
from stock_research.repositories.portal import PortalRepository  # noqa: E402
from stock_research.schemas.quant import ValidationShortlistItem  # noqa: E402
from stock_research.schemas.validation import (  # noqa: E402
    ValidationBlockExt,
    ValidationPayload,
    ValidationShortlistItemExt,
)
from stock_research.services.validation import ValidationService  # noqa: E402


@unittest.skipUnless((ROOT / "docs" / "manifest.json").exists(), "缺少 docs/manifest.json")
class TestValidationContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.repo = PortalRepository(root_dir=ROOT)
        cls.service = ValidationService(cls.repo)
        cls.payload = cls.service.get_payload(force=True)
        cls.manifest = json.loads((ROOT / "docs" / "manifest.json").read_text(encoding="utf-8"))
        cls.manifest_validation = cls.manifest["validation"]

    # ------------------------------------------------------------ 载荷形态
    def test_payload_shape(self) -> None:
        self.assertIsInstance(self.payload, ValidationPayload)
        self.assertIsInstance(self.payload.validation, ValidationBlockExt)
        self.assertEqual(self.payload.schema_version, 1)
        self.assertEqual(self.payload.generated_at, self.manifest.get("generated_at"))
        self.assertEqual(self.payload.data_asof, self.manifest.get("data_asof"))

    # ------------------------------------------------------------ 键集合一致
    def _dump(self, model) -> dict:
        return model.model_dump(by_alias=True)

    def test_validation_top_keys_match_manifest(self) -> None:
        dumped = self._dump(self.payload.validation)
        self.assertEqual(set(dumped.keys()), set(self.manifest_validation.keys()))

    def test_summary_keys_match_manifest(self) -> None:
        dumped = self._dump(self.payload.validation.summary)
        self.assertEqual(
            set(dumped.keys()),
            set(self.manifest_validation["summary"].keys()),
        )

    def test_benchmark_keys_match_manifest(self) -> None:
        benchmark = self.payload.validation.benchmark
        self.assertIsNotNone(benchmark)
        dumped = self._dump(benchmark)
        self.assertEqual(
            set(dumped.keys()),
            set(self.manifest_validation["benchmark"].keys()),
        )
        stats = self._dump(benchmark.stats)
        self.assertEqual(
            set(stats.keys()),
            set(self.manifest_validation["benchmark"]["stats"].keys()),
        )

    def test_future_leak_keys_match_manifest(self) -> None:
        leak = self.payload.validation.future_leak
        self.assertIsNotNone(leak)
        dumped = self._dump(leak)
        self.assertEqual(
            set(dumped.keys()),
            set(self.manifest_validation["future_leak"].keys()),
        )

    # ------------------------------------------------------------ 数值一致
    def test_summary_values_match_manifest(self) -> None:
        summary = self.payload.validation.summary
        man_summary = self.manifest_validation["summary"]
        self.assertEqual(summary.total, man_summary["total"])
        self.assertEqual(summary.testable, man_summary["testable"])
        self.assertEqual(summary.pass_count, man_summary["pass"])
        self.assertEqual(summary.watch, man_summary["watch"])
        self.assertEqual(summary.weak_watch, man_summary["weak_watch"])
        self.assertEqual(summary.drop, man_summary["drop"])
        self.assertEqual(summary.untestable, man_summary["untestable"])

    def test_top_level_values_match_manifest(self) -> None:
        block = self.payload.validation
        man = self.manifest_validation
        self.assertEqual(block.ok, man["ok"])
        self.assertEqual(block.asof, man["asof"])
        self.assertEqual(block.generated_at, man["generated_at"])
        self.assertEqual(block.current_stage, man["current_stage"])
        self.assertEqual(block.current_stage_name, man["current_stage_name"])
        self.assertEqual(block.current_capital, man["current_capital"])
        self.assertEqual(block.target_capital, man["target_capital"])

    # ------------------------------------------------------------ 短名单类型
    def test_shortlist_annotation_and_empty(self) -> None:
        block = ValidationBlockExt.model_validate({"shortlist": []})
        self.assertEqual(block.shortlist, [])
        annotation = ValidationBlockExt.model_fields["shortlist"].annotation
        self.assertIs(typing.get_origin(annotation), list)
        self.assertIs(typing.get_args(annotation)[0], ValidationShortlistItemExt)
        # 扩展条目仍满足 quant 定稿基类契约
        self.assertTrue(issubclass(ValidationShortlistItemExt, ValidationShortlistItem))

    def test_shortlist_sample_item(self) -> None:
        sample = {
            "id": "600428",
            "name": "中远海特",
            "score": 82.5,
            "group": "A",
            "horizon": "短期",
        }
        block = ValidationBlockExt.model_validate({"shortlist": [sample]})
        self.assertEqual(len(block.shortlist), 1)
        item = block.shortlist[0]
        self.assertIsInstance(item, ValidationShortlistItemExt)
        self.assertIsInstance(item, ValidationShortlistItem)
        self.assertEqual(item.id, "600428")
        self.assertEqual(item.name, "中远海特")
        self.assertEqual(item.score, 82.5)
        self.assertEqual(item.group, "A")
        self.assertEqual(item.horizon, "短期")

    # ------------------------------------------------------------ 服务缓存
    def test_service_caches_same_object(self) -> None:
        a = self.service.get_payload()
        b = self.service.get_payload()
        self.assertIs(a, b)

    # ------------------------------------------------------------ 路由
    def test_router_returns_same_payload(self) -> None:
        got = validation_router.get_validation(self.service)
        self.assertIsInstance(got, ValidationPayload)
        self.assertIs(got, self.payload)
        self.assertEqual(
            got.validation.summary.total,
            self.payload.validation.summary.total,
        )


if __name__ == "__main__":
    unittest.main()
