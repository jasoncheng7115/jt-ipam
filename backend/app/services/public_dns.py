"""公開 DNS（Cloudflare）的紀錄怎麼解讀：每個名稱指向哪個來源站、有沒有經過代理。

拉取由 services/dns_sync 做；這裡只讀本地資料。對外開放服務、外部 DNS 解析、異常偵測、IP 變更評估、
AI 工具都走這裡，不要各自再判斷一次「這是不是公開 DNS」。

- **經過代理**（橘色雲朵）：網際網路查到的是 Cloudflare 的位址，紀錄的值是來源站，只有 Cloudflare 知道
- 名稱是 CNAME 時沿著公開 DNS 裡的紀錄往下追；鏈上任何一段經過代理，整個名稱就是經過代理
- `<uuid>.cfargotunnel.com` 是 Cloudflare Tunnel：沒有來源站位址，也不需要在防火牆上開洞
"""
from __future__ import annotations

import ipaddress
import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.dns import PUBLIC_DNS_TYPES, DNSRecord, DNSServer, DNSZone

#: Cloudflare 會代理的埠（其餘的埠，經過代理的名稱連不到；要另外買 Spectrum）
PROXIED_PORTS: frozenset[int] = frozenset({80, 8080, 8880, 2052, 2082, 2086, 2095,
                                           443, 2053, 2083, 2087, 2096, 8443})
#: CNAME 最多追幾層（壞掉的紀錄可能繞圈）
CNAME_MAX = 8
_TUNNEL = re.compile(r"^([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.cfargotunnel\.com$")
#: 公開 DNS 不該出現的位址：RFC 1918、IPv6 ULA、CGNAT（Python 的 is_private 不含 CGNAT，又會把文件用位址算進去）
_INTERNAL_NETS = tuple(ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "fc00::/7", "169.254.0.0/16", "fe80::/10"))


def is_public(server_type: str | None) -> bool:
    return server_type in PUBLIC_DNS_TYPES


def public_zone_ids():  # type: ignore[no-untyped-def]
    """公開 DNS 的 zone id（子查詢）。"""
    return (select(DNSZone.id).join(DNSServer, DNSServer.id == DNSZone.server_id)
            .where(DNSServer.type.in_(PUBLIC_DNS_TYPES)))


def internal_only() -> ColumnElement[bool]:
    """查詢條件：只要內部 DNS 的紀錄。跟 IPAM 對帳、找主機名稱的查詢都要加。"""
    return DNSRecord.zone_id.not_in(public_zone_ids())  # bounded: 子查詢


def is_internal_address(ip: str) -> bool:
    """放在公開 DNS 上就等於把內部位址告訴所有人的那些位址。"""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(a.version == n.version and a in n for n in _INTERNAL_NETS)


def tunnel_of(target: str) -> str | None:
    m = _TUNNEL.match((target or "").strip().rstrip(".").lower())
    return m.group(1) if m else None


@dataclass
class PublicRecord:
    id: uuid.UUID
    name: str
    type: str
    value: str
    proxied: bool
    zone: str
    server_id: uuid.UUID
    server: str
    comment: str | None = None


@dataclass
class PublicName:
    """公開 DNS 上的一個名稱（A／AAAA／CNAME）。"""
    name: str
    zone: str
    server: str
    records: list[PublicRecord] = field(default_factory=list)
    #: 來源站位址（CNAME 追到底）
    addresses: list[str] = field(default_factory=list)
    proxied: bool = False
    #: 指向 Cloudflare Tunnel 時的 tunnel UUID
    tunnel: str | None = None
    #: CNAME 指到公開 DNS 沒有的名稱（代管服務、別的 DNS 供應商）
    external: str | None = None

    @property
    def wildcard(self) -> bool:
        return self.name.startswith("*.")

    def reaches(self, ports: list[tuple[int, int]] | None, protocol: str | None = None) -> bool:
        """這個名稱在這些對外埠（起、迄）上連不連得到來源站（埠不明就當成連得到）。"""
        if not self.proxied:
            return True
        if (protocol or "").lower() in ("udp", "icmp", "esp", "gre"):
            return False                      # Cloudflare 到來源站一律走 TCP
        return ports is None or any(lo <= p <= hi for p in PROXIED_PORTS for lo, hi in ports)


