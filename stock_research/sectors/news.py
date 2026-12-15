"""板块资讯层：行业研报 + 财经新闻，按板块关键词过滤。

数据源（均已实测可用，无需密钥）：
1. 东方财富行业研报列表 —— 自带机构、日期、行业属性，是板块研究最干净的信号源。
2. 新浪财经滚动新闻   —— 覆盖国际财经与美股科技，用来补海外与宏观变量。

设计原则：
- 只做「抓取 + 关键词过滤 + 去重」，不做情绪打分，避免用关键词情绪冒充语义理解。
- 全部结果带发布时间与来源，打不开的链接不编造。
- 抓取失败降级为空列表，页面隐藏该区块，不影响整站构建。
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import requests

EM_REPORT_API = "https://reportapi.eastmoney.com/report/list"
EM_REPORT_URL = "https://data.eastmoney.com/report/zw_industry.jshtml?infocode={code}"
SINA_ROLL_API = "https://feed.mix.sina.com.cn/api/roll/get"
SINA_LIDS = (2516, 2515)  # 美股/国际财经、财经综合

_HEADERS_EM = {"User-Agent": "Mozilla/5.0", "Referer": "https://data.eastmoney.com/"}
_HEADERS_SINA = {"User-Agent": "Mozilla/5.0", "Referer": "https://finance.sina.com.cn"}


def _cache_dir(cfg: Any) -> Path:
    base = getattr(cfg, "root_dir", None) or Path(".")
    out = Path(base) / ".cache" / "news"
    out.mkdir(parents=True, exist_ok=True)
    return out


def _load_cache(path: Path, ttl: int) -> Optional[Any]:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if ttl > 0 and (time.time() - float(data.get("cached_at") or 0)) > ttl:
        return None
    return data.get("items")


def _save_cache(path: Path, items: Any) -> None:
    try:
        path.write_text(json.dumps({"cached_at": time.time(), "items": items}, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def fetch_industry_reports(cfg: Any, ttl: int = 3600, days: int = 30, page_size: int = 80) -> List[Dict[str, Any]]:
    """拉取近 N 天的行业研报列表（东方财富），返回统一结构。"""
    cache_path = _cache_dir(cfg) / "em_industry_reports.json"
    cached = _load_cache(cache_path, ttl)
    if cached is not None:
        return cached

    end = datetime.now()
    begin = end - timedelta(days=days)
    try:
        resp = requests.get(
            EM_REPORT_API,
            headers=_HEADERS_EM,
            params={
                "industryCode": "*",
                "pageSize": str(page_size),
                "industry": "*",
                "rating": "",
                "ratingChange": "",
                "beginTime": begin.strftime("%Y-%m-%d"),
                "endTime": end.strftime("%Y-%m-%d"),
                "pageNo": "1",
                "qType": "1",
                "orgCode": "",
                "code": "*",
            },
            timeout=float(getattr(cfg, "timeout", 8) or 8),
        )
        rows = (resp.json() or {}).get("data") or []
    except Exception:
        return []

    items: List[Dict[str, Any]] = []
    for row in rows:
        title = str(row.get("title") or "").strip()
        code = str(row.get("infoCode") or "").strip()
        if not title or not code:
            continue
        items.append(
            {
                "kind": "report",
                "title": title,
                "source": str(row.get("orgSName") or row.get("orgName") or "").strip(),
                "date": str(row.get("publishDate") or "")[:10],
                "url": EM_REPORT_URL.format(code=code),
                "industry": str(row.get("industryName") or "").strip(),
            }
        )
    _save_cache(cache_path, items)
    return items


def fetch_market_news(cfg: Any, ttl: int = 1800, num: int = 50) -> List[Dict[str, Any]]:
    """拉取新浪财经滚动新闻（含国际财经与美股）。"""
    cache_path = _cache_dir(cfg) / "sina_market_news.json"
    cached = _load_cache(cache_path, ttl)
    if cached is not None:
        return cached

    items: List[Dict[str, Any]] = []
    seen = set()
    for lid in SINA_LIDS:
        try:
            resp = requests.get(
                SINA_ROLL_API,
                headers=_HEADERS_SINA,
                params={"pageid": "153", "lid": str(lid), "num": str(num), "page": "1"},
                timeout=float(getattr(cfg, "timeout", 8) or 8),
            )
            rows = ((resp.json() or {}).get("result") or {}).get("data") or []
        except Exception:
            continue
        for row in rows:
            title = str(row.get("title") or "").strip()
            url = str(row.get("url") or "").strip()
            if not title or not url or url in seen:
                continue
            seen.add(url)
            stamp = str(row.get("ctime") or row.get("intime") or "").strip()
            date = ""
            if stamp.isdigit():
                try:
                    date = datetime.fromtimestamp(int(stamp)).strftime("%Y-%m-%d %H:%M")
                except Exception:
                    date = ""
            items.append(
                {
                    "kind": "news",
                    "title": title,
                    "source": str(row.get("media_name") or "新浪财经").strip(),
                    "date": date,
                    "url": url,
                    "industry": "",
                }
            )
    if items:
        _save_cache(cache_path, items)
    return items


def _normalize(text: str) -> str:
    return re.sub(r"\s+", "", str(text or "")).lower()


def match_items(items: Iterable[Dict[str, Any]], keywords: Iterable[str], limit: int = 6) -> List[Dict[str, Any]]:
    """按关键词匹配标题，保留原始顺序并去重。"""
    kws = [_normalize(k) for k in keywords if str(k or "").strip()]
    if not kws:
        return []
    out: List[Dict[str, Any]] = []
    seen = set()
    for item in items:
        title = _normalize(item.get("title"))
        if not title or title in seen:
            continue
        if any(k in title for k in kws):
            seen.add(title)
            out.append(item)
            if len(out) >= limit:
                break
    return out


def fetch_sector_feed(
    cfg: Any,
    keywords: List[str],
    report_limit: int = 4,
    news_limit: int = 4,
) -> Dict[str, List[Dict[str, Any]]]:
    """按板块关键词汇总「行业研报 + 财经新闻」。"""
    reports = match_items(fetch_industry_reports(cfg), keywords, report_limit)
    reports_pool = fetch_industry_reports(cfg)
    picked_ids = {r.get("url") for r in reports}
    news_pool = [n for n in fetch_market_news(cfg) if n.get("url") not in picked_ids]
    news = match_items(news_pool, keywords, news_limit)
    return {"reports": reports, "news": news}