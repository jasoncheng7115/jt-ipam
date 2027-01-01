"""社群裝置型號庫（netbox-community/devicetype-library，CC0 公有領域）的匯入與自動更新。

選一個廠牌型號就能帶出 U 數、連接埠與電源（services/device_models.py）；圖由前端依規格自己畫。資料放在
`device_library`，一個型號一列；擴充卡與電源模組（上游的 module-types）放在 `module_library`，更新方式相同。

**更新方式**：上游整包約 1 GB（幾乎都是照片），不能每個站台每週下載一次。所以：
- jt-ipam 隨附一份完整的型號資料（`app/resources/device_library.json.gz`，約 1.2 MB，不含照片）：離線站台也能用。
- 之後每週（jt-ipam-device-library-refresh.timer）向 GitHub 取一次檔案清單，每個檔案都有 git 雜湊，
  **只下載雜湊變了的型號**；上游刪掉的型號也從型號庫拿掉。
- 上游沒有的常見型號由我們自己補（device_library_extra.py），線上更新不會動到；上游日後有同一個型號時改用上游的。
- 上游的照片不用：只有一成的型號有，而且不下載外來的圖。

使用中的型號（device_models）不受上游刪除影響；沒有被人改過的，規格跟著上游更新。

安全（下載的內容不可信任）：YAML 用 safe loader 而且不接受別名（擋展開炸彈）；檔案大小、數量有上限；
內容要跟清單上的 git 雜湊一致才收。
"""
from __future__ import annotations

import asyncio
import gzip
import hashlib
import json
import logging
import re
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.parse import quote

import yaml
from sqlalchemy import Text, delete, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.safe_http import safe_request, transport_detail
from app.core.sqlin import in_values
from app.models.device_model import DeviceLibraryEntry, DeviceModel, ModuleLibraryEntry
from app.models.system_setting import SystemSetting
from app.services import device_bays, device_shape
from app.services import device_library_extra as extra
from app.services import device_library_review as review
from app.services.device_shape import shape_of

logger = logging.getLogger(__name__)

REPO = "netbox-community/devicetype-library"
PROJECT_URL = f"https://github.com/{REPO}"
LICENSE = "CC0-1.0"
_MODULES = "module-types/"
_API = f"https://api.github.com/repos/{REPO}"
_RAW = f"https://raw.githubusercontent.com/{REPO}"
BUNDLED = Path(__file__).resolve().parent.parent / "resources" / "device_library.json.gz"

STATE_KEY = "device_library"
#: 第二個來源：jt-ipam 自己補的型號，也從 GitHub 更新，不必等升級
OWN_REPO = "jasoncheng7115/jt-ipam"
OWN_URL = f"https://github.com/{OWN_REPO}"
OWN_PATH = "backend/app/resources/device_models_extra.txt"
OWN_KEY = "device_library_own"           # 下載到的那一份（比隨附的新才用）
MAX_OWN_BYTES = 8 * 1024 * 1024
#: 轉換規則改了就加一：已安裝的站台下次會從隨附的那一份重新匯入
FORMAT_VERSION = 3
#: 離線主機的舊檔案仍收：第一版沒有外形（shape），用型號名稱補算；第二版的插槽只有名稱、沒有卡片型號
_READABLE = (1, 2, 3)

MAX_BUNDLE_BYTES = 40 * 1024 * 1024
MAX_BUNDLE_JSON = 200 * 1024 * 1024
MAX_TREE_BYTES = 40 * 1024 * 1024
MAX_YAML_BYTES = 1024 * 1024
#: 一次最多下載幾個型號；超過的下一輪再補（隨附的那一份通常只差幾十到幾百個）
MAX_FILES_PER_RUN = 3000
MAX_MAKERS_PER_RUN = 40            # 清單太長、改成逐一廠牌問時，一次最多問幾個（GitHub 沒登入一小時 60 次）
_CONCURRENCY = 8
MAX_HELD_LISTED = 300              # 畫面上最多列幾個審核沒過的
#: 正常有一萬八千多個；少到這個數字代表清單不完整，不可以拿它刪掉現有的
MIN_ENTRIES = 5000
#: 卡片型號有兩千多個；清單少到這個數字就當作上游搬了位置，留著現有的不動
MIN_MODULES = 500
_UPDATE_LOCK = 0x6465766C69  # "devli"

_SHA = re.compile(r"^[0-9a-f]{40}$")
_NORM = re.compile(r"[^a-z0-9]+")


class LibraryError(RuntimeError):
    pass


class BadEntry(LibraryError):
    """檔案內容本身有問題：同一份內容再抓一次也一樣，記下來不重抓。"""


def norm(s: str | None) -> str:
    """比對與搜尋用：只留小寫英數字。"""
    return _NORM.sub("", (s or "").lower())


# ───────────────────────── YAML → 一個型號 ─────────────────────────

class _Loader(yaml.SafeLoader):
    """不接受別名：展開後可以大到吃光記憶體，而型號檔案從來不用。"""

    def compose_node(self, parent: Any, index: Any) -> Any:
        if self.check_event(yaml.events.AliasEvent):
            raise yaml.YAMLError("aliases are not allowed")
        return super().compose_node(parent, index)


_KG = {"kg": Decimal(1), "g": Decimal("0.001"), "lb": Decimal("0.45359237"), "oz": Decimal("0.028349523")}
_POWER_MEDIA_SKIP = 64


def _dec(v: Any) -> Decimal | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        return None
    return d if d.is_finite() and d >= 0 else None


# 上游的名稱會用範本變數：{vc_position:1}＝在堆疊裡的編號（冒號後是單機時的值）、{module}＝插槽編號。
# 我們不展開堆疊，照單機的樣子填。
_TEMPLATE = re.compile(r"\{(?:vc_position(?::([^{}]*))?|module)\}")


