"""Sunshine Gateway 的用戶端：配對、查狀態、開始與結束串流。

Gateway（moonlight-web-stream，GPL-3.0，獨立程式，沒有修改）裝在同一台主機、只聽 127.0.0.1，負責和 PC 上的
Sunshine 溝通。它只在啟動時讀配對檔，所以由啟動器（agent/jt_ipam_relay.py gateway）替每台 PC 各開一個行程，
配對資料由這裡加密保管（sunshine_pairings），要用的時候才交給它，用完就刪。瀏覽器碰不到這些行程。

- 對啟動器用安裝腳本產生的密碼（檔案，不進資料庫）；每個 Gateway 行程的登入由啟動器處理
- 影音走 WebSocket；**Gateway 的 ping 不可以在這裡回**，要交給瀏覽器回（見 sunshine_console），
  否則 Gateway 以為線路很順，慢線路上延遲會一直累積（實測 3.5 秒）
"""
from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import json
import secrets
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import aiohttp
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.core.config import get_settings
from app.core.security import decrypt_secret, encrypt_secret
from app.core.ui_error import UiError
from app.models.sunshine import SunshinePairing

#: Gateway 對 PC 用的識別名稱（它的 config.json 的 pair_device_name）
GATEWAY_ID = "jt-ipam"
_COOKIE = "mlSession"
_API_TIMEOUT = 15.0
#: 送出啟動要求到 Gateway 回覆的上限（PC 要啟動程式、開始編碼）
START_TIMEOUT = 30.0
_WS_MAX = 16 * 1024 * 1024           # 4K 關鍵畫格也遠小於這個值

#: 啟動器 90 秒沒人用就收掉行程；連線中與配對中要定時去碰一下
_TOUCH_EVERY = 30.0
#: 正在配對、還沒有配對資料的 PC（只在發起配對的那個行程裡）
_drafts: dict[int, tuple[str, int]] = {}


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


async def _launcher(method: str, path: str, *, timeout: float = _API_TIMEOUT, **kw: Any) -> dict[str, Any]:
    url = base_url()
    headers = {"Authorization": f"Bearer {_password()}"}
    try:
        async with (aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as http,
                    http.request(method, f"{url}/v1{path}", headers=headers, allow_redirects=False, **kw) as r):
            data = await r.json(content_type=None)
            if r.status != 200 or not isinstance(data, dict):
                why = data.get("error") if isinstance(data, dict) else ""
                raise GatewayError("sun_gateway_unavailable", f"HTTP {r.status} {why or ''}".strip()[:200])
            return data
    except (aiohttp.ClientError, TimeoutError, OSError, ValueError) as exc:
        raise _transport(exc) from exc


# ── 配對資料 ──

def _aad(host_id: int) -> bytes:
    return f"sunshine_pairing:{host_id}".encode()


async def _store(rows: list[tuple[int, str, int, dict[str, str]]]) -> None:
    from app.core.db import SessionLocal

    async with SessionLocal() as s:
        for host_id, address, port, pairing in rows:
            enc, nonce = encrypt_secret(json.dumps(pairing), aad=_aad(host_id))
            await s.execute(insert(SunshinePairing).values(
                id=host_id, address=address, http_port=port, data_enc=enc, data_nonce=nonce,
            ).on_conflict_do_nothing())
        await s.commit()


async def import_legacy() -> int:
    """1.0.32 以前配對資料在 Gateway 自己的檔案裡：搬進資料庫，存好了才刪掉那個檔案。"""
    hosts = (await _launcher("GET", "/legacy")).get("hosts") or {}
    if hosts:
        await _store([(int(k), str(h["address"]), int(h["port"]), h["pairing"]) for k, h in hosts.items()])
    await _launcher("DELETE", "/legacy")
    return len(hosts)


async def _known(host_id: int) -> dict[str, Any]:
    """啟動器要的內容：位址、埠與配對資料。"""
    from app.core.db import SessionLocal

    if host_id in _drafts:
        address, port = _drafts[host_id]
        return {"address": address, "port": port, "pairing": None}
    for attempt in (1, 2):
        async with SessionLocal() as s:
            row = await s.get(SunshinePairing, host_id)
        if row is not None or attempt == 2:
            break
        await import_legacy()
    if row is None:
        raise GatewayError("sun_not_paired", "the pairing data of this PC is missing")
    if not row.data_enc or not row.data_nonce:
        raise GatewayError("sun_not_paired", "the pairing data of this PC is empty")
    try:
        pairing = json.loads(decrypt_secret(row.data_enc, row.data_nonce, aad=_aad(host_id)))
    except Exception as exc:                          # 金鑰換過：重新配對才有辦法
        raise GatewayError("sun_not_paired", "the pairing data of this PC cannot be decrypted") from exc
    return {"address": row.address, "port": row.http_port, "pairing": pairing}


