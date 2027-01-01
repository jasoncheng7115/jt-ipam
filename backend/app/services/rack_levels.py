"""機櫃「插入／刪除一層」與隨之而來的裝置移位。

由來：機櫃建錯（例如最下面多算了一層）時，只能一台一台把裝置往下搬，很費工。
這裡把它變成一次操作：**動一層，上面的裝置整批跟著移**。

三個刻意的決定：
1. **不刪裝置**。要刪的那一層上如果還有東西，一律擋下來並列出是哪幾台 ——
   自動刪掉別人的資料太危險，使用者要自己先搬走或刪掉。
2. **跨越該層的裝置也擋**。一台 3U 的機器橫跨要刪的那一層時，該縮短還是該整台移
   沒有唯一正解，與其猜不如問。
3. **可逆**。回應會帶一個 `undo`，照著送回來就能還原 —— 插入與刪除互為反操作，
   不需要在伺服器上存狀態。
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.device import Device
from app.models.location import Rack
from app.services.rack import level_heights_mm, placeable_levels, uses_rack_units


class LevelOpError(Exception):
    """這個操作不能做，附上機器可讀的代碼與參數（前端翻譯用）。"""

    def __init__(self, message: str, *, code: str, **params: Any) -> None:
        super().__init__(message)
        self.code = code
        self.params = params


@dataclass
class LevelPlan:
    """做了會發生什麼。dry-run 與實際執行走同一段程式，預覽才會與結果一致。"""

    op: str
    at: int
    rack_id: uuid.UUID
    old_height: int
    new_height: int
    moves: list[dict[str, Any]] = field(default_factory=list)
    blockers: list[dict[str, Any]] = field(default_factory=list)
    undo: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "op": self.op, "at": self.at, "rack_id": str(self.rack_id),
            "old_height": self.old_height, "new_height": self.new_height,
            "moves": self.moves, "blockers": self.blockers, "undo": self.undo,
        }


async def _reservations(session: AsyncSession, rack_id: uuid.UUID) -> list[Any]:
    from app.services.rack_space import reservations_of
    return await reservations_of(session, [rack_id])


def _shifted(pos: int, op: str, at: int) -> int:
    """這台的起始層在操作後變成第幾層。"""
    if op == "remove":
        return pos - 1 if pos > at else pos
    return pos + 1 if pos >= at else pos


async def plan_level_op(
    session: AsyncSession, *, rack_id: uuid.UUID, op: str, at: int,
    height_mm: int | None = None,
) -> LevelPlan:
    """算出「動這一層」會怎麼樣。**不寫入任何東西**。"""
    if op not in ("insert", "remove"):
        raise LevelOpError("不支援的操作", code="rack_level_bad_op")
    rack = await session.get(Rack, rack_id)
    if rack is None:
        raise LevelOpError("機櫃不存在", code="rack_not_found")
    if rack.kind == "desk":
        raise LevelOpError("辦公桌固定兩個位置：桌下與桌面", code="rack_desk_levels")

    old = int(rack.u_height or 0)
    if op == "remove":
        if old <= 1:
            raise LevelOpError("只剩一層，不能再刪", code="rack_level_last_one")
        if not (1 <= at <= old):
            raise LevelOpError(f"層號超出範圍（1~{old}）", code="rack_level_out_of_range",
                               low=1, high=old)
        new = old - 1
    else:
        if old >= 99:
            raise LevelOpError("已達層數上限 99", code="rack_level_max")
        if not (1 <= at <= old + 1):
            raise LevelOpError(f"層號超出範圍（1~{old + 1})", code="rack_level_out_of_range",
                               low=1, high=old + 1)
        new = old + 1

    rows = (await session.execute(
        select(Device).where(
            Device.rack_id == rack_id,
            Device.u_position.is_not(None),
            Device.u_size.is_not(None),
        ).order_by(Device.u_position)
    )).scalars().all()

    plan = LevelPlan(op=op, at=at, rack_id=rack_id, old_height=old, new_height=new)
    for d in rows:
        pos, size = int(d.u_position or 0), int(d.u_size or 1)
        top = pos + size - 1
        if op == "remove":
            # 就在這一層上、或跨越這一層 → 擋下來，不自動刪也不自動縮
            if pos <= at <= top:
                plan.blockers.append({
                    "device_id": str(d.id), "name": d.name,
                    "u_position": pos, "u_size": size,
                    "reason": "occupies" if size == 1 else "spans",
                })
                continue
        new_pos = _shifted(pos, op, at)
        if new_pos != pos:
            if new_pos + size - 1 > placeable_levels(getattr(rack, "kind", None), new):
                plan.blockers.append({
                    "device_id": str(d.id), "name": d.name,
                    "u_position": pos, "u_size": size, "reason": "out_of_range",
                })
                continue
            plan.moves.append({
                "device_id": str(d.id), "name": d.name,
                "u_size": size, "from": pos, "to": new_pos,
            })

    # 預留的空間跟裝置一樣：跨在要刪的那一層上就擋，在上面的跟著移
    for r in await _reservations(session, rack_id):
        top = r.u_position + r.u_size - 1
        if op == "remove" and r.u_position <= at <= top:
            plan.blockers.append({"device_id": None, "name": r.name, "u_position": r.u_position,
                                  "u_size": r.u_size, "reason": "reserved"})

    # 逐層高度：刪的那層要記下來，復原時才放得回去
    heights = level_heights_mm(getattr(rack, "kind", None), rack.row_height_mm,
                               rack.level_heights, old) if not uses_rack_units(rack.kind) else []
    removed_h = int(heights[at - 1]) if (op == "remove" and heights) else None
    plan.undo = {
        "op": "insert" if op == "remove" else "remove",
        "at": at,
        "height_mm": removed_h if op == "remove" else None,
    }
    # 未使用但保留參數簽名一致（插入時呼叫端可指定新層高度）
    _ = height_mm
    return plan


async def apply_level_op(
    session: AsyncSession, *, rack_id: uuid.UUID, op: str, at: int,
    height_mm: int | None = None,
) -> LevelPlan:
    """真的做下去。有任何擋住的東西就整個不做（不做一半）。"""
    plan = await plan_level_op(session, rack_id=rack_id, op=op, at=at, height_mm=height_mm)
    if plan.blockers:
        raise LevelOpError(
            "這一層上還有裝置，請先搬走或刪掉", code="rack_level_blocked",
            count=len(plan.blockers),
            names="、".join(b["name"] for b in plan.blockers[:5]),
        )
    rack = await session.get(Rack, rack_id)
    if rack is None:
        raise LevelOpError("機櫃不存在", code="rack_not_found")

    by_id = {str(d.id): d for d in (await session.execute(
        select(Device).where(Device.rack_id == rack_id)
    )).scalars().all()}
    # 由「移動方向的遠端」開始改，避免中途撞到還沒搬的那台
    for m in sorted(plan.moves, key=lambda x: x["to"], reverse=(op == "insert")):
        dev = by_id.get(m["device_id"])
        if dev is not None:
            dev.u_position = m["to"]

    for r in await _reservations(session, rack_id):
        r.u_position = _shifted(r.u_position, op, at)

    if not uses_rack_units(getattr(rack, "kind", None)):
        heights = [int(h) for h in level_heights_mm(
            getattr(rack, "kind", None), rack.row_height_mm,
            rack.level_heights, plan.old_height)]
        if op == "remove":
            del heights[at - 1]
        else:
            fill = height_mm or (heights[at - 2] if at >= 2 and heights
                                 else (heights[0] if heights else None))
            heights.insert(at - 1, int(fill or rack.row_height_mm or 300))
        rack.level_heights = heights
    rack.u_height = plan.new_height
    # 明確 flush：不要依賴 autoflush（正式環境是關的），否則呼叫端一 refresh
    # 就把還沒送出的變更丟掉，行為會隨設定而異。
    await session.flush()
    return plan


async def reorder_levels(session: AsyncSession, rack: Rack, order: list[int | None]) -> int:
    """重排各層，裝置與預留跟著原本那一層走。回傳移動了幾台裝置；不 commit。

    `order[i]`＝重排後第 i+1 層原本是第幾層，None＝新的一層。原本有、清單裡沒有的層就是拿掉的，上面必須是空的。
    「頂」（層架最上面那片板的上面）不是一層：放在那裡的永遠留在頂上。
    """
    if rack.kind == "desk":
        raise LevelOpError("辦公桌固定兩個位置：桌下與桌面", code="rack_desk_levels")
    old, new = int(rack.u_height or 0), len(order)
    kept = [o for o in order if o is not None]
    if len(set(kept)) != len(kept) or any(o > old for o in kept):
        raise LevelOpError("各層的順序不正確，請重新開啟後再試", code="rack_level_order_invalid")
    to = {o: i for i, o in enumerate(order, start=1) if o is not None}
    if placeable_levels(rack.kind, old) > old:
        to[old + 1] = new + 1

    devices = (await session.execute(select(Device).where(
        Device.rack_id == rack.id, Device.u_position.is_not(None), Device.side_mount.is_(None),
    ).order_by(Device.u_position))).scalars().all()
    items: list[Any] = [*devices, *await _reservations(session, rack.id)]
    moves: list[tuple[Any, int]] = []
    gone: list[str] = []
    split: list[str] = []
    for it in items:
        pos, size = int(it.u_position), int(it.u_size or 1)
        levels = [to.get(p) for p in range(pos, pos + size)]
        first = levels[0]
        if first is None or None in levels:
            gone.append(it.name)
        elif levels != list(range(first, first + size)):
            split.append(it.name)
        elif first != pos:
            moves.append((it, first))
    if gone:
        raise LevelOpError("這一層上還有裝置，請先搬走或刪掉", code="rack_level_blocked",
                           count=len(gone), names="、".join(gone[:5]))
    if split:
        raise LevelOpError("占好幾層的裝置，那幾層要連在一起、順序不變", code="rack_level_split",
                           names="、".join(split[:5]))
    for it, pos in moves:
        it.u_position = pos
    if not uses_rack_units(rack.kind) and rack.level_heights:
        mm = [int(h) for h in level_heights_mm(rack.kind, rack.row_height_mm, rack.level_heights, old)]
        fill = int(rack.row_height_mm or mm[-1])
        rack.level_heights = [mm[o - 1] if o is not None else fill for o in order]
    rack.u_height = new
    await session.flush()
    return sum(isinstance(it, Device) for it, _ in moves)