def _plain(name: Any) -> str:
    return _TEMPLATE.sub(lambda m: "1" if m.group(1) is None else m.group(1), str(name)).strip()


def _items(doc: dict[str, Any], key: str) -> list[dict[str, Any]]:
    v = doc.get(key)
    return [x for x in v if isinstance(x, dict) and str(x.get("name") or "").strip()][:1000] if isinstance(v, list) else []


def _comp(x: dict[str, Any], kind: str | None = None, plain: bool = True) -> dict[str, Any]:
    out: dict[str, Any] = {"name": (_plain(x["name"]) if plain else str(x["name"]).strip())[:255]}
    if kind:
        out["type"] = kind
    if x.get("type"):
        out["media"] = str(x["type"])[:_POWER_MEDIA_SKIP]
    if x.get("label"):
        out["label"] = _plain(x["label"])[:128]
    return out


def ports_of(doc: dict[str, Any], *, plain: bool = True) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """連接埠與電源。`plain`：名稱範本照單機的樣子填好；卡片要裝上去才知道填什麼，留著範本。"""
    name = _plain if plain else (lambda v: str(v).strip())
    ports = [_comp(x, "network", plain) for x in _items(doc, "interfaces")]
    ports += [_comp(x, "console", plain) for x in _items(doc, "console-ports") + _items(doc, "console-server-ports")]
    # 配線面板：正面與背面的對應，新格式另外列在 port-mappings，舊格式寫在 front-ports 的 rear_port
    maps: dict[str, str] = {}
    raw_maps = doc.get("port-mappings")
    for m in raw_maps if isinstance(raw_maps, list) else []:
        if isinstance(m, dict) and m.get("front_port") and m.get("rear_port"):
            maps.setdefault(name(m["front_port"]), name(m["rear_port"]))
    for x in _items(doc, "front-ports"):
        c = _comp(x, "front", plain)
        rear = maps.get(c["name"]) or (name(x["rear_port"]) if x.get("rear_port") else None)
        if rear:
            c["rear"] = rear[:255]
        ports.append(c)
    ports += [_comp(x, "rear", plain) for x in _items(doc, "rear-ports")]
    power = []
    for x in _items(doc, "power-ports"):
        c = _comp(x, None, plain)
        w = _dec(x.get("maximum_draw"))
        if w and w <= 1_000_000:
            c["max_w"] = int(w)
        power.append(c)
    return ports, power


def weight_of(doc: dict[str, Any]) -> float | None:
    weight, unit = _dec(doc.get("weight")), _KG.get(str(doc.get("weight_unit") or "").lower())
    return float((weight * unit).quantize(Decimal("0.01"))) if weight and unit and weight * unit < 100_000 else None


#: 上游同一家廠牌有好幾種寫法的，統一成一種（鍵是小寫）
MAKERS = {"asrockrack": "ASRock Rack", "flir": "FLIR", "gl-inet": "GL.iNet", "gl.inet": "GL.iNet", "netgear": "Netgear",
          "planet": "PLANET", "unipi technology": "Unipi Technology", "draytek": "DrayTek", "hitachi": "Hitachi",
          "terramaster": "TerraMaster", "yamaha": "Yamaha", "qlogic": "QLogic"}


def maker_name(name: str) -> str:
    return MAKERS.get(name.lower(), name)


def convert(doc: Any) -> dict[str, Any]:
    """上游的一份型號定義 → 我們存的樣子。缺必要欄位丟 ValueError。"""
    if not isinstance(doc, dict):
        raise ValueError("not a mapping")
    maker, model, slug = (str(doc.get(k) or "").strip() for k in ("manufacturer", "model", "slug"))
    maker = maker_name(maker)
    if not maker or not model or not slug or len(slug) > 120:
        raise ValueError("manufacturer, model and slug are required")
    height = _dec(doc.get("u_height"))
    if height is None:
        height = Decimal(1)
    if height > 99:
        raise ValueError("u_height out of range")
    ports, power = ports_of(doc)
    data: dict[str, Any] = {"ports": ports, "power": power,
                            "outlets": [_comp(x) for x in _items(doc, "power-outlets")]}
    if isinstance(doc.get("is_full_depth"), bool):
        data["full_depth"] = doc["is_full_depth"]
    if doc.get("airflow"):
        data["airflow"] = str(doc["airflow"])[:32]
    if doc.get("is_powered") is False:
        data["powered"] = False
    if weight := weight_of(doc):
        data["weight_kg"] = weight
    if (watts := _dec(doc.get("max_watts"))) and watts <= 1_000_000:            # 只有自己補的型號會寫：原廠的整台最大耗電
        data["watts"] = int(watts)
    part = str(doc.get("part_number") or "").strip()[:128] or None
    if bays := device_bays.parse([{**x, "name": _plain(x["name"])} for x in _items(doc, "module-bays")]):
        data["bays"] = bays
    if blades := len(_items(doc, "device-bays")):
        data["blades"] = blades
    shape = shape_of(maker, model, float(height), data, str(doc.get("comments") or "")[:2000],
                     child=doc.get("subdevice_role") == "child")
    if shape:
        data["shape"] = shape
    return {"slug": slug, "manufacturer": maker[:128], "model": model[:255], "part_number": part,
            "u_height": float(height), "data": data}


def parse_yaml(raw: bytes, to: Any = convert) -> dict[str, Any]:
    if len(raw) > MAX_YAML_BYTES:
        raise ValueError("file is too large")
    try:
        return dict(to(yaml.load(raw, Loader=_Loader)))  # noqa: S506 —— _Loader 是 SafeLoader 的子類別
    except (yaml.YAMLError, RecursionError) as exc:
        raise ValueError(f"invalid YAML: {str(exc)[:200]}") from exc


