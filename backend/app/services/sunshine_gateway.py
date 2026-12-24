"""Sunshine Gateway 的用戶端：配對、查狀態、開始與結束串流。

Gateway（moonlight-web-stream，GPL-3.0，獨立程式）裝在同一台主機、只聽 127.0.0.1，負責和 PC 上的
Sunshine 溝通並保管配對金鑰。瀏覽器碰不到它，只有這個模組會連它。

- 帳號固定 `jt-ipam`，密碼是安裝腳本產生的隨機值，後端從檔案讀（不進資料庫，也不出現在畫面上）
- 登入權杖會過期：收到 401 就重新登入一次
- 影音走 WebSocket；**Gateway 的 ping 不可以在這裡回**，要交給瀏覽器回（見 sunshine_console），
  否則 Gateway 以為線路很順，慢線路上延遲會一直累積（實測 3.5 秒）
"""
from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import aiohttp

from app.core.config import get_settings
from app.core.ui_error import UiError

GATEWAY_USER = "jt-ipam"
#: Gateway 對 PC 用的識別名稱（它的 config.json 的 pair_device_name）
GATEWAY_ID = "jt-ipam"
_COOKIE = "mlSession"
_API_TIMEOUT = 15.0
#: 送出啟動要求到 Gateway 回覆的上限（PC 要啟動程式、開始編碼）
START_TIMEOUT = 30.0
_WS_MAX = 16 * 1024 * 1024           # 4K 關鍵畫格也遠小於這個值

_tokens: dict[str, str] = {}


class GatewayError(UiError):
    """`code` 就是給畫面的錯誤代碼；底層原文放 `reason`。"""

    def __init__(self, code: str, reason: str = "") -> None:
        super().__init__(reason or code, code=code, reason=reason)
        self.reason = reason


class NotInstalled(GatewayError):
    def __init__(self) -> None:
        super().__init__("sun_gateway_unavailable", "gateway is not installed")


@dataclass(frozen=True)
class HostInfo:
    host_id: int
    name: str
    unique_id: str
    paired: bool
    online: bool
    current_game: int                # 0＝沒有執行中的項目
    version: str

    @classmethod
    def parse(cls, h: dict[str, Any]) -> HostInfo:
        try:
            return cls(host_id=int(h["host_id"]), name=str(h.get("name") or "")[:255],
                       unique_id=str(h.get("unique_id") or "")[:128], paired=h.get("paired") == "Paired",
                       online=h.get("server_state") is not None, current_game=int(h.get("current_game") or 0),
                       version=str(h.get("version") or "")[:64])
        except (KeyError, TypeError, ValueError) as exc:
            raise GatewayError("sun_gateway_unavailable", f"unexpected answer: {exc}") from exc


def base_url() -> str:
    url = get_settings().sunshine_gateway_url.rstrip("/")
    parts = urlsplit(url)
    try:
        ok = parts.scheme == "http" and ipaddress.ip_address(parts.hostname or "").is_loopback
    except ValueError:
        ok = False
    if not ok:
        raise GatewayError("sun_gateway_unavailable", "sunshine_gateway_url must be http:// on a loopback address")
    return url


def installed() -> bool:
    return Path(get_settings().sunshine_gateway_secret_file).is_file()


def _password() -> str:
    path = Path(get_settings().sunshine_gateway_secret_file)
    try:
        value = path.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        raise NotInstalled from None
    except (OSError, UnicodeDecodeError) as exc:
        raise GatewayError("sun_gateway_unavailable", f"cannot read the gateway secret: {type(exc).__name__}") from exc
    if len(value) < 16:
        raise GatewayError("sun_gateway_unavailable", "the gateway secret is empty or too short")
    return value


def _transport(exc: BaseException) -> GatewayError:
    return GatewayError("sun_gateway_unavailable", f"{type(exc).__name__}: {exc}"[:200])


async def _login(http: aiohttp.ClientSession, url: str) -> str:
    async with http.post(f"{url}/api/login", json={"name": GATEWAY_USER, "password": _password()}) as r:
        cookie = r.cookies.get(_COOKIE)
        if r.status != 200 or cookie is None:
            raise GatewayError("sun_gateway_unavailable", f"gateway login failed: HTTP {r.status}")
        _tokens[url] = cookie.value
        return cookie.value


