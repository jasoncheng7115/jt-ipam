"""站台的裝置型號：從型號庫選用、套用到裝置、替既有裝置找出對應的型號。

套用的原則是**只補、不蓋**：
- U 數、廠牌、型號、類型只在空著（或沒填過）時補；已經填了別的值，列出差異，由使用者決定要不要改。
- 連接埠與電源只新增不存在的名稱，不改、不刪現有的。
- 規格沒列電源、但有電源插槽的型號（可抽換的電源），一個插槽加一個電源埠。
- 已經有網路埠的裝置（多半是 LibreNMS 讀來的，名稱跟型號庫不同）預設不再加網路埠，免得變成兩套。
"""
from __future__ import annotations

import asyncio
import logging
import math
import os
import re
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.ui_error import UiError
from app.models.device import Device
from app.models.device_model import DeviceLibraryEntry, DeviceModel
from app.models.physical import DevicePort, DevicePowerPort, DevicePowerProfile
from app.services import device_library as lib
from app.services.device_bays import power_of

logger = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 5 * 1024 * 1024
_IMAGE_DIR = "device-models"


class ModelError(UiError):
    """型號相關操作不能做。status 是對應的 HTTP 狀態碼。"""

    def __init__(self, message: str, *, code: str, status: int = 409, **params: Any) -> None:
        super().__init__(message, code=code, **params)
        self.status = status


# ───────────────────────── 型號庫查詢與選用 ─────────────────────────

def library_view(e: DeviceLibraryEntry, *, full: bool = False) -> dict[str, Any]:
    d = e.data or {}
    ports = d.get("ports") or []
    out: dict[str, Any] = {
        "slug": e.slug, "manufacturer": e.manufacturer, "model": e.model, "part_number": e.part_number,
        "u_height": float(e.u_height), "full_depth": d.get("full_depth"), "airflow": d.get("airflow"),
        "weight_kg": d.get("weight_kg"), "ports": len(ports), "power": len(power_of(d)),
        "outlets": len(d.get("outlets") or []), "planning_w": lib.planning_watts(d)[0],
    }
    if not d.get("power") and out["power"]:
        out["power_from_slots"] = True
    if full:
        out["components"] = lib.components_of(d, f"{e.manufacturer} {e.model}", float(e.u_height))
    return out


#: 型號庫把 Aruba 的設備歸在 HPE、型號以 Aruba 開頭；找的人多半從品牌找，廠牌清單上另外列一項
SUB_BRANDS = {"Aruba": "HPE"}
#: 型號庫的搜尋欄只有英數字；大家口頭上怎麼叫，對到哪個關鍵字
ALIASES = {"乖乖": "snackbag", "零食": "snackbag", "スナック": "snackbag", "お菓子": "snackbag"}