def blob_sha(raw: bytes) -> str:
    """git 的檔案雜湊（清單上寫的就是這個）。"""
    return hashlib.sha1(b"blob %d\0" % len(raw) + raw, usedforsecurity=False).hexdigest()


def _row(e: dict[str, Any], *, path: str, sha: str) -> dict[str, Any]:
    return {**e, "path": path, "blob_sha": sha,
            "search": " ".join(dict.fromkeys(x for x in (norm(e["manufacturer"] + e["model"]), norm(e["part_number"])) if x))}


def _module_row(e: dict[str, Any], *, path: str, sha: str) -> dict[str, Any]:
    """卡片常只印一個料號，所以說明（X710 Quad Port…）也要搜得到。"""
    words = (norm(e["manufacturer"] + e["model"]), norm(e.get("part_number")), norm(e["data"].get("description")))
    return {**e, "path": path, "blob_sha": sha, "search": " ".join(dict.fromkeys(x for x in words if x))}


# ───────────────────────── 隨附的那一份（離線可用） ─────────────────────────

def dump_bundle(entries: list[dict[str, Any]], *, commit: str, commit_date: str | None,
                modules: list[dict[str, Any]] | None = None) -> bytes:
    """把型號資料寫成隨附檔的格式。離線主機也用這種檔案更新（CLI 的 export / update --file）。"""
    keys = ("slug", "path", "blob_sha", "manufacturer", "model", "part_number", "u_height", "kind", "data")

    def rows(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{k: e.get(k) for k in keys if e.get(k) is not None} for e in sorted(items, key=lambda x: str(x["slug"]))]
    body = {"format": FORMAT_VERSION, "source": PROJECT_URL, "license": LICENSE, "commit": commit,
            "commit_date": commit_date, "entries": rows(entries), "modules": rows(modules or [])}
    raw = json.dumps(body, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    return gzip.compress(raw, 9, mtime=0)


def load_bundle(blob: bytes) -> dict[str, Any]:
    if len(blob) > MAX_BUNDLE_BYTES:
        raise LibraryError("the device library file is too large")
    import io
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(blob)) as fh:
            raw = fh.read(MAX_BUNDLE_JSON + 1)
        if len(raw) > MAX_BUNDLE_JSON:
            raise LibraryError("the device library file is too large")
        body = json.loads(raw)
    except (OSError, EOFError, ValueError) as exc:
        raise LibraryError(f"not a jt-ipam device library file: {exc}") from exc
    if not isinstance(body, dict) or body.get("format") not in _READABLE or not isinstance(body.get("entries"), list):
        raise LibraryError("not a jt-ipam device library file, or made by a different version")
    out, modules = [], []
    for e in body["entries"]:
        try:
            row = {"slug": str(e["slug"])[:120], "path": str(e["path"]), "blob_sha": str(e["blob_sha"])[:64],
                   "manufacturer": maker_name(str(e["manufacturer"])[:128]), "model": str(e["model"])[:255],
                   "part_number": e.get("part_number"), "u_height": float(e["u_height"]), "data": dict(e["data"])}
        except (KeyError, TypeError, ValueError) as exc:
            raise LibraryError(f"broken entry in the device library file: {exc}") from exc
        if body["format"] == 1 and (shape := shape_of(row["manufacturer"], row["model"], row["u_height"], row["data"])):
            row["data"]["shape"] = shape
        if row["data"].get("bays"):
            row["data"]["bays"] = device_bays.parse(row["data"]["bays"])
        row["search"] = _row(row, path="", sha="")["search"]
        out.append(row)
    for e in body.get("modules") or []:
        try:
            kind = str(e["kind"])
            modules.append(_module_row(
                {"slug": str(e["slug"])[:160], "manufacturer": maker_name(str(e["manufacturer"])[:128]), "model": str(e["model"])[:255],
                 "part_number": e.get("part_number"), "kind": kind if kind in device_bays.KINDS else "other", "data": dict(e["data"])},
                path=str(e["path"]), sha=str(e["blob_sha"])[:64]))
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise LibraryError(f"broken entry in the device library file: {exc}") from exc
    return {"commit": str(body.get("commit") or ""), "commit_date": body.get("commit_date"), "entries": out, "modules": modules}


# ───────────────────────── 資料庫 ─────────────────────────

async def _state(session: AsyncSession) -> dict[str, Any]:
    row = await session.get(SystemSetting, STATE_KEY)
    return dict(row.value) if row and isinstance(row.value, dict) else {}


async def _put_state(session: AsyncSession, **changes: Any) -> None:
    row = await session.get(SystemSetting, STATE_KEY)
    if row is None:
        row = SystemSetting(key=STATE_KEY, value={})
        session.add(row)
    row.value = {**(row.value or {}), **changes}
    await session.flush()


async def _lock(session: AsyncSession) -> None:
    await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _UPDATE_LOCK})


_Table = type[DeviceLibraryEntry] | type[ModuleLibraryEntry]


async def _count(session: AsyncSession, table: _Table = DeviceLibraryEntry) -> int:
    return int(await session.scalar(select(func.count()).select_from(table)) or 0)


async def _upsert(session: AsyncSession, rows: list[dict[str, Any]], table: _Table = DeviceLibraryEntry) -> None:
    cols = [c.name for c in table.__table__.columns if c.name != "slug"]
    for i in range(0, len(rows), 1000):
        stmt = pg_insert(table).values(rows[i:i + 1000])
        await session.execute(stmt.on_conflict_do_update(
            index_elements=[table.slug], set_={c: stmt.excluded[c] for c in cols}))


async def _replace_modules(session: AsyncSession, rows: list[dict[str, Any]]) -> None:
    """整批換掉卡片型號。檔案裡沒有（舊格式）就留著現有的。"""
    if rows:
        await session.execute(delete(ModuleLibraryEntry))
        await _upsert(session, list({e["slug"]: e for e in rows}.values()), ModuleLibraryEntry)


