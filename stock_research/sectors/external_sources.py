"""公开数据源补位层：把「原本只能人工录入」的指标尽量自动化。

三条通道，都是公开可抓、无需 key：
    1. 新浪 gb_ 美股指：费半 SOX（半导体板块的全球需求锚）、纳指、道指
       —— 原先用 hf_SOX 拿不到（返回空），gb_$sox 可用。
    2. CCTD 中国煤炭市场网首页：环渤海动力煤「综合交易价 5500」现货
       —— 郑商所动力煤期货已停摆（nf_ZC0 无成交），现货是唯一可用的价格锚。
    3. 东方财富宏观数据中心：制造业/非制造业 PMI、CPI、PPI、社零、GDP
       —— 月度数据，不需要高频刷新。

设计原则与 indicators.py 一致：任何一条失败就返回空，页面回落「待录入」，
绝不填猜测值、绝不用旧值冒充实时值。
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import requests

CACHE_TTL_SECONDS = 6 * 3600  # 宏观月度 + 现货日度，6 小时足够
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
}

CCTD_URL = "https://www.cctd.com.cn/"
EASTMONEY_URL = (
    "https://datacenter-web.eastmoney.com/api/data/v1/get"
    "?reportName={report}&columns=ALL&pageNumber=1&pageSize=1"
    "&sortColumns=REPORT_DATE&sortTypes=-1&source=WEB&client=WEB"
)

# key -> (reportName, 取值字段, 单位, 展示名)
EASTMONEY_MACRO = {
    "pmi_mfg": ("RPT_ECONOMY_PMI", "MAKE_INDEX", "指数", "制造业 PMI"),
    "pmi_nmfg": ("RPT_ECONOMY_PMI", "NMAKE_INDEX", "指数", "非制造业 PMI"),
    "cpi_yoy": ("RPT_ECONOMY_CPI", "NATIONAL_SAME", "%", "CPI 同比"),
    "ppi_yoy": ("RPT_ECONOMY_PPI", "BASE_SAME", "%", "PPI 同比"),
    "retail_yoy": ("RPT_ECONOMY_TOTAL_RETAIL", "RETAIL_TOTAL_SAME", "%", "社零总额同比"),
    "gdp_yoy": ("RPT_ECONOMY_GDP", "SUM_SAME", "%", "GDP 同比"),
}


def _cache_file(cfg: Any) -> Path:
    base = Path(getattr(cfg, "root_dir", None) or Path("."))
    out = base / ".cache"
    out.mkdir(parents=True, exist_ok=True)
    return out / "external_sources.json"


def _read_cache(path: Path, ttl: int) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if ttl > 0 and (time.time() - float(data.get("cached_at") or 0)) > ttl:
        return None
    items = data.get("items")
    return items if isinstance(items, dict) and items else None


def _strip_comments(html: str) -> str:
    return re.sub(r"<!--.*?-->", "", html, flags=re.S)


def fetch_thermal_coal_spot(cfg: Any, timeout: float = 12.0) -> Optional[Dict[str, Any]]:
    """抓 CCTD 首页的环渤海动力煤综合交易价（5500 元/吨口径）。

    页面结构（gb18030 编码）：价格块在前、标签在后，所以要从标签往前找价格。
    """
    try:
        resp = requests.get(CCTD_URL, headers=UA, timeout=timeout)
        resp.encoding = "gb18030"
        html = _strip_comments(resp.text or "")
        idx = html.find("综合交易5500")
        if idx < 0:
            return None
        window = html[max(0, idx - 900):idx]
        price_match = re.search(r"<b>\s*<em[^>]*>\s*([\d.]+)\s*</em>", window)
        if not price_match:
            return None
        value = float(price_match.group(1))
        if not 200 <= value <= 3000:  # 单位元/吨，越界视为解析到了别的数字
            return None
        date_match = re.search(r"日期：\s*(\d{2})-(\d{2})", window)
        as_of = ""
        if date_match:
            month, day = int(date_match.group(1)), int(date_match.group(2))
            today = datetime.now()
            year = today.year if month <= today.month else today.year - 1
            as_of = f"{year:04d}-{month:02d}-{day:02d}"
        # 页面在价格后紧跟「变化：<em>绝对值</em>  <em>百分比%</em>」
        pct_match = re.search(r"变化：\s*<em[^>]*>[^<]*</em>\s*(?:&nbsp;|\s)*<em[^>]*>\s*(-?[\d.]+)\s*%", window)
        change_pct = float(pct_match.group(1)) if pct_match else None
        return {
            "key": "thermal_coal",
            "label": "环渤海动力煤综合交易价 5500",
            "value": value,
            "unit": "元/吨",
            "change_pct": change_pct,
            "as_of": as_of,
            "source": "CCTD 中国煤炭市场网",
            "auto": True,
        }
    except Exception:
        return None


def fetch_macro(cfg: Any, timeout: float = 12.0) -> Dict[str, Dict[str, Any]]:
    """抓东方财富宏观数据中心的最新一期数据。"""
    out: Dict[str, Dict[str, Any]] = {}
    for key, (report, field, unit, label) in EASTMONEY_MACRO.items():
        try:
            resp = requests.get(
                EASTMONEY_URL.format(report=report),
                headers={**UA, "Referer": "https://data.eastmoney.com/"},
                timeout=timeout,
            )
            payload = resp.json()
            rows = ((payload or {}).get("result") or {}).get("data") or []
            if not rows:
                continue
            row = rows[0]
            raw = row.get(field)
            if raw in (None, "", "-"):
                continue
            value = float(raw)
            stamp = str(row.get("TIME") or row.get("REPORT_DATE") or "")
            if "月" not in stamp and "季" not in stamp:
                stamp = stamp[:10]
            out[key] = {
                "key": key,
                "label": label,
                "value": value,
                "unit": unit,
                "as_of": stamp,
                "source": "东方财富宏观数据中心",
                "auto": True,
            }
        except Exception:
            continue
    return out


def fetch_all(cfg: Any, ttl: int = CACHE_TTL_SECONDS) -> Dict[str, Dict[str, Any]]:
    """返回全部自动可得指标，键可直接被 manual_inputs.yaml 的 auto 字段引用。"""
    path = _cache_file(cfg)
    cached = _read_cache(path, ttl)
    if cached:
        return cached

    items: Dict[str, Dict[str, Any]] = {}
    spot = fetch_thermal_coal_spot(cfg)
    if spot:
        items["thermal_coal"] = spot
    items.update(fetch_macro(cfg))

    if items:
        try:
            path.write_text(
                json.dumps({"cached_at": time.time(), "items": items}, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass
    return items


def macro_strip(items: Dict[str, Dict[str, Any]]) -> list:
    """给页面顶部用的宏观条，按固定顺序输出，缺的跳过。"""
    order = ["pmi_mfg", "pmi_nmfg", "cpi_yoy", "ppi_yoy", "retail_yoy", "gdp_yoy"]
    out = []
    for key in order:
        item = (items or {}).get(key)
        if item:
            out.append(item)
    return out