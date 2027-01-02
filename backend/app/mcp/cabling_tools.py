"""接線圖的 MCP／AI 對話工具：看接線、規劃一批線、照規劃建立。

- `get_rack_wiring`：某幾座機櫃裡每台裝置接了什麼、還有哪些孔空著（全域讀取，與 REST GET /wiring 相同）。
- `plan_cabling`：說要接哪些孔，伺服器找出對應的埠並真的試接一次再還原，回逐條結果與一張規劃票。不寫入任何東西。
- `apply_cabling`：只收規劃票（列在 MUTATING_TOOLS：管理員、唯讀金鑰不能用、AI 對話要人按確認）。線的內容在伺服器這邊，
  模型改不了；同一張票按兩次不會接兩次。

只會新增纜線：不改接、不刪除。寫入走 services/wiring.connect_many，跟網頁按「接線」是同一段程式。
"""
from __future__ import annotations

import json
import re
import secrets
import uuid
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.sqlin import in_values
from app.models.device import Device
from app.models.device_model import DeviceModel
from app.models.location import Rack
from app.models.physical import Cable, CableTermination, DevicePort, DevicePowerPort
from app.models.user import User
from app.services.device_cards import same_name
from app.services.rack import desk_row_name
from app.services.wiring import SOCKET_TYPES, same_hole

PLAN_TTL, DONE_TTL, LOCK_TTL = 600, 86400, 60
MAX_RACKS, MAX_FREE, MAX_CHARS = 8, 60, 9000
NEXT = "If the user asked to connect ports, call plan_cabling now with the ports you chose (power cords: power true). Describing the cables in text does nothing."
_DASH, _TAIL = re.compile(r"\s*[-~]\s*"), re.compile(r"(.*?)(\d+)(\D*)")
_FREE = re.compile(r"free(?:\s*[:x*]?\s*(\d{1,3}))?", re.IGNORECASE)
_KIND = re.compile(r"cat ?\d[a-z]?|dac|aoc|fib(?:er|re)[a-z -]*|om\d|os\d", re.IGNORECASE)
_TICKET = re.compile(r"^[A-Za-z0-9_-]{20,64}$")


def _tool_error(message: str) -> Exception:
    from app.mcp.tools import IPAMToolError
    return IPAMToolError(message)


def _key(name: str) -> str:
    """比對用：Gi1/0/1 與 GigabitEthernet1/0/1、F1 與 F01 是同一個孔。"""
    return re.sub(r"(?<!\d)0+(?=\d)", "", same_name(re.sub(r"\s+", " ", name)))


def _span(part: str) -> list[str]:
    """`Gi1/0/1-16`、`F10-F13`、`Ethernet 1/1/1-1/1/4`、`PCIe3-1-3`、`01-24 (rear)` → 一個一個的名稱；不是範圍回空的。"""
    for sep in _DASH.finditer(part):
        a, b = _TAIL.fullmatch(part[:sep.start()]), _TAIL.fullmatch(part[sep.end():])
        if a and b and a[3].lower() in ("", b[3].lower()) and a[1].lower().endswith(b[1].lower()) and int(a[2]) < int(b[2]) <= int(a[2]) + 255:
            return [f"{a[1]}{str(i).zfill(len(a[2]))}{b[3]}" for i in range(int(a[2]), int(b[2]) + 1)]
    return []