@contextlib.asynccontextmanager
async def _request(method: str, path: str, *, timeout: float = _API_TIMEOUT,
                   **kw: Any) -> AsyncIterator[aiohttp.ClientResponse]:
    """帶登入權杖的請求；權杖過期就重新登入再送一次。"""
    url = base_url()
    if not installed():
        raise NotInstalled
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout),
                                         cookie_jar=aiohttp.DummyCookieJar()) as http:
            token = _tokens.get(url) or await _login(http, url)
            for attempt in (1, 2):
                async with http.request(method, f"{url}/api{path}", headers={"Cookie": f"{_COOKIE}={token}"},
                                        allow_redirects=False, **kw) as r:
                    if r.status == 401 and attempt == 1:
                        token = await _login(http, url)
                        continue
                    if r.status == 403:
                        raise GatewayError("sun_not_paired", "the PC does not accept the pairing")
                    if r.status == 404:
                        raise GatewayError("sun_not_paired", "the gateway does not know this PC")
                    if r.status >= 300:
                        text = (await r.text(errors="replace"))[:200].strip()
                        raise GatewayError("sun_host_unreachable" if r.status == 500 else "sun_gateway_unavailable",
                                           f"HTTP {r.status} {text}".strip())
                    yield r
                    return
    except (aiohttp.ClientError, TimeoutError, OSError) as exc:
        raise _transport(exc) from exc


async def _json(method: str, path: str, **kw: Any) -> dict[str, Any]:
    async with _request(method, path, **kw) as r:
        try:
            data = await r.json(content_type=None)
        except ValueError as exc:
            raise GatewayError("sun_gateway_unavailable", "the gateway did not answer with JSON") from exc
    if not isinstance(data, dict):
        raise GatewayError("sun_gateway_unavailable", "unexpected answer")
    return data


async def ping() -> None:
    """Gateway 有沒有在跑、密碼對不對（不連任何 PC）。"""
    async with _request("GET", "/authenticate", timeout=5):
        return


async def host(host_id: int) -> HostInfo:
    return HostInfo.parse((await _json("GET", "/host", params={"host_id": str(host_id)})).get("host") or {})


async def host_ids() -> set[int]:
    """Gateway 上建立過的 PC（只看第一行的清單，不等它一台一台連過去）。"""
    async with _request("GET", "/hosts") as r:
        first = _line(await r.content.readline())
    try:
        return {int(h["host_id"]) for h in first["hosts"]}
    except (KeyError, TypeError, ValueError) as exc:
        raise GatewayError("sun_gateway_unavailable", "unexpected answer") from exc


async def add_host(address: str, http_port: int) -> HostInfo:
    try:
        data = await _json("POST", "/host", json={"address": address, "http_port": http_port})
    except GatewayError as exc:
        if exc.code == "sun_not_paired":                 # 新增時沒有「未配對」這種情況，是連不上
            raise GatewayError("sun_host_unreachable", exc.reason) from exc
        raise
    return HostInfo.parse(data.get("host") or {})


async def delete_host(host_id: int) -> None:
    """已經不在也算成功。"""
    try:
        async with _request("DELETE", "/host", params={"host_id": str(host_id)}):
            return
    except GatewayError as exc:
        if exc.code != "sun_not_paired":
            raise


async def apps(host_id: int) -> list[dict[str, Any]]:
    data = await _json("GET", "/apps", params={"host_id": str(host_id)})
    out = []
    for a in data.get("apps") or []:
        with contextlib.suppress(KeyError, TypeError, ValueError):
            out.append({"app_id": int(a["app_id"]), "name": str(a["title"])[:255]})
    return out


async def cancel(host_id: int) -> bool:
    """結束 PC 上執行中的項目。**呼叫前要先確認那是 jt-ipam 啟動的**：別人的也會被結束。"""
    return bool((await _json("POST", "/host/cancel", json={"host_id": host_id}, timeout=30)).get("success"))


@contextlib.asynccontextmanager
async def pair(host_id: int, *, timeout: float) -> AsyncIterator[tuple[str, asyncio.Future[HostInfo]]]:
    """開始配對：先得到 PIN，再等 PC 端輸入。等待期間要保持這個請求開著，離開就等於取消。"""
    async with _request("POST", "/pair", json={"host_id": host_id}, timeout=timeout) as r:
        first = _line(await r.content.readline())
        pin = first.get("Pin") if isinstance(first, dict) else None
        if not isinstance(pin, str):
            raise GatewayError("sun_pair_failed", str(first)[:100])

        async def finish() -> HostInfo:
            try:
                second = _line(await r.content.readline())
            except (aiohttp.ClientError, TimeoutError, OSError) as exc:
                raise GatewayError("sun_pair_failed", type(exc).__name__) from exc
            if not isinstance(second, dict) or "Paired" not in second:
                raise GatewayError("sun_pair_failed", str(second)[:100])
            return HostInfo.parse(second["Paired"])

        task = asyncio.ensure_future(finish())
        try:
            yield pin, task
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task


