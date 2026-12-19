"""静态门户 JSON 投影（精简字段）回归测试。

完整字段契约由 /api/v1 提供；静态 JSON 只保留 Nuxt 页面实际消费的字段，
避免 screener.json 2.7MB / ai-plan.json 719KB 拖慢首屏。
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stock_research.web.export_json import (  # noqa: E402
    _slim_ai_plan_payload,
    _slim_screener_payload,
    export_ai_plan,
)


class TestStaticExportSlim(unittest.TestCase):
    def test_screener_projection_keeps_page_fields_and_drops_heavy_horizon_details(self) -> None:
        payload = {
            "schema_version": 1,
            "total": 2,
            "generated_at": "2026-12-17",
            "stocks": [
                {
                    "symbol": "600519",
                    "name": "贵州茅台",
                    "market": "A",
                    "h_short": {"score": 88.0, "grade": "A", "dims": [1] * 100, "note": "x" * 500},
                    "h_mid": {"score": 75.0, "grade": "B", "dims": [2] * 100},
                    "h_long": None,
                    "unused_heavy": {"very": "large"},
                    "rating": "建议买入",
                },
                {"symbol": "000001", "name": "平安银行", "h_short": {"score": 40, "grade": "D"}},
            ],
        }
        slim = _slim_screener_payload(payload)
        self.assertEqual(slim["total"], 2)
        first = slim["stocks"][0]
        self.assertEqual(first["symbol"], "600519")
        self.assertEqual(first["rating"], "建议买入")
        self.assertEqual(first["h_short"], {"score": 88.0, "grade": "A"})
        self.assertEqual(first["h_mid"], {"score": 75.0, "grade": "B"})
        self.assertIsNone(first["h_long"])
        self.assertNotIn("unused_heavy", first)
        self.assertNotIn("dims", first["h_short"])

    def test_ai_plan_projection_drops_hist_and_keeps_stats_cagr5(self) -> None:
        payload = {
            "schema_version": 1,
            "ai_plan": {
                "meta": {"updated_at": "2026-12-17"},
                "plans": [
                    {
                        "s": "600519",
                        "n": "贵州茅台",
                        "price": 1500.0,
                        "div5_ok": False,
                        "hist": [{"date": "2020-01-01", "close": 1000.0}] * 200,
                        "stats": {"cagr5": 12.3, "max_dd": -30.0},
                    }
                ],
            },
        }
        slim = _slim_ai_plan_payload(payload)
        row = slim["ai_plan"]["plans"][0]
        self.assertEqual(row["s"], "600519")
        self.assertEqual(row["div5_ok"], False)
        self.assertEqual(row["stats"], {"cagr5": 12.3})
        self.assertNotIn("hist", row)
        self.assertEqual(slim["ai_plan"]["meta"], {"updated_at": "2026-12-17"})

    def test_empty_export_does_not_overwrite_existing_plans(self) -> None:
        old_payload = {
            "schema_version": 1,
            "ai_plan": {"meta": {"count": 1}, "plans": [{"s": "600519", "n": "贵州茅台"}]},
        }
        with tempfile.TemporaryDirectory() as tmp:
            docs_dir = Path(tmp)
            out = docs_dir / "data" / "ai-plan.json"
            out.parent.mkdir(parents=True)
            out.write_text(json.dumps(old_payload, ensure_ascii=False), encoding="utf-8")

            empty_payload = {"ai_plan": {"meta": {"count": 0}, "plans": []}}
            with (
                patch("stock_research.web.export_json.build_ai_plan_payload", return_value=empty_payload),
                patch("stock_research.web.export_json._mirror_to_frontend"),
            ):
                result = export_ai_plan(docs_dir)

            self.assertEqual(result, out)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8")), old_payload)


if __name__ == "__main__":
    unittest.main(verbosity=2)