"""后端数据契约回归测试（标准库 unittest，无额外依赖）。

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

from fastapi import HTTPException  # noqa: E402

from stock_research.api.routers import horizons as horizons_router  # noqa: E402
from stock_research.api.routers import system as system_router  # noqa: E402
from stock_research.repositories.portal import PortalRepository  # noqa: E402
from stock_research.schemas.horizons import HorizonsPayload, PortalOverview  # noqa: E402
from stock_research.services.horizons import HorizonsService  # noqa: E402
from stock_research.services.portal import PortalService  # noqa: E402


@unittest.skipUnless((ROOT / "docs" / "manifest.json").exists(), "缺少 docs/manifest.json")
class TestHorizonsContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.service = HorizonsService(PortalRepository(root_dir=ROOT))
        cls.payload = cls.service.get_payload(force=True)

    def test_payload_shape(self) -> None:
        self.assertIsInstance(self.payload, HorizonsPayload)
        self.assertGreater(self.payload.total, 0)
        self.assertEqual(len(self.payload.rows), self.payload.total)
        self.assertEqual(self.payload.horizons.short.count, self.payload.total)
        self.assertGreaterEqual(self.payload.horizons.short.avg, 0.0)
        self.assertLessEqual(self.payload.horizons.short.avg, 100.0)
        self.assertEqual(len(self.payload.horizons.short.bands), 4)
        self.assertEqual(len(self.payload.horizons.short.top), 15)

    def test_service_is_cached(self) -> None:
        a = self.service.get_payload()
        b = self.service.get_payload()
        self.assertIs(a, b)

    def test_router_returns_same_model(self) -> None:
        got = horizons_router.get_horizons(self.service)
        self.assertIsInstance(got, HorizonsPayload)
        self.assertEqual(got.total, self.payload.total)

    def test_symbol_lookup_and_404(self) -> None:
        row = horizons_router.get_horizon_row("600428", self.service)
        self.assertEqual(row.n, "中远海特")
        with self.assertRaises(HTTPException) as ctx:
            horizons_router.get_horizon_row("NOTEXIST", self.service)
        self.assertEqual(ctx.exception.status_code, 404)

    def test_static_export_matches_service(self) -> None:
        from stock_research.web.export_json import build_horizons_payload, export_horizons

        out = export_horizons(ROOT / "docs")
        exported = json.loads(out.read_text(encoding="utf-8"))
        fresh = build_horizons_payload(ROOT / "docs")
        exported.pop("generated_at", None)
        fresh.pop("generated_at", None)
        self.assertEqual(exported, fresh)
        # 契约字段与模型一致
        HorizonsPayload.model_validate(json.loads(out.read_text(encoding="utf-8")))

    def test_overview(self) -> None:
        overview = system_router.overview(PortalService(PortalRepository(root_dir=ROOT)))
        self.assertIsInstance(overview, PortalOverview)
        self.assertEqual(overview.total, 644)
        self.assertEqual(overview.markets.get("A"), 603)


if __name__ == "__main__":
    unittest.main()