def _bundled_own() -> bytes:
    return extra.EXTRA.read_bytes() if extra.EXTRA.is_file() else b""


async def _own_raw(session: AsyncSession) -> bytes:
    """用哪一份自己補的型號：從 GitHub 下載的比隨附的新就用下載的（升級後隨附的可能反而比較新）。"""
    bundled = await asyncio.to_thread(_bundled_own)
    row = await session.get(SystemSetting, OWN_KEY)
    got = str((row.value or {}).get("text") or "").encode() if row and isinstance(row.value, dict) else b""
    return got if (extra.revision(got) or ("", 0)) > (extra.revision(bundled) or ("", 0)) else bundled


def _extra_rows(raw: bytes | None = None) -> tuple[str, list[dict[str, Any]]]:
    """套用狀態的指紋（外形規則＋型號檔）與自己補的各列。檔案不在（舊的安裝目錄）就當成沒有。"""
    raw = _bundled_own() if raw is None else raw
    if not raw:
        return device_shape.FIRST_MARK, []
    rows = []
    for doc in extra.parse(raw.decode()):
        e = convert(doc)
        if doc.get("shape") and not doc["u_height"]:
            e["data"]["shape"] = doc["shape"]
        e["data"] = extra.with_watts(e["slug"], e["data"])
        body = json.dumps(e, sort_keys=True).encode()
        rows.append(_row(e, path=f"{extra.PREFIX}{e['slug']}", sha=blob_sha(body)))
    return f"{FORMAT_VERSION}:{device_shape.FIRST_MARK}:{len(MAKERS)}:{len(device_bays.KINDS)}:{len(extra.LATER_MEDIA)}:{extra.digest(raw)}", rows


async def _apply_extra(session: AsyncSession) -> int:
    """補上自己加的型號，並更正上游寫錯的；上游已經有同一個廠牌型號的不加。型號檔拿掉的也跟著拿掉。"""
    for (slug, sha), fix in extra.FIXES.items():
        e = await session.get(DeviceLibraryEntry, slug, populate_existing=True)
        if e is not None and e.blob_sha == sha:
            e.u_height = fix.get("u_height", e.u_height)
            e.data = {**e.data, **{k: device_bays.parse(v) if k == "bays" else v for k, v in fix.items() if k != "u_height"}}
    for (slug, sha), ops in extra.PATCHES.items():
        e = await session.get(DeviceLibraryEntry, slug, populate_existing=True)
        if e is not None and e.blob_sha == sha:
            u, e.data, _ = extra.patch(ops, float(e.u_height), e.data)
            if u != float(e.u_height):
                e.u_height = u
    await session.flush()                                # 下一句會重新載入，先把上面的更正寫進去
    for e in (await session.execute(select(DeviceLibraryEntry).where(in_values(DeviceLibraryEntry.slug, list(extra.WATTS), type_=Text()))
                                    .execution_options(populate_existing=True))).scalars():
        if (data := extra.with_watts(e.slug, e.data)) != e.data:
            e.data = data
    # 廠牌名稱也是匯入時存下的：對照表加了新的，已經裝好的一起改
    for e in (await session.execute(select(DeviceLibraryEntry).where(
            in_values(func.lower(DeviceLibraryEntry.manufacturer), list(MAKERS), type_=Text())))).scalars():
        if (maker := maker_name(e.manufacturer)) != e.manufacturer:
            e.manufacturer = maker
            e.search = _row({"manufacturer": maker, "model": e.model, "part_number": e.part_number}, path="", sha="")["search"]
    # 外形是匯入時存下的：判斷規則改過之後，已經裝好的也要更正
    shape = DeviceLibraryEntry.data["shape"].as_string()
    for slug, maker, model, old in (await session.execute(select(
            DeviceLibraryEntry.slug, DeviceLibraryEntry.manufacturer, DeviceLibraryEntry.model, shape).where(DeviceLibraryEntry.u_height <= 0))).all():
        new = device_shape.corrected(maker, model, old)
        if new and (e := await session.get(DeviceLibraryEntry, slug, populate_existing=True)) is not None:
            e.data = {**e.data, "shape": new}
    await session.flush()
    mark, rows = await asyncio.to_thread(_extra_rows, await _own_raw(session))
    mine = DeviceLibraryEntry.path.startswith(extra.PREFIX, autoescape=True)
    await session.execute(delete(DeviceLibraryEntry).where(mine))
    names = [norm(r["manufacturer"] + r["model"]) for r in rows]
    taken: set[str] = set()
    makers = sorted({r["manufacturer"].lower() for r in rows})
    for maker, model in (await session.execute(select(DeviceLibraryEntry.manufacturer, DeviceLibraryEntry.model).where(
            in_values(func.lower(DeviceLibraryEntry.manufacturer), makers, type_=Text())))).all() if makers else []:
        taken.add(norm(maker + model))
    keep = [r for r, n in zip(rows, names, strict=True) if n not in taken]
    if keep:
        await _upsert(session, keep)
    await _put_state(session, extra=mark)
    return len(keep)


async def install_bundle(session: AsyncSession, blob: bytes, *, source: str) -> dict[str, Any]:
    """整批換成檔案裡的內容（同一個交易：失敗時原本的不動）。"""
    body = await asyncio.to_thread(load_bundle, blob)
    entries = body["entries"]
    if len(entries) < MIN_ENTRIES:
        raise LibraryError(f"only {len(entries)} models in the file; refusing to replace the installed library")
    await _lock(session)
    await session.execute(delete(DeviceLibraryEntry))
    await _upsert(session, list({e["slug"]: e for e in entries}.values()))
    await _replace_modules(session, body["modules"])
    await _apply_extra(session)
    now = datetime.now(UTC).isoformat()
    await _put_state(session, format=FORMAT_VERSION, commit=body["commit"], commit_date=body["commit_date"],
                     installed_at=now, updated_at=now, source=source, pending=0, error=None)
    synced = await sync_site_models(session)
    return {"models": await _count(session), "commit": body["commit"], "site_models": synced}


