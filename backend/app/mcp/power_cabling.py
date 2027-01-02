"""plan_cabling 的電源線：PDU（UPS）的插座 → 設備的電源。

跟網路線同一張規劃票、同一張確認卡；寫入走 services/wiring_power.connect，跟接線圖上點插座再點電源是同一段程式。
電源線沒有「規劃中」這種狀態（線＝這顆電源記著插在哪），所以票一確認就是已接上。
"""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.sqlin import in_values
from app.mcp.cabling_tools import _FREE, _device, _Holes, _natural, _runs, _tool_error
from app.models.device import Device
from app.models.device_model import DeviceModel
from app.models.physical import DevicePowerPort, PowerOutlet
from app.models.user import User
from app.services.device_bays import power_of

#: 機櫃裡常見的兩種：插座 C13 配設備的 C14、C19 配 C20。不同種的也接得起來，但要用另一種線
_FITS = {"c14": ("c13", "c15"), "c16": ("c15", "c13"), "c20": ("c19", "c21"), "c22": ("c21", "c19")}
_CORD = {"c13": "C14", "c15": "C14", "c19": "C20", "c21": "C20", "c14": "C13", "c16": "C15", "c20": "C19", "c22": "C21"}


def _iec(media: str | None) -> str | None:
    tail = (media or "").lower().rsplit("-", 1)[-1]
    return tail if tail in _CORD else None


class Sockets(_Holes):
    """一台裝置的插座（或電源）：已登錄的，加上型號有、還沒登錄的。"""

    def __init__(self, dev: Device, rows: list[Any], model: list[dict[str, Any]], busy: set[uuid.UUID], *, outlet: bool) -> None:
        self.dev, self.by, self.names, self.taken, self.consoles = dev, {}, {}, set(), set()
        self.media: dict[str, str | None] = {}                    # 顯示的名稱 → C13、C19…
        self.free: list[str] = []
        kinds = {str(q.get("name") or ""): _iec(q.get("media")) for q in model}
        used: set[str] = set()
        for r in rows:
            name, hole = (r.label, r.model_outlet) if outlet else (r.name, r.model_port)
            hole = hole or (name if name in kinds else None)      # 名稱跟圖上的孔一樣就是那一孔（接線時也是這樣認）
            used |= {hole} if hole else set()
            self._add(name, {"port_id": str(r.id)}, name)
            if hole:
                self._add(hole, {"port_id": str(r.id)}, name)
            self.media[name] = kinds.get(hole or "")
            if r.id not in busy:
                self.free.append(name)
        for name, kind in kinds.items():
            if name and name not in used:
                self._add(name, {"device_id": str(dev.id), "model_port": name}, name)
                self.media[name] = kind
                self.free.append(name)
        self.free.sort(key=_natural)

    def take(self, n: int, wanted: list[str | None]) -> str:
        """前 n 個空的；知道對面是哪一種電源時先挑合的插座。"""
        left = [x for x in self.free if x not in self.taken]
        if not n or len(left) < n:
            raise _tool_error(f"{self.dev.name} has only {len(left)} free, {n} wanted")
        got = []
        for i in range(n):
            want = _FITS.get(wanted[i] or "") if i < len(wanted) else None
            pick = next((x for x in left if want and self.media[x] in want), left[0])
            left.remove(pick)
            got.append(pick)
        self.taken.update(got)
        return ", ".join(got)


