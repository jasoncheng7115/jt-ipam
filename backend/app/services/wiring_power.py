"""接線圖的電力線：PDU（UPS）的插座 → 設備的電源。

- 一條電力線就是「這顆電源接在哪個插座」（device_power_ports.outlet_id），不另外存一份，所以電力頁、裝置頁、接線圖看到的一樣
- 插座在哪一台的哪一孔：power_outlets.source_device_id＋model_outlet；只登錄在迴路上、沒有指定設備的插座照樣看得到，畫成標籤
- 圖上還沒登錄的插座與電源，接線時一併登錄；型號裡沒有的一律拒絕
"""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.sqlin import in_values
from app.core.ui_error import ui_detail
from app.models.device import Device
from app.models.device_model import DeviceModel
from app.models.location import Rack
from app.models.physical import DevicePowerPort, PowerFeed, PowerOutlet, PowerPanel
from app.services.device_bays import power_of
from app.services.physical_links import ensure_outlet_free
from app.services.wiring import End


async def overview(session: AsyncSession, vis: set[uuid.UUID] | None, devices: dict[uuid.UUID, Device]) -> dict[str, Any]:
    """這幾台的電源與插座，和接在上面的線。線的 a 端是插座、b 端是電源。"""
    if not devices:
        return {"power_ports": [], "power_cables": []}
    outlets = {o.id: o for o in (await session.execute(select(PowerOutlet).where(in_values(PowerOutlet.source_device_id, devices)))).scalars()}
    mine = or_(in_values(DevicePowerPort.device_id, devices), *([in_values(DevicePowerPort.outlet_id, outlets)] if outlets else []))
    inlets = list((await session.execute(select(DevicePowerPort).where(mine).order_by(DevicePowerPort.name))).scalars())
    far = {p.outlet_id for p in inlets if p.outlet_id} - set(outlets)
    others = {o.id: o for o in (await session.execute(select(PowerOutlet).where(in_values(PowerOutlet.id, far)))).scalars()} if far else {}
    ids = ({p.device_id for p in inlets} | {o.source_device_id for o in others.values() if o.source_device_id}) - set(devices)
    devs = {**devices, **({d.id: d for d in (await session.execute(select(Device).where(in_values(Device.id, ids)))).scalars()} if ids else {})}
    racks = {r.id: (r.name, r.kind) for r in (await session.execute(select(Rack).where(in_values(Rack.id, {d.rack_id for d in devs.values() if d.rack_id})))).scalars()}
    feeds = {f: f"{p} {n}" for f, n, p in (await session.execute(
        select(PowerFeed.id, PowerFeed.name, PowerPanel.name).join(PowerPanel, PowerPanel.id == PowerFeed.panel_id)
        .where(in_values(PowerFeed.id, {o.feed_id for o in [*outlets.values(), *others.values()] if o.feed_id})))).all()}

    def at(dev_id: uuid.UUID, port_id: uuid.UUID, name: str) -> dict[str, Any]:
        d = devs.get(dev_id)
        if d is None or (vis is not None and d.id not in vis):
            return {"kind": "no_permission"}
        return {"kind": "port", "port_id": str(port_id), "port_name": name, "device_id": str(d.id), "device_name": d.name,
                "rack_id": str(d.rack_id) if d.rack_id else None, "rack_name": racks.get(d.rack_id, (None, None))[0], "rack_kind": racks.get(d.rack_id, (None, None))[1],
                "u_position": d.u_position}

    def source(o: PowerOutlet | None) -> dict[str, Any]:
        if o is None:
            return {"kind": "missing"}
        if o.source_device_id:
            end = at(o.source_device_id, o.id, o.label)
            return end if end["kind"] == "no_permission" else {**end, "feed": feeds.get(o.feed_id) if o.feed_id else None}
        return {"kind": "outlet", "port_id": str(o.id), "port_name": o.label, "feed": feeds.get(o.feed_id) if o.feed_id else None}

    def row(x: Any, kind: str, name: str, dev: uuid.UUID, hole: str | None) -> dict[str, Any]:
        return {"id": str(x.id), "device_id": str(dev), "name": name, "type": kind, "model_port": hole,
                "position": None, "peer_port_id": None, "card_id": None, "card_port": None, "blank": False}

    return {
        "power_ports": [row(p, "power", p.name, p.device_id, p.model_port) for p in inlets if p.device_id in devices]
        + [row(o, "outlet", o.label, o.source_device_id, o.model_outlet) for o in sorted(outlets.values(), key=lambda o: o.label)
           if o.source_device_id],
        "power_cables": [{"id": str(p.id), "power": True, "label": None, "type": "power", "color": None, "length_m": None, "status": "connected",
                          "source": "manual", "description": p.description, "route": p.route,
                          "a": source(outlets.get(p.outlet_id) or others.get(p.outlet_id)), "b": at(p.device_id, p.id, p.name)}
                         for p in inlets if p.outlet_id],
    }


