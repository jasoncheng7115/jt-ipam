"""裝置上的擴充卡：看插槽、安裝、拆下、更換、換槽、埠對應，以及卡片型號。

權限：看插槽要那台裝置的讀取權；所有變更只有管理員（與連接埠一致）；刪除沒人用的卡片型號比照裝置型號（`require_create`）。
安裝、拆下、更換、換槽、埠對應都能帶 `dry_run`：只回會發生什麼，不寫入。每次變更是一個交易，並記進該裝置的稽核。
"""
from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import CurrentUser, require_admin, require_object_perm
from app.api.v1.write_guards import require_create
from app.core.audit import append_audit
from app.core.db import get_session
from app.core.ui_error import detail_of, ui_detail
from app.models.device import Device
from app.models.device_model import CardModel, DeviceCard
from app.schemas.base import StrictModel
from app.services import board_panels as boards
from app.services import device_cards as svc
from app.services.device_models import ModelError
from app.services.permission import visible_ids

router = APIRouter(prefix="/card-models", tags=["device-cards"])
device_router = APIRouter(prefix="/devices", tags=["device-cards"])
Session = Annotated[AsyncSession, Depends(get_session)]
CardKind = Literal["pcie", "ocp", "boss", "uplink", "od", "fd", "mb"]
Serial = Annotated[str | None, Field(max_length=128)]
Notes = Annotated[str | None, Field(max_length=2000)]


class BoardPart(StrictModel):
    """主機板背板上的一個零件：左上角的位置（mm）；網路孔、光纖孔、序列埠另有名稱與介面。"""
    k: Literal["rj", "sfp", "qsfp", "com", "ps2", "usb", "usb2", "usbc", "hdmi", "dp", "vga", "dvi", "audio1", "audio3", "audio5", "wifi", "btn",
               "mdp", "esata", "lpt", "audio2", "spdif", "dc", "rjc", "fw", "coax"]
    x: Annotated[float, Field(ge=-1, le=boards.W, allow_inf_nan=False)]
    y: Annotated[float, Field(ge=-1, le=boards.H, allow_inf_nan=False)]
    n: Annotated[str | None, Field(max_length=64)] = None
    m: Annotated[str | None, Field(max_length=32)] = None

    @model_validator(mode="after")
    def _socket(self) -> BoardPart:
        if self.k in boards.SOCKETS:
            if not (self.n or "").strip() or (self.m is not None and self.m not in boards.MEDIA[self.k].values()):
                raise ValueError("a socket needs a name and a known media")
        elif self.n is not None or self.m is not None:
            raise ValueError("only sockets have a name and media")
        return self


class CustomCard(StrictModel):
    """自訂卡只要填幾個埠、哪一種、全高或半高；5.25 吋與 3.5 吋外接槽的抽取架填幾顆、多大、占幾槽；主機板的背板填名稱與零件。種類跟著插槽。"""
    ports: Annotated[int | None, Field(ge=1, le=svc.MAX_CUSTOM_PORTS)] = None
    media: Literal["1000base-t", "2.5gbase-t", "10gbase-t", "1000base-x-sfp", "10gbase-x-sfpp", "25gbase-x-sfp28", "40gbase-x-qsfpp",
                   "100gbase-x-qsfp28", "16gfc-sfpp", "32gfc-sfp28", "sff-8644"] | None = None
    height: Literal["fh", "lp"] | None = None
    drives: Annotated[int | None, Field(ge=1, le=svc.MAX_CUSTOM_DRIVES)] = None
    size: Literal["2.5", "3.5", "M.2", "E3.S"] | None = None
    span: Annotated[int | None, Field(ge=1, le=3)] = None
    name: Annotated[str | None, Field(max_length=120)] = None
    panel: Annotated[list[BoardPart] | None, Field(min_length=1, max_length=boards.MAX_PARTS)] = None

    @model_validator(mode="after")
    def _either(self) -> CustomCard:
        net, disk = (self.ports, self.media), (self.drives, self.size)
        if self.panel is not None or self.name is not None:
            if self.panel is None or not (self.name or "").strip() or any((*net, *disk, self.span, self.height)):
                raise ValueError("a motherboard panel needs a name and parts, nothing else")
            return self
        if not ((all(net) and not any((*disk, self.span))) or (all(disk) and not any((*net, self.height)))):
            raise ValueError("give either ports and media, or drives and size")
        return self


