"""機櫃空間：預留、找空位。

- 預留中的 U 位放不了別的裝置（services/rack.assert_placement_ok 會擋）；過期的自動不算。
- 找空位只看以 U 計的機櫃（層架的一層沒有固定高度，U 數對不上）。
- 用電：看這個機櫃接的每條迴路，剩餘＝規劃容量 × 警示門檻 − 已分配 − 別人預留的用電。
  容量沒填、或有裝置沒填用電時標「無法判斷」，不說成夠用。
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.sqlin import in_values
from app.models.device import Device
from app.models.location import Location, Rack
from app.models.rack_reservation import RackReservation
from app.services.rack import RackPlacementError, uses_rack_units

BOTH = ("front", "rear")


def active(now: datetime | None = None) -> Any:
    """還有效的預留（SQL 條件）。"""
    return or_(RackReservation.expires_at.is_(None), RackReservation.expires_at > (now or datetime.now(UTC)))


def faces(face: str | None) -> tuple[str, ...]:
    return (face,) if face else BOTH


def _cells(pos: int, size: int, fs: tuple[str, ...]) -> set[tuple[str, int]]:
    return {(f, u) for f in fs for u in range(pos, pos + size)}


async def reservations_of(session: AsyncSession, rack_ids: list[uuid.UUID]) -> list[RackReservation]:
    return list((await session.execute(select(RackReservation).where(
        in_values(RackReservation.rack_id, rack_ids), active()).order_by(RackReservation.u_position))).scalars())


async def assert_not_reserved(session: AsyncSession, *, rack_id: uuid.UUID, u_position: int, u_size: int,
                              rack_face: str | None, exclude_id: uuid.UUID | None = None) -> None:
    """這一段有沒有被預留；有就丟 RackPlacementError(rack_reserved)。裝置沒寫前後面＝前面。"""
    mine = _cells(u_position, u_size, (rack_face or "front",))
    for r in await reservations_of(session, [rack_id]):
        if r.id == exclude_id:
            continue
        hit = sorted({u for _f, u in mine & _cells(r.u_position, r.u_size, faces(r.rack_face))})
        if hit:
            us = ", ".join(f"U{u}" for u in hit)
            raise RackPlacementError(
                f"{us} 已經預留給「{r.name}」；要放這台請先釋放預留，或從那筆預留放入裝置",
                code="rack_reserved", name=r.name, positions=us)


async def assert_reservable(session: AsyncSession, rack: Rack, *, u_position: int, u_size: int,
                            rack_face: str | None, exclude_id: uuid.UUID | None = None) -> None:
    """要預留的這一段是不是真的空著：不可越界、不可有裝置、不可跟別的預留重疊。"""
    if not uses_rack_units(rack.kind):
        raise RackPlacementError("層架不能預留 U 位", code="rack_reserve_needs_units")
    top = u_position + u_size - 1
    if u_position < 1 or top > rack.u_height:
        raise RackPlacementError(f"超出機櫃範圍：U{u_position}–U{top}", code="rack_out_of_range",
                                 bottom=u_position, top=top, name=rack.name, height=rack.u_height)
    want = _cells(u_position, u_size, faces(rack_face))
    for name, pos, size, face in (await session.execute(select(
            Device.name, Device.u_position, Device.u_size, Device.rack_face).where(
            Device.rack_id == rack.id, Device.u_position.is_not(None), Device.u_size.is_not(None)))).all():
        hit = sorted({u for _f, u in want & _cells(pos, size, (face or "front",))})
        if hit:
            us = ", ".join(f"U{u}" for u in hit)
            raise RackPlacementError(f"與「{name}」的 U 位重疊（{us}）", code="rack_overlap", name=name, positions=us)
    for r in await reservations_of(session, [rack.id]):
        hit = sorted({u for _f, u in want & _cells(r.u_position, r.u_size, faces(r.rack_face))}) if r.id != exclude_id else []
        if hit:
            us = ", ".join(f"U{u}" for u in hit)
            raise RackPlacementError(f"{us} 已經預留給「{r.name}」", code="rack_reserved", name=r.name, positions=us)


def free_blocks(height: int, taken: set[tuple[str, int]], fs: tuple[str, ...]) -> list[tuple[int, int]]:
    """連續空著的區段 [(最低 U, 幾 U)]，由下往上。每一面都空才算空。"""
    out: list[tuple[int, int]] = []
    start = 0
    for u in range(1, height + 2):
        free = u <= height and all((f, u) not in taken for f in fs)
        if free and not start:
            start = u
        elif not free and start:
            out.append((start, u - start))
            start = 0
    return out


async def _power(session: AsyncSession, rack_id: uuid.UUID, reserved: dict[uuid.UUID, int], need: int | None,
                 ) -> dict[str, Any]:
    from app.services.power_summary import rack_summary
    s = await rack_summary(session, rack_id)
    feeds = []
    for f in s["feeds"]:
        cap = f["planning_capacity_w"]
        left = None if cap is None else cap * f["warning_pct"] / 100 - (f["full_allocated_w"] or 0) - reserved.get(rack_id, 0)
        feeds.append({"id": f["id"], "name": f["name"], "remaining_w": None if left is None else round(left),
                      "partial": f["partial"]})
    known = [f for f in feeds if f["remaining_w"] is not None]
    # 剩餘最多的那一條都不夠，就是不夠；夠的那一條如果有裝置沒填用電，只能說「無法確定」
    best = max(known, key=lambda f: (f["remaining_w"], not f["partial"]), default=None)
    enough = [f for f in known if need is not None and f["remaining_w"] >= need]
    if best is None:
        status = "unknown"
    elif need is None:
        status = "unknown" if best["partial"] else "ok"
    elif not enough:
        status = "short"
    else:
        status = "ok" if any(not f["partial"] for f in enough) else "unknown"
    return {"status": status, "remaining_w": best["remaining_w"] if best else None,
            "reserved_w": reserved.get(rack_id, 0), "feeds": feeds, "feeds_enough": len(enough)}


async def find_space(session: AsyncSession, *, u_size: int, rack_face: str | None, power_w: int | None,
                     location_id: uuid.UUID | None, visible_racks: set[uuid.UUID] | None,
                     with_power: bool, limit: int = 50) -> dict[str, Any]:
    """放得下 `u_size` U 的機櫃。`with_power`：呼叫者看不看得到電力資料（全域資料）。

    排序：用電夠的 → 無法判斷的 → 不夠的；同一級裡，挑最剛好的空位（用掉小的空隙，留下大的）。"""
    q = select(Rack, Location.name).outerjoin(Location, Location.id == Rack.location_id)
    if location_id is not None:
        q = q.where(Rack.location_id == location_id)
    if visible_racks is not None:
        q = q.where(in_values(Rack.id, visible_racks))
    racks = (await session.execute(q)).all()
    usable = [(r, loc) for r, loc in racks if uses_rack_units(r.kind)]
    ids = [r.id for r, _ in usable]
    taken: dict[uuid.UUID, set[tuple[str, int]]] = {i: set() for i in ids}
    for rid, pos, size, face in (await session.execute(select(
            Device.rack_id, Device.u_position, Device.u_size, Device.rack_face).where(and_(
            in_values(Device.rack_id, ids), Device.u_position.is_not(None), Device.u_size.is_not(None))))).all():
        taken[rid] |= _cells(pos, min(size, 100), (face or "front",))
    reserved_w: dict[uuid.UUID, int] = {}
    for r in await reservations_of(session, ids):
        taken[r.rack_id] |= _cells(r.u_position, r.u_size, faces(r.rack_face))
        reserved_w[r.rack_id] = reserved_w.get(r.rack_id, 0) + (r.planning_w or 0)
    unplaced: dict[uuid.UUID, int] = {}
    for (rid,) in (await session.execute(select(Device.rack_id).where(
            in_values(Device.rack_id, ids), Device.side_mount.is_(None), or_(Device.u_position.is_(None), Device.u_size.is_(None))))).all():
        unplaced[rid] = unplaced.get(rid, 0) + 1
    fs = faces(rack_face)
    out = []
    for r, loc in usable:
        all_blocks = free_blocks(r.u_height, taken[r.id], fs)
        blocks = sorted((b for b in all_blocks if b[1] >= u_size), key=lambda b: (b[1], b[0]))
        if blocks:
            out.append({"rack_id": str(r.id), "rack": r.name, "location_id": str(r.location_id) if r.location_id else None,
                        "location": loc, "u_height": r.u_height, "free_u": sum(b[1] for b in all_blocks),
                        # 有裝置沒填 U 位：那幾台實際佔了哪裡不知道，空位不一定真的空
                        "unplaced_devices": unplaced.get(r.id, 0),
                        "blocks": [{"u_position": b[0], "u_size": b[1]} for b in blocks[:10]], "power": None})
    out.sort(key=lambda x: (x["blocks"][0]["u_size"], x["rack"]))
    total = len(out)
    if with_power:
        for x in out[:200]:                      # 逐櫃算電力要幾次查詢；先依空位排好再算前面的
            x["power"] = await _power(session, uuid.UUID(x["rack_id"]), reserved_w, power_w)
        rank = {"ok": 0, "unknown": 1, "short": 2}
        out.sort(key=lambda x: (rank.get((x["power"] or {}).get("status", "unknown"), 1) if power_w else 0,
                                x["unplaced_devices"] > 0, x["blocks"][0]["u_size"], x["rack"]))
    return {"items": out[:limit], "total": total, "racks_checked": len(usable), "shelves_skipped": len(racks) - len(usable),
            "power_visible": with_power}