async def search_library(
    session: AsyncSession, q: str = "", *, manufacturer: str | None = None, u_height: float | None = None,
    limit: int = 30, offset: int = 0, sort: str | None = None, desc: bool = False,
) -> tuple[list[DeviceLibraryEntry], int]:
    """查或瀏覽型號庫，回這一頁與總筆數。

    沒給關鍵字就是瀏覽：照廠牌、型號排。有關鍵字時每個字都要出現（廠牌、型號、料號任一處，
    忽略大小寫與符號）；完全相同的排最前面，再來是開頭相同的。
    """
    words = [w for w in (lib.norm(x) or next((v for k, v in ALIASES.items() if k in x), "") for x in q.split()) if w][:8]
    if q.strip() and not words:       # 只打了符號：不是瀏覽，是找不到
        return [], 0
    stmt = select(DeviceLibraryEntry)
    if manufacturer:
        if maker := SUB_BRANDS.get(manufacturer):
            stmt = stmt.where(or_(DeviceLibraryEntry.manufacturer == manufacturer,
                                  and_(DeviceLibraryEntry.manufacturer == maker, DeviceLibraryEntry.model.startswith(f"{manufacturer} "))))
        else:
            stmt = stmt.where(DeviceLibraryEntry.manufacturer == manufacturer)
    if u_height is not None:
        stmt = stmt.where(DeviceLibraryEntry.u_height == u_height)
    order: list[Any] = [func.lower(DeviceLibraryEntry.manufacturer), func.lower(DeviceLibraryEntry.model)]
    if words:
        joined = "".join(words)
        col = DeviceLibraryEntry.search
        n_model = func.regexp_replace(func.lower(DeviceLibraryEntry.model), "[^a-z0-9]+", "", "g")
        n_part = func.regexp_replace(func.lower(func.coalesce(DeviceLibraryEntry.part_number, "")), "[^a-z0-9]+", "", "g")
        exact = or_(n_model == joined, n_part == joined)
        starts = or_(n_model.startswith(joined, autoescape=True), n_part.startswith(joined, autoescape=True),
                     col.startswith(joined, autoescape=True))
        stmt = stmt.where(*(col.contains(w, autoescape=True) for w in words))
        order = [exact.desc(), starts.desc(), func.length(DeviceLibraryEntry.model), DeviceLibraryEntry.model]
    if sort:
        data = DeviceLibraryEntry.data
        col = {"manufacturer": func.lower(DeviceLibraryEntry.manufacturer), "model": func.lower(DeviceLibraryEntry.model),
               "u_height": DeviceLibraryEntry.u_height, "ports": func.jsonb_array_length(func.coalesce(data["ports"], text("'[]'::jsonb"))),
               # 規格沒列電源的，數電源插槽（跟畫面上顯示的數量一致）
               "power": func.coalesce(func.nullif(func.jsonb_array_length(func.coalesce(data["power"], text("'[]'::jsonb"))), 0),
                                      func.jsonb_array_length(func.jsonb_path_query_array(data, text("'$.bays[*] ? (@.kind == \"psu\")'::jsonpath"))))}[sort]
        order = [col.desc() if desc else col, *order]
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = (await session.execute(stmt.order_by(*order, DeviceLibraryEntry.slug).offset(offset).limit(limit))).scalars()
    return list(rows), total


async def library_manufacturers(session: AsyncSession) -> list[dict[str, Any]]:
    """型號庫的廠牌與型號數；`in_use`＝站台的型號裡有這個廠牌。"""
    used = {str(x).lower() for x in (await session.execute(select(DeviceModel.manufacturer).distinct())).scalars()}
    rows = (await session.execute(select(DeviceLibraryEntry.manufacturer, func.count())
                                  .group_by(DeviceLibraryEntry.manufacturer))).all()
    out = {m: {"name": m, "models": int(n), "in_use": m.lower() in used} for m, n in rows}
    for brand, maker in SUB_BRANDS.items():
        n = await session.scalar(select(func.count()).select_from(DeviceLibraryEntry).where(
            DeviceLibraryEntry.manufacturer == maker, DeviceLibraryEntry.model.startswith(f"{brand} ")))
        if n:
            own = out.get(brand, {"models": 0})["models"]
            mine = await session.scalar(select(DeviceModel.id).where(
                or_(DeviceModel.manufacturer == brand, and_(DeviceModel.manufacturer == maker, DeviceModel.model.startswith(f"{brand} ")))).limit(1))
            out[brand] = {"name": brand, "models": own + int(n), "in_use": mine is not None}
    return sorted(out.values(), key=lambda r: r["name"].lower())


async def use_library_entry(session: AsyncSession, slug: str) -> DeviceModel:
    """選用型號庫的一筆：站台還沒有就複製一份過來，已經有就用現有的（同名的手動型號也算）。"""
    found = await session.scalar(select(DeviceModel).where(DeviceModel.library_slug == slug))
    if found is not None:
        return found
    e = await session.get(DeviceLibraryEntry, slug)
    if e is None:
        raise ModelError("型號庫裡沒有這個型號", code="device_model_not_in_library", status=404)
    same = await session.scalar(select(DeviceModel).where(
        func.lower(DeviceModel.manufacturer) == e.manufacturer.lower(), func.lower(DeviceModel.model) == e.model.lower()))
    if same is not None:
        return same
    mid = uuid.uuid4()
    # 兩個人同時選同一個型號：後到的用先到的那一筆，不撞鍵
    await session.execute(pg_insert(DeviceModel).values(
        id=mid, manufacturer=e.manufacturer, model=e.model, library_slug=e.slug, **lib._spec(e)).on_conflict_do_nothing())
    out = await session.scalar(select(DeviceModel).where(or_(
        DeviceModel.id == mid, DeviceModel.library_slug == slug)))
    if out is None:
        raise ModelError("這個型號剛被別人建立，請再試一次", code="device_model_conflict")
    return out


