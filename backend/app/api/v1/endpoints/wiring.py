"""機櫃接線圖（0285）：讀幾座機櫃的埠與線、接一批線、記住手動調整過的走線。"""
from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import CurrentUser, require_admin, require_global_read
from app.core.audit import append_audit
from app.core.db import get_session
from app.models.physical import Cable, DevicePowerPort
from app.schemas.base import StrictModel
from app.services import wiring_power
from app.services.permission import visible_ids
from app.services.wiring import MAX_LINKS, End, connect_many, move_end, overview

router = APIRouter(tags=["wiring"], dependencies=[Depends(require_global_read)])


class CableRoute(StrictModel):
    """接線圖上的畫法。長度單位是 mm（以機櫃為準），所以縮放、匯出都一樣。"""
    shape: Literal["side", "horizontal", "direct", "orthogonal"] | None = None
    #: 跨機櫃時從上面繞、下面繞，或直接拉過去；沒填＝照畫面上的整體設定
    cross: Literal["over", "under", "direct"] | None = None
    #: 從哪一側走；以畫這條線的那一面看過去的左右為準
    side: Literal["left", "right"] | None = None
    #: 直的那一段離設備區邊緣多遠；A 端、B 端橫的那一段離插孔中心多遠（向下為正）
    out_mm: Annotated[float | None, Field(ge=-500, le=2000)] = None
    a_mm: Annotated[float | None, Field(ge=-2500, le=2500)] = None
    b_mm: Annotated[float | None, Field(ge=-2500, le=2500)] = None


class WiringEnd(StrictModel):
    """已登錄的埠給 port_id；圖上還沒登錄成埠的孔給 device_id 與 model_port，接線時一併登錄。"""
    port_id: uuid.UUID | None = None
    device_id: uuid.UUID | None = None
    model_port: Annotated[str | None, Field(min_length=1, max_length=128)] = None
    #: 設備圖上有、型號資料沒列名稱的孔（model_port 寫成 `@rear:x,y`）：新登錄的埠叫什麼
    name: Annotated[str | None, Field(max_length=128)] = None

    @model_validator(mode="after")
    def _one_way(self) -> WiringEnd:
        hole = (self.device_id is not None, self.model_port is not None)
        if hole != ((False, False) if self.port_id else (True, True)):
            raise ValueError("give either port_id, or device_id with model_port")
        return self


class WiringLink(StrictModel):
    a: WiringEnd
    b: WiringEnd
    label: Annotated[str | None, Field(max_length=128)] = None


class ConnectMany(StrictModel):
    links: Annotated[list[WiringLink], Field(min_length=1, max_length=MAX_LINKS)]
    type: Annotated[str | None, Field(max_length=32)] = None
    color: Annotated[str | None, Field(max_length=16)] = None
    length_m: Annotated[float | None, Field(ge=0, le=9999)] = None
    description: Annotated[str | None, Field(max_length=1024)] = None
    status: Literal["planned", "connected"] = "connected"


async def _audit(session: AsyncSession, user: CurrentUser, request: Request, cable_id: uuid.UUID, action: str, diff: dict[str, Any],
                 kind: str = "cable") -> None:
    await append_audit(session, actor_user_id=str(user.id), actor_ip=request.client.host if request.client else None,
                       actor_user_agent=request.headers.get("user-agent"), object_type=kind, object_id=str(cable_id),
                       action=action, diff=diff, request_id=getattr(request.state, "request_id", None))


@router.get("/wiring")
async def get_wiring(
    user: CurrentUser, session: Annotated[AsyncSession, Depends(get_session)],
    rack_id: Annotated[list[uuid.UUID], Query(min_length=1, max_length=8)],
) -> dict[str, Any]:
    """這幾座機櫃的埠與線。只讀，不寫入任何東西。"""
    vis = await visible_ids(session, user=user, object_type="rack")
    if vis is not None and any(r not in vis for r in rack_id):
        raise HTTPException(404, detail="Rack not found")
    return await overview(session, user, rack_id)


