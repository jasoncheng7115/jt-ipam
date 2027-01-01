"""拓樸圖的 Cloudflare Tunnel 圖層（build_topology 的 `include_tunnels`）。

經過 Tunnel 發布的服務在防火牆上沒有開口：cloudflared 從裡面連出去，流量走那條連線進來。只看線路與
防火牆規則的圖上，這條路完全不存在。

- 節點：`cloudflare`（一個）、`cftunnel:<id>`、沒有裝置的服務位址 `cfhost:<ip 記錄 id 或位址>`、
  不是剛好一個子網路的私有路由 `cfnet:<網段>`
- 連線：tunnel → cloudflare（`cf_uplink`）、cloudflared 跑的那台（`cf_host`）、服務（`cf_service`，同一台合成一條）、
  私有路由（`cf_route`）
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.sqlin import in_values
from app.models.cloudflare import CfTunnel
from app.models.dns import DNSServer
from app.models.subnet import Subnet
from app.services.cloudflare_tunnel import Service, Tunnel, load
from app.services.topology import EV_ASSERTED, EV_INFERRED, EV_MONITORED

#: 連線標籤只放得下一個名稱；完整清單在 `services`
_MAX_SERVICES = 50
_HOST_EVIDENCE = {"manual": EV_ASSERTED, "connector": EV_MONITORED, "name": EV_INFERRED}


async def any_tunnel(session: AsyncSession) -> bool:
    """啟用中的整合上有沒有 tunnel：沒有的站台，畫面不必多一個勾選框與圖例。"""
    return bool(await session.scalar(select(exists().where(
        CfTunnel.server_id == DNSServer.id, DNSServer.enabled.is_(True), DNSServer.type == "cloudflare"))))


async def add_tunnels(session: AsyncSession, nodes: dict[str, dict[str, Any]], edges: list[dict[str, Any]], *,
                      visible_device_ids: set[str], subnet_filter: set[uuid.UUID] | None, filtered: bool,
                      vis_sub: set[uuid.UUID] | None = None) -> None:
    """`filtered`：圖已經限縮到某些子網路或地點 —— 只畫連得到圖上東西的 tunnel，不補篩選範圍外的節點。
    `vis_sub`：這個帳號看得到的子網路（None＝全部）；看不到的子網路與其中的位址不畫。"""
    tunnels = await load(session)
    if not tunnels:
        return
    nets = {str(r.network) for t in tunnels for r in t.routes}
    subs: dict[str, list[Subnet]] = defaultdict(list)
    for sn in (await session.execute(select(Subnet).where(
            in_values(Subnet.cidr, nets)))).scalars() if nets else []:
        subs[str(sn.cidr)].append(sn)

    for t in tunnels:
        tn = f"cftunnel:{t.id}"
        mine: dict[str, dict[str, Any]] = {}     # 這條 tunnel 另外需要的節點
        links: list[dict[str, Any]] = []

        def link(target: str, kind: str, label: str, evidence: str, *, _tn=tn, _links=links, **more: Any) -> None:
            _links.append({"data": {"id": f"{kind}:{_tn}:{target}", "source": _tn, "target": target, "label": label,
                                    "kind": kind, "via": "cloudflare", "evidence": evidence, **more}})

        def place(x: Service, *, _mine=mine) -> str | None:
            """服務位在圖上的哪個節點；None＝不畫（不知道是哪台，或被篩選掉）。"""
            h = x.target
            if h is not None and h.device_id and str(h.device_id) in visible_device_ids:
                return str(h.device_id)
            if h is not None:
                if h.device_id or (filtered and h.subnet_id not in (subnet_filter or ())) or (
                        vis_sub is not None and h.subnet_id not in vis_sub):
                    return None
                nid = f"cfhost:{h.ip_id}"
                _mine[nid] = {"id": nid, "label": h.hostname or h.ip, "type": "cf_target", "kind": "cf_target",
                              "ip": h.ip, "ip_uuid": str(h.ip_id), "registered": True}
                return nid
            if filtered or not x.host or x.resolved_by == "tunnel_host":
                return None
            if _is_loopback(x.host):
                return None
            # 寫了位址或名稱，IPAM 對不到（或有兩筆以上符合）：畫出來，不要讓它消失
            nid = f"cfhost:{x.host}"
            _mine[nid] = {"id": nid, "label": x.host, "type": "cf_target", "kind": "cf_target",
                          "registered": None if x.resolved_by == "ambiguous" else False}
            return nid

        # cloudflared 跑的那台：localhost 的服務也在這裡
        host_node = None
        if t.host is not None and t.host.device_id and str(t.host.device_id) in visible_device_ids:
            host_node = str(t.host.device_id)
        by_node: dict[str, list[Service]] = defaultdict(list)
        local: list[Service] = []
        for x in t.services:
            if not x.serves:
                continue
            if x.resolved_by == "tunnel_host":
                local.append(x)
            elif (node := place(x)) is not None:
                by_node[node].append(x)
        if host_node is None and t.host is not None:
            host_node = place(Service(0, None, None, "", "", None, None, False, False, target=t.host))
        if host_node is not None:
            link(host_node, "cf_host", " · ".join(["cloudflared", *([_title(local)] if local else [])]),
                 _HOST_EVIDENCE.get(t.host_by or "", EV_INFERRED), services=[_line(x) for x in local][:_MAX_SERVICES])
        for node, xs in by_node.items():
            guess = all(x.resolved_by == "hostname" for x in xs)
            link(node, "cf_service", _title(xs), EV_INFERRED if guess else EV_MONITORED,
                 services=sorted(_line(x) for x in xs)[:_MAX_SERVICES], service_count=len(xs))
        for r in t.routes:
            cidr = str(r.network)
            hit = subs.get(cidr, [])
            if vis_sub is not None and any(sn.id not in vis_sub for sn in hit):
                continue
            if len(hit) == 1:
                if subnet_filter is not None and hit[0].id not in subnet_filter:
                    continue
                nid = f"subnet:{hit[0].id}"
                if nid not in nodes:
                    if filtered and subnet_filter is None:
                        continue
                    mine[nid] = {"id": nid, "label": cidr, "type": "subnet", "kind": "subnet",
                                 "description": hit[0].description, "subnet_uuid": str(hit[0].id)}
            elif filtered:
                continue
            else:
                nid = f"cfnet:{cidr}"
                mine[nid] = {"id": nid, "label": cidr, "type": "subnet", "kind": "subnet", "description": r.comment}
            link(nid, "cf_route", "WARP", EV_MONITORED, comment=r.comment, virtual_network=r.virtual_network)

        if filtered and not links:
            continue
        nodes.setdefault("cloudflare", {"data": {"id": "cloudflare", "label": "Cloudflare", "type": "cloudflare",
                                                 "kind": "cloudflare"}})
        nodes[tn] = {"data": _tunnel_node(t, tn)}
        for nid, data in mine.items():
            nodes.setdefault(nid, {"data": data})
        link("cloudflare", "cf_uplink", ", ".join(sorted({c for x in t.connectors for c in x.colos})[:4]), EV_MONITORED,
             status=t.status)
        edges.extend(links)


def _tunnel_node(t: Tunnel, nid: str) -> dict[str, Any]:
    return {"id": nid, "label": t.name, "type": "cf_tunnel", "kind": "cf_tunnel", "status": t.status, "up": t.up,
            "tunnel_uuid": str(t.id), "services": sum(x.serves for x in t.services), "config_ok": t.config_ok,
            "connectors": len(t.connectors), "account": t.account, "host_known": t.host is not None}


def _line(x: Service) -> str:
    return f"{x.hostname or '*'}{x.path or ''} → {x.service}"


def _title(xs: list[Service]) -> str:
    names = sorted({x.hostname or "*" for x in xs})
    return names[0] + (f" +{len(names) - 1}" if len(names) > 1 else "")


def _is_loopback(host: str) -> bool:
    import ipaddress
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False
