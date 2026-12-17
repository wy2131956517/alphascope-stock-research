"""公司资料库数据源封装（同花顺免费只读接口）。

所有函数在重试后仍失败时抛出异常，由 pipeline 记录 error 状态，下一次运行自动补抓。
这样可以把“接口失败”和“公司本来没有研报/分红”区分开，保证数据质量可追踪。
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, List
from zoneinfo import ZoneInfo

import requests

from ..providers import ths_free

CN_TZ = ZoneInfo("Asia/Shanghai")
HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
    "Referer": "https://data.eastmoney.com/",
}


def _thsdk():
    try:
        import thsdk  # type: ignore

        return thsdk
    except Exception as exc:  # pragma: no cover - 依赖缺失时的明确报错
        raise RuntimeError("thsdk 未安装，请先 pip install thsdk") from exc


def request(fn: Callable[[], Any], attempts: int = 3, base_delay: float = 0.8) -> Any:
    """带认证检查、指数退避和必要重登的请求外层。"""
    last_exc: Exception | None = None
    for i in range(max(1, attempts)):
        try:
            if not ths_free.ensure_auth():
                raise RuntimeError("同花顺免费会话登录失败")
            return fn()
        except Exception as exc:
            last_exc = exc
            msg = str(exc).lower()
            if any(k in msg for k in ("auth", "session", "login", "not_authenticated")):
                ths_free.ensure_auth(force=True)
            if i + 1 < attempts:
                time.sleep(base_delay * (2**i))
    assert last_exc is not None
    raise last_exc


def _to_dict(obj: Any) -> Dict[str, Any]:
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "to_dict"):
        out = obj.to_dict()
        return out if isinstance(out, dict) else {}
    return {}


def _clean(value: Any) -> str:
    return str(value or "").replace("\u3000", " ").strip()


def fetch_all_a_share_quotes(page_size: int = 500) -> List[Dict[str, Any]]:
    """拉取同花顺全部活跃 A 股实时表头。

    优先一次性取全量（limit=10000），避免盘中涨跌榜实时重排导致分页漏股；
    如果服务端单次上限变化，再降级为多轮分页取并集。
    """
    thsdk = _thsdk()
    seen: Dict[str, Dict[str, Any]] = {}

    def _absorb(rows: Any) -> int:
        n = 0
        for row in rows or []:
            d = _to_dict(row)
            code = _clean(d.get("code"))
            if len(code) != 6:
                continue
            ths_code = _clean(d.get("ths_code")) or ths_free.to_ths_code(code)
            d["code"] = code
            d["ths_code"] = ths_code
            d["name"] = _clean(d.get("name"))
            seen[code] = d
            n += 1
        return n

    rows_all = request(lambda: thsdk.all_a_share_quotes(offset=0, limit=10000)) or []
    _absorb(rows_all)
    if len(seen) < 4000:
        # 极端降级：多轮分页并集，防止实时排序造成遗漏
        for _pass in range(2):
            offset = 0
            for _ in range(40):
                rows = request(lambda off=offset: thsdk.all_a_share_quotes(offset=off, limit=page_size)) or []
                if not rows:
                    break
                _absorb(rows)
                if len(rows) < page_size:
                    break
                offset += page_size
    if not seen:
        raise RuntimeError("all_a_share_quotes 未返回任何公司")
    return [seen[c] for c in sorted(seen)]


def fetch_eastmoney_reports(days: int = 180, per_stock: int = 3) -> Dict[str, List[Dict[str, Any]]]:
    """东方财富全市场研报批量列表（按股票分组，保留每只最新 N 篇）。

    该接口不按单股逐只查询，适合全市场覆盖；标题/机构/评级/日期/链接均来自原文列表。
    """
    end = date.today()
    begin = end - timedelta(days=max(1, int(days)))
    url = "https://reportapi.eastmoney.com/report/list"
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    seen_ids: set[str] = set()
    page_no = 1
    total_pages = 1
    while page_no <= total_pages and page_no <= 80:
        params = {
            "industryCode": "*",
            "pageSize": 500,
            "industry": "*",
            "rating": "*",
            "ratingChange": "*",
            "beginTime": begin.isoformat(),
            "endTime": end.isoformat(),
            "pageNo": page_no,
            "fields": "",
            "qType": 0,
            "orgCode": "",
            "code": "*",
            "rcode": "",
        }
        data = None
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = requests.get(url, params=params, headers=HTTP_HEADERS, timeout=20)
                resp.raise_for_status()
                data = resp.json()
                break
            except Exception as exc:
                last_exc = exc
                time.sleep(0.8 * (attempt + 1))
        if data is None:
            raise RuntimeError(f"东方财富研报接口失败：{last_exc}")
        rows = data.get("data") or []
        try:
            total_pages = max(1, int(data.get("TotalPage") or 1))
        except Exception:
            total_pages = 1
        for x in rows:
            info_code = _clean(x.get("infoCode"))
            if info_code and info_code in seen_ids:
                continue
            if info_code:
                seen_ids.add(info_code)
            code = _clean(x.get("stockCode"))
            if len(code) != 6 or not code.isdigit():
                continue
            pub = _clean(x.get("publishDate"))
            item = {
                "item_id": info_code,
                "date": pub[:10],
                "title": _clean(x.get("title")),
                "url": f"https://data.eastmoney.com/report/zw_stock.jshtml?infocode={info_code}" if info_code else "",
                "abstract": "",
                "org": _clean(x.get("orgSName") or x.get("orgName")),
                "researcher": _clean(x.get("researcher")),
                "rating": _clean(x.get("emRatingName")),
                "rating_change": str(x.get("ratingChange") or ""),
                "eps": _clean(x.get("predictThisYearEps")),
                "price": _clean(x.get("indvAimPriceT") or x.get("indvAimPriceL")),
                "source": "东方财富研报库",
            }
            if not item["title"]:
                continue
            grouped.setdefault(code, []).append((pub, item))
        if not rows:
            break
        page_no += 1

    out: Dict[str, List[Dict[str, Any]]] = {}
    for code, pairs in grouped.items():
        pairs.sort(key=lambda p: p[0], reverse=True)
        dedup: List[Dict[str, Any]] = []
        seen_titles = set()
        for _, item in pairs:
            key = (item.get("title"), item.get("org"), item.get("date"))
            if key in seen_titles:
                continue
            seen_titles.add(key)
            dedup.append(item)
            if len(dedup) >= max(1, int(per_stock)):
                break
        if dedup:
            out[code] = dedup
    return out


def fetch_eastmoney_dividends(days: int = 730, per_stock: int = 8) -> Dict[str, List[Dict[str, Any]]]:
    """东方财富全市场分红/送转批量列表（按股票分组，保留最近 N 条）。"""
    begin = (date.today() - timedelta(days=max(30, int(days)))).isoformat()
    url = "https://datacenter-web.eastmoney.com/api/data/v1/get"
    grouped: Dict[str, List[tuple]] = {}
    seen_keys: set[str] = set()
    page_no = 1
    total_pages = 1
    while page_no <= total_pages and page_no <= 60:
        params = {
            "reportName": "RPT_SHAREBONUS_DET",
            "columns": "ALL",
            "pageNumber": page_no,
            "pageSize": 500,
            "sortTypes": "-1",
            "sortColumns": "NOTICE_DATE",
            "source": "WEB",
            "client": "WEB",
            "filter": f"(NOTICE_DATE>='{begin}')",
        }
        data = None
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = requests.get(url, params=params, headers=HTTP_HEADERS, timeout=20)
                resp.raise_for_status()
                data = resp.json()
                break
            except Exception as exc:
                last_exc = exc
                time.sleep(0.8 * (attempt + 1))
        if data is None:
            raise RuntimeError(f"东方财富分红接口失败：{last_exc}")
        result = data.get("result") or {}
        rows = result.get("data") or []
        try:
            total_pages = max(1, int(result.get("pages") or 1))
        except Exception:
            total_pages = 1
        for x in rows:
            code = _clean(x.get("SECURITY_CODE"))
            if len(code) != 6 or not code.isdigit():
                continue
            date_text = _clean(x.get("EX_DIVIDEND_DATE") or x.get("NOTICE_DATE") or x.get("PLAN_NOTICE_DATE"))[:10]
            summary = _clean(x.get("IMPL_PLAN_PROFILE"))
            if not summary:
                parts = []
                if x.get("PRETAX_BONUS_RMB") is not None:
                    parts.append(f"10派{float(x.get('PRETAX_BONUS_RMB') or 0):g}元")
                if x.get("BONUS_RATIO") is not None:
                    parts.append(f"10送{float(x.get('BONUS_RATIO') or 0):g}股")
                if x.get("IT_RATIO") is not None:
                    parts.append(f"10转{float(x.get('IT_RATIO') or 0):g}股")
                summary = "，".join(parts) or "分红方案"
            key = f"{code}|{date_text}|{summary}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            report_date = _clean(x.get("REPORT_DATE"))[:10]
            progress = _clean(x.get("ASSIGN_PROGRESS"))
            item = {
                "date": date_text,
                "report_date": report_date,
                "summary": summary,
                "progress": progress,
                "dividend_per10": _float(x.get("PRETAX_BONUS_RMB")),
                "bonus_per10": _float(x.get("BONUS_RATIO")),
                "transfer_per10": _float(x.get("IT_RATIO")),
                "rights_per10": 0.0,
                "rights_price": 0.0,
                "source": "东方财富分红送配",
            }
            grouped.setdefault(code, []).append((date_text, item))
        if not rows:
            break
        page_no += 1

    out: Dict[str, List[Dict[str, Any]]] = {}
    for code, pairs in grouped.items():
        pairs.sort(key=lambda p: p[0], reverse=True)
        out[code] = [p[1] for p in pairs[: max(1, int(per_stock))]]
    return out


def _float(value: Any) -> float:
    try:
        if value is None or value == "":
            return 0.0
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def fetch_eastmoney_company_basic(workers: int = 6) -> Dict[str, Dict[str, Any]]:
    """东方财富 F10 公司基本资料（全市场批量分页）。

    一次返回全部 A 股公司的工商与上市资料：公司全称、主营、经营范围、公司简介、
    所属行业、实控人、地区、上市/成立日期、员工数、注册资本、董监高与联系方式等。
    与同花顺个股亮点互为补充，保证全市场公司概况覆盖率不依赖单股接口的收录范围。
    """
    url = "https://datacenter.eastmoney.com/securities/api/data/v1/get"
    headers = dict(HTTP_HEADERS)
    headers["Referer"] = "https://emweb.securities.eastmoney.com/"

    def _page(page_no: int):
        params = {
            "reportName": "RPT_F10_BASIC_ORGINFO",
            "columns": "ALL",
            "pageNumber": page_no,
            "pageSize": 500,
            "source": "HSF10",
            "client": "PC",
        }
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = requests.get(url, params=params, headers=headers, timeout=20)
                resp.raise_for_status()
                js = resp.json()
                res = js.get("result") or {}
                return res.get("data") or [], int(res.get("pages") or 1)
            except Exception as exc:
                last_exc = exc
                time.sleep(0.7 * (attempt + 1))
        raise RuntimeError(f"东方财富 F10 基本资料接口失败（第 {page_no} 页）：{last_exc}")

    first_rows, total_pages = _page(1)
    page_rows: List[List[Dict[str, Any]]] = [first_rows]
    if total_pages > 1:
        with ThreadPoolExecutor(max_workers=max(1, min(8, int(workers)))) as pool:
            results = list(pool.map(_page, range(2, total_pages + 1)))
        page_rows.extend(rows for rows, _ in results)

    def _txt(x: Dict[str, Any], key: str) -> str:
        return _clean(x.get(key))

    def _date(x: Dict[str, Any], key: str) -> str:
        return _clean(x.get(key))[:10]

    out: Dict[str, Dict[str, Any]] = {}
    for rows in page_rows:
        for x in rows:
            code = _txt(x, "SECURITY_CODE")
            if len(code) != 6 or not code.isdigit():
                continue
            secu = _txt(x, "SECUCODE").upper()
            if secu and not secu.endswith((".SH", ".SZ", ".BJ")):
                continue
            out.setdefault(
                code,
                {
                    "name_full": _txt(x, "ORG_NAME"),
                    "name_en": _txt(x, "ORG_NAME_EN"),
                    "former_name": _txt(x, "FORMERNAME"),
                    "security_type": _txt(x, "SECURITY_TYPE"),
                    "market_name": _txt(x, "TRADE_MARKETT") or _txt(x, "TRADE_MARKET"),
                    "industry_em": _txt(x, "EM2016"),
                    "industry_csrc": _txt(x, "INDUSTRYCSRC1"),
                    "industry_level": _txt(x, "BOARD_NAME_LEVEL"),
                    "main_business": _txt(x, "MAIN_BUSINESS"),
                    "business_scope": _txt(x, "BUSINESS_SCOPE"),
                    "company_profile": _txt(x, "ORG_PROFILE"),
                    "province": _txt(x, "PROVINCE"),
                    "address": _txt(x, "ADDRESS"),
                    "reg_address": _txt(x, "REG_ADDRESS"),
                    "reg_capital": _txt(x, "REG_CAPITAL"),
                    "emp_num": _txt(x, "EMP_NUM"),
                    "found_date": _date(x, "FOUND_DATE"),
                    "listing_date": _date(x, "LISTING_DATE"),
                    "legal_person": _txt(x, "LEGAL_PERSON"),
                    "chairman": _txt(x, "CHAIRMAN"),
                    "president": _txt(x, "PRESIDENT"),
                    "secretary": _txt(x, "SECRETARY"),
                    "actual_holder": _txt(x, "ACTUAL_HOLDER") or _txt(x, "ACTUAL_CONTROLLER") or _txt(x, "CONTROLLER"),
                    "org_tel": _txt(x, "ORG_TEL"),
                    "org_email": _txt(x, "ORG_EMAIL"),
                    "org_web": _txt(x, "ORG_WEB"),
                    "reg_num": _txt(x, "REG_NUM"),
                    "currency": _txt(x, "CURRENCY"),
                    "source": "东方财富 F10 公司基本资料",
                },
            )
    return out


def fetch_profile(code: str) -> Dict[str, Any]:
    """同花顺个股亮点/主营/概念/实控人/地区摘要。

    同花顺免费数据源对部分个股未收录“短线亮点”，会直接返回 query_failed。
    这类确定性的“无收录”只请求一次并返回空画像（标记 unavailable），由 F10 模块补齐；
    其他异常（登录/网络等）仍抛出，让管线记为失败并在下轮重试。
    """
    thsdk = _thsdk()
    tc = ths_free.to_ths_code(code)
    empty = {
        "company_highlights": "",
        "main_business": "",
        "most_profitable_business": "",
        "concepts": [],
        "controller": "",
        "region": "",
        "hot_rank": "",
        "source_url": "",
        "source": "同花顺短线亮点",
        "unavailable": True,
    }
    try:
        if not ths_free.ensure_auth():
            raise RuntimeError("同花顺免费会话登录失败")
        obj = thsdk.short_term_highlights(tc)
    except Exception as exc:
        if "query_failed" in str(exc).lower():
            return empty
        raise
    if obj is None:
        return empty
    d = _to_dict(obj)
    concepts: List[str] = []
    for item in d.get("concepts") or []:
        if isinstance(item, dict):
            name = _clean(item.get("name"))
            if name and name not in concepts:
                concepts.append(name)
    return {
        "company_highlights": _clean(d.get("company_highlights")),
        "main_business": _clean(d.get("main_business")),
        "most_profitable_business": _clean(d.get("most_profitable_business")),
        "concepts": concepts,
        "controller": _clean(d.get("controller")),
        "region": _clean(d.get("region")),
        "hot_rank": _clean(d.get("hot_rank")),
        "source_url": _clean(d.get("source_url")),
        "source": "同花顺短线亮点",
        "unavailable": False,
    }


def fetch_research_reports(code: str, limit: int = 3) -> List[Dict[str, Any]]:
    """个股最新券商研报；接口成功但无研报时返回空列表。"""
    thsdk = _thsdk()
    tc = ths_free.to_ths_code(code)
    result = request(lambda: thsdk.list_security_research_reports(security=tc, traversal={"mode": "page"}))
    items = getattr(result, "items", None) if result is not None else None
    if items is None:
        if result is None:
            raise RuntimeError("研报接口返回空对象")
        items = []
    out: List[Dict[str, Any]] = []
    for item in items[: max(1, int(limit))]:
        d = _to_dict(item)
        out.append(
            {
                "item_id": _clean(d.get("item_id")),
                "date": _clean(d.get("time")),
                "title": _clean(d.get("title")),
                "url": _clean(d.get("url")),
                "abstract": _clean(d.get("abstract")),
                "org": _clean(d.get("org")),
                "researcher": _clean(d.get("researcher")),
                "rating": _clean(d.get("rating")),
                "rating_change": _clean(d.get("rating_change")),
                "eps": _clean(d.get("eps")),
                "price": _clean(d.get("price")),
            }
        )
    return out


def fetch_corporate_actions(code: str, limit: int = 8) -> List[Dict[str, Any]]:
    """最近的分红、送转、配股等公司行动（按日期倒序）。"""
    thsdk = _thsdk()
    tc = ths_free.to_ths_code(code)
    result = request(
        lambda: thsdk.list_security_corporate_actions(
            security=tc,
            start=-20,
            end=0,
            adjust=thsdk.Adjust.NONE,
            period=thsdk.Period.DAY,
        )
    )
    rows = result or []
    out: List[Dict[str, Any]] = []
    for item in rows:
        d = _to_dict(item)
        out.append(
            {
                "date": _clean(d.get("Date") or d.get("Time")),
                "summary": _clean(d.get("Summary") or d.get("SourceText")),
                "dividend_per10": float(d.get("DividendPer10") or 0),
                "bonus_per10": float(d.get("BonusSharePer10") or 0),
                "transfer_per10": float(d.get("TransferSharePer10") or 0),
                "rights_per10": float(d.get("RightsIssuePer10") or 0),
                "rights_price": float(d.get("RightsIssuePrice") or 0),
            }
        )
    out.sort(key=lambda x: x["date"], reverse=True)
    return out[: max(1, int(limit))]


def fetch_concept_tags(code: str) -> Dict[str, Any]:
    """个股概念词云标签（可选模块）。"""
    thsdk = _thsdk()
    tc = ths_free.to_ths_code(code)
    obj = request(lambda: thsdk.concept_tags(tc))
    if obj is None:
        raise RuntimeError("concept_tags 返回空")
    d = _to_dict(obj)
    tags: List[Dict[str, Any]] = []
    for item in d.get("tags") or []:
        if not isinstance(item, dict):
            continue
        concept = item.get("concept") or {}
        name = _clean(concept.get("name") if isinstance(concept, dict) else "")
        if name:
            tags.append(
                {
                    "name": name,
                    "kind": _clean(item.get("kind")),
                    "score": float(item.get("score") or 0),
                }
            )
    return {"tags": tags, "source_url": _clean(d.get("source_url"))}