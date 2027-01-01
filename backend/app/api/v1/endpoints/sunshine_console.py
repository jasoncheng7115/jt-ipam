"""Sunshine 遠端桌面的連線：換發票證＋WebSocket（瀏覽器 ↔ 後端 ↔ 本機 Gateway ↔ PC）。

外層格式見 services/sunshine_proto。這裡負責權限、租約、上限、稽核與收尾，影音與操作原樣轉送。

- 票證 30 秒、單次、綁使用者×IP×那一筆預約，放在第一則訊息裡（不放網址）
- 每一條連線三個工作同時跑，任何一個結束就全部結束：影音往瀏覽器、操作往 PC、看守（續租、權限、時限）
- 另外有一個工作量每一段花多久（sunshine_trace），它出錯不影響連線
- **Gateway 的 ping 交給瀏覽器回**：它靠來回時間判斷線路塞不塞，後端代答的話慢線路會累積好幾秒延遲
- 不管怎麼結束，都先把按著的鍵放開；PC 上的程式由 sunshine_sessions.sweep 依設定的時間結束
"""
from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import math
import secrets
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import aiohttp
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import CurrentUser
from app.core.audit import append_audit
from app.core.console_guard import (
    claim_ticket,
    require_console_target,
    revoked_reason,
    ticket_fields,
    watch_console,
)
from app.core.db import SessionLocal, get_session
from app.core.rate_limit import _redis_client, limit_per_ip
from app.core.tickets import take_once
from app.core.ui_error import UiError, ui_detail
from app.models.address import IPAddress
from app.models.sunshine import SunshineHost, SunshineSession
from app.models.user import User
from app.schemas.sunshine import SunshineSessionIn, SunshineSessionTicket
from app.services import relay_consoles, sunshine
from app.services import sunshine_gateway as gw
from app.services import sunshine_proto as proto
from app.services import sunshine_sessions as sessions
from app.services.permission import can_use_sunshine
from app.services.relay_nodes import RelayNodeError
from app.services.sunshine_trace import Trace

router = APIRouter(prefix="/addresses", tags=["sunshine"])
log = logging.getLogger("jt_ipam.sunshine")

TICKET_TTL = 30
START_WAIT = 5.0                     # 第一則訊息要多久內到
BEAT_EVERY = 1.0
TRACE_EVERY = 0.5                    # 「慢在哪一段」的資料多久送一次
LAG_EVERY = 0.05                     # 量伺服器自己有沒有排不到 CPU
CHECK_EVERY = 2                      # 每幾次續租重查一次權限
SILENT_AFTER = 15.0                  # 瀏覽器這麼久沒有任何訊息就當它不在了（正常時每秒都會回 Gateway 的 ping）
DB_LOST_AFTER = 15.0                 # 續租失敗這麼久就放手：別的行程已經可以把這條當成斷線
NOTICE_BEFORE = 60
_TEXT_MAX = 4096
_STAT_KEYS = ("fps", "decode_ms", "delay_ms", "dropped", "kbps")


# ── 票證 ──

def ticket_key(ticket: str) -> str:
    """Redis 裡只放票證的雜湊。"""
    return "sun:tk:" + hashlib.sha256(ticket.encode()).hexdigest()


@router.post("/{address_id}/sunshine/sessions", response_model=SunshineSessionTicket, status_code=201)
async def create_session(address_id: uuid.UUID, payload: SunshineSessionIn, user: CurrentUser, request: Request,
                         response: Response,
                         session: Annotated[AsyncSession, Depends(get_session)]) -> SunshineSessionTicket:
    """換發 30 秒、單次有效的票證。同一個 request_id 重送不會多開一條。"""
    await limit_per_ip(request, name="sunshine")
    ip = await session.get(IPAddress, address_id)
    if ip is None:
        raise HTTPException(404, detail="Address not found")
    if not await can_use_sunshine(session, user=user, ip=ip):
        raise HTTPException(403, detail=ui_detail("sun_not_permitted", "沒有這台 PC 的遠端桌面權限"))
    await require_console_target(sunshine.address_of(ip))
    try:
        row = await sessions.reserve(session, user=user, ip=ip, profile=payload.profile, request_id=payload.request_id)
    except sessions.SessionError as exc:
        await session.commit()                            # IP 改號時的凍結要留下來
        raise HTTPException(409, detail=ui_detail(exc.code or "", str(exc), **exc.params)) from exc
    host = await sunshine.host_for(session, ip.id)
    limits = sunshine.limits_of(host, await sunshine.load_settings(session)) if host else {}
    host_os = ip.os_family
    try:
        relay = await relay_consoles.offer_sunshine(session, ip=ip, user=user, session_id=row.id, request=request)
    except RelayNodeError as exc:                         # 負責的節點都不能用，而且設定成拒絕
        raise HTTPException(409, detail=ui_detail(exc.code or "", str(exc), **exc.params)) from exc
    await session.commit()
    response.headers["Cache-Control"] = "no-store"
    out = SunshineSessionTicket(
        session_id=row.id, ticket=secrets.token_urlsafe(32), expires_at=datetime.now(UTC) + timedelta(seconds=TICKET_TTL),
        ws_path=f"/api/v1/addresses/{ip.id}/sunshine/ws?session={row.id}", limits=limits,
        host_os=host_os if host_os != "unknown" else None)
    if relay is not None:                                 # 票證是發給那個節點的，這裡的 WebSocket 不收
        return out.model_copy(update={"ticket": relay["ticket"], "relay": relay["relay"], "ws_path": ""})
    data = json.dumps({"user_id": str(user.id), "ip_id": str(ip.id), **ticket_fields(request),
                       "session_id": str(row.id)})
    await _redis_client().set(ticket_key(out.ticket), data, ex=TICKET_TTL)
    return out


