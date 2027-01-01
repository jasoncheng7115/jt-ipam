"""裝置型號：型號庫查詢與更新、站台的型號、套用到裝置。

權限：查詢任何登入帳號都可以（型號是公開的產品規格）；站台的型號有沒有被哪些裝置使用，只數看得到的裝置。
新增、修改型號要裝置的萬用寫入權；從型號庫選用只要改得了任一台裝置；套用要那台裝置的寫入權，
連接埠與電源照既有規則只有管理員能加。更新型號庫與自動更新開關只有管理員。
"""
from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import CurrentUser, require_admin, require_object_perm
from app.api.v1.write_guards import can_write, require_create
from app.core.audit import append_audit
from app.core.db import get_session
from app.core.sqlin import in_values
from app.core.ui_error import detail_of, ui_detail
from app.models.address import IPAddress
from app.models.device import Device
from app.models.device_model import DeviceLibraryEntry, DeviceModel
from app.schemas.base import StrictModel
from app.schemas.device import _VALID_TYPES
from app.services import device_bays
from app.services import device_library as lib
from app.services import device_models as svc
from app.services.permission import has_any_write, visible_ids, visible_ip_ids
from app.services.rack import RackPlacementError

router = APIRouter(prefix="/device-models", tags=["device-models"])
device_router = APIRouter(prefix="/devices", tags=["device-models"])
Session = Annotated[AsyncSession, Depends(get_session)]
Side = Literal["front", "rear"]
_IMG_MEDIA = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}


async def _audit(session: AsyncSession, user: Any, request: Request, *, action: str, object_id: Any,
                 diff: dict[str, Any], object_type: str = "device_model") -> None:
    await append_audit(
        session, actor_user_id=str(user.id), actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"), object_type=object_type,
        object_id=str(object_id) if object_id else None, action=action, diff=diff,
        request_id=getattr(request.state, "request_id", None))


def _http(exc: Exception) -> HTTPException:
    return HTTPException(getattr(exc, "status", 409), detail=detail_of(exc, "device_model_error"))


class PortSpec(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=255)]
    type: Literal["network", "console", "front", "rear", "power"] = "network"
    media: Annotated[str | None, Field(max_length=64)] = None
    label: Annotated[str | None, Field(max_length=128)] = None
    rear: Annotated[str | None, Field(max_length=255)] = None


class PowerSpec(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=64)]
    media: Annotated[str | None, Field(max_length=64)] = None
    label: Annotated[str | None, Field(max_length=128)] = None
    max_w: Annotated[int | None, Field(ge=0, le=1_000_000)] = None


class BaySpec(StrictModel):
    """一個插槽。`key` 是這個型號裡不重複的代號（沒給就依名稱產生），`position` 是名稱範本 `{module}` 要填的值。"""
    key: Annotated[str | None, Field(min_length=1, max_length=32, pattern=r"^[a-z0-9-]+$")] = None
    name: Annotated[str, Field(min_length=1, max_length=64)]
    kind: Literal["pcie", "ocp", "boss", "uplink", "od", "fd", "mb", "psu", "other"] | None = None          # 沒給就依名稱判斷
    position: Annotated[str | None, Field(max_length=32)] = None
    side: Literal["front", "rear"] | None = None
    height: Literal["fh", "lp"] | None = None


class Components(StrictModel):
    ports: Annotated[list[PortSpec], Field(max_length=1000)] = []
    power: Annotated[list[PowerSpec], Field(max_length=64)] = []
    outlets: Annotated[list[PowerSpec], Field(max_length=200)] = []
    # 外形代號（攝影機、基地台……）、插槽（只給名稱時自動判斷代號與種類）、刀鋒槽數
    shape: Annotated[str | None, Field(max_length=24, pattern=r"^[a-z0-9-]+$")] = None
    bays: Annotated[list[Annotated[str, Field(min_length=1, max_length=64)] | BaySpec] | None, Field(max_length=1000)] = None
    blades: Annotated[int | None, Field(ge=0, le=1000)] = None


def _stored(c: Components) -> dict[str, Any]:
    out = c.model_dump(exclude_none=True)
    if "bays" in out:
        out["bays"] = device_bays.parse(out["bays"])
    return out


