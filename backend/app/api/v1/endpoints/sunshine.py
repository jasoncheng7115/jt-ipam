"""Sunshine 遠端桌面：設定、配對、連線管理。開始連線與串流在 sunshine_console.py。

- 全站設定（開關、同時幾路、閒置與最長時間）：系統管理員
- 每台 PC 的設定、檢查、配對、可以連的人：系統管理員或對那個子網路有管理權的人
- 連線列表：自己的；能管理的人另外看得到範圍內的全部，可以強制結束
"""
from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import PlainTextResponse
from sqlalchemy import ColumnElement, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import CurrentUser, require_admin
from app.core.audit import append_audit
from app.core.console_guard import require_console_target
from app.core.db import get_session
from app.core.rate_limit import _redis_client, limit_per_ip
from app.core.sqlin import in_values
from app.core.ui_error import ui_detail
from app.models.address import IPAddress
from app.models.sunshine import LIVE_STATUSES, SunshineGrant, SunshineHost, SunshineSession
from app.models.user import Group, User
from app.schemas.base import Paginated
from app.schemas.sunshine import (
    SunshineBusy,
    SunshineConfig,
    SunshineGatewayState,
    SunshineHostRead,
    SunshineHostUpdate,
    SunshinePairingRead,
    SunshinePairingStarted,
    SunshinePrincipal,
    SunshinePrincipals,
    SunshineSessionRead,
    SunshineSettings,
    SunshineSettingsRead,
)
from app.services import sunshine
from app.services import sunshine_gateway as gw
from app.services.permission import (
    can_use_sunshine,
    get_object_permission,
    has_permission,
    visible_ids,
)

router = APIRouter(tags=["sunshine"])

#: 在 Linux 的 PC 上執行的設定腳本（KDE 不再每次問要不要分享畫面、卡住時自動重啟…）
PC_SETUP = Path(__file__).resolve().parents[5] / "agent" / "jt-ipam-sunshine-pc-setup.sh"

Session = Annotated[AsyncSession, Depends(get_session)]

#: 給人看的退路文字（畫面用 errors.<code> 翻譯）
_MESSAGES = {
    "sun_not_permitted": "沒有權限，或這個 IP 沒有開啟 Sunshine 遠端桌面",
    "sun_not_paired": "這台 PC 還沒配對，或配對已經失效",
    "sun_host_unreachable": "連不上這台 PC 的 Sunshine",
    "sun_not_running": "這台 PC 有回應，但 Sunshine 沒有在執行",
    "sun_gateway_unavailable": "Sunshine Gateway 沒有回應",
    "sun_pair_running": "這台 PC 已經有一個進行中的配對",
    "sun_pair_failed": "配對沒有成功",
}


def _error(status: int, code: str | None, **params: Any) -> HTTPException:
    return HTTPException(status, detail=ui_detail(code or "", _MESSAGES.get(code or "", code or ""), **params))


def _gateway_error(exc: gw.GatewayError) -> HTTPException:
    return _error(409 if exc.code == "sun_pair_running" else 502, exc.code, reason=exc.reason)


async def _audit(session: AsyncSession, user: User, request: Request, action: str, diff: dict[str, Any], *,
                 ip: IPAddress | None = None, address_id: uuid.UUID | None = None) -> None:
    target = ip.id if ip is not None else address_id
    await append_audit(
        session, actor_user_id=str(user.id), object_type="ip" if target else "system_setting",
        object_id=str(target) if target else None, action=action, diff=diff,
        actor_ip=request.client.host if request.client else None, actor_user_agent=request.headers.get("user-agent"),
        request_id=getattr(request.state, "request_id", None))


async def _readable(session: AsyncSession, user: User, address_id: uuid.UUID) -> IPAddress:
    ip = await session.get(IPAddress, address_id)
    if ip is None or not has_permission(await get_object_permission(
            session, user=user, object_type="subnet", object_id=ip.subnet_id), "read"):
        raise HTTPException(404, detail="Address not found")
    return ip


async def _manageable(session: AsyncSession, user: User, address_id: uuid.UUID) -> IPAddress:
    ip = await _readable(session, user, address_id)
    if not await sunshine.can_manage(session, user=user, ip=ip):
        raise HTTPException(403, detail="Insufficient permission")
    return ip


async def _host_or_404(session: AsyncSession, ip: IPAddress) -> SunshineHost:
    host = await sunshine.host_for(session, ip.id)
    if host is None:
        raise HTTPException(404, detail="Sunshine is not set up on this address")
    return host


