"""整合這一側的證據：DNS、DHCP、防火牆與別名、NAT、監控、虛擬化、憑證。

共同原則：
- 整合有設範圍、但沒涵蓋根位址的子網路 → 那是別的命名空間，不算
- 整合沒設範圍、根位址又在重疊網段 → 證據降為「推定」並記缺口（`Ctx.strength_for`）
- 停用的規則、別名照樣列出，但只是參考（不會擋）
- 解析不了的語意（FQDN、URL、地理位置、反向比對、介面網段）記缺口，不假裝看過
"""

from __future__ import annotations

import ipaddress
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import select, text

from app.services.change_impact.context import Ctx
from app.services.change_impact.matching import (
    ANY_VALUES,
    covers_both,
    norm_ip,
    resolve_groups,
    value_match,
)
from app.services.change_impact.model import Evidence, Finding, TargetAddr

LEASE_WINDOW = timedelta(days=7)
_FAKE_TTL = frozenset({"unbound_opnsense", "univention_ucs"})
_CAST_INET = "CASE WHEN {c} ~ '^[0-9A-Fa-f:.]+$' THEN CAST({c} AS inet) END"


def _addresses(ctx: Ctx) -> list[TargetAddr]:
    return list(ctx.roots)


# ─────────────────── DNS ───────────────────

async def dns(ctx: Ctx) -> None:
    from app.services.dns_compare import merge_key
    from app.services.public_dns import is_public

    srcs = ctx.sources_of("dns")
    if not srcs or not ctx.allowed("dns"):
        return
    ctx.gap("dns", "dns_view_not_modeled", affected="dns")
    types = dict((await ctx.session.execute(text("SELECT id, type FROM dns_servers"))).all())
    # 比對群組：同一組裡相同的紀錄合成一個發現（每筆紀錄仍是一份證據，追得到是哪一台）
    groups = {sid: (gid, gname) for sid, gid, gname in (await ctx.session.execute(text("""
        SELECT s.id, s.compare_group_id, g.name FROM dns_servers s LEFT JOIN dns_compare_groups g ON g.id = s.compare_group_id
    """))).all()}
    by_id = {s.id: s for s in srcs}
    # 不回報真實 TTL 的伺服器：同一個比對群組合成一筆缺口（各台內容本來就一樣）
    fake_ttl: dict[Any, list[Any]] = {}
    a_names: dict[str, set[str]] = {}            # 根位址 → 指向它的 A／AAAA 記錄名稱（追 CNAME 用）
    for root in _addresses(ctx):
        rows = (await ctx.session.execute(text(f"""
            SELECT r.id, r.name, r.type, r.value, r.ttl, r.source, r.last_seen_at, z.name AS zone, z.server_id,
                   r.name_norm, r.value_norm, r.proxied
              FROM dns_records r JOIN dns_zones z ON z.id = r.zone_id
             WHERE r.type IN ('A', 'AAAA') AND {_CAST_INET.format(c="r.value")} = CAST(:ip AS inet)
        """), {"ip": root.ip_text})).all()  # noqa: S608 -- 片段是本檔常數
        rp = root.aip.reverse_pointer.lower()
        zones = (await ctx.session.execute(text("""
            SELECT id, name, server_id FROM dns_zones
             WHERE :rp = rtrim(lower(name), '.') OR :rp LIKE '%.' || rtrim(lower(name), '.')
        """), {"rp": rp})).all()
        ptr_rows = []
        for z in zones:
            zn = z.name.rstrip(".").lower()
            rel = rp[: -len(zn) - 1] if rp != zn else "@"
            ptr_rows += (await ctx.session.execute(text("""
                SELECT r.id, r.name, r.type, r.value, r.ttl, r.source, r.last_seen_at, CAST(:zn AS text) AS zone,
                       CAST(:sid AS uuid) AS server_id, r.name_norm, r.value_norm, r.proxied
                  FROM dns_records r WHERE r.zone_id = :zid AND r.type = 'PTR'
                   AND rtrim(lower(r.name), '.') IN (:rel, :full)
            """), {"zid": z.id, "zn": z.name, "sid": z.server_id, "rel": rel, "full": rp})).all()
        merged: dict[tuple[str, str, str, str], list[tuple[Any, Any, str, bool, str, str]]] = {}
        for r in sorted([*rows, *ptr_rows], key=lambda x: (str(by_id[x.server_id].name) if x.server_id in by_id else "")):
            src = by_id.get(r.server_id)
            if src is None or ctx.in_scope(src, root) is False:
                continue
            ttl_known = types.get(r.server_id) not in _FAKE_TTL
            if not ttl_known:
                fake_ttl.setdefault(groups.get(r.server_id, (None, None))[0] or r.server_id, []).append(src)
            fqdn = r.name if r.name.endswith(".") or r.zone.rstrip(".") in r.name else f"{r.name}.{r.zone.rstrip('.')}"
            if r.type in ("A", "AAAA"):
                a_names.setdefault(root.ip_text, set()).add(_fqdn_norm(fqdn))
            label = f"{fqdn} {r.type} {r.value}"
            key = ctx.add(Evidence(key=f"dns_record:{r.id}", source_type="dns", object_type="dns_record", object_id=r.id,
                                   integration_ref=src.ref, label=label[:300],
                                   payload={"name": fqdn, "type": r.type, "value": r.value, "ttl": r.ttl,
                                            "ttl_known": ttl_known, "zone": r.zone, "server": src.name,
                                            "origin": r.source,
                                            **({"public": True, "proxied": r.proxied}
                                               if is_public(types.get(r.server_id)) else {})},
                                   observed_at=r.last_seen_at, freshness=src.freshness))
            gid = groups.get(r.server_id, (None, None))[0]
            mk = merge_key(gid, r.server_id, r.name_norm, fqdn, r.type, r.value_norm, r.value)
            merged.setdefault(mk, []).append((r, src, key, ttl_known, fqdn, label))
        for mk, items in merged.items():
            r, src, _key, _tk, fqdn, label = items[0]
            rule = "dns.ptr_record" if r.type == "PTR" else "dns.address_record"
            if rule == "dns.address_record" and is_public(types.get(r.server_id)):
                rule = "dns.public_origin" if r.proxied else "dns.public_record"
            known_ttls = [it[0].ttl for it in items if it[3]]
            ttl = max(known_ttls) if known_ttls else None
            servers = ", ".join(sorted(str(it[1].name) for it in items))
            params: dict[str, Any] = {"address": root.ip_text, "name": fqdn, "ttl": ttl, "server": servers}
            if len(items) == 1:
                ctx.find(Finding(rule, "dns_record", label[:300], [_key], subject_id=r.id, match_kind="exact",
                                 params=params, strength=ctx.strength_for(src, root)))
                continue
            gid, gname = groups.get(r.server_id, (None, None))
            params["compare_group"] = gname
            ctx.find(Finding(rule, "dns_record", label[:300], [it[2] for it in items],
                             subject_key=f"dnsgrp:{gid}:{mk[1]}:{mk[2]}:{mk[3]}", match_kind="exact",
                             params=params, strength=ctx.strength_for(src, root)))
    for members in fake_ttl.values():
        uniq = {s.id: s for s in members}
        names = sorted(str(s.name) for s in uniq.values())
        ctx.gap("dns", "ttl_unknown", scope=next(iter(uniq.values())).ref, server=", ".join(names))
    await _cnames(ctx, srcs, a_names)
    if any(is_public(types.get(s.id)) for s in srcs):
        await _public_names(ctx, srcs)
        await _tunnels(ctx, srcs)
    await _adguard(ctx, [s for s in srcs if s.kind == "adguard"])


async def _public_names(ctx: Ctx, srcs: list[Any]) -> None:
    """公開 DNS 上經過 NAT 連到根位址的名稱。NAT 本身由 nat 類別列出，看不到 NAT 的人也看不到這個。"""
    from app.services.public_dns import names_for_host
    if not ctx.allowed("nat"):
        return
    by_name = {s.name: s for s in srcs}
    for root in _addresses(ctx):
        for n in await names_for_host(ctx.session, root.ip_text, root.ip_id):
            if n["via"] != "nat":
                continue                     # 直接指向根位址的，上面的 DNS 記錄已經列了
            src = by_name.get(n["server"])
            ports = ", ".join(str(p) for p in n["ports"]) or None
            key = ctx.add(Evidence(key=f"public_name:{n['name']}:{root.ip_id}", source_type="dns",
                                   object_type="public_name", label=f"{n['name']} → {n['address']}"[:300],
                                   payload={k: n[k] for k in ("name", "address", "proxied", "ambiguous", "ports")},
                                   integration_ref=src.ref if src else None,
                                   freshness=src.freshness if src else "unknown"))
            ctx.find(Finding("dns.public_name", "public_name", f"{n['name']} → {n['address']}"[:300], [key],
                             subject_key=f"public_name:{n['name']}", match_kind="exact",
                             strength="inferred" if n["ambiguous"] else "explicit",
                             params={"address": root.ip_text, "name": n["name"], "public_address": n["address"],
                                     "ports": ports, "server": n["server"]}))


async def _tunnels(ctx: Ctx, srcs: list[Any]) -> None:
    """Cloudflare Tunnel 用到根位址的地方：發布的服務、cloudflared 自己、給 WARP 使用者的私有路由
    （cf_tunnel_ingress 的 host 與 hostname、cf_tunnel_routes 的 network，由 cloudflare_tunnel.load 一起讀）。"""
    from app.services.cloudflare_tunnel import load
    by_id = {s.id: s for s in srcs}
    new = ctx.scenario.new_aip
    for t in await load(ctx.session):
        src = by_id.get(t.server_id)
        if src is None:
            continue
        ref = {"source_type": "dns", "integration_ref": src.ref, "freshness": src.freshness}
        for root in _addresses(ctx):
            if ctx.in_scope(src, root) is False:
                continue
            base = {"address": root.ip_text, "tunnel": t.name, "server": src.name}
            for x in t.services:
                literal = x.host == root.ip_text
                if not x.serves or x.resolved_by == "tunnel_host" or not (
                        literal or (x.target and x.target.ip_id == root.ip_id)):
                    continue
                if literal and x.target is not None and x.target.ip_id != root.ip_id:
                    continue                 # 同一個位址有兩筆（重疊網段），已經確定是另一筆
                name = (x.hostname or "*") + (x.path or "")
                label = f"{name} → {x.service}"[:300]
                key = ctx.add(Evidence(key=f"cf_ingress:{t.id}:{x.position}", object_type="cf_tunnel", label=label,
                                       payload={"tunnel": t.name, "status": t.status, "hostname": x.hostname,
                                                "path": x.path, "service": x.service, "published": x.published}, **ref))
                ctx.find(Finding("dns.tunnel_service" if literal else "dns.tunnel_service_name", "cf_tunnel", label, [key],
                                 subject_id=t.id, subject_key=f"cf_ingress:{t.id}:{name}", match_kind="exact",
                                 strength=ctx.strength_for(src, root) if x.target else "inferred",
                                 params={**base, "name": name, "service": x.service}))
            if t.host is not None and t.host.ip_id == root.ip_id:
                names = sorted({n for x in t.services for n in x.names} | {n.name for n in t.names})
                key = ctx.add(Evidence(key=f"cf_tunnel:{t.id}", object_type="cf_tunnel", object_id=t.id, label=t.name,
                                       payload={"status": t.status, "found_by": t.host_by, "names": names[:50],
                                                "routes": [str(r.network) for r in t.routes][:50],
                                                "connectors": len(t.connectors)}, **ref))
                ctx.find(Finding("dns.tunnel_host", "cf_tunnel", t.name[:300], [key], subject_id=t.id, match_kind="exact",
                                 strength="explicit" if t.host_by in ("manual", "connector") else None,
                                 params={**base, "names": ", ".join(names[:10]) or None, "count": len(names)}))
            for r in t.routes:
                net = ipaddress.ip_network(str(r.network))
                if root.aip not in net or (new in net if new is not None else net.num_addresses > 1):
                    continue
                label = f"{t.name}: {net}"[:300]
                key = ctx.add(Evidence(key=f"cf_route:{r.id}", object_type="cf_tunnel", label=label,
                                       payload={"network": str(net), "comment": r.comment,
                                                "virtual_network": r.virtual_network}, **ref))
                ctx.find(Finding("dns.tunnel_route", "cf_tunnel", label, [key], subject_id=t.id,
                                 subject_key=f"cf_route:{t.id}:{net}", match_kind="range_contains",
                                 strength=ctx.strength_for(src, root), params={**base, "network": str(net)}))


