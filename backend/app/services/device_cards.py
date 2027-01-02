"""裝置上的擴充卡與磁碟抽取架：安裝、拆下、更換、換槽，以及卡片的孔對應到哪個連接埠。

每個動作都先算出會發生什麼（`dry_run` 到此為止），再用同一份結果寫入，全部在同一個交易裡。規則：
- **線不會無聲消失**：接著線的埠預設留下、只解除與卡的關係；使用者明確選了「連線一起刪」才刪線。
- **不是卡建立的埠不刪**：裝卡時新建的埠 `source_origin` 是 `card`；整合匯入的、使用者自己建的埠只解除關係。
- **換槽與更換沿用原本的埠**（id 不變，線跟著走），只有仍是預設名稱的才跟著改名。
- **5.25 吋、3.5 吋外接槽的配件可以占好幾槽**：記在第一槽，後面被蓋住的槽不能再裝東西。
- 有 `card_id` 的埠，各整合的清除一律跳過（librenms、device_port_filter、integration_cleanup、hyperv、cable_inference）。
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.sqlin import in_values
from app.models.device import Device
from app.models.device_model import CardModel, DeviceCard, DeviceModel, ModuleLibraryEntry
from app.models.physical import Cable, CableTermination, DevicePort
from app.services import board_panels as boards
from app.services import device_library as lib
from app.services.device_bays import parse as parse_bays
from app.services.device_models import ModelError

#: 裝卡時新建的埠。有這個標記的埠，拆卡時才會刪掉；LibreNMS 對帳也不會把它認領走
CARD_ORIGIN = "card"
#: 可以裝卡的插槽種類（電源模組是另一個階段的事）
CARD_KINDS = ("pcie", "ocp", "boss", "uplink", "od", "fd", "mb")
#: 裝磁碟抽取架、光碟機的外接槽
DRIVE_KINDS = ("od", "fd")
#: 抽取架裝什麼
DRIVES = re.compile(r"(?:\d{1,2}x(?:2\.5|3\.5|M\.2|E3\.S))|ODD|READER|USB|FAN|LCD|DRAWER")
ACCESSORIES = Path(__file__).resolve().parent.parent / "resources" / "drive_accessories.txt"
GPU_CARDS = ACCESSORIES.with_name("gpu_cards.txt")
#: 顯示卡擋板上的輸出孔
OUTPUTS = ("dp", "mdp", "hdmi", "dvi", "vga", "usbc")
#: 選卡視窗型號庫的分類
CARD_TYPES = ("gpu", "rj45", "sfp", "qsfp", "fc", "sas", "boot", "other")
MAX_CARD_SPAN = 4
MAX_CUSTOM_PORTS = 16
MAX_CUSTOM_DRIVES = 12
#: 自訂卡可以選的接頭 → 顯示的名稱
MEDIA = {
    "1000base-t": "RJ45 1G", "2.5gbase-t": "RJ45 2.5G", "10gbase-t": "RJ45 10G", "1000base-x-sfp": "SFP 1G",
    "10gbase-x-sfpp": "SFP+ 10G", "25gbase-x-sfp28": "SFP28 25G", "40gbase-x-qsfpp": "QSFP+ 40G", "100gbase-x-qsfp28": "QSFP28 100G",
    "16gfc-sfpp": "FC 16G", "32gfc-sfp28": "FC 32G", "sff-8644": "SAS SFF-8644",
}
SAS = {"sff-8644"}
#: 不是插孔的埠：對應時不列出來
_NOT_SOCKET = ("bridge", "bond", "vlan", "front", "rear", "power")


def _net(n: int, media: str) -> dict[str, Any]:
    t = "sas" if media in SAS else "network"
    return {"model": f"{n} x {MEDIA[media]}", "ports": [{"name": str(i), "type": t, "media": media} for i in range(1, n + 1)]}


def drives_name(n: int, size: str) -> str:
    return f'{n} x {size}"' if size[0].isdigit() else f"{n} x {size}"


def _accessories() -> dict[str, dict[str, Any]]:
    """外接槽的配件清單（`resources/drive_accessories.txt`）。寫錯就丟 ValueError，測試會抓到。"""
    out: dict[str, dict[str, Any]] = {}
    for line in ACCESSORIES.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        key, maker, model, kind, span, drives, note = (c.strip() for c in f"{line} ".split(" ;", 6))
        if key in out or kind not in CARD_KINDS or not (drives == "-" or DRIVES.fullmatch(drives)):
            raise ValueError(f"drive_accessories.txt: {line}")
        out[key] = {"kind": kind, "manufacturer": maker, "model": model, "ports": [], "span": int(span),
                    "drives": None if drives == "-" else drives, "description": note or None}
    return out


def _gpus() -> dict[str, dict[str, Any]]:
    """顯示卡與 GPU 加速卡（`resources/gpu_cards.txt`）。`panel`：擋板上的輸出孔，`x` 是從鎖螺絲那一端數第幾個、`y` 是第幾槽。
    這些孔不接網路，不登錄成連接埠。寫錯就丟 ValueError，測試會抓到。"""
    out: dict[str, dict[str, Any]] = {}
    for line in GPU_CARDS.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        key, maker, model, slots, height, outputs, note = (c.strip() for c in f"{line} ".split(" ;", 6))
        rows = [] if outputs == "-" else [r.split() for r in outputs.split("/")]
        if (key in out or not re.fullmatch(r"gpu-[a-z0-9.-]{2,56}", key) or slots not in ("1", "2", "3", "4") or height not in ("fh", "lp")
                or len(rows) > int(slots) or any(k not in OUTPUTS for r in rows for k in r)):
            raise ValueError(f"gpu_cards.txt: {line}")
        out[key] = {"kind": "pcie", "manufacturer": maker, "model": model, "height": height, "ports": [], "span": int(slots), "description": note or None,
                    "panel": [{"k": k, "x": i, "y": y} for y, r in enumerate(rows) for i, k in enumerate(r)]}
    return out


#: 顯示卡很多，放在選卡視窗的型號庫，不列在常用
GPUS = _gpus()


def _builtins() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for tag, media, counts in (("rj1g", "1000base-t", (1, 2, 4)), ("rj2g5", "2.5gbase-t", (1, 2, 4)), ("rj10g", "10gbase-t", (1, 2, 4)),
                               ("sfp", "1000base-x-sfp", (1, 2, 4)), ("sfpp", "10gbase-x-sfpp", (1, 2, 4)),
                               ("sfp28", "25gbase-x-sfp28", (1, 2, 4)), ("qsfpp", "40gbase-x-qsfpp", (1, 2)),
                               ("qsfp28", "100gbase-x-qsfp28", (1, 2))):
        for n in counts:
            out[f"{tag}-{n}"] = {"kind": "pcie", **_net(n, media)}
            out[f"ocp-{tag}-{n}"] = {"kind": "ocp", **_net(n, media)}
    # 上游沒有的：BOSS（開機碟）、SAS HBA、GPU。BOSS-S1 與 NS204i-p 是 PCIe 卡，BOSS-S2 與 N1 有自己的槽
    out["boss-s1"] = {"kind": "pcie", "manufacturer": "Dell", "model": "BOSS-S1", "ports": []}
    out["ns204i-p"] = {"kind": "pcie", "manufacturer": "HPE", "model": "NS204i-p", "ports": []}
    out["boss-s2"] = {"kind": "boss", "manufacturer": "Dell", "model": "BOSS-S2", "ports": []}
    out["boss-n1"] = {"kind": "boss", "manufacturer": "Dell", "model": "BOSS-N1", "ports": []}
    for n in (2, 4):
        out[f"sas-{n}"] = {"kind": "pcie", **_net(n, "sff-8644"), "model": f"SAS HBA, {n} x SFF-8644"}
    for tall in ("fh", "lp"):
        for n in (1, 2, 3) if tall == "fh" else (1, 2):
            out[f"gpu-{tall}{f'-{n}' if n > 1 else ''}"] = {"kind": "pcie", "model": "GPU", "height": tall, "ports": [], "span": n}
    return {**out, **_accessories(), **GPUS}


#: 不含主機板：那些有幾千片，用 `builtin` 一片一片拿
BUILTIN = _builtins()
#: 一次最多看幾片主機板的排列
MAX_BOARDS = 100


def builtin(key: str) -> dict[str, Any] | None:
    """內建的一種卡；主機板的代號是 `mb-` 開頭。"""
    if (name := key.removeprefix("mb-")) != key and name in boards.BOARDS:
        panel = boards.panel_of(name)
        return {"kind": "mb", "model": boards.BOARDS[name][1], "ports": boards.ports_of(panel), "panel": panel}
    return BUILTIN.get(key)


def board_panels(keys: list[str]) -> dict[str, list[dict[str, Any]]]:
    """幾片內建主機板的排列：選板視窗捲到哪裡才拿哪裡的。不認得的代號略過。"""
    return {k: boards.panel_of(k[3:]) for k in keys if k.startswith("mb-") and k[3:] in boards.BOARDS}


def card_view(c: Any, **more: Any) -> dict[str, Any]:
    """一種卡：站台已經用過的（CardModel）或還沒寫進資料庫的規格（dict）。"""
    g = c.get if isinstance(c, dict) else lambda k, d=None: getattr(c, k, d)
    cid, kind = g("id"), g("kind")
    if kind in ("pcie", "ocp"):
        more.setdefault("type", _card_type(str(g("model")), [str(p.get("media") or "") for p in g("ports") or []], g("library_key") or f"builtin:{more.get('builtin')}"))
    return {"id": str(cid) if cid else None, "manufacturer": g("manufacturer") or "", "model": g("model"), "part_number": g("part_number"),
            "kind": kind, "height": g("height"), "ports": list(g("ports") or []), "drives": g("drives"), "span": g("span") or 1, "panel": g("panel"), "customized": bool(g("customized")),
            "description": str(g("description") or "").split("\\n")[0].strip() or None, **more}         # 上游有些說明帶著字面的 \\n 與後面的連結文字


def card_name(c: Any) -> str:
    g = c.get if isinstance(c, dict) else lambda k: getattr(c, k)
    return f"{g('manufacturer') or ''} {g('model')}".strip()


# ───────────────────────── 插槽 ─────────────────────────

def bay_label(bay: dict[str, Any]) -> str:
    """插槽的短名，也是連接埠預設名稱的開頭：PCIe3、NDC1、OCP1、FlexLOM、BOSS1、Uplink1。"""
    kind, name = bay["kind"], str(bay.get("name") or "")
    if kind == "mb":
        return "Motherboard"
    if kind in DRIVE_KINDS:                                        # 5.25" Bay 1 本來就短，也不會拿來當埠名
        return name
    tail = bay["key"][len(kind):] if bay["key"].startswith(kind) else ""
    if kind == "ocp":
        base = next((b for r, b in ((r"ndc|daughter", "NDC"), (r"flex", "FlexLOM"), (r"lom", "LOM")) if re.search(r, name, re.I)), "OCP")
    else:
        base = {"pcie": "PCIe", "boss": "BOSS", "uplink": "Uplink"}.get(kind, kind)
    return base + re.sub(r"[^a-z0-9]", "", tail)


def card_bays(m: DeviceModel | None) -> list[dict[str, Any]]:
    """這個型號可以裝卡的插槽。"""
    return [b for b in parse_bays((m.components or {}).get("bays") if m else None) if b["kind"] in CARD_KINDS]


def reach(bays: list[dict[str, Any]], key: str, span: int) -> list[str]:
    """從這一槽起連續 `span` 個同類的槽（不夠就只有剩下的）。PCIe 照槽號：1、3 號中間沒有 2 號的，不算相鄰。"""
    kind = next((b["kind"] for b in bays if b["key"] == key), None)
    row = [b["key"] for b in bays if b["kind"] == kind]
    if kind == "pcie":
        m = re.fullmatch(r"(\D*)(\d+)", key)
        return [key, *(k for i in range(1, span) if (k := f"{m[1]}{int(m[2]) + i}") in row)] if m else [key]
    return row[row.index(key):][:span] if key in row else [key]


def default_names(bay: dict[str, Any], ports: list[dict[str, Any]]) -> list[str]:
    """卡片的孔預設叫什麼。交換器的模組照規格的範本（`TenGigabitEthernet{vc_position:1}/{module}/1`），
    其他一律是「插槽-第幾孔」：同一張卡裝在不同槽，名稱才不會撞。"""
    if bay["kind"] == "mb":                                        # 主機板背板的孔自己有名字（LAN 1、IPMI）
        return [str(p.get("name") or f"Port {i}")[:255] for i, p in enumerate(ports, 1)]
    label = bay_label(bay)
    plain = [f"{label}-{i}" for i in range(1, len(ports) + 1)]
    if bay["kind"] != "uplink":
        return plain
    where = str(bay.get("position") or "") or re.sub(r"\D", "", bay["key"]) or "1"
    names = [re.sub(r"\{vc_position(?::([^}]*))?\}", lambda m: m.group(1) or "1", str(p.get("name") or "")).replace("{module}", where)[:255]
             for p in ports]
    ok = all(re.search(r"[A-Za-z]", n) for n in names) and len(set(names)) == len(names)
    return names if ok else plain


#: Cisco 介面的長名與短名
_IF = [("hu", ("hundredgigabitethernet", "hundredgige", "hu")), ("twe", ("twentyfivegigabitethernet", "twentyfivegige", "twe")),
       ("fo", ("fortygigabitethernet", "fortygige", "fo")), ("te", ("tengigabitethernet", "tengige", "te")), ("fi", ("fivegigabitethernet", "fi")),
       ("tw", ("twogigabitethernet", "tw")), ("gi", ("gigabitethernet", "gige", "gig", "gi")), ("fa", ("fastethernet", "fa")),
       ("eth", ("ethernet", "eth", "et"))]
_SHORT = {long: short for short, names in _IF for long in names}


def same_name(name: str) -> str:
    """比對用的名稱：`TenGigabitEthernet1/1/1` 與 `Te1/1/1` 是同一個。"""
    n = name.strip().lower()
    m = re.fullmatch(r"([a-z]+)\s*(\d[\d/.:]*)", n)
    return f"{_SHORT[m.group(1)]}{m.group(2)}" if m and m.group(1) in _SHORT else n


def connector(p: dict[str, Any]) -> str:
    """接頭的大類：換卡時同一孔的接頭不同，原本的線可能插不上。"""
    m = str(p.get("media") or "").lower()
    if p.get("type") == "sas" or "sff-8644" in m:
        return "sas"
    if m.startswith("de-"):
        return "com"
    return "qsfp" if re.search(r"qsfp|osfp|cfp", m) else "sfp" if re.search(r"sfp|gfc|base-x", m) else "rj"


# ───────────────────────── 選卡 ─────────────────────────

def _card_key(key: str) -> tuple[str, int]:
    """卡片代號 → 沒改過占幾槽的代號與它本來占幾槽。改過的代號後面帶 `|槽數`；`#` 後面是同一種卡的新版（見 `_store`）。"""
    base = re.sub(r"#[0-9a-f]{8}$", "", key).partition("|")[0]
    return base, int(BUILTIN.get(base.removeprefix("builtin:"), {}).get("span") or 1)


async def resolve_card(session: AsyncSession, src: dict[str, Any]) -> dict[str, Any]:
    """使用者選的卡 → 規格（還不寫進資料庫）。`src` 是 card_model_id、library、builtin、custom 其中一個；PCIe 卡可以另外帶 `span`
    （換成水冷頭、或機器的一槽本來就有兩槽寬）。"""
    spec, span = await _resolve(session, src), src.get("span")
    if not span or span == spec["span"]:
        return spec
    if spec["kind"] != "pcie":
        raise ModelError("這種卡不能改占幾槽", code="card_span_fixed", status=422)
    base, own = _card_key(spec["library_key"])
    return {**spec, "id": None, "span": span, "library_key": base if span == own else f"{base}|{span}"}


async def _resolve(session: AsyncSession, src: dict[str, Any]) -> dict[str, Any]:
    missing = ModelError("沒有這張卡", code="card_model_not_found", status=404)
    if src.get("card_model_id"):
        c = await session.get(CardModel, src["card_model_id"])
        if c is None:
            raise missing
        return {"id": c.id, **{k: getattr(c, k) for k in ("manufacturer", "model", "part_number", "kind", "height", "ports", "library_key", "customized", "description", "drives", "span", "panel")}}
    if src.get("library"):
        e = await session.get(ModuleLibraryEntry, src["library"])
        if e is None or e.kind not in CARD_KINDS:
            raise missing
        d = e.data or {}
        return {"manufacturer": e.manufacturer, "model": e.model, "part_number": e.part_number, "kind": e.kind, "height": None,
                "ports": [p for p in d.get("ports") or [] if p.get("type") in ("network", "console")],
                "library_key": f"library:{e.slug}", "customized": False, "drives": None, "span": 1, "description": d.get("description")}
    if src.get("builtin"):
        b = builtin(src["builtin"])
        if b is None:
            raise missing
        return {"manufacturer": "", "part_number": None, "height": None, "description": None, "drives": None, "span": 1, **b,
                "library_key": f"builtin:{src['builtin']}", "customized": False}
    c = src["custom"]
    if c.get("panel") is not None:                                  # 主機板背板：名稱與每個零件的位置
        panel = boards.clean(c["panel"])
        if error := boards.problem(panel):
            raise ModelError({"board_too_many": "零件太多", "board_port_repeated": "連接埠的名稱重複", "board_out_of_plate": "有零件超出背板"}[error], code=error, status=422)
        return {"manufacturer": "", "part_number": None, "description": None, "kind": "mb", "height": None, "ports": boards.ports_of(panel), "model": c["name"].strip(),
                "drives": None, "span": 1, "panel": panel, "library_key": boards.custom_key(c["name"].strip(), panel), "customized": True}
    if c.get("drives"):                                             # 磁碟抽取架：幾顆、多大、占幾槽
        n, size, span = c["drives"], c["size"], c.get("span") or 1
        return {"manufacturer": "", "part_number": None, "description": None, "kind": c["kind"], "height": None, "ports": [], "model": drives_name(n, size),
                "drives": f"{n}x{size}", "span": span, "library_key": f"custom:{c['kind']}:{n}x{size}:{span}", "customized": True}
    n, media, height = c["ports"], c["media"], c.get("height")
    return {"manufacturer": "", "part_number": None, "description": None, "kind": c["kind"], "height": height, "drives": None, "span": 1, **_net(n, media),
            "library_key": f"custom:{c['kind']}:{height or '-'}:{n}x{media}", "customized": True}


async def _store(session: AsyncSession, spec: dict[str, Any]) -> CardModel:
    """把卡片規格寫進 card_models；同一種已經有就共用（兩個人同時裝也只會有一筆）。

    內建的清單與型號庫會更正：孔或排列跟之前存的不同時另外存一筆（代號後面加 `#` 與內容的雜湊），已經裝著的卡維持原樣。
    共用舊的那一筆，新建的連接埠就會對到舊圖上的另一個孔。
    """
    if spec.get("id"):
        c = await session.get(CardModel, spec["id"])
    else:
        row, same = {k: v for k, v in spec.items() if k != "id"}, [spec["ports"], spec.get("panel")]
        mark = hashlib.sha256(json.dumps(same, sort_keys=True).encode()).hexdigest()[:8]
        for key in (spec["library_key"], f"{spec['library_key']}#{mark}"):
            await session.execute(pg_insert(CardModel).values(id=uuid.uuid4(), **{**row, "library_key": key}).on_conflict_do_nothing(index_elements=["library_key"]))
            c = await session.scalar(select(CardModel).where(CardModel.library_key == key))
            if c is None or [c.ports, c.panel] == same:
                break
    if c is None:
        raise ModelError("這張卡剛被別人刪除，請再試一次", code="card_model_not_found", status=404)
    return c


async def picker(session: AsyncSession, kind: str, q: str, *, page: int, limit: int, card_type: str | None = None) -> dict[str, Any]:
    """選卡視窗：這個站台用過的、內建的、型號庫裡的（含顯示卡；`card_type` 只看一類）。"""
    words = [w for w in (lib.norm(x) for x in q.split()) if w][:8]
    used = (await session.execute(select(CardModel, func.count(DeviceCard.id)).outerjoin(DeviceCard, DeviceCard.card_model_id == CardModel.id)
                                  .where(CardModel.kind == kind).group_by(CardModel.id)
                                  .order_by(func.count(DeviceCard.id).desc(), CardModel.model).limit(50))).all()
    rows: list[dict[str, Any]] = []
    if words or not q.strip():
        # bounded: 型號庫的擴充卡全部約 260 種，由每週更新匯入；顯示卡是隨程式附的清單
        entries = (await session.execute(select(ModuleLibraryEntry).where(
            ModuleLibraryEntry.kind == kind, *(ModuleLibraryEntry.search.contains(w, autoescape=True) for w in words)))).scalars()
        rows = [card_view({"manufacturer": e.manufacturer, "model": e.model, "part_number": e.part_number, "kind": e.kind,
                           "ports": (e.data or {}).get("ports"), "description": (e.data or {}).get("description")}, library=e.slug) for e in entries]
        if kind == "pcie":
            rows += [card_view(b, builtin=k) for k, b in GPUS.items() if all(w in _gpu_text(k) for w in words)]
    types = [t for t in CARD_TYPES if any(r.get("type") == t for r in rows)]
    found = sorted((r for r in rows if card_type in (None, r.get("type"))), key=lambda r: (r["manufacturer"].lower(), _natural(r["model"]), r.get("library") or r.get("builtin")))
    return {
        "used": [card_view(c, used=int(n)) for c, n in used],
        # 主機板只給名稱與用途，排列用 `board_panels` 拿
        "builtin": [{"builtin": f"mb-{k}", "group": g, "model": n} for k, (g, n, _t) in boards.BOARDS.items()] if kind == "mb" else
                   [card_view(b, builtin=k) for k, b in BUILTIN.items() if b["kind"] == kind and k not in GPUS],
        "library": {"total": len(found), "page": page, "limit": limit, "types": types, "items": found[(page - 1) * limit:page * limit]},
    }


@lru_cache(maxsize=4096)
def _gpu_text(key: str) -> str:
    b = GPUS[key]
    return lib.norm(f"{b['manufacturer']} {b['model']} {b['description'] or ''} gpu")


def _natural(s: str) -> list[tuple[int, int, str]]:
    """RTX 4060 排在 RTX 30000 前面：數字照大小排。"""
    return [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.split(r"(\d+)", s.lower()) if x]


def _card_type(model: str, media: list[str], key: str | None = None) -> str:
    """選卡與滑過空插槽時的分類。只看第一種網路接頭；沒有網路孔的看名稱。`key`：內建的顯示卡直接認得。"""
    if (key or "").startswith("builtin:gpu-"):
        return "gpu"
    m = next((x for x in media if x and not x.startswith("de-")), "")
    if m in SAS:
        return "sas"
    if "gfc" in m:
        return "fc"
    if "qsfp" in m or "osfp" in m or "cfp" in m:
        return "qsfp"
    if "sfp" in m:
        return "sfp"
    if "base-t" in m:
        return "rj45"
    if re.match(r"BOSS|NS204", model):
        return "boot"
    return "gpu" if re.search(r"GPU|Quadro|Tesla|Radeon", model) else "other"


def _speed(media: str) -> str:
    m = re.match(r"([\d.]+)(gfc|gbase|base)", media)
    if not m:
        return ""
    return f"{m[1]}G" if m[2] != "base" else f"{int(float(m[1])) // 1000}G" if float(m[1]) >= 1000 else f"{m[1]}M"


def _drive_type(drives: str | None) -> str:
    if not drives:
        return "bracket"
    return {"2.5": "d25", "3.5": "d35", "M.2": "dm2", "E3.S": "de3"}.get(drives.partition("x")[2], "odd" if drives == "ODD" else "panel")


async def _drive_summary(session: AsyncSession, kind: str, room: int | None) -> dict[str, Any]:
    """外接槽：依裝的磁碟大小分類，`speeds` 是有哪幾種顆數。`room`＝從這一槽起還空著幾槽。"""
    # bounded: 只看站台自訂的，同一種規格共用一筆
    own = (await session.execute(select(CardModel.drives, CardModel.span).where(CardModel.kind == kind, CardModel.customized.is_(True)))).all()
    n: dict[str, int] = defaultdict(int)
    counts: dict[str, set[int]] = defaultdict(set)
    for drives, span in [*((b["drives"], b["span"]) for b in BUILTIN.values() if b["kind"] == kind), *own]:
        if room is None or span <= room:
            t = _drive_type(drives)
            n[t] += 1
            if drives and t not in ("odd", "panel"):
                counts[t].add(int(drives.partition("x")[0]))
    types = [{"type": t, "n": n[t], "speeds": [f"{c} x" for c in sorted(counts[t])]} for t in ("d25", "d35", "dm2", "de3", "odd", "panel", "bracket") if n[t]]
    return {"total": sum(n.values()), "types": types}


async def summary(session: AsyncSession, kind: str, height: str | None, room: int | None = None) -> dict[str, Any]:
    """裝得進這種插槽的卡有幾種、各類型幾種（內建、型號庫、站台自訂；站台用過的內建與型號庫的卡不重複算）。"""
    if kind in DRIVE_KINDS:
        return await _drive_summary(session, kind, room)
    # bounded: 型號庫的擴充卡全部約 260 種，由每週更新匯入；站台自訂的只看有沒有不在前兩者裡
    entries = (await session.execute(select(ModuleLibraryEntry.model, ModuleLibraryEntry.data).where(ModuleLibraryEntry.kind == kind))).all()
    own = (await session.execute(select(CardModel.model, CardModel.ports, CardModel.height).where(CardModel.kind == kind, CardModel.customized.is_(True)))).all()
    cards = [*((b["model"], b["ports"], b.get("height"), f"builtin:{k}") for k, b in BUILTIN.items() if b["kind"] == kind),
             *((m, (d or {}).get("ports"), None, None) for m, d in entries), *((m, p, h, None) for m, p, h in own)]
    if kind == "mb":                                                # 主機板沒有類型可分
        return {"total": len(boards.BOARDS) + len(own), "types": []}
    n: dict[str, int] = defaultdict(int)
    speeds: dict[str, set[str]] = defaultdict(set)
    for model, ports, tall, key in cards:
        if height == "lp" and tall == "fh":
            continue
        media = [str(p.get("media") or "") for p in ports or []]
        t = _card_type(str(model), media, key)
        n[t] += 1
        if t in ("rj45", "sfp", "qsfp", "fc"):
            speeds[t] |= {s for s in map(_speed, media) if s}
    types = [{"type": t, "n": n[t], "speeds": sorted(speeds[t], key=lambda s: (s[-1] != "M", float(s[:-1])))}
             for t in ("rj45", "sfp", "qsfp", "fc", "sas", "boot", "gpu", "other") if n[t]]
    return {"total": sum(n.values()), "types": types}


# ───────────────────────── 讀取 ─────────────────────────

async def _model_of(session: AsyncSession, dev: Device) -> DeviceModel | None:
    return await session.get(DeviceModel, dev.device_model_id) if dev.device_model_id else None


async def _cables_of(session: AsyncSession, port_ids: list[uuid.UUID], visible: set[uuid.UUID] | None = None) -> dict[uuid.UUID, list[dict[str, Any]]]:
    """每個埠接著的線與對端。`visible`：看得到的裝置（None＝全部）；對端看不到就不帶名稱。"""
    if not port_ids:
        return {}
    rows = (await session.execute(select(CableTermination.object_id, CableTermination.id, Cable).join(Cable, Cable.id == CableTermination.cable_id)
                                  .where(CableTermination.object_type == "device_port", in_values(CableTermination.object_id, port_ids)))).all()
    ends: dict[uuid.UUID, list[CableTermination]] = defaultdict(list)
    for t in (await session.execute(select(CableTermination).where(in_values(CableTermination.cable_id, {c.id for _p, _t, c in rows})))).scalars() if rows else ():
        ends[t.cable_id].append(t)
    far_ids = {t.object_id for ts in ends.values() for t in ts if t.object_type == "device_port"}
    names = {pid: f"{dn} · {pn}" if visible is None or did in visible else None for pid, pn, did, dn in (await session.execute(
        select(DevicePort.id, DevicePort.name, Device.id, Device.name).join(Device, Device.id == DevicePort.device_id)
        .where(in_values(DevicePort.id, far_ids)))).all()} if far_ids else {}
    out: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    for pid, tid, c in rows:
        o = next((t for t in ends[c.id] if t.id != tid), None)
        far = None if o is None else names.get(o.object_id) if o.object_type == "device_port" else f"{o.object_type} {o.port_label or ''}".strip()
        out[pid].append({"id": str(c.id), "label": c.label, "status": c.status, "far": far})
    return out


def _room(bays: list[dict[str, Any]], key: str, held: dict[str, str], used: set[str]) -> int:
    """從這一槽起有幾個連續的空槽；自己這一槽已經裝著的東西不算擋路（更換時用得到）。"""
    n = 0
    for k in reach(bays, key, len(bays)):
        if held.get(k, key) != key or (k in used and k != key):
            break
        n += 1
    return n


async def device_cards(session: AsyncSession, dev: Device, *, visible: set[uuid.UUID] | None = None) -> dict[str, Any]:
    """這台的插槽與裝了什麼。型號換掉之後，槽已經不在型號裡的卡也要列出來（`missing`），不然它的埠會找不到主人。"""
    m = await _model_of(session, dev)
    rows = (await session.execute(select(DeviceCard, CardModel).join(CardModel, CardModel.id == DeviceCard.card_model_id)
                                  .where(DeviceCard.device_id == dev.id).order_by(DeviceCard.bay_key))).all()
    ports: dict[uuid.UUID, list[DevicePort]] = defaultdict(list)
    if rows:
        for p in (await session.execute(select(DevicePort).where(DevicePort.device_id == dev.id, DevicePort.card_id.is_not(None))
                                        .order_by(DevicePort.card_port))).scalars():
            ports[p.card_id].append(p)  # type: ignore[index]
    cables = await _cables_of(session, [p.id for ps in ports.values() for p in ps], visible)
    have = {c.bay_key: {
        "id": str(c.id), "serial": c.serial, "notes": c.notes, "card": card_view(cm),
        "ports": [{"id": str(p.id), "no": p.card_port, "name": p.name, "type": p.type, "mac_address": p.mac_address,
                   "origin": p.source_origin, "cables": cables.get(p.id, [])} for p in ports[c.id]],
    } for c, cm in rows}
    every = card_bays(m)
    held = {k: c.bay_key for c, cm in rows for k in reach(every, c.bay_key, cm.span)[1:]}              # 被前一槽的抽取架蓋住的
    title = {c.bay_key: card_name(cm) for c, cm in rows}
    room = {b["key"]: _room(every, b["key"], held, set(have)) for b in every}
    bays = [{**b, "label": bay_label(b), "side": b.get("side"), "height": b.get("height"), "position": b.get("position"),
             "missing": False, "covered_by": title.get(held.get(b["key"], "")), "room": room[b["key"]], "card": have.pop(b["key"], None)} for b in every]
    for key, c in have.items():
        kind = c["card"]["kind"]
        bays.append({"key": key, "name": key, "kind": kind, "label": bay_label({"key": key, "kind": kind}), "side": None, "height": None,
                     "position": None, "missing": True, "covered_by": None, "room": 0, "card": c})
    return {"device_model_id": str(m.id) if m else None, "bays": bays}


async def cards_of_many(session: AsyncSession, device_ids: set[uuid.UUID]) -> dict[uuid.UUID, list[dict[str, Any]]]:
    """好幾台一次查（機櫃圖）：只帶畫圖用得到的。"""
    out: dict[uuid.UUID, list[dict[str, Any]]] = defaultdict(list)
    if device_ids:
        for did, cid, bay, kind, height, maker, model, ports, drives, span, panel in (await session.execute(
                select(DeviceCard.device_id, DeviceCard.id, DeviceCard.bay_key, CardModel.kind, CardModel.height, CardModel.manufacturer,
                       CardModel.model, CardModel.ports, CardModel.drives, CardModel.span, CardModel.panel).join(CardModel, CardModel.id == DeviceCard.card_model_id)
                .where(in_values(DeviceCard.device_id, device_ids)).order_by(DeviceCard.bay_key))).all():
            out[did].append({"id": str(cid), "bay_key": bay, "kind": kind, "height": height, "name": f"{maker} {model}".strip(), "drives": drives, "span": span, **({"panel": panel} if panel else {}),
                             "ports": [{"type": p.get("type"), "media": p.get("media")} for p in ports or []]})
    return out


async def slot_names(session: AsyncSession, dev_id: uuid.UUID) -> dict[uuid.UUID, str]:
    """卡 → 插槽短名（連接埠清單的「插槽」欄）。"""
    dev = await session.get(Device, dev_id)
    if dev is None:
        return {}
    return {uuid.UUID(b["card"]["id"]): b["label"] for b in (await device_cards(session, dev))["bays"] if b["card"]}


# ───────────────────────── 變更 ─────────────────────────

@dataclass
class Plan:
    """一次變更會發生什麼。畫面上的預覽與稽核都從這裡來。"""
    slot: str = ""
    card: dict[str, Any] = field(default_factory=dict)
    ports: list[dict[str, Any]] = field(default_factory=list)          # 這張卡的每一孔：create、map、keep
    released: list[dict[str, Any]] = field(default_factory=list)       # 不再屬於這張卡的埠：delete、unlink
    cables_deleted: list[dict[str, Any]] = field(default_factory=list)
    renamed: list[dict[str, str]] = field(default_factory=list)
    name_kept: list[str] = field(default_factory=list)                 # 新名稱已經有人用，保留原名
    connector_changed: list[str] = field(default_factory=list)         # 接著線、但接頭換了種類
    more: dict[str, Any] = field(default_factory=dict)

    def view(self) -> dict[str, Any]:
        return {**{k: getattr(self, k) for k in ("slot", "card", "ports", "released", "cables_deleted", "renamed", "name_kept", "connector_changed")}, **self.more}

    def audit(self, action: str) -> dict[str, Any]:
        """稽核內容：插槽、卡名、增刪了哪些埠與線（空的不寫）。"""
        def of(rows: list[dict[str, Any]], act: str) -> list[str]:
            return [r["name"] for r in rows if r["action"] == act]
        out = {"action": action, "slot": self.slot, "name": card_name(self.card) if self.card else None,
               "ports_added": of(self.ports, "create"), "ports_mapped": of(self.ports, "map"),
               "ports_removed": of(self.released, "delete"), "ports_unlinked": of(self.released, "unlink"),
               "ports_renamed": [f"{r['from']} -> {r['to']}" for r in self.renamed],
               "cables_removed": [c["label"] or c["id"] for c in self.cables_deleted]}
        return {"card": {k: v for k, v in out.items() if v}}


async def lock_device(session: AsyncSession, device_id: uuid.UUID) -> Device:
    """同一台一次只讓一個人改卡。"""
    dev = await session.scalar(select(Device).where(Device.id == device_id).with_for_update())
    if dev is None:
        raise ModelError("Device not found", code="card_device_not_found", status=404)
    return dev


async def get_card(session: AsyncSession, device_id: uuid.UUID, card_id: uuid.UUID) -> DeviceCard:
    c = await session.scalar(select(DeviceCard).where(DeviceCard.id == card_id, DeviceCard.device_id == device_id))
    if c is None:
        raise ModelError("這台裝置上沒有這張卡", code="card_not_installed", status=404)
    return c


async def _slot(session: AsyncSession, dev: Device, key: str, spec: dict[str, Any] | None, *, moving: uuid.UUID | None = None) -> dict[str, Any]:
    """找到插槽，並確認這張卡裝得進去。`spec` 沒給＝只找槽（卡已經在裡面，槽可能已經不在型號裡）。"""
    m = await _model_of(session, dev)
    every = parse_bays((m.components or {}).get("bays") if m else None)
    bay = next((b for b in every if b["key"] == key), None)
    if spec is None:
        return bay or {"key": key, "name": key, "kind": next((k for k in CARD_KINDS if key.startswith(k)), "other")}
    if bay is None:
        raise ModelError(f"型號沒有 {key} 這個插槽", code="card_slot_unknown", status=404, slot=key)
    if bay["kind"] not in CARD_KINDS:
        raise ModelError("這種插槽還不能裝卡", code="card_slot_unsupported", slot=bay["name"])
    if spec["kind"] != bay["kind"]:
        raise ModelError("這張卡裝不進這種插槽", code="card_wrong_slot", slot=bay["name"], card=card_name(spec))
    if spec.get("height") == "fh" and bay.get("height") == "lp":
        raise ModelError("全高的卡裝不進半高的插槽", code="card_too_tall", slot=bay["name"], card=card_name(spec))
    names, span = {b["key"]: b["name"] for b in every}, spec.get("span") or 1
    need = reach(every, key, span)
    if len(need) < span and bay["kind"] != "pcie":                  # 顯示卡的散熱器可以超出最後一槽，機器的一槽也可能本來就有兩槽寬
        raise ModelError("後面的槽不夠", code="card_no_room", slot=bay["name"], card=card_name(spec), n=span)
    others = (await session.execute(select(DeviceCard.bay_key, CardModel).join(CardModel, CardModel.id == DeviceCard.card_model_id)
                                    .where(DeviceCard.device_id == dev.id, *([DeviceCard.id != moving] if moving else [])))).all()
    if any(k == key for k, _cm in others):
        raise ModelError("這個插槽已經有卡", code="card_slot_taken", slot=bay["name"])
    for at, cm in others:
        if hit := next((k for k in need if k in reach(every, at, cm.span)), None):
            raise ModelError("這個槽被別的卡或抽取架占著", code="card_slot_covered", slot=names[hit], card=card_name(cm))
    return bay


async def _fit(session: AsyncSession, dev: Device, bay_key: str, src: dict[str, Any]) -> dict[str, Any]:
    """自訂卡不必問種類：裝在哪種槽就是哪種卡。"""
    if not src.get("custom"):
        return src
    bay = await _slot(session, dev, bay_key, None)
    if (bay["kind"] == "mb") != (src["custom"].get("panel") is not None):
        raise ModelError("這張卡裝不進這種插槽", code="card_wrong_slot", slot=bay["name"], card=src["custom"].get("name") or bay_label(bay))
    if (bay["kind"] in DRIVE_KINDS) != bool(src["custom"].get("drives")):
        raise ModelError("這張卡裝不進這種插槽", code="card_wrong_slot", slot=bay["name"], card=drives_name(src["custom"]["drives"], src["custom"]["size"])
                         if src["custom"].get("drives") else f"{src['custom']['ports']} x {MEDIA[src['custom']['media']]}")
    return {"custom": {**src["custom"], "kind": bay["kind"]}}


async def _all_ports(session: AsyncSession, dev: Device) -> list[DevicePort]:
    return list((await session.execute(select(DevicePort).where(DevicePort.device_id == dev.id).order_by(DevicePort.name))).scalars())


def _free(ports: list[DevicePort]) -> list[DevicePort]:
    return [p for p in ports if p.card_id is None and p.type not in _NOT_SOCKET]


def _mac_runs(ports: list[DevicePort], size: int) -> list[list[DevicePort]]:
    """MAC 剛好連號、數量與卡片的網路孔數相同的一組：多半是同一張卡，但只當建議。"""
    nums = sorted(((int(re.sub(r"[^0-9a-f]", "", p.mac_address.lower()), 16), p) for p in ports if p.mac_address and p.type != "console"), key=lambda x: x[0])
    runs: list[list[tuple[int, DevicePort]]] = []
    for n, p in nums:
        if runs and n == runs[-1][-1][0] + 1:
            runs[-1].append((n, p))
        else:
            runs.append([(n, p)])
    return [[p for _n, p in r] for r in runs if len(r) == size > 1][:5]


def _nets(specs: list[dict[str, Any]]) -> int:
    """卡片上的網路孔數：序列埠（COM、主控台）沒有 MAC，不可以算進去。"""
    return sum((s.get("type") or "network") == "network" for s in specs)


def _brief(p: DevicePort, cables: dict[uuid.UUID, list[dict[str, Any]]] | None = None) -> dict[str, Any]:
    return {"id": str(p.id), "name": p.name, "mac_address": p.mac_address, "origin": p.source_origin, "cabled": bool((cables or {}).get(p.id))}


async def _release(session: AsyncSession, plan: Plan, ports: list[DevicePort], *, delete_cables: bool, dry_run: bool, user_id: uuid.UUID | None) -> None:
    """這些埠不再屬於卡：卡建立的、沒接線的刪掉，其餘留著只解除關係。"""
    from app.services.cable_inference import dismiss_cable
    cables = await _cables_of(session, [p.id for p in ports])
    drop: list[DevicePort] = []
    for p in ports:
        mine, wires = p.source_origin == CARD_ORIGIN, cables.get(p.id, [])
        keep = "integration" if not mine and p.source_origin else "existing" if not mine else "cable" if wires and not delete_cables else "peer" if p.peer_port_id else None
        plan.released.append({"port_id": str(p.id), "name": p.name, "action": "unlink" if keep else "delete", "reason": keep, "cables": wires})
        if delete_cables:
            plan.cables_deleted += [c for c in wires if c not in plan.cables_deleted]
        if not keep:
            drop.append(p)
    if dry_run:
        return
    if delete_cables:
        for c in plan.cables_deleted:
            await dismiss_cable(session, uuid.UUID(c["id"]), user_id=user_id)
    for p in ports:
        if p in drop:
            await session.delete(p)
        else:
            p.card_id = p.card_port = None
            if p.source_origin == CARD_ORIGIN:
                p.source_origin = None             # 留下來的就是使用者的埠，之後同步才認領得到
    await session.flush()


def _assign(plan: Plan, names: list[str], specs: list[dict[str, Any]], everyone: list[DevicePort], chosen: dict[int, uuid.UUID | None],
            kept: dict[int, DevicePort], mine: uuid.UUID | None, gone: set[uuid.UUID]) -> dict[int, DevicePort | None]:
    """決定每一孔用哪個埠。回傳 {第幾孔: 埠（None＝要新增）}。`kept` 是沿用的孔；`gone` 是這次會刪掉的埠。"""
    by_id = {p.id: p for p in everyone}
    out: dict[int, DevicePort | None] = {}
    for no, pid in chosen.items():
        if not 1 <= no <= len(specs):
            raise ModelError(f"這張卡沒有第 {no} 孔", code="card_port_number", status=422, no=no)
        if pid is None:
            continue
        p = by_id.get(pid)
        if p is None or p in out.values() or p.type in _NOT_SOCKET or (p.card_id is not None and p.card_id != mine) or (specs[no - 1].get("type") == "console" and p.type == "network" and p.mac_address):
            raise ModelError("這個連接埠不能對應到這張卡", code="card_port_unavailable", name=p.name if p else str(pid))
        out[no] = p
    used = {p.id for p in out.values() if p} | {p.id for n, p in kept.items() if n not in chosen}
    free = {same_name(p.name): p for p in reversed(_free(everyone)) if p.id not in used}
    taken = {p.name for p in everyone if p.id not in gone}
    for no, (name, spec) in enumerate(zip(names, specs, strict=True), 1):
        action = "keep"
        if no not in out:
            if no in kept and no not in chosen:
                out[no] = kept[no]
            elif no not in chosen and (hit := free.get(same_name(name))) is not None:      # 同名、或長短名相同：就是同一孔
                out[no], action = hit, "map"
            else:
                if name in taken:
                    raise ModelError(f"已經有 {name} 這個連接埠", code="card_port_exists", name=name)
                out[no], action = None, "create"
        elif out[no] is not kept.get(no):
            action = "map"
        p = out[no]
        plan.ports.append({"no": no, "name": p.name if p else name, "default_name": name, "type": spec.get("type") or "network", "media": spec.get("media"),
                           "action": action, "port_id": str(p.id) if p else None})
    return out


async def _write_ports(session: AsyncSession, dev: Device, card: DeviceCard, names: list[str], specs: list[dict[str, Any]],
                       picks: dict[int, DevicePort | None]) -> None:
    for p in picks.values():
        if p is not None and p.card_id == card.id:
            p.card_port = None                                   # 同一張卡裡對調：先空出來，不撞唯一索引
    await session.flush()
    for no, p in picks.items():
        if p is None:
            session.add(DevicePort(device_id=dev.id, name=names[no - 1], type=specs[no - 1].get("type") or "network",
                                   description=specs[no - 1].get("label") or None, source_origin=CARD_ORIGIN, card_id=card.id, card_port=no))
        else:
            p.card_id, p.card_port = card.id, no
    await session.flush()


def _rename(plan: Plan, ports: list[tuple[int, DevicePort]], old: list[str], new: list[str], everyone: list[DevicePort], *, dry_run: bool) -> None:
    """只改仍是預設名稱的埠；整合匯入的名稱是系統上的真名，不改。新名稱有人用就保留原名。`ports` 是（新的第幾孔, 埠）。"""
    taken = {p.name for p in everyone}
    for no, p in ports:
        i, j = (p.card_port or 0) - 1, no - 1
        if not (0 <= i < len(old) and 0 <= j < len(new)) or p.name != old[i] or new[j] == old[i] or p.source_origin not in (None, CARD_ORIGIN):
            continue
        if new[j] in taken:
            plan.name_kept.append(p.name)
            continue
        taken.add(new[j])
        plan.renamed.append({"port_id": str(p.id), "from": p.name, "to": new[j]})
        for row in plan.ports:
            if row["port_id"] == str(p.id):
                row["name"] = new[j]
        if not dry_run:
            p.name = new[j]


def _carry(kind: str, old: list[dict[str, Any]], new: list[dict[str, Any]]) -> dict[int, int]:
    """換卡時舊的第幾孔變成新的第幾孔。一般的卡照編號；主機板的背板可以增減與重排，先認同名的，剩下的同一種接頭照順序。"""
    if kind != "mb":
        return {i: i for i in range(1, min(len(old), len(new)) + 1)}
    out: dict[int, int] = {}
    for same in (lambda a, b: str(a["name"]).lower() == str(b["name"]).lower(), lambda a, b: a.get("type") == b.get("type") and connector(a) == connector(b)):
        for i, a in enumerate(old, 1):
            if i not in out and (hit := next((j for j, b in enumerate(new, 1) if j not in out.values() and same(a, b)), None)):
                out[i] = hit
    return out


async def install(session: AsyncSession, dev: Device, bay_key: str, src: dict[str, Any], *, serial: str | None = None, notes: str | None = None,
                  ports: dict[int, uuid.UUID | None] | None = None, dry_run: bool = False) -> Plan:
    spec = await resolve_card(session, await _fit(session, dev, bay_key, src))
    bay = await _slot(session, dev, bay_key, spec)
    everyone, names = await _all_ports(session, dev), default_names(bay, spec["ports"])
    plan = Plan(slot=bay["name"], card=card_view(spec))
    picks = _assign(plan, names, spec["ports"], everyone, ports or {}, {}, None, set())
    if dry_run:
        free = _free(everyone)
        cables = await _cables_of(session, [p.id for p in free])
        plan.more = {"existing": [_brief(p, cables) for p in free], "mac_hints": [[_brief(p, cables) for p in g] for g in _mac_runs(free, _nets(spec["ports"]))]}
        return plan
    card = DeviceCard(device_id=dev.id, bay_key=bay_key, card_model_id=(await _store(session, spec)).id, serial=serial, notes=notes)
    session.add(card)
    await session.flush()
    await _write_ports(session, dev, card, names, spec["ports"], picks)
    plan.more = {"card_id": str(card.id)}
    return plan


async def remove(session: AsyncSession, dev: Device, card: DeviceCard, *, delete_cables: bool = False, dry_run: bool = False, user_id: uuid.UUID | None = None) -> Plan:
    bay = await _slot(session, dev, card.bay_key, None)
    plan = Plan(slot=bay["name"], card=card_view(await session.get(CardModel, card.card_model_id)))
    mine = [p for p in await _all_ports(session, dev) if p.card_id == card.id]
    await _release(session, plan, sorted(mine, key=lambda p: p.card_port or 0), delete_cables=delete_cables, dry_run=dry_run, user_id=user_id)
    if not dry_run:
        await session.delete(card)
        await session.flush()
    return plan


async def move(session: AsyncSession, dev: Device, card: DeviceCard, bay_key: str, *, dry_run: bool = False) -> Plan:
    cm = await session.get(CardModel, card.card_model_id)
    assert cm is not None                                         # 外鍵 RESTRICT：用著的型號刪不掉
    src = await _slot(session, dev, card.bay_key, None)
    dst = await _slot(session, dev, bay_key, card_view(cm), moving=card.id)
    everyone = await _all_ports(session, dev)
    plan = Plan(slot=f"{src['name']} -> {dst['name']}", card=card_view(cm))
    mine = sorted((p for p in everyone if p.card_id == card.id), key=lambda p: p.card_port or 0)
    plan.ports = [{"no": p.card_port, "name": p.name, "type": p.type, "action": "keep", "port_id": str(p.id)} for p in mine]
    _rename(plan, [(p.card_port or 0, p) for p in mine], default_names(src, cm.ports), default_names(dst, cm.ports), everyone, dry_run=dry_run)
    if not dry_run:
        card.bay_key = bay_key
        await session.flush()
    return plan


async def replace(session: AsyncSession, dev: Device, card: DeviceCard, src: dict[str, Any], *, serial: str | None = None, notes: str | None = None,
                  delete_cables: bool = False, dry_run: bool = False, user_id: uuid.UUID | None = None) -> Plan:
    """同一槽換一張卡：第幾孔就沿用第幾孔的埠（線跟著走）；新卡沒有那麼多孔的，照拆卡的規則處理。"""
    old = await session.get(CardModel, card.card_model_id)
    assert old is not None
    spec = await resolve_card(session, await _fit(session, dev, card.bay_key, src))
    bay = await _slot(session, dev, card.bay_key, spec, moving=card.id)
    everyone = await _all_ports(session, dev)
    mine = sorted((p for p in everyone if p.card_id == card.id), key=lambda p: p.card_port or 0)
    to = _carry(bay["kind"], old.ports, spec["ports"])
    stay, extra = [p for p in mine if (p.card_port or 0) in to], [p for p in mine if (p.card_port or 0) not in to]
    plan = Plan(slot=bay["name"], card=card_view(spec))
    was, now = default_names(bay, old.ports), default_names(bay, spec["ports"])
    kept = {to[p.card_port or 0]: p for p in stay}
    picks = _assign(plan, now, spec["ports"], everyone, {}, kept, card.id, {p.id for p in extra})
    cables = await _cables_of(session, [p.id for p in stay])
    plan.connector_changed = [p.name for no, p in kept.items() if cables.get(p.id) and connector(old.ports[(p.card_port or 1) - 1]) != connector(spec["ports"][no - 1])]
    await _release(session, plan, extra, delete_cables=delete_cables, dry_run=dry_run, user_id=user_id)
    _rename(plan, sorted(kept.items()), was, now, everyone, dry_run=dry_run)
    if not dry_run:
        card.card_model_id, card.serial, card.notes = (await _store(session, spec)).id, serial, notes
        for no, p in kept.items():
            if p.source_origin == CARD_ORIGIN:
                p.type = spec["ports"][no - 1].get("type") or "network"
        await _write_ports(session, dev, card, now, spec["ports"], picks)
    return plan


async def remap(session: AsyncSession, dev: Device, card: DeviceCard, chosen: dict[int, uuid.UUID | None], *,
                delete_cables: bool = False, dry_run: bool = False, user_id: uuid.UUID | None = None) -> Plan:
    """改變卡片的孔對應到哪個埠。沒提到的孔不動；`None`＝改回卡片自己的埠。"""
    cm = await session.get(CardModel, card.card_model_id)
    assert cm is not None
    bay = await _slot(session, dev, card.bay_key, None)
    everyone, names = await _all_ports(session, dev), default_names(bay, cm.ports)
    kept = {p.card_port or 0: p for p in everyone if p.card_id == card.id}
    # 指定「自己的埠」、而它本來就是卡建立的：不用動
    chosen = {no: (kept[no].id if pid is None and no in kept and kept[no].source_origin == CARD_ORIGIN else pid) for no, pid in chosen.items()}
    staying = {pid for pid in chosen.values() if pid} | {p.id for no, p in kept.items() if no not in chosen}
    away = [p for p in kept.values() if p.id not in staying]
    plan = Plan(slot=bay["name"], card=card_view(cm))
    picks = _assign(plan, names, cm.ports, everyone, chosen, kept, card.id, {p.id for p in away if p.source_origin == CARD_ORIGIN and not p.peer_port_id})
    await _release(session, plan, away, delete_cables=delete_cables, dry_run=dry_run, user_id=user_id)
    if dry_run:
        free = _free(everyone)
        cables = await _cables_of(session, [p.id for p in free])
        plan.more = {"existing": [_brief(p, cables) for p in free], "mac_hints": [[_brief(p, cables) for p in g] for g in _mac_runs(free, _nets(cm.ports))]}
        return plan
    await _write_ports(session, dev, card, names, cm.ports, picks)
    return plan