# ───────────────────────── 照片 ─────────────────────────

def image_root() -> Path:
    return Path(get_settings().upload_dir) / _IMAGE_DIR


def _image_ext(data: bytes) -> str | None:
    """只收點陣圖，看內容不看副檔名（SVG 可以夾帶腳本，不收）。"""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def _write_image(model_id: uuid.UUID, side: str, ext: str, data: bytes) -> str:
    base = image_root()
    base.mkdir(parents=True, exist_ok=True)
    root = os.path.realpath(base)
    stem = f"{model_id}.{'rear' if side == 'rear' else 'front'}"
    dest = os.path.realpath(os.path.join(root, f"{stem}.{ext}"))
    if not dest.startswith(root + os.sep):
        raise ModelError("invalid path", code="device_model_image_bad", status=400)
    for old in Path(root).glob(f"{stem}.*"):
        old.unlink(missing_ok=True)
    with open(dest, "wb") as fh:
        fh.write(data)
    os.chmod(dest, 0o640)
    return f"{_IMAGE_DIR}/{stem}.{ext}"


async def save_image(m: DeviceModel, side: str, data: bytes) -> None:
    if len(data) > MAX_IMAGE_BYTES:
        raise ModelError("圖片太大（上限 5 MB）", code="device_model_image_too_large", status=413, mb=5)
    ext = _image_ext(data)
    if ext is None:
        raise ModelError("只接受 PNG、JPEG、WebP", code="device_model_image_type", status=415)
    rel = await asyncio.to_thread(_write_image, m.id, side, ext, data)
    if side == "rear":
        m.rear_image = rel
    else:
        m.front_image = rel


def image_path(m: DeviceModel, side: str) -> Path | None:
    rel = m.rear_image if side == "rear" else m.front_image
    if not rel:
        return None
    base = image_root().resolve()
    p = (Path(get_settings().upload_dir) / rel).resolve()
    return p if p.parent == base and p.is_file() else None


async def delete_image(m: DeviceModel, side: str) -> None:
    p = image_path(m, side)
    if p is not None:
        await asyncio.to_thread(p.unlink, True)
    if side == "rear":
        m.rear_image = None
    else:
        m.front_image = None


# ───────────────────────── 套用到裝置 ─────────────────────────

def u_units(m: DeviceModel) -> int | None:
    """佔幾個 U（半 U 進位）。0U（掛在機櫃側邊的 PDU、桌上型）回 None：不佔 U 位。"""
    h = float(m.u_height or 0)
    return math.ceil(h) if h > 0 else None


def named_ports(comp: dict[str, Any]) -> list[dict[str, Any]]:
    """型號的連接埠，名稱在一台裝置裡不重複。配線面板的正面與背面常用同一個名稱（都叫 1），背面加上標示。"""
    src = comp.get("ports") or []
    front = {p["name"] for p in src if p.get("type") != "rear"}

    def rear_name(n: str) -> str:
        return f"{n} (rear)"[:255] if n in front else n

    out: dict[str, dict[str, Any]] = {}
    for p in src:
        q = dict(p)
        if p.get("type") == "rear":
            q["name"] = rear_name(p["name"])
        elif p.get("rear"):
            q["rear"] = rear_name(p["rear"])
        out.setdefault(q["name"], q)
    return list(out.values())