# ── 全站設定 ──

async def _settings_read(session: AsyncSession) -> SunshineSettingsRead:
    cfg = await sunshine.load_settings(session)
    state = SunshineGatewayState(installed=gw.installed(), ok=False)
    if state.installed:
        try:
            await gw.ping()
            state.ok = True
        except gw.GatewayError as exc:
            state.detail = exc.reason or None
    hosts = await session.scalar(select(func.count()).select_from(SunshineHost).where(SunshineHost.enabled.is_(True)))
    live = await session.scalar(select(func.count()).select_from(SunshineSession).where(
        SunshineSession.status.in_(LIVE_STATUSES)))
    return SunshineSettingsRead(enabled=cfg.enabled, capacity=cfg.capacity, idle_minutes=cfg.idle_minutes,
                                max_minutes=cfg.max_minutes, max_fps=cfg.max_fps, gateway=state, hosts=int(hosts or 0), live=int(live or 0))


@router.get("/sunshine/settings", response_model=SunshineSettingsRead, dependencies=[Depends(require_admin)])
async def read_settings(session: Session) -> SunshineSettingsRead:
    return await _settings_read(session)


@router.put("/sunshine/settings", response_model=SunshineSettingsRead, dependencies=[Depends(require_admin)])
async def update_settings(payload: SunshineSettings, user: CurrentUser, request: Request,
                          session: Session) -> SunshineSettingsRead:
    """關掉時進行中的連線馬上結束，PC 上由 jt-ipam 啟動的程式也一併結束。"""
    before = await sunshine.load_settings(session)
    new = sunshine.Settings(**payload.model_dump())
    await sunshine.save_settings(session, new, updated_by=user.id)
    await _audit(session, user, request, "sunshine.settings", {"before": vars(before), "after": vars(new)})
    await session.commit()
    return await _settings_read(session)


# ── 一台 PC ──

async def _principals(session: AsyncSession, host_id: uuid.UUID) -> tuple[list[SunshinePrincipal], list[SunshinePrincipal]]:
    users = (await session.execute(select(User.id, User.username).join(SunshineGrant, SunshineGrant.user_id == User.id)
                                   .where(SunshineGrant.host_id == host_id).order_by(User.username))).all()
    groups = (await session.execute(select(Group.id, Group.name).join(SunshineGrant, SunshineGrant.group_id == Group.id)
                                    .where(SunshineGrant.host_id == host_id).order_by(Group.name))).all()
    return ([SunshinePrincipal(id=i, name=n) for i, n in users], [SunshinePrincipal(id=i, name=n) for i, n in groups])


async def _host_read(session: AsyncSession, user: User, ip: IPAddress) -> SunshineHostRead:
    manage = await sunshine.can_manage(session, user=user, ip=ip)
    connect = await can_use_sunshine(session, user=user, ip=ip)
    out = SunshineHostRead(can_connect=connect, can_manage=manage)
    if not (connect or manage):
        return out
    site = await sunshine.load_settings(session)
    out.site_enabled, out.site_max_fps = site.enabled, site.max_fps
    host = await sunshine.host_for(session, ip.id)
    if host is None:
        return out
    out.paired = host.pair_state == "paired" and host.paired_address == sunshine.address_of(ip)
    out.host_name = host.host_name
    out.apps = sunshine.usable_apps(host)
    out.limits = sunshine.limits_of(host, site)
    if host.host_unique_id:
        used = (await session.execute(select(SunshineSession).where(
            SunshineSession.host_unique_id == host.host_unique_id,
            or_(SunshineSession.status.in_(LIVE_STATUSES), SunshineSession.app_open.is_(True)),
        ).order_by(SunshineSession.status.in_(LIVE_STATUSES).desc(), SunshineSession.created_at.desc()).limit(1),
        )).scalar_one_or_none()
        if used is not None:
            out.busy = SunshineBusy(mine=used.user_id == user.id, live=used.status in LIVE_STATUSES,
                                    since=used.started_at, until=used.quit_at, app=used.app_name if manage
                                    or used.user_id == user.id else None, user=used.username if manage else None)
    if manage:
        users, groups = await _principals(session, host.id)
        fields = ("revision", "enabled", "base_port", "apps", "max_width", "max_height", "max_fps", "max_bitrate_kbps",
                  "pair_state", "frozen_reason", "host_name", "host_unique_id", "paired_address", "paired_at",
                  "last_check_at", "last_check")
        out.config = SunshineConfig(users=users, groups=groups, **{k: getattr(host, k) for k in fields})
    return out


