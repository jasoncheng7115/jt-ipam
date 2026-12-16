"""拓樸圖的儲存版面與預設（客戶 2026-12-16；使用者：「每個人跟全站兩種都要」）。

  GET    /api/v1/topology/layouts?view=l3   看得到的版面（自己的＋全站的）、我的預設、全站預設、實際會套用的
  GET    /api/v1/topology/layouts/{id}      含座標
  POST   /api/v1/topology/layouts           建立（shared=true 是全站版面，限管理員）
  PUT    /api/v1/topology/layouts/default   設定或清除預設（scope=me 自己；scope=site 全站，限管理員）
  PUT    /api/v1/topology/layouts/{id}      改名稱或覆寫座標（個人＝本人；全站＝管理員）
  DELETE /api/v1/topology/layouts/{id}      刪除（同上；以它為預設的跟著清掉）
看拓樸要過 forbid_zero_visibility，這裡一樣。別人的個人版面一律回 404（不透露存在）。說明見 app/models/topology_layout.py。
"""
from __future__ import annotations

import math
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import CurrentUser, forbid_zero_visibility
from app.core.audit import append_audit
from app.core.db import get_session
from app.core.ui_error import ui_detail
from app.models.topology_layout import VIEWS, TopologyLayout, TopologyLayoutDefault
from app.models.user import User
from app.schemas.base import StrictModel

router = APIRouter(prefix="/topology/layouts", tags=["topology"], dependencies=[Depends(forbid_zero_visibility)])

View = Literal["l3", "l2", "switch", "auto"]
MAX_NODES = 20000
MAX_COORD = 1e7
MAX_PER_OWNER = 50                   # 每人（或全站）每種檢視最多幾個版面
assert set(VIEWS) == {"l3", "l2", "switch", "auto"}


def _check_positions(v: dict[str, Any]) -> dict[str, list[float]]:
    if len(v) > MAX_NODES:
        raise ValueError(f"at most {MAX_NODES} nodes")
    out: dict[str, list[float]] = {}
    for k, p in v.items():
        if not k or len(k) > 128:
            raise ValueError("node id must be 1 to 128 characters")
        if (not isinstance(p, list) or len(p) != 2
                or not all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in p)
                or not all(math.isfinite(c) and abs(c) <= MAX_COORD for c in p)):
            raise ValueError("each position is [x, y] with finite numbers")
        out[k] = [float(p[0]), float(p[1])]
    return out


class LayoutIn(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=100)]
    view: View
    positions: dict[str, Any]
    shared: bool = False

    _pos = field_validator("positions")(_check_positions)

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name is empty")
        return v


class LayoutPatch(StrictModel):
    name: Annotated[str | None, Field(min_length=1, max_length=100)] = None
    positions: dict[str, Any] | None = None

    @field_validator("positions")
    @classmethod
    def _pos(cls, v: dict[str, Any] | None) -> dict[str, list[float]] | None:
        return None if v is None else _check_positions(v)


class DefaultIn(StrictModel):
    view: View
    layout_id: uuid.UUID | None
    scope: Literal["me", "site"] = "me"


def _item(lay: TopologyLayout, user: User, *, positions: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": str(lay.id), "name": lay.name, "view": lay.view, "shared": lay.owner_id is None,
        "mine": lay.owner_id == user.id, "updated_by": lay.updated_by, "node_count": len(lay.positions or {}),
        "updated_at": lay.updated_at.isoformat() if isinstance(lay.updated_at, datetime) else None,
        "can_edit": lay.owner_id == user.id or (lay.owner_id is None and user.is_admin),
    }
    if positions:
        out["positions"] = lay.positions
    return out


async def _visible(session: AsyncSession, user: User, layout_id: uuid.UUID) -> TopologyLayout:
    lay = await session.get(TopologyLayout, layout_id)
    if lay is None or (lay.owner_id is not None and lay.owner_id != user.id):
        raise HTTPException(404, detail=ui_detail("topology_layout_not_found", "找不到這個版面"))
    return lay


def _require_edit(lay: TopologyLayout, user: User) -> None:
    if lay.owner_id is None and not user.is_admin:
        raise HTTPException(403, detail=ui_detail("topology_layout_site_admin_only", "全站版面只有管理員能修改"))


async def _audit(session: AsyncSession, request: Request, user: User, action: str, lay_id: uuid.UUID | None,
                 diff: dict[str, Any]) -> None:
    await append_audit(
        session, actor_user_id=str(user.id), actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"), request_id=getattr(request.state, "request_id", None),
        object_type="topology_layout", object_id=str(lay_id) if lay_id else None, action=action, diff=diff)


async def _default_id(session: AsyncSession, view: str, user_id: uuid.UUID | None) -> str | None:
    cond = TopologyLayoutDefault.user_id == user_id if user_id else TopologyLayoutDefault.user_id.is_(None)
    v = await session.scalar(select(TopologyLayoutDefault.layout_id).where(
        TopologyLayoutDefault.view == view, cond))
    return str(v) if v else None