async def apply_model(
    session: AsyncSession, dev: Device, m: DeviceModel, *,
    set_u: bool | None = None, set_names: bool | None = None, ports: bool | None = None, power: bool = True,
    power_count: int | None = None, dry_run: bool = False,
) -> dict[str, Any]:
    """把型號套到一台裝置。`dry_run` 只算不寫，跟實際執行走同一段程式。

    None＝照預設：U 數與廠牌型號只補空的；網路埠只在這台還沒有網路埠時才加。
    `power_count`：電源埠只加前幾個（可抽換的電源不一定每槽都有裝）。
    """
    comp = m.components or {}
    have_ports = {n: t for n, t in (await session.execute(
        select(DevicePort.name, DevicePort.type).where(DevicePort.device_id == dev.id))).all()}
    has_network = any(t == "network" for t in have_ports.values())
    units = u_units(m)
    fields: dict[str, list[Any]] = {}

    def want(field: str, new: Any, *, force: bool | None, empty: bool) -> None:
        old = getattr(dev, field)
        if new is not None and new != old and (force or (force is None and empty)):
            fields[field] = [old, new]

    want("u_size", units, force=set_u, empty=dev.u_size is None)
    want("vendor", m.manufacturer, force=set_names, empty=not (dev.vendor or "").strip())
    want("model", m.model, force=set_names, empty=not (dev.model or "").strip())
    if m.device_type and dev.type == "other" and dev.type_source != "manual":
        fields["type"] = [dev.type, m.device_type]

    lib_ports = named_ports(comp)
    take_network = ports if ports is not None else not has_network
    new_ports = [] if ports is False else [
        p for p in lib_ports if p["name"] not in have_ports and (take_network or p.get("type") != "network")]
    have_power = set((await session.execute(
        select(DevicePowerPort.name).where(DevicePowerPort.device_id == dev.id))).scalars())
    # 已經有電源的裝置不補：現有的多半叫 PSU1／PSU2，再加型號庫的名稱會變成四顆
    all_power = power_of(comp)
    new_power = all_power[:power_count] if power and not have_power else []
    # 整台的規劃用電：原廠寫的或站台自己在型號填的才帶；用電源額定估的不帶（額定不是負載）
    load = bool(m.planning_w) and power and (comp.get("watts_from") != "psu" or m.planning_w != comp.get("watts")) and not await session.scalar(
        select(DevicePowerProfile.id).where(DevicePowerProfile.device_id == dev.id))
    plan = {
        "device_id": str(dev.id), "device": dev.name, "device_model_id": str(m.id),
        "fields": fields, "ports": [p["name"] for p in new_ports], "power": [p["name"] for p in new_power],
        "network_ports_skipped": bool(has_network and not take_network and any(p.get("type") == "network" for p in lib_ports)),
        "power_skipped": bool(have_power and all_power),
        "planning_w": m.planning_w if load else None,
        "power_from_slots": bool(all_power and not comp.get("power")),
        "u_differs": [dev.u_size, units] if units is not None and dev.u_size not in (None, units) and "u_size" not in fields else None,
    }
    if dry_run:
        return plan

    dev.device_model_id = m.id
    for k, (_old, new) in fields.items():
        setattr(dev, k, new)
    if "u_size" in fields:
        from app.services.device_write import check_placement
        await check_placement(session, dev, exclude_device_id=dev.id)
    await _create_ports(session, dev, new_ports)
    now = datetime.now(UTC)
    names: set[str] = set()
    for p in new_power:
        name = p["name"][:64]
        if name not in names:
            names.add(name)
            session.add(DevicePowerPort(device_id=dev.id, name=name, max_watts=p.get("max_w"),
                                        rating_confirmed_at=now if p.get("max_w") else None))
    if load:
        session.add(DevicePowerProfile(device_id=dev.id, planning_input_w=m.planning_w,
                                       value_basis="vendor_reference" if m.planning_w == comp.get("watts") else "manual_estimate"))
    await session.flush()
    return plan


async def _create_ports(session: AsyncSession, dev: Device, new_ports: list[dict[str, Any]]) -> None:
    made: dict[str, DevicePort] = {}
    pos: dict[str, int] = defaultdict(int)
    for p in new_ports:
        kind = p.get("type") or "network"
        pos[kind] += 1
        made[p["name"]] = DevicePort(device_id=dev.id, name=p["name"], type=kind, position=pos[kind],
                                     description=p.get("label") or None)
    session.add_all(made.values())
    await session.flush()
    for p in new_ports:
        r = made.get(p.get("rear") or "")
        if r is not None and r.peer_port_id is None:      # 一個背面埠對多個正面埠（MPO）：只記第一個
            f = made[p["name"]]
            f.peer_port_id, r.peer_port_id = r.id, f.id
    await session.flush()


# ───────────────────────── 替既有裝置找型號 ─────────────────────────

