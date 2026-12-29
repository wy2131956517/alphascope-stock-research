"""可选全站访问鉴权中间件（用于公网/实验室共享服务器隔离）。

仅当环境变量 ``ALPHASCOPE_AUTH_PASS_HASH``（格式 ``pbkdf2_sha256$<salt>$<hex>``）
或 ``ALPHASCOPE_AUTH_PASS`` 已设置时启用；本地无配置时不拦截，保持开发与测试兼容。
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from typing import Callable, Optional

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware

_COOKIE_NAME = "lz_sess"
_SESSION_TTL_SECONDS = 7 * 24 * 3600

_LOGIN_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Workspace Access</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0; min-height: 100vh; display: grid; place-items: center;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #0f172a; color: #e2e8f0;
    }
    .card {
      width: min(360px, 92vw); padding: 28px 24px; border-radius: 14px;
      background: #1e293b; border: 1px solid #334155;
      box-shadow: 0 20px 50px rgba(0,0,0,.45);
    }
    h1 { margin: 0 0 6px; font-size: 18px; font-weight: 600; }
    p { margin: 0 0 18px; font-size: 13px; color: #94a3b8; }
    input {
      width: 100%; padding: 10px 12px; border-radius: 8px;
      border: 1px solid #475569; background: #0f172a; color: #f8fafc;
      font-size: 14px; outline: none;
    }
    input:focus { border-color: #38bdf8; }
    button {
      margin-top: 12px; width: 100%; padding: 10px 14px; border: 0;
      border-radius: 8px; background: #0284c7; color: #fff;
      font-size: 14px; font-weight: 600; cursor: pointer;
    }
    button:hover { background: #0369a1; }
    .err { margin-top: 10px; font-size: 12.5px; color: #f87171; }
  </style>
</head>
<body>
  <form class="card" method="post" action="/__auth/login">
    <h1>Workspace Access</h1>
    <p>请输入访问口令以继续</p>
    <input type="password" name="password" placeholder="Access Passcode" autofocus required />
    <button type="submit">进入</button>
    __ERR__
  </form>
</body>
</html>
"""


def make_password_hash(password: str, salt: Optional[str] = None) -> str:
    s = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), s.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${s}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    if stored_hash.startswith("pbkdf2_sha256$"):
        parts = stored_hash.split("$", 2)
        if len(parts) != 3:
            return False
        _, salt, expected = parts
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
        return hmac.compare_digest(dk.hex(), expected)
    return hmac.compare_digest(password.encode("utf-8"), stored_hash.encode("utf-8"))


def _sign_token(secret: bytes, exp: int) -> str:
    payload = str(exp).encode("ascii")
    sig = hmac.new(secret, payload, hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def _verify_token(secret: bytes, token: str) -> bool:
    if not token or "." not in token:
        return False
    exp_str, _, sig = token.partition(".")
    try:
        exp = int(exp_str)
    except ValueError:
        return False
    if exp < int(time.time()):
        return False
    expected = hmac.new(secret, exp_str.encode("ascii"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)


def is_auth_configured() -> bool:
    return bool(
        os.environ.get("ALPHASCOPE_AUTH_PASS_HASH", "").strip()
        or os.environ.get("ALPHASCOPE_AUTH_PASS", "").strip()
    )


class PrivateAccessMiddleware(BaseHTTPMiddleware):
    """全站隔离鉴权中间件：未登录拦截所有页面、静态资源、研报与 API。"""

    def __init__(self, app) -> None:
        super().__init__(app)
        raw_secret = os.environ.get("ALPHASCOPE_AUTH_SECRET", "").strip()
        self._secret = raw_secret.encode("utf-8") if raw_secret else secrets.token_bytes(32)

    def _get_pass_hash(self) -> str:
        h = os.environ.get("ALPHASCOPE_AUTH_PASS_HASH", "").strip()
        if h:
            return h
        return os.environ.get("ALPHASCOPE_AUTH_PASS", "").strip()

    async def dispatch(self, request: Request, call_next: Callable[[Request], Response]) -> Response:
        pass_hash = self._get_pass_hash()
        if not pass_hash:
            return await call_next(request)

        path = request.url.path
        if path == "/__auth/login":
            if request.method == "POST":
                form = await request.form()
                pw = str(form.get("password") or "")
                if verify_password(pw, pass_hash):
                    exp = int(time.time()) + _SESSION_TTL_SECONDS
                    resp = RedirectResponse("/portal/", status_code=303)
                    is_https = (
                        request.url.scheme == "https"
                        or request.headers.get("x-forwarded-proto", "").lower() == "https"
                    )
                    resp.set_cookie(
                        _COOKIE_NAME,
                        _sign_token(self._secret, exp),
                        max_age=_SESSION_TTL_SECONDS,
                        httponly=True,
                        secure=is_https,
                        samesite="lax",
                    )
                    return resp
                return HTMLResponse(
                    _LOGIN_HTML.replace("__ERR__", '<div class="err">口令错误</div>'),
                    status_code=401,
                )
            return HTMLResponse(_LOGIN_HTML.replace("__ERR__", ""))

        if path == "/__auth/logout":
            resp = RedirectResponse("/__auth/login", status_code=303)
            resp.delete_cookie(_COOKIE_NAME)
            return resp

        # TradingView Webhook 走自身独立 secret/token 校验，开启全站口令保护时不误拦
        if path == "/api/v1/integrations/tradingview/webhook" and request.method == "POST":
            return await call_next(request)

        token = request.cookies.get(_COOKIE_NAME, "")
        if _verify_token(self._secret, token):
            return await call_next(request)

        if path.startswith("/api/") or path in ("/openapi.json",):
            return JSONResponse({"detail": "Authentication required"}, status_code=401)

        return HTMLResponse(_LOGIN_HTML.replace("__ERR__", ""), status_code=401)