# ── 結束的方式 ──

class _Ended(Exception):
    """正常結束。`reason` 記在紀錄裡，`shown` 是給瀏覽器的。"""

    def __init__(self, reason: str, shown: str, *, resumable: bool = False) -> None:
        super().__init__(reason)
        self.reason, self.shown, self.resumable = reason, shown, resumable


class _Lost(Exception):
    """不必（或沒辦法）跟瀏覽器說明，直接關閉；播放器會自己重連。"""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(reason)
        self.reason, self.detail = reason, detail


def _stopped(stop: sessions.Stop) -> Exception:
    reason, shown, resumable = sessions.stop_answer(stop)
    return _Ended(reason, shown, resumable=resumable) if shown else _Lost(reason)


def clean_stats(obj: dict[str, Any]) -> dict[str, float]:
    """播放器回報的摘要：只收認得的數字。"""
    out: dict[str, float] = {}
    for k in _STAT_KEYS:
        v = obj.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and 0 <= v <= 1_000_000:
            out[k] = round(v, 1)
    return out


@dataclass
class _Link:
    """一條連線。"""

    ws: WebSocket
    start: proto.Start
    row: SunshineSession
    ticket: dict[str, Any]
    limits: dict[str, int]
    settings: sunshine.Settings
    opened: datetime
    up: gw.Stream | None = None
    stream: dict[str, Any] = field(default_factory=dict)
    heard: float = 0.0                                    # 最後一次收到瀏覽器的任何訊息
    active: float = 0.0                                   # 最後一次使用者操作
    filter: proto.ClientFilter = field(default_factory=proto.ClientFilter)
    trace: Trace | None = None                            # 串流開始之後才有

    async def say(self, **obj: Any) -> None:
        await self.ws.send_text(json.dumps(obj, ensure_ascii=False))

    # ── PC → 瀏覽器 ──
    async def play(self) -> None:
        row = self.row
        await self.say(t="stage", stage="gateway")
        await sessions.prepare(row.id)
        await self.say(t="stage", stage="host")
        s = proto.apply_limits(self.start, **self.limits)
        up = await gw.open_stream(host_id=row.gateway_host_id, app_id=row.app_id, width=s.width, height=s.height,
                                  fps=s.fps, bitrate_kbps=s.bitrate_kbps, codecs=s.codecs, prefer=s.prefer)
        self.up = up
        try:
            codec, audio = proto.negotiated(up.response)
        except proto.ProtocolError as exc:
            raise gw.GatewayError("sun_start_failed", str(exc)) from exc
        self.stream = {"codec": codec, "width": s.width, "height": s.height, "fps": s.fps,
                       "bitrate_kbps": s.bitrate_kbps}
        await sessions.record(row.id, status="active", stream=self.stream)
        self.heard = self.active = time.monotonic()
        await self.say(t="ready", **self.stream, audio=audio, app=row.app_name, end_mode=row.end_mode,
                       keep_seconds=row.keep_seconds)
        for data in up.backlog:
            await self.ws.send_bytes(data)
        up.backlog.clear()
        self.trace = trace = Trace(time.monotonic())
        while True:
            m = await up.ws.receive()
            if m.type == aiohttp.WSMsgType.BINARY:
                trace.received(m.data, time.monotonic())
                await self.ws.send_bytes(m.data)
                trace.sent(time.monotonic())
            elif m.type == aiohttp.WSMsgType.PING:
                trace.probe_out(bytes(m.data), time.monotonic())
                await self.ws.send_bytes(bytes([proto.CH_PROBE]) + bytes(m.data))
            elif m.type == aiohttp.WSMsgType.TEXT:
                await self._gateway_text(m.data)
            elif m.type == aiohttp.WSMsgType.CLOSE:
                raise _Ended("host_closed", "host_closed")
            elif m.type != aiohttp.WSMsgType.PONG:
                raise gw.GatewayError("sun_gateway_unavailable", "the gateway connection was lost")

    async def _gateway_text(self, raw: str) -> None:
        with contextlib.suppress(ValueError, KeyError, TypeError):
            rtt = json.loads(raw)["Stats"]["RelayRtt"]
            await self.say(t="rtt", ms=round(float(rtt["rtt_ms"]), 1), var_ms=round(float(rtt["rtt_variance_ms"]), 1))

    # ── 瀏覽器 → PC ──
    async def obey(self) -> None:
        last_stats = 0.0
        while True:
            msg = await self.ws.receive()
            if msg["type"] == "websocket.disconnect":
                raise _Lost("browser_gone")
            self.heard = time.monotonic()
            raw = msg.get("bytes")
            if raw is not None:
                if self.up is None or not self.stream:
                    continue                              # 還沒開始，丟掉
                kind, touched = self.filter.check(raw)
                if touched:
                    self.active = self.heard
                # 上游剛好斷掉時由 play() 說明原因，這裡不搶
                with contextlib.suppress(OSError, aiohttp.ClientError):
                    if kind == "probe":
                        if self.trace is not None:
                            self.trace.probe_back(bytes(raw[1:]), time.monotonic())
                        await self.up.ws.pong(raw[1:])
                    else:
                        await self.up.ws.send_bytes(raw)
                continue
            text = msg.get("text") or ""
            if len(text) > _TEXT_MAX:
                raise proto.ProtocolError("text too long")
            try:
                obj = json.loads(text)
            except ValueError as exc:
                raise proto.ProtocolError("text") from exc
            t = obj.get("t") if isinstance(obj, dict) else None
            if t == "leave":
                raise _Ended("left", "user", resumable=True)
            if t == "quit":
                raise _Ended("user_quit", "user")
            if t == "first_frame" and self.stream and "first_frame_ms" not in self.stream:
                ms = obj.get("ms")
                if isinstance(ms, (int, float)) and not isinstance(ms, bool) and 0 <= ms <= 600_000:
                    self.stream = {**self.stream, "first_frame_ms": round(ms)}
                    await self._save(stream=self.stream)
            elif t == "stats" and self.heard - last_stats > 5:
                last_stats = self.heard
                await self._save(stats=clean_stats(obj))

    async def _save(self, **values: Any) -> None:
        try:
            await sessions.record(self.row.id, **values)
        except Exception as exc:                          # 統計存不進去不影響連線
            log.warning("sunshine: could not store statistics: %s", type(exc).__name__)

    # ── 慢在哪一段 ──
    async def measure(self) -> None:
        """定時送出量測結果；順便看自己的計時器晚了多少，那就是伺服器排不到 CPU 的時間。"""
        due = time.monotonic() + TRACE_EVERY
        while True:
            before = time.monotonic()
            await asyncio.sleep(LAG_EVERY)
            now = time.monotonic()
            if self.trace is None:
                due = now + TRACE_EVERY
                continue
            self.trace.lagged((now - before - LAG_EVERY) * 1000)
            if now >= due:
                due = now + TRACE_EVERY
                await self.say(**self.trace.take(now))

    # ── 看守 ──
    async def guard(self) -> None:
        begun = ok = time.monotonic()
        idle, longest = self.settings.idle_minutes * 60, self.settings.max_minutes * 60
        told_idle = told_max = False
        n = 0
        while True:
            await asyncio.sleep(BEAT_EVERY)
            n += 1
            now = time.monotonic()
            try:
                stop = await sessions.beat(self.row.id)
                gone = await revoked_reason("sunshine", self.ticket["user_id"], self.ticket["ip_id"],
                                            self.ticket.get("sid"), self.opened) if n % CHECK_EVERY == 0 else None
                ok = now
            except Exception as exc:
                log.warning("sunshine: lease renewal failed: %s", type(exc).__name__)
                if now - ok > DB_LOST_AFTER:
                    raise _Lost("lost", "database") from exc
                continue
            if stop is not None:
                raise _stopped(stop)
            if gone is not None:
                raise _Ended("revoked", "revoked")
            if now - begun > longest:
                raise _Ended("max_time", "expired", resumable=True)
            if not told_max and now - begun > longest - NOTICE_BEFORE:
                told_max = True
                await self.say(t="notice", code="sun_max_soon", params={"seconds": NOTICE_BEFORE})
            if not self.stream:
                continue                                  # 還在啟動，由各步驟自己的逾時管
            if now - self.heard > SILENT_AFTER:
                raise _Lost("browser_gone", "silent")
            quiet = now - self.active
            if quiet > idle:
                raise _Ended("idle", "idle", resumable=True)
            if quiet < idle - NOTICE_BEFORE:
                told_idle = False
            elif not told_idle:
                told_idle = True
                await self.say(t="notice", code="sun_idle_soon", params={"seconds": NOTICE_BEFORE})

    async def run(self) -> None:
        """跑到結束為止；一定以例外結束，例外就是原因。"""
        self.heard = self.active = time.monotonic()
        tasks = [asyncio.create_task(c) for c in (self.guard(), self.obey(), self.play())]
        measure = asyncio.create_task(self.measure())     # 只是量測：它結束或出錯都不影響連線
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            # 同時結束時看守說的優先，其次是使用者自己按的
            await next(t for t in tasks if t in done)
        finally:
            for t in (*tasks, measure):
                t.cancel()
            await asyncio.gather(*tasks, measure, return_exceptions=True)
            await self._let_go()

    async def _let_go(self) -> None:
        """放開按著的鍵再關掉串流。"""
        if self.up is None:
            return
        with contextlib.suppress(Exception):
            async with asyncio.timeout(2):
                for data in self.filter.release_all():
                    await self.up.ws.send_bytes(data)
        await self.up.close()


