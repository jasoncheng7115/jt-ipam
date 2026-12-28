"""機櫃找空位與預留。讀取依機櫃權限；預留要機櫃的寫入權；從預留放入裝置還要那台裝置的寫入權。"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import AwareDatetime, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import CurrentUser
from app.api.v1.write_guards import can_write, require_visible
from app.core.audit import append_audit
from app.core.db import get_session
from app.core.sqlin import in_values
from app.core.ui_error import detail_of
from app.models.customer import Customer
from app.models.device import Device
from app.models.device_model import DeviceModel
from app.models.location import Rack
from app.models.rack_reservation import RackReservation
from app.models.user import User
from app.schemas.base import StrictModel
from app.services import rack_space
from app.services.permission import has_global_read, visible_ids
from app.services.rack import RackPlacementError

router = APIRouter(tags=["racks"])
Session = Annotated[AsyncSession, Depends(get_session)]
Face = Literal["front", "rear"]


class FindSpace(StrictModel):
    u_size: Annotated[int, Field(ge=1, le=60)]
    #: 不給＝前後都要空（整台深度的設備）
    rack_face: Face | None = None
    power_w: Annotated[int | None, Field(ge=0, le=1_000_000)] = None
    location_id: uuid.UUID | None = None
    limit: Annotated[int, Field(ge=1, le=200)] = 50


class ReservationWrite(StrictModel):
    rack_id: uuid.UUID
    u_position: Annotated[int, Field(ge=1, le=99)]
    u_size: Annotated[int, Field(ge=1, le=99)]
    rack_face: Face | None = None
    name: Annotated[str, Field(min_length=1, max_length=128)]
    device_model_id: uuid.UUID | None = None
    customer_id: uuid.UUID | None = None
    planning_w: Annotated[int | None, Field(ge=0, le=1_000_000)] = None
    expires_at: AwareDatetime | None = None
    description: Annotated[str | None, Field(max_length=1024)] = None


class ReservationPatch(StrictModel):
    u_position: Annotated[int | None, Field(ge=1, le=99)] = None
    u_size: Annotated[int | None, Field(ge=1, le=99)] = None
    rack_face: Face | None = None
    name: Annotated[str | None, Field(min_length=1, max_length=128)] = None
    device_model_id: uuid.UUID | None = None
    customer_id: uuid.UUID | None = None
    planning_w: Annotated[int | None, Field(ge=0, le=1_000_000)] = None
    expires_at: AwareDatetime | None = None
    description: Annotated[str | None, Field(max_length=1024)] = None


class ReservationRead(StrictModel):
    id: uuid.UUID
    rack_id: uuid.UUID
    rack_name: str | None = None
    u_position: int
    u_size: int
    rack_face: str | None
    name: str
    device_model_id: uuid.UUID | None
    device_model: str | None = None
    customer_id: uuid.UUID | None
    customer_name: str | None = None
    planning_w: int | None
    expires_at: datetime | None
    expired: bool = False
    description: str | None
    created_by: uuid.UUID | None = None
    created_by_name: str | None = None
    created_at: datetime


async def _views(session: AsyncSession, user: Any, rows: list[RackReservation]) -> list[ReservationRead]:
    if not rows:
        return []

    async def names(model: Any, col: Any, ids: set[Any]) -> dict[Any, str]:
        ids.discard(None)
        return dict((await session.execute(select(model.id, col).where(in_values(model.id, ids)))).all()) if ids else {}  # type: ignore[arg-type]

    racks = await names(Rack, Rack.name, {r.rack_id for r in rows})
    vis = await visible_ids(session, user=user, object_type="customer")
    custs = await names(Customer, Customer.name, {r.customer_id for r in rows if vis is None or r.customer_id in vis})
    users = await names(User, User.username, {r.created_by for r in rows})
    models = await names(DeviceModel, DeviceModel.manufacturer + " " + DeviceModel.model, {r.device_model_id for r in rows})
    now = datetime.now().astimezone()
    out = []
    for r in rows:
        v = ReservationRead.model_validate(r)
        v.rack_name, v.customer_name = racks.get(r.rack_id), custs.get(r.customer_id)
        v.created_by_name, v.device_model = users.get(r.created_by), models.get(r.device_model_id)
        v.expired = r.expires_at is not None and r.expires_at <= now
        out.append(v)
    return out


async def _audit(session: AsyncSession, user: Any, request: Request, action: str, r: RackReservation, diff: dict[str, Any]) -> None:
    await append_audit(
        session, actor_user_id=str(user.id), actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"), object_type="rack_reservation", object_id=str(r.id),
        action=action, diff={"rack_id": str(r.rack_id), "name": r.name, **diff},
        request_id=getattr(request.state, "request_id", None))


async def _rack_for_write(session: AsyncSession, user: Any, rack_id: uuid.UUID) -> Rack:
    """看不到的機櫃跟不存在一樣（404）；看得到但不能改回 403。並鎖住那一列，兩個人同時預留同一段時後到的會被擋。"""
    await require_visible(session, user, "rack", rack_id, not_found="Rack not found")
    if not await can_write(session, user, "rack", rack_id):
        raise HTTPException(403, detail="Write permission on the rack is required")
    rack = await session.get(Rack, rack_id, with_for_update=True)
    if rack is None:
        raise HTTPException(404, detail="Rack not found")
    return rack


async def _refs(session: AsyncSession, user: Any, data: dict[str, Any]) -> None:
    if data.get("customer_id"):
        await require_visible(session, user, "customer", data["customer_id"], not_found="customer not found")
        if await session.get(Customer, data["customer_id"]) is None:
            raise HTTPException(404, detail="customer not found")
    if data.get("device_model_id") and await session.get(DeviceModel, data["device_model_id"]) is None:
        raise HTTPException(404, detail="Device model not found")


@router.post("/racks/find-space")
async def find_space(payload: FindSpace, user: CurrentUser, session: Session) -> dict[str, Any]:
    """找放得下的機櫃（只查詢，不寫入）。電力資料是全域資料，沒有權限的帳號 `power` 是 null。"""
    if payload.location_id is not None:
        await require_visible(session, user, "location", payload.location_id, not_found="location not found")
    vis = await visible_ids(session, user=user, object_type="rack")
    return await rack_space.find_space(
        session, u_size=payload.u_size, rack_face=payload.rack_face, power_w=payload.power_w,
        location_id=payload.location_id, visible_racks=None if vis is None else set(vis),
        with_power=await has_global_read(session, user), limit=payload.limit)


@router.get("/rack-reservations", response_model=list[ReservationRead])
async def list_reservations(user: CurrentUser, session: Session, rack_id: uuid.UUID | None = Query(None),
                            include_expired: bool = Query(False)) -> list[ReservationRead]:
    q = select(RackReservation)
    vis = await visible_ids(session, user=user, object_type="rack")
    if vis is not None:
        q = q.where(in_values(RackReservation.rack_id, vis))
    if rack_id is not None:
        q = q.where(RackReservation.rack_id == rack_id)
    if not include_expired:
        q = q.where(rack_space.active())
    rows = list((await session.execute(q.order_by(RackReservation.expires_at.asc().nulls_last(),
                                                  RackReservation.name).limit(1000))).scalars())
    return await _views(session, user, rows)


@router.post("/rack-reservations", response_model=ReservationRead, status_code=201)
async def create_reservation(payload: ReservationWrite, user: CurrentUser, request: Request, session: Session) -> ReservationRead:
    rack = await _rack_for_write(session, user, payload.rack_id)
    data = payload.model_dump()
    await _refs(session, user, data)
    try:
        await rack_space.assert_reservable(session, rack, u_position=payload.u_position, u_size=payload.u_size,
                                           rack_face=payload.rack_face)
    except RackPlacementError as exc:
        raise HTTPException(409, detail=detail_of(exc, "rack_placement_error")) from exc
    r = RackReservation(**data, created_by=user.id)
    session.add(r)
    await session.flush()
    await _audit(session, user, request, "create", r, {"after": payload.model_dump(mode="json")})
    await session.commit()
    await session.refresh(r)
    return (await _views(session, user, [r]))[0]


async def _get(session: AsyncSession, user: Any, rid: uuid.UUID) -> tuple[RackReservation, Rack]:
    r = await session.get(RackReservation, rid)
    if r is None:
        raise HTTPException(404, detail="Reservation not found")
    try:
        return r, await _rack_for_write(session, user, r.rack_id)
    except HTTPException as exc:
        if exc.status_code == 404:
            raise HTTPException(404, detail="Reservation not found") from exc
        raise


@router.patch("/rack-reservations/{reservation_id}", response_model=ReservationRead)
async def update_reservation(reservation_id: uuid.UUID, payload: ReservationPatch, user: CurrentUser, request: Request, session: Session) -> ReservationRead:
    r, rack = await _get(session, user, reservation_id)
    ch = {k: v for k, v in payload.model_dump(exclude_unset=True).items()
          if not (v is None and k in ("u_position", "u_size", "name"))}
    await _refs(session, user, ch)
    for k, v in ch.items():
        setattr(r, k, v)
    if not (r.expires_at is not None and r.expires_at <= datetime.now().astimezone()):
        try:
            # 延長已經過期的預留時，那段可能已經放了別的東西：照新增的規則重新檢查
            await rack_space.assert_reservable(session, rack, u_position=r.u_position, u_size=r.u_size,
                                               rack_face=r.rack_face, exclude_id=r.id)
        except RackPlacementError as exc:
            await session.rollback()
            raise HTTPException(409, detail=detail_of(exc, "rack_placement_error")) from exc
    await _audit(session, user, request, "update", r, {"changes": payload.model_dump(mode="json", exclude_unset=True)})
    await session.commit()
    await session.refresh(r)
    return (await _views(session, user, [r]))[0]


@router.delete("/rack-reservations/{reservation_id}", status_code=204)
async def delete_reservation(reservation_id: uuid.UUID, user: CurrentUser, request: Request, session: Session) -> None:
    r, _rack = await _get(session, user, reservation_id)
    await _audit(session, user, request, "delete", r, {"before": {"u_position": r.u_position, "u_size": r.u_size}})
    await session.delete(r)
    await session.commit()


class PlaceDevice(StrictModel):
    device_id: uuid.UUID


@router.post("/rack-reservations/{reservation_id}/place")
async def place_device(reservation_id: uuid.UUID, payload: PlaceDevice, user: CurrentUser, request: Request, session: Session) -> dict[str, Any]:
    """把裝置放進預留的位置，並結束這筆預留。裝置沒填 U 數時用預留的大小；比預留的大就擋下。"""
    r, rack = await _get(session, user, reservation_id)
    await require_visible(session, user, "device", payload.device_id, not_found="Device not found")
    dev = await session.get(Device, payload.device_id)
    if dev is None:
        raise HTTPException(404, detail="Device not found")
    if not await can_write(session, user, "device", dev.id):
        raise HTTPException(403, detail="Write permission on the device is required")
    before = {"rack_id": str(dev.rack_id) if dev.rack_id else None, "u_position": dev.u_position}
    from app.services.device_write import check_placement, settle_mount
    dev.rack_id, dev.u_position = rack.id, r.u_position
    settle_mount(dev, {"u_position": r.u_position})
    dev.u_size = dev.u_size or r.u_size
    dev.rack_face = r.rack_face or dev.rack_face or "front"
    if rack.location_id is not None:
        dev.location_id = rack.location_id
    try:
        if dev.u_size > r.u_size:
            raise RackPlacementError(f"「{dev.name}」要 {dev.u_size}U，預留只有 {r.u_size}U",
                                     code="rack_reservation_too_small", name=dev.name, need=dev.u_size, have=r.u_size)
        await check_placement(session, dev, exclude_device_id=dev.id, exclude_reservation_id=r.id)
    except RackPlacementError as exc:
        await session.rollback()
        raise HTTPException(409, detail=detail_of(exc, "rack_placement_error")) from exc
    await _audit(session, user, request, "delete", r, {"placed_device": str(dev.id)})
    await append_audit(
        session, actor_user_id=str(user.id), actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"), object_type="device", object_id=str(dev.id), action="update",
        diff={"before": before, "changes": {"rack_id": str(rack.id), "u_position": dev.u_position, "from_reservation": r.name}},
        request_id=getattr(request.state, "request_id", None))
    await session.delete(r)
    await session.commit()
    return {"device_id": str(dev.id), "rack_id": str(rack.id), "u_position": dev.u_position, "u_size": dev.u_size}