class _Holes:
    """一台裝置叫得出名字的孔：已登錄的埠，加上型號有、還沒登錄的孔（接線時一併登錄）。"""

    def __init__(self, dev: Device, ports: list[DevicePort], model: DeviceModel | None) -> None:
        self.dev, self.by, self.names, self.taken = dev, {}, {}, set()
        #: 主控台孔（port_id 或型號上的名稱）：接得上，但不當成網路孔列出來
        self.consoles = {str(p.id) for p in ports if p.type == "console"}
        for p in ports:
            self._add(p.name, {"port_id": str(p.id)}, p.name)
        for p in ports:                                            # 配線架正面：F01 也可以只說 01
            if p.type == "front" and re.fullmatch(r"[Ff]\d+", p.name):
                self._add(p.name[1:], {"port_id": str(p.id)}, p.name)
        used = {p.model_port for p in ports if p.model_port}
        loose = [p for p in ports if not p.model_port and p.type in ("front", "rear")]
        for q in ((model.components or {}).get("ports") or []) if model else []:
            name, kind = str(q.get("name") or ""), q.get("type")
            ref = f"rear:{name}" if kind == "rear" else name
            if not name or ref in used:
                continue
            twin = next((p for p in loose if same_hole(p.name, p.type, name, kind)), None)
            if twin is not None:                                    # 這個孔已經登錄過，只是寫法不同：F10、R10 都指同一個埠
                self._add(("R" if kind == "rear" else "F") + name, {"port_id": str(twin.id)}, twin.name)
                continue
            end = {"device_id": str(dev.id), "model_port": ref}
            if kind == "console":
                self.consoles.add(ref)
            shown = ("F" if kind == "front" else "R") + name if kind in ("front", "rear") and name[:1].isdigit() else name
            self._add(shown, end, shown)
            if kind != "rear":
                self._add(name, end, shown)

    def _add(self, name: str, end: dict[str, str], shown: str) -> None:
        if _key(name) not in self.by:
            self.by[_key(name)], self.names[_key(name)] = end, shown

    def pick(self, text: str) -> list[tuple[str, dict[str, str]]]:
        """`Gi1/0/1-16`、`LAN 1, LAN 2` → 一個一個的孔。整段本來就是一個孔的名稱（PCIe3-1）時不當成範圍。"""
        out: list[tuple[str, dict[str, str]]] = []
        for part in (x.strip() for x in re.split(r"[,;、，；]", text)):
            if not part:
                continue
            wanted = [part] if _key(part) in self.by else _span(part) or [part]
            for name in wanted:
                if (hit := self.by.get(_key(name))) is None:
                    near = ", ".join(_runs(sorted(set(self.names.values()), key=_natural))[:20])
                    raise _tool_error(f"{self.dev.name} has no port {name!r}. Ports there: {near or '(none)'}. Call plan_cabling again with these names.")
                out.append((self.names[_key(name)], hit))
        if not out:
            raise _tool_error(f"no port given for {self.dev.name}")
        return out


def _natural(name: str) -> list[tuple[int, int, str]]:
    """Gi1/0/2 排在 Gi1/0/10 前面。"""
    return [(0, int(x), "") if x.isdecimal() else (1, 0, x.lower()) for x in re.split(r"(\d+)", name) if x]


def _runs(names: list[str]) -> list[str]:
    """連號的孔收成一段（Gi1/0/2-16、01-24 (rear)），寫法跟 plan_cabling 收的一樣：一座滿的機櫃逐一列出會長到被截斷。"""
    rows = [(m[1], m[2], m[3]) if (m := _TAIL.fullmatch(n)) else (n, "", "") for n in names]
    order = {k: i for i, k in reversed(list(enumerate((a, c) for a, _, c in rows)))}               # 同一種寫法的排在一起
    out: list[str] = []
    run: list[tuple[str, str, str]] = []

    def close() -> None:
        shown = ["".join(x) for x in run]
        out.extend([f"{run[0][0]}{run[0][1]}-{run[-1][1]}{run[0][2]}"] if len(run) > 2 else shown)
        run.clear()
    for a, n, c in sorted(rows, key=lambda x: order[(x[0], x[2])]):
        if run and (not n or not run[-1][1] or (a, c) != (run[-1][0], run[-1][2]) or n != str(int(run[-1][1]) + 1).zfill(len(run[-1][1]))):
            close()
        run.append((a, n, c))
    close()
    return out


def free_ranges(ports: list[tuple[str, str | None]]) -> list[str]:
    """（名稱, 類型）→ 插得了線的孔，收成範圍。"""
    return _runs(sorted((n for n, t in ports if t in SOCKET_TYPES), key=_natural))


