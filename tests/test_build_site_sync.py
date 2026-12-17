"""build_site.py 中 ``sync_nuxt_to_docs`` 容错与顺序测试（标准库 unittest，不联网、不真实构建）。

运行：
    .venv\\Scripts\\python.exe -m unittest tests.test_build_site_sync -v
    .venv\\Scripts\\python.exe -m unittest discover -s tests -v
"""

from __future__ import annotations

import io
import os
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import build_site  # noqa: E402


class _Proc:
    """伪子进程结果，只暴露 returncode 与 stderr。"""

    def __init__(self, returncode: int = 0, stderr: str = "") -> None:
        self.returncode = returncode
        self.stderr = stderr


class _Recorder:
    """伪 runner / export_runner：记录调用参数并返回预设退出码。"""

    def __init__(self, returncode: int = 0, stderr: str = "") -> None:
        self.calls: List[dict] = []
        self.returncode = returncode
        self.stderr = stderr

    def __call__(self, cmd: List[str], cwd: Optional[Path] = None, check: bool = False) -> _Proc:
        self.calls.append({"cmd": list(cmd), "cwd": cwd})
        return _Proc(self.returncode, self.stderr)


def _make_fake_root(tmp_path: Path, with_output: bool = True) -> Path:
    frontend = tmp_path / "frontend"
    if with_output:
        public = frontend / ".output" / "public"
        public.mkdir(parents=True, exist_ok=True)
        (public / "index.html").write_text("<html></html>", encoding="utf-8")
    return tmp_path


class TestSyncNuxtToDocs(unittest.TestCase):
    def test_default_order_export_then_sync(self) -> None:
        """默认顺序：先 export_json all，再 node sync-to-docs --apply（cwd=frontend）。"""
        root = _make_fake_root(self._tmp)
        export = _Recorder(0)
        runner = _Recorder(0)

        res = build_site.sync_nuxt_to_docs(
            root,
            runner=runner,
            which=lambda _name: "/usr/bin/node",
            export_runner=export,
        )

        self.assertEqual(res["status"], "synced")
        self.assertEqual(res["export_returncode"], 0)
        self.assertEqual(res["sync_returncode"], 0)
        # 先导出、后同步
        self.assertEqual(len(export.calls), 1)
        self.assertEqual(len(runner.calls), 1)
        self.assertEqual(export.calls[0]["cwd"], root)
        self.assertEqual(export.calls[0]["cmd"][-1], "all")
        self.assertTrue(export.calls[0]["cmd"][-2].endswith("web.export_json"))
        self.assertEqual(runner.calls[0]["cwd"], root / "frontend")
        self.assertEqual(
            runner.calls[0]["cmd"],
            ["node", "scripts/sync-to-docs.mjs", "--apply"],
        )

    def test_skipped_no_output(self) -> None:
        """无 .output 产物 → skipped_no_output，不调用任何子进程。"""
        root = _make_fake_root(self._tmp, with_output=False)
        export = _Recorder(0)
        runner = _Recorder(0)

        res = build_site.sync_nuxt_to_docs(
            root,
            runner=runner,
            which=lambda _name: "/usr/bin/node",
            export_runner=export,
        )

        self.assertEqual(res["status"], "skipped_no_output")
        self.assertEqual(export.calls, [])
        self.assertEqual(runner.calls, [])

    def test_skipped_no_node(self) -> None:
        """node 缺失 → skipped_no_node，不调用任何子进程。"""
        root = _make_fake_root(self._tmp)
        export = _Recorder(0)
        runner = _Recorder(0)

        res = build_site.sync_nuxt_to_docs(
            root,
            runner=runner,
            which=lambda _name: None,
            export_runner=export,
        )

        self.assertEqual(res["status"], "skipped_no_node")
        self.assertEqual(export.calls, [])
        self.assertEqual(runner.calls, [])

    def test_failed_when_sync_nonzero(self) -> None:
        """sync 非 0 → failed 且打印 WARN；函数不抛异常（main 返回码仍为 0）。"""
        root = _make_fake_root(self._tmp)
        export = _Recorder(0)
        runner = _Recorder(1, stderr="boom")
        buf = io.StringIO()

        with redirect_stdout(buf):
            res = build_site.sync_nuxt_to_docs(
                root,
                runner=runner,
                which=lambda _name: "/usr/bin/node",
                export_runner=export,
            )

        self.assertEqual(res["status"], "failed")
        self.assertEqual(res["sync_returncode"], 1)
        self.assertEqual(len(runner.calls), 1)
        self.assertIn("WARN", buf.getvalue())

    def test_skip_flag_and_env(self) -> None:
        """--skip-nuxt-sync 与环境变量 ALPHASCOPE_SKIP_NUXT_SYNC=1 均跳过。"""
        root = _make_fake_root(self._tmp)
        export = _Recorder(0)
        runner = _Recorder(0)

        # 参数跳过
        res = build_site.sync_nuxt_to_docs(
            root,
            runner=runner,
            which=lambda _name: "/usr/bin/node",
            export_runner=export,
            skip_flag=True,
        )
        self.assertEqual(res["status"], "skipped_flag")
        self.assertEqual(export.calls, [])
        self.assertEqual(runner.calls, [])

        # 环境变量跳过
        old = os.environ.get("ALPHASCOPE_SKIP_NUXT_SYNC")
        try:
            os.environ["ALPHASCOPE_SKIP_NUXT_SYNC"] = "1"
            res_env = build_site.sync_nuxt_to_docs(
                root,
                runner=runner,
                which=lambda _name: "/usr/bin/node",
                export_runner=export,
            )
        finally:
            if old is None:
                os.environ.pop("ALPHASCOPE_SKIP_NUXT_SYNC", None)
            else:
                os.environ["ALPHASCOPE_SKIP_NUXT_SYNC"] = old
        self.assertEqual(res_env["status"], "skipped_flag")

    def test_export_failure_warns_but_sync_continues(self) -> None:
        """export 失败只 WARN，仍继续执行 sync；sync 成功则状态为 synced。"""
        root = _make_fake_root(self._tmp)
        export = _Recorder(1, stderr="export boom")
        runner = _Recorder(0)
        buf = io.StringIO()

        with redirect_stdout(buf):
            res = build_site.sync_nuxt_to_docs(
                root,
                runner=runner,
                which=lambda _name: "/usr/bin/node",
                export_runner=export,
            )

        self.assertEqual(res["status"], "synced")
        self.assertEqual(res["export_returncode"], 1)
        self.assertEqual(res["sync_returncode"], 0)
        self.assertEqual(len(export.calls), 1)
        self.assertEqual(len(runner.calls), 1)
        self.assertIn("WARN", buf.getvalue())

    # ------------------------------------------------------------------
    # 用临时目录隔离每个用例，避免伪产物互相污染。
    # ------------------------------------------------------------------
    def setUp(self) -> None:
        import tempfile

        self._tmp = Path(tempfile.mkdtemp(prefix="build_site_sync_"))

    def tearDown(self) -> None:
        import shutil as _shutil

        _shutil.rmtree(self._tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