#: 整合寫進「廠牌」的字串 → 型號庫的廠牌名稱。作業系統名稱（linux、proxmox…）不在這裡：那不是硬體廠牌
_VENDOR_ALIAS = {
    "dsm": "synology", "routeros": "mikrotik", "unifi": "ubiquiti", "edgeos": "ubiquiti", "airos": "ubiquiti",
    "ios": "cisco", "iosxe": "cisco", "nxos": "cisco", "asa": "cisco", "junos": "juniper", "fortigate": "fortinet",
    "fortios": "fortinet", "panos": "paloalto", "paloaltonetworks": "paloalto", "arubaos": "aruba", "procurve": "hpe",
    "hp": "hpe", "hewlettpackard": "hpe", "hewlettpackardenterprise": "hpe", "jetdirect": "hp", "dellinc": "dell",
    "dellemc": "dell", "qts": "qnap", "drac": "dell", "idrac": "dell", "ilo": "hpe", "eos": "arista",
}
_REVISION = re.compile(r"[\s,]+(?:hw\s*)?rev(?:ision)?\.?\s*[a-z0-9.]+$", re.I)
_PAREN = re.compile(r"\s*[\[(].*$")


def _makers(vendor: str | None) -> set[str]:
    v = lib.norm(vendor)
    for tail in ("inc", "corp", "corporation", "ltd", "coltd", "gmbh"):
        if v.endswith(tail) and len(v) > len(tail) + 1:
            v = v[: -len(tail)]
    return {x for x in (v, _VENDOR_ALIAS.get(v, "")) if x}


class _Index:
    """型號庫的比對索引（一萬多筆，一次載入）。"""

    def __init__(self, rows: list[Any]) -> None:
        self.rows = {r.slug: r for r in rows}
        self.exact: dict[str, set[str]] = defaultdict(set)
        self.tail: dict[tuple[str, str], set[str]] = defaultdict(set)
        self.maker: dict[str, str] = {}
        for r in rows:
            mk = lib.norm(r.manufacturer)
            self.maker[r.slug] = mk
            model = lib.norm(r.model)
            for k in {model, lib.norm(r.part_number), model.removeprefix(mk)} - {""}:
                self.exact[k].add(r.slug)
            # 「PowerEdge R450」也常只寫「R450」：同一個廠牌、最後一個字相同而且唯一時才算
            last = lib.norm(r.model.split()[-1]) if r.model.split() else ""
            if last and last != model:
                self.tail[(mk, last)].add(r.slug)
        self.maker_names = set(self.maker.values())

    def find(self, vendor: str | None, model: str | None) -> tuple[str, str] | None:
        """回 (slug, 'exact'|'similar')；找不到或有兩個以上分不出來就回 None，不猜。"""
        text = _PAREN.sub("", _REVISION.sub("", (model or "").strip())).strip()
        makers = _makers(vendor) & self.maker_names
        keys = []
        for t in (model or "", text):
            k = lib.norm(t)
            keys.append(k)
            # 「TP-Link HS300」「Supermicro SYS-E300-8D」：型號前面帶了廠牌，順便當作廠牌的證據
            first = lib.norm(t.split()[0]) if t.split() else ""
            if first in self.maker_names and len(k) > len(first):
                keys.append(k[len(first):])
                makers = makers or {first}
        for k in dict.fromkeys(keys):
            if len(k) < 3 or not any(c.isdigit() for c in k):
                continue
            hits = self.exact.get(k, set())
            if makers:
                hits = {s for s in hits if self.maker[s] in makers}
            elif len(k) < 6:                 # 沒有廠牌可以佐證時，太短的型號不算
                hits = set()
            if len(hits) == 1:
                return next(iter(hits)), "exact"
            if makers and not hits:
                near = set().union(*(self.tail.get((m, k), set()) for m in makers))
                if len(near) == 1:
                    return next(iter(near)), "similar"
        return None


async def _load_index(session: AsyncSession) -> _Index:
    rows = (await session.execute(select(
        DeviceLibraryEntry.slug, DeviceLibraryEntry.manufacturer, DeviceLibraryEntry.model,
        DeviceLibraryEntry.part_number, DeviceLibraryEntry.u_height))).all()
    return await asyncio.to_thread(_Index, list(rows))


def _descr_guesses(descr: str) -> list[tuple[str | None, str]]:
    """sysDescr 是一段文字（「RouterOS CRS309-1G-8S+」）：廠牌取自前幾個字，型號逐段試（最多三個字）。"""
    words = re.split(r"[\s,;()]+", descr.strip())[:16]
    return [(words[0], " ".join(words[i:i + n])) for n in (3, 2, 1) for i in range(len(words) - n + 1)]


