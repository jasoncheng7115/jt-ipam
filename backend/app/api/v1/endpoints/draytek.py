"""DrayTek Vigor 整合 endpoints（admin only；VLAN／埠／ACS 清冊的唯讀檢視給全域讀取）。

依原廠文件實作、尚未實機驗證（Beta）。SSH 路由器的規矩（規格 v1.0）：
- 新增、換帳號／密碼／位址、重新啟用前，管理員都要確認 SSH 警語（帳號不一定唯讀）。
- 主機金鑰先用 POST /draytek/host-key 取得、管理員核對指紋後連同設定送出才會釘選；沒核對不採集。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import (
    CurrentUser,
    FirewallScope,
    firewall_scope,
    require_admin,
    require_global_read,
)
from app.core.audit import append_audit
from app.core.db import get_session
from app.core.sqlin import in_values
from app.core.ui_error import detail_of, ui_detail
from app.models.draytek import (
    SSH_WARNING_VERSION,
    DrayTekACS,
    DrayTekACSDevice,
    DrayTekPort,
    DrayTekRouter,
    DrayTekVLAN,
)
from app.schemas.base import Paginated
from app.schemas.draytek import (
    DrayTekACSCreate,
    DrayTekACSRead,
    DrayTekACSUpdate,
    DrayTekRouterCreate,
    DrayTekRouterRead,
    DrayTekRouterUpdate,
    HostKeyRequest,
)
from app.services import draytek as svc
from app.services import draytek_acs as acs_svc
from app.services.background_tasks import spawn_task

router = APIRouter(prefix="/draytek", tags=["draytek"], dependencies=[Depends(require_admin)])
view_router = APIRouter(prefix="/draytek", tags=["draytek"], dependencies=[Depends(firewall_scope)])

#: 改了就要重新確認警語的欄位（連線對象或身分變了）
_REACK_FIELDS = ("host", "port", "username")


def _ack_required() -> HTTPException:
    return HTTPException(400, detail=ui_detail("draytek_warning_ack_required", "請先確認 SSH 警語（帳號不一定唯讀）"))


def _router_read(r: DrayTekRouter) -> DrayTekRouterRead:
    out = DrayTekRouterRead.model_validate(r)
    out.warning_version = SSH_WARNING_VERSION
    out.blocked_reason = svc.blocked_reason(r)
    return out


def _actor(user: Any) -> str:
    return str(getattr(user, "username", None) or user.id)[:128]


def _set_ack(r: DrayTekRouter, user: Any) -> None:
    r.ssh_ack_by = _actor(user)
    r.ssh_ack_at = datetime.now(UTC)
    r.ssh_ack_version = SSH_WARNING_VERSION


def _set_host_key(r: DrayTekRouter, known_host: str) -> None:
    from app.services.ssh_tunnel import fingerprint_of_line
    try:
        fp = fingerprint_of_line(known_host)
    except Exception as exc:
        raise HTTPException(422, detail=ui_detail("draytek_host_key_invalid", "主機金鑰格式不對")) from exc
    r.host_key, r.host_key_fingerprint = known_host, fp


def _reset_login(r: DrayTekRouter) -> None:
    """換了帳密或金鑰：上一次的「帳密錯誤／金鑰改變」不再成立，排程可以再試。"""
    status_ = dict(r.dataset_status or {})
    if status_.pop("login", None) is not None:
        r.dataset_status = status_


async def _get_router(session: AsyncSession, router_id: uuid.UUID) -> DrayTekRouter:
    r = await session.get(DrayTekRouter, router_id)
    if r is None:
        raise HTTPException(404, detail="Not found")
    return r


async def _get_acs(session: AsyncSession, acs_id: uuid.UUID) -> DrayTekACS:
    a = await session.get(DrayTekACS, acs_id)
    if a is None:
        raise HTTPException(404, detail="Not found")
    return a


async def _audit(session: AsyncSession, user: Any, request: Request, object_type: str, obj_id: uuid.UUID,
                 action: str, diff: dict[str, Any]) -> None:
    await append_audit(
        session, actor_user_id=str(user.id), actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"), object_type=object_type,
        object_id=str(obj_id), action=action, diff=diff, request_id=getattr(request.state, "request_id", None))


async def _spawn_sync(session: AsyncSession, user: Any, request: Request, *, kind: str, object_type: str,
                      obj_id: uuid.UUID, label: str, model: type, sync: Any) -> dict[str, Any]:
    actor_user_id = user.id
    actor_ip = request.client.host if request.client else None
    actor_ua = request.headers.get("user-agent")
    request_id = getattr(request.state, "request_id", None)

    async def _runner(sess: AsyncSession, _task: Any) -> dict[str, Any]:
        obj = await sess.get(model, obj_id)
        if obj is None:
            raise RuntimeError(f"{object_type} disappeared")
        try:
            summary = await sync(sess, obj)
        except (svc.DrayTekError, acs_svc.DrayTekACSError) as exc:
            # 失敗狀態（帳密錯誤、金鑰改變）要留下來，排程才會停止重試；寫到一半的資料不留
            status_, err = obj.dataset_status, obj.last_error
            await sess.rollback()
            obj = await sess.get(model, obj_id)
            if obj is not None:
                obj.dataset_status, obj.last_error = status_, err or str(exc)[:500]
                obj.last_sync_at = datetime.now(UTC)
                await sess.commit()
            raise
        await append_audit(
            sess, actor_user_id=str(actor_user_id), actor_ip=actor_ip, actor_user_agent=actor_ua,
            object_type=object_type, object_id=str(obj_id), action="sync",
            diff={k: str(v) for k, v in summary.items()}, request_id=request_id,
        )
        await sess.commit()
        return summary

    task = await spawn_task(session=session, kind=kind, target_type=object_type, target_id=obj_id,
                            target_label=label, actor_user_id=actor_user_id, runner=_runner)
    return {"task_id": str(task.id), "status": task.status, "queued_at": task.queued_at.isoformat()}


# ─────────────────── VigorACS 3 ───────────────────
@view_router.get("/acs", response_model=Paginated[DrayTekACSRead], dependencies=[Depends(require_global_read)])
async def list_acs(
    session: Annotated[AsyncSession, Depends(get_session)],
    page: int = Query(1, ge=1, le=10_000),
    page_size: int = Query(50, ge=1, le=500),
) -> Paginated[DrayTekACSRead]:
    rows = list((await session.execute(select(DrayTekACS).order_by(DrayTekACS.name)
                                       .offset((page - 1) * page_size).limit(page_size))).scalars().all())
    total = int(await session.scalar(select(func.count()).select_from(DrayTekACS)) or 0)
    return Paginated[DrayTekACSRead](items=[DrayTekACSRead.model_validate(a) for a in rows],
                                     total=total, page=page, page_size=page_size)


@router.post("/acs", response_model=DrayTekACSRead, status_code=status.HTTP_201_CREATED)
async def create_acs(
    payload: DrayTekACSCreate, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> DrayTekACSRead:
    data = payload.model_dump(exclude={"password"})
    data["base_url"] = str(data["base_url"]).rstrip("/")
    a = DrayTekACS(**data, password_enc=b"placeholder", password_nonce=b"placeholder")
    session.add(a)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise HTTPException(409, detail="Name already exists") from exc
    a.password_enc, a.password_nonce = acs_svc.encrypt_password(a.id, payload.password)
    await session.flush()
    await _audit(session, user, request, "draytek_acs", a.id, "create", {"name": a.name, "base_url": a.base_url})
    await session.commit()
    await session.refresh(a)
    return DrayTekACSRead.model_validate(a)


@router.patch("/acs/{acs_id}", response_model=DrayTekACSRead)
async def update_acs(
    acs_id: uuid.UUID, payload: DrayTekACSUpdate, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> DrayTekACSRead:
    a = await _get_acs(session, acs_id)
    data = payload.model_dump(exclude_unset=True)
    new_pw = data.pop("password", None)
    for k, v in data.items():
        if k == "base_url" and v is not None:
            v = str(v).rstrip("/")
        setattr(a, k, v)
    if new_pw:
        a.password_enc, a.password_nonce = acs_svc.encrypt_password(a.id, new_pw)
    diff = {k: str(v) for k, v in data.items()}
    if new_pw:
        diff["password"] = "changed"  # noqa: S105 — 稽核只記「換過」
    await _audit(session, user, request, "draytek_acs", a.id, "update", diff)
    try:
        await session.commit()
    except IntegrityError as exc:
        raise HTTPException(409, detail="Name already exists") from exc
    await session.refresh(a)
    return DrayTekACSRead.model_validate(a)


@router.delete("/acs/{acs_id}", status_code=204)
async def delete_acs(
    acs_id: uuid.UUID, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    """ACS 只寫自己的清冊表（外鍵 CASCADE），不寫共用表；排程心跳列一起清。"""
    a = await _get_acs(session, acs_id)
    from app.services.background_tasks import forget_scheduled_rows
    await forget_scheduled_rows(session, acs_id)
    await session.delete(a)
    await _audit(session, user, request, "draytek_acs", acs_id, "delete", {})
    await session.commit()


@router.post("/acs/{acs_id}/test")
async def test_acs(acs_id: uuid.UUID, session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, Any]:
    a = await _get_acs(session, acs_id)
    try:
        return await acs_svc.diagnose(a)
    except acs_svc.DrayTekACSError as exc:
        raise HTTPException(502, detail=detail_of(exc, "draytek_acs_error")) from exc


@router.post("/acs/{acs_id}/sync")
async def sync_acs(
    acs_id: uuid.UUID, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    a = await _get_acs(session, acs_id)
    return await _spawn_sync(session, user, request, kind="draytek_acs.sync", object_type="draytek_acs",
                             obj_id=acs_id, label=a.name, model=DrayTekACS, sync=acs_svc.sync_instance)


@view_router.get("/acs/{acs_id}/devices", dependencies=[Depends(require_global_read)])
async def list_acs_devices(
    acs_id: uuid.UUID, session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    rows = (await session.execute(select(DrayTekACSDevice).where(DrayTekACSDevice.acs_id == acs_id)
                                  .order_by(DrayTekACSDevice.device_name, DrayTekACSDevice.acs_device_id))
            ).scalars().all()
    return {"items": [{
        "id": str(d.id), "acs_device_id": d.acs_device_id, "device_name": d.device_name, "serial": d.serial,
        "reported_ip": d.reported_ip, "acs_state": d.acs_state, "model": d.model, "firmware": d.firmware,
        "wan_ip": d.wan_ip, "uptime_seconds": d.uptime_seconds,
        "parameters_at": d.parameters_at.isoformat() if d.parameters_at else None,
        "device_id": str(d.device_id) if d.device_id else None,
        "first_seen_at": d.first_seen_at.isoformat() if d.first_seen_at else None,
        "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
    } for d in rows]}


# ─────────────────── SSH 路由器 ───────────────────
#: 取得主機金鑰時給設備的時間（秒）；前端的等候要比這長
HOST_KEY_TIMEOUT = 30.0          # 每種金鑰交換順序各給這麼久；最多試兩種＝60 秒，前端等 75 秒（api/draytek.ts）

@router.post("/host-key")
async def fetch_host_key(
    payload: HostKeyRequest, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, str]:
    """取得設備的主機金鑰（不登入）給管理員核對指紋；核對後把 known_host 帶進新增／修改。

    公鑰本身不是機密，但這是從 jt-ipam 主動連出去的動作 → 記稽核（誰、連哪裡、拿到哪個指紋）。
    """
    from app.services.ssh_tunnel import SSHTunnelError
    from app.services.ssh_tunnel import fetch_host_key_with_fallback as _fetch
    try:
        # DrayOS 的金鑰交換（DSA＋diffie-hellman-group1/14-sha1）在慢的機型上要好幾秒；15 秒做不完時
        # 前端只看得到「連線失敗」（客戶 2026-12-14）。給 30 秒，前端等得更久（api/draytek.ts）
        # DraySSH 收到太長的 KEXINIT 就不回應（客戶 2026-12-15）：用精簡清單
        # 有些韌體不是 group1 優先就卡住（PuTTY 黑畫面）：逾時會換 group1 優先再試一次，兩次加起來要在前端等候內
        info = await _fetch(payload.host, payload.port, timeout=HOST_KEY_TIMEOUT)
    except SSHTunnelError as exc:
        raise HTTPException(502, detail=detail_of(exc, "ssh_tunnel_error")) from exc
    await append_audit(
        session, actor_user_id=str(user.id), actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"), object_type="draytek_router", object_id=None,
        action="fetch_host_key", diff={"host": payload.host, "port": payload.port, "fingerprint": info["fingerprint"]},
        request_id=getattr(request.state, "request_id", None))
    await session.commit()
    return {"known_host": info["known_host"], "fingerprint": info["fingerprint"], "key_type": info["key_type"]}


@view_router.get("", response_model=Paginated[DrayTekRouterRead])
async def list_routers(
    session: Annotated[AsyncSession, Depends(get_session)],
    scope: FirewallScope,
    page: int = Query(1, ge=1, le=10_000),
    page_size: int = Query(50, ge=1, le=500),
) -> Paginated[DrayTekRouterRead]:
    cond = true() if scope is None else in_values(DrayTekRouter.id, scope)
    rows = list((await session.execute(select(DrayTekRouter).where(cond).order_by(DrayTekRouter.name)
                                       .offset((page - 1) * page_size).limit(page_size))).scalars().all())
    total = int(await session.scalar(select(func.count()).select_from(DrayTekRouter).where(cond)) or 0)
    return Paginated[DrayTekRouterRead](items=[_router_read(r) for r in rows],
                                        total=total, page=page, page_size=page_size)


@router.post("", response_model=DrayTekRouterRead, status_code=status.HTTP_201_CREATED)
async def create_router(
    payload: DrayTekRouterCreate, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> DrayTekRouterRead:
    if not payload.acknowledge_warning:
        raise _ack_required()
    data = payload.model_dump(exclude={"password", "host_key", "acknowledge_warning"})
    r = DrayTekRouter(**data, password_enc=b"placeholder", password_nonce=b"placeholder")
    _set_ack(r, user)
    if payload.host_key:
        _set_host_key(r, payload.host_key)
    session.add(r)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise HTTPException(409, detail="Name already exists") from exc
    r.password_enc, r.password_nonce = svc.encrypt_password(r.id, payload.password)
    await session.flush()
    await _audit(session, user, request, "draytek_router", r.id, "create", {
        "name": r.name, "host": r.host, "username": r.username, "host_key_fingerprint": r.host_key_fingerprint,
        "ssh_warning_acknowledged": SSH_WARNING_VERSION})
    await session.commit()
    await session.refresh(r)
    return _router_read(r)


@router.patch("/{router_id}", response_model=DrayTekRouterRead)
async def update_router(
    router_id: uuid.UUID, payload: DrayTekRouterUpdate, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> DrayTekRouterRead:
    r = await _get_router(session, router_id)
    data = payload.model_dump(exclude_unset=True)
    new_pw = data.pop("password", None)
    new_key = data.pop("host_key", None)
    ack = data.pop("acknowledge_warning", False)
    target_changed = any(k in data and data[k] != getattr(r, k) for k in _REACK_FIELDS)
    reenabled = data.get("enabled") is True and not r.enabled
    needs_ack = bool(new_pw) or target_changed or (reenabled and not svc.ack_current(r))
    if needs_ack and not ack:
        raise _ack_required()
    host_changed = any(k in data and data[k] != getattr(r, k) for k in ("host", "port"))
    for k, v in data.items():
        setattr(r, k, v)
    diff: dict[str, Any] = {k: str(v) for k, v in data.items()}
    if new_pw:
        r.password_enc, r.password_nonce = svc.encrypt_password(r.id, new_pw)
        diff["password"] = "changed"  # noqa: S105 — 稽核只記「換過」
    if new_key:
        _set_host_key(r, new_key)
        diff["host_key_fingerprint"] = r.host_key_fingerprint
    elif host_changed:
        # 換了位址卻沒有重新核對金鑰：舊的金鑰不屬於新位址，清掉、核對前不採集
        r.host_key = r.host_key_fingerprint = None
        diff["host_key_fingerprint"] = None
    if needs_ack or ack:
        _set_ack(r, user)
        diff["ssh_warning_acknowledged"] = SSH_WARNING_VERSION
    if new_pw or new_key or target_changed:
        _reset_login(r)
    await _audit(session, user, request, "draytek_router", r.id, "update", diff)
    try:
        await session.commit()
    except IntegrityError as exc:
        raise HTTPException(409, detail="Name already exists") from exc
    await session.refresh(r)
    return _router_read(r)


async def cleanup_shared_rows(session: AsyncSession, router_id: uuid.UUID) -> None:
    """清掉這台寫進**共用表**的列（NAT、VPN、DHCP 集區與租約、ARP 證據、主機名稱；只清自己的，不 commit）。"""
    from app.services.integration_cleanup import forget_instance
    await forget_instance(session, source="draytek", source_id=router_id)


@router.delete("/{router_id}", status_code=204)
async def delete_router(
    router_id: uuid.UUID, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    r = await _get_router(session, router_id)
    await cleanup_shared_rows(session, router_id)
    await session.delete(r)
    await _audit(session, user, request, "draytek_router", router_id, "delete", {})
    await session.commit()


@router.post("/{router_id}/test")
async def test_router(
    router_id: uuid.UUID, session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """連線診斷：登入、逐個資料集回報讀不讀得到、版型認不認得、幾筆（不寫資料庫）。"""
    r = await _get_router(session, router_id)
    if not svc.ack_current(r):
        raise _ack_required()
    try:
        return await svc.diagnose(r)
    except svc.DrayTekError as exc:
        raise HTTPException(502, detail=detail_of(exc, "draytek_error")) from exc


@router.post("/{router_id}/sync")
async def sync_router(
    router_id: uuid.UUID, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """手動同步（非同步）。手動同步不看「帳密錯誤／金鑰改變」的停止狀態，但仍要警語與已核對的金鑰。"""
    r = await _get_router(session, router_id)
    if not svc.ack_current(r):
        raise _ack_required()
    return await _spawn_sync(session, user, request, kind="draytek.sync", object_type="draytek_router",
                             obj_id=router_id, label=r.name, model=DrayTekRouter, sync=svc.sync_instance)


@view_router.get("/{router_id}/vlans")
async def list_vlans(router_id: uuid.UUID, session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, Any]:
    rows = (await session.execute(select(DrayTekVLAN).where(DrayTekVLAN.router_id == router_id)
                                  .order_by(DrayTekVLAN.vlan_index))).scalars().all()
    return {"items": [{
        "id": str(v.id), "vlan_index": v.vlan_index, "vid": v.vid, "enabled": v.enabled,
        "global_enabled": v.global_enabled, "priority": v.priority, "members": v.members or [], "subnet": v.subnet,
        "last_sync_at": v.last_sync_at.isoformat() if v.last_sync_at else None,
    } for v in rows]}


@view_router.get("/{router_id}/ports")
async def list_ports(router_id: uuid.UUID, session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, Any]:
    rows = (await session.execute(select(DrayTekPort).where(DrayTekPort.router_id == router_id)
                                  .order_by(DrayTekPort.port))).scalars().all()
    return {"items": [{
        "id": str(p.id), "port": p.port, "link": p.link, "speed": p.speed, "duplex": p.duplex,
        "last_sync_at": p.last_sync_at.isoformat() if p.last_sync_at else None,
    } for p in rows]}