# ── WebSocket ──

async def _audit(row: SunshineSession, action: str, ws: WebSocket, **diff: Any) -> None:
    try:
        async with SessionLocal() as s:
            await append_audit(
                s, actor_user_id=str(row.user_id), actor_ip=ws.client.host if ws.client else None,
                actor_user_agent=(ws.headers.get("user-agent") or "")[:300] or None, object_type="ip",
                object_id=str(row.address_id), action=action, request_id=None,
                diff={"session_id": str(row.id), "address": row.address, "host_name": row.host_name,
                      "app": row.app_name, **diff})
            await s.commit()
    except Exception:
        log.exception("sunshine: audit failed (%s)", action)


async def _fail(ws: WebSocket, code: str, detail: str = "", *, close: int = 1000, **params: Any) -> None:
    with contextlib.suppress(Exception):
        async with asyncio.timeout(3):
            await ws.send_text(json.dumps({"t": "error", "code": code, "params": params, "detail": detail},
                                          ensure_ascii=False))
    await _shut(ws, close)


async def _shut(ws: WebSocket, code: int = 1000) -> None:
    with contextlib.suppress(Exception):
        async with asyncio.timeout(3):
            await ws.close(code=code)


async def _redeem(ticket: str, address_id: uuid.UUID, session_id: uuid.UUID) -> dict[str, Any] | None:
    raw = await take_once(_redis_client(), ticket_key(ticket))
    if not raw:
        return None
    data = json.loads(raw)
    if data.get("ip_id") != str(address_id) or data.get("session_id") != str(session_id):
        return None
    return dict(data) if await claim_ticket(raw) else None


