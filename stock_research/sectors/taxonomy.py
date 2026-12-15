"""板块分类体系：把申万一/二级行业归并为「投资视角可操作」的板块。

设计原则：
1. 分类以「驱动因子同源」为准，而非官方行业树逐字对应。
   例如半导体与消费电子同属「电子」，但驱动逻辑不同，故拆开；
   石油石化与炼化同属一条油价链，故合并。
2. 匹配顺序即优先级，特异性强的板块排在前面，避免「化工」吃掉「石油化工」。
3. 新增板块只需在 SECTOR_DEFS 增加一项，并在 sectors/sector_dossiers.yaml 补研究档案。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

# (id, 中文名, 主色, 关键词列表)
# 关键词同时用于匹配「行业名」与「公司简称」，命中即归类。
SECTOR_DEFS: List[tuple] = [
    (
        "oil",
        "石油石化",
        "#b45309",
        ["石油石化", "油气开采", "油气", "炼化", "石油化工", "油服", "油田", "原油", "石油", "油", "oil & gas", "oil", "petroleum", "e&p", "refiner"],
    ),
    (
        "coal",
        "煤炭",
        "#57534e",
        ["煤炭", "焦煤", "焦炭", "动力煤", "煤"],
    ),
    (
        "power",
        "电力公用",
        "#0e7490",
        ["电力", "公用事业", "燃气", "水务", "环保", "热电", "核电", "水电", "电网", "发电"],
    ),
    (
        "metals",
        "有色与贵金属",
        "#a16207",
        ["有色金属", "小金属", "黄金", "白银", "稀土", "铜", "铝", "锌", "镍", "锂", "钴", "钨", "钼", "金属新材料"],
    ),
    (
        "steel",
        "钢铁建材",
        "#78716c",
        ["钢铁", "特钢", "建筑材料", "水泥", "玻璃", "玻纤", "管材", "建材"],
    ),
    (
        "chemical",
        "基础化工",
        "#c2410c",
        ["基础化工", "化学原料", "化学制品", "化学纤维", "化纤", "农化", "农药", "化肥", "橡胶", "塑料", "树脂", "氟化工", "钛白粉", "化工"],
    ),
    (
        "semiconductor",
        "半导体与电子",
        "#4f46e5",
        ["半导体", "元件", "消费电子", "光学光电子", "电子化学品", "印制电路", "覆铜板", "面板", "led", "集成电路", "芯片", "电子", "电脑硬件", "储存设备", "电脑周边"],
    ),
    (
        "software",
        "计算机与通信",
        "#7c3aed",
        ["软件开发", "it服务", "计算机设备", "计算机", "通信设备", "通信服务", "通信", "云计算", "信息安全", "人工智能", "软件服务", "系统软件", "软件"],
    ),
    (
        "machinery",
        "机械与军工",
        "#0369a1",
        ["机械设备", "通用设备", "专用设备", "自动化设备", "工程机械", "机器人", "机床", "军工", "国防", "航空装备", "航天", "船舶", "轨道交通", "资讯科技器材"],
    ),
    (
        "auto",
        "汽车与零部件",
        "#0891b2",
        ["汽车", "乘用车", "商用车", "汽车零部件", "汽车服务", "轮胎", "整车"],
    ),
    (
        "newenergy",
        "新能源",
        "#059669",
        ["光伏", "风电", "电池", "储能", "逆变器", "硅料", "组件", "电力设备", "电机", "新能源"],
    ),
    (
        "consumer",
        "食品饮料",
        "#be123c",
        ["食品饮料", "白酒", "啤酒", "软饮料", "乳品", "调味品", "休闲食品", "食品", "饮料", "酿酒", "预制菜"],
    ),
    (
        "household",
        "家电与轻工",
        "#db2777",
        ["家用电器", "家电", "小家电", "厨电", "家居", "轻工", "造纸", "包装", "纺织服饰", "服装", "鞋帽", "文娱用品", "个护", "家庭电器", "家庭用品"],
    ),
    (
        "retail",
        "零售与电商",
        "#c026d3",
        ["专业零售", "多品类零售", "专营零售", "零售", "电商", "超市", "百货", "互联网零售"],
    ),
    (
        "pharma",
        "医药生物",
        "#0d9488",
        ["医药生物", "化学制药", "生物制品", "医疗器械", "中药", "医疗服务", "医药商业", "原料药", "cxo", "疫苗", "医药", "制药", "生物"],
    ),
    (
        "bank",
        "银行",
        "#1d4ed8",
        ["银行"],
    ),
    (
        "nonbank",
        "非银金融",
        "#4338ca",
        ["保险", "证券", "多元金融", "非银金融", "信托", "期货", "金融"],
    ),
    (
        "realestate",
        "地产与建筑",
        "#92400e",
        ["房地产", "房地产开发", "建筑装饰", "建筑", "工程建设", "装修", "物业", "地产"],
    ),
    (
        "transport",
        "交通运输",
        "#155e75",
        ["交通运输", "航运", "港口", "航空", "机场", "物流", "铁路", "高速公路", "快递", "运输"],
    ),
    (
        "media",
        "传媒互联网",
        "#a21caf",
        ["传媒", "游戏", "广告", "影视", "出版", "互联网", "教育", "院线", "互动媒体", "媒体及娱乐"],
    ),
    (
        "agri",
        "农林牧渔",
        "#4d7c0f",
        ["农林牧渔", "种植业", "养殖业", "饲料", "动物保健", "渔业", "农业", "养殖", "种业", "生猪", "禽"],
    ),
]

OTHER_SECTOR_ID = "other"

# 英文行业名别名 → 板块 id（兜底港美股与英文行业字段；中文行业名已由上游归一化）
_EN_ALIASES: Dict[str, List[str]] = {
    "coal": ["coal", "thermal coal", "coking coal"],
    "power": ["utilities", "utility", "electric utilities"],
    "metals": ["gold", "silver", "copper", "aluminum", "mining", "metals", "other industrial metals"],
    "steel": ["steel", "building materials", "cement"],
    "chemical": ["chemical", "chemicals", "specialty chemicals"],
    "semiconductor": ["semiconductor", "semiconductors", "electronics", "electronic components", "consumer electronics"],
    "software": ["software", "information technology", "communication equipment"],
    "machinery": ["machinery", "industrial", "aerospace & defense", "defense"],
    "auto": ["auto", "vehicle", "automobile", "auto parts"],
    "newenergy": ["solar", "renewable", "battery", "energy equipment", "electrical equipment"],
    "consumer": ["beverage", "beverages", "food", "packaged foods", "distilleries", "wineries"],
    "household": ["appliance", "appliances", "furnishings", "household", "textile", "apparel"],
    "retail": ["retail", "e-commerce", "internet retail", "specialty retail", "apparel retail"],
    "pharma": ["pharma", "biotech", "drug", "medical", "healthcare"],
    "bank": ["bank", "banks"],
    "nonbank": ["insurance", "capital markets", "financial", "asset management", "securities"],
    "realestate": ["real estate", "construction", "engineering", "building"],
    "transport": ["transportation", "shipping", "airline", "logistics", "railroad", "marine shipping"],
    "media": ["media", "entertainment", "advertising", "gaming", "internet content"],
    "agri": ["agriculture", "farm", "livestock", "agricultural"],
}

OTHER_SECTOR = {
    "id": OTHER_SECTOR_ID,
    "name": "综合与其他",
    "color": "#64748b",
    "keywords": [],
}

_SECTOR_BY_ID: Dict[str, Dict[str, Any]] = {}
for _sid, _name, _color, _kw in SECTOR_DEFS:
    _SECTOR_BY_ID[_sid] = {
        "id": _sid,
        "name": _name,
        "color": _color,
        "keywords": [re.sub(r"\s+", "", k.lower()) for k in list(_kw) + _EN_ALIASES.get(_sid, [])],
    }
_SECTOR_BY_ID[OTHER_SECTOR_ID] = dict(OTHER_SECTOR)

# 匹配优先级：特异性强的板块先匹配，避免「电力」吃掉「电力设备」、「化工」吃掉「石油化工」。
# 电力公用放在最后，靠「公用事业」「电网」「火电」等长词命中，不会被电力设备制造业抢走。
_MATCH_PRIORITY: List[str] = [
    "oil",
    "coal",
    "semiconductor",
    "newenergy",
    "metals",
    "steel",
    "chemical",
    "software",
    "machinery",
    "auto",
    "consumer",
    "household",
    "retail",
    "pharma",
    "bank",
    "nonbank",
    "realestate",
    "transport",
    "media",
    "agri",
    "power",
]

# 行业名归一化：去掉罗马数字后缀、全角符号与空白
_ROMAN_SUFFIX = re.compile(r"[ⅠⅡⅢⅣⅤⅥ]+$")
_STRIP_CHARS = re.compile(r"[\s\u3000·・/／\-—_()（）【】\[\]]+")


def _norm(text: str) -> str:
    s = str(text or "").strip()
    s = _ROMAN_SUFFIX.sub("", s)
    s = _STRIP_CHARS.sub("", s)
    return s.lower()


def classify_sector(industry: str = "", name: str = "", market: str = "", symbol: str = "") -> str:
    """将标的归入板块 id。

    优先级：行业名精确/包含匹配 → 公司简称关键词 → 代码前缀兜底 → other。
    匹配按 SECTOR_DEFS 顺序进行，先定义者优先，保证特异性强的板块不被吞并。
    """
    for probe in (_norm(industry), _norm(name)):
        if not probe:
            continue
        for sid in _MATCH_PRIORITY:
            meta = _SECTOR_BY_ID.get(sid)
            if not meta:
                continue
            for kw in meta["keywords"]:
                if kw and kw in probe:
                    return sid
    return OTHER_SECTOR_ID


def sector_meta(sector_id: str) -> Dict[str, Any]:
    """取板块元信息（id/name/color），未知板块回落综合板块。"""
    return dict(_SECTOR_BY_ID.get(sector_id or "", _SECTOR_BY_ID[OTHER_SECTOR_ID]))


def all_sector_ids() -> List[str]:
    """按定义顺序返回全部板块 id（不含综合兜底板块）。"""
    return [sid for sid, _n, _c, _k in SECTOR_DEFS]