@router.post("/wiring/connect", status_code=201, dependencies=[Depends(require_admin)])
async def post_connect(
    payload: ConnectMany, user: CurrentUser, request: Request, session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """一次接好一批線（同一個交易）：有一條不能接，整批都不建。"""
    attrs = payload.model_dump(exclude={"links"})
    made = await connect_many(session, [{"a": End(**x.a.model_dump()), "b": End(**x.b.model_dump()), "label": x.label} for x in payload.links], attrs)
    for c, x in zip(made, payload.links, strict=True):
        await _audit(session, user, request, c.id, "create", {**attrs, **x.model_dump(mode="json", exclude_none=True), "batch": len(made)})
    await session.commit()
    return {"created": len(made), "cable_ids": [str(c.id) for c in made]}


@router.put("/cables/{cable_id}/ends/{side}", dependencies=[Depends(require_admin)])
async def put_end(
    cable_id: uuid.UUID, side: Literal["A", "B"], payload: WiringEnd, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """把這條線的一端改接到別的埠或圖上的孔；另一端、線標、類型都不變。"""
    obj = await session.scalar(select(Cable).where(Cable.id == cable_id).with_for_update())
    if obj is None:
        raise HTTPException(404, detail="Cable not found")
    diff = await move_end(session, obj, side, End(**payload.model_dump()))
    if diff:
        await _audit(session, user, request, cable_id, "update", diff)
    await session.commit()
    return {"changed": bool(diff), "from_port_id": diff.get("from_port_id")}


@router.put("/cables/{cable_id}/route", dependencies=[Depends(require_admin)])
async def put_route(
    cable_id: uuid.UUID, payload: CableRoute, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """記住這條線調整過的走線；全部留空＝恢復自動。只影響畫法：兩端、狀態、來源（自動推斷）都不變。"""
    obj = await session.get(Cable, cable_id)
    if obj is None:
        raise HTTPException(404, detail="Cable not found")
    obj.route = payload.model_dump(exclude_none=True) or None
    await _audit(session, user, request, cable_id, "update", {"route": obj.route})
    await session.commit()
    return {"route": obj.route}


# ─── 電力線：插座 → 電源（一條線就是一顆電源接在哪個插座，id 用電源的 id） ───
class PowerLink(StrictModel):
    outlet: WiringEnd
    inlet: WiringEnd


class PinHole(StrictModel):
    """`hole` 留空＝取消指定；這時有給 `rack_id`（含 null）就把插座放回原來的機櫃（指定時回的 `previous_rack_id`）。"""
    hole: WiringEnd | None = None
    rack_id: uuid.UUID | None = None


async def _line(session: AsyncSession, port_id: uuid.UUID) -> DevicePowerPort:
    obj = await session.scalar(select(DevicePowerPort).where(DevicePowerPort.id == port_id).with_for_update())
    if obj is None:
        raise HTTPException(404, detail="Power port not found")
    return obj


@router.post("/wiring/power", status_code=201, dependencies=[Depends(require_admin)])
async def post_power(
    payload: PowerLink, user: CurrentUser, request: Request, session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """把一顆電源接到一個插座；圖上還沒登錄的插座與電源一併登錄。"""
    p = await wiring_power.connect(session, End(**payload.outlet.model_dump()), End(**payload.inlet.model_dump()))
    await _audit(session, user, request, p.id, "update", {"outlet_id": str(p.outlet_id)}, "device_power_port")
    await session.commit()
    return {"id": str(p.id), "outlet_id": str(p.outlet_id)}


@router.put("/wiring/power/{port_id}/ends/{side}", dependencies=[Depends(require_admin)])
async def put_power_end(
    port_id: uuid.UUID, side: Literal["A", "B"], payload: WiringEnd, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """改接電力線的一端：A＝插座、B＝電源。回這條線現在的 id 與原本的那一端（復原用）。"""
    line = await _line(session, port_id)
    was = str(line.outlet_id) if side == "A" and line.outlet_id else str(port_id)
    now = await wiring_power.move(session, line, side, End(**payload.model_dump()))
    changed = was != (str(now.outlet_id) if side == "A" else str(now.id))
    if changed:
        await _audit(session, user, request, now.id, "update", {"side": side, "from": was, "outlet_id": str(now.outlet_id)}, "device_power_port")
    await session.commit()
    return {"changed": changed, "id": str(now.id), "from_port_id": was}


@router.delete("/wiring/power/{port_id}", status_code=204, dependencies=[Depends(require_admin)])
async def delete_power(
    port_id: uuid.UUID, user: CurrentUser, request: Request, session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    """拔掉這條電力線；插座與電源都留著。"""
    line = await _line(session, port_id)
    await _audit(session, user, request, line.id, "update", {"from": str(line.outlet_id), "outlet_id": None}, "device_power_port")
    line.outlet_id = line.route = None
    await session.commit()


@router.put("/wiring/power/{port_id}/route", dependencies=[Depends(require_admin)])
async def put_power_route(
    port_id: uuid.UUID, payload: CableRoute, user: CurrentUser, request: Request, session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """記住電力線調整過的走線；全部留空＝恢復自動。"""
    line = await _line(session, port_id)
    line.route = payload.model_dump(exclude_none=True) or None
    await _audit(session, user, request, line.id, "update", {"route": line.route}, "device_power_port")
    await session.commit()
    return {"route": line.route}


@router.put("/wiring/power-holes/{kind}/{port_id}", dependencies=[Depends(require_admin)])
async def put_power_hole(
    kind: Literal["outlet", "power"], port_id: uuid.UUID, payload: PinHole, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """指定這個插座（或電源）是圖上的哪一孔；線不變。"""
    diff = await wiring_power.pin(session, kind, port_id, End(**payload.hole.model_dump()) if payload.hole else None,
                                  rack=(payload.rack_id,) if "rack_id" in payload.model_fields_set else None)
    await _audit(session, user, request, port_id, "update", diff, "power_outlet" if kind == "outlet" else "device_power_port")
    await session.commit()
    return diff