class CardSource(StrictModel):
    """選哪張卡，四選一。`span`：PCIe 卡實際占幾槽（沒給就照卡片的規格）。"""
    card_model_id: uuid.UUID | None = None
    library: Annotated[str | None, Field(max_length=160)] = None
    builtin: Annotated[str | None, Field(max_length=64)] = None
    custom: CustomCard | None = None
    span: Annotated[int | None, Field(ge=1, le=svc.MAX_CARD_SPAN)] = None

    @model_validator(mode="after")
    def _one(self) -> CardSource:
        if sum(bool(x) for x in (self.card_model_id, self.library, self.builtin, self.custom)) != 1:
            raise ValueError("exactly one of card_model_id, library, builtin, custom is required")
        return self


class PortPick(StrictModel):
    """第幾孔對應到哪個現有的埠；`port_id` 是空值＝用卡片自己的埠（新增）。"""
    no: Annotated[int, Field(ge=1, le=64)]
    port_id: uuid.UUID | None = None


Picks = Annotated[list[PortPick], Field(max_length=64)]


class CardInstall(StrictModel):
    bay_key: Annotated[str, Field(min_length=1, max_length=32)]
    card: CardSource
    serial: Serial = None
    notes: Notes = None
    #: 沒提到的孔：有同名（或 Cisco 長短名相同）又沒有主人的埠就對應過去，否則新增
    ports: Picks = []
    dry_run: bool = False


class CardRemove(StrictModel):
    #: 不帶＝接著線的埠與線都留下；true＝連線一起刪
    delete_cables: bool = False
    dry_run: bool = False


class CardMove(StrictModel):
    bay_key: Annotated[str, Field(min_length=1, max_length=32)]
    dry_run: bool = False


class CardReplace(StrictModel):
    card: CardSource
    serial: Serial = None
    notes: Notes = None
    delete_cables: bool = False
    dry_run: bool = False


class CardPorts(StrictModel):
    ports: Picks
    delete_cables: bool = False
    dry_run: bool = False


class CardPatch(StrictModel):
    serial: Serial = None
    notes: Notes = None


def _http(exc: ModelError) -> HTTPException:
    return HTTPException(exc.status, detail=detail_of(exc, "device_card_error"))


def _picks(rows: list[PortPick]) -> dict[int, uuid.UUID | None]:
    out = {r.no: r.port_id for r in rows}
    if len(out) != len(rows):
        raise HTTPException(422, detail=ui_detail("card_port_number", "duplicate socket number", no=rows[0].no))
    return out


async def _done(session: AsyncSession, user: Any, request: Request, device_id: uuid.UUID, plan: svc.Plan, action: str, dry_run: bool) -> dict[str, Any]:
    """預覽就放掉鎖；真的做了就寫稽核並一次 commit。"""
    if dry_run:
        await session.rollback()
        return plan.view()
    await append_audit(
        session, actor_user_id=str(user.id), actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"), object_type="device", object_id=str(device_id), action="update",
        diff=plan.audit(action), request_id=getattr(request.state, "request_id", None))
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409, detail=ui_detail("card_conflict", "changed by someone else, try again")) from exc
    return plan.view()