def _fqdn_norm(name: str) -> str:
    return (name or "").strip().rstrip(".").lower()


#: CNAME 鏈最多追幾層（RFC 沒有上限，但實務上超過幾層就是設定錯誤或迴圈）
CNAME_MAX_DEPTH = 8


async def _cnames(ctx: Ctx, srcs: list[Any], a_names: dict[str, set[str]]) -> None:
    """經 CNAME 指到舊位址的名稱（2026-10-21 稽核：以前不分青紅皂白寫「沒有保存 CNAME」，
    其實存了，而且漏掉 amviz → kvm → 舊位址這種別名）。一層一層往回追，有走過的就不再走（迴圈）。
    來源一筆 CNAME 都沒有時才說沒有 CNAME 資料。"""
    server_ids = [s.id for s in srcs if s.kind != "adguard"]
    if not server_ids:
        return
    rows = (await ctx.session.execute(text("""
        SELECT r.id, r.name, r.value, r.last_seen_at, z.name AS zone, z.server_id
          FROM dns_records r JOIN dns_zones z ON z.id = r.zone_id
         WHERE upper(r.type) = 'CNAME' AND z.server_id = ANY(:ids)
    """), {"ids": server_ids})).all()
    if not rows:
        ctx.gap("dns", "dns_cname_not_collected", affected="dns")
        return
    by_id = {s.id: s for s in srcs}
    pointing: dict[str, list[tuple[str, Any]]] = {}        # 目標名稱 → [(別名, 記錄)]
    for r in rows:
        zone = _fqdn_norm(r.zone)
        alias = _fqdn_norm(r.name)
        if alias in ("", "@"):
            alias = zone
        elif not (alias == zone or alias.endswith("." + zone)):
            alias = f"{alias}.{zone}"
        target = _fqdn_norm(r.value)
        if target and "." not in target:                   # 相對名稱：補上所在的 zone
            target = f"{target}.{zone}"
        pointing.setdefault(target, []).append((alias, r))
    for root in _addresses(ctx):
        starts = sorted(a_names.get(root.ip_text, set()))
        seen: set[str] = set(starts)
        frontier = [(n, n, [n]) for n in starts]            # (目前名稱, 最後的 A 記錄名稱, 走過的路)
        found: dict[str, tuple[str, list[str], list[Any]]] = {}
        depth = 0
        while frontier and depth < CNAME_MAX_DEPTH:
            depth += 1
            nxt = []
            for name, origin, path in frontier:
                for alias, r in pointing.get(name, []):
                    src = by_id.get(r.server_id)
                    if src is None or ctx.in_scope(src, root) is False:
                        continue
                    if alias in found:
                        found[alias][2].append((r, src))
                        continue
                    if alias in seen:
                        continue                            # 迴圈或已經是 A 記錄本身
                    seen.add(alias)
                    found[alias] = (origin, [*path, alias], [(r, src)])
                    nxt.append((alias, origin, [*path, alias]))
            frontier = nxt
        for alias in sorted(found):
            origin, path, recs = found[alias]
            keys = []
            for r, src in recs:
                keys.append(ctx.add(Evidence(
                    key=f"dns_record:{r.id}", source_type="dns", object_type="dns_record", object_id=r.id,
                    integration_ref=src.ref, label=f"{alias} CNAME {_fqdn_norm(r.value)}"[:300],
                    payload={"name": alias, "type": "CNAME", "value": r.value, "zone": r.zone, "server": src.name},
                    observed_at=r.last_seen_at, freshness=src.freshness)))
            ctx.find(Finding("dns.cname_chain", "dns_record", f"{alias} → {origin}"[:300], keys,
                             subject_key=f"cname:{alias}", match_kind="exact",
                             params={"address": root.ip_text, "name": alias, "target": origin,
                                     "path": " → ".join(reversed(path)),
                                     "server": ", ".join(sorted({str(src.name) for _r, src in recs}))}))


async def _adguard(ctx: Ctx, srcs: list[Any]) -> None:
    """AdGuard 的 DNS 改寫與用戶端設定只寫進主機名稱觀測（來源 adguard），沒有另存記錄：
    觀測對到根位址就表示 AdGuard 設定裡有這個位址，改址時要一起改（2026-10-08 補上）。"""
    if not srcs:
        return
    for root in _addresses(ctx):
        for o in (await ctx.session.execute(text("""
            SELECT ip_id, hostname, observed_at FROM ip_hostname_observations WHERE ip_id = :id AND source = 'adguard'
        """), {"id": root.ip_id})).all():
            src = srcs[0] if len(srcs) == 1 else None
            key = ctx.add(Evidence(key=f"adguard:{root.ip_id}", source_type="dns", object_type="adguard_entry",
                                   label=f"{o.hostname} → {root.ip_text}"[:300],
                                   payload={"hostname": o.hostname, "address": root.ip_text,
                                            "instances": [s.name for s in srcs]},
                                   integration_ref=src.ref if src else None, observed_at=o.observed_at,
                                   freshness=src.freshness if src else "unknown"))
            ctx.find(Finding("dns.adguard_entry", "adguard_entry", f"{o.hostname} → {root.ip_text}"[:300], [key],
                             subject_key=f"adguard:{root.ip_id}", match_kind="exact",
                             params={"address": root.ip_text, "name": o.hostname},
                             strength=ctx.strength_for(src, root) if src else "inferred"))


# ─────────────────── DHCP ───────────────────

async def dhcp(ctx: Ctx) -> None:
    srcs = ctx.sources_of("dhcp")
    if not srcs or not ctx.allowed("dhcp"):
        return
    # 只有 ISOinsight 知道租約到期時間；其他來源只知道最近一次看到。
    # 只在這次真的有租約相關的發現時才列（2026-10-21：每次都出現就成了雜訊）
    lease_gap = any("lease_expiry" not in s.capabilities for s in srcs)
    before = len(ctx.findings)
    await _dhcp_body(ctx, srcs)
    if lease_gap and any("lease" in f.rule_id for f in ctx.findings[before:]):
        ctx.gap("dhcp", "dhcp_lease_expiry_unknown", affected="dhcp")


