"""ASGI middleware：security headers、request id、結構化日誌。

OWASP A02 / A09。
"""

from __future__ import annotations

import time
import uuid
from typing import Final

import structlog
from fastapi import HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings
from app.core.ui_error import ui_detail

# CSP — frontend 由同源送出，所以預設 self；如需 CDN 再放寬
_CSP: Final[str] = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    # 世界地圖（Locations 多點 Leaflet）需要載入 OSM 圖磚（<img>）
    "img-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    # 不再內嵌第三方地圖 iframe（v0.5.8 改成新分頁開啟）→ frame-src 收成 'self'
    "frame-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self';"
)


def csp(*, connect: list[str] | None = None, frame_ancestors: str = "'none'") -> str:
    """同一份 CSP，只放寬要連的轉送節點（connect）與能不能被自己的頁面內嵌。"""
    out = _CSP.replace("connect-src 'self';", " ".join(["connect-src 'self'", *(connect or [])]) + ";")
    return out.replace("frame-ancestors 'none';", f"frame-ancestors {frame_ancestors};")


_MB: Final = 1024 * 1024


class BodyLimitMiddleware:
    """請求內容的大小上限。FastAPI 先把整份內容讀進來、解析完才進到端點（登入的頻率限制也在端點裡），
    所以直接由後端出 TLS、前面沒有 nginx 的部署，要在這裡擋。數實際收到的位元組，不只看 Content-Length。"""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    @staticmethod
    def limit_mb(path: str) -> int:
        if path.startswith("/api/v1/auth/"):
            return 1                     # 還沒登入就能送；SAML 的回應幾十 KB
        if path.startswith("/api/v1/system/transfer/import/"):
            return 520                   # 系統搬移檔（端點自己的上限是 512 MB）
        return 32

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        mb = self.limit_mb(scope["path"])
        detail = ui_detail("request_too_large", f"內容太大（上限 {mb} MB）", max=mb)
        size = dict(scope["headers"]).get(b"content-length", b"0")
        if size.isdigit() and int(size) > mb * _MB:
            await JSONResponse({"detail": detail}, status_code=413, headers={"Connection": "close"})(scope, receive, send)
            return
        got = 0

        async def counted() -> Message:
            nonlocal got
            message = await receive()
            got += len(message.get("body") or b"")
            if got > mb * _MB:
                raise HTTPException(413, detail=detail)
            return message
        await self.app(scope, counted, send)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """注入 OWASP 推薦 headers（A05）。"""

    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        settings = get_settings()
        response.headers.setdefault("Content-Security-Policy", _CSP)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "geolocation=(), microphone=(), camera=(), payment=(), usb=()",
        )
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        # 地圖改用內建世界輪廓、不再嵌外部圖磚 → 全站零跨來源子資源，可用最強的 require-corp。
        response.headers.setdefault("Cross-Origin-Embedder-Policy", "require-corp")
        # HSTS 只在 HTTPS / production 加（避免本機 dev 卡住）
        if settings.is_production:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=63072000; includeSubDomains; preload",
            )
        # 移除可能洩漏資訊的預設 header
        if "Server" in response.headers:
            del response.headers["Server"]
        return response


class RequestIDMiddleware(BaseHTTPMiddleware):
    """為每個 request 配發 X-Request-ID（A09，與 audit/log 串接）。

    傳入的 X-Request-ID 若可解析為 UUID（含 nginx `$request_id` 那種無 hyphen
    的 32-hex），一律標準化成 hyphenated UUID 字串。原因：
      1. audit_logs.request_id 欄位是 UUID 型別，PG 讀回會是 hyphenated
      2. SHA-256 chain（A08）在 verify 時會用 `str(UUID)` 重組 canonical，
         若 write 時用了無 hyphen 字串會 hash 對不上 → chain 斷裂
    無法解析者重產新 UUID，避免奇怪字串注入。
    """

    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        raw = request.headers.get("X-Request-ID")
        if raw:
            try:
                rid = str(uuid.UUID(raw))   # 32-hex 或 hyphenated 都吃；輸出一律 hyphenated
            except ValueError:
                rid = str(uuid.uuid4())
        else:
            rid = str(uuid.uuid4())
        request.state.request_id = rid
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        return response


class AccessLogMiddleware(BaseHTTPMiddleware):
    """結構化 access log（A09）。

    不輸出 query string 或 body（避免敏感資料寫入 log）。
    """

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)
        self._logger = structlog.get_logger("access")

    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            duration_ms = (time.perf_counter() - start) * 1000
            self._logger.error(
                "request_error",
                method=request.method,
                path=request.url.path,
                status=500,
                duration_ms=round(duration_ms, 2),
                request_id=getattr(request.state, "request_id", None),
                client_ip=_client_ip(request),
                error=str(exc.__class__.__name__),
            )
            raise
        duration_ms = (time.perf_counter() - start) * 1000
        self._logger.info(
            "request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=round(duration_ms, 2),
            request_id=getattr(request.state, "request_id", None),
            client_ip=_client_ip(request),
        )
        return response


def _client_ip(request: Request) -> str | None:
    # 信任 X-Forwarded-For 僅在 reverse proxy 後（uvicorn --proxy-headers 處理）
    if request.client is None:
        return None
    return request.client.host
