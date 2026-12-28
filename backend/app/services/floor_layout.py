"""機房平面圖：房間尺寸、房間物件與每個機櫃的狀態（遷移 0280）。

- 機櫃與物件的座標都是 0..1（相對於房間或底圖），換底圖解析度、第一次設定房間尺寸都不會跑位
- 沒有底圖時改房間大小，要把座標換算成同一個實際位置，否則房間加長一公尺、整排機櫃也跟著被拉開
"""
from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.sqlin import in_values
from app.models.address import IPAddress
from app.models.device import Device
from app.models.location import Location, Rack
from app.models.subnet import Subnet
from app.models.user import User
from app.services.location_summary import Scope, rack_power
from app.services.rack import uses_rack_units

#: 摘要裡最多列幾台有問題的裝置
MAX_PROBLEMS = 10


def room_of(loc: Location | None) -> dict[str, int] | None:
    """寬與深都有才算設定了房間。"""
    if loc is None or not loc.room_width_mm or not loc.room_depth_mm:
        return None
    return {"width_mm": loc.room_width_mm, "depth_mm": loc.room_depth_mm}


async def revision(session: AsyncSession, location_id: uuid.UUID) -> str:
    """平面配置目前的版本：底圖、房間、物件與每個機櫃的座標算出來（不另存欄位）。幾個入口（機房詳情、機櫃頁、
    機房編輯）改同一份資料，存檔時比對這個值，別人剛存過就不會被靜靜蓋掉（交接包 physical-v1.2 第 10 節）。"""
    loc = await session.get(Location, location_id)
    rows = (await session.execute(
        select(Rack.id, Rack.pos_x, Rack.pos_y, Rack.pos_rot, Rack.pos_w, Rack.pos_h)
        .where(Rack.location_id == location_id).order_by(Rack.id))).all()
    data = [loc.floor_plan_path if loc else None,
            [[str(r[0]), *[None if v is None else str(v) for v in r[1:]]] for r in rows]]
    if loc is not None:
        data.append([loc.room_width_mm, loc.room_depth_mm, loc.floor_plan_opacity, loc.floor_objects or []])
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:32]


def _moved(o: dict[str, Any], old: dict[str, int], new: dict[str, int]) -> dict[str, float]:
    """房間大小改了之後，一個物件的新座標：留在原本的實際位置；靠右牆、下牆的門跟著牆走（跟前端 convertCanvas 同規則）。"""
    ow, od, nw, nd = old["width_mm"], old["depth_mm"], new["width_mm"], new["depth_mm"]
    x, y, w, h = o["x"] * ow, o["y"] * od, o["w"] * ow, o["h"] * od
    if o["type"] == "door":
        bw, bh = (h, w) if o["rot"] % 180 == 90 else (w, h)
        if ow - x - bw / 2 < 150 < x - bw / 2:
            x += nw - ow
        if od - y - bh / 2 < 150 < y - bh / 2:
            y += nd - od
    return {"x": round(min(1.0, max(0.0, x / nw)), 5), "y": round(min(1.0, max(0.0, y / nd)), 5),
            "w": min(2.0, round(w / nw, 5)), "h": min(2.0, round(h / nd, 5))}


async def keep_absolute(session: AsyncSession, loc: Location, old: dict[str, int] | None) -> None:
    """房間大小改了、沒有底圖：把 0..1 的座標換算成原本的實際位置。第一次設定尺寸或有底圖就不動（那是在校正比例）。"""
    new = room_of(loc)
    if old is None or new is None or old == new or loc.floor_plan_path:
        return
    fx, fy = old["width_mm"] / new["width_mm"], old["depth_mm"] / new["depth_mm"]

    def at(v: Any, f: float) -> float:
        return round(min(1.0, max(0.0, float(v) * f)), 5)

    for r in (await session.execute(select(Rack).where(
            Rack.location_id == loc.id, Rack.pos_x.is_not(None), Rack.pos_y.is_not(None)))).scalars():
        r.pos_x, r.pos_y = at(r.pos_x, fx), at(r.pos_y, fy)
    if loc.floor_objects:
        loc.floor_objects = [{**o, **_moved(o, old, new)} for o in loc.floor_objects]