async def _hole(session: AsyncSession, end: End, kind: str) -> tuple[Device, str]:
    """型號圖上的插座或電源；沒有就拒絕，不憑空建。"""
    dev = (await session.execute(select(Device).where(Device.id == end.device_id).with_for_update())).scalar_one_or_none()
    model = await session.get(DeviceModel, dev.device_model_id) if dev and dev.device_model_id else None
    comp, name = (model.components if model else None) or {}, end.model_port or ""
    if dev is None or name not in {x.get("name") for x in (comp.get("outlets") or [] if kind == "outlet" else power_of(comp))}:
        raise HTTPException(422, detail=ui_detail("wiring_no_such_hole", "型號上沒有這個孔", port=name, device=dev.name if dev else ""))
    return dev, name


async def feed_of(session: AsyncSession, device_id: uuid.UUID) -> uuid.UUID | None:
    """這台 PDU 由哪個迴路供電：照它已經登錄的插座，沒有就看它自己的電源插在哪。看到兩個以上就不猜。"""
    for q in (select(PowerOutlet.feed_id).where(PowerOutlet.source_device_id == device_id),
              select(PowerOutlet.feed_id).join(DevicePowerPort, DevicePowerPort.outlet_id == PowerOutlet.id).where(DevicePowerPort.device_id == device_id)):
        got = set((await session.execute(q.where(PowerOutlet.feed_id.is_not(None)).distinct().limit(2))).scalars())
        if got:
            return got.pop() if len(got) == 1 else None
    return None


async def _outlet(session: AsyncSession, end: End) -> PowerOutlet:
    if end.port_id:
        o = await session.get(PowerOutlet, end.port_id)
        if o is None:
            raise HTTPException(422, detail=ui_detail("outlet_not_found", "找不到這個插座"))
        return o
    dev, name = await _hole(session, end, "outlet")
    rows = list((await session.execute(select(PowerOutlet).where(PowerOutlet.source_device_id == dev.id))).scalars())
    had = next((o for o in rows if o.model_outlet == name), None) or next((o for o in rows if o.model_outlet is None and o.label == name), None)
    if had is not None:
        had.model_outlet = name
        return had
    o = PowerOutlet(label=name[:64], source_device_id=dev.id, model_outlet=name, rack_id=dev.rack_id, feed_id=await feed_of(session, dev.id))
    session.add(o)
    await session.flush()
    return o


async def _inlet(session: AsyncSession, end: End) -> DevicePowerPort:
    if end.port_id:
        p = (await session.execute(select(DevicePowerPort).where(DevicePowerPort.id == end.port_id).with_for_update())).scalar_one_or_none()
        if p is None:
            raise HTTPException(422, detail=ui_detail("port_not_found", "找不到這個連接埠"))
        return p
    dev, name = await _hole(session, end, "power")
    rows = list((await session.execute(select(DevicePowerPort).where(DevicePowerPort.device_id == dev.id))).scalars())
    had = next((p for p in rows if p.model_port == name), None) or next((p for p in rows if p.name == name[:64] and p.model_port in (None, name)), None)
    if had is not None:
        had.model_port = name
        return had
    if any(p.name == name[:64] for p in rows):
        raise HTTPException(409, detail=ui_detail("wiring_hole_taken", "這個孔的名稱已經用在別的孔", port=name, device=dev.name))
    p = DevicePowerPort(device_id=dev.id, name=name[:64], model_port=name)
    session.add(p)
    await session.flush()
    return p