async def busy_params(exc: sessions.SessionError, user_id: str, address_id: uuid.UUID) -> dict[str, Any]:
    """是誰在用，只告訴能管理這台的人。"""
    params = dict(exc.params)
    if "user" in params:
        async with SessionLocal() as s:
            user, ip = await s.get(User, uuid.UUID(user_id)), await s.get(IPAddress, address_id)
            if user is None or ip is None or not await sunshine.can_manage(s, user=user, ip=ip):
                del params["user"]
    return params


@router.websocket("/{address_id}/sunshine/ws")
@watch_console("sunshine")
async def sunshine_ws(websocket: WebSocket, address_id: uuid.UUID, session: uuid.UUID) -> None:
    await websocket.accept()                              # 先接受再驗：失敗時瀏覽器才收得到錯誤代碼
    opened = datetime.now(UTC)
    try:
        first = await asyncio.wait_for(websocket.receive(), START_WAIT)
        if first["type"] == "websocket.disconnect":
            return
        text = first.get("text") or ""
        start = proto.parse_start(text if len(text) <= _TEXT_MAX else "")
    except TimeoutError:
        await _shut(websocket, 4408)
        return
    except proto.ProtocolError as exc:
        await _fail(websocket, "sun_protocol", str(exc))
        return
    ticket = await _redeem(start.ticket, address_id, session)
    if ticket is None:
        await _fail(websocket, "sun_ticket_invalid", close=4401)
        return
    if await revoked_reason("sunshine", ticket["user_id"], ticket["ip_id"], ticket.get("sid"), opened):
        await _fail(websocket, "sun_not_permitted", close=4403)
        return

    with contextlib.suppress(Exception):
        await websocket.send_text(json.dumps({"t": "stage", "stage": "check"}))
    try:
        row = await sessions.claim(session, uuid.UUID(ticket["user_id"]))
    except sessions.SessionError as exc:
        async with SessionLocal() as s:
            seen = await s.get(SunshineSession, session)
        if seen is not None and exc.code != "sun_ticket_invalid":
            await _audit(seen, "sunshine.session_failed", websocket, error=exc.code)
        await _fail(websocket, exc.code or "", **await busy_params(exc, ticket["user_id"], address_id))
        return
    await _connected(websocket, start, row, ticket, opened)


