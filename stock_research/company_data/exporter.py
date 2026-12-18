"""把 SQLite 缓存导出为 GitHub Pages 可直接加载的静态索引与分片文件。"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

CN_TZ = ZoneInfo("Asia/Shanghai")


def _write_json(path: Path, obj: Any, *, compact: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":")) if compact else json.dumps(obj, ensure_ascii=False, indent=1)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


_QUOTE_FIELDS = ["price", "pct", "mcap", "pe"]


def split_index_payload(index_obj: Dict[str, Any], shard_size: int = 100):
    """把全市场索引拆成「核心索引 + 市值/估值分片」。

    核心索引只保留搜索、筛选、排序与分页需要的字段（约省一半传输量）；
    价格、涨跌幅、市值、市盈率按原分片顺序写到 quotes/shard_XXXX.json，
    前端只对当前页涉及的 1~2 个分片按需加载。
    """
    fields = list(index_obj.get("fields") or [])
    core_fields = [f for f in fields if f not in _QUOTE_FIELDS]
    core_idx = [fields.index(f) for f in core_fields]
    quote_idx = [fields.index(f) for f in _QUOTE_FIELDS if f in fields]
    shard_i = fields.index("shard") if "shard" in fields else -1
    core_items: List[List[Any]] = []
    quotes: Dict[int, List[List[Any]]] = {}
    for row in index_obj.get("items") or []:
        core_items.append([row[i] if i < len(row) else None for i in core_idx])
        if shard_i >= 0:
            shard = int(row[shard_i] or 0)
        else:
            shard = 0
        quotes.setdefault(shard, []).append([row[i] if i < len(row) else None for i in quote_idx])
    core = {k: v for k, v in index_obj.items() if k not in ("fields", "items")}
    core["shard_size"] = int(shard_size)
    core["fields"] = core_fields
    core["quote_fields"] = [f for f in _QUOTE_FIELDS if f in fields]
    core["quotes_path"] = "quotes"
    core["items"] = core_items
    max_shard = max(quotes.keys()) if quotes else -1
    quote_shards = [quotes.get(i, []) for i in range(max_shard + 1)]
    return core, quote_shards


def export_all(
    store,
    config: Dict[str, Any],
    docs_dir: Path,
    module_specs: Dict[str, Any],
) -> Dict[str, Any]:
    companies = store.get_companies()
    modules_by_code = store.all_module_rows()
    shard_size = max(10, int((config.get("export") or {}).get("shard_size") or 100))
    data_root = Path(docs_dir) / "data" / "companies"
    shards_dir = data_root / "shards"
    shards_dir.mkdir(parents=True, exist_ok=True)

    now = datetime.now(CN_TZ)
    now_text = now.strftime("%Y-%m-%d %H:%M:%S")
    now_ts = time.time()

    details: List[Dict[str, Any]] = []
    index_items: List[List[Any]] = []
    counts = {
        "companies": len(companies),
        "profile_ok": 0,
        "profile_content": 0,
        "basic_ok": 0,
        "basic_content": 0,
        "reports_ok": 0,
        "reports_content": 0,
        "report_items": 0,
        "actions_ok": 0,
        "actions_content": 0,
        "market_ok": 0,
    }
    module_stats: Dict[str, Dict[str, int]] = {}
    errors: List[Dict[str, str]] = []
    freshness: Dict[str, List[float]] = {}

    for c in companies:
        code = c["code"]
        mods = modules_by_code.get(code, {})
        for mname, m in mods.items():
            st = str(m.get("status") or "ok")
            module_stats.setdefault(mname, {})
            module_stats[mname][st] = module_stats[mname].get(st, 0) + 1
            ts = float(m.get("fetched_at") or 0)
            if ts > 0:
                fr = freshness.setdefault(mname, [ts, ts])
                fr[0] = min(fr[0], ts)
                fr[1] = max(fr[1], ts)
            if st == "error" and len(errors) < 30:
                errors.append({"code": code, "name": c.get("name") or "", "module": mname, "error": str(m.get("error") or "")[:180]})

        mk = (mods.get("market_snapshot") or {}).get("data") or {}
        pf = mods.get("profile") or {}
        cb = mods.get("company_basic") or {}
        rr = mods.get("research_reports") or {}
        ca = mods.get("corporate_actions") or {}
        pf_data = pf.get("data") if isinstance(pf.get("data"), dict) else {}
        cb_data = cb.get("data") if isinstance(cb.get("data"), dict) else {}
        rr_data = rr.get("data") if isinstance(rr.get("data"), list) else []
        ca_data = ca.get("data") if isinstance(ca.get("data"), list) else []

        market_ok = bool(mk) and str((mods.get("market_snapshot") or {}).get("status") or "") == "ok"
        profile_ok = str(pf.get("status") or "") in ("ok", "warn")
        basic_ok = str(cb.get("status") or "") in ("ok", "warn")
        reports_ok = str(rr.get("status") or "") in ("ok", "warn")
        actions_ok = str(ca.get("status") or "") in ("ok", "warn")

        counts["market_ok"] += int(market_ok)
        counts["profile_ok"] += int(profile_ok)
        counts["profile_content"] += int(bool(pf_data.get("company_highlights") or pf_data.get("main_business")))
        counts["basic_ok"] += int(basic_ok)
        counts["basic_content"] += int(bool(cb_data.get("name_full") or cb_data.get("main_business")))
        counts["reports_ok"] += int(reports_ok)
        counts["reports_content"] += int(bool(rr_data))
        counts["report_items"] += len(rr_data)
        counts["actions_ok"] += int(actions_ok)
        counts["actions_content"] += int(bool(ca_data))

        basic = {
            "code": code,
            "ths_code": c.get("ths_code") or mk.get("ths_code") or "",
            "name": c.get("name") or mk.get("name") or "",
            "market": c.get("market") or "",
            "board": c.get("board") or "",
            "industry": c.get("industry") or mk.get("industry") or "",
            "pinyin": c.get("pinyin") or "",
            "updated_at": c.get("updated_at") or "",
        }
        details.append({"basic": basic, "modules": mods})

        # 索引使用短键减小体积：c=代码 n=名称 m=市场 b=板块 i=行业 p=拼音
        # px=价格 pct=涨跌幅 mc=总市值 pe=市盈率 rc=研报数 s=分片号 st=完整度
        status_code = 0 if ((profile_ok or basic_ok) and reports_ok) else (1 if (profile_ok or basic_ok or reports_ok) else 2)
        index_items.append(
            [
                code,
                basic["name"],
                basic["market"],
                basic["board"],
                basic["industry"],
                basic["pinyin"],
                mk.get("price"),
                mk.get("change_percent"),
                mk.get("market_cap"),
                mk.get("pe_ttm"),
                len(rr_data),
                0,  # shard，稍后填
                status_code,
            ]
        )

    total_shards = (len(details) + shard_size - 1) // shard_size if details else 0
    module_names = sorted(module_stats.keys())
    module_root = data_root / "modules"
    # 按模块拆分静态分片：主分片只保留公司基础资料与各模块元信息（状态/更新时间），
    # 各模块数据写到 modules/<模块名>/shard_XXXX.json。
    # 这样每天行情更新只改动 market_snapshot 分片，其他模块文件内容不变，Git 不会重复存大文件。
    for i in range(total_shards):
        chunk = details[i * shard_size : (i + 1) * shard_size]
        module_payloads: Dict[str, Dict[str, Any]] = {m: {} for m in module_names}
        main_chunk: List[Dict[str, Any]] = []
        for detail in chunk:
            code = detail["basic"]["code"]
            full_mods = detail.get("modules") or {}
            meta_mods: Dict[str, Any] = {}
            for mname, m in full_mods.items():
                if not isinstance(m, dict):
                    continue
                payload = {
                    "version": m.get("version"),
                    "fetched_at": m.get("fetched_at"),
                    "status": m.get("status"),
                    "error": m.get("error"),
                    "data": m.get("data"),
                }
                module_payloads.setdefault(mname, {})[code] = payload
                meta_mods[mname] = {
                    "version": m.get("version"),
                    "fetched_at": m.get("fetched_at"),
                    "status": m.get("status"),
                    "error": m.get("error"),
                    "split": True,
                }
            main_chunk.append({"basic": detail["basic"], "modules": meta_mods})
        _write_json(shards_dir / f"shard_{i:04d}.json", main_chunk, compact=True)
        for mname in sorted(module_payloads):
            mod_dir = module_root / mname
            payload = module_payloads[mname]
            target = mod_dir / f"shard_{i:04d}.json"
            if payload:
                _write_json(target, payload, compact=True)
            elif target.exists():
                try:
                    target.unlink()
                except Exception:
                    pass
    # 清理多余旧分片（主分片与各模块分片）
    for old in shards_dir.glob("shard_*.json"):
        try:
            idx = int(old.stem.split("_")[1])
        except Exception:
            continue
        if idx >= total_shards:
            try:
                old.unlink()
            except Exception:
                pass
    for mod_dir in module_root.iterdir() if module_root.is_dir() else []:
        if not mod_dir.is_dir():
            continue
        for old in mod_dir.glob("shard_*.json"):
            try:
                idx = int(old.stem.split("_")[1])
            except Exception:
                continue
            if idx >= total_shards:
                try:
                    old.unlink()
                except Exception:
                    pass
    for row in index_items:
        code = row[0]
        # details 与 companies 同序，按位置推分片即可
        pass
    # 按 details 顺序填 shard 编号（index_items 与 details 一一对应）
    for i, row in enumerate(index_items):
        row[11] = i // shard_size

    modules_meta = {}
    for name, spec in module_specs.items():
        modules_meta[name] = {
            "version": spec.version,
            "ttl_hours": spec.ttl_hours,
            "scope": spec.scope,
            "description": spec.description,
            "enabled": spec.enabled,
        }

    index_obj = {
        "generated_at": now_text,
        "generated_ts": now_ts,
        "schema_version": int(config.get("schema_version") or 1),
        "shard_size": shard_size,
        "count": len(index_items),
        "modules_meta": modules_meta,
        "module_shards": {mname: f"modules/{mname}" for mname in module_names},
        "fields": ["code", "name", "market", "board", "industry", "pinyin", "price", "pct", "mcap", "pe", "reports", "shard", "status"],
        "items": index_items,
    }
    core_index, quote_shards = split_index_payload(index_obj, shard_size)
    _write_json(data_root / "index.json", core_index, compact=True)
    quotes_dir = data_root / "quotes"
    quotes_dir.mkdir(parents=True, exist_ok=True)
    for qi, rows in enumerate(quote_shards):
        _write_json(quotes_dir / f"shard_{qi:04d}.json", rows, compact=True)
    for old_quote in quotes_dir.glob("shard_*.json"):
        try:
            qi = int(old_quote.stem.split("_")[1])
        except Exception:
            continue
        if qi >= len(quote_shards):
            try:
                old_quote.unlink()
            except Exception:
                pass

    quality = {
        "generated_at": now_text,
        "generated_ts": now_ts,
        "source": "同花顺免费只读接口（GitHub 公开项目 thsdk）+ 同花顺全 A 实时行情 + 东方财富 F10 公司资料 / 研报 / 分红",
        "source_note": "非同花顺官方付费接口；同花顺免费临时账号可能限频，失败模块会保留旧数据并在后续自动重试；公司基本资料由东方财富 F10 全量覆盖。",
        "counts": counts,
        "module_stats": module_stats,
        "freshness": {
            m: {"oldest": datetime.fromtimestamp(v[0], CN_TZ).strftime("%Y-%m-%d %H:%M:%S"), "newest": datetime.fromtimestamp(v[1], CN_TZ).strftime("%Y-%m-%d %H:%M:%S")}
            for m, v in freshness.items()
        },
        "recent_errors": errors,
        "modules_meta": modules_meta,
        "total_shards": total_shards,
    }
    _write_json(data_root / "quality.json", quality, compact=False)
    return quality