async def ensure_bundled(session: AsyncSession) -> bool:
    """沒裝過、轉換規則換版、或隨附的比較新時，匯入隨附的那一份。回傳有沒有匯入。"""
    if not BUNDLED.is_file():
        return False
    st = await _state(session)
    if await _count(session) and st.get("format") == FORMAT_VERSION:
        bundled = await asyncio.to_thread(_bundled_date)
        if not bundled or (st.get("commit_date") or "") >= bundled:
            no_cards = not await _count(session, ModuleLibraryEntry)    # 用舊格式的檔案裝的，沒有卡片型號
            if not no_cards and st.get("extra") == (await asyncio.to_thread(_extra_rows, await _own_raw(session)))[0]:
                return False
            await _lock(session)                                    # 只有自己補的型號有變，或缺卡片型號
            if no_cards:
                await _replace_modules(session, (await asyncio.to_thread(lambda: load_bundle(BUNDLED.read_bytes())))["modules"])
            await _apply_extra(session)
            await sync_site_models(session)
            return True
    await install_bundle(session, await asyncio.to_thread(BUNDLED.read_bytes), source="bundled")
    return True


def _bundled_date() -> str | None:
    """只讀開頭（鍵值已排序，commit_date 在最前面），不必解開整份。"""
    with gzip.open(BUNDLED) as fh:
        head = fh.read(4096).decode("utf-8", "replace")
    m = re.search(r'"commit_date":"([0-9T:Z+\-.]+)"', head)
    return m.group(1) if m else None


# ───────────────────────── 向 GitHub 更新 ─────────────────────────

async def _get_json(url: str, *, max_bytes: int) -> Any:
    try:
        r = await safe_request("GET", url, timeout=60.0, max_bytes=max_bytes,
                               headers={"Accept": "application/vnd.github+json", "User-Agent": "jt-ipam-device-library"})
    except Exception as exc:
        raise LibraryError(f"cannot reach GitHub: {transport_detail(exc)}") from exc
    if r.status_code != 200:
        limited = r.status_code in (403, 429)
        raise LibraryError(f"GitHub answered HTTP {r.status_code}" + (" (request limit reached, try later)" if limited else ""))
    try:
        return r.json()
    except ValueError as exc:
        raise LibraryError("GitHub answered with something that is not JSON") from exc


async def fetch_raw(commit: str, path: str, *, max_bytes: int) -> bytes:
    r = await safe_request("GET", f"{_RAW}/{quote(commit)}/{quote(path)}", timeout=30.0, max_bytes=max_bytes,
                           headers={"User-Agent": "jt-ipam-device-library"})
    if r.status_code != 200:
        raise LibraryError(f"HTTP {r.status_code} for {path}")
    return r.content


def _is_module(path: str) -> bool:
    return path.startswith(_MODULES)


def _parse_file(raw: bytes, path: str, sha: str) -> dict[str, Any]:
    if _is_module(path):
        return _module_row(parse_yaml(raw, device_bays.convert_module), path=path, sha=sha)
    return _row(parse_yaml(raw), path=path, sha=sha)


async def _fetch_entry(sem: asyncio.Semaphore, commit: str, path: str, sha: str) -> dict[str, Any] | Exception:
    async with sem:
        try:
            raw = await fetch_raw(commit, path, max_bytes=MAX_YAML_BYTES)
            if blob_sha(raw) != sha:
                raise LibraryError("content does not match the hash listed by GitHub")
            try:
                return await asyncio.to_thread(_parse_file, raw, path, sha)
            except ValueError as exc:
                raise BadEntry(str(exc)) from exc
        except Exception as exc:       # 單一檔案失敗不影響其他的，下一輪會再試
            return exc


def _nodes(tree: Any) -> list[dict[str, Any]]:
    if not isinstance(tree, dict) or not isinstance(tree.get("tree"), list):
        raise LibraryError("unexpected file list from GitHub")
    return [n for n in tree["tree"] if isinstance(n, dict) and _SHA.match(str(n.get("sha") or ""))]


def _read_tree(tree: Any, prefix: str) -> dict[str, str]:
    """型號檔案路徑 → 雜湊。上游也有照片，我們不用：只有一成的型號有，圖一律自己畫（前端 faceplate/）。"""
    return {f"{prefix}{n.get('path')}": str(n["sha"]) for n in _nodes(tree)
            if n.get("type") == "blob" and str(n.get("path") or "").endswith((".yaml", ".yml"))}


def tree_sha(files: dict[str, str]) -> str:
    """一個資料夾（檔名 → 內容雜湊）在 git 裡的雜湊：跟上游的比，一樣就是整個廠牌都沒變，不用再要清單。"""
    raw = b"".join(b"100644 " + n.encode() + b"\0" + bytes.fromhex(s) for n, s in sorted(files.items(), key=lambda x: x[0].encode()))
    return hashlib.sha1(b"tree %d\0" % len(raw) + raw, usedforsecurity=False).hexdigest()