class ModelWrite(StrictModel):
    manufacturer: Annotated[str, Field(min_length=1, max_length=128)]
    model: Annotated[str, Field(min_length=1, max_length=255)]
    part_number: Annotated[str | None, Field(max_length=128)] = None
    device_type: str | None = None
    u_height: Annotated[float, Field(ge=0, le=99, multiple_of=0.5)] = 1
    full_depth: bool | None = None
    airflow: Annotated[str | None, Field(max_length=32)] = None
    weight_kg: Annotated[float | None, Field(ge=0, le=99999)] = None
    planning_w: Annotated[int | None, Field(ge=0, le=1_000_000)] = None
    components: Components = Components()
    notes: Annotated[str | None, Field(max_length=2000)] = None


class ModelPatch(StrictModel):
    manufacturer: Annotated[str | None, Field(min_length=1, max_length=128)] = None
    model: Annotated[str | None, Field(min_length=1, max_length=255)] = None
    part_number: Annotated[str | None, Field(max_length=128)] = None
    device_type: str | None = None
    u_height: Annotated[float | None, Field(ge=0, le=99, multiple_of=0.5)] = None
    full_depth: bool | None = None
    airflow: Annotated[str | None, Field(max_length=32)] = None
    weight_kg: Annotated[float | None, Field(ge=0, le=99999)] = None
    planning_w: Annotated[int | None, Field(ge=0, le=1_000_000)] = None
    components: Components | None = None
    notes: Annotated[str | None, Field(max_length=2000)] = None


#: 改了這些就不再跟著型號庫更新；規劃用電自己填了就用自己的（其他規格照樣更新）；類型、備註是站台自己的資料
_SPEC_FIELDS = {"manufacturer", "model", "part_number", "u_height", "full_depth", "airflow", "weight_kg", "components"}


def _check_type(v: str | None) -> None:
    if v is not None and v not in _VALID_TYPES:
        raise HTTPException(422, detail=ui_detail("device_model_type_invalid", f"unknown device type {v}", type=v))


def _view(m: DeviceModel, used: int = 0) -> dict[str, Any]:
    c = m.components or {}
    return {
        "id": str(m.id), "manufacturer": m.manufacturer, "model": m.model, "part_number": m.part_number,
        "library_slug": m.library_slug, "customized": m.customized, "device_type": m.device_type,
        "u_height": float(m.u_height), "full_depth": m.full_depth, "airflow": m.airflow,
        "weight_kg": float(m.weight_kg) if m.weight_kg is not None else None, "planning_w": m.planning_w,
        "components": lib.components_of({**c, "weight_kg": m.weight_kg}, f"{m.manufacturer} {m.model}", float(m.u_height)),
        "has_front_image": svc.image_path(m, "front") is not None, "has_rear_image": svc.image_path(m, "rear") is not None,
        "notes": m.notes, "device_count": used, "updated_at": m.updated_at.isoformat() if m.updated_at else None,
    }


async def _get(session: AsyncSession, model_id: uuid.UUID) -> DeviceModel:
    m = await session.get(DeviceModel, model_id)
    if m is None:
        raise HTTPException(404, detail=ui_detail("device_model_not_found", "Device model not found"))
    return m