async def plug(session: AsyncSession, inlet: DevicePowerPort, outlet: PowerOutlet) -> None:
    if outlet.source_device_id == inlet.device_id:
        raise HTTPException(422, detail=ui_detail("power_own_outlet", "不能接到自己的插座"))
    await ensure_outlet_free(session, outlet.id, psu_id=inlet.id)
    inlet.outlet_id = outlet.id


async def connect(session: AsyncSession, outlet: End, inlet: End) -> DevicePowerPort:
    """接一條電力線（不 commit）。"""
    o, p = await _outlet(session, outlet), await _inlet(session, inlet)
    if p.outlet_id is not None:
        dev = await session.get(Device, p.device_id)
        raise HTTPException(409, detail=ui_detail("power_inlet_busy", "這個電源已經接了插座", port=p.name, device=dev.name if dev else ""))
    await plug(session, p, o)
    await session.flush()
    return p


async def move(session: AsyncSession, line: DevicePowerPort, side: str, to: End) -> DevicePowerPort:
    """改接一端（不 commit）：A＝換插座，B＝同一個插座換成供電給別的電源。回這條線現在是哪一顆電源。"""
    if side == "A":
        await plug(session, line, await _outlet(session, to))
        now = line
    else:
        now = await _inlet(session, to)
        if now.id == line.id:
            return line
        outlet = await session.get(PowerOutlet, line.outlet_id) if line.outlet_id else None
        if outlet is None:
            raise HTTPException(422, detail=ui_detail("outlet_not_found", "找不到這個插座"))
        if now.outlet_id is not None:
            dev = await session.get(Device, now.device_id)
            raise HTTPException(409, detail=ui_detail("power_inlet_busy", "這個電源已經接了插座", port=now.name, device=dev.name if dev else ""))
        line.outlet_id = None
        await session.flush()
        await plug(session, now, outlet)
    line.route = None                       # 拖過的位置是照原本的孔算的
    await session.flush()
    return now


async def pin(session: AsyncSession, kind: str, port_id: uuid.UUID, to: End | None, *, rack: tuple[uuid.UUID | None] | None = None) -> dict[str, Any]:
    """「這個插座（電源）就是圖上這一孔」：線不變，只記位置。`to` 是 None＝取消；這時 `rack` 有給（含 None）就把插座放回原來的機櫃。回稽核內容。"""
    if kind == "outlet":
        o = await _outlet(session, End(port_id=port_id))
        if to is None:
            o.model_outlet = o.source_device_id = None
            if rack is not None:
                if rack[0] is not None and await session.get(Rack, rack[0]) is None:
                    raise HTTPException(422, detail=ui_detail("rack_not_found", "找不到這個機櫃"))
                o.rack_id = rack[0]
            return {"source_device_id": None, "model_outlet": None, **({"rack_id": str(rack[0]) if rack[0] else None} if rack is not None else {})}
        dev, name = await _hole(session, to, "outlet")
        taken = await session.scalar(select(PowerOutlet).where(PowerOutlet.source_device_id == dev.id, PowerOutlet.model_outlet == name, PowerOutlet.id != o.id))
        if taken is not None:
            raise HTTPException(409, detail=ui_detail("wiring_hole_taken", "這個孔的名稱已經用在別的孔", port=name, device=dev.name))
        user = await session.scalar(select(DevicePowerPort.device_id).where(DevicePowerPort.outlet_id == o.id).limit(1))
        if user == dev.id:
            raise HTTPException(422, detail=ui_detail("power_own_outlet", "不能接到自己的插座"))
        before = o.rack_id
        o.source_device_id, o.model_outlet = dev.id, name
        o.rack_id = dev.rack_id or o.rack_id
        return {"source_device_id": str(dev.id), "model_outlet": name, "previous_rack_id": str(before) if before else None}
    p = await _inlet(session, End(port_id=port_id))
    if to is None:
        p.model_port = None
        return {"model_port": None}
    dev, name = await _hole(session, to, "power")
    if dev.id != p.device_id or await session.scalar(select(DevicePowerPort.id).where(
            DevicePowerPort.device_id == dev.id, DevicePowerPort.model_port == name, DevicePowerPort.id != p.id)):
        raise HTTPException(409, detail=ui_detail("wiring_hole_taken", "這個孔的名稱已經用在別的孔", port=name, device=dev.name))
    p.model_port = name
    return {"model_port": name}
