"""經由轉送節點的 RDP、VNC、Sunshine：票證裡放什麼、節點來兌換時給它什麼。

權限、目標與帳密都在這裡決定，節點只拿到這一次連線要的東西。使用者自己打的密碼不會送來這裡
（瀏覽器交給節點、節點直接交給它本機的 guacd）；存在金庫的密碼由這裡解開後交給節點。

Sunshine 只有影音與操作經過節點。取得 PC 的使用權、確認 PC 的狀態、結束 PC 上的程式都還是這裡做，
所以 jt-ipam 主機也要連得到那台 PC（配對本來就是從這裡做的）。
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import append_audit
from app.core.console_guard import console_target_blocked, revoked_reason
from app.core.ui_error import UiError
from app.models.address import IPAddress
from app.models.relay_node import RelayNode, RelaySession
from app.models.sunshine import LIVE_STATUSES, SunshineHost, SunshineSession
from app.models.user import User
from app.services import console_engine, console_route, sunshine
from app.services import relay_nodes as nodes
from app.services import sunshine_gateway as gw
from app.services import sunshine_proto as proto
from app.services.console_credentials import load_saved

_DEFAULT_PORTS = {"rdp": 3389, "vnc": 5900}
_FIRST_FRAME = {"rdp": 45.0, "vnc": 30.0}
_MAX_DIM = 2560


async def offer(session: AsyncSession, *, kind: str, ip: IPAddress, user: User, request: Any,
                **extra: str) -> dict[str, Any] | None:
    """這次連線要不要走節點；要的話回 `{relay, ticket}`。只有引擎是 guacd、而且直連的目標才走。"""
    from app.core.console_guard import ticket_fields

    if kind != "sunshine" and await console_engine.configured(session, kind) != "guacd":
        return None
    try:
        direct = isinstance(await console_route.resolve_route(session, ip), console_route.Direct)
    except console_route.JumpHostError:               # 跳板停用等：由原本的路徑說明原因
        direct = False
    node = await nodes.pick(session, kind=kind, ip=ip) if direct else None
    if node is None:
        return None
    ticket = await nodes.issue_ticket(node, kind=kind, user_id=str(user.id), ip_id=str(ip.id),
                                      origin=request.headers.get("origin"), **{**ticket_fields(request), **extra})
    return {"ticket": ticket, "ttl": nodes.TICKET_TTL, "relay": {"url": nodes.ws_url(node, kind), "name": node.name}}


async def offer_sunshine(session: AsyncSession, *, ip: IPAddress, user: User, session_id: uuid.UUID,
                         request: Any) -> dict[str, Any] | None:
    return await offer(session, kind="sunshine", ip=ip, user=user, request=request, session_id=str(session_id))


async def redeem(session: AsyncSession, node: RelayNode, *, kind: str, ticket: str, origin: str | None,
                 client_ip: str | None, user_agent: str | None,
                 config: dict[str, Any]) -> tuple[RelaySession, dict[str, Any]]:
    """兌換票證 →（連線紀錄, 節點要的內容）。任何一項不對都丟 RelayNodeError。"""
    from app.api.v1.endpoints.rdp_console import guacd_rdp_params
    from app.api.v1.endpoints.vnc_console import guacd_vnc_params
    from app.services import guacd as guac
    from app.services.system_config import get_rdp_clipboard_paste

    data = await nodes.take_ticket(node, ticket, kind)
    if data is None or (data.get("origin") and data["origin"] != origin):
        raise nodes.RelayNodeError("the ticket is not valid", code="relay_ticket_invalid")
    user = await session.get(User, uuid.UUID(data["user_id"]))
    ip = await session.get(IPAddress, uuid.UUID(data["ip_id"]))
    if user is None or ip is None or await revoked_reason(kind, user.id, ip.id, data.get("sid")):
        raise nodes.RelayNodeError("no permission", code=f"console_{kind}_forbidden")
    host = str(ip.ip).split("/")[0]
    if await console_target_blocked(host):
        raise nodes.RelayNodeError("this address cannot be opened", code="console_target_blocked")
    port = console_route.config_port(config, _DEFAULT_PORTS[kind])
    if port is None:
        raise nodes.RelayNodeError("bad port", code="console_bad_port")

    username = str(config.get("username") or "").strip()[:128]
    domain = str(config.get("domain") or "").strip()[:128]
    password, credential_id = "", None
    if config.get("credential_id"):
        saved = await load_saved(session, config["credential_id"], user_id=user.id, protocol=kind, address_id=ip.id)
        username, domain, password, credential_id = saved.username, saved.domain, saved.password, saved.id
    if kind == "rdp":
        if not username:
            raise nodes.RelayNodeError("a user name is required", code="console_no_username")
        params = guacd_rdp_params(host, port, username, password, domain, paste=await get_rdp_clipboard_paste(session))
        width = max(640, min(_MAX_DIM, _whole(config.get("width"), 1280)))
        height = max(480, min(_MAX_DIM, _whole(config.get("height"), 800)))
    else:
        params = guacd_vnc_params(host, port, username, password)
        width, height = 1024, 768
    row = await nodes.open_session(
        session, node, kind=kind, user=user, ip=ip, address=host, login_session=data.get("sid"), client_ip=client_ip,
        detail={"port": port, "username": username or None, "engine": "guacd",
                **({"domain": domain or None, "size": f"{width}x{height}"} if kind == "rdp" else {}),
                "credential_id": str(credential_id) if credential_id else None,
                "user_agent": (user_agent or "")[:300] or None})
    return row, {
        "session_id": str(row.id), "protocol": kind, "host": host, "port": port, "params": params,
        # 沒有用金庫裡的帳密：密碼在節點手上（使用者剛打的），由節點自己填
        "password_from_browser": credential_id is None,
        "width": width, "height": height, "dpi": guac.client_dpi(config.get("dpi")),
        "timezone": guac.client_timezone(config.get("timezone")), "first_frame_seconds": _FIRST_FRAME[kind],
        "client_opcodes": sorted(guac.ALLOWED_CLIENT_OPCODES), "status_codes": guac.STATUS_CODES,
    }


# ── Sunshine ──

#: 節點回報的協商結果只收這些；編碼是文字，其他是數字
_STREAM_INTS = {"width": 8192, "height": 8192, "fps": 240, "bitrate_kbps": 500_000, "first_frame_ms": 600_000}


async def redeem_sunshine(session: AsyncSession, node: RelayNode, *, ticket: str, origin: str | None,
                          client_ip: str | None, user_agent: str | None, start: dict[str, Any]) -> dict[str, Any]:
    """取得 PC 的使用權、確認 PC 的狀態，回傳節點開始串流要的內容。失敗丟 UiError，而且已經交還使用權。"""
    from app.api.v1.endpoints.sunshine_console import busy_params
    from app.services import sunshine_sessions as sessions

    data = await nodes.take_ticket(node, ticket, "sunshine")
    if data is None or (data.get("origin") and data["origin"] != origin):
        raise nodes.RelayNodeError("the ticket is not valid", code="sun_ticket_invalid")
    try:
        want = proto.parse_start(json.dumps({**start, "t": "start", "ticket": "-"}))
    except proto.ProtocolError as exc:
        raise nodes.RelayNodeError(str(exc), code="sun_protocol") from exc
    if await revoked_reason("sunshine", data["user_id"], data["ip_id"], data.get("sid")):
        raise nodes.RelayNodeError("no permission", code="sun_not_permitted")
    session_id, ip_id = uuid.UUID(data["session_id"]), uuid.UUID(data["ip_id"])
    node_id, node_name = node.id, node.name
    user = await session.get(User, uuid.UUID(data["user_id"]))
    ip = await session.get(IPAddress, ip_id)
    if user is None or ip is None:
        raise nodes.RelayNodeError("no permission", code="sun_not_permitted")
    who = {"actor_user_id": str(user.id), "actor_ip": (client_ip or "")[:64] or None,
           "actor_user_agent": (user_agent or "")[:300] or None}
    await session.commit()                                # 下面要等 PC，不可以抓著連線與列鎖

    async def note(action: str, **diff: Any) -> None:
        row = await session.get(SunshineSession, session_id)
        if row is not None:
            await append_audit(session, object_type="ip", object_id=str(ip_id), action=f"sunshine.{action}",
                               request_id=None, diff={**_about(row), "relay_node": node_name, **diff}, **who)
        await session.commit()

    claimed = False
    try:
        row = await sessions.claim(session_id, uuid.UUID(data["user_id"]))
        claimed = True
        await note("session_start")
        renewing = asyncio.create_task(_renew(session_id))    # 等 PC 回答的期間也要續租
        try:
            await sessions.prepare(session_id)
            pc = await gw.for_relay_node(row.gateway_host_id)
        finally:
            renewing.cancel()
        host = await session.get(SunshineHost, row.host_id, populate_existing=True) if row.host_id else None
        if host is None:
            raise sessions.SessionError("sun_not_permitted")
        address = str(pc["address"])
        if await console_target_blocked(address):
            raise nodes.RelayNodeError("this address cannot be opened", code="console_target_blocked")
        settings = await sunshine.load_settings(session)
        s = proto.apply_limits(want, **{f"max_{k}": v for k, v in sunshine.limits_of(host, settings).items()})
        current = await session.get(RelayNode, node_id, populate_existing=True)
        if current is None:
            raise nodes.RelayNodeError("the relay node is gone", code="relay_ticket_invalid")
        relay = await nodes.open_session(
            session, current, kind="sunshine", user=user, ip=ip, address=row.address, login_session=data.get("sid"),
            client_ip=client_ip, sunshine_session_id=session_id,
            detail={"app": row.app_name, "host_name": row.host_name, "user_agent": who["actor_user_agent"]})
        await session.commit()
    except BaseException as exc:
        await session.rollback()
        code = exc.code if isinstance(exc, UiError) else "error"
        if claimed:
            await sessions.finish(session_id, code or "error", failed=True)
        if code != "sun_ticket_invalid":
            await note("session_failed", reason=code)
        if isinstance(exc, sessions.SessionError):
            raise sessions.SessionError(exc.code or "", **await busy_params(exc, data["user_id"], ip_id)) from exc
        raise
    return {
        "session_id": str(relay.id), "host_id": row.gateway_host_id, "pc": pc,
        "request": gw.stream_request(host_id=row.gateway_host_id, app_id=row.app_id, width=s.width, height=s.height,
                                     fps=s.fps, bitrate_kbps=s.bitrate_kbps, codecs=s.codecs, prefer=s.prefer),
        "stream": {"width": s.width, "height": s.height, "fps": s.fps, "bitrate_kbps": s.bitrate_kbps},
        "ready": {"app": row.app_name, "end_mode": row.end_mode, "keep_seconds": row.keep_seconds},
        "idle_seconds": settings.idle_minutes * 60, "max_seconds": settings.max_minutes * 60,
    }


async def _renew(session_id: uuid.UUID) -> None:
    from app.services import sunshine_sessions as sessions
    while True:
        await asyncio.sleep(2)
        with contextlib.suppress(Exception):
            await sessions.beat(session_id)


def _about(row: SunshineSession) -> dict[str, Any]:
    return {"session_id": str(row.id), "address": row.address, "host_name": row.host_name, "app": row.app_name}


def _stream(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict) or raw.get("codec") not in proto.CODECS:
        return None
    return {"codec": raw["codec"], **{k: raw[k] for k, top in _STREAM_INTS.items()
                                      if isinstance(raw.get(k), int) and not isinstance(raw[k], bool) and 0 <= raw[k] <= top}}


async def sunshine_beat(session: AsyncSession, row: RelaySession, got: dict[str, Any]) -> nodes.Stop | None:
    """節點回報的一條 Sunshine 連線：續租、記下協商結果與統計，回傳有沒有人要它停。"""
    from app.api.v1.endpoints.sunshine_console import clean_stats
    from app.services import sunshine_sessions as sessions

    sun = await session.get(SunshineSession, row.sunshine_session_id, with_for_update=True, populate_existing=True) \
        if row.sunshine_session_id else None
    if sun is None or sun.status not in LIVE_STATUSES:
        return nodes.Stop(str(row.id), "lost")
    sun.heartbeat_at = datetime.now(UTC)
    if row.status == "active":
        sun.status = "active"
    sun.stream = _stream(got.get("stream")) or sun.stream
    if isinstance(got.get("stats"), dict) and (stats := clean_stats(got["stats"])):
        sun.stats = stats
    if sun.stop_reason:
        stop = sessions.Stop(sun.stop_reason, sun.stop_quit)
    elif row.stop_reason:
        # 管理員在轉送節點頁按的是 admin；節點移除時讓播放器自己換一台；其他都是權限不在了
        kept = row.stop_reason if row.stop_reason in ("admin", "removed") else "revoked"
        stop = sessions.Stop("lost" if row.stop_reason == "node_deleted" else kept, False)
    else:
        return None
    reason, shown, resumable = sessions.stop_answer(stop)
    return nodes.Stop(str(row.id), reason, shown, resumable)


async def sunshine_closed(session: AsyncSession, row: RelaySession, reason: str, *, failed: bool,
                          stats: dict[str, Any] | None) -> None:
    """經由節點的 Sunshine 連線結束：交還 PC、寫稽核。PC 上的程式照設定由 sunshine_sessions.sweep 結束。"""
    from app.services import sunshine_sessions as sessions

    sun = await sessions.finish_in(session, row.sunshine_session_id, reason[:32], failed=failed) \
        if row.sunshine_session_id else None
    diff = {k: v for k, v in ((sun.stream if sun else None) or {}).items() if k != "first_frame_ms"}
    seconds = round(((row.ended_at or datetime.now(UTC)) - row.started_at).total_seconds())
    await append_audit(
        session, actor_user_id=str(row.user_id) if row.user_id else None, actor_ip=row.client_ip,
        actor_user_agent=(row.detail or {}).get("user_agent"), object_type="ip",
        object_id=str(row.address_id) if row.address_id else None,
        action="sunshine.session_failed" if failed else "sunshine.session_end", request_id=None,
        diff={**(_about(sun) if sun else {"address": row.address}), "relay_node": row.node_name, "reason": reason,
              "duration_seconds": seconds, **diff, **({"stats": stats} if stats else {})})


def _whole(value: Any, default: int) -> int:
    try:
        return int(value or default)
    except (TypeError, ValueError):
        return default