async def _dhcp_body(ctx: Ctx, srcs: list[Any]) -> None:
    v6_kinds = {s.kind for s in srcs if "ipv4_only" in s.capabilities}
    sc = ctx.scenario
    if any(r.aip.version == 6 for r in ctx.roots) or (sc.new_aip is not None and sc.new_aip.version == 6):
        for k in sorted(v6_kinds):
            ctx.gap("dhcp", "source_ipv4_only", source=k, affected="dhcp")
    since = ctx.now - LEASE_WINDOW

    async def reservations(addr: str) -> list[Any]:
        return list((await ctx.session.execute(text(f"""
            SELECT id, ip, mac, hostname, source_type, source_id, source_name, synced_at FROM dhcp_reservations
             WHERE {_CAST_INET.format(c="ip")} = CAST(:ip AS inet)
        """), {"ip": addr})).all())  # noqa: S608

    async def pools(aip: Any) -> list[Any]:
        rows = (await ctx.session.execute(text(
            "SELECT id, start_ip, end_ip, source_type, source_id, source_name, family, synced_at FROM dhcp_pool_ranges"
        ))).all()
        return [r for r in rows if value_match(f"{r.start_ip}-{r.end_ip}", aip)]

    async def iso_leases(addr: str, subnet_id: Any) -> list[Any]:
        """ISOinsight 生效中的租約（到期時間在現在之後，或沒有到期時間＝未知）。只看配對到這個子網路的。"""
        return list((await ctx.session.execute(text("""
            SELECT id, source_id, mac, name, start_at, end_at, lease_observed_at FROM isoinsight_leases
             WHERE ip = CAST(:ip AS inet) AND subnet_id = :sid AND (end_at IS NULL OR end_at > :now)
             ORDER BY lease_observed_at DESC LIMIT 20
        """), {"ip": addr, "sid": subnet_id, "now": ctx.now})).all())

    def ev_iso(ls: Any, label: str) -> str:
        src = ctx.source("isoinsight", ls.source_id)
        return ctx.add(Evidence(key=f"isoinsight_lease:{ls.id}", source_type="dhcp", object_type="dhcp_lease",
                                object_id=ls.id, integration_ref=f"isoinsight:{ls.source_id}", label=label,
                                payload={"source": src.name if src else "isoinsight", "mac": ls.mac, "name": ls.name,
                                         "start": ls.start_at.isoformat() if ls.start_at else None,
                                         "end": ls.end_at.isoformat() if ls.end_at else None,
                                         "expiry_known": ls.end_at is not None},
                                observed_at=ls.lease_observed_at, freshness=src.freshness if src else "unknown"))

    has_iso = any(s.kind == "isoinsight" for s in srcs)
    has_scope_options = any("scope_options" in s.capabilities for s in srcs)

    async def scope_options(root: TargetAddr) -> None:
        """DHCP 範圍設定裡發給用戶端的閘道／DNS／NTP／WINS，或發 DHCP 的介面位址就是這個位址（Technitium 的範圍鏡像）。
        只看啟用中的範圍。"""
        rows = (await ctx.session.execute(text("""
            SELECT id, server_id, name, subnet_cidr, synced_at,
                   router = CAST(:ip AS inet) AS is_router,
                   CAST(:ip AS inet) = ANY(COALESCE(dns_servers, '{}')) AS is_dns,
                   CAST(:ip AS inet) = ANY(COALESCE(ntp_servers, '{}')) AS is_ntp,
                   CAST(:ip AS inet) = ANY(COALESCE(wins_servers, '{}')) AS is_wins,
                   server_address = CAST(:ip AS inet) AS is_server
              FROM technitium_dhcp_scopes
             WHERE enabled AND (router = CAST(:ip AS inet) OR server_address = CAST(:ip AS inet)
                   OR CAST(:ip AS inet) = ANY(COALESCE(dns_servers, '{}'))
                   OR CAST(:ip AS inet) = ANY(COALESCE(ntp_servers, '{}'))
                   OR CAST(:ip AS inet) = ANY(COALESCE(wins_servers, '{}')))
             ORDER BY name
        """), {"ip": root.ip_text})).all()
        for r in rows:
            src = ctx.source("technitium", r.server_id)
            key = ctx.add(Evidence(key=f"technitium_scope:{r.id}", source_type="dhcp", object_type="dhcp_scope",
                                   object_id=r.id, integration_ref=f"technitium:{r.server_id}",
                                   label=f"{r.name} {r.subnet_cidr or ''}".strip(),
                                   payload={"source": src.name if src else "technitium", "scope": r.name,
                                            "subnet": r.subnet_cidr},
                                   observed_at=r.synced_at, freshness=src.freshness if src else "unknown"))
            # server：Technitium 在這個範圍發 DHCP 用的介面位址（改了，這個範圍沒有人發位址）
            for opt, hit in (("router", r.is_router), ("dns", r.is_dns), ("ntp", r.is_ntp), ("wins", r.is_wins),
                             ("server", r.is_server)):
                if not hit:
                    continue
                ctx.find(Finding("dhcp.scope_router" if opt == "router" else "dhcp.scope_option", "dhcp_scope",
                                 f"{r.name} ({opt})", [key], subject_id=r.id, subject_key=opt, match_kind="exact",
                                 params={"address": root.ip_text, "option": opt, "scope": r.name,
                                         "subnet": r.subnet_cidr or "", "source": src.name if src else ""},
                                 strength=ctx.strength_for(src, root)))
        # Check Point 閘道的 DHCP 伺服器（Gaia API 第二階段）：子網路設定裡發給用戶端的預設閘道與 DNS
        for r in (await ctx.session.execute(text("""
            SELECT s.id, s.target_id, s.subnet_cidr, s.synced_at, t.name AS gw_name,
                   s.default_gateway = CAST(:ip AS inet) AS is_router,
                   CAST(:ip AS inet) = ANY(COALESCE(s.dns_servers, '{}')) AS is_dns
              FROM checkpoint_dhcp_subnets s JOIN checkpoint_gaia_targets t ON t.id = s.target_id
             WHERE s.enabled AND t.enabled AND t.sync_dhcp
               AND (s.default_gateway = CAST(:ip AS inet) OR CAST(:ip AS inet) = ANY(COALESCE(s.dns_servers, '{}')))
             ORDER BY t.name, s.subnet_cidr
        """), {"ip": root.ip_text})).all():
            src = ctx.source("checkpoint", r.target_id)
            label = f"{r.gw_name} {r.subnet_cidr}"
            key = ctx.add(Evidence(key=f"checkpoint_dhcp:{r.id}", source_type="dhcp", object_type="dhcp_scope",
                                   object_id=r.id, integration_ref=f"checkpoint:{r.target_id}", label=label,
                                   payload={"source": src.name if src else r.gw_name, "scope": r.subnet_cidr,
                                            "subnet": r.subnet_cidr},
                                   observed_at=r.synced_at, freshness=src.freshness if src else "unknown"))
            for opt, hit in (("router", r.is_router), ("dns", r.is_dns)):
                if not hit:
                    continue
                ctx.find(Finding("dhcp.scope_router" if opt == "router" else "dhcp.scope_option", "dhcp_scope",
                                 f"{label} ({opt})", [key], subject_id=r.id, subject_key=opt, match_kind="exact",
                                 params={"address": root.ip_text, "option": opt, "scope": r.subnet_cidr,
                                         "subnet": r.subnet_cidr, "source": src.name if src else r.gw_name},
                                 strength=ctx.strength_for(src, root)))

    def ev_res(r: Any, root: TargetAddr | None) -> str:
        src = ctx.source(r.source_type, r.source_id)
        return ctx.add(Evidence(key=f"dhcp_reservation:{r.id}", source_type="dhcp", object_type="dhcp_reservation",
                                object_id=r.id, integration_ref=f"{r.source_type}:{r.source_id}",
                                label=f"{r.ip} {r.mac or ''} {r.hostname or ''}".strip(),
                                payload={"ip": r.ip, "mac": r.mac, "hostname": r.hostname,
                                         "source": r.source_name or r.source_type},
                                observed_at=r.synced_at, freshness=src.freshness if src else "unknown"))

    for root in _addresses(ctx):
        for r in await reservations(root.ip_text):
            src = ctx.source(r.source_type, r.source_id)
            if ctx.in_scope(src, root) is False:
                continue
            key = ev_res(r, root)
            ctx.find(Finding("dhcp.reservation", "dhcp_reservation", f"{r.ip} {r.mac or ''}".strip(), [key],
                             subject_id=r.id, match_kind="exact",
                             params={"address": root.ip_text, "mac": r.mac or "", "source": r.source_name or ""},
                             strength=ctx.strength_for(src, root)))
        for ls in (await ctx.session.execute(text("""
            SELECT id, source_type, source_id, first_seen_at, last_seen_at FROM dhcp_lease_sightings
             WHERE ip_address_id = :id AND last_seen_at >= :since
        """), {"id": root.ip_id, "since": since})).all():
            src = ctx.source(ls.source_type, ls.source_id)
            key = ctx.add(Evidence(key=f"dhcp_lease:{ls.id}", source_type="dhcp", object_type="dhcp_lease",
                                   object_id=ls.id, integration_ref=f"{ls.source_type}:{ls.source_id}",
                                   label=root.ip_text, payload={"source": src.name if src else ls.source_type,
                                                                "expiry_known": False},
                                   observed_at=ls.last_seen_at, freshness=src.freshness if src else "unknown"))
            ctx.find(Finding("dhcp.active_lease", "dhcp_lease", root.ip_text, [key], subject_id=ls.id,
                             match_kind="exact", params={"address": root.ip_text,
                                                         "last_seen": ls.last_seen_at.isoformat()}))
        for ls in (await iso_leases(root.ip_text, root.subnet_id)) if has_iso else []:
            src = ctx.source("isoinsight", ls.source_id)
            if src is None or ctx.in_scope(src, root) is False:
                continue
            key = ev_iso(ls, root.ip_text)
            ctx.find(Finding("dhcp.active_lease_until" if ls.end_at else "dhcp.active_lease", "dhcp_lease",
                             root.ip_text, [key], subject_id=ls.id, match_kind="exact",
                             params={"address": root.ip_text, "last_seen": ls.lease_observed_at.isoformat(),
                                     "until": ls.end_at.isoformat() if ls.end_at else None},
                             strength=ctx.strength_for(src, root)))
        for p in await pools(root.aip):
            src = ctx.source(p.source_type, p.source_id)
            if ctx.in_scope(src, root) is False:
                continue
            key = ctx.add(Evidence(key=f"dhcp_pool:{p.id}", source_type="dhcp", object_type="dhcp_pool", object_id=p.id,
                                   integration_ref=f"{p.source_type}:{p.source_id}", label=f"{p.start_ip}-{p.end_ip}",
                                   payload={"source": p.source_name or p.source_type}, observed_at=p.synced_at,
                                   freshness=src.freshness if src else "unknown"))
            ctx.find(Finding("dhcp.pool_member", "dhcp_pool", f"{p.start_ip}-{p.end_ip}", [key], subject_id=p.id,
                             match_kind="range_contains", params={"address": root.ip_text}))
        if has_scope_options:
            await scope_options(root)

    if not ctx.is_renumber or sc.new_aip is None:
        return
    root = ctx.roots[0]
    # 新位址的範圍判斷看「目標子網路」，不是舊位址的子網路：重疊網段裡另一個單位的 DHCP
    # 保留或集區同一個位址，不可以擋這邊的改址；整合沒設範圍又重疊時降為推定並記資料不足
    new_overlap = (await ctx.session.execute(text(
        "SELECT count(*) FROM subnets WHERE archived_at IS NULL AND cidr >>= CAST(:ip AS inet)"),
        {"ip": sc.new_ip})).scalar_one() > 1

    def new_in_scope(src: Any) -> bool | None:
        if src is None or not src.scope_subnet_ids:
            return None
        return str(sc.target_subnet_id) in src.scope_subnet_ids

    def new_strength(src: Any) -> str | None:
        if new_in_scope(src) is None and new_overlap:
            ctx.gap("scope", "scope_unset_overlap", scope=src.ref if src else None,
                    source=src.name if src else "", address=sc.new_ip or "")
            return "inferred"
        return None

    for r in await reservations(sc.new_ip or ""):
        src = ctx.source(r.source_type, r.source_id)
        if new_in_scope(src) is False:
            continue
        key = ev_res(r, None)
        same = bool(r.mac and root.mac and r.mac.replace("-", ":").lower() == root.mac.lower())
        ctx.find(Finding("dhcp.new_ip_reserved_same_mac" if same else "dhcp.new_ip_reserved", "dhcp_reservation",
                         f"{r.ip} {r.mac or ''}".strip(), [key], subject_id=r.id, match_kind="exact",
                         params={"address": sc.new_ip, "mac": r.mac or "", "hostname": r.hostname or ""},
                         strength=new_strength(src)))
    new_objs = (await ctx.session.execute(text(
        "SELECT id FROM ip_addresses WHERE subnet_id = :sid AND ip = CAST(:ip AS inet)"),
        {"sid": sc.target_subnet_id, "ip": sc.new_ip})).scalars().all()
    if not new_objs and any("unmatched_leases" not in s.capabilities for s in srcs):
        # 對不上 IP 物件的租約不會留下任何記錄：沒有物件就無法從租約判斷這個位址有沒有人用（缺口 G9）。
        # ISOinsight 例外：它連對不到記錄的租約都留著（下面會查）
        ctx.gap("dhcp", "dhcp_lease_unmatched_not_stored", address=sc.new_ip, affected="new_ip")
    for ls in (await iso_leases(sc.new_ip or "", sc.target_subnet_id)) if has_iso else []:
        src = ctx.source("isoinsight", ls.source_id)
        if src is None:
            continue
        key = ev_iso(ls, sc.new_ip or "")
        ctx.find(Finding("dhcp.new_ip_leased_until" if ls.end_at else "dhcp.new_ip_leased", "dhcp_lease",
                         sc.new_ip or "", [key], subject_id=ls.id, match_kind="exact",
                         params={"address": sc.new_ip, "last_seen": ls.lease_observed_at.isoformat(),
                                 "until": ls.end_at.isoformat() if ls.end_at else None}))
    for oid in new_objs:
        for ls in (await ctx.session.execute(text("""
            SELECT id, source_type, source_id, last_seen_at FROM dhcp_lease_sightings
             WHERE ip_address_id = :id AND last_seen_at >= :since
        """), {"id": oid, "since": since})).all():
            src = ctx.source(ls.source_type, ls.source_id)
            key = ctx.add(Evidence(key=f"dhcp_lease:{ls.id}", source_type="dhcp", object_type="dhcp_lease",
                                   object_id=ls.id, integration_ref=f"{ls.source_type}:{ls.source_id}",
                                   label=sc.new_ip or "", payload={"source": src.name if src else ls.source_type},
                                   observed_at=ls.last_seen_at, freshness=src.freshness if src else "unknown"))
            ctx.find(Finding("dhcp.new_ip_leased", "dhcp_lease", sc.new_ip or "", [key], subject_id=ls.id,
                             match_kind="exact", params={"address": sc.new_ip,
                                                         "last_seen": ls.last_seen_at.isoformat()}))
    for p in await pools(sc.new_aip):
        src = ctx.source(p.source_type, p.source_id)
        if new_in_scope(src) is False:
            continue
        key = ctx.add(Evidence(key=f"dhcp_pool:{p.id}", source_type="dhcp", object_type="dhcp_pool", object_id=p.id,
                               integration_ref=f"{p.source_type}:{p.source_id}", label=f"{p.start_ip}-{p.end_ip}",
                               payload={"source": p.source_name or p.source_type}, observed_at=p.synced_at,
                               freshness=src.freshness if src else "unknown"))
        ctx.find(Finding("dhcp.new_ip_in_pool", "dhcp_pool", f"{p.start_ip}-{p.end_ip}", [key], subject_id=p.id,
                         match_kind="range_contains", params={"address": sc.new_ip}, strength=new_strength(src)))


