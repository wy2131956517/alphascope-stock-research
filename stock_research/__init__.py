"""AlphaScope 通用股票调研助手核心包。"""

__version__ = "1.0.0"

# 启动即修 SSL 证书路径（Windows 中文路径下 curl_cffi/yfinance/百度估值会报 (77)）——必须早于任何网络库导入
try:
    from .ssl_fix import apply_ssl_fix as _apply_ssl_fix

    _apply_ssl_fix()
except Exception:  # pragma: no cover
    pass