async def _device(session: AsyncSession, ref: str) -> Device:
    text = str(ref or "").strip()
    where = [func.lower(Device.name) == text.lower()]
    try:
        where.append(Device.id == uuid.UUID(text))
    except ValueError:
        pass
    rows = (await session.execute(select(Device).where(or_(*where)).limit(6))).scalars().all()
    if len(rows) == 1:
        return rows[0]
    if rows:
        raise _tool_error(f"{len(rows)} devices are named {text!r}; use the device id: " + ", ".join(str(d.id) for d in rows))
    near = (await session.execute(select(Device.name).where(Device.name.icontains(text, autoescape=True)).order_by(Device.name).limit(8))).scalars().all() if text else []
    raise _tool_error(f"no device named {text!r}" + (f"; similar: {', '.join(near)}" if near else ""))


async def _holes(session: AsyncSession, devices: list[Device]) -> dict[uuid.UUID, _Holes]:
    ports: dict[uuid.UUID, list[DevicePort]] = {}
    for p in (await session.execute(select(DevicePort).where(in_values(DevicePort.device_id, {d.id for d in devices})).order_by(DevicePort.position, DevicePort.name))).scalars():
        ports.setdefault(p.device_id, []).append(p)
    ids = {d.device_model_id for d in devices if d.device_model_id}
    models = {m.id: m for m in (await session.execute(select(DeviceModel).where(in_values(DeviceModel.id, ids)))).scalars()} if ids else {}
    return {d.id: _Holes(d, ports.get(d.id, []), models.get(d.device_model_id) if d.device_model_id else None) for d in devices}


def _labels(first: str | None, n: int) -> list[str | None]:
    """線標往後編號：A-01 → A-02；沒有數字、又一次好幾條時補上 -1、-2。"""
    text = (first or "").strip()[:120]
    if not text:
        return [None] * n
    m = re.fullmatch(r"(.*?)(\d+)(\D*)", text)
    if m:
        return [f"{m[1]}{str(int(m[2]) + i).zfill(len(m[2]))}{m[3]}" for i in range(n)]
    return [text] if n == 1 else [f"{text}-{i + 1}" for i in range(n)]