async def _reported(session: AsyncSession, dev: Device | None, ip_ids: set[uuid.UUID]) -> list[tuple[str, str, list[tuple[str | None, str]]]]:
    """各整合對這台設備回報的廠牌型號：[(來源, 原文, [(廠牌, 型號)…])]，可信的在前。"""
    from app.core.sqlin import in_values
    from app.models.address import IPAddress
    from app.models.librenms import LibreNMSDevice
    from app.models.snmp import SnmpTarget
    out: list[tuple[str, str, list[tuple[str | None, str]]]] = []
    ips = (await session.execute(select(IPAddress.ip, IPAddress.ocs_hw).where(in_values(IPAddress.id, ip_ids)))).all() if ip_ids else []
    for _ip, hw in ips:                 # 主機自己讀 BIOS 回報的，最準
        for part in ("system", "board"):
            x = (hw or {}).get(part) or {}
            if x.get("model"):
                out.append(("ocs", " ".join(filter(None, (x.get("vendor"), x["model"]))), [(x.get("vendor"), x["model"])]))
    conds = [LibreNMSDevice.primary_ip.in_([ip for ip, _hw in ips])] if ips else []     # bounded: 一台裝置的 IP，最多 51 個
    if dev is not None:
        conds.append(LibreNMSDevice.jt_ipam_device_id == dev.id)
    if conds:
        for os_name, hw in (await session.execute(select(LibreNMSDevice.os, LibreNMSDevice.hardware).where(
                or_(*conds), func.coalesce(LibreNMSDevice.hardware, "") != "").order_by(LibreNMSDevice.last_seen_at.desc()))).all():
            out.append(("librenms", hw, [(os_name, hw)]))
    if dev is not None:
        last = await session.scalar(select(SnmpTarget.last_summary).where(SnmpTarget.device_id == dev.id))
        descr = str(((last or {}).get("system") or {}).get("sys_descr") or "")
        if descr:
            out.append(("snmp", descr[:200], _descr_guesses(descr)))
    return out


async def detect(session: AsyncSession, dev: Device | None, ip_ids: set[uuid.UUID], *,
                 vendor: str | None = None, model: str | None = None) -> dict[str, Any]:
    """從整合回報的硬體資料找出這台設備的型號；整合沒有資料時用已填的廠牌型號。對不到就照實回報看到什麼。"""
    seen = await _reported(session, dev, ip_ids)
    v, m = vendor or (dev.vendor if dev else None), model or (dev.model if dev else None)
    if (m or "").strip():
        seen.append(("typed", " ".join(filter(None, (v, m))), [(v, str(m))]))
    if not seen:
        return {"items": [], "seen": []}
    idx = await _load_index(session)
    items: dict[str, dict[str, Any]] = {}
    for source, said, guesses in seen:
        hit = next((h for g in guesses if (h := idx.find(*g)) and (source != "snmp" or h[1] == "exact")), None)
        if hit and hit[0] not in items:
            e = await session.get(DeviceLibraryEntry, hit[0])
            if e is not None:
                items[hit[0]] = {"entry": library_view(e), "source": source, "text": said, "match": hit[1]}
    return {"items": list(items.values()), "seen": [{"source": s, "text": x} for s, x in dict.fromkeys((s, x) for s, x, _g in seen)]}


async def suggest(session: AsyncSession, visible: set[uuid.UUID] | None) -> list[dict[str, Any]]:
    """還沒連型號的裝置裡，哪些找得到對應的型號。`visible`：呼叫者可以改的裝置（None＝全部）。"""
    from app.core.sqlin import in_values
    q = select(Device.id, Device.name, Device.vendor, Device.model, Device.u_size, Device.rack_id).where(
        Device.device_model_id.is_(None), func.coalesce(Device.model, "") != "")
    if visible is not None:
        q = q.where(in_values(Device.id, visible))
    devs = (await session.execute(q.order_by(Device.name))).all()
    if not devs:
        return []
    idx = await _load_index(session)
    out = []
    for d in devs:
        hit = idx.find(d.vendor, d.model)
        if hit:
            e = idx.rows[hit[0]]
            out.append({"device_id": str(d.id), "device": d.name, "vendor": d.vendor, "current_model": d.model,
                        "u_size": d.u_size, "in_rack": d.rack_id is not None, "slug": e.slug, "manufacturer": e.manufacturer, "model": e.model,
                        "part_number": e.part_number, "u_height": float(e.u_height), "match": hit[1]})
    return out