async def _offline(session: AsyncSession, user: User, ids: list[uuid.UUID]) -> set[uuid.UUID]:
    """有在偵測、而且每個位址都離線的裝置。規則跟 IP 清單的燈號同一套；看不到的子網路不算。"""
    from app.services.agent_scope import live_kind_expr
    from app.services.permission import visible_ids
    from app.services.system_config import get_liveness_config
    q = (select(IPAddress.device_id, live_kind_expr(await get_liveness_config(session)).label("kind"))
         .join(Subnet, Subnet.id == IPAddress.subnet_id).where(in_values(IPAddress.device_id, ids)))
    vis = await visible_ids(session, user=user, object_type="subnet")
    if vis is not None:
        q = q.where(in_values(IPAddress.subnet_id, vis))
    kinds: dict[uuid.UUID, set[str]] = {}
    for did, kind in (await session.execute(q)).all():
        kinds.setdefault(did, set()).add(kind)
    return {d for d, k in kinds.items() if "offline" in k and not k & {"online", "stale"}}


async def _alerts(session: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """還沒消失的異常，依位址對到裝置。"""
    from app.models.anomaly_observation import AnomalyObservation
    from app.services.warroom.common import actionable_observation
    found: dict[uuid.UUID, set[uuid.UUID]] = {}
    for did, oid in (await session.execute(
            select(IPAddress.device_id, AnomalyObservation.id)
            .join(AnomalyObservation, AnomalyObservation.ip == IPAddress.ip)
            .where(AnomalyObservation.resolved_at.is_(None), actionable_observation(),
                   # 同一個位址可能在兩個子網路（不同 VRF）：觀測有記子網路就要相同
                   or_(AnomalyObservation.subnet_id.is_(None), AnomalyObservation.subnet_id == IPAddress.subnet_id),
                   in_values(IPAddress.device_id, ids)))).all():
        found.setdefault(did, set()).add(oid)
    return {k: len(v) for k, v in found.items()}


async def stats(session: AsyncSession, user: User, sc: Scope) -> dict[str, Any]:
    """每個機櫃的使用率、電力、離線與異常數。只算看得到的裝置；異常偵測是管理員功能，其他人 alerts 是 null。"""
    from app.services.power_summary import allocate
    placed = [p for p in sc.counted if p.rack_id]
    ids = [p.id for p in placed]
    racks = (await session.execute(select(Rack.id, Rack.name, Rack.kind, Rack.u_height).where(
        in_values(Rack.id, [r.id for r in sc.racks])).order_by(Rack.name))).all() if sc.racks else []
    dev = {d.id: d for d in (await session.execute(select(
        Device.id, Device.u_position, Device.u_size, Device.lifecycle).where(in_values(Device.id, ids)))).all()} if ids else {}
    active = [i for i in ids if i in dev and dev[i].lifecycle == "active"]
    offline = await _offline(session, user, active) if active else set()
    alerts = (await _alerts(session, active) if active else {}) if user.is_admin else None
    allocs = await allocate(session, ids)
    out = []
    for r in racks:
        mine = [p for p in placed if p.rack_id == r.id]
        used: set[int] = set()
        for p in mine:
            d = dev.get(p.id)
            if d is not None and d.u_position is not None:
                used |= set(range(d.u_position, d.u_position + min(d.u_size or 1, 100)))
        n_alerts = {p.id: (alerts or {}).get(p.id, 0) for p in mine}
        bad = [p for p in mine if p.id in offline or n_alerts[p.id]]
        out.append({
            "id": str(r.id), "name": r.name, "kind": r.kind, "rows": r.u_height,
            "unit": "u" if uses_rack_units(r.kind) else "level",
            "used": len({u for u in used if 1 <= u <= r.u_height}), "devices": len(mine),
            **rack_power(allocs, r.id),
            "offline": sum(1 for p in mine if p.id in offline),
            "alerts": None if alerts is None else sum(n_alerts.values()),
            "problem_devices": len(bad),
            "problems": [{"id": str(p.id), "name": p.name, "offline": p.id in offline, "alerts": n_alerts[p.id]}
                         for p in bad[:MAX_PROBLEMS]],
        })
    return {"racks": out, "alerts_visible": alerts is not None}