def build_names(records: Iterable[PublicRecord]) -> dict[str, PublicName]:
    by_name: dict[str, list[PublicRecord]] = {}
    for r in records:
        by_name.setdefault(r.name, []).append(r)
    out: dict[str, PublicName] = {}
    for name, recs in by_name.items():
        item = PublicName(name=name, zone=recs[0].zone, server=recs[0].server, records=recs)
        seen, cur, addrs = {name}, recs, []
        for _ in range(CNAME_MAX):
            item.proxied = item.proxied or any(r.proxied for r in cur)
            addrs = [r.value for r in cur if r.type in ("A", "AAAA")]
            target = next((r.value for r in cur if r.type == "CNAME"), None)
            if addrs or target is None:
                break
            item.tunnel = tunnel_of(target)
            nxt = by_name.get(target)
            if item.tunnel or nxt is None:
                item.external = None if item.tunnel else target
                break
            if target in seen:
                break
            seen.add(target)
            cur = nxt
        item.addresses = sorted(set(addrs))
        out[name] = item
    return out


async def public_records(session: AsyncSession, types: tuple[str, ...] = ("A", "AAAA", "CNAME")) -> list[PublicRecord]:
    """啟用中的公開 DNS 伺服器上的紀錄。停用的不算：資料不再更新，也不該繼續拿去查外部 DNS。"""
    rows = (await session.execute(
        select(DNSRecord.id, DNSRecord.name, DNSRecord.type, DNSRecord.value, DNSRecord.proxied, DNSRecord.comment,
               DNSZone.name, DNSServer.id, DNSServer.name)
        .join(DNSZone, DNSZone.id == DNSRecord.zone_id).join(DNSServer, DNSServer.id == DNSZone.server_id)
        .where(DNSServer.type.in_(PUBLIC_DNS_TYPES), DNSServer.enabled.is_(True), DNSRecord.type.in_(types))  # bounded: 紀錄類型
        .order_by(DNSRecord.name, DNSRecord.type, DNSRecord.value))).all()
    return [PublicRecord(id=i, name=n.strip().rstrip(".").lower(), type=t, value=v.strip().rstrip(".").lower(),
                         proxied=bool(p), comment=c, zone=z, server_id=sid, server=s)
            for i, n, t, v, p, c, z, sid, s in rows]


async def public_names(session: AsyncSession) -> dict[str, PublicName]:
    return build_names(await public_records(session))


@dataclass
class _FirewallAddress:
    address: str
    interfaces: frozenset[str]


async def firewall_addresses(session: AsyncSession) -> dict[str, list[_FirewallAddress]]:
    """防火牆名稱 → 它自己的公網位址與所在介面（整合同步時記下的）。"""
    from app.models.external_dns import IntegrationOwnAddress
    from app.services.external_dns import FIREWALL_SOURCES
    out: dict[str, list[_FirewallAddress]] = {}
    for addr, name, ifaces in (await session.execute(
            select(func.host(IntegrationOwnAddress.address), IntegrationOwnAddress.instance_name,
                   IntegrationOwnAddress.interfaces)
            .where(IntegrationOwnAddress.source_type.in_(FIREWALL_SOURCES)))).all():
        if name and not is_internal_address(addr):
            out.setdefault(name, []).append(_FirewallAddress(addr, frozenset(ifaces or ())))
    return out


def _nat_addresses(nat: dict[str, Any], own: list[_FirewallAddress]) -> tuple[set[str], bool]:
    """這條 NAT 對外的位址，以及是不是只能猜（防火牆有好幾個公網位址、又對不上介面）。"""
    if nat.get("ext_ip"):
        return {nat["ext_ip"]}, False
    iface = {x.strip().lower() for x in str(nat.get("interface") or "").split(",") if x.strip()}
    known = [a for a in own if a.interfaces]
    if iface and known:
        hit = {a.address for a in known if a.interfaces & iface}
        if hit:
            return hit, len(hit) > 1
        if len(known) == len(own) and not iface & {"any", "all"}:
            # 每個公網位址在哪個介面都知道，這條規則卻不在那些介面上（例如 LAN 的轉址規則）
            return set(), False
    return {a.address for a in own}, len(own) > 1


PortAliases = dict[tuple[str, str], list[tuple[int, int]]]