async def dhcp_observed(ctx: Ctx) -> None:
    """掃描代理的 DHCP 探測：看到這個位址在發 DHCP，或 DHCP 回應把它當預設閘道發給用戶端。

    跟 DHCP 整合無關（沒設任何 DHCP 整合也會有），所以獨立一支。只看同一個 VRF 的子網路裡的目擊，
    重疊網段裡同一個位址是別台；太久沒再看到的不算；閘道位址不在目擊所屬子網路裡的不算閘道。
    """
    since = ctx.now - LEASE_WINDOW
    for root in _addresses(ctx):
        for r in (await ctx.session.execute(text("""
            SELECT d.id, d.subnet_id, s.cidr::text AS cidr, host(d.server_ip) AS server, host(d.router) AS router,
                   COALESCE(d.router <<= s.cidr, false) AS router_on_link, d.via_relay, d.last_seen_at
              FROM dhcp_sightings d JOIN subnets s ON s.id = d.subnet_id
             WHERE (d.server_ip = CAST(:ip AS inet) OR d.router = CAST(:ip AS inet))
               AND d.last_seen_at >= :since AND s.archived_at IS NULL
               AND s.vrf_id IS NOT DISTINCT FROM :vrf
             ORDER BY d.last_seen_at DESC LIMIT 50
        """), {"ip": root.ip_text, "since": since, "vrf": root.vrf_id})).all():
            if not ctx.can_see("subnet", r.subnet_id):
                continue
            vis = ("subnet", r.subnet_id)
            key = ctx.add(Evidence(key=f"dhcp_sighting:{r.id}", source_type="activity", object_type="dhcp_sighting",
                                   object_id=r.id, label=f"{r.server} ({r.cidr})",
                                   payload={"server": r.server, "router": r.router, "via_relay": r.via_relay},
                                   observed_at=r.last_seen_at, freshness="current", visibility=vis))
            p = {"address": root.ip_text, "server": r.server, "subnet": r.cidr, "last_seen": r.last_seen_at.isoformat()}
            if norm_ip(r.server) == root.aip:
                ctx.find(Finding("dhcp.observed_server", "dhcp_sighting", r.cidr, [key], subject_id=r.id,
                                 subject_key="server", match_kind="exact", params=p, visibility=vis))
            # 預設閘道一定在用戶端的子網路裡；不在的是代理把別的網段的回應算到這裡，不當成這裡的閘道
            if r.router and r.router_on_link and norm_ip(r.router) == root.aip:
                ctx.find(Finding("dhcp.observed_router", "dhcp_sighting", r.cidr, [key], subject_id=r.id,
                                 subject_key="router", match_kind="exact", params=p, visibility=vis))


# ─────────────────── 防火牆 ───────────────────

class _FwScope:
    """一台防火牆（FortiGate 再分 VDOM、Palo Alto 分 vsys）的物件與規則，正規化成同一種形狀。

    物件名稱只在同一個範圍內有意義：兩台防火牆剛好有同名的別名，不可以混在一起（M0 缺口 G13）。
    """

    def __init__(self, vendor: str, fw_id: uuid.UUID, fw_name: str, partition: str | None = None) -> None:
        self.vendor, self.fw_id, self.fw_name, self.partition = vendor, fw_id, fw_name, partition
        self.groups: dict[str, list[str]] = {}
        self.objects: dict[str, dict[str, Any]] = {}      # name → {id, descr, enabled, type}
        self.rules: list[dict[str, Any]] = []
        self.dynamic_objects: int = 0
        self.iface_nets: bool = False

    @property
    def ref(self) -> str:
        return f"{self.vendor}:{self.fw_id}"

    @property
    def label(self) -> str:
        return f"{self.fw_name}/{self.partition}" if self.partition else self.fw_name


def _split_names(v: Any) -> list[str]:
    s = str(v or "").strip()
    if not s:
        return []
    return [p.strip() for p in s.split(",") if p.strip()]


def _truthy(v: Any) -> bool:
    return str(v).strip().lower() in ("1", "true", "yes", "on")


_DYNAMIC_ALIAS = frozenset({"url", "urltable", "urltable_ports", "geoip", "asn", "dynipv6host", "external",
                            "authgroup", "mac", "internal"})


async def _load_firewalls(ctx: Ctx) -> list[_FwScope]:
    from app.models.firewall import OPNsenseFirewall, OPNsenseSyncedAlias
    from app.models.firewall_rule import OPNsenseRule
    from app.models.fortigate import FortiGateAddressObject, FortiGateFirewall, FortiGatePolicy
    from app.models.mikrotik import MikroTikAddressList, MikroTikRouter, MikroTikRule
    from app.models.paloalto import PaloAltoAddressObject, PaloAltoFirewall, PaloAltoPolicy
    from app.models.pfsense import PfSenseFirewall, PfSenseSyncedAlias

    enabled = {(s.kind, s.id) for s in ctx.sources_of("firewall")}
    scopes: dict[tuple[str, Any, str | None], _FwScope] = {}

    def scope(vendor: str, fw_id: Any, name: str, part: str | None = None) -> _FwScope:
        k = (vendor, fw_id, part)
        if k not in scopes:
            scopes[k] = _FwScope(vendor, fw_id, name, part)
        return scopes[k]

    s = ctx.session
    # OPNsense
    opn = {f.id: f.name for f in (await s.execute(select(OPNsenseFirewall))).scalars().all()
           if ("opnsense", f.id) in enabled}
    for a in (await s.execute(select(OPNsenseSyncedAlias))).scalars().all():
        if a.firewall_id not in opn:
            continue
        sc = scope("opnsense", a.firewall_id, opn[a.firewall_id])
        if (a.alias_type or "").lower() in _DYNAMIC_ALIAS:
            sc.dynamic_objects += 1
            continue
        if (a.alias_type or "").lower() == "port":
            continue
        sc.groups[a.name] = [str(x) for x in (a.content or [])]
        sc.objects[a.name] = {"id": a.id, "descr": (a.description or "")[:120], "enabled": a.enabled,
                              "type": a.alias_type, "members": len(a.content or [])}
    for r in (await s.execute(select(OPNsenseRule))).scalars().all():
        if r.firewall_id not in opn:
            continue
        raw = r.raw or {}
        scope("opnsense", r.firewall_id, opn[r.firewall_id]).rules.append({
            "id": r.id, "key": None, "label": (r.description or f"#{r.sequence or ''}")[:120],
            "detail": _rule_detail(r.interface, r.protocol, r.destination_port),
            "src": [r.source_net] if r.source_net else [], "dst": [r.destination_net] if r.destination_net else [],
            "src_not": _truthy(raw.get("source_not")), "dst_not": _truthy(raw.get("destination_not")),
            "enabled": bool(r.enabled), "action": r.action, "interface": r.interface,
            "observed": r.last_synced_at})
    # pfSense
    pfs = {f.id: f for f in (await s.execute(select(PfSenseFirewall))).scalars().all() if ("pfsense", f.id) in enabled}
    for a in (await s.execute(select(PfSenseSyncedAlias))).scalars().all():
        if a.firewall_id not in pfs:
            continue
        sc = scope("pfsense", a.firewall_id, pfs[a.firewall_id].name)
        if (a.alias_type or "").lower() in _DYNAMIC_ALIAS:
            sc.dynamic_objects += 1
            continue
        if (a.alias_type or "").lower() == "port":
            continue
        sc.groups[a.name] = [str(x) for x in (a.members or [])]
        sc.objects[a.name] = {"id": a.id, "descr": (a.descr or "")[:120], "enabled": True, "type": a.alias_type,
                              "members": len(a.members or [])}
    for fw in pfs.values():
        sc = scope("pfsense", fw.id, fw.name)
        for pos, r in enumerate(fw.rules or []):
            if not isinstance(r, dict):
                continue

            def side(v: Any) -> tuple[list[str], bool]:
                if isinstance(v, dict):
                    vals = [str(v[k]) for k in ("address", "network") if v.get(k) not in (None, "")]
                    return vals, "not" in v
                return ([str(v)] if v not in (None, "") else []), False
            sv, sn = side(r.get("source"))
            dv, dn = side(r.get("destination"))
            sc.rules.append({"id": None, "key": str(r.get("tracker") or f"#{pos}"),
                             "label": str(r.get("descr") or f"#{pos}")[:120], "src": sv, "dst": dv,
                             "src_not": sn, "dst_not": dn, "enabled": not r.get("disabled"),
                             "action": r.get("type"), "interface": r.get("interface"), "observed": None})
    # FortiGate（物件與政策都以 VDOM 為範圍）
    fgs = {f.id: f.name for f in (await s.execute(select(FortiGateFirewall))).scalars().all()
           if ("fortigate", f.id) in enabled}
    for o in (await s.execute(select(FortiGateAddressObject))).scalars().all():
        if o.firewall_id not in fgs:
            continue
        sc = scope("fortigate", o.firewall_id, fgs[o.firewall_id], o.vdom)
        members = [str(x) for x in (o.members or [])] if o.kind == "group" else ([str(o.value)] if o.value else [])
        if o.kind != "group" and o.value and norm_ip(o.value) is None and not _is_net(o.value):
            sc.dynamic_objects += 1
        sc.groups[o.name] = members
        sc.objects[o.name] = {"id": o.id, "descr": (o.comment or "")[:120], "enabled": True, "type": o.kind,
                              "members": len(members)}
    for p in (await s.execute(select(FortiGatePolicy))).scalars().all():
        if p.firewall_id not in fgs:
            continue
        raw = p.raw or {}
        scope("fortigate", p.firewall_id, fgs[p.firewall_id], p.vdom).rules.append({
            "id": p.id, "key": None, "label": (p.name or f"policy {p.policyid}")[:120],
            "src": _split_names(p.srcaddr), "dst": _split_names(p.dstaddr),
            "src_not": str(raw.get("srcaddr-negate", "")).lower() == "enable",
            "dst_not": str(raw.get("dstaddr-negate", "")).lower() == "enable",
            "enabled": (p.status or "enable") != "disable", "action": p.action,
            "interface": f"{p.srcintf or ''}->{p.dstintf or ''}", "observed": p.last_sync_at})
    # Palo Alto（以 vsys 為範圍）
    pas = {f.id: f.name for f in (await s.execute(select(PaloAltoFirewall))).scalars().all()
           if ("paloalto", f.id) in enabled}
    for o in (await s.execute(select(PaloAltoAddressObject))).scalars().all():
        if o.firewall_id not in pas:
            continue
        sc = scope("paloalto", o.firewall_id, pas[o.firewall_id], o.vsys)
        members = [str(x) for x in (o.members or [])] if o.kind == "group" else ([str(o.value)] if o.value else [])
        if o.kind != "group" and o.value and norm_ip(o.value) is None and not _is_net(o.value):
            sc.dynamic_objects += 1
        sc.groups[o.name] = members
        sc.objects[o.name] = {"id": o.id, "descr": (o.description or "")[:120], "enabled": True, "type": o.kind,
                              "members": len(members)}
    for p in (await s.execute(select(PaloAltoPolicy))).scalars().all():
        if p.firewall_id not in pas:
            continue
        raw = p.raw or {}
        scope("paloalto", p.firewall_id, pas[p.firewall_id], p.vsys).rules.append({
            "id": p.id, "key": None, "label": p.name[:120], "src": _split_names(p.source),
            "dst": _split_names(p.destination),
            "src_not": str(raw.get("negate-source", "")).lower() == "yes",
            "dst_not": str(raw.get("negate-destination", "")).lower() == "yes",
            "enabled": not p.disabled, "action": p.action,
            "interface": f"{p.from_zone or ''}->{p.to_zone or ''}", "observed": p.last_sync_at})
    # Sophos（沒有 vsys／VDOM，一台一個範圍）。IP Host 的清單型（IPList）是逗號分隔的多個位址
    from app.models.sophos import SophosFirewall, SophosHostObject, SophosRule
    sps = {f.id: f.name for f in (await s.execute(select(SophosFirewall))).scalars().all()
           if ("sophos", f.id) in enabled}
    for o in (await s.execute(select(SophosHostObject))).scalars().all():
        if o.firewall_id not in sps:
            continue
        sc = scope("sophos", o.firewall_id, sps[o.firewall_id])
        if o.kind == "group":
            members = [str(x) for x in (o.members or [])]
        elif o.obj_type == "IPList":
            members = [x.strip() for x in (o.value or "").split(",") if x.strip()]
        else:
            members = [str(o.value)] if o.value else []
        if o.kind != "group" and any(norm_ip(m) is None and not _is_net(m) for m in members):
            sc.dynamic_objects += 1          # FQDN、範圍：只看名稱判斷不了
        sc.groups[o.name] = members
        sc.objects[o.name] = {"id": o.id, "descr": (o.description or "")[:120], "enabled": True, "type": o.kind,
                              "members": len(members)}
    for p in (await s.execute(select(SophosRule))).scalars().all():
        if p.firewall_id not in sps:
            continue
        scope("sophos", p.firewall_id, sps[p.firewall_id]).rules.append({
            "id": p.id, "key": None, "label": p.name[:120], "src": _split_names(p.source),
            "dst": _split_names(p.destination), "src_not": False, "dst_not": False,
            "enabled": not p.disabled, "action": p.action,
            "interface": f"{p.source_zones or ''}->{p.dest_zones or ''}", "observed": p.last_sync_at})
    # VyOS（群組名稱在規則裡寫成 group:<名稱>）與 OpenWrt（ipset 寫成 ipset:<名稱>）：一台一個範圍
    from app.models.openwrt import OpenWrtIPSet, OpenWrtRouter, OpenWrtRule
    from app.models.vyos import VyOSGroup, VyOSRouter, VyOSRule
    vys = {f.id: f.name for f in (await s.execute(select(VyOSRouter))).scalars().all() if ("vyos", f.id) in enabled}
    for g in (await s.execute(select(VyOSGroup))).scalars().all():
        if g.router_id not in vys or g.kind == "port-group":
            continue
        sc = scope("vyos", g.router_id, vys[g.router_id])
        members = [str(x) for x in (g.members or [])]
        if g.kind == "domain-group":
            sc.dynamic_objects += 1
        sc.groups[f"group:{g.name}"] = members
        sc.objects[f"group:{g.name}"] = {"id": g.id, "descr": (g.description or "")[:120], "enabled": True,
                                         "type": g.kind, "members": len(members)}
    for p in (await s.execute(select(VyOSRule))).scalars().all():
        if p.router_id not in vys:
            continue
        raw = p.raw or {}
        scope("vyos", p.router_id, vys[p.router_id]).rules.append({
            "id": p.id, "key": None, "label": (p.description or f"{p.ruleset} {p.number}")[:120],
            "src": _split_names(p.source), "dst": _split_names(p.destination),
            "src_not": str((raw.get("source") or {}).get("address") or "").startswith("!"),
            "dst_not": str((raw.get("destination") or {}).get("address") or "").startswith("!"),
            "enabled": not p.disabled, "action": p.action, "interface": p.ruleset, "observed": p.last_sync_at})
    ows = {f.id: f.name for f in (await s.execute(select(OpenWrtRouter))).scalars().all() if ("openwrt", f.id) in enabled}
    for x in (await s.execute(select(OpenWrtIPSet))).scalars().all():
        if x.router_id not in ows:
            continue
        sc = scope("openwrt", x.router_id, ows[x.router_id])
        members = [str(m).split(",")[0] for m in (x.members or [])]
        sc.groups[f"ipset:{x.name}"] = members
        sc.objects[f"ipset:{x.name}"] = {"id": x.id, "descr": "", "enabled": True, "type": "ipset",
                                         "members": len(members)}
    for p in (await s.execute(select(OpenWrtRule))).scalars().all():
        if p.router_id not in ows:
            continue
        scope("openwrt", p.router_id, ows[p.router_id]).rules.append({
            "id": p.id, "key": None, "label": (p.name or p.section)[:120], "src": _split_names(p.source),
            "dst": _split_names(p.destination), "src_not": False, "dst_not": False, "enabled": not p.disabled,
            "action": p.target, "interface": f"{p.src_zone or ''}->{p.dest_zone or ''}", "observed": p.last_sync_at})
    # Check Point（物件與規則以網域為範圍；單一管理伺服器是空網域）
    from app.models.checkpoint import CheckPointObject, CheckPointRule, CheckPointServer
    cps = {f.id: f.name for f in (await s.execute(select(CheckPointServer))).scalars().all()
           if ("checkpoint", f.id) in enabled}
    for o in (await s.execute(select(CheckPointObject))).scalars().all():
        if o.server_id not in cps:
            continue
        sc = scope("checkpoint", o.server_id, cps[o.server_id], o.domain or None)
        if o.obj_type == "group-with-exclusion":
            # 「include 扣掉 except」：只看名稱判斷不了，跟動態物件一樣列進資料不足
            sc.dynamic_objects += 1
            continue
        members = [str(x) for x in (o.members or [])] if o.obj_type == "group" else ([str(o.value)] if o.value else [])
        sc.groups[o.name] = members
        sc.objects[o.name] = {"id": o.id, "descr": (o.comments or "")[:120], "enabled": True, "type": o.obj_type,
                              "members": len(members)}
    for p in (await s.execute(select(CheckPointRule))).scalars().all():
        if p.server_id not in cps:
            continue
        scope("checkpoint", p.server_id, cps[p.server_id], p.domain or None).rules.append({
            "id": p.id, "key": None, "label": (p.name or f"{p.layer} #{p.rule_number or ''}")[:120],
            "src": _split_names(p.source), "dst": _split_names(p.destination),
            "src_not": p.source_negate, "dst_not": p.destination_negate, "enabled": p.enabled, "action": p.action,
            "interface": f"{p.package} / {p.layer}", "observed": p.last_sync_at})
    # MikroTik（address-list 一列一個成員）
    mts = {f.id: f.name for f in (await s.execute(select(MikroTikRouter))).scalars().all()
           if ("mikrotik", f.id) in enabled}
    for e in (await s.execute(select(MikroTikAddressList))).scalars().all():
        if e.router_id not in mts:
            continue
        sc = scope("mikrotik", e.router_id, mts[e.router_id])
        sc.groups.setdefault(e.list_name, []).append(e.address)
        meta = sc.objects.setdefault(e.list_name, {"id": None, "descr": "", "enabled": True, "type": "address-list",
                                                   "members": 0})
        meta["members"] += 1
    for r in (await s.execute(select(MikroTikRule).where(MikroTikRule.table_name != "mangle"))).scalars().all():
        if r.router_id not in mts:
            continue

        def mt(v: str | None) -> tuple[list[str], bool]:
            t = (v or "").strip()
            neg = t.startswith("!")
            t = t.lstrip("!").removeprefix("list:")
            return ([t] if t else []), neg
        sv, sn = mt(r.src_address)
        dv, dn = mt(r.dst_address)
        if r.table_name == "nat" and r.to_addresses:
            dv = [*dv, r.to_addresses]
        scope("mikrotik", r.router_id, mts[r.router_id]).rules.append({
            "id": r.id, "key": None, "label": f"[{r.table_name}/{r.chain or ''}] {r.comment or ''}"[:120],
            "src": sv, "dst": dv, "src_not": sn, "dst_not": dn, "enabled": not r.disabled, "action": r.action,
            "interface": f"{r.in_interface or ''}->{r.out_interface or ''}", "observed": r.synced_at})
    return list(scopes.values())




