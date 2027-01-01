"""Virtualization + Proxmox endpoints。"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import Field, HttpUrl, field_validator
from sqlalchemy import String, func, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import CurrentUser, VirtScope, require_admin, virt_scope
from app.core.audit import append_audit
from app.core.db import get_session
from app.core.sqlin import in_values
from app.core.ui_error import detail_of
from app.models.virt import (
    ProxmoxInstance,
    VirtCluster,
    VirtualMachine,
    VMInterface,
)
from app.schemas.base import Paginated, StrictModel
from app.services import proxmox as proxmox_service
from app.services.permission import has_global_read, visible_ip_ids

router = APIRouter(prefix="/virt", tags=["virtualization"], dependencies=[Depends(virt_scope)])


class ClusterRead(StrictModel):
    id: uuid.UUID
    name: str
    type: str
    is_standalone: bool = False
    description: str | None
    customer_id: uuid.UUID | None = None       # 所屬單位
    customer_name: str | None = None            # 單位名稱（清單顯示用）


class ClusterWrite(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=128)]
    type: str = "proxmox"
    description: Annotated[str | None, Field(max_length=1024)] = None
    customer_id: uuid.UUID | None = None


class ClusterUpdate(StrictModel):
    name: Annotated[str | None, Field(min_length=1, max_length=128)] = None
    description: Annotated[str | None, Field(max_length=1024)] = None
    customer_id: uuid.UUID | None = None


class VMRead(StrictModel):
    id: uuid.UUID
    cluster_id: uuid.UUID
    legacy_vmid: int | None
    name: str
    node: str | None = None
    kind: str | None = None
    status: str
    vcpus: int | None
    memory_mb: int | None
    disk_gb: int | None
    primary_ip_id: uuid.UUID | None
    is_template: bool
    # 客體作業系統（Hyper-V 的 KVP、SCVMM；0222）
    os_name: str | None = None
    # CubeCOS／OpenStack 的 project 名稱（同步時寫在說明「project: <名稱>」；其他平台是 null）
    project: str | None = None
    # 從 VMInterface 帶上來（list_vms 批次填）
    ips: list[str] = []
    macs: list[str] = []
    bridges: list[str] = []
    # IP 字串 → IPAM 裡那筆位址的 id，讓清單上的 IP 可以直接點過去。
    # **重疊網段下同一個位址字串會有多筆**（本專案的設計），分不出是哪一筆時
    # 就不放進來 —— 給錯的連結比沒有連結更糟，因為使用者會信它。
    ip_links: dict[str, str] = {}
    # 平台沒回報 IP（Hyper-V 沒裝整合服務、PVE 沒 guest agent），但同步時用網卡 MAC 比對到 IPAM 既有位址
    # （primary_ip_id）→ 放這裡，畫面標「MAC 比對」，不和平台回報的 ips 混在一起（2026-10-21）
    ips_by_mac: list[str] = []


class VMInterfaceRead(StrictModel):
    id: uuid.UUID
    vm_id: uuid.UUID
    name: str
    mac: str | None
    primary_ip: str | None
    bridge: str | None

    @field_validator("primary_ip", "mac", mode="before")
    @classmethod
    def _coerce_inet(cls, v: object) -> str | None:
        # INET/MACADDR 欄位 asyncpg 回 IPv4Address/物件；model_validate(ORM) 時會 Pydantic 500
        return None if v is None else str(v)


def _host_name(url: str) -> str:
    """API 網址主機名稱的第一段（pve-a.example.net → pve-a；IP 就是整個 IP）。"""
    from urllib.parse import urlsplit
    host = urlsplit(url).hostname or url
    return host if host.replace(".", "").isdigit() else host.split(".")[0]


class ProxmoxInstanceCreate(StrictModel):
    #: 顯示名稱（0228）；留空＝API 網址主機名稱的第一段
    name: Annotated[str | None, Field(max_length=128)] = None
    cluster_id: uuid.UUID | None = None   # 留空 → 同步時以 PVE 叢集名稱自動建立/指派
    api_url: HttpUrl
    extra_api_urls: list[HttpUrl] = []
    auth_username: Annotated[str, Field(min_length=1, max_length=128)]
    auth_token_id: Annotated[str, Field(min_length=1, max_length=64)]
    token_secret: Annotated[str, Field(min_length=8, max_length=512)]
    verify_tls: bool = False
    enabled: bool = True
    sync_interval_seconds: Annotated[int, Field(ge=60, le=86400)] = 600
    scope_subnet_ids: list[str] | None = None
    # 信任虛擬化回報的 IP：IPAM 沒有時自動建立（預設關閉；風險見模型註解）
    auto_create_ips: bool | None = None


class ProxmoxInstanceUpdate(StrictModel):
    name: Annotated[str | None, Field(max_length=128)] = None
    api_url: HttpUrl | None = None
    extra_api_urls: list[HttpUrl] | None = None
    auth_username: Annotated[str | None, Field(min_length=1, max_length=128)] = None
    auth_token_id: Annotated[str | None, Field(min_length=1, max_length=64)] = None
    token_secret: Annotated[str | None, Field(min_length=8, max_length=512)] = None
    verify_tls: bool | None = None
    enabled: bool | None = None
    sync_interval_seconds: Annotated[int | None, Field(ge=60, le=86400)] = None
    scope_subnet_ids: list[str] | None = None
    # 信任虛擬化回報的 IP：IPAM 沒有時自動建立（預設關閉；風險見模型註解）
    auto_create_ips: bool | None = None


class ProxmoxInstanceRead(StrictModel):
    id: uuid.UUID
    name: str | None = None
    cluster_id: uuid.UUID | None = None
    api_url: str
    extra_api_urls: list[str] = []
    auth_username: str
    auth_token_id: str
    verify_tls: bool = False
    enabled: bool
    sync_interval_seconds: int
    scope_subnet_ids: list[str] | None = None
    # 信任虛擬化回報的 IP：IPAM 沒有時自動建立（預設關閉；風險見模型註解）
    auto_create_ips: bool | None = None
    last_sync_at: Any
    last_error: str | None

    @field_validator("extra_api_urls", mode="before")
    @classmethod
    def _split_urls(cls, v: Any) -> list[str]:
        if v is None:
            return []
        if isinstance(v, list):
            return v
        return [s.strip() for s in str(v).replace(",", "\n").splitlines() if s.strip()]


# ─────────────────── Clusters ───────────────────


@router.get("/clusters", response_model=Paginated[ClusterRead])
async def list_clusters(
    _user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    scope: VirtScope,
    page: int = Query(1, ge=1, le=10_000), page_size: int = Query(50, ge=1, le=500),
) -> Paginated[ClusterRead]:
    cond = true() if scope is None else in_values(VirtCluster.id, scope)
    rows = list((await session.execute(
        select(VirtCluster).where(cond).order_by(VirtCluster.name)
        .offset((page - 1) * page_size).limit(page_size)
    )).scalars().all())
    total = int(await session.scalar(select(func.count()).select_from(VirtCluster).where(cond)) or 0)
    cust_names: dict[Any, str] = {}
    cust_ids = [r.customer_id for r in rows if r.customer_id]
    if cust_ids:
        from app.models.customer import Customer
        cust_names = dict((await session.execute(  # type: ignore[arg-type]
            select(Customer.id, Customer.name).where(Customer.id.in_(cust_ids))  # bounded: customers on one page
        )).all())
    items = []
    for r in rows:
        m = ClusterRead.model_validate(r)
        m.customer_name = cust_names.get(r.customer_id) if r.customer_id else None
        items.append(m)
    return Paginated[ClusterRead](
        items=items, total=total, page=page, page_size=page_size,
    )


@router.post("/clusters", response_model=ClusterRead, status_code=201,
             dependencies=[Depends(require_admin)])
async def create_cluster(
    payload: ClusterWrite, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ClusterRead:
    obj = VirtCluster(**payload.model_dump())
    session.add(obj)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise HTTPException(409, detail="Cluster name conflict") from exc
    await append_audit(
        session,
        actor_user_id=str(user.id),
        actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"),
        object_type="virt_cluster", object_id=str(obj.id), action="create",
        diff=payload.model_dump(mode="json"),
        request_id=getattr(request.state, "request_id", None),
    )
    await session.commit()
    await session.refresh(obj)
    return ClusterRead.model_validate(obj)


@router.patch("/clusters/{cluster_id}", response_model=ClusterRead,
              dependencies=[Depends(require_admin)])
async def update_cluster(
    cluster_id: uuid.UUID, payload: ClusterUpdate, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ClusterRead:
    obj = await session.get(VirtCluster, cluster_id)
    if obj is None:
        raise HTTPException(404, detail="Cluster not found")
    changes = payload.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(obj, k, v)
    await append_audit(
        session,
        actor_user_id=str(user.id),
        actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"),
        object_type="virt_cluster", object_id=str(obj.id), action="update",
        diff=payload.model_dump(mode="json", exclude_unset=True),
        request_id=getattr(request.state, "request_id", None),
    )
    await session.commit()
    await session.refresh(obj)
    return ClusterRead.model_validate(obj)


@router.delete("/clusters/{cluster_id}", status_code=204,
               dependencies=[Depends(require_admin)])
async def delete_cluster(
    cluster_id: uuid.UUID, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    """刪除叢集，連同底下的 VM 鏡像與所屬 PVE 連線一起清掉。

    虛擬化資料都是同步鏡像：cluster 對 proxmox_instances / virtual_machines 的 FK 是
    CASCADE（VM 再 CASCADE 到 vm_interfaces），所以刪叢集會連帶清掉整個虛擬化子樹。
    VM 對 ip_addresses / devices / vlans 的 FK 在 VM 這端、且是 SET NULL，又隨 VM 一起刪，
    因此 IP／裝置／VLAN 等核心資料完全不受影響。

    cascade 清不到的鬆散參照（非 FK）在此手動補清，避免留孤兒：
    - encrypted_secrets：被 cascade 刪掉的 proxmox_instance 的加密 token 密文
    - background_tasks：此叢集的 proxmox.sync 排程心跳列（target_type=proxmox_cluster）
    """
    obj = await session.get(VirtCluster, cluster_id)
    if obj is None:
        raise HTTPException(404, detail="Cluster not found")
    from sqlalchemy import delete as _delete

    from app.models.background_task import BackgroundTask
    from app.models.encrypted_secret import EncryptedSecret

    px_ids = list((await session.execute(
        select(ProxmoxInstance.id).where(ProxmoxInstance.cluster_id == cluster_id)
    )).scalars().all())
    vm_count = int(await session.scalar(
        select(func.count()).select_from(VirtualMachine)
        .where(VirtualMachine.cluster_id == cluster_id)
    ) or 0)
    # PVE token 密文（encrypted_secrets 非 FK，cascade 不會清）
    for pid in px_ids:
        await session.execute(_delete(EncryptedSecret).where(
            EncryptedSecret.object_type == "proxmox_instance",
            EncryptedSecret.object_id == pid,
        ))
    # 此叢集的排程同步心跳列（background_tasks.target_id 非 FK）
    await session.execute(_delete(BackgroundTask).where(
        BackgroundTask.target_type == "proxmox_cluster",
        BackgroundTask.target_id == cluster_id,
    ))
    await append_audit(
        session,
        actor_user_id=str(user.id),
        actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"),
        object_type="virt_cluster", object_id=str(obj.id), action="delete",
        diff={"name": obj.name, "vms_removed": vm_count, "proxmox_removed": len(px_ids)},
        request_id=getattr(request.state, "request_id", None),
    )
    await session.delete(obj)
    await session.commit()


# ─────────────────── VMs（唯讀，由 sync 進來）───────────────────


@router.get("/vms", response_model=Paginated[VMRead])
async def list_vms(
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    scope: VirtScope,
    cluster_id: uuid.UUID | None = Query(None),
    page: int = Query(1, ge=1, le=10_000), page_size: int = Query(100, ge=1, le=500),
) -> Paginated[VMRead]:
    stmt = select(VirtualMachine)
    cstmt = select(func.count()).select_from(VirtualMachine)
    if scope is not None:
        stmt = stmt.where(in_values(VirtualMachine.cluster_id, scope))
        cstmt = cstmt.where(in_values(VirtualMachine.cluster_id, scope))
    if cluster_id is not None:
        stmt = stmt.where(VirtualMachine.cluster_id == cluster_id)
        cstmt = cstmt.where(VirtualMachine.cluster_id == cluster_id)
    rows = list((await session.execute(
        stmt.order_by(VirtualMachine.name).offset((page - 1) * page_size).limit(page_size)
    )).scalars().all())
    total = int(await session.scalar(cstmt) or 0)
    items = [VMRead.model_validate(r) for r in rows]
    # OpenStack 的 VM：project 從說明欄取（services/openstack 寫成「project: <名稱>」）
    cids = {r.cluster_id for r in rows}
    if cids:
        os_clusters = set((await session.execute(select(VirtCluster.id).where(
            VirtCluster.id.in_(cids), VirtCluster.type == "openstack"))).scalars())  # bounded: 一頁最多 500 台的叢集
        for it, r in zip(items, rows, strict=True):
            if r.cluster_id in os_clusters and (r.description or "").startswith("project: "):
                it.project = (r.description or "")[len("project: "):] or None

    # 批次帶上每台 VM/CT 的網卡 IP / MAC / bridge
    vm_ids = [r.id for r in rows]
    if vm_ids:
        ifaces = (await session.execute(
            select(VMInterface).where(in_values(VMInterface.vm_id, vm_ids))
            .order_by(VMInterface.name)
        )).scalars().all()
        by_vm: dict[uuid.UUID, dict[str, list[str]]] = {}
        for nic in ifaces:
            d = by_vm.setdefault(nic.vm_id, {"ips": [], "macs": [], "bridges": []})
            if nic.primary_ip and str(nic.primary_ip) not in d["ips"]:
                d["ips"].append(str(nic.primary_ip))
            if nic.mac and str(nic.mac) not in d["macs"]:
                d["macs"].append(str(nic.mac))
            if nic.bridge and nic.bridge not in d["bridges"]:
                d["bridges"].append(nic.bridge)
        for it in items:
            d = by_vm.get(it.id)  # type: ignore[assignment]
            if d:
                it.ips, it.macs, it.bridges = d["ips"], d["macs"], d["bridges"]

        # 一次把這一頁用到的 IP 解析成 IPAM 位址 id（不要逐台查）。
        # 同一個字串對到多筆就整個不給 —— 重疊網段是本專案的核心情境。
        from app.models.address import IPAddress as _IPA
        wanted = {ip for it in items for ip in it.ips}
        if wanted:
            seen: dict[str, list[str]] = {}
            for aid, ahost in (await session.execute(
                select(_IPA.id, func.host(_IPA.ip)).where(in_values(func.host(_IPA.ip), wanted, type_=String()))
            )).all():
                seen.setdefault(str(ahost), []).append(str(aid))
            unique = {ip: ids[0] for ip, ids in seen.items() if len(ids) == 1}
            for it in items:
                it.ip_links = {ip: unique[ip] for ip in it.ips if ip in unique}

        # 沒有回報 IP、但已經關聯到 IPAM 位址的：直接用那筆位址（同步時 MAC 唯一比對到才會設）
        need = {it.primary_ip_id for it in items if not it.ips and it.primary_ip_id}
        if need:
            hosts = dict((await session.execute(
                select(_IPA.id, func.host(_IPA.ip)).where(in_values(_IPA.id, list(need)))
            )).all())
            for it in items:
                h = hosts.get(it.primary_ip_id) if not it.ips and it.primary_ip_id else None
                if h:
                    it.ips_by_mac = [str(h)]
                    it.ip_links = {**it.ip_links, str(h): str(it.primary_ip_id)}

    if not await has_global_read(session, user):
        # 沒有全域資料的帳號（含「全部叢集」的授權）：平台回報的網卡位址照樣顯示，IPAM 的記錄要另外有權限
        linked = {uuid.UUID(i) for it in items for i in it.ip_links.values()} | {it.primary_ip_id for it in items if it.primary_ip_id}
        ok = await visible_ip_ids(session, user, linked)
        for it in items:
            it.ip_links = {ip: i for ip, i in it.ip_links.items() if uuid.UUID(i) in ok}
            if it.primary_ip_id not in ok:
                it.primary_ip_id, it.ips_by_mac = None, []

    return Paginated[VMRead](items=items, total=total, page=page, page_size=page_size)


@router.get("/vms/{vm_id}/interfaces", response_model=list[VMInterfaceRead])
async def list_vm_interfaces(
    vm_id: uuid.UUID,
    _user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    scope: VirtScope,
) -> list[VMInterfaceRead]:
    if scope is not None:
        cid = await session.scalar(select(VirtualMachine.cluster_id).where(VirtualMachine.id == vm_id))
        if cid not in scope:
            raise HTTPException(404, detail="VM not found")
    rows = list((await session.execute(
        select(VMInterface).where(VMInterface.vm_id == vm_id)
        .order_by(VMInterface.name)
    )).scalars().all())
    return [VMInterfaceRead.model_validate(r) for r in rows]


# ─────────────────── Proxmox instance CRUD + sync ───────────────────


@router.post("/proxmox", response_model=ProxmoxInstanceRead, status_code=201,
             dependencies=[Depends(require_admin)])
async def create_proxmox(
    payload: ProxmoxInstanceCreate, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ProxmoxInstanceRead:
    if payload.cluster_id is not None:
        cluster = await session.get(VirtCluster, payload.cluster_id)
        if cluster is None:
            raise HTTPException(400, detail="Invalid cluster_id")
    obj = ProxmoxInstance(
        name=(payload.name or "").strip() or _host_name(str(payload.api_url)),
        cluster_id=payload.cluster_id,
        api_url=str(payload.api_url).rstrip("/"),
        extra_api_urls=("\n".join(str(u).rstrip("/") for u in payload.extra_api_urls)
                        or None),
        auth_username=payload.auth_username,
        auth_token_id=payload.auth_token_id,
        verify_tls=payload.verify_tls,
        enabled=payload.enabled,
        sync_interval_seconds=payload.sync_interval_seconds,
        scope_subnet_ids=payload.scope_subnet_ids,
        auto_create_ips=bool(payload.auto_create_ips),
    )
    session.add(obj)
    await session.flush()

    enc, nonce = proxmox_service.encrypt_instance_secret(obj.id, payload.token_secret)
    from app.models.encrypted_secret import EncryptedSecret
    session.add(EncryptedSecret(
        object_type="proxmox_instance",
        object_id=obj.id,
        field="token_secret",
        ciphertext=enc, nonce=nonce,
    ))

    await append_audit(
        session,
        actor_user_id=str(user.id),
        actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"),
        object_type="proxmox_instance", object_id=str(obj.id), action="create",
        diff={"name": obj.name, "api_url": obj.api_url, "auth_username": obj.auth_username,
              "auth_token_id": obj.auth_token_id},
        request_id=getattr(request.state, "request_id", None),
    )
    await session.commit()
    await session.refresh(obj)
    return ProxmoxInstanceRead.model_validate(obj)


@router.get("/proxmox", response_model=Paginated[ProxmoxInstanceRead],
            dependencies=[Depends(require_admin)])
async def list_proxmox(
    session: Annotated[AsyncSession, Depends(get_session)],
    page: int = Query(1, ge=1, le=10_000), page_size: int = Query(50, ge=1, le=500),
) -> Paginated[ProxmoxInstanceRead]:
    rows = list((await session.execute(
        select(ProxmoxInstance).order_by(ProxmoxInstance.name, ProxmoxInstance.api_url)
        .offset((page - 1) * page_size).limit(page_size)
    )).scalars().all())
    total = int(await session.scalar(select(func.count()).select_from(ProxmoxInstance)) or 0)
    return Paginated[ProxmoxInstanceRead](
        items=[ProxmoxInstanceRead.model_validate(r) for r in rows],
        total=total, page=page, page_size=page_size,
    )


@router.patch("/proxmox/{instance_id}", response_model=ProxmoxInstanceRead,
              dependencies=[Depends(require_admin)])
async def update_proxmox(
    instance_id: uuid.UUID, payload: ProxmoxInstanceUpdate,
    user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ProxmoxInstanceRead:
    obj = await session.get(ProxmoxInstance, instance_id)
    if obj is None:
        raise HTTPException(404, detail="Not found")
    data = payload.model_dump(exclude_unset=True)
    secret = data.pop("token_secret", None)
    if "api_url" in data and data["api_url"] is not None:
        obj.api_url = str(data["api_url"]).rstrip("/")
    if "name" in data:
        obj.name = (data["name"] or "").strip() or _host_name(obj.api_url)
    if "extra_api_urls" in data:
        urls = data["extra_api_urls"] or []
        obj.extra_api_urls = "\n".join(str(u).rstrip("/") for u in urls) or None
    for k in ("auth_username", "auth_token_id", "verify_tls", "enabled",
              "sync_interval_seconds", "scope_subnet_ids", "auto_create_ips"):
        if k in data and data[k] is not None:
            setattr(obj, k, data[k])

    if secret:  # 重設 token secret → 重新加密覆寫
        from sqlalchemy import delete as _delete

        from app.models.encrypted_secret import EncryptedSecret
        await session.execute(_delete(EncryptedSecret).where(
            EncryptedSecret.object_type == "proxmox_instance",
            EncryptedSecret.object_id == obj.id,
            EncryptedSecret.field == "token_secret",
        ))
        enc, nonce = proxmox_service.encrypt_instance_secret(obj.id, secret)
        session.add(EncryptedSecret(
            object_type="proxmox_instance", object_id=obj.id,
            field="token_secret", ciphertext=enc, nonce=nonce,
        ))

    await append_audit(
        session,
        actor_user_id=str(user.id),
        actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"),
        object_type="proxmox_instance", object_id=str(obj.id), action="update",
        diff={"api_url": obj.api_url, "secret_rotated": bool(secret)},
        request_id=getattr(request.state, "request_id", None),
    )
    await session.commit()
    await session.refresh(obj)
    return ProxmoxInstanceRead.model_validate(obj)


@router.post("/proxmox/{instance_id}/test",
             dependencies=[Depends(require_admin)])
async def test_proxmox(
    instance_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    obj = await session.get(ProxmoxInstance, instance_id)
    if obj is None:
        raise HTTPException(404, detail="Not found")
    try:
        info = await proxmox_service.healthcheck(session, obj)
    except proxmox_service.ProxmoxError as exc:
        raise HTTPException(502, detail=detail_of(exc, "proxmox_error")) from exc
    return {"ok": True, "version": info}


@router.post("/proxmox/{instance_id}/sync",
             dependencies=[Depends(require_admin)])
async def sync_proxmox(
    instance_id: uuid.UUID, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """非同步觸發 — 立刻回 task_id，實際 sync 在背景跑（可在「作業」頁看進度）。"""
    obj = await session.get(ProxmoxInstance, instance_id)
    if obj is None:
        raise HTTPException(404, detail="Not found")

    from app.services.background_tasks import spawn_task

    actor_user_id = user.id
    actor_ip = request.client.host if request.client else None
    actor_ua = request.headers.get("user-agent")
    request_id = getattr(request.state, "request_id", None)
    inst_id = obj.id
    inst_label = obj.api_url

    async def _runner(sess: AsyncSession, _task) -> dict[str, Any]:  # type: ignore[no-untyped-def]
        inst = await sess.get(ProxmoxInstance, inst_id)
        if inst is None:
            raise RuntimeError("Proxmox instance disappeared")
        summary = await proxmox_service.sync_instance(sess, inst)
        await append_audit(
            sess,
            actor_user_id=str(actor_user_id),
            actor_ip=actor_ip, actor_user_agent=actor_ua,
            object_type="proxmox_instance", object_id=str(inst.id), action="sync",
            diff=summary.to_dict(), request_id=request_id,
        )
        await sess.commit()
        return summary.to_dict()

    task = await spawn_task(
        session=session,
        kind="proxmox.sync",
        target_type="proxmox_instance",
        target_id=inst_id,
        target_label=inst_label,
        actor_user_id=actor_user_id,
        runner=_runner,
    )
    return {
        "task_id": str(task.id),
        "status": task.status,
        "queued_at": task.queued_at.isoformat(),
    }


@router.delete("/proxmox/{instance_id}", status_code=204,
               dependencies=[Depends(require_admin)])
async def delete_proxmox(
    instance_id: uuid.UUID, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    obj = await session.get(ProxmoxInstance, instance_id)
    if obj is None:
        raise HTTPException(404, detail="Not found")
    from sqlalchemy import delete as _delete

    from app.models.encrypted_secret import EncryptedSecret
    await session.execute(_delete(EncryptedSecret).where(
        EncryptedSecret.object_type == "proxmox_instance",
        EncryptedSecret.object_id == instance_id,
    ))
    await append_audit(
        session,
        actor_user_id=str(user.id),
        actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"),
        object_type="proxmox_instance", object_id=str(obj.id), action="delete",
        diff={"api_url": obj.api_url}, request_id=getattr(request.state, "request_id", None),
    )
    # 它回報的主機名稱與（叢集沒有別的實例時）VM 鏡像一併收回
    from app.services.integration_cleanup import forget_proxmox_instance
    await forget_proxmox_instance(session, obj)
    await session.delete(obj)
    await session.commit()

# ─────────────────── PVE 防火牆（東西向分段）───────────────────
@router.get("/pve-firewall")
async def pve_firewall(
    _user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    scope: VirtScope,
    vmid: int | None = Query(None),
    posture: str | None = Query(None),
    limit: int = Query(500, ge=1, le=2000),
) -> dict[str, Any]:
    """PVE 防火牆的規則與各 guest 的實際姿態。

    **這是東西向／主機層的管制，不代表對外可達**，因此不併入對外開放服務清單。
    回傳的 `posture` 已經把三個生效開關與預設政策合併判定過，呼叫端不要自己重算。
    """
    from app.models.pve_firewall import (
        PVEFirewallGroup,
        PVEFirewallIPSet,
        PVEFirewallRule,
        PVEFirewallState,
    )
    from app.models.virt import ProxmoxInstance, VirtCluster

    def _mine(model: Any) -> Any:
        """只看得到某幾個叢集時，四張表都要依實例所屬的叢集過濾。"""
        if scope is None:
            return true()
        return model.instance_id.in_(select(ProxmoxInstance.id).where(in_values(ProxmoxInstance.cluster_id, scope)))

    st_stmt = select(PVEFirewallState).where(_mine(PVEFirewallState))
    if vmid is not None:
        st_stmt = st_stmt.where(PVEFirewallState.vmid == vmid)
    if posture:
        st_stmt = st_stmt.where(PVEFirewallState.posture == posture)
    states = list((await session.execute(st_stmt.limit(limit))).scalars().all())

    r_stmt = select(PVEFirewallRule).where(_mine(PVEFirewallRule))
    if vmid is not None:
        # 該 guest 的規則 ＋ 上層（叢集／節點）規則都要看得到，否則會以為它沒有任何管制
        r_stmt = r_stmt.where(
            (PVEFirewallRule.vmid == vmid) | (PVEFirewallRule.scope != "guest"))
    rules = list((await session.execute(
        r_stmt.order_by(PVEFirewallRule.scope, PVEFirewallRule.pos).limit(limit)
    )).scalars().all())

    # 叢集名稱：多叢集時 VMID 會重複，沒有這一欄就分不出「212 是哪一台的 212」。
    # ⚠️ `proxmox_instances` 沒有 name 欄位 —— 名稱在 `virt_clusters`（同步時依 PVE
    # 叢集名稱自動指派）。還沒對應到叢集的實例退回顯示 API 位址的主機名。
    from urllib.parse import urlsplit

    inst_names: dict[uuid.UUID, str | None] = {}
    for i_id, cname, api_url in (await session.execute(
        select(ProxmoxInstance.id, VirtCluster.name, ProxmoxInstance.api_url)
        .join(VirtCluster, VirtCluster.id == ProxmoxInstance.cluster_id, isouter=True)
    )).all():
        inst_names[i_id] = cname or (urlsplit(str(api_url)).hostname or None)

    groups = list((await session.execute(select(PVEFirewallGroup).where(_mine(PVEFirewallGroup)))).scalars().all())
    ipsets = list((await session.execute(select(PVEFirewallIPSet).where(_mine(PVEFirewallIPSet)).limit(limit))).scalars().all())

    counts: dict[str, int] = {}
    for s_ in (await session.execute(
            select(PVEFirewallState.posture, func.count()).where(_mine(PVEFirewallState))
            .group_by(PVEFirewallState.posture))).all():
        counts[str(s_[0])] = int(s_[1])

    return {
        "posture_counts": counts,          # 全域分布（不隨篩選縮放，才看得出比例）
        "states": [{
            "instance_id": str(s_.instance_id),
            "cluster": inst_names.get(s_.instance_id),
            "vmid": s_.vmid, "guest_kind": s_.guest_kind, "node": s_.node_name,
            "effective": s_.effective, "posture": s_.posture,
            "cluster_enabled": s_.cluster_enabled, "guest_enabled": s_.guest_enabled,
            "nic_firewall": s_.nic_firewall,
            "cluster_policy_in": s_.cluster_policy_in,
            "guest_policy_in": s_.guest_policy_in,
            "guest_policy_in_explicit": s_.guest_policy_in_explicit,
            "guest_enabled_explicit": s_.guest_enabled_explicit,
        } for s_ in states],
        "rules": [{
            # 規則要跟著叢集走：前端用 (instance_id, vmid) 配對，只比 vmid 會把
            # 另一座叢集同號 guest 的規則混進來
            "instance_id": str(r.instance_id),
            "cluster": inst_names.get(r.instance_id),
            "scope": r.scope, "node": r.node_name, "vmid": r.vmid, "pos": r.pos,
            "direction": r.direction, "action": r.action, "enabled": r.enabled,
            "proto": r.proto, "dport": r.dport, "source": r.source, "dest": r.dest,
            "macro": r.macro, "group_ref": r.group_ref, "comment": r.comment,
        } for r in rules],
        "groups": [{"name": g.name, "comment": g.comment, "rules": g.rules} for g in groups],
        "ipsets": [{"scope": i.scope, "vmid": i.vmid, "kind": i.kind, "name": i.name,
                    "members": i.members_resolved} for i in ipsets],
    }
