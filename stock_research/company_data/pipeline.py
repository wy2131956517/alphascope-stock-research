"""全市场公司资料库增量同步管线。

设计原则：
- 模块自动发现：新增模块文件并启用后，自动纳入所有公司的抓取与导出；
- 增量更新：按模块 TTL 和版本号决定是否抓取，失败模块永远优先重试；
- 可恢复：所有结果落 SQLite，定时导出静态分片；中断后重跑会跳过已完成项；
- 可追踪：每个公司、每个模块记录 fetched_at / status / error，并生成质量报告。
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from .config import ROOT, load_config
from .exporter import export_all
from .registry import ModuleSpec, get_module_specs
from .store import CompanyStore, DEFAULT_DB_PATH
from .tencent_snapshot import fetch_tencent_market_snapshots


def _select_modules(
    specs: Dict[str, ModuleSpec],
    requested: Optional[Sequence[str]],
) -> Tuple[List[str], List[ModuleSpec], List[ModuleSpec]]:
    if requested:
        names = [x.strip() for x in requested if x and x.strip()]
        unknown = [x for x in names if x not in specs]
        if unknown:
            raise ValueError(f"未知模块：{', '.join(unknown)}；可用模块：{', '.join(specs)}")
        selected = names
    else:
        selected = [name for name, spec in specs.items() if spec.enabled]
    batch = [specs[n] for n in selected if specs[n].scope == "batch"]
    batch.sort(key=lambda s: 0 if s.name == "market_snapshot" else 1)
    company = [specs[n] for n in selected if specs[n].scope == "company"]
    return selected, batch, company


def _is_due(rec: Optional[Dict[str, Any]], spec: ModuleSpec, now: float, force: bool) -> bool:
    if force or rec is None:
        return True
    if str(rec.get("status") or "") == "error":
        return True
    if int(rec.get("version") or 0) != int(spec.version):
        return True
    ttl_sec = max(0.0, float(spec.ttl_hours) * 3600.0)
    return (now - float(rec.get("fetched_at") or 0)) >= ttl_sec


def _run_batch_module(
    store: CompanyStore,
    spec: ModuleSpec,
    now: float,
    force: bool,
    verbose: bool = True,
) -> Tuple[int, Optional[str]]:
    meta_key = f"batch_last_run:{spec.name}"
    last = float(store.meta_get(meta_key, 0) or 0)
    last_version = int(store.meta_get(f"batch_version:{spec.name}", 0) or 0)
    if (
        not force
        and last
        and last_version == int(spec.version)
        and (now - last) < max(0.0, spec.ttl_hours * 3600.0)
    ):
        return 0, None
    inst = spec.cls(spec.params)
    batch_error = ""
    try:
        data_map = inst.fetch_all()
    except Exception as exc:
        data_map = {}
        batch_error = str(exc)

    if not isinstance(data_map, dict):
        data_map = {}
        if not batch_error:
            batch_error = "批量接口返回数据类型错误"

    existing_codes = {c["code"] for c in store.get_companies()}

    # 同花顺免费会话在非交易时段或限频时可能登录失败。行情是全市场页面的核心字段，
    # 失败时切换到已验证可用的腾讯批量快照，并保留公司库里的行业/同花顺代码。
    if spec.name == "market_snapshot" and not data_map and existing_codes:
        try:
            company_meta = {c["code"]: c for c in store.get_companies()}
            fallback_map = fetch_tencent_market_snapshots(existing_codes)
            for code, row in fallback_map.items():
                meta = company_meta.get(code) or {}
                row["ths_code"] = str(meta.get("ths_code") or "")
                row["industry"] = str(meta.get("industry") or "")
            if fallback_map:
                data_map = fallback_map
                batch_error = ""
                if verbose:
                    print(
                        f"[批量] {spec.name} 主源不可用，已切换腾讯备用源：{len(data_map)} 家",
                        flush=True,
                    )
        except Exception as exc:  # noqa: BLE001
            batch_error = f"{batch_error}; 腾讯备用源失败：{type(exc).__name__}: {exc}"

    if not data_map:
        return 0, batch_error or "批量接口返回空数据"

    restrict = spec.name != "market_snapshot" and bool(existing_codes)
    fill_missing = bool(getattr(inst, "fill_missing", False))
    empty_value = getattr(inst, "empty_value", None)
    count = 0
    saved_codes = set()
    for code, data in data_map.items():
        if restrict and code not in existing_codes:
            continue
        issues = inst.validate(data) or []
        status = "warn" if issues else "ok"
        store.save_module(
            code,
            spec.name,
            version=spec.version,
            status=status,
            data=data,
            error="; ".join(issues)[:400],
            fetched_at=now,
        )
        saved_codes.add(code)
        if spec.name == "market_snapshot" and isinstance(data, dict):
            store.upsert_company(
                code,
                ths_code=str(data.get("ths_code") or ""),
                name=str(data.get("name") or ""),
                industry=str(data.get("industry") or ""),
                updated_at=time.strftime("%Y-%m-%d %H:%M:%S"),
            )
        count += 1
    if fill_missing and existing_codes:
        for code in existing_codes - saved_codes:
            store.save_module(
                code,
                spec.name,
                version=spec.version,
                status="ok",
                data=empty_value,
                error="",
                fetched_at=now,
            )
            count += 1
    store.meta_set(meta_key, now)
    store.meta_set(f"batch_version:{spec.name}", int(spec.version))
    store.commit()
    return count, None


def run_sync(
    *,
    config_path: Path | None = None,
    db_path: Path | str | None = None,
    modules: Optional[Sequence[str]] = None,
    codes: Optional[Iterable[str]] = None,
    limit: Optional[int] = None,
    force: bool = False,
    max_minutes: Optional[float] = None,
    export: bool = True,
    docs_dir: Path | str | None = None,
    reset: bool = False,
    verbose: bool = True,
) -> Dict[str, Any]:
    cfg = load_config(config_path)
    specs = get_module_specs(cfg)
    docs = Path(docs_dir) if docs_dir else ROOT / "docs"
    dbp = Path(db_path) if db_path else DEFAULT_DB_PATH
    if reset and dbp.exists():
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(dbp) + suffix)
            if p.exists():
                try:
                    p.unlink()
                except Exception:
                    pass

    store = CompanyStore(dbp)
    hydrated = 0
    if store.count_companies() == 0 and not reset and docs.is_dir():
        hydrated = store.hydrate_from_export(docs)
        if hydrated and verbose:
            print(f"已从静态分片回填缓存：{hydrated} 家公司", flush=True)

    selected, batch_specs, company_specs = _select_modules(specs, modules)
    if store.count_companies() == 0 and "market_snapshot" not in selected:
        if "market_snapshot" in specs:
            selected.append("market_snapshot")
            batch_specs.append(specs["market_snapshot"])
            batch_specs.sort(key=lambda s: 0 if s.name == "market_snapshot" else 1)
            company_specs = [s for s in company_specs if s.name != "market_snapshot"]

    started = time.time()
    max_seconds = None if max_minutes is None else max(1.0, float(max_minutes) * 60.0)
    def time_left() -> bool:
        return max_seconds is None or (time.time() - started) < max_seconds

    summary: Dict[str, Any] = {
        "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "selected_modules": selected,
        "batch": {},
        "companies_processed": 0,
        "calls_ok": 0,
        "calls_warn": 0,
        "calls_error": 0,
        "errors_retried": 0,
        "universe": 0,
        "stopped_early": False,
    }

    # 1) 批量模块（全市场快照）先跑，构建公司主表
    for spec in batch_specs:
        if not time_left():
            summary["stopped_early"] = True
            break
        t0 = time.time()
        if verbose:
            print(f"[批量] {spec.name} 开始…", flush=True)
        saved, err = _run_batch_module(store, spec, time.time(), force, verbose)
        if err:
            summary["batch"][spec.name] = {"ok": False, "error": err}
            if verbose:
                print(f"[批量] {spec.name} 失败：{err[:160]}", flush=True)
        else:
            summary["batch"][spec.name] = {"ok": True, "count": saved, "seconds": round(time.time() - t0, 1)}
            if verbose:
                print(f"[批量] {spec.name} 完成：{saved} 家，{time.time()-t0:.1f}s", flush=True)

    companies = store.get_companies()
    summary["universe"] = len(companies)
    if not companies:
        store.close()
        raise RuntimeError("没有可用公司池：market_snapshot 未成功且本地无缓存，请检查网络或稍后重试")

    codes_filter: Optional[Set[str]] = None
    if codes:
        codes_filter = {str(x).strip() for x in codes if str(x).strip()}
    if codes_filter:
        companies = [c for c in companies if c["code"] in codes_filter]
    if limit:
        companies = companies[: max(1, int(limit))]

    now = time.time()
    # 预算：统计待处理公司数（不调用接口）
    pending_count = 0
    for c in companies:
        if any(_is_due(store.get_module(c["code"], spec.name), spec, now, force) for spec in company_specs):
            pending_count += 1
    summary["pending_companies"] = pending_count
    if verbose:
        print(
            f"公司池 {len(companies)} 家，本次待更新 {pending_count} 家，模块 {[s.name for s in company_specs]}",
            flush=True,
        )

    export_every = int((cfg.get("export") or {}).get("export_every_companies") or 300)
    pacing = max(0.0, float(cfg.get("pacing_seconds") or 0.0))
    last_export_done = 0
    consecutive_errors = 0
    auth_failures = 0
    broken_mods: set[str] = set()
    error_queue: List[Tuple[str, ModuleSpec]] = []
    code_to_ths = {c["code"]: c.get("ths_code") or "" for c in companies}

    try:
        for idx, c in enumerate(companies, 1):
            if not time_left():
                summary["stopped_early"] = True
                if verbose:
                    print("达到时间上限，保存当前进度并退出，下次运行会自动续跑。", flush=True)
                break
            code = c["code"]
            if codes_filter and code not in codes_filter:
                continue
            due_mods = [
                spec
                for spec in company_specs
                if spec.name not in broken_mods
                and _is_due(store.get_module(code, spec.name), spec, time.time(), force)
            ]
            if not due_mods:
                if len(broken_mods) >= len(company_specs):
                    summary["stopped_early"] = True
                    if verbose:
                        print("所有待更新模块均已触发鉴权/接口熔断，保留历史数据并提前退出。", flush=True)
                    break
                continue
            summary["companies_processed"] += 1
            for spec in due_mods:
                if spec.name in broken_mods:
                    continue
                old = store.get_module(code, spec.name)
                inst = spec.cls(spec.params)
                try:
                    data = inst.fetch(code, c.get("ths_code") or "")
                    issues = inst.validate(data) or []
                    status = "warn" if issues else "ok"
                    store.save_module(
                        code,
                        spec.name,
                        version=spec.version,
                        status=status,
                        data=data,
                        error="; ".join(issues)[:400],
                    )
                    if status == "warn":
                        summary["calls_warn"] += 1
                    else:
                        summary["calls_ok"] += 1
                    consecutive_errors = 0
                    auth_failures = 0
                except Exception as exc:
                    summary["calls_error"] += 1
                    consecutive_errors += 1
                    error_queue.append((code, spec))
                    err_msg = f"{type(exc).__name__}: {exc}"
                    is_auth_err = any(k in err_msg for k in ("会话登录失败", "登录失败", "未登录", "auth"))
                    if is_auth_err:
                        auth_failures += 1
                    # 无论上一次 status 是 ok/warn/error，只要已有旧 data 就无条件保留，绝不覆写为 null
                    preserved_data = (old or {}).get("data") if isinstance(old, dict) else None
                    preserved_status = (old or {}).get("status") if (is_auth_err and preserved_data is not None) else "error"
                    store.save_module(
                        code,
                        spec.name,
                        version=spec.version,
                        status=preserved_status or "error",
                        data=preserved_data,
                        error=err_msg,
                        fetched_at=float((old or {}).get("fetched_at") or 0) or None,
                    )
                    if auth_failures >= 3:
                        try:
                            from ..providers import ths_free

                            reauthed = bool(ths_free.ensure_auth(force=True))
                        except Exception:
                            reauthed = False
                        if not reauthed:
                            broken_mods.add(spec.name)
                            summary.setdefault("circuit_broken_modules", []).append(spec.name)
                            if verbose:
                                print(
                                    f"模块 {spec.name} 连续鉴权失败（{auth_failures} 次）且重登失败，已熔断跳过以保留历史数据。",
                                    flush=True,
                                )
                            consecutive_errors = 0
                            continue
                        auth_failures = 0
                    if consecutive_errors >= 8:
                        if verbose:
                            print("连续接口失败，暂停 3 秒并重新登录免费会话…", flush=True)
                        time.sleep(3.0)
                        try:
                            from ..providers import ths_free

                            ths_free.ensure_auth(force=True)
                        except Exception:
                            pass
                        consecutive_errors = 0
                if pacing:
                    time.sleep(pacing)

            if summary["companies_processed"] % 25 == 0:
                store.commit()
            if summary["companies_processed"] % 25 == 0 and verbose:
                elapsed = time.time() - started
                rate = summary["companies_processed"] / elapsed if elapsed > 0 else 0
                eta = (pending_count - summary["companies_processed"]) / rate if rate > 0 else 0
                print(
                    f"进度 {summary['companies_processed']}/{pending_count} 家 | 成功 {summary['calls_ok']} 次 | 告警 {summary['calls_warn']} | 失败 {summary['calls_error']} | 已用 {elapsed/60:.1f} 分钟 | 预计剩余 {eta/60:.1f} 分钟",
                    flush=True,
                )
            if export and summary["companies_processed"] - last_export_done >= export_every:
                store.commit()
                export_all(store, cfg, docs, specs)
                last_export_done = summary["companies_processed"]
                if verbose:
                    print(f"  已增量导出静态分片（{summary['companies_processed']} 家进度）", flush=True)

        # 2) 对失败项统一补抓一轮（在时间允许的情况下）
        if error_queue and time_left():
            if verbose:
                print(f"尝试补抓 {len(error_queue)} 个失败模块…", flush=True)
            seen_pairs = set()
            for code, spec in error_queue:
                if (code, spec.name) in seen_pairs:
                    continue
                seen_pairs.add((code, spec.name))
                if not time_left():
                    summary["stopped_early"] = True
                    break
                rec = store.get_module(code, spec.name)
                if not rec or rec.get("status") != "error":
                    continue
                time.sleep(0.6)
                inst = spec.cls(spec.params)
                try:
                    data = inst.fetch(code, code_to_ths.get(code) or "")
                    issues = inst.validate(data) or []
                    store.save_module(
                        code,
                        spec.name,
                        version=spec.version,
                        status="warn" if issues else "ok",
                        data=data,
                        error="; ".join(issues)[:400],
                    )
                    summary["errors_retried"] += 1
                    summary["calls_ok"] += 1
                    summary["calls_error"] -= 1
                except Exception as exc:
                    old = store.get_module(code, spec.name)
                    store.save_module(
                        code,
                        spec.name,
                        version=spec.version,
                        status="error",
                        data=(old or {}).get("data"),
                        error=f"{type(exc).__name__}: {exc}",
                        fetched_at=float((old or {}).get("fetched_at") or 0) or None,
                    )
    except KeyboardInterrupt:
        summary["stopped_early"] = True
        if verbose:
            print("收到中断，正在保存缓存和已抓取数据…", flush=True)

    store.commit()
    quality = None
    if export:
        quality = export_all(store, cfg, docs, specs)
    summary["quality"] = quality
    summary["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    summary["seconds"] = round(time.time() - started, 1)
    store.close()
    if verbose:
        if quality:
            c = quality["counts"]
            print(
                f"完成：公司 {c['companies']} | 画像 {c['profile_ok']} | 有研报公司 {c['reports_content']}（共 {c['report_items']} 篇） | 公司行动 {c['actions_ok']} | 本次错误 {summary['calls_error']}",
                flush=True,
            )
        else:
            print(f"完成：处理公司 {summary['companies_processed']} 家，成功 {summary['calls_ok']}，失败 {summary['calls_error']}", flush=True)
    return summary