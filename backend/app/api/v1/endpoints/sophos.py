"""Sophos Firewall 整合 endpoints（admin only；規則與主機物件的唯讀檢視給全域讀取）。

`/test` 回「連線診斷」：先登入（帳密、API 沒開、不在允許清單在這一步就講清楚），再逐實體回報讀不讀得到與筆數。
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import CurrentUser, FirewallScope, firewall_scope, require_admin
from app.core.audit import append_audit
from app.core.db import get_session
from app.core.sqlin import in_values
from app.core.ui_error import detail_of
from app.models.sophos import SophosFirewall, SophosHostObject, SophosRule
from app.schemas.base import Paginated
from app.schemas.sophos import SophosCreate, SophosRead, SophosUpdate
from app.services import sophos as svc
from app.services.background_tasks import spawn_task

router = APIRouter(prefix="/sophos", tags=["sophos"], dependencies=[Depends(require_admin)])
# 規則 / 主機物件屬「全域基礎設施資料」→ 唯讀檢視給具全域讀取權者
view_router = APIRouter(prefix="/sophos", tags=["sophos"], dependencies=[Depends(firewall_scope)])


async def _get_or_404(session: AsyncSession, fw_id: uuid.UUID) -> SophosFirewall:
    fw = await session.get(SophosFirewall, fw_id)
    if fw is None:
        raise HTTPException(404, detail="Not found")
    return fw


async def _audit(session: AsyncSession, user: Any, request: Request, fw_id: uuid.UUID, action: str,
                 diff: dict[str, Any]) -> None:
    await append_audit(
        session, actor_user_id=str(user.id), actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"), object_type="sophos_firewall",
        object_id=str(fw_id), action=action, diff=diff, request_id=getattr(request.state, "request_id", None))


# 實例清單掛 view_router（全域讀取）：唯讀檢視頁要用它列出可選的防火牆。回應不含密碼。
@view_router.get("", response_model=Paginated[SophosRead])
async def list_firewalls(
    session: Annotated[AsyncSession, Depends(get_session)],
    scope: FirewallScope,
    page: int = Query(1, ge=1, le=10_000),
    page_size: int = Query(50, ge=1, le=500),
) -> Paginated[SophosRead]:
    cond = true() if scope is None else in_values(SophosFirewall.id, scope)
    rows = list((await session.execute(select(SophosFirewall).where(cond).order_by(SophosFirewall.name)
                                       .offset((page - 1) * page_size).limit(page_size))).scalars().all())
    total = int(await session.scalar(select(func.count()).select_from(SophosFirewall).where(cond)) or 0)
    return Paginated[SophosRead](items=[SophosRead.model_validate(r) for r in rows],
                                 total=total, page=page, page_size=page_size)


@router.post("", response_model=SophosRead, status_code=status.HTTP_201_CREATED)
async def create_firewall(
    payload: SophosCreate, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SophosRead:
    data = payload.model_dump(exclude={"password"})
    data["api_url"] = str(data["api_url"]).rstrip("/")
    fw = SophosFirewall(**data, password_enc=b"placeholder", password_nonce=b"placeholder")
    session.add(fw)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise HTTPException(409, detail="Name already exists") from exc
    # 密碼的 AAD 綁這一列的 id → 必須先 flush 拿到 id 才能加密
    fw.password_enc, fw.password_nonce = svc.encrypt_password(fw.id, payload.password)
    await session.flush()
    await _audit(session, user, request, fw.id, "create",
                 {"name": fw.name, "api_url": fw.api_url, "username": fw.username})
    await session.commit()
    await session.refresh(fw)
    return SophosRead.model_validate(fw)


@router.patch("/{fw_id}", response_model=SophosRead)
async def update_firewall(
    fw_id: uuid.UUID, payload: SophosUpdate, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SophosRead:
    fw = await _get_or_404(session, fw_id)
    data = payload.model_dump(exclude_unset=True)
    password = data.pop("password", None)
    for k, v in data.items():
        if k == "api_url" and v is not None:
            v = str(v).rstrip("/")
        setattr(fw, k, v)
    if password:
        fw.password_enc, fw.password_nonce = svc.encrypt_password(fw.id, password)
    diff = {k: str(v) for k, v in data.items()}
    if password:
        diff["password"] = "changed"   # noqa: S105  稽核只記「換過」，不是密碼本身
    await _audit(session, user, request, fw.id, "update", diff)
    try:
        await session.commit()
    except IntegrityError as exc:
        raise HTTPException(409, detail="Name already exists") from exc
    await session.refresh(fw)
    return SophosRead.model_validate(fw)


async def cleanup_shared_rows(session: AsyncSession, fw_id: uuid.UUID) -> None:
    """清掉這台寫進**共用表**的列（NAT、VPN、ARP 證據…；只清自己的，不 commit）。"""
    from app.services.integration_cleanup import forget_instance
    await forget_instance(session, source="sophos", source_id=fw_id)


@router.delete("/{fw_id}", status_code=204)
async def delete_firewall(
    fw_id: uuid.UUID, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    fw = await _get_or_404(session, fw_id)
    await cleanup_shared_rows(session, fw_id)
    await session.delete(fw)
    await _audit(session, user, request, fw_id, "delete", {})
    await session.commit()


@router.post("/{fw_id}/test")
async def test_firewall(
    fw_id: uuid.UUID, session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """連線診斷：登入，再逐實體回報是否可讀與筆數。"""
    fw = await _get_or_404(session, fw_id)
    try:
        return await svc.diagnose(fw)
    except svc.SophosError as exc:
        raise HTTPException(502, detail=detail_of(exc, "sophos_error")) from exc


@router.post("/{fw_id}/sync")
async def trigger_sync(
    fw_id: uuid.UUID, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """非同步 —— 立刻回 task_id，同步在背景跑。"""
    fw = await _get_or_404(session, fw_id)
    actor_user_id, fw_name = user.id, fw.name
    actor_ip = request.client.host if request.client else None
    actor_ua = request.headers.get("user-agent")
    request_id = getattr(request.state, "request_id", None)

    async def _runner(sess: AsyncSession, _task: Any) -> dict[str, Any]:
        obj = await sess.get(SophosFirewall, fw_id)
        if obj is None:
            raise RuntimeError("Sophos firewall disappeared")
        summary = await svc.sync_instance(sess, obj)
        await append_audit(
            sess, actor_user_id=str(actor_user_id), actor_ip=actor_ip, actor_user_agent=actor_ua,
            object_type="sophos_firewall", object_id=str(fw_id), action="sync",
            diff={k: str(v) for k, v in summary.items()}, request_id=request_id,
        )
        await sess.commit()
        return summary

    task = await spawn_task(
        session=session, kind="sophos.sync", target_type="sophos_firewall",
        target_id=fw_id, target_label=fw_name, actor_user_id=actor_user_id, runner=_runner,
    )
    return {"task_id": str(task.id), "status": task.status, "queued_at": task.queued_at.isoformat()}


# ─────────────────── 唯讀檢視（規則 / 主機物件）───────────────────
@view_router.get("/{fw_id}/rules")
async def list_rules(
    fw_id: uuid.UUID, session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    # 依 position 排序：SFOS 由上而下比對，順序本身就是語意
    rows = (await session.execute(select(SophosRule).where(SophosRule.firewall_id == fw_id)
                                  .order_by(SophosRule.position, SophosRule.name))).scalars().all()
    return {"items": [{
        "id": str(r.id), "name": r.name, "position": r.position, "policy_type": r.policy_type,
        "action": r.action, "disabled": r.disabled, "source_zones": r.source_zones, "dest_zones": r.dest_zones,
        "source": r.source, "destination": r.destination, "service": r.service, "description": r.description,
    } for r in rows]}


@view_router.get("/{fw_id}/hosts")
async def list_hosts(
    fw_id: uuid.UUID, session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    rows = (await session.execute(select(SophosHostObject).where(SophosHostObject.firewall_id == fw_id)
                                  .order_by(SophosHostObject.kind, SophosHostObject.name))).scalars().all()
    return {"items": [{
        "id": str(r.id), "name": r.name, "kind": r.kind, "obj_type": r.obj_type, "value": r.value,
        "members": r.members, "description": r.description,
    } for r in rows]}