@device_router.get("/{device_id}/cards", dependencies=[Depends(require_object_perm("device", "read", path_param="device_id"))])
async def list_cards(device_id: uuid.UUID, user: CurrentUser, session: Session) -> dict[str, Any]:
    """這台裝置的插槽，與每一槽裝了哪張卡、用了哪些埠、接了哪些線。"""
    dev = await session.get(Device, device_id)
    if dev is None:
        raise HTTPException(404, detail="Device not found")
    return await svc.device_cards(session, dev, visible=await visible_ids(session, user=user, object_type="device"))


@device_router.post("/{device_id}/cards", status_code=201, dependencies=[Depends(require_admin)])
async def install_card(device_id: uuid.UUID, payload: CardInstall, user: CurrentUser, request: Request, session: Session) -> dict[str, Any]:
    picks = _picks(payload.ports)
    try:
        dev = await svc.lock_device(session, device_id)
        plan = await svc.install(session, dev, payload.bay_key, payload.card.model_dump(exclude_none=True), serial=payload.serial, notes=payload.notes,
                                 ports=picks, dry_run=payload.dry_run)
    except ModelError as exc:
        await session.rollback()
        raise _http(exc) from exc
    return await _done(session, user, request, device_id, plan, "install", payload.dry_run)


@device_router.post("/{device_id}/cards/{card_id}/remove", dependencies=[Depends(require_admin)])
async def remove_card(device_id: uuid.UUID, card_id: uuid.UUID, payload: CardRemove, user: CurrentUser, request: Request, session: Session) -> dict[str, Any]:
    try:
        dev = await svc.lock_device(session, device_id)
        plan = await svc.remove(session, dev, await svc.get_card(session, device_id, card_id),
                                delete_cables=payload.delete_cables, dry_run=payload.dry_run, user_id=user.id)
    except ModelError as exc:
        await session.rollback()
        raise _http(exc) from exc
    return await _done(session, user, request, device_id, plan, "remove", payload.dry_run)


@device_router.post("/{device_id}/cards/{card_id}/move", dependencies=[Depends(require_admin)])
async def move_card(device_id: uuid.UUID, card_id: uuid.UUID, payload: CardMove, user: CurrentUser, request: Request, session: Session) -> dict[str, Any]:
    try:
        dev = await svc.lock_device(session, device_id)
        plan = await svc.move(session, dev, await svc.get_card(session, device_id, card_id), payload.bay_key, dry_run=payload.dry_run)
    except ModelError as exc:
        await session.rollback()
        raise _http(exc) from exc
    return await _done(session, user, request, device_id, plan, "move", payload.dry_run)


@device_router.post("/{device_id}/cards/{card_id}/replace", dependencies=[Depends(require_admin)])
async def replace_card(device_id: uuid.UUID, card_id: uuid.UUID, payload: CardReplace, user: CurrentUser, request: Request, session: Session) -> dict[str, Any]:
    try:
        dev = await svc.lock_device(session, device_id)
        plan = await svc.replace(session, dev, await svc.get_card(session, device_id, card_id), payload.card.model_dump(exclude_none=True),
                                 serial=payload.serial, notes=payload.notes, delete_cables=payload.delete_cables, dry_run=payload.dry_run, user_id=user.id)
    except ModelError as exc:
        await session.rollback()
        raise _http(exc) from exc
    return await _done(session, user, request, device_id, plan, "replace", payload.dry_run)


@device_router.put("/{device_id}/cards/{card_id}/ports", dependencies=[Depends(require_admin)])
async def map_card_ports(device_id: uuid.UUID, card_id: uuid.UUID, payload: CardPorts, user: CurrentUser, request: Request, session: Session) -> dict[str, Any]:
    """改變卡片的孔對應到哪個埠；沒提到的孔不動。"""
    picks = _picks(payload.ports)
    try:
        dev = await svc.lock_device(session, device_id)
        plan = await svc.remap(session, dev, await svc.get_card(session, device_id, card_id), picks,
                               delete_cables=payload.delete_cables, dry_run=payload.dry_run, user_id=user.id)
    except ModelError as exc:
        await session.rollback()
        raise _http(exc) from exc
    return await _done(session, user, request, device_id, plan, "map", payload.dry_run)


