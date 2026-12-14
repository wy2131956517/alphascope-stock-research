"""智能跨市场标的代码解析器（支持中文简称 / 拼音 / A股 / 港股 / 美股代码）。"""

from __future__ import annotations

import re
import time
from typing import List, Optional, Tuple

import requests

from ..models import ResolvedTicker


def _decode_unicode_escape(text: str) -> str:
    try:
        return text.encode("utf-8").decode("unicode_escape")
    except Exception:
        return text


class TickerResolver:
    """将用户输入统一解析为标准跨市场标识 ResolvedTicker。"""

    def __init__(self, timeout: int = 8) -> None:
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Connection": "close",
            }
        )

    def search_candidates(self, query: str, limit: int = 8) -> List[ResolvedTicker]:
        """调用腾讯 Smartbox 检索跨市场匹配标的（A/HK/US）。"""
        raw = query.strip()
        if not raw:
            return []
        try:
            resp = self.session.get(
                "https://smartbox.gtimg.cn/s3/",
                params={"v": "2", "q": raw, "t": "all"},
                timeout=self.timeout,
            )
            text = resp.text.strip()
            match = re.search(r'v_hint="(.*)"', text)
            if not match or not match.group(1):
                return []
            items = match.group(1).split("^")
        except Exception:
            return []

        scored: List[Tuple[int, ResolvedTicker]] = []
        for item in items:
            parts = item.split("~")
            if len(parts) < 5:
                continue
            mkt_prefix, code_raw, name_raw, _pinyin, sec_type = (
                parts[0].lower(),
                parts[1],
                _decode_unicode_escape(parts[2]),
                parts[3],
                parts[4].upper(),
            )
            # 过滤纯指数/债券/权证（若用户明确搜股票优先正股）
            if sec_type in {"ZS", "ZQ", "JJ", "QZ", "QH"}:
                priority = 10
            elif sec_type in {"GP-A", "GP"}:
                priority = 100
            elif sec_type.startswith("GP"):
                priority = 80
            else:
                priority = 30

            # 跳过港股人民币双柜台 (8xxxx) 低于主柜台
            if mkt_prefix == "hk" and code_raw.startswith("8") and len(code_raw) == 5:
                priority -= 25

            ticker = self._build_from_smartbox(raw, mkt_prefix, code_raw, name_raw)
            if ticker is None:
                continue

            # 精确代码/名称匹配加分
            q_upper = raw.upper()
            if ticker.symbol.upper() == q_upper or ticker.name == raw:
                priority += 50
            elif raw in ticker.name:
                priority += 15
            if ticker.market == "A":
                priority += 5

            scored.append((priority, ticker))

        scored.sort(key=lambda x: x[0], reverse=True)
        # 去重
        seen = set()
        results: List[ResolvedTicker] = []
        for _, tk in scored:
            key = (tk.market, tk.symbol)
            if key not in seen:
                seen.add(key)
                results.append(tk)
            if len(results) >= limit:
                break
        return results

    def resolve(self, query: str) -> ResolvedTicker:
        """解析单个股票输入，自动适配代码格式或中文名称。"""
        q = query.strip()
        if not q:
            raise ValueError("股票代码或名称不能为空")

        direct = self._try_parse_direct_code(q)
        if direct is not None:
            # 尝试补全中文名与精确美股交易所前缀
            candidates = self.search_candidates(direct.symbol, limit=5)
            for c in candidates:
                if c.market == direct.market and c.symbol.upper() == direct.symbol.upper():
                    direct.name = c.name or direct.name
                    if direct.market == "US" and c.eastmoney_secid:
                        direct.eastmoney_secid = c.eastmoney_secid
                    break
            return direct

        candidates = self.search_candidates(q, limit=6)
        if candidates:
            return candidates[0]

        raise ValueError(f"无法识别股票标的「{query}」，请输入正确代码（如 600519 / 00700 / AAPL）或中文名称。")

    def resolve_with_siblings(self, query: str) -> List[ResolvedTicker]:
        """解析标的并自动发现同一公司的跨市场关联上市标的（A+H / 港+美 / A+H+美）。"""
        primary = self.resolve(query)
        found: List[ResolvedTicker] = [primary]
        seen_markets = {primary.market}
        seen_keys = {(primary.market, primary.symbol.upper())}

        # 阶段 1：优先查询东方财富官方关联字段 f256/f257/f258（精准识别 A↔H 同主体上市）
        em_sibling = self._fetch_eastmoney_linked_sibling(primary)
        if em_sibling is not None:
            key = (em_sibling.market, em_sibling.symbol.upper())
            if key not in seen_keys and em_sibling.market not in seen_markets:
                found.append(em_sibling)
                seen_markets.add(em_sibling.market)
                seen_keys.add(key)

        # 阶段 2：用标准化核心名称搜索跨市场主板关联标的（识别 港股↔美股ADR 如 09988↔BABA / 02015↔LI）
        core_names = set()
        for tk in list(found):
            cn = self._normalize_company_core(tk.name)
            if len(cn) >= 2:
                core_names.add(cn)

        for core in sorted(core_names):
            for sib in self._search_mainboard_siblings_by_name(core):
                if sib.market in seen_markets:
                    continue
                if self._normalize_company_core(sib.name) != core:
                    continue
                key = (sib.market, sib.symbol.upper())
                if key not in seen_keys:
                    found.append(sib)
                    seen_markets.add(sib.market)
                    seen_keys.add(key)

        # 保持稳定展示顺序：A -> HK -> US
        order = {"A": 0, "HK": 1, "US": 2}
        found.sort(key=lambda t: (0 if t.symbol == primary.symbol and t.market == primary.market else 1, order.get(t.market, 9)))
        return found

    def _fetch_eastmoney_linked_sibling(self, ticker: ResolvedTicker) -> Optional[ResolvedTicker]:
        """读取东方财富官方 A↔H 关联（A股优先 datacenter RPT_F10_ORG_BASICINFO，辅以 push2 f256/f257/f258）。"""
        # 1. A股优先查询 datacenter 官方基本资料表（不限流、不丢连接，稳定含 STR_CODEH/STR_NAMEH）
        if ticker.market == "A":
            try:
                resp = self.session.get(
                    "https://datacenter.eastmoney.com/securities/api/data/v1/get",
                    params={
                        "reportName": "RPT_F10_ORG_BASICINFO",
                        "columns": "SECURITY_CODE,SECURITY_NAME_ABBR,STR_CODEH,STR_NAMEH",
                        "filter": f'(SECURITY_CODE="{ticker.symbol}")',
                        "pageSize": "1",
                    },
                    timeout=self.timeout,
                )
                if resp.status_code == 200:
                    rows = (((resp.json() or {}).get("result") or {}).get("data")) or []
                    if rows:
                        row = rows[0]
                        if row.get("SECURITY_NAME_ABBR") and (not ticker.name or ticker.name == ticker.symbol):
                            ticker.name = str(row["SECURITY_NAME_ABBR"]).strip()
                        raw_h = str(row.get("STR_CODEH") or "").strip()
                        name_h = str(row.get("STR_NAMEH") or "").strip()
                        if raw_h:
                            h_code = re.sub(r"\D", "", raw_h.split(".")[0]).zfill(5)
                            if len(h_code) == 5:
                                return self._make_hk_ticker(ticker.query, h_code, name_h or ticker.name)
                        return None
            except Exception:
                pass

        # 2. 港股/兜底：东方财富 push2 官方关联字段 (f256=关联代码, f257=市场ID, f258=名称)
        data = None
        for attempt in range(3):
            try:
                resp = self.session.get(
                    "https://push2.eastmoney.com/api/qt/stock/get",
                    params={
                        "secid": ticker.eastmoney_secid,
                        "fields": "f57,f58,f256,f257,f258",
                    },
                    headers={"Connection": "close"},
                    timeout=self.timeout,
                )
                if resp.status_code == 200:
                    d = (resp.json() or {}).get("data")
                    if isinstance(d, dict):
                        data = d
                        break
            except Exception:
                pass
            if attempt < 2:
                time.sleep(0.35)
        if not data:
            return None
        try:
            # 顺便补全主标的中文名
            if data.get("f58") and (not ticker.name or ticker.name == ticker.symbol):
                ticker.name = str(data["f58"]).strip()

            rel_code = str(data.get("f256") or "").strip()
            rel_mkt = data.get("f257")
            rel_name = str(data.get("f258") or "").strip()
            if not rel_code or not rel_mkt:
                return None

            rel_mkt_int = int(rel_mkt)
            if rel_mkt_int == 116:  # 港股主板
                return self._make_hk_ticker(ticker.query, rel_code, rel_name or ticker.name)
            if rel_mkt_int in (0, 1):  # A股深/沪
                exch = "SH" if rel_mkt_int == 1 else self._infer_a_exchange(rel_code)
                return self._make_a_ticker(ticker.query, rel_code.zfill(6), exch, rel_name or ticker.name)
            if rel_mkt_int in (105, 106, 107):  # 美股
                return self._make_us_ticker(ticker.query, rel_code, rel_name or ticker.name, em_market=str(rel_mkt_int))
        except Exception:
            return None
        return None

    def _search_mainboard_siblings_by_name(self, core_name: str) -> List[ResolvedTicker]:
        """在腾讯 Smartbox 中仅检索严格主板正股（排除窝轮/牛熊/ETF/OTC粉单/人民币双柜台）。"""
        try:
            resp = self.session.get(
                "https://smartbox.gtimg.cn/s3/",
                params={"v": "2", "q": core_name, "t": "all"},
                timeout=self.timeout,
            )
            match = re.search(r'v_hint="(.*)"', resp.text.strip())
            if not match or not match.group(1):
                return []
            items = match.group(1).split("^")
        except Exception:
            return []

        results: List[ResolvedTicker] = []
        for item in items:
            parts = item.split("~")
            if len(parts) < 5:
                continue
            mkt, code_raw, name_raw, _py, sec_type = (
                parts[0].lower(),
                parts[1],
                _decode_unicode_escape(parts[2]),
                parts[3],
                parts[4].upper(),
            )
            if sec_type not in {"GP-A", "GP"}:
                continue
            # 过滤衍生品/ETF/OTC粉单/港股双柜台与窝轮
            low_name = name_raw.lower()
            if any(bad in low_name for bad in ("etf", "期权", "收益", "杠杆", "反向", "购", "沽", "牛", "熊", "adr")):
                continue
            if mkt == "us":
                # 仅保留纽交所(.n) / 纳斯达克(.oq) / 美交所(.am)，排除 .ps OTC粉单
                if not code_raw.lower().endswith((".n", ".oq", ".am")):
                    continue
            if mkt == "hk":
                digits = re.sub(r"\D", "", code_raw)
                if not digits or len(digits) != 5 or digits.startswith("8") or int(digits) >= 10000:
                    continue
            tk = self._build_from_smartbox(core_name, mkt, code_raw, name_raw)
            if tk is not None:
                results.append(tk)
        return results

    @staticmethod
    def _normalize_company_core(name: str) -> str:
        """归一化公司简称用于跨市场同名匹配（去除 -W/-SW/-S/股份/集团/控股 等后缀）。"""
        s = (name or "").strip()
        s = re.sub(r"[\-\s]*(SW|W|S|B|P|R)$", "", s, flags=re.IGNORECASE)
        for suf in ("股份有限公司", "有限公司", "集团股份", "集团", "股份", "控股", "中国"):
            if s.endswith(suf) and len(s) - len(suf) >= 2:
                s = s[: -len(suf)]
        return s.strip().lower()

    def _try_parse_direct_code(self, q: str) -> Optional[ResolvedTicker]:
        s = q.upper().strip()

        # 1) A股显式前缀/后缀：SH600519 / 600519.SH / 600519.SS / SZ000858 / 300750.SZ / BJ835185
        m_a = re.fullmatch(r"(?:(SH|SZ|BJ)[\.\-_]?)?(\d{6})(?:\.(SH|SS|SZ|BJ))?", s)
        if m_a:
            prefix, code, suffix = m_a.group(1), m_a.group(2), m_a.group(3)
            exch = prefix or ("SH" if suffix in {"SH", "SS"} else suffix) or self._infer_a_exchange(code)
            return self._make_a_ticker(q, code, exch, code)

        # 2) 港股：00700 / 0700.HK / 700.HK / HK00700 / 09988
        m_hk = re.fullmatch(r"(?:HK[\.\-_]?)?(\d{1,5})\.HK", s)
        if m_hk:
            return self._make_hk_ticker(q, m_hk.group(1), m_hk.group(1))
        m_hk2 = re.fullmatch(r"HK(\d{1,5})", s)
        if m_hk2:
            return self._make_hk_ticker(q, m_hk2.group(1), m_hk2.group(1))
        if re.fullmatch(r"\d{5}", s):
            return self._make_hk_ticker(q, s, s)

        # 3) 美股：AAPL / NVDA / BRK-B / BRK.B / US.AAPL
        m_us = re.fullmatch(r"(?:US[\.\-_])?([A-Z]{1,5}(?:[\.\-][A-Z])?)", s)
        if m_us:
            sym = m_us.group(1).replace(".", "-")
            return self._make_us_ticker(q, sym, sym, em_market="105")

        return None

    def _build_from_smartbox(
        self, raw_query: str, mkt: str, code_raw: str, name: str
    ) -> Optional[ResolvedTicker]:
        if mkt in {"sh", "sz", "bj"}:
            code = re.sub(r"\D", "", code_raw)
            if len(code) != 6:
                return None
            return self._make_a_ticker(raw_query, code, mkt.upper(), name)

        if mkt == "hk":
            code = re.sub(r"\D", "", code_raw)
            if not code:
                return None
            return self._make_hk_ticker(raw_query, code, name)

        if mkt == "us":
            # Tencent smartbox: aapl.oq (NASDAQ -> EM 105), baba.n (NYSE -> EM 106), spy.am (AMEX -> EM 107)
            parts = code_raw.split(".")
            sym = parts[0].upper()
            exch_hint = parts[1].lower() if len(parts) > 1 else ""
            if exch_hint == "n":
                em_mkt = "106"
            elif exch_hint in {"am", "a"}:
                em_mkt = "107"
            else:
                em_mkt = "105"
            return self._make_us_ticker(raw_query, sym, name, em_market=em_mkt)

        return None

    @staticmethod
    def _infer_a_exchange(code: str) -> str:
        if code.startswith(("6", "5", "90")):
            return "SH"
        if code.startswith(("4", "8", "92")):
            return "BJ"
        return "SZ"

    @staticmethod
    def _make_a_ticker(query: str, code: str, exch: str, name: str) -> ResolvedTicker:
        exch = exch.upper()
        em_mkt = "1" if exch == "SH" else "0"
        yahoo_suffix = "SS" if exch == "SH" else ("BJ" if exch == "BJ" else "SZ")
        bs_prefix = exch.lower()
        return ResolvedTicker(
            query=query,
            symbol=code,
            name=name,
            market="A",
            exchange=exch,
            currency="CNY",
            eastmoney_secid=f"{em_mkt}.{code}",
            tencent_code=f"{exch.lower()}{code}",
            yahoo_symbol=f"{code}.{yahoo_suffix}",
            baostock_code=f"{bs_prefix}.{code}" if exch in {"SH", "SZ"} else "",
        )

    @staticmethod
    def _make_hk_ticker(query: str, code_digits: str, name: str) -> ResolvedTicker:
        code5 = code_digits.zfill(5)
        yahoo_num = code5[-4:] if code5.startswith("0") else code5
        return ResolvedTicker(
            query=query,
            symbol=code5,
            name=name,
            market="HK",
            exchange="HK",
            currency="HKD",
            eastmoney_secid=f"116.{code5}",
            tencent_code=f"hk{code5}",
            yahoo_symbol=f"{yahoo_num}.HK",
            baostock_code="",
        )

    @staticmethod
    def _make_us_ticker(
        query: str, sym: str, name: str, em_market: str = "105"
    ) -> ResolvedTicker:
        clean_sym = sym.upper()
        return ResolvedTicker(
            query=query,
            symbol=clean_sym,
            name=name,
            market="US",
            exchange="US",
            currency="USD",
            eastmoney_secid=f"{em_market}.{clean_sym}",
            tencent_code=f"us{clean_sym}",
            yahoo_symbol=clean_sym,
            baostock_code="",
        )