def _is_net(v: str) -> bool:
    try:
        ipaddress.ip_network(v, strict=False)
        return True
    except ValueError:
        return "-" in v and all(norm_ip(x) for x in v.split("-", 1))


async def firewall(ctx: Ctx) -> None:
    if not ctx.sources_of("firewall") or not ctx.allowed("firewall"):
        return
    depth = int(ctx.limits.get("group_depth", 16))
    scopes = await _load_firewalls(ctx)
    ctx.gap("firewall", "any_rules_not_listed", affected="firewall")
    pve_fw = (await ctx.session.execute(text(
        "SELECT count(*) FROM proxmox_instances WHERE enabled AND sync_firewall"))).scalar() or 0
    if pve_fw:
        ctx.gap("firewall", "pve_firewall_unsupported", affected="firewall")
    new = ctx.scenario.new_aip
    for sc in scopes:
        await ctx.check("firewall")
        src = ctx.source(sc.vendor, sc.fw_id)
        if sc.dynamic_objects:
            ctx.gap("firewall", "unknown_semantics", scope=sc.ref, firewall=sc.label, count=sc.dynamic_objects,
                    kind="dynamic_objects")
        for root in _addresses(ctx):
            if ctx.in_scope(src, root) is False:
                continue
            strength = ctx.strength_for(src, root)
            res = resolve_groups(sc.groups, root.aip, depth=depth)
            for cyc in res.cycles:
                ctx.gap("firewall", "fw_object_cycle", scope=sc.ref, firewall=sc.label, path=" → ".join(cyc))
            for name in sorted(res.depth_exceeded):
                ctx.gap("firewall", "fw_depth_exceeded", scope=sc.ref, firewall=sc.label, object=name, depth=depth)
            for gname, members in sorted(res.unknown_members.items()):
                ctx.gap("firewall", "unknown_semantics", scope=sc.ref, firewall=sc.label, object=gname,
                        kind="non_address_members", sample=", ".join(members[:3]))
            # 物件／別名本身：這個位址是成員（直接或經由子群組）
            for gname, hit in sorted(res.hits.items()):
                meta = sc.objects.get(gname, {})
                key = ctx.add(Evidence(
                    key=f"fw_object:{sc.ref}:{sc.partition or ''}:{gname}", source_type="firewall",
                    object_type="fw_object", object_id=meta.get("id"), object_key=gname, integration_ref=sc.ref,
                    label=f"{sc.label} {gname}"[:300],
                    payload={"firewall": sc.label, "vendor": sc.vendor, "object": gname, "path": hit.path,
                             "member": hit.member, "members": meta.get("members"), "type": meta.get("type"),
                             "enabled": meta.get("enabled", True), "descr": meta.get("descr", "")},
                    freshness=src.freshness if src else "unknown"))
                rule = _object_rule(ctx, hit.kind, hit.member, root.aip, new, meta)
                ctx.find(Finding(rule, "fw_object", f"{sc.label} {gname}"[:300], [key], subject_id=meta.get("id"),
                                 subject_key=f"{sc.ref}:{sc.partition or ''}:{gname}", match_kind=hit.kind,
                                 params={"address": root.ip_text, "object": gname, "firewall": sc.label,
                                         "members": meta.get("members") or 0, "path": " → ".join(hit.path)},
                                 path=[{"ref": f"fw_object:{p}", "label": p} for p in hit.path[:-1]],
                                 strength=strength))
            # 規則：值直接比中，或經由比中的物件
            for r in sc.rules:
                matched = None
                for side in ("src", "dst"):
                    for v in r[side]:
                        vs = str(v).strip()
                        if not vs or vs.lower() in ANY_VALUES:
                            continue
                        if vs in res.hits:
                            h = res.hits[vs]
                            matched = (side, "group_member" if h.kind == "exact" else h.kind, vs, h, r[f"{side}_not"])
                        else:
                            k = value_match(vs, root.aip)
                            if k:
                                matched = (side, k, vs, None, r[f"{side}_not"])
                            elif vs not in sc.groups and norm_ip(vs) is None and not _is_net(vs):
                                sc.iface_nets = True
                        if matched:
                            break
                    if matched:
                        break
                if not matched:
                    continue
                side, kind, value, hit, negated = matched
                rkey = str(r["id"]) if r["id"] else f"{sc.ref}:{r['key']}"
                rlabel = f"{sc.label} {r['label']}" + (f" ({r['detail']})" if r.get("detail") else "")
                key = ctx.add(Evidence(
                    key=f"fw_rule:{rkey}", source_type="firewall", object_type="fw_rule", object_id=r["id"],
                    object_key=r["key"], integration_ref=sc.ref, label=rlabel[:300],
                    payload={"firewall": sc.label, "vendor": sc.vendor, "rule": r["label"], "side": side,
                             "value": value, "action": r["action"], "interface": r["interface"],
                             "enabled": r["enabled"], "negated": negated,
                             "via": hit.path if hit else None},
                    observed_at=r["observed"], freshness=src.freshness if src else "unknown"))
                if negated:
                    rule = "fw.rule_negated"
                elif not r["enabled"]:
                    rule = "fw.rule_disabled"
                elif kind in ("exact",):
                    rule = "fw.rule_exact"
                elif kind == "group_member":
                    rule = "fw.rule_group"
                elif new is not None and covers_both(hit.member if hit else value, root.aip, new):
                    rule = "fw.rule_range_both"
                else:
                    rule = "fw.rule_range"
                ctx.find(Finding(rule, "fw_rule", rlabel[:300], [key], subject_id=r["id"],
                                 subject_key=rkey, match_kind=kind,
                                 params={"address": root.ip_text, "side": side, "value": value, "firewall": sc.label,
                                         "action": r["action"] or "", "interface": r["interface"],
                                         "detail": r.get("detail")},
                                 path=[{"ref": f"fw_object:{p}", "label": p} for p in (hit.path[:-1] if hit else [])],
                                 strength=strength))
        if sc.iface_nets:
            ctx.gap("firewall", "interface_network_not_evaluated", scope=sc.ref, firewall=sc.label)
    await _fortigate_sdwan(ctx)