async def get_rack_wiring(session: AsyncSession, *, user: User, racks: list[str] | str | None = None, device: str | None = None) -> dict[str, Any]:
    from app.services.permission import visible_ids
    from app.services.wiring import overview
    wanted = [str(r).strip() for r in ([racks] if isinstance(racks, str) else racks or []) if str(r).strip()][:MAX_RACKS]
    if not wanted:
        raise _tool_error("racks is required: 1 to 8 rack names")
    vis = await visible_ids(session, user=user, object_type="rack")
    rows = [r for r in (await session.execute(select(Rack).where(or_(func.lower(Rack.name).in_([w.lower() for w in wanted]), Rack.id.in_(_uuids(wanted)))))).scalars()  # bounded: 最多 MAX_RACKS 座
            if vis is None or r.id in vis]
    lost = [w for w in wanted if not any(w.lower() in (r.name.lower(), str(r.id)) for r in rows)]
    if lost:
        raise _tool_error(f"rack not found: {', '.join(lost)}")
    if len(rows) > MAX_RACKS:
        raise _tool_error(f"{len(rows)} racks match; use rack ids")
    data = await overview(session, user, [r.id for r in rows])
    seen = await visible_ids(session, user=user, object_type="device")
    devices = [d for d in (await session.execute(select(Device).where(in_values(Device.rack_id, {r.id for r in rows})).order_by(Device.rack_id, Device.u_position.desc().nulls_last(), Device.name))).scalars()
               if (seen is None or d.id in seen) and (not device or device.strip().lower() in d.name.lower())]
    ends: dict[str, dict[str, Any]] = {}
    for c in data["cables"]:
        for mine, far in ((c["a"], c["b"]), (c["b"], c["a"])):
            if mine and mine.get("port_id"):
                to = f"{far['device_name']} {far['port_name']}" if far and far.get("kind") == "port" else (far or {}).get("port_name") or (far or {}).get("kind")
                ends[mine["port_id"]] = {"to": to, "cable": c["label"], "status": c["status"], **({"assumed_by_system": True} if c["source"] == "auto" else {})}
    holes, names, kinds = await _holes(session, devices), {r.id: r.name for r in rows}, {r.id: r.kind for r in rows}
    ports = {p["id"]: p for p in data["ports"]}
    out = []
    for d in devices:
        free, spare, con, linked, seen_ends = [], [], [], [], set()                           # 已登錄的埠、型號上有但還沒登錄的孔
        for k, end in holes[d.id].by.items():
            mark = end.get("port_id") or end["model_port"]
            if mark in seen_ends or mark in ends or (end.get("port_id") and mark not in ports):       # 介面卡在系統裡、不是插孔的（bridge、VLAN）不算空的孔
                continue
            seen_ends.add(mark)
            peer = (ports.get(mark) or {}).get("peer_port_id")
            if peer and (ports.get(peer) or {}).get("device_id") != str(d.id):          # 配線架正背面互相對接不算。知道對面是誰、只是還沒登錄纜線（LLDP 等）：孔上其實有線，不算空的
                linked.append(holes[d.id].names[k])
                continue
            (con if mark in holes[d.id].consoles else free if "port_id" in end else spare).append(holes[d.id].names[k])
        for names_ in (free, spare, con):
            names_.sort(key=_natural)
        out.append({"device": d.name, "type": d.type, "rack": names[d.rack_id], "u": desk_row_name(kinds[d.rack_id], d.u_position) or d.u_position,
                    "connected": [{"port": p["name"], **{k: v for k, v in ends[p["id"]].items() if v is not None}} for p in data["ports"] if p["device_id"] == str(d.id) and p["id"] in ends],
                    "free_count": len(free), **({"free_ports": _runs(free)[:MAX_FREE]} if free else {}),
                    **({"unregistered_sockets": _runs(spare)[:MAX_FREE]} if spare else {}), **({"console_ports": _runs(con)[:MAX_FREE]} if con else {}),
                    **({"linked_without_cable": _runs(sorted(linked, key=_natural))[:MAX_FREE]} if linked else {})})
    from app.mcp.power_cabling import power_summary
    head = {"racks": [r.name for r in rows], "cable_count": len(data["cables"]), "devices_without_cables": [x["device"] for x in out if not x["connected"]],
            **await power_summary(session, [d for d in devices if d.type != "patch_panel"])}
    if len(rows) > 1:                                                   # 「這兩座之間接了哪些線」：直接給，不要模型自己對
        at = {str(d.id): names[d.rack_id] for d in devices}
        over = [f"{at[a['device_id']]} {a['device_name']} {a['port_name']} ↔ {at[b['device_id']]} {b['device_name']} {b['port_name']}" + (f" [{c['label']}]" if c["label"] else "")
                for c in data["cables"] if (a := c["a"]) and (b := c["b"]) and a.get("device_id") in at and b.get("device_id") in at and at[a["device_id"]] != at[b["device_id"]]]
        head |= {"cables_between_racks": over[:80], "cables_between_racks_count": len(over)}
    out, note = _shorten(out, one_rack=len(rows) == 1, room=MAX_CHARS - len(json.dumps({k: v for k, v in head.items() if k in ('power_supplies_without_outlet', 'free_outlets')}, ensure_ascii=False)))
    # 模型常常看完清單就用文字「規劃」起來，使用者等不到確認卡（2027-01-01 實測）：在結果裡講明下一步
    return {**({"next_step": NEXT} if getattr(user, "is_admin", False) else {}), **({"note": note} if note else {}), **head, "devices": out}


