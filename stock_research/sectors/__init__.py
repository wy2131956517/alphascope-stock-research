"""板块（行业）研究层：分类体系、行业研究档案、驱动指标与板块聚合。

该层只做「板块级」工作，不改变个股五维打分的任何计算公式，
避免历史报告与评分口径出现无提示的漂移。
"""

from .taxonomy import (
    OTHER_SECTOR_ID,
    all_sector_ids,
    classify_sector,
    sector_meta,
)
from .dossier import load_all_dossiers, load_dossier
from .indicators import fetch_driver_quotes, merge_drivers
from .engine import build_sector_snapshots, summarize_sectors

__all__ = [
    "OTHER_SECTOR_ID",
    "all_sector_ids",
    "classify_sector",
    "sector_meta",
    "load_all_dossiers",
    "load_dossier",
    "fetch_driver_quotes",
    "merge_drivers",
    "build_sector_snapshots",
    "summarize_sectors",
]