async def _connected(websocket: WebSocket, start: proto.Start, row: SunshineSession, ticket: dict[str, Any],
                     opened: datetime) -> None:
    """已經佔用 PC：從這裡開始，不管怎麼離開都要交還。"""
    reason, failed, detail = "lost", False, ""
    link: _Link | None = None
    began = time.monotonic()
    try:
        async with SessionLocal() as s:
            host = await s.get(SunshineHost, row.host_id) if row.host_id else None
            settings = await sunshine.load_settings(s)
        if host is None:
            raise sessions.SessionError("sun_not_permitted")
        link = _Link(ws=websocket, start=start, row=row, ticket=ticket, settings=settings, opened=opened,
                     limits={f"max_{k}": v for k, v in sunshine.limits_of(host, settings).items()})
        await _audit(row, "sunshine.session_start", websocket)
        await link.run()
    except _Ended as exc:
        reason = exc.reason
        with contextlib.suppress(Exception):
            async with asyncio.timeout(3):
                await link.say(t="ended", reason=exc.shown, resumable=exc.resumable)  # type: ignore[union-attr]
        await _shut(websocket, 4403 if exc.shown == "revoked" else 1000)
    except _Lost as exc:
        reason, detail = exc.reason, exc.detail
        await _shut(websocket, 1011)
    except proto.ProtocolError as exc:
        reason, failed, detail = "protocol", True, str(exc)
        await _fail(websocket, "sun_protocol", detail)
    except UiError as exc:                                # SessionError／GatewayError
        started = bool(link and link.stream)
        reason = "gateway_lost" if started else (exc.code or "sun_start_failed")
        failed = not started
        params = dict(exc.params)
        detail = str(params.pop("reason", "") or params.pop("detail", "") or "")
        if isinstance(exc, sessions.SessionError):
            params = await busy_params(sessions.SessionError(exc.code or "", **params), ticket["user_id"],
                                        uuid.UUID(ticket["ip_id"]))
        await _fail(websocket, exc.code or "sun_start_failed", detail, **params)
    except asyncio.CancelledError:                        # console_guard 發現權限沒了，或行程要關
        with contextlib.suppress(Exception):
            if await revoked_reason("sunshine", ticket["user_id"], ticket["ip_id"], ticket.get("sid"), opened):
                reason = "revoked"
        raise
    except WebSocketDisconnect:                           # 送的時候才發現瀏覽器斷了
        reason = "browser_gone"
    except Exception as exc:
        reason, failed, detail = "error", True, type(exc).__name__
        log.exception("sunshine: session failed")
        await _shut(websocket, 1011)
    finally:
        for attempt in range(3):
            try:
                await sessions.finish(row.id, reason, failed=failed)
                break
            except Exception as exc:                      # 存不進去也沒關係：心跳停了 15 秒後會被收掉
                log.warning("sunshine: could not close the session (%s): %s", attempt, type(exc).__name__)
                await asyncio.sleep(0.5)
        await _audit(row, "sunshine.session_failed" if failed else "sunshine.session_end", websocket,
                     reason=reason, detail=detail or None,
                     duration_seconds=round(time.monotonic() - began),
                     **{k: v for k, v in (link.stream if link else {}).items() if k != "first_frame_ms"})
