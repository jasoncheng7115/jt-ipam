"""機櫃接線圖：一次讀出幾座機櫃的埠與線、一次接好一批線。

- 只讀資料庫裡已經有的線（cables）；打開接線圖不會寫入任何東西
- 看不到的裝置：不回名稱與 id，那一端只說「沒有權限」
- 接一批線是同一個交易：任何一條不能接，整批都不建，並一次列出所有原因
- 「規劃中」的線在這裡也算占用：兩個人不會把同一個孔規劃給兩條線（舊資料裡重複的照樣看得到，不動它）
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.sqlin import in_values
from app.core.ui_error import ui_detail
from app.models.device import Device
from app.models.device_model import DeviceModel
from app.models.location import Rack
from app.models.physical import Cable, CableTermination, DevicePort
from app.models.user import User
from app.services.arp_precedence import normalize_mac
from app.services.device_cards import CARD_ORIGIN
from app.services.permission import visible_ids
from app.services.physical_links import lock_ports

#: 圖上找得到孔的埠類型；其他（bridge、bond、vlan…）只在它有接線時才回
SOCKET_TYPES = ("network", "front", "rear", "console")
MAX_LINKS = 256
SPOT_KEY = re.compile(r"^@(front|rear):-?\d{1,4},-?\d{1,4}$")


@dataclass(frozen=True)
class End:
    """一條線的一端：已登錄的埠，或某台裝置型號圖上的一個孔（還沒登錄成埠，接線時一併登錄）。"""
    port_id: uuid.UUID | None = None
    device_id: uuid.UUID | None = None
    model_port: str | None = None
    name: str | None = None          # 圖上有、型號資料沒列名稱的孔（`@面:x,y`）：新登錄的埠叫什麼


async def overview(session: AsyncSession, user: User, rack_ids: list[uuid.UUID]) -> dict[str, Any]:
    """網路線（ports、cables）與電力線（power_ports、power_cables）。"""
    from app.services import wiring_power
    vis = await visible_ids(session, user=user, object_type="device")
    devices = {d.id: d for d in (await session.execute(
        select(Device).where(in_values(Device.rack_id, rack_ids)))).scalars() if vis is None or d.id in vis}
    return {**await _network(session, vis, devices), **await wiring_power.overview(session, vis, devices)}


async def _network(session: AsyncSession, vis: set[uuid.UUID] | None, devices: dict[uuid.UUID, Device]) -> dict[str, Any]:
    if not devices:
        return {"ports": [], "cables": []}
    on = CableTermination.object_type == "device_port"
    cabled = select(CableTermination.object_id).where(on)
    ports = {p.id: p for p in (await session.execute(select(DevicePort).where(
        in_values(DevicePort.device_id, devices),
        or_(DevicePort.type.in_(SOCKET_TYPES), DevicePort.id.in_(cabled))))).scalars()}
    cable_ids = set((await session.execute(select(CableTermination.cable_id).where(
        on, in_values(CableTermination.object_id, ports)))).scalars()) if ports else set()
    if not cable_ids:
        return {"ports": [_port(p) for p in ports.values()], "cables": []}
    cables = (await session.execute(select(Cable).where(
        in_values(Cable.id, cable_ids), Cable.status != "decommissioned").order_by(Cable.created_at, Cable.id))).scalars().all()
    ends: dict[uuid.UUID, dict[str, CableTermination]] = {}
    for t in (await session.execute(select(CableTermination).where(in_values(CableTermination.cable_id, cable_ids)))).scalars():
        ends.setdefault(t.cable_id, {})[t.side] = t
    far = {t.object_id for e in ends.values() for t in e.values() if t.object_type == "device_port"} - set(ports)
    far_ports = {p.id: p for p in (await session.execute(select(DevicePort).where(in_values(DevicePort.id, far)))).scalars()} if far else {}
    far_devs = {p.device_id for p in far_ports.values()} - set(devices)
    others = {d.id: d for d in (await session.execute(select(Device).where(in_values(Device.id, far_devs)))).scalars()} if far_devs else {}
    names = {r.id: (r.name, r.kind) for r in (await session.execute(select(Rack).where(
        in_values(Rack.id, {d.rack_id for d in [*devices.values(), *others.values()] if d.rack_id})))).scalars()}

    def end(t: CableTermination | None) -> dict[str, Any] | None:
        if t is None:
            return None
        if t.object_type != "device_port":
            return {"kind": "external", "port_name": t.port_label or t.object_type}
        p = ports.get(t.object_id) or far_ports.get(t.object_id)
        if p is None:
            return {"kind": "missing"}
        d = devices.get(p.device_id) or others.get(p.device_id)
        if d is None or (vis is not None and d.id not in vis):
            return {"kind": "no_permission"}
        return {"kind": "port", "port_id": str(p.id), "port_name": p.name, "device_id": str(d.id), "device_name": d.name,
                "rack_id": str(d.rack_id) if d.rack_id else None, "rack_name": names.get(d.rack_id, (None, None))[0], "rack_kind": names.get(d.rack_id, (None, None))[1],
                "u_position": d.u_position, "vlan": _vlan(p)}

    return {
        "ports": [_port(p) for p in ports.values()],
        "cables": [{"id": str(c.id), "label": c.label, "type": c.type, "color": c.color,
                    "length_m": float(c.length_m) if c.length_m is not None else None, "status": c.status, "source": c.source,
                    "description": c.description, "route": c.route,
                    "a": end(ends.get(c.id, {}).get("A")), "b": end(ends.get(c.id, {}).get("B"))} for c in cables],
    }


def _vlan(p: DevicePort) -> dict[str, Any] | None:
    """這個埠的 VLAN 設定（接線圖照它上色）；沒有來源回報就是 None，不猜。

    不帶標籤的 VLAN 可以有好幾個：進來的封包歸 PVID，所以以 PVID 為準；
    PVID 不在裡面又不只一個，就不知道是哪一個，留空不猜。
    """
    if not (p.vlan_mode or p.pvid or p.untagged_vlans or p.tagged_vlans):
        return None
    trunk = p.vlan_mode == "trunk" or bool(p.tagged_vlans)
    plain = p.untagged_vlans or []
    return {"mode": "trunk" if trunk else "access", "id": p.pvid if not plain or p.pvid in plain else plain[0] if len(plain) == 1 else None}


def _port(p: DevicePort) -> dict[str, Any]:
    return {"id": str(p.id), "device_id": str(p.device_id), "name": p.name, "type": p.type, "position": p.position,
            "peer_port_id": str(p.peer_port_id) if p.peer_port_id else None,
            "card_id": str(p.card_id) if p.card_id else None, "card_port": p.card_port, "model_port": p.model_port,
            "mac": normalize_mac(p.mac_address) or None,      # 同一張網卡的橋接與改名前的埠：用 MAC 認出是哪一孔
            "blank": p.source_origin == CARD_ORIGIN}        # 裝卡時建立的，還沒有人認領：可以換成主機原本的埠


def same_hole(port_name: str, port_type: str | None, hole: str, kind: str | None) -> bool:
    """配線架的孔：型號上正面 01，登錄的埠可能叫 01、1、F01、F1；背面 01 可能叫 01 (rear)、R01、R1、01（類型是背面）。"""
    if kind not in ("front", "rear") or port_type != kind or not hole.isdigit():
        return False
    m = re.fullmatch(r"(?:F|R)?0*(\d+)(?: ?\(rear\))?", port_name.strip(), re.IGNORECASE)
    return bool(m) and int(m[1]) == int(hole)


async def _from_model(session: AsyncSession, end: End) -> DevicePort:
    """型號圖上的孔：這台裝置還沒有登錄對應的埠就建一個。型號裡沒有這個孔一律拒絕，不憑空建。"""
    dev = (await session.execute(select(Device).where(Device.id == end.device_id).with_for_update())).scalar_one_or_none()
    model = await session.get(DeviceModel, dev.device_model_id) if dev and dev.device_model_id else None
    rear, name = (end.model_port or "").startswith("rear:"), (end.model_port or "").removeprefix("rear:")
    spec = next((p for p in (model.components.get("ports") or []) if p.get("name") == name and (p.get("type") == "rear") == rear), None) if model else None
    # 型號資料沒列、設備圖上看得到的孔：以位置為代號。有沒有畫是前端的事，這裡只要求裝置真的有型號
    spot = bool(model and SPOT_KEY.match(end.model_port or ""))
    if dev is None or (spec is None and not spot):
        raise HTTPException(422, detail=ui_detail("wiring_no_such_hole", "型號上沒有這個孔", port=name, device=dev.name if dev else ""))
    had = (await session.execute(select(DevicePort).where(
        DevicePort.device_id == dev.id, DevicePort.model_port == end.model_port).limit(1))).scalar_one_or_none()
    if had is not None:
        return had
    if spot:
        return await _named(session, dev, end)
    kind = spec.get("type") if spec and spec.get("type") in SOCKET_TYPES else "network"
    # 配線架正面、背面的孔號相同，埠名要分得開：F01／R01
    full = ("F" if kind == "front" else "R") + name if kind in ("front", "rear") and name[:1].isdigit() else name
    same = (await session.execute(select(DevicePort).where(DevicePort.device_id == dev.id, DevicePort.name == full))).scalar_one_or_none()
    if same is None and kind in ("front", "rear"):                      # 已經用別的寫法登錄過（01、01 (rear)）：就是它，不再建一個
        rows = (await session.execute(select(DevicePort).where(DevicePort.device_id == dev.id, DevicePort.type == kind, DevicePort.model_port.is_(None)))).scalars()
        same = next((p for p in rows if same_hole(p.name, p.type, name, kind)), None)
    if same is not None:
        if same.model_port is not None:       # 這個名稱已經指定給別的孔：不改它
            raise HTTPException(409, detail=ui_detail("wiring_hole_taken", "這個孔的名稱已經用在別的孔", port=full, device=dev.name))
        same.model_port = end.model_port
        return same
    number = "".join(ch for ch in name if ch.isdigit())
    port = DevicePort(device_id=dev.id, name=full, type=kind, model_port=end.model_port,
                      position=int(number) if name.isdigit() and len(number) < 6 else None)
    session.add(port)
    await session.flush()
    return port


async def _named(session: AsyncSession, dev: Device, end: End) -> DevicePort:
    name = (end.name or "").strip() or f"Port {(end.model_port or '')[1:]}"
    same = (await session.execute(select(DevicePort).where(DevicePort.device_id == dev.id, DevicePort.name == name))).scalar_one_or_none()
    if same is not None and same.model_port is not None:
        raise HTTPException(409, detail=ui_detail("wiring_hole_taken", "這個孔的名稱已經用在別的孔", port=name, device=dev.name))
    if same is not None:
        same.model_port = end.model_port
        return same
    port = DevicePort(device_id=dev.id, name=name, type="network", model_port=end.model_port)
    session.add(port)
    await session.flush()
    return port


async def connect_many(session: AsyncSession, links: list[dict[str, Any]], attrs: dict[str, Any]) -> list[Cable]:
    """一批線接好（不 commit）。links：[{a: End, b: End, label}]；attrs：每條共用的類型、顏色、長度、狀態、說明。"""
    pairs: list[tuple[uuid.UUID, uuid.UUID]] = []
    for x in links:
        ids = [e.port_id or (await _from_model(session, e)).id for e in (x["a"], x["b"])]
        pairs.append((ids[0], ids[1]))
    flat = [i for p in pairs for i in p]
    if len(set(flat)) != len(flat):
        raise HTTPException(422, detail=ui_detail("wiring_port_twice", "同一個埠在這一批裡用了兩次"))
    await _free_ports(session, flat)
    out: list[Cable] = []
    for x, (a, b) in zip(links, pairs, strict=True):
        c = Cable(**attrs, label=x.get("label"))
        session.add(c)
        await session.flush()
        session.add_all([CableTermination(cable_id=c.id, side=s, object_type="device_port", object_id=i) for s, i in (("A", a), ("B", b))])
        out.append(c)
    await session.flush()
    return out


async def move_end(session: AsyncSession, cable: Cable, side: str, to: End) -> dict[str, Any]:
    """把一條線的一端改接到別的孔（不 commit）。線標、類型、另一端都不變；拖過的走線只留繞哪邊，位置重新算。回稽核內容。"""
    port_id = to.port_id or (await _from_model(session, to)).id
    ends = {t.side: t for t in (await session.execute(select(CableTermination).where(CableTermination.cable_id == cable.id).with_for_update())).scalars()}
    now, other = ends.get(side), ends.get("B" if side == "A" else "A")
    if other is not None and other.object_type == "device_port" and other.object_id == port_id:
        raise HTTPException(422, detail=ui_detail("wiring_port_twice", "同一個埠在這一批裡用了兩次"))
    was = str(now.object_id) if now is not None and now.object_type == "device_port" else None
    if was == str(port_id):
        return {}
    await _free_ports(session, [port_id], but=cable.id)
    if now is None:
        session.add(CableTermination(cable_id=cable.id, side=side, object_type="device_port", object_id=port_id))
    else:
        now.object_type, now.object_id, now.port_label = "device_port", port_id, None
    if cable.route:
        cable.route = {k: v for k, v in cable.route.items() if k in ("shape", "cross", "side")} or None
    if cable.source == "auto":
        cable.source = "manual"          # 人改過＝確認過：之後系統不再更新或撤掉它
    await session.flush()
    return {"side": side, "from_port_id": was, "to_port_id": str(port_id)}


async def _free_ports(session: AsyncSession, flat: list[uuid.UUID], *, but: uuid.UUID | None = None) -> None:
    """鎖住這些埠，並確認都沒有接線（含規劃中的）；`but` 這條線不算。"""
    ports = await lock_ports(session, flat)
    if len(ports) != len(flat):
        raise HTTPException(422, detail=ui_detail("port_not_found", "找不到這個連接埠"))
    busy = (await session.execute(
        select(DevicePort.name, Device.name, Cable.label).select_from(CableTermination)
        .join(Cable, Cable.id == CableTermination.cable_id).join(DevicePort, DevicePort.id == CableTermination.object_id)
        .join(Device, Device.id == DevicePort.device_id)
        .where(CableTermination.object_type == "device_port", in_values(CableTermination.object_id, flat), *([Cable.id != but] if but else []),
               Cable.status.in_(("connected", "planned"))).order_by(Device.name, DevicePort.position, DevicePort.name))).all()
    if busy:
        port, device, label = busy[0]
        raise HTTPException(409, detail=ui_detail(
            "wiring_ports_busy" if len(busy) > 1 else "port_occupied", f"{device} {port} 已經接了另一條纜線",
            port=port, device=device, cable=label or "", n=len(busy), list=", ".join(f"{d} {p}" for p, d, _c in busy[:8])))
