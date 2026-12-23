"""Cloudflare：Tunnel 清單與「cloudflared 跑在哪台」的指定、網域的 TLS、公開 DNS 的異動歷史。

清單跟對外開放服務同一層權限（require_global_read）：它就是「哪些內部服務從網際網路連得到」。
資料由公開 DNS 的整合同步（services/cloudflare_tunnel），這裡只讀；唯一能改的是指定主機。
"""
from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import CurrentUser, require_admin, require_global_read
from app.core.audit import append_audit
from app.core.db import get_session
from app.models.address import IPAddress
from app.models.cloudflare import CfTunnel
from app.models.dns import DNSServer
from app.schemas.base import StrictModel
from app.services.cloudflare_tunnel import Tunnel, load
from app.services.public_dns import public_names

router = APIRouter(prefix="/cloudflare", tags=["cloudflare"])


class TunnelUpdate(StrictModel):
    #: cloudflared 跑在哪台（IP 記錄）；null＝清除指定，改用自動判斷
    host_ip_id: uuid.UUID | None


def _read(t: Tunnel) -> dict[str, Any]:
    return {
        "id": str(t.id), "tunnel_id": t.tunnel_id, "name": t.name, "status": t.status, "up": t.up,
        "server_id": str(t.server_id), "server": t.server, "account": t.account,
        "config_source": t.config_source, "config_ok": t.config_ok,
        "active_at": t.active_at, "inactive_at": t.inactive_at, "last_seen_at": t.last_seen_at,
        "host": t.host.as_dict() if t.host else None, "host_by": t.host_by,
        "connectors": [{"id": c.id, "version": c.version, "arch": c.arch, "origin_ip": c.origin_ip, "colos": c.colos,
                        "since": c.since, "firewall": c.firewall, "foreign": c.foreign} for c in t.connectors],
        "services": [{"hostname": x.hostname, "path": x.path, "service": x.service, "scheme": x.scheme, "host": x.host,
                      "port": x.port, "serves": x.serves, "no_tls_verify": x.no_tls_verify,
                      "access_required": x.access_required, "open_to_all": x.open_to_all,
                      "login": x.login.as_dict() if x.login else None, "published": x.published, "names": sorted(set(x.names)),
                      "resolved_by": x.resolved_by, "target": x.target.as_dict() if x.target else None}
                     for x in t.services],
        "routes": [{"network": str(r.network), "comment": r.comment, "virtual_network": r.virtual_network}
                   for r in t.routes],
        # served＝false：名稱指到這條 tunnel，但沒有服務接它（外面看到的是錯誤頁）。服務清單讀不到時不下判斷
        "names": [{"name": n.name, "served": bool(t.serving(n.name)) if t.config_ok else None} for n in t.names],
    }


@router.get("/tunnels")
async def list_tunnels(
    _user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    _gr: Annotated[None, Depends(require_global_read)],
) -> dict[str, Any]:
    """啟用中的 Cloudflare 整合上的 tunnel。`servers` 寫明每個整合讀不讀得到 tunnel（權限是選用的）。"""
    servers = (await session.execute(select(DNSServer).where(
        DNSServer.type == "cloudflare", DNSServer.enabled.is_(True)).order_by(func.lower(DNSServer.name)))).scalars()
    return {"tunnels": [_read(t) for t in await load(session)],
            "servers": [{"id": str(s.id), "name": s.name, "last_sync_at": s.last_sync_at,
                         "tunnel": (s.feature_status or {}).get("tunnel"),
                         "access": (s.feature_status or {}).get("access")} for s in servers]}


@router.get("/zones")
async def list_zones(
    _user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    _gr: Annotated[None, Depends(require_global_read)],
) -> dict[str, Any]:
    """每個網域在 Cloudflare 邊緣的加密模式、最低 TLS 版本與憑證。讀不到的項目是 null，不代表沒有設定。"""
    from app.services.cloudflare_zone import load as load_zones
    servers = (await session.execute(select(DNSServer).where(
        DNSServer.type == "cloudflare", DNSServer.enabled.is_(True)).order_by(func.lower(DNSServer.name)))).scalars()
    return {"zones": [{
        "zone": z.zone, "server": z.server, "ssl_mode": z.ssl_mode, "min_tls_version": z.min_tls_version,
        "always_use_https": z.always_use_https, "settings_at": z.settings_at, "certs_at": z.certs_at,
        "certs": z.certs, "names": len(z.names), "origin_names": len(z.origin_names),
        "expires_at": z.expires_at, "expiring": z.expiring, "uncovered": z.uncovered,
    } for z in await load_zones(session, await public_names(session))],
        "servers": [{"id": str(s.id), "name": s.name, "zone_tls": (s.feature_status or {}).get("zone_tls")}
                    for s in servers]}


@router.get("/dns-changes")
async def list_dns_changes(
    _user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    _gr: Annotated[None, Depends(require_global_read)],
    q: Annotated[str | None, Query(max_length=255)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    sort: Literal["at", "change", "name", "type", "server"] | None = None,
    order: Literal["asc", "desc"] = "asc",
) -> dict[str, Any]:
    """公開 DNS 的異動，新的在前。`q` 比對名稱、網域與新舊的值；`sort` 與 `order` 換排序。"""
    from app.services.public_dns_changes import page
    return await page(session, q=q, sort=sort, order=order, limit=limit, offset=offset)


@router.patch("/tunnels/{tunnel_id}", dependencies=[Depends(require_admin)])
async def update_tunnel(
    tunnel_id: uuid.UUID,
    payload: TunnelUpdate,
    user: CurrentUser,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """指定 cloudflared 跑在哪台。Cloudflare 上什麼都不會改。"""
    t = await session.get(CfTunnel, tunnel_id)
    if t is None:
        raise HTTPException(404, detail="Not found")
    if payload.host_ip_id is not None and await session.get(IPAddress, payload.host_ip_id) is None:
        raise HTTPException(404, detail="IP not found")
    # 兩個整合都看得到同一條時有兩筆：指定的是 tunnel 跑在哪台，每一筆都要改，不然清除之後另一筆又冒出來
    copies = (await session.execute(select(CfTunnel).where(CfTunnel.tunnel_id == t.tunnel_id))).scalars().all()
    old = t.host_ip_id or next((c.host_ip_id for c in copies if c.host_ip_id), None)
    if any(c.host_ip_id != payload.host_ip_id for c in copies):
        for c in copies:
            c.host_ip_id = payload.host_ip_id
        await append_audit(
            session, actor_user_id=str(user.id), actor_ip=request.client.host if request.client else None,
            actor_user_agent=request.headers.get("user-agent"), request_id=getattr(request.state, "request_id", None),
            object_type="cf_tunnel", object_id=str(t.id), action="update",
            diff={"name": t.name, "host_ip_id": [str(old) if old else None,
                                                 str(payload.host_ip_id) if payload.host_ip_id else None]})
        await session.commit()
    found = await load(session, tunnel_ref=tunnel_id)
    if not found:                # 整合已停用：清單上看不到它，但指定已經存好
        raise HTTPException(409, detail="The Cloudflare integration is disabled")
    return _read(found[0])