@device_router.patch("/{device_id}/cards/{card_id}", dependencies=[Depends(require_admin)])
async def update_card(device_id: uuid.UUID, card_id: uuid.UUID, payload: CardPatch, user: CurrentUser, request: Request, session: Session) -> dict[str, Any]:
    """改序號與備註。"""
    try:
        card = await svc.get_card(session, device_id, card_id)
    except ModelError as exc:
        raise _http(exc) from exc
    changed = {k: [getattr(card, k), v] for k, v in payload.model_dump(exclude_unset=True).items() if getattr(card, k) != v}
    for k, (_old, new) in changed.items():
        setattr(card, k, new)
    if changed:
        await append_audit(
            session, actor_user_id=str(user.id), actor_ip=request.client.host if request.client else None,
            actor_user_agent=request.headers.get("user-agent"), object_type="device", object_id=str(device_id), action="update",
            diff={"card": {"action": "edit", "slot": card.bay_key, "changes": changed}}, request_id=getattr(request.state, "request_id", None))
        await session.commit()
    return {"id": str(card_id), "serial": card.serial, "notes": card.notes}


# ───────────────────────── 卡片型號 ─────────────────────────

@router.get("")
async def pick_cards(_user: CurrentUser, session: Session, kind: CardKind,
                     q: Annotated[str, Query(max_length=100)] = "", page: Annotated[int, Query(ge=1, le=10_000)] = 1,
                     limit: Annotated[int, Query(ge=1, le=100)] = 30,
                     card_type: Annotated[Literal["gpu", "rj45", "sfp", "qsfp", "fc", "sas", "boot", "other"] | None, Query(alias="type")] = None) -> dict[str, Any]:
    """裝得進某種插槽的卡：`used` 站台用過的（含幾張）、`builtin` 內建的、`library` 型號庫裡的（含顯示卡；`q` 搜尋、`type` 只看一類、分頁）。"""
    return await svc.picker(session, kind, q, page=page, limit=limit, card_type=card_type)


@router.get("/summary")
async def cards_that_fit(_user: CurrentUser, session: Session, kind: CardKind, height: Literal["fh", "lp"] | None = None,
                         room: Annotated[int | None, Query(ge=1, le=20)] = None) -> dict[str, Any]:
    """滑過空插槽時的提示：裝得進去的卡共幾種、各類型幾種。`room`：外接槽從這一槽起連續空著幾槽，占更多槽的不算。"""
    return await svc.summary(session, kind, height, room)


@router.get("/boards")
async def board_panels(_user: CurrentUser, key: Annotated[list[str], Query(min_length=1, max_length=svc.MAX_BOARDS)]) -> dict[str, Any]:
    """內建主機板背板的排列（`kind=mb` 的清單只有名稱與用途）。`key` 可以重複給，一次最多 100 片。"""
    return {"panels": svc.board_panels(key)}


@router.delete("/{model_id}", status_code=204)
async def delete_card_model(model_id: uuid.UUID, user: CurrentUser, request: Request, session: Session) -> None:
    """刪除沒有裝在任何裝置上的卡片型號。"""
    await require_create(session, user, "device", wildcard_only=True)
    m = await session.get(CardModel, model_id)
    if m is None:
        raise HTTPException(404, detail=ui_detail("card_model_not_found", "Card model not found"))
    n = int(await session.scalar(select(func.count()).select_from(DeviceCard).where(DeviceCard.card_model_id == model_id)) or 0)
    if n:
        raise HTTPException(409, detail=ui_detail("card_model_in_use", f"used in {n} slots", count=n))
    await append_audit(
        session, actor_user_id=str(user.id), actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"), object_type="card_model", object_id=str(m.id), action="delete",
        diff={"before": {"name": svc.card_name(m), "kind": m.kind}}, request_id=getattr(request.state, "request_id", None))
    await session.delete(m)
    await session.commit()