def _shorten(out: list[dict[str, Any]], *, one_rack: bool, room: int = MAX_CHARS) -> tuple[list[dict[str, Any]], str | None]:
    """AI 對話會截斷太長的結果，被截掉的裝置就變成「沒有接線」（2027-01-01 實測）：由我們決定省什麼，並且講明。
    先省空孔的名稱、線改成一行一條；還是太長就只給數量。"""
    if len(json.dumps(out, ensure_ascii=False)) <= room:
        return out, None
    brief = []
    for x in out:
        lines = [f"{c['port']} → {c.get('to') or '?'}" + (f" [{c['cable']}]" if c.get("cable") else "")
                 + (" (planned)" if c["status"] == "planned" else "") + (" (assumed)" if c.get("assumed_by_system") else "") for c in x["connected"]]
        brief.append({"device": x["device"], **({} if one_rack else {"rack": x["rack"]}), "u": x["u"], "free_count": x["free_count"], **({"connected": lines} if lines else {})})
    # 空孔還放得下就留交換器與配線架的：接線多半從這兩種找孔
    more = [{**b, **({"free_ports": ", ".join(x["free_ports"][:8])} if x.get("free_ports") and x["type"] in ("switch", "patch_panel") else {})} for b, x in zip(brief, out, strict=True)]
    if len(json.dumps(more, ensure_ascii=False)) <= room:
        return more, "Every cable is listed. Free ports are named for switches and patch panels only: call again with device for the others."
    if len(json.dumps(brief, ensure_ascii=False)) <= room:
        return brief, "Every cable is listed. Names of free ports are left out because the list is long: call again with device to get them."
    return ([{**{k: v for k, v in x.items() if k != "connected"}, "cables": len(x.get("connected", []))} for x in brief],
            "Too long: only the number of cables per device. Call again for one rack, or with device, to see the cables.")


def _uuids(texts: list[str]) -> list[uuid.UUID]:
    out = []
    for t in texts:
        try:
            out.append(uuid.UUID(t))
        except ValueError:
            continue
    return out


async def _take_free(session: AsyncSession, h: _Holes, n: int) -> str:
    """這台裝置前 n 個空的孔（交換器是網路孔、配線架是正面孔；同一批裡已經給出去的不再給）。"""
    names = [x for x in await _free_names(session, h) if x not in h.taken][:n]
    if not n or len(names) < n:
        raise _tool_error(f"{h.dev.name} has only {len(names)} free port(s), {n} wanted")
    h.taken.update(names)
    return ", ".join(names)


async def _free(session: AsyncSession, h: _Holes) -> list[str]:
    return _runs(await _free_names(session, h))[:20]


async def _free_names(session: AsyncSession, h: _Holes) -> list[str]:
    far = aliased(DevicePort)
    busy = {str(i) for i in (await session.execute(
        select(CableTermination.object_id).join(Cable, Cable.id == CableTermination.cable_id).join(DevicePort, DevicePort.id == CableTermination.object_id)
        .where(CableTermination.object_type == "device_port", DevicePort.device_id == h.dev.id, Cable.status.in_(("connected", "planned"))))).scalars()}
    busy |= {str(i) for i in (await session.execute(select(DevicePort.id).where(DevicePort.device_id == h.dev.id, or_(DevicePort.type.not_in(SOCKET_TYPES), DevicePort.type == "rear",
                                                                         DevicePort.peer_port_id.in_(select(far.id).where(far.device_id != h.dev.id)))))).scalars()}
    names = {h.names[k] for k, e in h.by.items() if e.get("port_id") and e["port_id"] not in busy and e["port_id"] not in h.consoles}
    return sorted(names, key=_natural)