async def _fortigate_sdwan(ctx: Ctx) -> None:
    """FortiGate SD-WAN 設定裡寫著這個位址：成員的下一跳閘道 / 來源位址、效能 SLA 的探測目標（0255）。"""
    fgs = {s.id: s for s in ctx.sources_of("firewall") if s.kind == "fortigate"}
    if not fgs:
        return
    for root in _addresses(ctx):
        for m in (await ctx.session.execute(text("""
            SELECT m.id, m.firewall_id, m.vdom, m.seq_num, m.interface, m.gateway, m.source, m.last_sync_at,
                   f.name AS fw_name
              FROM fortigate_sdwan_members m JOIN fortigate_firewalls f ON f.id = m.firewall_id
             WHERE f.sync_sdwan AND (m.gateway = :ip OR m.source = :ip)
             ORDER BY f.name, m.vdom, m.seq_num
        """), {"ip": root.ip_text})).all():
            src = fgs.get(m.firewall_id)
            if src is None or ctx.in_scope(src, root) is False:
                continue
            label = f"{m.fw_name} SD-WAN #{m.seq_num} {m.interface or ''}".strip()
            key = ctx.add(Evidence(key=f"fortigate_sdwan_member:{m.id}", source_type="firewall",
                                   object_type="sdwan_member", object_id=m.id, integration_ref=f"fortigate:{m.firewall_id}",
                                   label=label[:300], payload={"firewall": m.fw_name, "vdom": m.vdom,
                                                               "interface": m.interface, "gateway": m.gateway,
                                                               "source": m.source},
                                   observed_at=m.last_sync_at, freshness=src.freshness))
            for role in ("gateway", "source"):
                if getattr(m, role) == root.ip_text:
                    ctx.find(Finding(f"fw.sdwan_{role}", "sdwan_member", label[:300], [key], subject_id=m.id,
                                     subject_key=role, match_kind="exact",
                                     params={"address": root.ip_text, "firewall": m.fw_name,
                                             "interface": m.interface or "", "seq": m.seq_num},
                                     strength=ctx.strength_for(src, root)))
        for h in (await ctx.session.execute(text("""
            SELECT DISTINCT ON (h.firewall_id, h.vdom, h.name) h.id, h.firewall_id, h.vdom, h.name, h.server,
                   h.protocol, h.last_sync_at, f.name AS fw_name
              FROM fortigate_sdwan_health h JOIN fortigate_firewalls f ON f.id = h.firewall_id
             WHERE f.sync_sdwan AND h.server ILIKE :like
             ORDER BY h.firewall_id, h.vdom, h.name, h.interface
        """), {"like": f"%{root.ip_text}%"})).all():
            src = fgs.get(h.firewall_id)
            if src is None or root.ip_text not in (h.server or "").split():
                continue
            label = f"{h.fw_name} SD-WAN {h.name}"
            key = ctx.add(Evidence(key=f"fortigate_sdwan_health:{h.firewall_id}:{h.vdom}:{h.name}",
                                   source_type="firewall", object_type="sdwan_health_check", object_id=h.id,
                                   integration_ref=f"fortigate:{h.firewall_id}", label=label[:300],
                                   payload={"firewall": h.fw_name, "vdom": h.vdom, "health_check": h.name,
                                            "server": h.server, "protocol": h.protocol},
                                   observed_at=h.last_sync_at, freshness=src.freshness))
            ctx.find(Finding("fw.sdwan_health_server", "sdwan_health_check", label[:300], [key], subject_id=h.id,
                             subject_key=h.name, match_kind="exact",
                             params={"address": root.ip_text, "firewall": h.fw_name, "health_check": h.name,
                                     "protocol": h.protocol or ""},
                             strength=ctx.strength_for(src, root)))


def _object_rule(ctx: Ctx, kind: str, member: str, old: Any, new: Any, meta: dict[str, Any]) -> str:
    if kind in ("cidr_contains", "range_contains"):
        return "fw.rule_range_both" if new is not None and covers_both(member, old, new) else "fw.rule_range"
    # 除役：別名還有別的成員 ＝共用，不可以整個刪掉，只能移除這個成員（規格 T13）
    if not ctx.is_renumber and int(meta.get("members") or 0) > 1:
        return "fw.object_shared"
    return "fw.object_member"


# ─────────────────── NAT ───────────────────

async def nat(ctx: Ctx) -> None:
    if not ctx.sources_of("nat") and not await _has_manual_nat(ctx):
        return
    if not ctx.allowed("nat"):
        return
    if ctx.sources_of("nat"):
        ctx.gap("nat", "nat_unresolved_address_not_stored", affected="nat")
    ids = [r.ip_id for r in ctx.roots]
    by_id = {r.ip_id: r for r in ctx.roots}
    by_ip = {r.ip_text: r for r in ctx.roots}
    # ext_address：規則上寫的對外位址。已經連到某一筆 IP 記錄的以連結為準（重疊網段不可只比文字）
    rows = (await ctx.session.execute(text("""
        SELECT id, name, type, src_ip_id, dst_ip_id, disabled, source_origin, protocol, dst_port, device_id, ext_address
          FROM nat_translations WHERE src_ip_id = ANY(:ids) OR dst_ip_id = ANY(:ids)
            OR (src_ip_id IS NULL AND ext_address = ANY(:ips))
    """), {"ids": ids, "ips": list(by_ip)})).all() if ids else []
    for n in rows:
        root = by_id.get(n.dst_ip_id) or by_id.get(n.src_ip_id) or by_ip.get(n.ext_address)
        side = "dst" if n.dst_ip_id in by_id else "src"
        # 名稱帶上防火牆與埠：同名的「Reverse Proxy」好幾條才分得出來（2026-10-21 稽核）
        fw_name = _origin_name(ctx, n.source_origin)
        port = f"{(n.protocol or '').upper()}/{n.dst_port}".lstrip("/") if n.dst_port else (n.protocol or "").upper()
        label = " · ".join(x for x in (n.name, fw_name, port) if x)[:300]
        key = ctx.add(Evidence(key=f"nat:{n.id}", source_type="nat", object_type="nat_translation", object_id=n.id,
                               integration_ref=n.source_origin, label=label,
                               payload={"type": n.type, "side": side, "protocol": n.protocol, "dst_port": n.dst_port,
                                        "disabled": n.disabled, "origin": (n.source_origin or "manual").split(":")[0]},
                               freshness="current" if not n.source_origin else _origin_freshness(ctx, n.source_origin)))
        ctx.find(Finding("nat.translation_disabled" if n.disabled else "nat.translation", "nat_translation",
                         label, [key], subject_id=n.id, match_kind="exact",
                         params={"address": root.ip_text if root else "", "side": side, "type": n.type,
                                 "firewall": fw_name, "protocol": n.protocol, "dst_port": n.dst_port}))
    if ctx.scenario.device_id:
        for n in (await ctx.session.execute(text(
                "SELECT id, name, type, disabled FROM nat_translations WHERE device_id = :d"),
                {"d": ctx.scenario.device_id})).all():
            key = ctx.add(Evidence(key=f"nat:{n.id}", source_type="nat", object_type="nat_translation",
                                   object_id=n.id, label=n.name[:300], payload={"type": n.type, "disabled": n.disabled},
                                   freshness="current"))
            ctx.find(Finding("device.nat_device", "nat_translation", n.name[:300], [key], subject_id=n.id,
                             params={"type": n.type}))


async def _has_manual_nat(ctx: Ctx) -> bool:
    return bool((await ctx.session.execute(text(
        "SELECT 1 FROM nat_translations WHERE source_origin IS NULL LIMIT 1"))).first())


def _origin_name(ctx: Ctx, origin: str | None) -> str | None:
    if not origin:
        return None
    kind, _, sid = origin.partition(":")
    try:
        src = ctx.source(kind, uuid.UUID(sid))
    except ValueError:
        return None
    return src.name if src else None


def _origin_freshness(ctx: Ctx, origin: str) -> str:
    kind, _, sid = origin.partition(":")
    try:
        return ctx.freshness_of(kind, uuid.UUID(sid))
    except ValueError:
        return "unknown"


# ─────────────────── 監控與資產 ───────────────────