async def sockets_of(session: AsyncSession, devices: list[Device]) -> dict[tuple[uuid.UUID, str], Sockets]:
    """每一台的插座（outlet）與電源（power）。"""
    ids = {d.id for d in devices}
    if not ids:
        return {}
    outlets: dict[uuid.UUID, list[PowerOutlet]] = {}
    for o in (await session.execute(select(PowerOutlet).where(in_values(PowerOutlet.source_device_id, ids)))).scalars():
        if o.source_device_id:
            outlets.setdefault(o.source_device_id, []).append(o)
    inlets: dict[uuid.UUID, list[DevicePowerPort]] = {}
    for p in (await session.execute(select(DevicePowerPort).where(in_values(DevicePowerPort.device_id, ids)))).scalars():
        inlets.setdefault(p.device_id, []).append(p)
    of = [o.id for rows in outlets.values() for o in rows]
    busy = {i for i in (await session.execute(select(DevicePowerPort.outlet_id).where(in_values(DevicePowerPort.outlet_id, of)))).scalars() if i} if of else set()
    busy |= {p.id for rows in inlets.values() for p in rows if p.outlet_id}
    models = {d.device_model_id for d in devices if d.device_model_id}
    comp = {m.id: m.components or {} for m in (await session.execute(select(DeviceModel).where(in_values(DeviceModel.id, models)))).scalars()} if models else {}
    out: dict[tuple[uuid.UUID, str], Sockets] = {}
    for d in devices:
        c = comp.get(d.device_model_id, {}) if d.device_model_id else {}
        out[d.id, "outlet"] = Sockets(d, outlets.get(d.id, []), list(c.get("outlets") or []), busy, outlet=True)
        out[d.id, "power"] = Sockets(d, inlets.get(d.id, []), power_of(c), busy, outlet=False)
    return out


async def power_summary(session: AsyncSession, devices: list[Device]) -> dict[str, Any]:
    """機櫃總覽裡的電源部分：哪些電源還沒插、哪些插座空著。這幾座機櫃裡沒有 PDU 或 UPS 時不列。"""
    got = await sockets_of(session, devices)
    if not any(k[1] == "outlet" and s.names for k, s in got.items()):
        return {}
    loose = [f"{s.dev.name}: {', '.join(_runs(s.free))}" for k, s in got.items() if k[1] == "power" and s.free]
    spare = {s.dev.name: _runs(s.free)[:12] for k, s in got.items() if k[1] == "outlet" and s.free}
    return {**({"power_supplies_without_outlet": loose[:60]} if loose else {}), **({"free_outlets": spare} if spare else {})}


async def power_hint(session: AsyncSession, user: User, devices: list[Device]) -> dict[str, Any]:
    """list_power、get_device 也寫出空插座與沒插的電源，以及怎麼接：只在接線工具裡有的話，模型查到這裡就說「沒有插座資料」（2027-01-02 實測）。"""
    got = await sockets_of(session, devices)
    spare = {s.dev.name: _runs(s.free)[:12] for k, s in got.items() if k[1] == "outlet" and s.free}
    loose = [f"{s.dev.name}: {', '.join(_runs(s.free))}" for k, s in got.items() if k[1] == "power" and s.free][:60]
    if not spare and not loose:
        return {}
    how = {"to_connect_power": "call plan_cabling with power true; a_ports and b_ports may be \"free\""} if getattr(user, "is_admin", False) else {}
    return {**how, **({"free_outlets": spare} if spare else {}), **({"power_supplies_without_outlet": loose} if loose else {})}


