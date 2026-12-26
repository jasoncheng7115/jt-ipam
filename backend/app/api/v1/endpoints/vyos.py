"""VyOS 整合 endpoints（admin only；規則與群組的唯讀檢視給全域讀取）。

`/test` 回「連線診斷」：版本、金鑰對不對，再逐項回報讀不讀得到與筆數。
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
from app.models.vyos import VyOSGroup, VyOSRouter, VyOSRule
from app.schemas.base import Paginated
from app.schemas.vyos import VyOSCreate, VyOSRead, VyOSUpdate
from app.services import vyos as svc
from app.services.background_tasks import spawn_task

router = APIRouter(prefix="/vyos", tags=["vyos"], dependencies=[Depends(require_admin)])
# 規則 / 主機物件屬「全域基礎設施資料」→ 唯讀檢視給具全域讀取權者
view_router = APIRouter(prefix="/vyos", tags=["vyos"], dependencies=[Depends(firewall_scope)])


async def _get_or_404(session: AsyncSession, fw_id: uuid.UUID) -> VyOSRouter:
    fw = await session.get(VyOSRouter, fw_id)
    if fw is None:
        raise HTTPException(404, detail="Not found")
    return fw


async def _audit(session: AsyncSession, user: Any, request: Request, fw_id: uuid.UUID, action: str,
                 diff: dict[str, Any]) -> None:
    await append_audit(
        session, actor_user_id=str(user.id), actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"), object_type="vyos_router",
        object_id=str(fw_id), action=action, diff=diff, request_id=getattr(request.state, "request_id", None))


# 實例清單掛 view_router（全域讀取）：唯讀檢視頁要用它列出可選的路由器。回應不含金鑰。
@view_router.get("", response_model=Paginated[VyOSRead])
async def list_firewalls(
    session: Annotated[AsyncSession, Depends(get_session)],
    scope: FirewallScope,
    page: int = Query(1, ge=1, le=10_000),
    page_size: int = Query(50, ge=1, le=500),
) -> Paginated[VyOSRead]:
    cond = true() if scope is None else in_values(VyOSRouter.id, scope)
    rows = list((await session.execute(select(VyOSRouter).where(cond).order_by(VyOSRouter.name)
                                       .offset((page - 1) * page_size).limit(page_size))).scalars().all())
    total = int(await session.scalar(select(func.count()).select_from(VyOSRouter).where(cond)) or 0)
    return Paginated[VyOSRead](items=[VyOSRead.model_validate(r) for r in rows],
                                 total=total, page=page, page_size=page_size)


@router.post("", response_model=VyOSRead, status_code=status.HTTP_201_CREATED)
async def create_firewall(
    payload: VyOSCreate, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> VyOSRead:
    data = payload.model_dump(exclude={"api_key"})
    data["api_url"] = str(data["api_url"]).rstrip("/")
    fw = VyOSRouter(**data, api_key_enc=b"placeholder", api_key_nonce=b"placeholder")
    session.add(fw)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise HTTPException(409, detail="Name already exists") from exc
    # 金鑰的 AAD 綁這一列的 id → 必須先 flush 拿到 id 才能加密
    fw.api_key_enc, fw.api_key_nonce = svc.encrypt_api_key(fw.id, payload.api_key)
    await session.flush()
    await _audit(session, user, request, fw.id, "create", {"name": fw.name, "api_url": fw.api_url})
    await session.commit()
    await session.refresh(fw)
    return VyOSRead.model_validate(fw)


@router.patch("/{fw_id}", response_model=VyOSRead)
async def update_firewall(
    fw_id: uuid.UUID, payload: VyOSUpdate, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> VyOSRead:
    fw = await _get_or_404(session, fw_id)
    data = payload.model_dump(exclude_unset=True)
    new_key = data.pop("api_key", None)
    for k, v in data.items():
        if k == "api_url" and v is not None:
            v = str(v).rstrip("/")
        setattr(fw, k, v)
    if new_key:
        fw.api_key_enc, fw.api_key_nonce = svc.encrypt_api_key(fw.id, new_key)
    diff = {k: str(v) for k, v in data.items()}
    if new_key:
        diff["api_key"] = "changed"   # 稽核只記「換過」，不是金鑰本身
    await _audit(session, user, request, fw.id, "update", diff)
    try:
        await session.commit()
    except IntegrityError as exc:
        raise HTTPException(409, detail="Name already exists") from exc
    await session.refresh(fw)
    return VyOSRead.model_validate(fw)


async def cleanup_shared_rows(session: AsyncSession, fw_id: uuid.UUID) -> None:
    """清掉這台寫進**共用表**的列（NAT、VPN、ARP 證據…；只清自己的，不 commit）。"""
    from app.services.integration_cleanup import forget_instance
    await forget_instance(session, source="vyos", source_id=fw_id)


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
    """連線診斷：版本、金鑰，再逐項回報是否可讀與筆數。"""
    fw = await _get_or_404(session, fw_id)
    try:
        return await svc.diagnose(fw)
    except svc.VyOSError as exc:
        raise HTTPException(502, detail=detail_of(exc, "vyos_error")) from exc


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
        obj = await sess.get(VyOSRouter, fw_id)
        if obj is None:
            raise RuntimeError("VyOS router disappeared")
        summary = await svc.sync_instance(sess, obj)
        await append_audit(
            sess, actor_user_id=str(actor_user_id), actor_ip=actor_ip, actor_user_agent=actor_ua,
            object_type="vyos_router", object_id=str(fw_id), action="sync",
            diff={k: str(v) for k, v in summary.items()}, request_id=request_id,
        )
        await sess.commit()
        return summary

    task = await spawn_task(
        session=session, kind="vyos.sync", target_type="vyos_router",
        target_id=fw_id, target_label=fw_name, actor_user_id=actor_user_id, runner=_runner,
    )
    return {"task_id": str(task.id), "status": task.status, "queued_at": task.queued_at.isoformat()}


# ─────────────────── 唯讀檢視（規則 / 群組）───────────────────
@view_router.get("/{fw_id}/rules")
async def list_rules(
    fw_id: uuid.UUID, session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    # 規則集內依編號排序：VyOS 由小到大比對，編號本身就是順序
    rows = (await session.execute(select(VyOSRule).where(VyOSRule.router_id == fw_id)
                                  .order_by(VyOSRule.ruleset, VyOSRule.number))).scalars().all()
    return {"items": [{
        "id": str(r.id), "ruleset": r.ruleset, "number": r.number, "action": r.action, "disabled": r.disabled,
        "description": r.description, "source": r.source, "destination": r.destination, "protocol": r.protocol,
        "dst_port": r.dst_port,
    } for r in rows]}


@view_router.get("/{fw_id}/groups")
async def list_groups(
    fw_id: uuid.UUID, session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    rows = (await session.execute(select(VyOSGroup).where(VyOSGroup.router_id == fw_id)
                                  .order_by(VyOSGroup.kind, VyOSGroup.name))).scalars().all()
    return {"items": [{
        "id": str(r.id), "name": r.name, "kind": r.kind, "members": r.members, "description": r.description,
    } for r in rows]}