async def monitoring(ctx: Ctx) -> None:
    ids = [r.ip_id for r in ctx.roots]
    texts = [r.ip_text for r in ctx.roots]
    by_text = {r.ip_text: r for r in ctx.roots}
    by_id = {r.ip_id: r for r in ctx.roots}
    # Zabbix、Checkmk 與 LibreNMS 的清單是全域讀取（比照各自的唯讀頁面）
    if ctx.global_read:
        for h in (await ctx.session.execute(text("""
            SELECT h.id, h.host, h.name, host(h.ip) AS ip, h.jt_ipam_address_id, h.instance_id, h.synced_at
              FROM zabbix_hosts h WHERE h.jt_ipam_address_id = ANY(:ids) OR host(h.ip) = ANY(:texts)
        """), {"ids": ids, "texts": texts})).all():
            root = by_id.get(h.jt_ipam_address_id) or by_text.get(h.ip)
            if root is None:
                continue
            src = ctx.source("zabbix", h.instance_id)
            if ctx.in_scope(src, root) is False:
                continue
            key = ctx.add(Evidence(key=f"zabbix_host:{h.id}", source_type="monitoring", object_type="zabbix_host",
                                   object_id=h.id, integration_ref=f"zabbix:{h.instance_id}",
                                   label=(h.name or h.host)[:300], payload={"host": h.host, "ip": h.ip},
                                   observed_at=h.synced_at, freshness=src.freshness if src else "unknown"))
            ctx.find(Finding("monitoring.zabbix_host", "zabbix_host", (h.name or h.host)[:300], [key],
                             subject_id=h.id, match_kind="exact", params={"address": root.ip_text},
                             strength=ctx.strength_for(src, root)))
        # Checkmk：同 Zabbix（主機的監控位址寫在 Checkmk 的設定裡，改址要一起改）
        for h in (await ctx.session.execute(text("""
            SELECT h.id, h.host_name, h.alias, host(h.ip) AS ip, h.jt_ipam_address_id, h.instance_id, h.synced_at
              FROM checkmk_hosts h WHERE h.jt_ipam_address_id = ANY(:ids) OR host(h.ip) = ANY(:texts)
        """), {"ids": ids, "texts": texts})).all():
            root = by_id.get(h.jt_ipam_address_id) or by_text.get(h.ip)
            if root is None:
                continue
            src = ctx.source("checkmk", h.instance_id)
            if ctx.in_scope(src, root) is False:
                continue
            key = ctx.add(Evidence(key=f"checkmk_host:{h.id}", source_type="monitoring", object_type="checkmk_host",
                                   object_id=h.id, integration_ref=f"checkmk:{h.instance_id}",
                                   label=h.host_name[:300], payload={"host": h.host_name, "alias": h.alias, "ip": h.ip},
                                   observed_at=h.synced_at, freshness=src.freshness if src else "unknown"))
            ctx.find(Finding("monitoring.checkmk_host", "checkmk_host", h.host_name[:300], [key],
                             subject_id=h.id, match_kind="exact", params={"address": root.ip_text},
                             strength=ctx.strength_for(src, root)))
        dev = ctx.scenario.device_id
        for d in (await ctx.session.execute(text("""
            SELECT id, hostname, sysname, host(primary_ip) AS ip, instance_id, jt_ipam_device_id, last_seen_at
              FROM librenms_devices WHERE host(primary_ip) = ANY(:texts) OR (jt_ipam_device_id = :dev)
        """), {"texts": texts, "dev": dev})).all():
            root = by_text.get(d.ip)
            src = ctx.source("librenms", d.instance_id)
            if root is not None and ctx.in_scope(src, root) is False:
                continue
            label = (d.sysname or d.hostname or d.ip or "")[:300]
            key = ctx.add(Evidence(key=f"librenms_device:{d.id}", source_type="librenms",
                                   object_type="librenms_device", object_id=d.id,
                                   integration_ref=f"librenms:{d.instance_id}", label=label,
                                   payload={"primary_ip": d.ip, "linked_device": bool(d.jt_ipam_device_id)},
                                   observed_at=d.last_seen_at, freshness=src.freshness if src else "unknown"))
            ctx.find(Finding("monitoring.librenms_device", "librenms_device", label, [key], subject_id=d.id,
                             match_kind="exact" if root else None,
                             params={"address": root.ip_text if root else ""},
                             strength=ctx.strength_for(src, root) if root else None))
    elif ctx.sources_of("monitoring"):
        ctx.gap("monitoring", "permission_limited", affected="monitoring_global")
    # Wazuh、OCS、RustDesk：管理員才看得到
    if not ctx.allowed("monitoring"):
        return
    for a in (await ctx.session.execute(text("""
        SELECT id, name, host(ip) AS ip, host(register_ip) AS reg, jt_ipam_address_id, instance_id, status,
               last_keep_alive FROM wazuh_agents
         WHERE jt_ipam_address_id = ANY(:ids) OR host(ip) = ANY(:texts) OR host(register_ip) = ANY(:texts)
    """), {"ids": ids, "texts": texts})).all():
        root = by_id.get(a.jt_ipam_address_id) or by_text.get(a.ip) or by_text.get(a.reg)
        if root is None:
            continue
        src = ctx.source("wazuh", a.instance_id)
        label = (a.name or a.ip or a.reg or "")[:300]
        key = ctx.add(Evidence(key=f"wazuh_agent:{a.id}", source_type="monitoring", object_type="wazuh_agent",
                               object_id=a.id, integration_ref=f"wazuh:{a.instance_id}", label=label,
                               payload={"status": a.status, "register_ip": a.reg}, observed_at=a.last_keep_alive,
                               freshness=src.freshness if src else "unknown", visibility=("admin", None)))
        ctx.find(Finding("monitoring.wazuh_agent", "wazuh_agent", label, [key], subject_id=a.id,
                         match_kind="exact", params={"address": root.ip_text}, visibility=("admin", None)))
        # 以固定位址註冊（registerIP 不是 any）：改址後管理端會拒絕這個代理，要重新註冊或改成 any
        if a.reg and a.reg == root.ip_text:
            ctx.find(Finding("monitoring.wazuh_register_ip", "wazuh_agent", label, [key], subject_id=a.id,
                             subject_key="register_ip", match_kind="exact", params={"address": root.ip_text},
                             visibility=("admin", None)))
    for root in ctx.roots:
        o = (await ctx.session.execute(text(
            "SELECT ocs_id, ocs_server_id, ocs_tag, last_seen_ocs, hostname FROM ip_addresses WHERE id = :id AND ocs_id IS NOT NULL"),
            {"id": root.ip_id})).first()
        if o is not None:
            # 時效用 OCS 來源的（以前寫死「未知」）；0260 以前寫入的沒記是哪一套，只有一套時才對得上
            ocs = [s for s in ctx.sources if s.kind == "ocs"]
            osrc = ctx.source("ocs", o.ocs_server_id) if o.ocs_server_id else (ocs[0] if len(ocs) == 1 else None)
            key = ctx.add(Evidence(key=f"ocs:{root.ip_id}", source_type="monitoring", object_type="ocs_computer",
                                   object_key=str(o.ocs_id), label=f"OCS #{o.ocs_id}", payload={"tag": o.ocs_tag},
                                   integration_ref=osrc.ref if osrc else None, observed_at=o.last_seen_ocs,
                                   freshness=osrc.freshness if osrc else "unknown", visibility=("admin", None)))
            # 名稱用主機名稱（OCS 的電腦編號沒人認得）；「OCS」由畫面上的來源標示
            ctx.find(Finding("monitoring.ocs_inventory", "ocs_computer", o.hostname or f"#{o.ocs_id}", [key],
                             subject_key=str(o.ocs_id), params={"address": root.ip_text}, visibility=("admin", None)))
    for p in (await ctx.session.execute(text("""
        SELECT id, rustdesk_id, hostname, address_id, last_online_at, server_id FROM rustdesk_peers
         WHERE address_id = ANY(:ids)
    """), {"ids": ids})).all():
        root = by_id[p.address_id]
        rsrc = ctx.source("rustdesk", p.server_id)
        key = ctx.add(Evidence(key=f"rustdesk_peer:{p.id}", source_type="monitoring", object_type="rustdesk_peer",
                               object_id=p.id, label=f"RustDesk {p.rustdesk_id}", payload={"hostname": p.hostname},
                               integration_ref=rsrc.ref if rsrc else None, observed_at=p.last_online_at,
                               freshness=rsrc.freshness if rsrc else "unknown", visibility=("admin", None)))
        ctx.find(Finding("monitoring.rustdesk_peer", "rustdesk_peer", f"RustDesk {p.rustdesk_id}", [key],
                         subject_id=p.id, params={"address": root.ip_text}, visibility=("admin", None)))
    # 憑證派送代理：最後回報的來源位址是這個 IP（裝在這台主機上；對應到裝置但從別的位址回報的不受這次改址影響）
    for a in (await ctx.session.execute(text("""
        SELECT id, name, last_source_ip, last_seen_at FROM cert_agents WHERE last_source_ip = ANY(:texts)
    """), {"texts": texts})).all():
        root = by_text[a.last_source_ip]
        key = ctx.add(Evidence(key=f"cert_agent:{a.id}", source_type="monitoring", object_type="cert_agent",
                               object_id=a.id, label=a.name[:300], payload={"source_ip": a.last_source_ip},
                               observed_at=a.last_seen_at, freshness="unknown", visibility=("admin", None)))
        ctx.find(Finding("monitoring.cert_agent", "cert_agent", a.name[:300], [key], subject_id=a.id,
                         match_kind="exact", params={"address": root.ip_text, "agent": a.name},
                         visibility=("admin", None)))


# ─────────────────── 虛擬化 ───────────────────

async def virt(ctx: Ctx) -> None:
    if not ctx.sources_of("virt") or not ctx.allowed("virt"):
        return
    ids = [r.ip_id for r in ctx.roots]
    texts = [r.ip_text for r in ctx.roots]
    by_text = {r.ip_text: r for r in ctx.roots}
    by_id = {r.ip_id: r for r in ctx.roots}
    rows = (await ctx.session.execute(text("""
        SELECT vm.id AS vm_id, vm.name, vm.status, vm.kind, vm.node, vm.primary_ip_id, i.id AS if_id, i.name AS ifname,
               host(i.primary_ip) AS ip, i.mac::text AS mac, c.name AS cluster, c.id AS cluster_id, c.type AS ctype
          FROM virtual_machines vm JOIN virt_clusters c ON c.id = vm.cluster_id
          LEFT JOIN vm_interfaces i ON i.vm_id = vm.id
         WHERE vm.primary_ip_id = ANY(:ids) OR host(i.primary_ip) = ANY(:texts)
    """), {"ids": ids, "texts": texts})).all() if ids else []
    owners = await _virt_owners(ctx)
    seen: set[Any] = set()
    for r in rows:
        if r.vm_id in seen:
            continue
        root = by_id.get(r.primary_ip_id) or by_text.get(r.ip)
        if root is None:
            continue
        seen.add(r.vm_id)
        explicit = r.primary_ip_id in by_id
        # 網卡 MAC 跟 IP 記錄的 MAC 對得上才算明確；只有位址對上可能是重疊網段的另一台
        mac_ok = bool(r.mac and root.mac and r.mac.lower() == root.mac.lower())
        vsrc = owners.get(r.cluster_id)
        # Proxmox LXC 的位址是設定裡寫死的（net0 ip=…，同步時從設定解析）：改址就是改這裡。
        # QEMU 的位址來自 guest agent 回報（系統裡改），維持僅參考（2026-10-21 稽核）
        static = r.kind == "ct" and r.ctype == "proxmox" and r.ip == root.ip_text
        key = ctx.add(Evidence(key=f"vm:{r.vm_id}", source_type="virt", object_type="virtual_machine",
                               object_id=r.vm_id, label=f"{r.cluster}/{r.name}"[:300],
                               payload={"status": r.status, "kind": r.kind, "node": r.node, "interface": r.ifname,
                                        "mac_match": mac_ok, "config_static": static},
                               integration_ref=vsrc.ref if vsrc else None,
                               freshness=vsrc.freshness if vsrc else "unknown"))
        ctx.find(Finding("virt.config_static_ip" if static else "virt.vm_interface", "virtual_machine",
                         f"{r.cluster}/{r.name}"[:300], [key],
                         subject_id=r.vm_id, match_kind="exact",
                         params={"address": root.ip_text, "status": r.status, "node": r.node or ""},
                         strength="explicit" if explicit or mac_ok else "inferred"))
    sc = ctx.scenario
    if sc.scenario_type != "device_decommission" or sc.device_id is None:
        return
    dev = (await ctx.session.execute(text("SELECT name, fqdn FROM devices WHERE id = :d"),
                                     {"d": sc.device_id})).first()
    names = {n.lower() for n in (dev.name if dev else "", (dev.fqdn or "").split(".")[0] if dev else "") if n}
    vms = (await ctx.session.execute(text("""
        SELECT vm.id, vm.name, vm.status, vm.kind, vm.node, vm.device_id, vm.is_template, c.name AS cluster
          FROM virtual_machines vm JOIN virt_clusters c ON c.id = vm.cluster_id
         WHERE vm.device_id = :d OR lower(vm.node) = ANY(:names)
    """), {"d": sc.device_id, "names": list(names)})).all()
    running, stopped = [], []
    for v in vms:
        if v.device_id == sc.device_id:
            key = ctx.add(Evidence(key=f"vm:{v.id}", source_type="virt", object_type="virtual_machine",
                                   object_id=v.id, label=f"{v.cluster}/{v.name}"[:300],
                                   payload={"status": v.status, "kind": v.kind, "node": v.node}, freshness="unknown"))
            ctx.find(Finding("device.is_vm", "virtual_machine", f"{v.cluster}/{v.name}"[:300], [key],
                             subject_id=v.id, params={"status": v.status, "node": v.node or ""}))
            continue
        if v.is_template:
            continue
        (running if v.status == "running" else stopped).append(v)
    for group, rule in ((running, "device.hosts_running_workloads"), (stopped, "device.hosts_stopped_workloads")):
        for v in group:
            # 節點名稱對到裝置名稱是推定（VM 只記節點名稱文字，沒有外鍵：M0 缺口 G22）
            key = ctx.add(Evidence(key=f"vm:{v.id}", source_type="virt", object_type="virtual_machine",
                                   object_id=v.id, label=f"{v.cluster}/{v.name}"[:300],
                                   payload={"status": v.status, "kind": v.kind, "node": v.node}, freshness="unknown"))
            ctx.find(Finding(rule, "virtual_machine", f"{v.cluster}/{v.name}"[:300], [key], subject_id=v.id,
                             params={"status": v.status, "node": v.node or ""}))
    if running or stopped:
        ctx.gap("virt", "virt_ha_not_modeled", affected="workloads")