async def _list_files(commit: str, have: dict[str, str]) -> tuple[dict[str, str], int]:
    """上游的型號與卡片檔案清單（路徑 → 雜湊）與這次沒問到的廠牌數。

    GitHub 一次最多列 7 MB 或 10 萬筆，超過就截斷。整個儲存庫的清單快到上限了，所以只要 device-types 那個資料夾的；
    那一份以後也超過時，改成一個廠牌一個廠牌問，而且只問有變的（沒登入一小時只能問 60 次，問不完的下次再問）。
    卡片（module-types）只有兩千多個，一次問完；拿不到完整的清單就維持現有的，不影響型號更新。"""
    async def tree(sha: str, deep: bool = False) -> Any:
        return await _get_json(f"{_API}/git/trees/{sha}{'?recursive=1' if deep else ''}", max_bytes=MAX_TREE_BYTES)

    folders = {str(n.get("path")): str(n["sha"]) for n in _nodes(await tree(commit)) if n.get("type") == "tree"}
    root = folders.get("device-types")
    if root is None:
        raise LibraryError("GitHub lists no device-types folder")
    whole = await tree(root, deep=True)
    later = 0
    if isinstance(whole, dict) and whole.get("truncated"):
        top = await tree(root)
        if not isinstance(top, dict) or top.get("truncated"):
            raise LibraryError("GitHub returned an incomplete file list")
        mine: dict[str, dict[str, str]] = {}
        for p, s in have.items():
            if _is_module(p):
                continue
            maker, _, name = p.removeprefix("device-types/").partition("/")
            mine.setdefault(maker, {})[name] = s
        files: dict[str, str] = {}
        asked = 0
        for n in _nodes(top):
            maker = str(n.get("path") or "")
            if n.get("type") != "tree":
                continue
            old = mine.get(maker, {})
            changed = tree_sha(old) != n["sha"]
            if changed and asked < MAX_MAKERS_PER_RUN:
                asked += 1
                part = await tree(str(n["sha"]), deep=True)
                if not isinstance(part, dict) or part.get("truncated"):
                    raise LibraryError("GitHub returned an incomplete file list")
                files.update(_read_tree(part, f"device-types/{maker}/"))
                continue
            later += changed
            files.update({f"device-types/{maker}/{name}": s for name, s in old.items()})
    else:
        files = await asyncio.to_thread(_read_tree, whole, "device-types/")
    if len(files) < MIN_ENTRIES:
        raise LibraryError(f"only {len(files)} models in the file list; refusing to update from it")
    cards: dict[str, str] = {}
    if "module-types" in folders:
        part = await tree(folders["module-types"], deep=True)
        if isinstance(part, dict) and not part.get("truncated"):
            cards = _read_tree(part, _MODULES)
    if len(cards) < MIN_MODULES:
        logger.warning("device library: no complete list of module types; keeping the installed ones")
        cards = {p: s for p, s in have.items() if _is_module(p)}
    return {**files, **cards}, later