async def for_relay_node(host_id: int) -> dict[str, Any]:
    """交給轉送節點上的啟動器的內容：這一台 PC 的位址與配對資料。"""
    return await _known(host_id)


async def _pc(host_id: int) -> tuple[str, str]:
    """這台 PC 的 Gateway 行程（沒有就開一個）：(網址, 登入權杖)。"""
    if not installed():
        raise NotInstalled
    got = await _launcher("POST", f"/pc/{host_id}", json=await _known(host_id), timeout=40)
    try:
        return f"http://127.0.0.1:{int(got['port'])}", str(got["session"])
    except (KeyError, TypeError, ValueError) as exc:
        raise GatewayError("sun_gateway_unavailable", "unexpected answer") from exc


@contextlib.asynccontextmanager
async def _held(host_id: int) -> AsyncIterator[None]:
    """長時間使用同一個行程的期間，定時告訴啟動器還在用。"""
    async def touch() -> None:
        while True:
            await asyncio.sleep(_TOUCH_EVERY)
            with contextlib.suppress(GatewayError):
                await _launcher("GET", f"/pc/{host_id}/pairing")

    task = asyncio.create_task(touch())
    try:
        yield
    finally:
        task.cancel()


@contextlib.asynccontextmanager
async def _request(method: str, path: str, host_id: int, *, timeout: float = _API_TIMEOUT,
                   **kw: Any) -> AsyncIterator[aiohttp.ClientResponse]:
    url, token = await _pc(host_id)
    try:
        async with (aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout),
                                          cookie_jar=aiohttp.DummyCookieJar()) as http,
                    http.request(method, f"{url}/api{path}", headers={"Cookie": f"{_COOKIE}={token}"},
                                 allow_redirects=False, **kw) as r):
            if r.status == 403:
                raise GatewayError("sun_not_paired", "the PC does not accept the pairing")
            if r.status == 404:
                raise GatewayError("sun_not_paired", "the gateway does not know this PC")
            if r.status >= 300:
                text = (await r.text(errors="replace"))[:200].strip()
                raise GatewayError("sun_host_unreachable" if r.status == 500 else "sun_gateway_unavailable",
                                   f"HTTP {r.status} {text}".strip())
            yield r
    except (aiohttp.ClientError, TimeoutError, OSError) as exc:
        raise _transport(exc) from exc


async def _json(method: str, path: str, host_id: int, **kw: Any) -> dict[str, Any]:
    async with _request(method, path, host_id, **kw) as r:
        try:
            data = await r.json(content_type=None)
        except ValueError as exc:
            raise GatewayError("sun_gateway_unavailable", "the gateway did not answer with JSON") from exc
    if not isinstance(data, dict):
        raise GatewayError("sun_gateway_unavailable", "unexpected answer")
    return data


async def ping() -> None:
    """啟動器有沒有在跑、密碼對不對、Gateway 程式在這台主機上能不能執行（不連任何 PC）。"""
    if not installed():
        raise NotInstalled
    got = await _launcher("GET", "/health", timeout=30)
    if not got.get("ok"):
        raise GatewayError("sun_gateway_unavailable", str(got.get("problem") or "")[:200])


async def host(host_id: int) -> HostInfo:
    return HostInfo.parse((await _json("GET", "/host", host_id, params={"host_id": str(host_id)})).get("host") or {})


async def host_ids() -> set[int]:
    """有配對資料的 PC（先把舊檔搬進來，才不會漏掉）。"""
    from app.core.db import SessionLocal

    await import_legacy()
    async with SessionLocal() as s:
        return set((await s.execute(select(SunshinePairing.id))).scalars())


async def add_host(address: str, http_port: int) -> HostInfo:
    """準備和一台 PC 配對。配對成功才會存下來。"""
    host_id = secrets.randbelow(2**32 - 1) + 1
    _drafts[host_id] = (address, http_port)
    try:
        info = await host(host_id)
        if not info.online:
            raise GatewayError("sun_host_unreachable", "no answer from Sunshine")
        return info
    except BaseException as exc:
        with contextlib.suppress(GatewayError):
            await delete_host(host_id)
        if isinstance(exc, GatewayError) and exc.code == "sun_not_paired":     # 這時還沒有配對可言，是連不上
            raise GatewayError("sun_host_unreachable", exc.reason) from exc
        raise


