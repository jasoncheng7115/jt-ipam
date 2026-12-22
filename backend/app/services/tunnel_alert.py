"""Cloudflare Tunnel 中斷／恢復的通知（2026-12-23）。

Tunnel 斷了，經過它發布的服務從外面全部連不到，而內部看起來一切正常：主機在、服務在、防火牆沒有異動。
狀態轉換走 `services/state_alert`（連續兩次才發，恢復時再發一次）。

- 只看 `down`（以前連過、現在沒有）。`inactive`（從沒連過）是還沒裝好，異常偵測會列，不用半夜通知
- 沒有發布任何服務、也沒有私有路由的不發：斷了沒有人受影響
- 讀不到狀態的（token 少了權限、整合停用、太久沒同步成功）不改變狀態：不知道不等於恢復
- cloudflared 那台主機在維護中的不發，並記進維護的靜音紀錄
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.dns import DNSServer
from app.services.cloudflare import feature_ok
from app.services.cloudflare_tunnel import Tunnel, load
from app.services.health_alert import _notify
from app.services.state_alert import observe, prune_missing

EVENT_TUNNEL = "tunnel.down"
LINK = "/attack-surface?tab=tunnel"


async def _host_muted(session: AsyncSession, t: Tunnel, key: str) -> bool:
    from app.services.maintenance import get_index, record_suppression
    if t.host is None:
        return False
    idx = await get_index(session)
    if not idx.windows or (wid := idx.for_ip(ip_id=t.host.ip_id)) is None or idx.behavior(wid) != "mute":
        return False
    await record_suppression(session, idx, wid, event=EVENT_TUNNEL, key=key, label=t.name)
    return True


async def check_tunnels(session: AsyncSession, *, threshold: int = 2) -> int:
    readable = {s.id for s in (await session.execute(select(DNSServer).where(DNSServer.type == "cloudflare"))).scalars()
                if feature_ok(s, "tunnel")}
    sent, alive = 0, set()
    for t in await load(session):
        key = f"tunnel:{t.tunnel_id}"          # 兩個整合都看得到同一條時，換成另一個讀到也還是同一條
        alive.add(key)
        if t.server_id not in readable or t.up is None:
            continue
        names = sorted({n.name for n in t.names} | {x.hostname for x in t.services if x.hostname and x.serves})
        failing = t.status == "down" and bool(names or t.routes)
        if failing and await _host_muted(session, t, key):
            continue
        change = await observe(session, key=key, failing=failing, threshold=threshold)
        if change is None:
            continue
        sent += 1
        shown = ", ".join(names[:5]) + (f" +{len(names) - 5}" if len(names) > 5 else "")
        routes = ", ".join(str(r.network) for r in t.routes[:5])
        params: dict[str, Any] = {"name": t.name, "names": shown or routes, "count": len(names) or len(t.routes),
                                  "host": t.host.hostname or t.host.ip if t.host else ""}
        if change == "down":
            where = f"cloudflared 在 {params['host']}。" if t.host else ""
            await _notify(session, event=EVENT_TUNNEL, title=f"Cloudflare Tunnel 中斷：{t.name}",
                          body=f"經過它的 {params['count']} 項從外面連不到：{params['names']}。{where}",
                          link=LINK, severity="error", title_key="notif.tunnel_down",
                          body_key="notif.tunnel_down_body_host" if t.host else "notif.tunnel_down_body", params=params)
        else:
            await _notify(session, event=EVENT_TUNNEL, title=f"Cloudflare Tunnel 已恢復：{t.name}",
                          body=f"目前的狀態：{t.status}。", link=LINK, severity="info",
                          title_key="notif.tunnel_up", body_key="notif.tunnel_up_body",
                          params={"name": t.name, "status": t.status})
    await prune_missing(session, prefix="tunnel:", alive=alive)
    return sent