def _port_ranges(values: Iterable[Any]) -> list[tuple[int, int]] | None:
    """「443」「21115:21117」「80-90」→ 起迄清單；有任何一個看不懂（巢狀別名）就回 None，不下結論。"""
    out = []
    for v in values:
        m = re.fullmatch(r"\s*(\d{1,5})(?:\s*[:-]\s*(\d{1,5}))?\s*", str(v))
        if not m:
            return None
        out.append((int(m[1]), int(m[2] or m[1])))
    return out or None


async def port_aliases(session: AsyncSession) -> PortAliases:
    """（防火牆 id, 別名）→ 埠。NAT 規則的埠寫成別名時，要看內容才知道開了哪些。"""
    from app.models.firewall import OPNsenseSyncedAlias
    rows = (await session.execute(select(OPNsenseSyncedAlias.firewall_id, OPNsenseSyncedAlias.name,
                                         OPNsenseSyncedAlias.content)
                                  .where(OPNsenseSyncedAlias.alias_type == "port"))).all()
    return {(str(f), n): r for f, n, c in rows if (r := _port_ranges(c or []))}


def nat_public_side(nat: Any, kind: str, ext_ip: str | None, aliases: PortAliases | None = None) -> dict[str, Any]:
    """一條 NAT（NATTranslation）對外的介面、位址與埠。pfSense 的 src_port 是連線來源埠，對外的埠在 dst_port。"""
    ext_ip = nat.ext_address or ext_ip            # 規則上寫的位址；IPAM 沒登錄也有
    if ext_ip and is_internal_address(ext_ip):
        ext_ip = None
    port, port_to = ((nat.dst_port, nat.dst_port_to) if kind == "pfsense" or not nat.src_port
                     else (nat.src_port, nat.src_port_to))
    ports = [(port, port_to or port)] if port else None
    if kind != "pfsense" and not nat.src_port and nat.src_port_alias:
        # 對外埠是別名：看別名的內容。內容不明時不拿內部埠頂替
        ref = str(nat.source_origin or "").partition(":")[2]
        ports = (aliases or {}).get((ref, nat.src_port_alias)) or _port_ranges([nat.src_port_alias])
    return {"interface": nat.src_interface, "ext_ip": ext_ip, "ports": ports}


async def names_for_host(session: AsyncSession, ip: str, ip_id: uuid.UUID | None) -> list[dict[str, Any]]:
    """網際網路上哪些名稱連得到這台主機：公開 DNS 直接指向它、經過啟用中的 NAT 轉到它，或經過 Cloudflare Tunnel。

    `via`：direct／nat／tunnel。經過 tunnel 的沒有 `address`，另外有 `tunnel`（名稱）與 `tunnel_up`。
    """
    from app.models.address import IPAddress
    from app.models.nat import NATTranslation
    from app.services.cloudflare_tunnel import load as load_tunnels
    from app.services.nat_sources import instance_names, parse_origin
    names = await public_names(session)
    out: dict[str, dict[str, Any]] = {}
    for t in await load_tunnels(session, names=names) if ip_id else []:
        for s in t.services:
            if s.target is None or s.target.ip_id != ip_id or s.published is False:
                continue
            for name in s.names or ([s.hostname] if s.hostname else []):
                cur = out.setdefault(name, {"name": name, "proxied": True, "address": None, "ambiguous": False,
                                            "via": "tunnel", "ports": [], "server": t.server, "tunnel": t.name,
                                            "tunnel_up": t.up})
                if s.port is not None and s.port not in cur["ports"]:
                    cur["ports"].append(s.port)
    if not names:
        return sorted(out.values(), key=lambda x: x["name"])

    def add(n: PublicName, address: str, ambiguous: bool, via: str, ports: list[tuple[int, int]] | None) -> None:
        cur = out.setdefault(n.name, {"name": n.name, "proxied": n.proxied, "address": address, "ambiguous": ambiguous,
                                      "via": via, "ports": [], "server": n.server})
        if cur["ambiguous"] and not ambiguous:
            cur.update(address=address, ambiguous=False)
        cur["ports"].extend(p for p, _to in ports or [] if p not in cur["ports"])

    for n in names.values():
        if ip in n.addresses:
            add(n, ip, False, "direct", None)
    nats = (await session.execute(
        select(NATTranslation, func.host(IPAddress.ip)).outerjoin(IPAddress, IPAddress.id == NATTranslation.src_ip_id)
        .where(NATTranslation.dst_ip_id == ip_id, NATTranslation.type.in_(("port_forward", "one_to_one")),
               NATTranslation.disabled.is_(False)))).all() if ip_id else []
    if nats:
        own, inst = await firewall_addresses(session), await instance_names(session)
        aliases = await port_aliases(session)
        for nat, ext in nats:
            kind, ref = parse_origin(nat.source_origin)
            side = nat_public_side(nat, kind, ext, aliases)
            addrs, ambiguous = _nat_addresses(side, own.get(str(inst.get(ref) if ref else ""), []))
            for n in names.values():
                hit = sorted(addrs & set(n.addresses))
                if hit and n.reaches(side["ports"], nat.protocol):
                    add(n, hit[0], ambiguous, "nat", side["ports"])
    for x in out.values():
        x["ports"].sort()
    return sorted(out.values(), key=lambda x: x["name"])


