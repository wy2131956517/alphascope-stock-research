"""SSL 证书路径修复（Windows 中文路径下 curl-cffi 报 (77) error adding trust anchors）。

背景：项目路径 `E:\\05_项目\\股票调研\\.venv\\...\\certifi\\cacert.pem` 含中文，
curl（libcurl / curl_cffi，yfinance 与 akshare 的百度估值等接口都用它）在 Windows 上
加载带非 ASCII 字符的 CA 路径会直接失败，表现为：
    SSLError: Failed to perform, curl: (77) error adding trust anchors from locations ...
连带后果是 Yahoo Finance 整套（行情/K线/财报/新闻）与百度估值接口都拉不到。

修复办法：启动时把 certifi 的证书复制到一个纯 ASCII 的路径，并通过环境变量
CURL_CA_BUNDLE / SSL_CERT_FILE / REQUESTS_CA_BUNDLE 指过去。只在原路径含非 ASCII 字符时才做，
对其它环境零影响。
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

_APPLIED = False


def apply_ssl_fix() -> None:
    """把 certifi CA 证书镜像到 ASCII 路径并写入环境变量（幂等、静默失败）。"""
    global _APPLIED
    if _APPLIED:
        return
    _APPLIED = True
    try:
        import certifi

        src = Path(certifi.where())
    except Exception:
        return
    try:
        if str(src).isascii():
            return  # 路径本身没问题，交给系统默认
        candidates = [
            Path(os.path.expanduser("~")) / ".alphascope_cacert.pem",
            Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / ".alphascope_cacert.pem",
        ]
        dst = next((c for c in candidates if str(c).isascii()), None)
        if dst is None:
            return
        if not dst.exists() or dst.stat().st_size != src.stat().st_size:
            shutil.copyfile(src, dst)
        for env_key in ("CURL_CA_BUNDLE", "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE"):
            os.environ.setdefault(env_key, str(dst))
    except Exception:
        return