@router.get("/addresses/{address_id}/sunshine", response_model=SunshineHostRead)
async def read_host(address_id: uuid.UUID, user: CurrentUser, session: Session) -> SunshineHostRead:
    return await _host_read(session, user, await _readable(session, user, address_id))


@router.put("/addresses/{address_id}/sunshine", response_model=SunshineHostRead)
async def update_host(address_id: uuid.UUID, payload: SunshineHostUpdate, user: CurrentUser, request: Request,
                      session: Session) -> SunshineHostRead:
    ip = await _manageable(session, user, address_id)
    host = (await session.execute(select(SunshineHost).where(SunshineHost.address_id == ip.id)
                                  .with_for_update())).scalar_one_or_none()
    if (host.revision if host else 0) != payload.revision:
        raise HTTPException(409, detail=ui_detail("sun_conflict", "設定已經被別人改過，請重新載入"))
    if host is None:
        host = SunshineHost(address_id=ip.id, revision=0)
        session.add(host)
        await session.flush()
    before = await _describe(session, host)

    user_ids, group_ids = set(payload.user_ids), set(payload.group_ids)
    found = set((await session.execute(select(User.id).where(in_values(User.id, user_ids)))).scalars())
    found |= set((await session.execute(select(Group.id).where(in_values(Group.id, group_ids)))).scalars())
    if found != user_ids | group_ids:
        raise HTTPException(422, detail=ui_detail("sun_unknown_principal", "名單裡有不存在的使用者或群組"))
    await session.execute(delete(SunshineGrant).where(SunshineGrant.host_id == host.id))
    session.add_all([SunshineGrant(host_id=host.id, user_id=i) for i in user_ids])
    session.add_all([SunshineGrant(host_id=host.id, group_id=i) for i in group_ids])

    known = {a["id"]: a for a in host.apps or []}
    host.apps = [{**a.model_dump(), "id": a.id if a.id in known else secrets.token_hex(6)} for a in payload.apps]
    for k in ("enabled", "max_width", "max_height", "max_fps", "max_bitrate_kbps"):
        setattr(host, k, getattr(payload, k))
    if host.base_port != payload.base_port:
        host.base_port = payload.base_port
        if host.pair_state == "paired":
            sunshine.freeze(host, "port_changed")         # 另一個埠可能是另一套 Sunshine：要重新配對
            await sunshine.stop_sessions(session, SunshineSession.host_id == host.id, reason="removed")
    host.updated_by = user.id
    host.revision += 1
    await session.flush()
    await sunshine.drop_unauthorised(session, host, ip)
    await _audit(session, user, request, "sunshine.host_updated",
                 {"before": before, "after": await _describe(session, host)}, ip=ip)
    await session.commit()
    return await _host_read(session, user, ip)


@router.get("/addresses/{address_id}/sunshine/principals", response_model=SunshinePrincipals)
async def find_principals(address_id: uuid.UUID, user: CurrentUser, session: Session,
                          q: Annotated[str, Query(min_length=1, max_length=100)]) -> SunshinePrincipals:
    """設定名單時找人：使用者與群組的清單只有系統管理員能看，管子網路的人在這裡依名稱找，每次最多 20 筆。"""
    await _manageable(session, user, address_id)
    like = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    users = (await session.execute(select(User.id, User.username, User.display_name).where(
        User.is_active.is_(True), or_(User.username.ilike(like), User.display_name.ilike(like)),
    ).order_by(User.username).limit(20))).all()
    groups = (await session.execute(select(Group.id, Group.name).where(Group.name.ilike(like))
                                    .order_by(Group.name).limit(20))).all()
    return SunshinePrincipals(users=[SunshinePrincipal(id=i, name=n, display_name=d) for i, n, d in users],
                              groups=[SunshinePrincipal(id=i, name=n) for i, n in groups])


async def _describe(session: AsyncSession, host: SunshineHost) -> dict[str, Any]:
    users, groups = await _principals(session, host.id)
    return {"enabled": host.enabled, "base_port": host.base_port, "max_width": host.max_width,
            "max_height": host.max_height, "max_fps": host.max_fps, "max_bitrate_kbps": host.max_bitrate_kbps,
            "apps": [{k: a.get(k) for k in ("name", "app_id", "end_mode", "keep_seconds")} for a in host.apps or []],
            "users": [u.name for u in users], "groups": [g.name for g in groups]}