async def _counts(session: AsyncSession, user: Any, ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    vis = await visible_ids(session, user=user, object_type="device")
    q = select(Device.device_model_id, func.count()).where(in_values(Device.device_model_id, ids))
    if vis is not None:
        q = q.where(in_values(Device.id, vis))
    return {k: int(n) for k, n in (await session.execute(q.group_by(Device.device_model_id))).all() if k}


# ───────────────────────── 型號庫 ─────────────────────────

@router.get("/library")
async def search_library(
    _user: CurrentUser, session: Session, q: Annotated[str, Query(max_length=100)] = "",
    manufacturer: Annotated[str | None, Query(max_length=128)] = None,
    u_height: Annotated[float | None, Query(ge=0, le=99)] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1, limit: Annotated[int, Query(ge=1, le=100)] = 30,
    sort: Literal["manufacturer", "model", "u_height", "ports", "power"] | None = None, desc: bool = False, full: bool = False,
) -> dict[str, Any]:
    """瀏覽或搜尋型號庫（例：`cisco 9300-48p`、`fg-60f`）。`model_id` 是站台已經加入的那一筆；`full` 連埠與插槽的完整規格一起回（縮圖用）。"""
    rows, total = await svc.search_library(session, q, manufacturer=manufacturer, u_height=u_height,
                                           limit=limit, offset=(page - 1) * limit, sort=sort, desc=desc)
    have = {slug: str(i) for slug, i in (await session.execute(
        select(DeviceModel.library_slug, DeviceModel.id).where(in_values(DeviceModel.library_slug, [e.slug for e in rows])))).all()}
    return {"items": [{**svc.library_view(e, full=full), "model_id": have.get(e.slug)} for e in rows],
            "total": total, "page": page, "limit": limit}


@router.get("/library/manufacturers")
async def library_manufacturers(_user: CurrentUser, session: Session) -> dict[str, Any]:
    return {"items": await svc.library_manufacturers(session)}


@router.get("/library/status")
async def library_status(_user: CurrentUser, session: Session) -> dict[str, Any]:
    return await lib.status(session)


@router.get("/library/entry/{slug}")
async def library_entry(slug: str, _user: CurrentUser, session: Session) -> dict[str, Any]:
    e = await session.get(DeviceLibraryEntry, slug)
    if e is None:
        raise HTTPException(404, detail=ui_detail("device_model_not_in_library", "Not in the device library"))
    return svc.library_view(e, full=True)


@router.post("/library/update", dependencies=[Depends(require_admin)])
async def update_library(user: CurrentUser, request: Request, session: Session) -> dict[str, Any]:
    """立即檢查更新：只下載有變動的型號。"""
    from datetime import UTC, datetime

    from app.services.background_tasks import record_finished_task
    started = datetime.now(UTC)
    out = await lib.check_and_update(session, force=True)
    await _audit(session, user, request, action="update", object_id=None, object_type="system",
                 diff={"target": "device_library_update", "result": out})
    await session.commit()
    await record_finished_task(session, kind="device_library.refresh", ok=out["status"] != "error",
                               actor_user_id=user.id, started_at=started, error=out.get("error"),
                               summary={k: out.get(k) for k in ("status", "models", "changed", "removed", "pending")})
    return {"result": out, "status": await lib.status(session)}


class LibrarySettings(StrictModel):
    auto_update: bool


@router.put("/library/settings", dependencies=[Depends(require_admin)])
async def library_settings(payload: LibrarySettings, user: CurrentUser, request: Request, session: Session) -> dict[str, Any]:
    await lib.set_auto_update(session, payload.auto_update)
    await _audit(session, user, request, action="update", object_id=None, object_type="system_setting",
                 diff={"setting": "device_library_auto_update", "enabled": payload.auto_update})
    await session.commit()
    return await lib.status(session)


# ───────────────────────── 站台的型號 ─────────────────────────

@router.get("")
async def list_models(user: CurrentUser, session: Session, q: Annotated[str, Query(max_length=100)] = "",
                      page: Annotated[int, Query(ge=1, le=10_000)] = 1,
                      page_size: Annotated[int, Query(ge=1, le=500)] = 100) -> dict[str, Any]:
    stmt = select(DeviceModel)
    for w in q.split()[:8]:
        stmt = stmt.where(or_(*(c.icontains(w, autoescape=True) for c in (
            DeviceModel.manufacturer, DeviceModel.model, DeviceModel.part_number))))
    total = int(await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = list((await session.execute(stmt.order_by(func.lower(DeviceModel.manufacturer), func.lower(DeviceModel.model))
                                       .offset((page - 1) * page_size).limit(page_size))).scalars())
    used = await _counts(session, user, [m.id for m in rows])
    return {"items": [_view(m, used.get(m.id, 0)) for m in rows], "total": total, "page": page, "page_size": page_size}


@router.post("", status_code=201)
async def create_model(payload: ModelWrite, user: CurrentUser, request: Request, session: Session) -> dict[str, Any]:
    await require_create(session, user, "device", wildcard_only=True)
    _check_type(payload.device_type)
    m = DeviceModel(**payload.model_dump(exclude={"components"}), components=_stored(payload.components))
    session.add(m)
    await _flush(session, m.manufacturer, m.model)
    await _audit(session, user, request, action="create", object_id=m.id, diff={"after": payload.model_dump(mode="json")})
    await session.commit()
    await session.refresh(m)
    return _view(m)


async def _flush(session: AsyncSession, maker: str, model: str) -> None:
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409, detail=ui_detail(
            "device_model_exists", f"{maker} {model} already exists", name=f"{maker} {model}")) from exc


class FromLibrary(StrictModel):
    slug: Annotated[str, Field(min_length=1, max_length=120)]


@router.post("/from-library")
async def from_library(payload: FromLibrary, user: CurrentUser, request: Request, session: Session) -> dict[str, Any]:
    """選用型號庫的一個型號；站台已經有就回現有的那一筆。"""
    if not await has_any_write(session, user=user):
        raise HTTPException(403, detail=ui_detail("device_write_required", "Write permission on a device is required"))
    try:
        m = await svc.use_library_entry(session, payload.slug)
    except svc.ModelError as exc:
        raise _http(exc) from exc
    await _audit(session, user, request, action="create", object_id=m.id, diff={"from_library": payload.slug})
    await session.commit()
    await session.refresh(m)
    return _view(m)


@router.get("/suggestions")
async def suggestions(user: CurrentUser, session: Session) -> dict[str, Any]:
    """還沒連型號、但對得到型號庫的裝置（只列自己改得了的）。`match`：exact＝型號或料號完全相同，similar＝只有型號尾段相同。"""
    vis = await visible_ids(session, user=user, object_type="device", required="write")
    return {"items": await svc.suggest(session, None if vis is None else set(vis))}


@router.get("/detect")
async def detect_model(user: CurrentUser, session: Session, device_id: uuid.UUID | None = None, ip_id: uuid.UUID | None = None,
                       vendor: Annotated[str | None, Query(max_length=200)] = None,
                       model: Annotated[str | None, Query(max_length=200)] = None) -> dict[str, Any]:
    """找出一台設備的型號：看 OCS、LibreNMS、SNMP 對它回報了什麼，再對型號庫。只查不寫。

    `device_id`：既有裝置（要改得了它）；`ip_id`：新裝置選好的主要 IP（要看得到它）；`vendor`、`model`：表單上已填的。
    `items` 是對到的型號，`seen` 是各來源的原文（對不到時讓人知道看到了什麼）。
    """
    dev = None
    ids = {ip_id} if ip_id else set()
    if device_id is not None:
        dev = await session.get(Device, device_id)
        if dev is None or not await can_write(session, user, "device", device_id):
            raise HTTPException(404, detail="Device not found")
        ids |= set((await session.execute(select(IPAddress.id).where(IPAddress.device_id == device_id).limit(50))).scalars())
        ids |= {dev.primary_ip_id} if dev.primary_ip_id else set()
    return await svc.detect(session, dev, await visible_ip_ids(session, user, ids), vendor=vendor, model=model)


class SuggestionItem(StrictModel):
    device_id: uuid.UUID
    slug: Annotated[str, Field(min_length=1, max_length=120)]


class ApplySuggestions(StrictModel):
    items: Annotated[list[SuggestionItem], Field(min_length=1, max_length=500)]


@router.post("/suggestions/apply")
async def apply_suggestions(payload: ApplySuggestions, user: CurrentUser, request: Request, session: Session) -> dict[str, Any]:
    """一次替多台裝置連上型號：補空著的 U 數與廠牌型號，不加連接埠與電源。單台失敗不影響其他台。"""
    done, errors = 0, []
    for it in payload.items:
        dev = await session.get(Device, it.device_id)
        if dev is None or not await can_write(session, user, "device", it.device_id):
            errors.append({"device_id": str(it.device_id), "device": None, "code": "not_found", "params": {}})
            continue
        name = dev.name
        try:
            async with session.begin_nested():
                m = await svc.use_library_entry(session, it.slug)
                plan = await svc.apply_model(session, dev, m, ports=False, power=False)
            await _audit(session, user, request, action="update", object_id=dev.id, object_type="device",
                         diff={"device_model": f"{m.manufacturer} {m.model}", "fields": plan["fields"]})
            done += 1
        except (svc.ModelError, RackPlacementError) as exc:
            errors.append({"device_id": str(it.device_id), "device": name,
                           "code": exc.code, "params": exc.params})
    await session.commit()
    return {"applied": done, "errors": errors}


@router.get("/by-ids")
async def models_by_ids(user: CurrentUser, session: Session,
                        ids: Annotated[list[uuid.UUID], Query(min_length=1, max_length=100)]) -> dict[str, Any]:
    """一次讀多個型號（一整排機櫃的設備圖）。已經刪掉的不列。"""
    rows = list((await session.execute(select(DeviceModel).where(in_values(DeviceModel.id, set(ids))))).scalars())
    used = await _counts(session, user, [m.id for m in rows])
    return {"items": [_view(m, used.get(m.id, 0)) for m in rows]}


@router.get("/{model_id}")
async def get_model(model_id: uuid.UUID, user: CurrentUser, session: Session) -> dict[str, Any]:
    m = await _get(session, model_id)
    return _view(m, (await _counts(session, user, [m.id])).get(m.id, 0))


@router.patch("/{model_id}")
async def update_model(model_id: uuid.UUID, payload: ModelPatch, user: CurrentUser, request: Request, session: Session) -> dict[str, Any]:
    await require_create(session, user, "device", wildcard_only=True)
    m = await _get(session, model_id)
    changes = payload.model_dump(exclude_unset=True, exclude={"components"})
    if payload.components is not None:
        # 沒送外形與插槽的呼叫端（只改連接埠）：照舊留著，不要清掉
        kept = {k: v for k, v in (m.components or {}).items()
                if k in ("watts", "watts_from") or (k in ("shape", "bays", "blades") and k not in payload.components.model_fields_set)}
        changes["components"] = {**kept, **_stored(payload.components)}
    for f in ("manufacturer", "model", "u_height"):
        if f in changes and changes[f] is None:
            raise HTTPException(422, detail=ui_detail("field_required", f"{f} is required", field=f))
    _check_type(changes.get("device_type"))
    now = _view(m)
    changed = {k: v for k, v in changes.items() if now.get(k) != v}
    for k, v in changed.items():
        setattr(m, k, v)
    if m.library_slug and changed.keys() & _SPEC_FIELDS:
        m.customized = True
    await _flush(session, m.manufacturer, m.model)
    await _audit(session, user, request, action="update", object_id=m.id, diff={"changes": sorted(changed)})
    await session.commit()
    await session.refresh(m)
    return _view(m, (await _counts(session, user, [m.id])).get(m.id, 0))


@router.post("/{model_id}/reset")
async def reset_model(model_id: uuid.UUID, user: CurrentUser, request: Request, session: Session) -> dict[str, Any]:
    """改回型號庫的規格，之後繼續跟著更新。"""
    await require_create(session, user, "device", wildcard_only=True)
    m = await _get(session, model_id)
    e = await session.get(DeviceLibraryEntry, m.library_slug) if m.library_slug else None
    if e is None:
        raise HTTPException(409, detail=ui_detail("device_model_not_in_library", "Not in the device library"))
    m.customized = False
    m.manufacturer, m.model = e.manufacturer, e.model
    spec = lib._spec(e)
    if m.planning_w is not None and m.planning_w != (m.components or {}).get("watts"):
        spec.pop("planning_w")                                              # 站台自己填的規劃用電留著
    for k, v in spec.items():
        setattr(m, k, v)
    await _flush(session, m.manufacturer, m.model)
    await _audit(session, user, request, action="update", object_id=m.id, diff={"reset_to_library": m.library_slug})
    await session.commit()
    await session.refresh(m)
    return _view(m, (await _counts(session, user, [m.id])).get(m.id, 0))


@router.delete("/{model_id}", status_code=204)
async def delete_model(model_id: uuid.UUID, user: CurrentUser, request: Request, session: Session) -> None:
    await require_create(session, user, "device", wildcard_only=True)
    m = await _get(session, model_id)
    n = int(await session.scalar(select(func.count()).select_from(Device).where(Device.device_model_id == model_id)) or 0)
    if n:
        raise HTTPException(409, detail=ui_detail("device_model_in_use", f"used by {n} devices", count=n))
    for side in ("front", "rear"):
        await svc.delete_image(m, side)
    await _audit(session, user, request, action="delete", object_id=m.id, diff={"before": {"name": f"{m.manufacturer} {m.model}"}})
    await session.delete(m)
    await session.commit()


@router.get("/{model_id}/image/{side}")
async def get_image(model_id: uuid.UUID, side: Side, _user: CurrentUser, session: Session) -> FileResponse:
    p = svc.image_path(await _get(session, model_id), side)
    if p is None:
        raise HTTPException(404, detail="No picture")
    return FileResponse(p, media_type=_IMG_MEDIA.get(p.suffix, "application/octet-stream"),
                        headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"})


@router.post("/{model_id}/image/{side}")
async def put_image(model_id: uuid.UUID, side: Side, user: CurrentUser, request: Request, session: Session,
                    file: Annotated[UploadFile, File()]) -> dict[str, Any]:
    await require_create(session, user, "device", wildcard_only=True)
    m = await _get(session, model_id)
    data = await file.read(svc.MAX_IMAGE_BYTES + 1)
    try:
        await svc.save_image(m, side, data)
    except svc.ModelError as exc:
        raise _http(exc) from exc
    await _audit(session, user, request, action="update", object_id=m.id, diff={"image": side, "bytes": len(data)})
    await session.commit()
    await session.refresh(m)
    return _view(m)


@router.delete("/{model_id}/image/{side}", status_code=204)
async def remove_image(model_id: uuid.UUID, side: Side, user: CurrentUser, request: Request, session: Session) -> None:
    await require_create(session, user, "device", wildcard_only=True)
    m = await _get(session, model_id)
    await svc.delete_image(m, side)
    await _audit(session, user, request, action="update", object_id=m.id, diff={"image_removed": side})
    await session.commit()


# ───────────────────────── 套用到一台裝置 ─────────────────────────

class ApplyModel(StrictModel):
    device_model_id: uuid.UUID
    #: 不給＝只補空的；true＝改成型號的值；false＝不動
    set_u: bool | None = None
    set_names: bool | None = None
    #: 不給＝這台還沒有網路埠時才加
    ports: bool | None = None
    power: bool = True
    #: 電源埠只加前幾個；不給＝全部（規格沒列電源時，數量是電源插槽數）
    power_count: Annotated[int | None, Field(ge=0, le=64)] = None
    dry_run: bool = False


@device_router.post("/{device_id}/apply-model",
                    dependencies=[Depends(require_object_perm("device", "write", path_param="device_id"))])
async def apply_to_device(device_id: uuid.UUID, payload: ApplyModel, user: CurrentUser, request: Request, session: Session) -> dict[str, Any]:
    """把型號套到裝置：補 U 數、廠牌型號、連接埠與電源。`dry_run` 只回會做什麼。"""
    dev = await session.get(Device, device_id)
    if dev is None:
        raise HTTPException(404, detail="Device not found")
    m = await _get(session, payload.device_model_id)
    comp = payload.ports, payload.power
    if not user.is_admin:            # 連接埠與電源的新增本來就只有管理員能做
        comp = False, False
    try:
        plan = await svc.apply_model(session, dev, m, set_u=payload.set_u, set_names=payload.set_names,
                                     ports=comp[0], power=comp[1], power_count=payload.power_count, dry_run=payload.dry_run)
    except (svc.ModelError, RackPlacementError) as exc:
        await session.rollback()
        raise _http(exc) from exc
    plan["components_need_admin"] = not user.is_admin
    if not payload.dry_run:
        await _audit(session, user, request, action="update", object_id=dev.id, object_type="device",
                     diff={"device_model": f"{m.manufacturer} {m.model}", "fields": plan["fields"],
                           "ports_added": len(plan["ports"]), "power_added": len(plan["power"])})
        await session.commit()
    return plan