async def plan_cabling(session: AsyncSession, *, user: User, links: list[dict[str, Any]] | None = None, type: str | None = None,
                       color: str | None = None, length_m: float | None = None, status: str | None = None, power: bool = False) -> dict[str, Any]:
    from app.core.rate_limit import _redis_client
    from app.mcp.tools import _rest_rule_error
    from app.services.wiring import MAX_LINKS, connect_many
    if not getattr(user, "is_admin", False):
        raise _tool_error("permission_denied: administrators only")
    rows = [x for x in links or [] if isinstance(x, dict)]
    if not rows or len(rows) > MAX_LINKS:
        raise _tool_error(f"links is required: 1 to {MAX_LINKS} items with a_device, a_ports, b_device, b_ports")
    if power:
        return await _plan_power(session, user, rows, MAX_LINKS)
    status = status or "planned"
    if status not in ("planned", "connected"):
        raise _tool_error("status must be planned or connected")
    if length_m is not None and not 0 <= length_m <= 9999:
        raise _tool_error("length_m must be 0 to 9999")
    # 模型會把「用 cat6a」寫進線標，往後編號就成了 cat7a、cat8a（2027-01-01 實測）：那是線材，不是線標
    for x in rows:
        if _KIND.fullmatch(str(x.get("label") or "").strip()):
            type = type or str(x["label"]).strip().lower().replace(" ", "")
            x["label"] = None
    attrs = {"type": (type or None) and type[:32], "color": (color or None) and color[:16], "length_m": length_m, "description": None, "status": status}
    found = {ref: await _device(session, ref) for ref in {str(x.get(k) or "") for x in rows for k in ("a_device", "b_device")}}
    holes = await _holes(session, list(found.values()))
    for x in rows:                                                      # free:2＝前兩個空的：不用先查有哪些孔
        for s in "ab":
            if m := _FREE.fullmatch(str(x.get(f"{s}_ports") or "").strip()):
                x[f"{s}_ports"] = await _take_free(session, holes[found[str(x.get(f"{s}_device") or "")].id], int(m[1] or 1))
    pairs: list[dict[str, Any]] = []
    odd: list[str] = []
    for x in rows:
        a, b = (holes[found[str(x.get(f"{s}_device") or "")].id] for s in "ab")
        pa, pb = a.pick(str(x.get("a_ports") or "")), b.pick(str(x.get("b_ports") or ""))
        if len(pa) != len(pb):
            raise _tool_error(f"{a.dev.name} has {len(pa)} port(s) but {b.dev.name} has {len(pb)}: both sides need the same number")
        for (na, ea), (nb, eb), label in zip(pa, pb, _labels(x.get("label"), len(pa)), strict=True):
            text = f"{a.dev.name} {na} ↔ {b.dev.name} {nb}"
            pairs.append({"a": ea, "b": eb, "label": label, "text": text})
            con = [f"{h.dev.name} {n}" for h, n, e in ((a, na, ea), (b, nb, eb)) if (e.get("port_id") or e["model_port"]) in h.consoles]
            if len(con) == 1:
                odd.append(f"{text}: {con[0]} is a console port")
    if len(pairs) > MAX_LINKS:
        raise _tool_error(f"{len(pairs)} cables; at most {MAX_LINKS} at a time")
    # 真的接一次再還原：占用、同一孔用兩次、型號上沒有這個孔，跟網頁按「接線」時的檢查完全一樣
    problem: HTTPException | None = None
    trial = await session.begin_nested()
    try:
        await connect_many(session, _links(pairs), attrs)
    except HTTPException as exc:
        problem = exc
    finally:
        await trial.rollback()
    if problem is not None:
        err = _rest_rule_error(problem)
        if problem.status_code == 409:                              # 孔被占用：順便說還有哪些空著，不必再查一次
            err.args = (f"{err.args[0]}. " + "; ".join([f"free on {h.dev.name}: {', '.join(await _free(session, h)) or '(none)'}" for h in holes.values()]),)
        raise err
    ticket = secrets.token_urlsafe(24)
    await _redis_client().set(f"cabling:plan:{ticket}", json.dumps({"user": str(user.id), "pairs": pairs, "attrs": attrs, "console": len(odd)}), ex=PLAN_TTL)
    return {"ticket": ticket, "expires_in_seconds": PLAN_TTL, "cables": len(pairs), "status": status,
            "pairs": [{"link": p["text"], **({"label": p["label"]} if p["label"] else {})} for p in pairs],
            **({"warnings": odd[:20]} if odd else {}),
            "message": "Nothing is saved yet. Show the pairs to the user and ask before calling apply_cabling with this ticket."}