@router.post("/addresses/{address_id}/sunshine/check", response_model=SunshineHostRead)
async def check_host(address_id: uuid.UUID, user: CurrentUser, request: Request, session: Session) -> SunshineHostRead:
    """分階段檢查（Gateway、連得到、配對、是不是同一台、應用程式清單），不會在 PC 上啟動任何東西。"""
    await limit_per_ip(request, name="sunshine")
    ip = await _manageable(session, user, address_id)
    host = await _host_or_404(session, ip)
    await require_console_target(sunshine.address_of(ip))
    result = await sunshine.check(host, ip)
    await _audit(session, user, request, "sunshine.checked",
                 {"error": result["error"], "detail": result["detail"]}, ip=ip)
    await session.commit()
    return await _host_read(session, user, ip)


@router.get("/sunshine/pc-setup.sh", response_class=PlainTextResponse)
async def pc_setup() -> PlainTextResponse:
    """Linux 的 PC 用的設定腳本。公開（跟其他代理的安裝程式一樣）：裡面沒有任何這個站台的資料。"""
    if not PC_SETUP.exists():
        raise HTTPException(404, detail="script not found")
    return PlainTextResponse(PC_SETUP.read_text(encoding="utf-8"), media_type="text/x-shellscript")


# ── 配對 ──

@router.post("/addresses/{address_id}/sunshine/pairings", response_model=SunshinePairingStarted, status_code=201)
async def start_pairing(address_id: uuid.UUID, user: CurrentUser, request: Request, response: Response,
                        session: Session) -> SunshinePairingStarted:
    """開始配對。回應裡的 PIN 要在那台 PC 的 Sunshine 管理頁輸入，2 分鐘內有效，只出現這一次。"""
    await limit_per_ip(request, name="sunshine")
    ip = await _manageable(session, user, address_id)
    host = await _host_or_404(session, ip)
    await require_console_target(sunshine.address_of(ip))
    actor_ip = request.client.host if request.client else None
    await _audit(session, user, request, "sunshine.pair_started",
                 {"address": sunshine.address_of(ip), "port": host.base_port}, ip=ip)
    await session.commit()
    try:
        started = await sunshine.start_pairing(_redis_client(), host=host, ip=ip, user_id=user.id, actor_ip=actor_ip)
    except gw.GatewayError as exc:
        raise _gateway_error(exc) from exc
    response.headers["Cache-Control"] = "no-store"
    return SunshinePairingStarted(**started)


async def _own_pairing(session: AsyncSession, user: User, pairing_id: uuid.UUID) -> dict[str, Any]:
    data = await sunshine.pairing_status(_redis_client(), pairing_id)
    if data is None:
        raise HTTPException(404, detail="Pairing not found")
    if data["user_id"] != str(user.id):                   # 發起的人，或管得到這個 IP 的人
        await _manageable(session, user, uuid.UUID(data["address_id"]))
    return data


@router.get("/sunshine/pairings/{pairing_id}", response_model=SunshinePairingRead)
async def read_pairing(pairing_id: uuid.UUID, user: CurrentUser, session: Session) -> SunshinePairingRead:
    data = await _own_pairing(session, user, pairing_id)
    return SunshinePairingRead(**{k: data.get(k) for k in SunshinePairingRead.model_fields})


@router.delete("/sunshine/pairings/{pairing_id}", status_code=204)
async def cancel_pairing(pairing_id: uuid.UUID, user: CurrentUser, request: Request, session: Session) -> None:
    data = await _own_pairing(session, user, pairing_id)
    if data["state"] == "waiting":
        await sunshine.cancel_pairing(_redis_client(), pairing_id)
        await _audit(session, user, request, "sunshine.pair_cancelled", {"host_name": data["host_name"]},
                     address_id=uuid.UUID(data["address_id"]))
        await session.commit()


@router.delete("/addresses/{address_id}/sunshine/pairing", response_model=SunshineHostRead)
async def unpair(address_id: uuid.UUID, user: CurrentUser, request: Request, session: Session) -> SunshineHostRead:
    """解除配對：連線馬上結束，Gateway 上的金鑰在 PC 上的程式結束之後刪除。

    PC 的 Sunshine 裡那一筆「jt-ipam」要到它的管理頁刪除，jt-ipam 沒有那個權限。"""
    ip = await _manageable(session, user, address_id)
    host = await _host_or_404(session, ip)
    if host.pair_state != "unpaired":
        await sunshine.unpair(session, host)
        await _audit(session, user, request, "sunshine.unpaired",
                     {"host_name": host.host_name, "unique_id": host.host_unique_id}, ip=ip)
        await session.commit()
    return await _host_read(session, user, ip)


# ── 連線 ──

