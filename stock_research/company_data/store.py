"""SQLite 缓存层：保存公司主表与每个模块的抓取状态（TTL、错误、数据）。

工作库放在 .cache/company_data/，不进入公开仓库；首次在 CI/新机器运行时
会自动从已提交的 docs/data/companies/shards 回填缓存，从而只刷新过期模块。
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = ROOT / ".cache" / "company_data" / "company_data.sqlite3"
DIRECTORY_PATH = ROOT / "stock_research" / "data" / "a_share_directory.json"


def market_of(code: str, ths_code: str = "") -> str:
    tc = str(ths_code or "").upper()
    if tc.startswith("USHA") or str(code).startswith("6"):
        return "SH"
    if tc.startswith("USZA") or str(code).startswith(("0", "3")):
        return "SZ"
    return "BJ"


def board_of(code: str, market: str = "") -> str:
    c = str(code)
    if c.startswith(("688", "689")):
        return "科创板"
    if c.startswith(("300", "301", "302")):
        return "创业板"
    if market == "BJ" or c.startswith(("4", "8", "92")):
        return "北交所"
    return "主板"


def _load_pinyin_map() -> Dict[str, str]:
    try:
        data = json.loads(DIRECTORY_PATH.read_text(encoding="utf-8"))
        out: Dict[str, str] = {}
        for item in data.get("items") or []:
            if isinstance(item, (list, tuple)) and len(item) >= 3:
                out[str(item[0])] = str(item[2] or "")
        return out
    except Exception:
        return {}


class CompanyStore:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else DEFAULT_DB_PATH
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), timeout=30)
        self.conn.row_factory = sqlite3.Row
        self._pinyin = _load_pinyin_map()
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS companies (
                code TEXT PRIMARY KEY,
                ths_code TEXT DEFAULT '',
                name TEXT DEFAULT '',
                market TEXT DEFAULT '',
                board TEXT DEFAULT '',
                industry TEXT DEFAULT '',
                pinyin TEXT DEFAULT '',
                updated_at TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS module_data (
                code TEXT NOT NULL,
                module TEXT NOT NULL,
                version INTEGER DEFAULT 1,
                fetched_at REAL DEFAULT 0,
                status TEXT DEFAULT 'ok',
                error TEXT DEFAULT '',
                data_json TEXT DEFAULT 'null',
                PRIMARY KEY (code, module)
            );
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_module_name ON module_data(module);
            """
        )
        self.conn.commit()

    def close(self) -> None:
        try:
            self.conn.commit()
            self.conn.close()
        except Exception:
            pass

    def commit(self) -> None:
        self.conn.commit()

    def count_companies(self) -> int:
        row = self.conn.execute("SELECT COUNT(*) AS n FROM companies").fetchone()
        return int(row["n"] if row else 0)

    def upsert_company(
        self,
        code: str,
        *,
        ths_code: str = "",
        name: str = "",
        industry: str = "",
        updated_at: str = "",
    ) -> None:
        market = market_of(code, ths_code)
        board = board_of(code, market)
        pinyin = self._pinyin.get(code, "")
        self.conn.execute(
            """
            INSERT INTO companies(code, ths_code, name, market, board, industry, pinyin, updated_at)
            VALUES(?,?,?,?,?,?,?,?)
            ON CONFLICT(code) DO UPDATE SET
                ths_code=CASE WHEN excluded.ths_code <> '' THEN excluded.ths_code ELSE companies.ths_code END,
                name=CASE WHEN excluded.name <> '' THEN excluded.name ELSE companies.name END,
                market=excluded.market,
                board=excluded.board,
                industry=CASE WHEN excluded.industry <> '' THEN excluded.industry ELSE companies.industry END,
                pinyin=CASE WHEN excluded.pinyin <> '' THEN excluded.pinyin ELSE companies.pinyin END,
                updated_at=CASE WHEN excluded.updated_at <> '' THEN excluded.updated_at ELSE companies.updated_at END
            """,
            (code, ths_code, name, market, board, industry, pinyin, updated_at),
        )

    def get_companies(self) -> List[Dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM companies ORDER BY code").fetchall()
        return [dict(r) for r in rows]

    def save_module(
        self,
        code: str,
        module: str,
        *,
        version: int,
        status: str,
        data: Any,
        error: str = "",
        fetched_at: Optional[float] = None,
    ) -> None:
        ts = float(fetched_at if fetched_at is not None else time.time())
        self.conn.execute(
            """
            INSERT INTO module_data(code, module, version, fetched_at, status, error, data_json)
            VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(code, module) DO UPDATE SET
                version=excluded.version,
                fetched_at=excluded.fetched_at,
                status=excluded.status,
                error=excluded.error,
                data_json=excluded.data_json
            """,
            (code, module, int(version), ts, status, str(error or "")[:500], json.dumps(data, ensure_ascii=False)),
        )

    def get_module(self, code: str, module: str) -> Optional[Dict[str, Any]]:
        row = self.conn.execute(
            "SELECT version, fetched_at, status, error, data_json FROM module_data WHERE code=? AND module=?",
            (code, module),
        ).fetchone()
        if not row:
            return None
        try:
            data = json.loads(row["data_json"])
        except Exception:
            data = None
        return {
            "version": int(row["version"] or 1),
            "fetched_at": float(row["fetched_at"] or 0),
            "status": str(row["status"] or "ok"),
            "error": str(row["error"] or ""),
            "data": data,
        }

    def all_module_rows(self) -> Dict[str, Dict[str, Dict[str, Any]]]:
        rows = self.conn.execute(
            "SELECT code, module, version, fetched_at, status, error, data_json FROM module_data ORDER BY code, module"
        ).fetchall()
        out: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for row in rows:
            try:
                data = json.loads(row["data_json"])
            except Exception:
                data = None
            out.setdefault(row["code"], {})[row["module"]] = {
                "version": int(row["version"] or 1),
                "fetched_at": float(row["fetched_at"] or 0),
                "status": str(row["status"] or "ok"),
                "error": str(row["error"] or ""),
                "data": data,
            }
        return out

    def meta_get(self, key: str, default: Any = None) -> Any:
        row = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        if not row:
            return default
        try:
            return json.loads(row["value"])
        except Exception:
            return row["value"]

    def meta_set(self, key: str, value: Any) -> None:
        self.conn.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value, ensure_ascii=False)),
        )

    def hydrate_from_export(self, docs_dir: Path) -> int:
        """从已提交的静态分片回填缓存；返回回填公司数量。"""
        shards_dir = Path(docs_dir) / "data" / "companies" / "shards"
        files = sorted(shards_dir.glob("shard_*.json")) if shards_dir.is_dir() else []
        if not files:
            return 0
        loaded = 0
        known_codes = set()
        max_fetched: Dict[str, float] = {}
        latest_version: Dict[str, int] = {}
        for fp in files:
            try:
                rows = json.loads(fp.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(rows, list):
                continue
            for detail in rows:
                basic = detail.get("basic") or {}
                code = str(basic.get("code") or "")
                if len(code) != 6:
                    continue
                known_codes.add(code)
                self.upsert_company(
                    code,
                    ths_code=str(basic.get("ths_code") or ""),
                    name=str(basic.get("name") or ""),
                    industry=str(basic.get("industry") or ""),
                    updated_at=str(basic.get("updated_at") or ""),
                )
                if str(basic.get("pinyin") or ""):
                    self.conn.execute("UPDATE companies SET pinyin=? WHERE code=?", (basic["pinyin"], code))
                for mname, m in (detail.get("modules") or {}).items():
                    if not isinstance(m, dict):
                        continue
                    fetched = float(m.get("fetched_at") or 0)
                    mod_ver = int(m.get("version") or 1)
                    self.save_module(
                        code,
                        mname,
                        version=mod_ver,
                        status=str(m.get("status") or "ok"),
                        data=m.get("data"),
                        error=str(m.get("error") or ""),
                        fetched_at=fetched,
                    )
                    if fetched > max_fetched.get(mname, 0):
                        max_fetched[mname] = fetched
                    if mod_ver > latest_version.get(mname, 0):
                        latest_version[mname] = mod_ver
                loaded += 1
        # 回填按模块拆分的分片（modules/<模块名>/shard_*.json）
        module_root = Path(docs_dir) / "data" / "companies" / "modules"
        if module_root.is_dir():
            for mod_dir in sorted(module_root.iterdir()):
                if not mod_dir.is_dir():
                    continue
                mname = mod_dir.name
                for fp in sorted(mod_dir.glob("shard_*.json")):
                    try:
                        payload = json.loads(fp.read_text(encoding="utf-8"))
                    except Exception:
                        continue
                    if not isinstance(payload, dict):
                        continue
                    for code, m in payload.items():
                        if code not in known_codes or not isinstance(m, dict):
                            continue
                        fetched = float(m.get("fetched_at") or 0)
                        mod_ver = int(m.get("version") or 1)
                        self.save_module(
                            code,
                            mname,
                            version=mod_ver,
                            status=str(m.get("status") or "ok"),
                            data=m.get("data"),
                            error=str(m.get("error") or ""),
                            fetched_at=fetched,
                        )
                        if fetched > max_fetched.get(mname, 0):
                            max_fetched[mname] = fetched
                        if mod_ver > latest_version.get(mname, 0):
                            latest_version[mname] = mod_ver
        # 恢复批量模块的最近运行时间与版本，避免 CI/新机器回填后无视 TTL/版本全量重抓
        for mname, ts in max_fetched.items():
            self.meta_set(f"batch_last_run:{mname}", ts)
        for mname, ver in latest_version.items():
            self.meta_set(f"batch_version:{mname}", ver)
        self.conn.commit()
        return loaded

    def quality_stats(self) -> Dict[str, Any]:
        companies = self.count_companies()
        rows = self.conn.execute(
            "SELECT module, status, COUNT(*) AS n FROM module_data GROUP BY module, status"
        ).fetchall()
        stats: Dict[str, Any] = {}
        for row in rows:
            m = str(row["module"])
            s = str(row["status"])
            stats.setdefault(m, {})[s] = int(row["n"])
        return {"companies": companies, "modules": stats}