async def delete_host(host_id: int) -> None:
    """已經不在也算成功。"""
    from app.core.db import SessionLocal

    _drafts.pop(host_id, None)
    async with SessionLocal() as s:
        await s.execute(delete(SunshinePairing).where(SunshinePairing.id == host_id))
        await s.commit()
    await _launcher("DELETE", f"/pc/{host_id}")


async def _keep_pairing(host_id: int) -> None:
    """配對完成：把 Gateway 剛寫下的配對資料取回來加密保存。"""
    address, port = _drafts[host_id]
    for _ in range(50):
        pairing = (await _launcher("GET", f"/pc/{host_id}/pairing")).get("pairing")
        if pairing:
            await _store([(host_id, address, port, pairing)])
            await _launcher("POST", f"/pc/{host_id}/pairing")          # 之後帶著這份資料來開，不必重啟
            _drafts.pop(host_id, None)
            return
        await asyncio.sleep(0.1)
    raise GatewayError("sun_pair_failed", "the gateway did not store the pairing")


async def apps(host_id: int) -> list[dict[str, Any]]:
    data = await _json("GET", "/apps", host_id, params={"host_id": str(host_id)})
    out = []
    for a in data.get("apps") or []:
        with contextlib.suppress(KeyError, TypeError, ValueError):
            out.append({"app_id": int(a["app_id"]), "name": str(a["title"])[:255]})
    return out


async def cancel(host_id: int) -> bool:
    """結束 PC 上執行中的項目。**呼叫前要先確認那是 jt-ipam 啟動的**：別人的也會被結束。"""
    return bool((await _json("POST", "/host/cancel", host_id, json={"host_id": host_id}, timeout=30)).get("success"))


@contextlib.asynccontextmanager
async def pair(host_id: int, *, timeout: float) -> AsyncIterator[tuple[str, asyncio.Future[HostInfo]]]:
    """開始配對：先得到 PIN，再等 PC 端輸入。等待期間要保持這個請求開著，離開就等於取消。"""
    async with _held(host_id), _request("POST", "/pair", host_id, json={"host_id": host_id}, timeout=timeout) as r:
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
            info = HostInfo.parse(second["Paired"])
            if info.paired:
                await _keep_pairing(host_id)
            return info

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
    held: contextlib.AbstractAsyncContextManager[None] | None = None

    async def close(self) -> None:
        if self.held is not None:
            await self.held.__aexit__(None, None, None)
            self.held = None
        with contextlib.suppress(Exception):
            await asyncio.wait_for(self.ws.close(), 3)
        with contextlib.suppress(Exception):
            await self.http.close()


def stream_request(*, host_id: int, app_id: int, width: int, height: int, fps: int, bitrate_kbps: int,
                   codecs: int, prefer: int) -> dict[str, Any]:
    """要 Gateway 開始一條串流的訊息（轉送節點也用同一份）。"""
    return {"Request": {
        "host_id": host_id, "app_id": app_id, "width": width, "height": height, "fps": fps,
        "bitrate": bitrate_kbps, "hdr": False, "local_audio_play_mode": False,
        # Gateway 不看 preferred_codecs，會在支援的裡面挑最新的（數字最大的）：比選定的新就不要送
        "supported_codecs": codecs & (2 * prefer - 1), "preferred_codecs": prefer}}


async def open_stream(*, host_id: int, app_id: int, width: int, height: int, fps: int, bitrate_kbps: int,
                      codecs: int, prefer: int) -> Stream:
    """啟動串流並等到 Gateway 回覆協商結果。啟動失敗時 Gateway 只會關閉連線，不說原因。"""
    url, token = await _pc(host_id)
    http = aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar())
    try:
        ws = await http.ws_connect(f"{url}/api/host/stream/web_socket", autoping=False, compress=0,
                                   max_msg_size=_WS_MAX, timeout=aiohttp.ClientWSTimeout(ws_close=2),
                                   headers={"Cookie": f"{_COOKIE}={token}"})
        await ws.send_str(json.dumps(stream_request(
            host_id=host_id, app_id=app_id, width=width, height=height, fps=fps, bitrate_kbps=bitrate_kbps,
            codecs=codecs, prefer=prefer)))
        backlog: list[bytes] = []
        async with asyncio.timeout(START_TIMEOUT):
            while True:
                m = await ws.receive()
                if m.type == aiohttp.WSMsgType.TEXT:
                    resp = (_line(m.data.encode()) or {}).get("Response")
                    if isinstance(resp, dict):
                        held = _held(host_id)
                        await held.__aenter__()
                        return Stream(http, ws, resp, backlog, held)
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