def _session_read(row: SunshineSession, user: User) -> SunshineSessionRead:
    fields = {k: getattr(row, k) for k in SunshineSessionRead.model_fields if k != "mine"}
    return SunshineSessionRead(**fields, mine=row.user_id == user.id)


async def _managed_ips(session: AsyncSession, user: User) -> ColumnElement[bool] | None:
    """能管理的範圍；None＝全部。"""
    if user.is_admin:
        return None
    subnets = await visible_ids(session, user=user, object_type="subnet", required="admin")
    if subnets is None:
        return None
    return SunshineSession.address_id.in_(select(IPAddress.id).where(in_values(IPAddress.subnet_id, subnets)))


_SESSION_SORT: dict[str, Any] = {
    "status": SunshineSession.status, "host_name": func.coalesce(SunshineSession.host_name, SunshineSession.address),
    "username": SunshineSession.username, "app_name": SunshineSession.app_name,
    "started_at": func.coalesce(SunshineSession.started_at, SunshineSession.created_at),
    "ended_at": SunshineSession.ended_at,
}


@router.get("/sunshine/sessions", response_model=Paginated[SunshineSessionRead])
async def list_sessions(
    user: CurrentUser, session: Session, state: Literal["open", "all"] = "open",
    address_id: uuid.UUID | None = None,
    sort: Literal["status", "host_name", "username", "app_name", "started_at", "ended_at"] | None = None,
    order: Literal["asc", "desc"] = "asc",
    page: Annotated[int, Query(ge=1, le=10_000)] = 1, page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> Paginated[SunshineSessionRead]:
    """open＝進行中的，加上已經中斷但 PC 上的程式還留著的；all＝90 天內的全部。"""
    cond: list[ColumnElement[bool]] = [SunshineSession.status != "reserved"]
    scope = await _managed_ips(session, user)
    if scope is not None:
        cond.append(or_(SunshineSession.user_id == user.id, scope))
    if state == "open":
        cond.append(or_(SunshineSession.status.in_(LIVE_STATUSES), SunshineSession.app_open.is_(True)))
    if address_id is not None:
        cond.append(SunshineSession.address_id == address_id)
    total = int(await session.scalar(select(func.count()).select_from(SunshineSession).where(*cond)) or 0)
    by = []
    if sort:
        col = _SESSION_SORT[sort]
        by = [col.desc().nulls_last() if order == "desc" else col.asc().nulls_last()]
    rows = (await session.execute(select(SunshineSession).where(*cond).order_by(
        *by, SunshineSession.created_at.desc(), SunshineSession.id).offset((page - 1) * page_size).limit(page_size))).scalars()
    return Paginated[SunshineSessionRead](items=[_session_read(r, user) for r in rows], total=total, page=page,
                                          page_size=page_size)


@router.delete("/sunshine/sessions/{session_id}", response_model=SunshineSessionRead)
async def stop_session(
    session_id: uuid.UUID, user: CurrentUser, request: Request, session: Session,
    mode: Literal["disconnect", "quit"] = "quit", reason: Annotated[str, Query(max_length=500)] = "",
) -> SunshineSessionRead:
    """disconnect＝只中斷畫面，PC 上的程式照設定的時間保留（只能對自己的）；quit＝一併結束 PC 上的程式。

    結束別人的連線要寫原因，而且一律連同程式結束。"""
    row = await session.get(SunshineSession, session_id, with_for_update=True)
    scope = await _managed_ips(session, user)
    mine = row is not None and row.user_id == user.id
    if row is None or not (mine or scope is None or (await session.execute(
            select(SunshineSession.id).where(SunshineSession.id == session_id, scope))).first()):
        raise HTTPException(404, detail="Session not found")
    if not mine and not reason.strip():
        raise HTTPException(422, detail=ui_detail("sun_reason_required", "結束別人的連線要寫原因"))
    end_app = mode == "quit" or not mine
    if row.status in LIVE_STATUSES:
        row.stop_reason = "user" if mine else "admin"
        row.stop_quit = end_app
    elif row.app_open and end_app:
        row.quit_at = datetime.now(UTC)
    else:
        return _session_read(row, user)                   # 已經結束了
    await _audit(session, user, request, "sunshine.session_stopped",
                 {"session_id": str(row.id), "user": row.username, "host_name": row.host_name, "address": row.address,
                  "app": row.app_name, "mode": "quit" if end_app else "disconnect", "reason": reason.strip() or None},
                 address_id=row.address_id)
    await session.commit()
    return _session_read(row, user)