async def _virt_owners(ctx: Ctx) -> dict[Any, Any]:
    """叢集 → 同步它的虛擬化整合（時效與出處用；以前虛擬機的證據一律寫「未知」）。"""
    out: dict[Any, Any] = {}
    for kind, table in (("proxmox", "proxmox_instances"), ("esxi", "esxi_instances"), ("hyperv", "hyperv_instances"),
                        ("openstack", "openstack_instances")):
        for iid, cid in (await ctx.session.execute(text(
                f"SELECT id, cluster_id FROM {table} WHERE cluster_id IS NOT NULL"))).all():  # noqa: S608 -- 表名是常數
            src = ctx.source(kind, iid)
            if src is not None and cid not in out:
                out[cid] = src
    return out


def _rule_detail(interface: str | None, protocol: str | None, port: str | None) -> str | None:
    """規則名稱後面帶的介面與埠：「wan2 TCP/443」。同名規則好幾條時才分得出來。"""
    pp = f"{(protocol or '').upper()}/{port}" if port else (protocol or "").upper()
    s = " ".join(x for x in (interface, pp) if x)
    return s or None


# ─────────────────── 憑證 ───────────────────

async def certs(ctx: Ctx) -> None:
    if not ctx.allowed("cert"):
        return
    from cryptography import x509

    targets = {r.aip: r for r in ctx.roots}
    names: dict[str, TargetAddr] = {}
    for r in ctx.roots:
        if r.hostname:
            names[r.hostname.lower().rstrip(".")] = r
            names[r.hostname.lower().split(".")[0]] = r
    # 只讀憑證本體（cert_pem），不碰私鑰欄（規格 T12）
    rows = (await ctx.session.execute(text("""
        SELECT v.id, v.certificate_id, c.name, v.cert_pem, v.not_after FROM cert_versions v
          JOIN certificates c ON c.id = v.certificate_id WHERE v.is_current
    """))).all()
    for v in rows:
        try:
            cert = x509.load_pem_x509_certificate(v.cert_pem.encode())
            san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        except (ValueError, x509.ExtensionNotFound):    # 解析不了、或沒有 SAN 的憑證不會引用這個位址
            continue
        ips = {ipaddress.ip_address(x) for x in san.get_values_for_type(x509.IPAddress)}
        dns_names = [str(x).lower().rstrip(".") for x in san.get_values_for_type(x509.DNSName)]
        hit_ips = [a for a in ips if a in targets]
        hit_names = [n for n in dns_names if n in names or n.split(".")[0] in names]
        if not hit_ips and not hit_names:
            continue
        key = ctx.add(Evidence(key=f"certificate:{v.certificate_id}", source_type="cert", object_type="certificate",
                               object_id=v.certificate_id, label=v.name,
                               payload={"ip_sans": sorted(str(a) for a in hit_ips), "dns_sans": hit_names[:10],
                                        "not_after": v.not_after.isoformat() if v.not_after else None},
                               freshness="current", visibility=("admin", None)))
        if hit_ips:
            for a in hit_ips:
                ctx.find(Finding("cert.ip_san", "certificate", v.name, [key], subject_id=v.certificate_id,
                                 match_kind="exact", params={"address": str(a)}, visibility=("admin", None)))
        else:
            # 憑證只寫 DNS 名稱：改 IP 不必重簽（規格 T12）
            ctx.find(Finding("cert.dns_san_only", "certificate", v.name, [key], subject_id=v.certificate_id,
                             params={"name": hit_names[0]}, visibility=("admin", None)))
    sc = ctx.scenario
    if sc.device_id:
        for a in (await ctx.session.execute(text(
                "SELECT id, name, scope_cert_ids, last_seen_at FROM cert_agents WHERE device_id = :d"),
                {"d": sc.device_id})).all():
            key = ctx.add(Evidence(key=f"cert_agent:{a.id}", source_type="cert", object_type="cert_agent",
                                   object_id=a.id, label=a.name,
                                   payload={"certificates": len(a.scope_cert_ids or [])},
                                   observed_at=a.last_seen_at, freshness="current", visibility=("admin", None)))
            ctx.find(Finding("device.cert_agent", "cert_agent", a.name, [key], subject_id=a.id,
                             params={"certificates": len(a.scope_cert_ids or [])}, visibility=("admin", None)))


async def kubernetes(ctx: Ctx) -> None:
    """Kubernetes：舊位址是節點 IP（kubelet 憑證、etcd 都綁 IP，改址要重建節點）、Service／Pod 佔用的位址、
    Ingress／Gateway／Route 名稱指向的位址（DNS 要跟著改），或落在位址集區裡（可能已經或之後會被發出去）。
    全域讀取才看得到（同叢集頁）。"""
    if not ctx.sources_of("virt") or not ctx.allowed("virt"):
        return
    ids = [r.ip_id for r in ctx.roots]
    texts = [r.ip_text for r in ctx.roots]
    by_text = {r.ip_text: r for r in ctx.roots}
    by_id = {r.ip_id: r for r in ctx.roots}
    params = {"ids": ids, "texts": texts}
    for n in (await ctx.session.execute(text("""
        SELECT n.id, n.name, n.roles, n.ready, host(n.ip) AS ip, n.jt_ipam_address_id, n.cluster_id, n.synced_at,
               c.name AS cluster
          FROM k8s_nodes n JOIN k8s_clusters c ON c.id = n.cluster_id
         WHERE n.jt_ipam_address_id = ANY(:ids) OR host(n.ip) = ANY(:texts)
    """), params)).all() if ids else []:
        root = by_id.get(n.jt_ipam_address_id) or by_text.get(n.ip)
        src = ctx.source("k8s", n.cluster_id)
        if root is None or ctx.in_scope(src, root) is False:
            continue
        label = f"{n.cluster}/{n.name}"[:300]
        key = ctx.add(Evidence(key=f"k8s_node:{n.id}", source_type="virt", object_type="k8s_node", object_id=n.id,
                               integration_ref=f"k8s:{n.cluster_id}", label=label,
                               payload={"roles": n.roles, "ready": n.ready, "ip": n.ip},
                               observed_at=n.synced_at, freshness=src.freshness if src else "unknown"))
        ctx.find(Finding("virt.k8s_node", "k8s_node", label, [key], subject_id=n.id, match_kind="exact",
                         params={"address": root.ip_text, "cluster": n.cluster},
                         strength=ctx.strength_for(src, root)))
    for s in (await ctx.session.execute(text("""
        SELECT s.id, s.namespace, s.name, s.kind, host(s.ip) AS ip, s.jt_ipam_address_id, s.cluster_id, s.synced_at,
               c.name AS cluster
          FROM k8s_service_ips s JOIN k8s_clusters c ON c.id = s.cluster_id
         WHERE s.jt_ipam_address_id = ANY(:ids) OR host(s.ip) = ANY(:texts)
    """), params)).all() if ids else []:
        root = by_id.get(s.jt_ipam_address_id) or by_text.get(s.ip)
        src = ctx.source("k8s", s.cluster_id)
        if root is None or ctx.in_scope(src, root) is False:
            continue
        label = f"{s.cluster}/{s.namespace}/{s.name}"[:300]
        key = ctx.add(Evidence(key=f"k8s_service_ip:{s.id}", source_type="virt", object_type="k8s_service_ip",
                               object_id=s.id, integration_ref=f"k8s:{s.cluster_id}", label=label,
                               payload={"kind": s.kind, "ip": s.ip}, observed_at=s.synced_at,
                               freshness=src.freshness if src else "unknown"))
        rule = "virt.k8s_apiserver" if s.kind == "apiserver" else "virt.k8s_service_ip"
        ctx.find(Finding(rule, "k8s_service_ip", label, [key], subject_id=s.id, match_kind="exact",
                         params={"address": root.ip_text, "cluster": s.cluster, "kind": s.kind},
                         strength=ctx.strength_for(src, root)))
    hosts: dict[tuple[Any, Any], list[Any]] = {}
    for h in (await ctx.session.execute(text("""
        SELECT h.id, h.kind, h.namespace, h.name, h.host, host(h.ip) AS ip, h.jt_ipam_address_id, h.cluster_id,
               h.synced_at, c.name AS cluster
          FROM k8s_hostnames h JOIN k8s_clusters c ON c.id = h.cluster_id
         WHERE h.jt_ipam_address_id = ANY(:ids) OR host(h.ip) = ANY(:texts)
         ORDER BY h.host
    """), params)).all() if ids else []:
        root = by_id.get(h.jt_ipam_address_id) or by_text.get(h.ip)
        if root is not None:
            hosts.setdefault((h.cluster_id, root.ip_id), []).append((h, root))
    # 一個叢集、一個位址合成一筆（Ingress 控制器的 LB 位址可能掛上百個名稱）
    for (cid, _rid), items in hosts.items():
        h0, root = items[0]
        src = ctx.source("k8s", cid)
        if ctx.in_scope(src, root) is False:
            continue
        names = sorted({h.host for h, _r in items})
        label = f"{h0.cluster}: {', '.join(names[:3])}{' …' if len(names) > 3 else ''}"[:300]
        keys = [ctx.add(Evidence(key=f"k8s_hostname:{h.id}", source_type="virt", object_type="k8s_hostname",
                                 object_id=h.id, integration_ref=f"k8s:{cid}", label=f"{h.host} ({h.kind})"[:300],
                                 payload={"kind": h.kind, "host": h.host, "namespace": h.namespace, "name": h.name},
                                 observed_at=h.synced_at, freshness=src.freshness if src else "unknown"))
                for h, _r in items[:50]]
        ctx.find(Finding("virt.k8s_hostname", "k8s_hostname", label, keys, subject_id=h0.id, match_kind="exact",
                         params={"address": root.ip_text, "cluster": h0.cluster, "hosts": ", ".join(names[:10]),
                                 "count": len(names)},
                         strength=ctx.strength_for(src, root)))
    import ipaddress as _ip
    pools = (await ctx.session.execute(text("""
        SELECT p.id, p.provider, p.name, p.blocks, p.disabled, p.cluster_id, p.synced_at, c.name AS cluster
          FROM k8s_ip_pools p JOIN k8s_clusters c ON c.id = p.cluster_id
    """))).all()
    for r in ctx.roots:
        try:
            v = int(_ip.ip_address(r.ip_text))
        except ValueError:
            continue
        for p in pools:
            if p.disabled or not any(int(_ip.ip_address(b["start"])) <= v <= int(_ip.ip_address(b["end"]))
                                     for b in (p.blocks or [])):
                continue
            src = ctx.source("k8s", p.cluster_id)
            label = f"{p.cluster}/{p.provider}:{p.name}"[:300]
            key = ctx.add(Evidence(key=f"k8s_pool:{p.id}", source_type="virt", object_type="k8s_pool",
                                   object_id=p.id, integration_ref=f"k8s:{p.cluster_id}", label=label,
                                   payload={"provider": p.provider, "blocks": p.blocks}, observed_at=p.synced_at,
                                   freshness=src.freshness if src else "unknown"))
            ctx.find(Finding("virt.k8s_pool", "k8s_pool", label, [key], subject_id=p.id, match_kind="range_contains",
                             params={"address": r.ip_text, "cluster": p.cluster, "pool": p.name}))