@router.get("")
async def list_layouts(user: CurrentUser, session: Annotated[AsyncSession, Depends(get_session)],
                       view: Annotated[View, Query()]) -> dict[str, Any]:
    rows = (await session.execute(select(TopologyLayout).where(
        TopologyLayout.view == view, or_(TopologyLayout.owner_id.is_(None), TopologyLayout.owner_id == user.id))
        .order_by(TopologyLayout.owner_id.is_(None).desc(), TopologyLayout.name))).scalars().all()
    mine, site = await _default_id(session, view, user.id), await _default_id(session, view, None)
    return {"items": [_item(r, user) for r in rows], "my_default": mine, "site_default": site,
            "effective": mine or site}


@router.get("/{layout_id}")
async def get_layout(layout_id: uuid.UUID, user: CurrentUser,
                     session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, Any]:
    return _item(await _visible(session, user, layout_id), user, positions=True)


@router.post("", status_code=201)
async def create_layout(payload: LayoutIn, user: CurrentUser, request: Request,
                        session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, Any]:
    if payload.shared and not user.is_admin:
        raise HTTPException(403, detail=ui_detail("topology_layout_site_admin_only", "全站版面只有管理員能建立"))
    owner = None if payload.shared else user.id
    cnt = await session.scalar(select(func.count()).select_from(TopologyLayout).where(
        TopologyLayout.view == payload.view,
        TopologyLayout.owner_id.is_(None) if owner is None else TopologyLayout.owner_id == owner))
    if (cnt or 0) >= MAX_PER_OWNER:
        raise HTTPException(400, detail=ui_detail("topology_layout_limit", f"每種檢視最多 {MAX_PER_OWNER} 個版面",
                                                  max=MAX_PER_OWNER))
    lay = TopologyLayout(name=payload.name, view=payload.view, positions=payload.positions, owner_id=owner,
                         updated_by=user.username)
    session.add(lay)
    await session.flush()
    await _audit(session, request, user, "create", lay.id, {"name": lay.name, "view": lay.view,
                                                            "shared": owner is None, "nodes": len(lay.positions)})
    await session.commit()
    await session.refresh(lay)
    return _item(lay, user, positions=True)


@router.put("/default")
async def set_default(payload: DefaultIn, user: CurrentUser, request: Request,
                      session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, Any]:
    if payload.scope == "site" and not user.is_admin:
        raise HTTPException(403, detail=ui_detail("topology_layout_site_admin_only", "全站預設只有管理員能設定"))
    if payload.layout_id is not None:
        lay = await _visible(session, user, payload.layout_id)
        if lay.view != payload.view:
            raise HTTPException(400, detail=ui_detail("topology_layout_view_mismatch", "這個版面是另一種檢視方式的"))
        if payload.scope == "site" and lay.owner_id is not None:
            raise HTTPException(400, detail=ui_detail(
                "topology_layout_not_shared", "全站預設要用全站版面（個人版面其他人看不到）"))
    owner = user.id if payload.scope == "me" else None
    cond = TopologyLayoutDefault.user_id == owner if owner else TopologyLayoutDefault.user_id.is_(None)
    cur = (await session.execute(select(TopologyLayoutDefault).where(
        TopologyLayoutDefault.view == payload.view, cond))).scalars().first()
    if payload.layout_id is None:
        if cur is not None:
            await session.delete(cur)
    elif cur is None:
        session.add(TopologyLayoutDefault(user_id=owner, view=payload.view, layout_id=payload.layout_id))
    else:
        cur.layout_id = payload.layout_id
    await _audit(session, request, user, "set_default", payload.layout_id,
                 {"view": payload.view, "scope": payload.scope})
    await session.commit()
    mine, site = await _default_id(session, payload.view, user.id), await _default_id(session, payload.view, None)
    return {"my_default": mine, "site_default": site, "effective": mine or site}


@router.put("/{layout_id}")
async def update_layout(layout_id: uuid.UUID, payload: LayoutPatch, user: CurrentUser, request: Request,
                        session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, Any]:
    lay = await _visible(session, user, layout_id)
    _require_edit(lay, user)
    diff: dict[str, Any] = {}
    if payload.name is not None and payload.name.strip() and payload.name.strip() != lay.name:
        diff["name"] = [lay.name, payload.name.strip()]
        lay.name = payload.name.strip()
    if payload.positions is not None:
        lay.positions = payload.positions
        diff["nodes"] = len(payload.positions)
    lay.updated_by = user.username
    await _audit(session, request, user, "update", lay.id, diff)
    await session.commit()
    await session.refresh(lay)
    return _item(lay, user, positions=True)


@router.delete("/{layout_id}", status_code=204)
async def delete_layout(layout_id: uuid.UUID, user: CurrentUser, request: Request,
                        session: Annotated[AsyncSession, Depends(get_session)]) -> Response:
    lay = await _visible(session, user, layout_id)
    _require_edit(lay, user)
    await _audit(session, request, user, "delete", lay.id, {"name": lay.name, "view": lay.view,
                                                            "shared": lay.owner_id is None})
    await session.delete(lay)
    await session.commit()
    return Response(status_code=204)
