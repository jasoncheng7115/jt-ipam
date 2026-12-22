"""Cloudflare API v4 用戶端（使用者 2026-12-22：拉取外部 DNS；之後的 Tunnel 等功能共用這一份）。

- 認證只用 API token（`Authorization: Bearer`）；不支援全域 API 金鑰（那把可以改整個帳號）
- 只有 GET：這個整合不寫回 Cloudflare
- 回應的信封：`success`／`errors[{code,message,error_chain}]`／`result`／`result_info{page,total_pages}`
- 真的 API 對錯的 token 回 9109 `Invalid access token`；標頭格式不對回 6003（error_chain 6111）；
  9109 `Unauthorized to access requested resource` 則是 token 看不到那個帳號或網域，算權限不夠；
  權限不夠回 403（10000 `Authentication error`，或說明缺哪個權限）
- 每個使用者 5 分鐘 1200 次；超過回 429。照 Retry-After 等一下重試，之後同一次同步不再等第二次，
  直接失敗（帳號有上百個 zone 時，每個 zone 各等一分鐘會讓同步卡上幾小時）

錯誤訊息只放端點、狀態與 Cloudflare 的原文，絕不放 token。
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from app.core.safe_http import UnsafeOutboundURL, safe_request, transport_detail
from app.core.ui_error import UiError

DEFAULT_API_URL = "https://api.cloudflare.com/client/v4"
#: 單頁回應的大小上限
MAX_BYTES = 64 * 1024 * 1024
TIMEOUT = 30.0
#: 分頁的保險上限（對方的 total_pages 有問題時不會無限跑）
MAX_PAGES = 2000
#: 429 最多等幾秒
MAX_RETRY_AFTER = 60.0

#: token 本身不對（過期、撤銷、貼錯、格式不對）。10000 是「驗證錯誤」，有效的 token 少了權限也回這個，不算在這裡
_BAD_TOKEN_CODES = frozenset({1000, 1001, 6003, 6103, 6111, 9103, 9106, 9107, 9109})


def stale_before(server: Any) -> datetime:
    """比這個時間還早確認的資料不能再當成現況（同步停了、權限被拿掉、整合連不上）：至少一天，或三個同步週期。"""
    return datetime.now(UTC) - max(timedelta(days=1), timedelta(seconds=3 * (server.sync_interval_seconds or 0)))


def is_stale(at: datetime | None, cutoff: datetime) -> bool:
    return at is not None and at < cutoff


def feature_ok(server: Any, key: str, *, whole: bool = False) -> bool:
    """這項選用功能最近一次讀得到（`whole`：而且每個帳號都讀到了）。"""
    st = (server.feature_status or {}).get(key) or {}
    try:
        at = datetime.fromisoformat(str(st["checked_at"])) if st.get("checked_at") else None
    except ValueError:
        at = None
    return bool(st.get("ok")) and not (whole and st.get("partial")) and not is_stale(at, stale_before(server))


class CloudflareError(UiError):
    """呼叫 Cloudflare API 失敗。`code` 給前端翻譯（errors.cloudflare_*）。"""


def _errors(data: Any) -> tuple[set[int], str]:
    codes: set[int] = set()
    texts: list[str] = []

    def _walk(items: Any) -> None:
        for e in items if isinstance(items, list) else []:
            if not isinstance(e, dict):
                continue
            try:
                codes.add(int(e.get("code") or 0))
            except (TypeError, ValueError):
                pass
            if msg := str(e.get("message") or "").strip():
                texts.append(msg)
            _walk(e.get("error_chain"))
    _walk(data.get("errors") if isinstance(data, dict) else None)
    return codes, "; ".join(dict.fromkeys(texts))[:300]


def _more_pages(info: Any, page: int, rows: int, collected: int) -> bool:
    """還有沒有下一頁。多數端點給 total_pages；Tunnel 與私有路由只有 total_count（官方 OpenAPI）。"""
    def _int(key: str) -> int | None:
        try:
            return int(info[key])
        except (KeyError, TypeError, ValueError):
            return None
    if not isinstance(info, dict):
        return False
    if (pages := _int("total_pages")) is not None:
        return page < pages
    total, per = _int("total_count"), _int("per_page")
    if total is not None:
        return collected < total
    return per is not None and per > 0 and rows >= per


class CloudflareClient:
    def __init__(self, *, token: str, api_url: str | None = None, timeout: float = TIMEOUT) -> None:
        self.base = (api_url or DEFAULT_API_URL).rstrip("/")
        self.token = token.strip()
        self.timeout = timeout
        self._waited = False

    async def _get(self, path: str, params: dict[str, Any] | None) -> httpx.Response:
        try:
            return await safe_request(
                "GET", f"{self.base}{path}", params=params,
                headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json"},
                timeout=self.timeout, verify=True, max_bytes=MAX_BYTES, follow_redirects=False)
        except UnsafeOutboundURL as exc:
            raise CloudflareError(f"blocked by the outbound connection policy: {exc}", code="cloudflare_ssrf",
                                  endpoint=path, reason=str(exc)[:200]) from exc
        except httpx.HTTPError as exc:
            reason = transport_detail(exc)
            raise CloudflareError(f"{path}: {reason}", code="cloudflare_transport", endpoint=path,
                                  reason=reason) from exc

    async def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """一次 GET，回整個信封（`result`、`result_info`）。失敗丟 CloudflareError。"""
        resp = await self._get(path, params)
        if resp.status_code == 429 and not self._waited:
            self._waited = True
            try:
                wait = float(resp.headers.get("retry-after") or 5)
            except ValueError:
                wait = 5.0
            await asyncio.sleep(min(max(wait, 1.0), MAX_RETRY_AFTER))
            resp = await self._get(path, params)
        if resp.status_code == 429:
            raise CloudflareError(f"{path}: rate limited by Cloudflare", code="cloudflare_rate_limited", endpoint=path)
        if resp.is_redirect:
            raise CloudflareError(f"{path}: unexpected redirect (HTTP {resp.status_code})", code="cloudflare_http",
                                  endpoint=path, status=resp.status_code, reason="redirect")
        try:
            data = resp.json()
        except ValueError:
            data = None
        if not isinstance(data, dict) or "success" not in data:
            if resp.status_code != 200:
                raise CloudflareError(f"{path}: HTTP {resp.status_code}", code="cloudflare_http", endpoint=path,
                                      status=resp.status_code, reason=(resp.reason_phrase or "")[:100])
            raise CloudflareError(f"{path}: the reply is not a Cloudflare API reply", code="cloudflare_not_json",
                                  endpoint=path)
        if data.get("success") and resp.status_code < 400:
            return data
        codes, reason = _errors(data)
        reason = reason or f"HTTP {resp.status_code}"
        # 9109 有兩種意思：token 不對（Invalid access token），或 token 是好的、只是看不到這個帳號或網域
        no_access = codes & _BAD_TOKEN_CODES == {9109} and "unauthorized to access" in reason.lower()
        if codes & _BAD_TOKEN_CODES and not no_access:
            raise CloudflareError(f"{path}: invalid API token ({reason})", code="cloudflare_invalid_token",
                                  endpoint=path, reason=reason)
        if no_access or resp.status_code in (401, 403) or 10000 in codes:
            raise CloudflareError(f"{path}: permission denied ({reason})", code="cloudflare_denied", endpoint=path,
                                  reason=reason)
        raise CloudflareError(f"{path}: {reason}", code="cloudflare_http", endpoint=path, status=resp.status_code,
                              reason=reason)

    async def get_all(self, path: str, *, per_page: int, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """分頁讀完整份清單。中途失敗就整個失敗 —— 不回半份清單，呼叫端才不會把沒讀到的當成已刪除。"""
        out: list[dict[str, Any]] = []
        page = 1
        while True:
            data = await self.get(path, {**(params or {}), "per_page": per_page, "page": page})
            rows = data.get("result")
            if not isinstance(rows, list):
                raise CloudflareError(f"{path}: unexpected reply", code="cloudflare_not_json", endpoint=path)
            out.extend(r for r in rows if isinstance(r, dict))
            if not rows or not _more_pages(data.get("result_info"), page, len(rows), len(out)):
                return out
            page += 1
            if page > MAX_PAGES:
                raise CloudflareError(f"{path}: more than {MAX_PAGES} pages", code="cloudflare_too_many",
                                      endpoint=path)