async def _plan_power(session: AsyncSession, user: User, rows: list[dict[str, Any]], limit: int) -> dict[str, Any]:
    """電源線：沒有線材、顏色與「規劃中」，只有哪一顆電源插在哪個插座。"""
    from app.core.rate_limit import _redis_client
    from app.mcp.power_cabling import pairs_of, try_pairs
    from app.mcp.tools import _rest_rule_error
    pairs, notes = await pairs_of(session, rows, limit)
    if (problem := await try_pairs(session, pairs)) is not None:
        raise _rest_rule_error(problem)
    ticket = secrets.token_urlsafe(24)
    await _redis_client().set(f"cabling:plan:{ticket}", json.dumps({"user": str(user.id), "power": True, "pairs": pairs, "attrs": {}, "notes": notes}), ex=PLAN_TTL)
    return {"ticket": ticket, "expires_in_seconds": PLAN_TTL, "power_cords": len(pairs), "pairs": [{"link": p["text"]} for p in pairs],
            **({"warnings": notes[:20]} if notes else {}),
            "message": "Nothing is saved yet. Show the pairs and the warnings to the user and ask before calling apply_cabling with this ticket."}


def _links(pairs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from app.services.wiring import End

    def end(e: dict[str, str]) -> End:
        return End(port_id=uuid.UUID(e["port_id"])) if "port_id" in e else End(device_id=uuid.UUID(e["device_id"]), model_port=e["model_port"])
    return [{"a": end(p["a"]), "b": end(p["b"]), "label": p["label"]} for p in pairs]


async def _plan(user: User, ticket: str) -> dict[str, Any] | None:
    from app.core.rate_limit import _redis_client
    if not _TICKET.match(ticket or ""):
        return None
    raw = await _redis_client().get(f"cabling:plan:{ticket}")
    plan = json.loads(raw) if raw else None
    return plan if plan and plan["user"] == str(user.id) else None


async def describe_ticket(user: User, ticket: str) -> str | None:
    """確認卡上的文字：真的會接哪幾條，從伺服器存的規劃來，不是模型寫的。"""
    plan = await _plan(user, str(ticket or ""))
    if plan is None:
        return None
    lines = [p["text"] + (f" [{p['label']}]" if p["label"] else "") for p in plan["pairs"]]
    if plan.get("power"):
        alone = [n.split(":", 1)[0] for n in plan["notes"] if n.endswith("no redundancy")]
        cord = len(plan["notes"]) - len(alone)
        return (f"建立 {len(lines)} 條電源線：" + "、".join(lines[:12]) + (f" 等 {len(lines)} 條" if len(lines) > 12 else "")
                + (f"（注意：{'、'.join(alone[:6])} 的電源都在同一個來源，沒有備援）" if alone else "")
                + (f"（其中 {cord} 條的插座與電源規格不同，要用轉接的電源線）" if cord else ""))
    kind = "，".join(filter(None, ["規劃中" if plan["attrs"]["status"] == "planned" else "已接線", plan["attrs"]["type"]]))
    odd = f"（其中 {n} 條的一端是主控台孔，請確認）" if (n := plan.get("console")) else ""
    return f"建立 {len(lines)} 條纜線（{kind}）：" + "、".join(lines[:12]) + (f" 等 {len(lines)} 條" if len(lines) > 12 else "") + odd


async def apply_cabling(session: AsyncSession, *, user: User, ticket: str = "") -> dict[str, Any]:
    from app.core.rate_limit import _redis_client
    from app.mcp.tools import _audit_tool_write, _rest_rule_error
    from app.services.wiring import connect_many
    if not getattr(user, "is_admin", False):
        raise _tool_error("permission_denied: administrators only")
    redis = _redis_client()
    if not _TICKET.match(ticket or ""):
        raise _tool_error("ticket is required: call plan_cabling first")
    lock = f"cabling:lock:{ticket}"
    if not await redis.set(lock, "1", nx=True, ex=LOCK_TTL):
        raise _tool_error("this ticket is being applied right now; try again in a minute")
    try:
        # 已經建過：回同一批。以資料庫裡真的有那些線為準（上一次可能在最後一步失敗，沒有存進去）
        done = await redis.get(f"cabling:done:{ticket}")
        if done:
            had = json.loads(done)
            ids = [uuid.UUID(i) for i in had["cable_ids"]]
            there = select(func.count()).select_from(Cable).where(in_values(Cable.id, ids))
            if had.get("power"):
                there = select(func.count()).select_from(DevicePowerPort).where(in_values(DevicePowerPort.id, ids), DevicePowerPort.outlet_id.is_not(None))
            if had["user"] == str(user.id) and await session.scalar(there):
                return {"created": 0, "already_applied": True, "cable_ids": had["cable_ids"]}
        plan = await _plan(user, ticket)
        if plan is None:
            raise _tool_error("ticket not found or expired: call plan_cabling again")
        try:
            if plan.get("power"):
                return await _apply_power(session, user, ticket, plan["pairs"])
            made = await connect_many(session, _links(plan["pairs"]), plan["attrs"])
        except HTTPException as exc:
            raise _rest_rule_error(exc) from exc
        ids_made = [str(c.id) for c in made]
        for i, p in zip(ids_made, plan["pairs"], strict=True):
            await _audit_tool_write(session, user=user, object_type="cable", object_id=i, action="create",
                                    diff={**plan["attrs"], "a": p["a"], "b": p["b"], "label": p["label"], "batch": len(made)})
        await redis.set(f"cabling:done:{ticket}", json.dumps({"user": str(user.id), "cable_ids": ids_made}), ex=DONE_TTL)
        return {"created": len(made), "cable_ids": ids_made, "pairs": [p["text"] for p in plan["pairs"]]}
    finally:
        await redis.delete(lock)


async def _apply_power(session: AsyncSession, user: User, ticket: str, pairs: list[dict[str, Any]]) -> dict[str, Any]:
    from app.core.rate_limit import _redis_client
    from app.mcp.power_cabling import connect_pairs
    from app.mcp.tools import _audit_tool_write
    made = await connect_pairs(session, pairs)
    for p in made:
        await _audit_tool_write(session, user=user, object_type="device_power_port", object_id=str(p.id), action="update",
                                diff={"outlet_id": str(p.outlet_id), "batch": len(made)})
    ids = [str(p.id) for p in made]
    await _redis_client().set(f"cabling:done:{ticket}", json.dumps({"user": str(user.id), "power": True, "cable_ids": ids}), ex=DONE_TTL)
    return {"created": len(made), "cable_ids": ids, "pairs": [p["text"] for p in pairs]}


CABLING_TOOLS: dict[str, dict[str, Any]] = {
    "get_rack_wiring": {
        "fn": get_rack_wiring,
        "description": "Network cabling (接線) of 1 to 8 racks: per device connections and free ports, devices without cables, cables between racks, power supplies without an outlet.",
        "parameters": {"type": "object", "properties": {
            "racks": {"type": "array", "items": {"type": "string"}, "description": "rack names"},
            "device": {"type": "string", "description": "only devices whose name contains this"},
        }, "required": ["racks"]},
    },
    "plan_cabling": {
        "fn": plan_cabling,
        "description": "Connect ports with cables (接線) or power cords (接電源, power: true), step 1: call it whenever the user asks for it. Checks without saving. Device names are enough, no lookup first. Ports: \"Gi1/0/1-16\", \"LAN 1, LAN 2\", or \"free:2\" = the first 2 free ones; both sides pair up in order. Returns the pairs and a ticket.",
        "parameters": {"type": "object", "properties": {
            "links": {"type": "array", "items": {"type": "object", "properties": {
                "a_device": {"type": "string"}, "a_ports": {"type": "string"}, "b_device": {"type": "string"}, "b_ports": {"type": "string"},
                "label": {"type": "string", "description": "only if the user gave one; counts up"},
            }, "required": ["a_device", "a_ports", "b_device", "b_ports"]}},
            "type": {"type": "string", "description": "the user named (用 cat6a): cat6, cat6a, fiber-mm, dac"},
            "color": {"type": "string"},
            "length_m": {"type": "number"},
            "status": {"type": "string", "enum": ["planned", "connected"], "description": "default planned"},
            "power": {"type": "boolean", "description": "a = PDU or UPS outlets, b = power supplies"},
        }, "required": ["links"]},
    },
    "apply_cabling": {
        "fn": apply_cabling,
        "description": "Step 2: save the cables of a plan_cabling ticket, all or none. Only adds cables.",
        "parameters": {"type": "object", "properties": {"ticket": {"type": "string"}}, "required": ["ticket"]},
    },
}