async def attach_to_surface(session: AsyncSession, items: list[dict[str, Any]]) -> None:
    """對外開放清單的每一項補上 `public_names`：網際網路上哪些名稱連得到這個開口（公開 DNS）。

    跟 `identity.fqdns`（內部 DNS 指向主機內部位址的名稱）分開：公開 DNS 指向的是防火牆的公網位址，
    要經過 NAT 才對得到主機。`ambiguous`＝防火牆有好幾個公網位址，分不出這條 NAT 是對哪一個開的。
    `login`＝Cloudflare Access 要不要先登入（services/cloudflare_access.Login；None＝不知道或不適用）。
    """
    nats = [(it, it.pop("_nat", None)) for it in items if it.get("via") != "tunnel"]   # tunnel 的名稱已經帶好了
    names = await public_names(session)
    if not names:
        return
    by_addr: dict[str, list[PublicName]] = {}
    for n in names.values():
        for a in n.addresses:
            by_addr.setdefault(a, []).append(n)
    own = await firewall_addresses(session)
    from app.services.cloudflare_access import AccessIndex
    access = await AccessIndex.load(session)

    def add(it: dict[str, Any], n: PublicName, address: str, ambiguous: bool) -> None:
        have = it.setdefault("public_names", [])
        same = next((x for x in have if x["name"] == n.name), None)
        if same is None:
            login = access.for_name(n)
            have.append({"name": n.name, "proxied": n.proxied, "address": address, "ambiguous": ambiguous,
                         "login": login.as_dict() if login else None})
        elif same["ambiguous"] and not ambiguous:
            same.update(address=address, ambiguous=False)

    by_target: dict[tuple[Any, str, str], list[dict[str, Any]]] = {}
    for it, nat in nats:
        ip = str(it["identity"].get("ip") or "")
        for n in by_addr.get(ip, []):          # 主機自己就用公網位址（沒有 NAT）
            add(it, n, ip, False)
        if nat is None:
            continue
        addrs, ambiguous = _nat_addresses(nat, own.get(str(it.get("firewall") or ""), []))
        for a in sorted(addrs):
            for n in by_addr.get(a, []):
                if n.reaches(nat.get("ports"), it.get("protocol")):
                    add(it, n, a, ambiguous)
        if ip:
            by_target.setdefault((it.get("firewall"), ip, str(it.get("port") or "")), []).append(it)
    # 同一台防火牆、同一個目標與埠的放行規則：跟那條 NAT 是同一個開口
    for it, nat in nats:
        if nat is not None or it.get("via") != "rule":
            continue
        ip = str(it["identity"].get("ip") or "")
        for src in by_target.get((it.get("firewall"), ip, str(it.get("port") or "")), []):
            for x in src.get("public_names", []):
                add(it, names[x["name"]], x["address"], x["ambiguous"])
    for it, _nat in nats:
        if "public_names" in it:
            it["public_names"].sort(key=lambda x: x["name"])


async def configured(session: AsyncSession) -> bool:
    return bool(await session.scalar(select(DNSServer.id).where(
        DNSServer.type.in_(PUBLIC_DNS_TYPES), DNSServer.enabled.is_(True)).limit(1)))