async def _hold_back(session: AsyncSession, table: _Table, rows: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """審核這次抓到的各筆：沒過的從 `rows` 拿掉（原本的不動），回傳「檔案 → 擋下的原因」。"""
    out: dict[str, dict[str, Any]] = {}
    slugs = list(rows)
    now: dict[str, dict[str, Any]] = {}
    for i in range(0, len(slugs), 1000):
        for e in (await session.execute(select(table).where(in_values(table.slug, slugs[i:i + 1000])))).scalars():
            now[e.slug] = {"blob_sha": e.blob_sha, "data": e.data or {}, "u_height": getattr(e, "u_height", None)}
    for slug in slugs:
        r = rows[slug]
        if why := review.review(r, now.get(slug)):
            del rows[slug]
            out[r["path"]] = {"sha": r["blob_sha"], "slug": slug, "manufacturer": r["manufacturer"], "model": r["model"],
                              "new": slug not in now, "reasons": why}
            logger.warning("device library: kept the installed data of %s: %s", slug, ", ".join(x["code"] for x in why))
    return out


async def _update(session: AsyncSession) -> dict[str, Any]:
    head = await _get_json(f"{_API}/commits/master", max_bytes=4 * 1024 * 1024)
    commit = str((head or {}).get("sha") or "")
    if not _SHA.match(commit):
        raise LibraryError("GitHub did not report the latest version")
    date = str((((head.get("commit") or {}).get("committer")) or {}).get("date") or "") or None
    st = await _state(session)
    held: dict[str, dict[str, Any]] = dict(st.get("held") or {})        # 審核沒過、留著原本資料的檔案
    again = bool(held) and st.get("rules") != review.mark()             # 規則改過：擋下的重新審核
    if st.get("commit") == commit and not st.get("pending") and not again:
        return {"status": "up_to_date", "commit": commit, "commit_date": date, "held": len(held)}
    if again:
        held = {}
    have = {p: (s, slug) for p, s, slug in (await session.execute(
        select(DeviceLibraryEntry.path, DeviceLibraryEntry.blob_sha, DeviceLibraryEntry.slug)
        .where(~DeviceLibraryEntry.path.startswith(extra.PREFIX, autoescape=True)))).all()}
    have |= {p: (s, slug) for p, s, slug in (await session.execute(
        select(ModuleLibraryEntry.path, ModuleLibraryEntry.blob_sha, ModuleLibraryEntry.slug))).all()}
    bad = dict(st.get("bad") or {})                      # 解析不了的檔案：同一個內容不要每週重抓
    files, later = await _list_files(commit, {**{p: s for p, (s, _slug) in have.items()}, **bad, **{p: h["sha"] for p, h in held.items()}})
    held = {p: h for p, h in held.items() if files.get(p) == h["sha"] and have.get(p, ("",))[0] != h["sha"]}
    wanted = [p for p, s in files.items() if have.get(p, ("",))[0] != s and bad.get(p) != s and p not in held]
    todo = sorted(wanted)[:MAX_FILES_PER_RUN]
    sem = asyncio.Semaphore(_CONCURRENCY)
    results = await asyncio.gather(*(_fetch_entry(sem, commit, p, files[p]) for p in todo))
    rows: dict[str, dict[str, Any]] = {}
    cards: dict[str, dict[str, Any]] = {}
    failed: list[str] = []
    for p, r in zip(todo, results, strict=True):
        if isinstance(r, dict):
            (cards if _is_module(p) else rows)[r["slug"]] = r
        elif isinstance(r, BadEntry):
            bad[p] = files[p]
            logger.warning("device library: skipped %s: %s", p, r)
        else:
            failed.append(p)
    if todo and len(failed) > len(todo) // 2:
        raise LibraryError(f"{len(failed)} of {len(todo)} downloads failed")
    for table, new in ((DeviceLibraryEntry, rows), (ModuleLibraryEntry, cards)):
        held |= await _hold_back(session, table, new)
    # 先刪上游已經沒有的，再寫入：型號檔案改名時 slug 不變，順序反了會把剛寫的刪掉
    waiting = {h["slug"] for h in held.values()}
    old = {p: slug for p, (_s, slug) in have.items() if p not in files and slug not in waiting}
    gone = [slug for p, slug in old.items() if not _is_module(p) and slug not in rows]
    gone_cards = [slug for p, slug in old.items() if _is_module(p) and slug not in cards]
    kept = 0
    if review.too_many_gone(len(gone), sum(not _is_module(p) for p in have)):
        logger.warning("device library: upstream dropped %d models at once; keeping them", len(gone))
        kept, gone = len(gone), []
    for table, slugs in ((DeviceLibraryEntry, gone), (ModuleLibraryEntry, gone_cards)):
        for i in range(0, len(slugs), 1000):
            await session.execute(delete(table).where(in_values(table.slug, slugs[i:i + 1000])))
    await _upsert(session, list(rows.values()))
    await _upsert(session, list(cards.values()), ModuleLibraryEntry)
    await _apply_extra(session)
    pending = len(wanted) - len(todo) + len(failed) + later
    await _put_state(session, commit=commit, commit_date=date, updated_at=datetime.now(UTC).isoformat(),
                     source="github", pending=pending, held=held, kept=kept, rules=review.mark(), bad={p: s for p, s in bad.items() if files.get(p) == s})
    return {"status": "updated", "commit": commit, "commit_date": date, "changed": len(rows), "removed": len(gone),
            "modules_changed": len(cards) + len(gone_cards),
            "pending": pending, "held": len(held), "kept": kept, "site_models": await sync_site_models(session)}


async def fetch_own() -> bytes:
    try:
        r = await safe_request("GET", f"https://raw.githubusercontent.com/{OWN_REPO}/main/{OWN_PATH}", timeout=60.0, max_bytes=MAX_OWN_BYTES,
                               headers={"User-Agent": "jt-ipam-device-library"})
    except Exception as exc:
        raise LibraryError(f"cannot reach GitHub: {transport_detail(exc)}") from exc
    if r.status_code != 200:
        raise LibraryError(f"HTTP {r.status_code} for {OWN_PATH}")
    return r.content


async def _own_shas(session: AsyncSession) -> dict[str, str]:
    return {s: h for s, h in (await session.execute(select(DeviceLibraryEntry.slug, DeviceLibraryEntry.blob_sha).where(
        DeviceLibraryEntry.path.startswith(extra.PREFIX, autoescape=True)))).all()}


async def _update_own(session: AsyncSession) -> dict[str, Any]:
    """jt-ipam 自己補的型號：比目前用的新才換。看不懂（檔案格式比這一版程式新）或內容不合理就整份不收。"""
    raw = await fetch_own()
    new, now = extra.revision(raw), extra.revision(await _own_raw(session))
    if new is None or new <= (now or ("", 0)):
        return {"status": "up_to_date"}
    try:
        _mark, rows = await asyncio.to_thread(_extra_rows, raw)
    except (ValueError, KeyError, UnicodeDecodeError) as exc:
        raise LibraryError(f"the jt-ipam model list needs a newer jt-ipam version ({str(exc)[:200]})") from exc
    before = await _own_shas(session)
    if bad := [r["slug"] for r in rows if review.implausible(r)]:
        raise LibraryError(f"the jt-ipam model list did not pass the automatic check: {', '.join(bad[:5])}")
    if len(rows) * 2 < len(before):
        raise LibraryError(f"only {len(rows)} models in the jt-ipam model list; keeping the installed ones")
    row = await session.get(SystemSetting, OWN_KEY)
    if row is None:
        session.add(row := SystemSetting(key=OWN_KEY, value={}))
    row.value = {"revision": ".".join(map(str, new)), "text": raw.decode()}
    await session.flush()
    await _apply_extra(session)
    after = await _own_shas(session)
    await sync_site_models(session)
    return {"status": "updated", "changed": sum(before.get(k) != v for k, v in after.items()), "removed": len(before.keys() - after.keys())}


async def check_and_update(session: AsyncSession, *, force: bool = False) -> dict[str, Any]:
    """匯入隨附的（需要時），再向 GitHub 更新。失敗只記錄，不影響已經裝好的。呼叫端負責 commit。

    `force`：使用者按「立即更新」或 CLI 指定；排程呼叫時若站台關掉自動更新就只做隨附的那一份。"""
    await _lock(session)
    now = datetime.now(UTC).isoformat()
    imported = await ensure_bundled(session)
    if not force and not (await _state(session)).get("auto_update", True):
        return {"status": "disabled", "imported": imported, "models": await _count(session)}
    # 兩個來源各自更新：一個失敗不影響另一個
    own: dict[str, Any] = {"status": "error"}
    try:
        async with session.begin_nested():
            own = await _update_own(session)
        await _put_state(session, own_error=None)
    except LibraryError as exc:
        own["error"] = str(exc)[:500]
        logger.warning("device library: %s", exc)
        await _put_state(session, own_error=own["error"])
    try:
        async with session.begin_nested():
            out = await _update(session)
    except LibraryError as exc:
        await _put_state(session, checked_at=now, error=str(exc)[:500])
        return {"status": "error", "error": str(exc)[:500], "imported": imported, "own": own, "models": await _count(session)}
    await _put_state(session, checked_at=now, last_ok_at=now, error=None)
    if own["status"] == "updated":
        out = {**out, "status": "updated", "changed": out.get("changed", 0) + own["changed"], "removed": out.get("removed", 0) + own["removed"]}
    return {**out, "imported": imported, "own": own, "models": await _count(session)}


def components_of(d: dict[str, Any], name: str, u_height: float) -> dict[str, Any]:
    """連接埠、電源、插座，加上畫圖用的外形、插槽與刀鋒槽數（有才給）。"""
    if not d.get("shape") and device_shape.boxed(name, u_height, d):
        d = {**d, "shape": "box"}
    if d.get("bays"):
        d = {**d, "bays": device_bays.parse(d["bays"])}          # 舊資料只有名稱
    return {**{k: d.get(k) or [] for k in ("ports", "power", "outlets")}, **{k: d[k] for k in ("shape", "bays", "blades", "watts", "watts_from") if d.get(k)}}


def planning_watts(d: dict[str, Any]) -> tuple[int | None, str | None]:
    """整台的規劃用電，回 (瓦數, 來源)。來源 `spec` 是原廠寫的最大耗電；`psu` 是用電源額定估的。

    估法：一顆就是它的額定；兩顆以上當作一半備援（2 顆算 1 顆、6 顆算 3 顆）；額定不同時取最大的（其中一路是備援輸入）。
    排插、UPS 的額定是供電能力不是耗電，不估。
    """
    if d.get("watts"):
        return int(d["watts"]), "spec"
    rated = [int(p["max_w"]) for p in d.get("power") or [] if p.get("max_w")]
    if not rated or d.get("outlets"):
        return None, None
    return (max(rated) if len(set(rated)) > 1 else rated[0] * ((len(rated) + 1) // 2)), "psu"


def _spec(e: Any) -> dict[str, Any]:
    """型號庫的一筆 → device_models 的規格欄位。"""
    d = e.data or {}
    w, (watts, source) = d.get("weight_kg"), planning_watts(d)
    return {"part_number": e.part_number, "u_height": Decimal(str(e.u_height)), "full_depth": d.get("full_depth"),
            "airflow": d.get("airflow"), "weight_kg": Decimal(str(w)) if w is not None else None,
            "planning_w": watts,
            "components": components_of({**d, "watts": watts, "watts_from": source}, f"{e.manufacturer} {e.model}", float(e.u_height))}


async def sync_site_models(session: AsyncSession) -> int:
    """站台使用中的型號跟著型號庫更新規格（被人改過的不動，只補上缺的插槽資料）。只改型號本身，不動已經套用過的裝置。"""
    n = 0
    for m, bays in (await session.execute(
            select(DeviceModel, DeviceLibraryEntry.data["bays"]).join(DeviceLibraryEntry, DeviceLibraryEntry.slug == DeviceModel.library_slug)
            .where(DeviceModel.customized.is_(True)))).all():
        mine = (m.components or {}).get("bays")
        if bays and (not mine or any(isinstance(b, str) for b in mine)):       # 畫面上改不到插槽，不會蓋掉使用者填的
            m.components = {**(m.components or {}), "bays": bays}
            n += 1
        elif new := [b for b in bays or [] if b.get("kind") == "mb" and not any(x.get("key") == b["key"] for x in mine)]:
            m.components = {**(m.components or {}), "bays": [*mine, *new]}     # 主機板的開口是後來才有的
            n += 1
    for m, e in (await session.execute(
            select(DeviceModel, DeviceLibraryEntry).join(DeviceLibraryEntry, DeviceLibraryEntry.slug == DeviceModel.library_slug)
            .where(DeviceModel.customized.is_(False)))).all():
        changed = {k: v for k, v in _spec(e).items() if getattr(m, k) != v}
        if m.planning_w is not None and m.planning_w != (m.components or {}).get("watts"):
            changed.pop("planning_w", None)            # 站台自己填的規劃用電，不要蓋掉
        for k, v in changed.items():
            setattr(m, k, v)
        n += bool(changed)
    await session.flush()
    return n


async def set_auto_update(session: AsyncSession, enabled: bool) -> None:
    await _put_state(session, auto_update=bool(enabled))


async def status(session: AsyncSession) -> dict[str, Any]:
    st = await _state(session)
    own = extra.revision(await _own_raw(session))
    makers, models = (await session.execute(select(
        func.count(func.distinct(DeviceLibraryEntry.manufacturer)), func.count()))).one()
    return {"installed": bool(models), "models": int(models), "manufacturers": int(makers), "modules": await _count(session, ModuleLibraryEntry),
            "commit": st.get("commit") if models else None, "commit_date": st.get("commit_date") if models else None,
            "extra": int(await session.scalar(select(func.count()).select_from(DeviceLibraryEntry).where(
                DeviceLibraryEntry.path.startswith(extra.PREFIX, autoescape=True))) or 0),
            "auto_update": bool(st.get("auto_update", True)), "pending": int(st.get("pending") or 0),
            "held": [{k: h.get(k) for k in ("slug", "manufacturer", "model", "new", "reasons")}
                     for _p, h in sorted((st.get("held") or {}).items())[:MAX_HELD_LISTED]],
            "held_count": len(st.get("held") or {}), "kept": int(st.get("kept") or 0),
            **{k: st.get(k) for k in ("checked_at", "last_ok_at", "updated_at", "error")},
            "own_date": own[0] if own else None, "own_error": st.get("own_error"),
            "own_url": OWN_URL, "own_repo": OWN_REPO, "project_url": PROJECT_URL, "license": LICENSE}