async def pairs_of(session: AsyncSession, rows: list[dict[str, Any]], limit: int) -> tuple[list[dict[str, Any]], list[str]]:
    """links → 一條一條的（插座, 電源），與要提醒的事。"""
    found = {ref: await _device(session, ref) for ref in {str(x.get(k) or "") for x in rows for k in ("a_device", "b_device")}}
    got = await sockets_of(session, list({d.id: d for d in found.values()}.values()))
    pairs: list[dict[str, Any]] = []
    notes: list[str] = []
    for x in rows:
        a, b = (found[str(x.get(f"{s}_device") or "")] for s in "ab")
        ta, tb = str(x.get("a_ports") or ""), str(x.get("b_ports") or "")
        if not got[a.id, "outlet"].names and got[b.id, "outlet"].names:         # 說反了：插座在 b
            a, b, ta, tb = b, a, tb, ta
        src, dst = got[a.id, "outlet"], got[b.id, "power"]
        if not src.names:
            raise _tool_error(f"{a.name} has no outlets: a_device must be a PDU or UPS whose model has outlets")
        if not dst.names:
            raise _tool_error(f"{b.name} has no power supplies on record; set its device model or add them on the device page")
        if m := _FREE.fullmatch(tb.strip()):
            tb = dst.take(int(m[1] or 1), [])
        pb = dst.pick(tb)
        if m := _FREE.fullmatch(ta.strip()):
            ta = src.take(int(m[1] or len(pb)), [dst.media[n] for n, _ in pb])
        pa = src.pick(ta)
        if len(pa) != len(pb):
            raise _tool_error(f"{a.name} has {len(pa)} outlet(s) but {b.name} has {len(pb)} power supplies: both sides need the same number")
        for (na, ea), (nb, eb) in zip(pa, pb, strict=True):
            text = f"{a.name} {na} → {b.name} {nb}"
            pairs.append({"a": ea, "b": eb, "label": None, "text": text, "from": str(a.id), "to": str(b.id)})
            o, p = src.media[na], dst.media[nb]
            if o and p and o not in _FITS.get(p, (o,)):
                notes.append(f"{text}: {o.upper()} outlet and {p.upper()} inlet, needs a {_CORD[o]} to {_CORD[p]} cord")
        if len(pairs) > limit:
            raise _tool_error(f"{len(pairs)} cords; at most {limit} at a time")
    return pairs, notes + await _one_source(session, pairs, {d.id: d for d in found.values()})


async def _one_source(session: AsyncSession, pairs: list[dict[str, Any]], devices: dict[uuid.UUID, Device]) -> list[str]:
    """有兩顆以上電源的設備，全部接到同一台 PDU（或同一個迴路）就沒有備援：講出來，不擋。"""
    from app.services.wiring_power import feed_of
    feeds = {i: await feed_of(session, i) for i in {uuid.UUID(p["from"]) for p in pairs}}
    at: dict[uuid.UUID, list[tuple[uuid.UUID | None, uuid.UUID | None]]] = {}            # 設備 → 每顆電源的（PDU, 迴路）
    for p in pairs:
        at.setdefault(uuid.UUID(p["to"]), []).append((uuid.UUID(p["from"]), feeds[uuid.UUID(p["from"])]))
    for dev, pdu, feed in (await session.execute(
            select(DevicePowerPort.device_id, PowerOutlet.source_device_id, PowerOutlet.feed_id).join(PowerOutlet, PowerOutlet.id == DevicePowerPort.outlet_id)
            .where(in_values(DevicePowerPort.device_id, at)))).all():
        at[dev].append((pdu, feed))
    out = []
    for dev, rows in at.items():
        if len(rows) < 2:
            continue
        if len({pdu for pdu, _ in rows}) == 1:
            out.append(f"{devices[dev].name}: every power supply is on the same PDU, no redundancy")
        elif None not in {f for _, f in rows} and len({f for _, f in rows}) == 1:
            out.append(f"{devices[dev].name}: every power supply is on the same circuit, no redundancy")
    return out


async def connect_pairs(session: AsyncSession, pairs: list[dict[str, Any]]) -> list[DevicePowerPort]:
    from app.services.wiring import End
    from app.services.wiring_power import connect

    def end(e: dict[str, str]) -> End:
        return End(port_id=uuid.UUID(e["port_id"])) if "port_id" in e else End(device_id=uuid.UUID(e["device_id"]), model_port=e["model_port"])
    return [await connect(session, end(p["a"]), end(p["b"])) for p in pairs]


async def try_pairs(session: AsyncSession, pairs: list[dict[str, Any]]) -> HTTPException | None:
    """真的接一次再還原，檢查跟網頁上接線完全一樣。"""
    trial = await session.begin_nested()
    try:
        await connect_pairs(session, pairs)
    except HTTPException as exc:
        return exc
    finally:
        await trial.rollback()
    return None