async def clear_pending(address: str, port: int) -> None:
    """清掉 PC 上沒有走完的配對。盡力而為，失敗不丟錯。

    取消或逾時之後，PC 上的 Sunshine 還留著那一筆；同一個識別名稱再配對會被拒絕（409），PC 上輸入的 PIN 也會
    用在舊的那筆。收到順序不對的步驟時 Sunshine 會結束並丟掉那一筆，所以直接送一個（2026-12-23 實機確認）。
    不需要憑證；已經完成的配對不受影響。呼叫前位址要先過 require_console_target。"""
    host = f"[{address}]" if ":" in address else address
    with contextlib.suppress(aiohttp.ClientError, TimeoutError, OSError):
        async with (aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5), cookie_jar=aiohttp.DummyCookieJar()) as http,
                    http.get(f"http://{host}:{port}/pair", allow_redirects=False,
                             params={"uniqueid": GATEWAY_ID, "clientchallenge": "00"})):
            pass


def _line(raw: bytes) -> Any:
    try:
        return json.loads(raw) if raw.strip() else None
    except ValueError:
        return None


@dataclass
class Stream:
    """一條進行中的串流。`backlog` 是等待啟動回覆時先到的影音。"""

    http: aiohttp.ClientSession
    ws: aiohttp.ClientWebSocketResponse
    response: dict[str, Any]
    backlog: list[bytes] = field(default_factory=list)

    async def close(self) -> None:
        with contextlib.suppress(Exception):
            await asyncio.wait_for(self.ws.close(), 3)
        with contextlib.suppress(Exception):
            await self.http.close()


async def open_stream(*, host_id: int, app_id: int, width: int, height: int, fps: int, bitrate_kbps: int,
                      codecs: int, prefer: int) -> Stream:
    """啟動串流並等到 Gateway 回覆協商結果。啟動失敗時 Gateway 只會關閉連線，不說原因。"""
    url = base_url()
    async with _request("GET", "/authenticate", timeout=5):
        pass                                          # 權杖過期的話在這裡換新
    http = aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar())
    try:
        ws = await http.ws_connect(f"{url}/api/host/stream/web_socket", autoping=False, compress=0,
                                   max_msg_size=_WS_MAX, timeout=aiohttp.ClientWSTimeout(ws_close=2),
                                   headers={"Cookie": f"{_COOKIE}={_tokens.get(url, '')}"})
        await ws.send_str(json.dumps({"Request": {
            "host_id": host_id, "app_id": app_id, "width": width, "height": height, "fps": fps,
            "bitrate": bitrate_kbps, "hdr": False, "local_audio_play_mode": False,
            # Gateway 不看 preferred_codecs，會在支援的裡面挑最新的（數字最大的）：比選定的新就不要送
            "supported_codecs": codecs & (2 * prefer - 1), "preferred_codecs": prefer}}))
        backlog: list[bytes] = []
        async with asyncio.timeout(START_TIMEOUT):
            while True:
                m = await ws.receive()
                if m.type == aiohttp.WSMsgType.TEXT:
                    resp = (_line(m.data.encode()) or {}).get("Response")
                    if isinstance(resp, dict):
                        return Stream(http, ws, resp, backlog)
                elif m.type == aiohttp.WSMsgType.PING:
                    await ws.pong(m.data)             # 還沒有畫面在傳，不影響壅塞判斷
                elif m.type == aiohttp.WSMsgType.BINARY:
                    backlog.append(m.data)
                elif m.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.CLOSING,
                                aiohttp.WSMsgType.ERROR):
                    raise GatewayError("sun_start_failed", "the gateway closed the connection without a reason")
    except GatewayError:
        await http.close()
        raise
    except TimeoutError as exc:
        await http.close()
        raise GatewayError("sun_start_failed", f"no answer within {START_TIMEOUT:.0f} s") from exc
    except (aiohttp.ClientError, OSError) as exc:
        await http.close()
        raise _transport(exc) from exc
    except BaseException:
        await http.close()
        raise
