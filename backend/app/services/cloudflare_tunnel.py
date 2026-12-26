"""Cloudflare Tunnel：拉取，以及「哪個公開名稱經過哪條 tunnel 到內部哪一台」的解讀（使用者 2026-12-22）。

拉取（`sync_tunnels`，由 services/dns_sync 在公開 DNS 同步完之後呼叫）：
- 需要 token 有 `Account / Cloudflare Tunnel / Read`。這是選用的：沒有就只記在 `dns_servers.feature_status`，
  不影響 DNS 同步；曾經讀到的資料留著（畫面會寫「這次讀不到」）
- 每個帳號一次列出 tunnel 與私有路由；發布的服務要一條一條讀（`configurations`），讀不到的保留上一次的內容
- 絕不呼叫 `/token`（那會拿到可以冒充這條 tunnel 的金鑰）

解讀（`load`，讀的時候才算，不存）：
- 服務的位址對到 IPAM 的主機：位址唯一 → 內部 DNS 的 A／AAAA → 主機名稱唯一；`localhost` 是 cloudflared 自己那台。
  對不到、或有兩筆以上符合時就說明對不到，不猜
- cloudflared 跑在哪台：使用者指定 → 連線端的位址就是 IPAM 的位址 → tunnel 名稱等於某一台的主機名稱（唯一）
- 連線端的 `origin_ip` 是它出網際網路時的公網位址：對到防火牆自己的位址，就知道從哪裡出去；
  對不到、而我方的公網位址是已知的 → 有人在別的地方跑這條 tunnel（`foreign`）
"""
from __future__ import annotations

import ipaddress
import logging
import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import Text, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.sqlin import in_values
from app.models.cloudflare import CfTunnel, CfTunnelIngress, CfTunnelRoute
from app.models.dns import PUBLIC_DNS_TYPES, DNSRecord, DNSServer, DNSZone
from app.services.cloudflare import (
    CloudflareClient,
    CloudflareError,
    feature_ok,
    is_stale,
    stale_before,
)
from app.services.cloudflare_access import OPEN, AccessIndex, Login, effective
from app.services.public_dns import PublicName, internal_only, is_internal_address, public_names

_log = logging.getLogger("jt_ipam.cloudflare_tunnel")

LIST_PAGE = 100
#: 一次同步最多逐條讀幾條 tunnel（服務清單與連線端，各一次呼叫）：Cloudflare 每 5 分鐘 1200 次，還要留給 DNS。
#: 多的輪流讀（最久沒讀的先）
MAX_CONFIGS_PER_RUN = 200
ACTIVE = ("healthy", "degraded")
_PORTS = {"http": 80, "https": 443, "ssh": 22, "rdp": 3389, "smb": 445, "tcp": None}
#: 沒有內部位址的服務：回固定狀態碼、測試頁、由使用者端指定目的地的轉送
_BARE = {"hello_world", "hello-world", "bastion", "socks-proxy"}
_LOCAL = frozenset({"localhost", "127.0.0.1", "::1", "host.docker.internal", "0.0.0.0"})  # noqa: S104 — 比對字串，不是綁定


def parse_service(service: str | None) -> tuple[str, str | None, int | None]:
    """ingress 的 `service` → （協定、主機、埠）。http_status 的「埠」是狀態碼。"""
    s = (service or "").strip()
    low = s.lower()
    if not s:
        return "", None, None
    if low.startswith("http_status:"):
        code = low.partition(":")[2]
        return "http_status", None, int(code) if code.isdigit() else None
    if low in _BARE:
        return low.replace("hello-world", "hello_world"), None, None
    if low.startswith(("unix:", "unix+tls:")):
        return low.partition(":")[0], None, None
    scheme = low.partition("://")[0] if "://" in low else ""
    if not scheme:
        return low[:16], None, None
    try:
        u = urlsplit(s)
        host, port = (u.hostname or "").lower().rstrip(".") or None, u.port
    except ValueError:
        return scheme[:16], None, None
    return scheme[:16], host, port or (_PORTS.get(scheme) if host else None)


def _dt(v: Any) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00")) if v else None
    except ValueError:
        return None
    return d.replace(tzinfo=UTC) if d and d.tzinfo is None else d


def _text(v: Any, limit: int = 500) -> str | None:
    return str(v or "").strip()[:limit] or None


# ── 拉取 ─────────────────────────────────────────────────────────────

def _connectors(rows: Any) -> list[dict[str, Any]]:
    """連線清單 → 每個 cloudflared 一筆。清單端點一條連線一列（client_id）；connections 端點一個 cloudflared 一列。"""
    out: dict[str, dict[str, Any]] = {}
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        conns = r["conns"] if isinstance(r.get("conns"), list) else [r]
        cid = str(r.get("client_id") or r.get("id") or "")
        c = out.setdefault(cid, {"id": cid, "version": _text(r.get("client_version") or r.get("version"), 40),
                                 "arch": _text(r.get("arch"), 40), "origin_ip": None, "colos": [], "since": None})
        for x in conns:
            if not isinstance(x, dict):
                continue
            c["origin_ip"] = c["origin_ip"] or _text(x.get("origin_ip"), 64)
            if (colo := _text(x.get("colo_name"), 20)) and colo not in c["colos"]:
                c["colos"].append(colo)
            since = _text(x.get("opened_at"), 40)
            c["since"] = min(filter(None, (c["since"], since)), default=None)
    for c in out.values():
        c["colos"].sort()
    return [out[k] for k in sorted(out)]


def _ingress_rows(config: Any) -> list[dict[str, Any]] | None:
    """設定 → 服務清單。`config` 是 null（本機設定、cloudflared 還沒回報）回 None：不知道，不是沒有。"""
    if not isinstance(config, dict) or not isinstance(config.get("ingress"), list):
        return None
    base = config["originRequest"] if isinstance(config.get("originRequest"), dict) else {}
    out = []
    for i, r in enumerate(config["ingress"]):
        if not isinstance(r, dict):
            continue
        own = r["originRequest"] if isinstance(r.get("originRequest"), dict) else {}
        req = {**base, **own}
        scheme, host, port = parse_service(r.get("service"))
        access = req.get("access") if isinstance(req.get("access"), dict) else {}
        out.append({"position": i, "hostname": (_text(r.get("hostname"), 255) or "").lower().rstrip(".") or None,
                    "path": _text(r.get("path")), "service": _text(r.get("service"), 1000) or "", "scheme": scheme,
                    "host": host, "port": port, "no_tls_verify": bool(req.get("noTLSVerify")),
                    "access_required": bool(access.get("required"))})
    return out


async def _accounts(client: CloudflareClient, known: dict[str, str],
                    ) -> tuple[dict[str, str], bool, CloudflareError | None]:
    """看得到的帳號：zone 所屬的，加上 token 直接有權限的（tunnel 所在帳號可以沒有 zone）。

    回（帳號, 讀到完整清單了沒, 要回報的錯誤）。讀到完整清單時，不在裡面的帳號就是 token 已經看不到了。
    沒有權限列帳號很正常（token 只限定網域），不算錯誤，但也不能說別的帳號不存在。
    """
    out = dict(known)
    try:
        rows = await client.get_all("/accounts", per_page=50)
    except CloudflareError as exc:
        if exc.code == "cloudflare_rate_limited":
            raise
        return out, False, None if exc.code == "cloudflare_denied" else exc
    for a in rows:
        if a.get("id"):
            out.setdefault(str(a["id"]), str(a.get("name") or ""))
    return out, bool(rows), None


async def sync_tunnels(session: AsyncSession, server: DNSServer, client: CloudflareClient,
                       known_accounts: dict[str, str]) -> dict[str, Any]:
    """拉這個 token 看得到的 tunnel。回傳狀況（寫進 feature_status["tunnel"]）；讀取失敗不丟例外。"""
    now = datetime.now(UTC)
    status: dict[str, Any] = {"ok": False, "checked_at": now.isoformat(), "tunnels": 0, "problems": []}
    denied: list[str] = []

    def _problem(what: str, exc: CloudflareError) -> None:
        status["problems"].append({"what": what[:200], "code": exc.code, **exc.params})
        status.setdefault("code", exc.code)

    try:
        accounts, listed, failed = await _accounts(client, known_accounts)
    except CloudflareError as exc:
        _problem("accounts", exc)
        return status
    if failed is not None:
        status["partial"] = True
        _problem("accounts", failed)
    local = {t.tunnel_id: t for t in (await session.execute(
        select(CfTunnel).where(CfTunnel.server_id == server.id))).scalars()}
    for tid, t in list(local.items()) if listed else []:
        if t.account_id not in accounts:              # token 換了、或那個帳號不再給它看
            await session.delete(t)
            del local[tid]
    read: list[CfTunnel] = []
    ask: set[str] = set()                             # 清單沒有附連線端的，要另外讀
    for acc, acc_name in accounts.items():
        try:
            rows = await client.get_all(f"/accounts/{acc}/cfd_tunnel", per_page=LIST_PAGE, params={"is_deleted": "false"})
        except CloudflareError as exc:
            status["partial"] = True          # 有帳號列不出來：對不到的 tunnel 不能當成不存在
            if exc.code == "cloudflare_denied":
                denied.append(acc_name or acc)
            else:
                _problem(acc_name or acc, exc)
            continue
        status["ok"] = True
        seen = set()
        for r in rows:
            tid = str(r.get("id") or "").lower()
            if not tid or r.get("deleted_at"):
                continue
            seen.add(tid)
            t = local.get(tid)
            if t is None:
                t = local[tid] = CfTunnel(server_id=server.id, tunnel_id=tid, account_id=acc, name="", status="",
                                          config_ok=False, connectors=[])
                session.add(t)
            t.account_id, t.account_name = acc, acc_name or None
            t.name, t.status = _text(r.get("name")) or tid, str(r.get("status") or "unknown").lower()[:16]
            t.config_source = _text(r.get("config_src"), 16)
            t.cf_created_at, t.active_at = _dt(r.get("created_at")), _dt(r.get("conns_active_at"))
            t.inactive_at, t.last_seen_at = _dt(r.get("conns_inactive_at")), now
            if t.status not in ACTIVE:
                t.connectors = []
            elif conns := r.get("connections"):
                t.connectors = _connectors(conns)
            else:
                ask.add(tid)
            read.append(t)
        for tid, t in list(local.items()):
            if t.account_id == acc and tid not in seen:
                await session.delete(t)
                del local[tid]
        await session.flush()
        await _sync_routes(session, client, acc, acc_name, {k: v for k, v in local.items() if v.account_id == acc}, _problem)
    await _sync_each(session, client, read, ask, now, _problem)
    if denied and not status["ok"]:
        status["code"] = "cloudflare_denied"
    if denied:
        status["denied_accounts"] = sorted(denied)
    status["tunnels"] = len(local)
    status["problems"] = status["problems"][:20]
    return status


async def _sync_routes(session: AsyncSession, client: CloudflareClient, acc: str, acc_name: str,
                       tunnels: dict[str, CfTunnel], problem: Any) -> None:
    if not tunnels:
        return
    try:
        rows = await client.get_all(f"/accounts/{acc}/teamnet/routes", per_page=LIST_PAGE, params={"is_deleted": "false"})
    except CloudflareError as exc:
        problem(f"{acc_name or acc}: routes", exc)
        return
    await session.execute(delete(CfTunnelRoute).where(in_values(CfTunnelRoute.tunnel_ref, [t.id for t in tunnels.values()])))
    done = set()
    for r in rows:
        t = tunnels.get(str(r.get("tunnel_id") or "").lower())
        try:
            net = str(ipaddress.ip_network(str(r.get("network") or ""), strict=False))
        except ValueError:
            continue
        vnet = _text(r.get("virtual_network_name"), 200)
        if t is None or r.get("deleted_at") or (t.id, net, vnet) in done:
            continue
        done.add((t.id, net, vnet))
        session.add(CfTunnelRoute(tunnel_ref=t.id, network=net, comment=_text(r.get("comment")), virtual_network=vnet))
    await session.flush()


async def _sync_each(session: AsyncSession, client: CloudflareClient, tunnels: list[CfTunnel], ask: set[str],
                     now: datetime, problem: Any) -> None:
    """要一條一條讀的：連線端（`ask` 裡的）與服務清單。讀不到的、這一輪沒輪到的，保留上一次的內容。"""
    epoch = datetime.min.replace(tzinfo=UTC)
    for t in sorted(tunnels, key=lambda x: (x.config_checked_at or epoch, x.name))[:MAX_CONFIGS_PER_RUN]:
        base, got = f"/accounts/{t.account_id}/cfd_tunnel/{t.tunnel_id}", {}
        for what in (["connections"] if t.tunnel_id in ask else []) + ["configurations"]:
            try:
                got[what] = (await client.get(f"{base}/{what}")).get("result")
            except CloudflareError as exc:
                problem(t.name, exc)
                if exc.code == "cloudflare_rate_limited":
                    await session.flush()
                    return                   # 後面的也會失敗；下次從最久沒讀的開始
        t.config_checked_at = now            # 失敗也算試過：一直讀不到的那幾條不可以每次都排在前面
        if "connections" in got:
            t.connectors = _connectors(got["connections"])
        if "configurations" not in got:
            continue
        data = got["configurations"]
        rows = _ingress_rows(data.get("config") if isinstance(data, dict) else None)
        t.config_ok = rows is not None
        await session.execute(delete(CfTunnelIngress).where(CfTunnelIngress.tunnel_ref == t.id))
        session.add_all(CfTunnelIngress(tunnel_ref=t.id, **r) for r in rows or [])
    await session.flush()


# ── 解讀 ─────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Host:
    """IPAM 上的一筆位址（給畫面與拓樸用的最小資料）。"""
    ip_id: uuid.UUID
    ip: str
    hostname: str | None
    subnet_id: uuid.UUID
    device_id: uuid.UUID | None

    def as_dict(self) -> dict[str, Any]:
        return {"ip_id": str(self.ip_id), "ip": self.ip, "hostname": self.hostname, "subnet_id": str(self.subnet_id),
                "device_id": str(self.device_id) if self.device_id else None}


@dataclass
class Connector:
    id: str
    version: str | None
    arch: str | None
    origin_ip: str | None
    colos: list[str]
    since: str | None
    #: 從哪台防火牆出去（origin_ip 是它的公網位址）
    firewall: str | None = None
    #: 我方的公網位址是已知的，而這個連線端不從那裡出去
    foreign: bool = False


@dataclass
class Service:
    position: int
    hostname: str | None
    path: str | None
    service: str
    scheme: str
    host: str | None
    port: int | None
    no_tls_verify: bool
    access_required: bool
    target: Host | None = None
    #: address／dns／hostname／tunnel_host＝怎麼對到的；ambiguous＝有兩筆以上符合；None＝對不到
    resolved_by: str | None = None
    #: 公開 DNS 上有名稱用到這條（None＝不知道：沒有寫主機名稱，或那個網域不在同步到的公開 DNS 裡）
    published: bool | None = None
    names: list[str] = field(default_factory=list)
    #: Cloudflare Access 要不要先登入；None＝token 讀不到 Access，不知道
    login: Login | None = None

    @property
    def serves(self) -> bool:
        return self.scheme != "http_status"

    @property
    def open_to_all(self) -> bool | None:
        """不用登入就連得到。None＝不知道。cloudflared 自己驗證登入的，一定要登入。"""
        if self.access_required:
            return False
        return None if self.login is None else self.login.kind in OPEN

    def matches(self, name: str) -> bool:
        if not self.hostname or self.hostname == "*":
            return True
        if self.hostname.startswith("*."):
            return name.endswith(self.hostname[1:])
        return name == self.hostname


@dataclass
class Tunnel:
    id: uuid.UUID
    tunnel_id: str
    name: str
    status: str
    server_id: uuid.UUID
    server: str
    account: str | None
    config_source: str | None
    config_ok: bool
    active_at: datetime | None
    inactive_at: datetime | None
    last_seen_at: datetime | None
    connectors: list[Connector]
    services: list[Service]
    routes: list[CfTunnelRoute]
    #: cloudflared 跑在哪台，以及怎麼知道的（manual／connector／name／None）
    host: Host | None = None
    host_by: str | None = None
    #: 公開 DNS 上指到這條 tunnel 的名稱
    names: list[PublicName] = field(default_factory=list)

    @property
    def up(self) -> bool | None:
        """None＝不知道（太久沒讀到、或 Cloudflare 回了沒看過的狀態），不可以當成中斷。"""
        return True if self.status in ACTIVE else False if self.status in ("down", "inactive") else None

    def serving(self, name: str) -> list[Service]:
        """這個名稱會送到哪些服務（照順序；沒有路徑限制的那條符合後就不再往下）。空＝只會回錯誤頁。"""
        out = []
        for s in self.services:
            if s.matches(name):
                if s.serves:
                    out.append(s)
                if not s.path:
                    break
        return out


class _Lookup:
    """位址、名稱 → IPAM 的主機。一次查完整批。"""

    def __init__(self) -> None:
        self.by_ip: dict[str, list[Host]] = defaultdict(list)
        self.by_id: dict[uuid.UUID, Host] = {}
        self.by_name: dict[str, dict[uuid.UUID, Host]] = defaultdict(dict)
        self.dns: dict[str, set[str]] = defaultdict(set)

    @classmethod
    async def build(cls, session: AsyncSession, ips: Iterable[str], names: Iterable[str],
                    ids: Iterable[uuid.UUID]) -> _Lookup:
        from app.models.address import IPAddress
        lk = cls()
        names, ips = {n.lower() for n in names if n}, set(ips)
        rec_name = func.lower(func.rtrim(DNSRecord.name, "."))
        for n, v in (await session.execute(
                select(rec_name, DNSRecord.value)
                .where(DNSRecord.type.in_(("A", "AAAA")), internal_only(),
                       in_values(rec_name, names, type_=Text())))).all() if names else []:
            try:
                lk.dns[n].add(str(ipaddress.ip_address(v.strip())))
            except ValueError:
                continue
        ips |= {v for vs in lk.dns.values() for v in vs}
        cols = (IPAddress.id, func.host(IPAddress.ip), IPAddress.hostname, IPAddress.subnet_id, IPAddress.device_id)
        first = func.split_part(func.lower(IPAddress.hostname), ".", 1)
        short = {n for n in names if "." not in n}
        conds = [c for c in (in_values(IPAddress.ip, ips) if ips else None,
                             in_values(IPAddress.id, set(ids)) if ids else None,
                             in_values(func.lower(IPAddress.hostname), names, type_=Text()) if names else None,
                             in_values(first, short, type_=Text()) if short else None)
                 if c is not None]
        if not conds:
            return lk
        for i, ip, hn, sn, dev in (await session.execute(select(*cols).where(or_(*conds)))).all():
            h = Host(i, ip, hn, sn, dev)
            lk.by_id[i] = h
            lk.by_ip[ip].append(h)
            for key in {(hn or "").lower(), (hn or "").lower().partition(".")[0]} - {""}:
                lk.by_name[key][i] = h
        return lk

    def address(self, ip: str, scope: set[str]) -> tuple[Host | None, str | None]:
        hits = [h for h in self.by_ip.get(ip, []) if not scope or str(h.subnet_id) in scope]
        return (hits[0], None) if len(hits) == 1 else (None, "ambiguous" if hits else None)

    def host(self, name: str, scope: set[str]) -> tuple[Host | None, str | None]:
        """位址、DNS 名稱或主機名稱 → （主機, 怎麼對到的）。"""
        try:
            h, why = self.address(str(ipaddress.ip_address(name)), scope)
            return h, "address" if h else why
        except ValueError:
            pass
        addrs = self.dns.get(name, set())
        if addrs:
            hits = {h.ip_id: h for a in addrs if (h := self.address(a, scope)[0])}
            if len(addrs) == 1 and hits:
                return next(iter(hits.values())), "dns"
            return None, "ambiguous" if len(addrs) > 1 else None
        named = [h for h in self.by_name.get(name, {}).values() if not scope or str(h.subnet_id) in scope]
        # 同一台有好幾個位址時主機名稱會重複；同一個裝置就取第一個位址
        if len(named) > 1 and named[0].device_id and len({h.device_id for h in named}) == 1:
            named = sorted(named, key=lambda h: ipaddress.ip_address(h.ip).packed)[:1]
        return (named[0], "hostname") if len(named) == 1 else (None, "ambiguous" if named else None)


async def load(session: AsyncSession, *, tunnel_ref: uuid.UUID | None = None,
               names: dict[str, PublicName] | None = None,
               server_ids: set[uuid.UUID] | None = None) -> list[Tunnel]:
    """啟用中的 Cloudflare 整合上的 tunnel，連同服務對到的主機。兩個 token 看到同一條時只留一份
    （最近讀到的、讀得到服務清單的優先）。太久沒讀到的，狀態是 unknown。

    `names`：呼叫端已經讀過公開 DNS 的名稱時帶進來，不要再讀一次。
    `server_ids`：只看這幾個帳號的（依授權過濾）。要在挑「留哪一份」之前就過濾，不然會被看不到的那份取代。
    """
    from app.services.external_dns import get_settings, own_address_map, owner_of
    q = (select(CfTunnel, DNSServer).join(DNSServer, DNSServer.id == CfTunnel.server_id)
         .where(DNSServer.enabled.is_(True), DNSServer.type == "cloudflare"))
    if tunnel_ref is not None:
        q = q.where(CfTunnel.id == tunnel_ref)
    if server_ids is not None:
        q = q.where(in_values(CfTunnel.server_id, server_ids))
    copies: dict[str, list[tuple[CfTunnel, DNSServer]]] = defaultdict(list)
    for t, s in (await session.execute(q)).all():
        copies[t.tunnel_id].append((t, s))
    if not copies:
        return []

    def old(t: CfTunnel, s: DNSServer) -> bool:
        return is_stale(t.last_seen_at, stale_before(s))

    best = {tid: min(c, key=lambda x: (old(*x), not feature_ok(x[1], "tunnel"), not x[0].config_ok, str(x[0].id)))
            for tid, c in copies.items()}
    rows = dict(sorted(best.items(), key=lambda kv: (kv[1][0].name.lower(), kv[0])))
    # 指定的主機跟著 tunnel 走，不跟著是哪個整合讀到的
    pinned = {tid: best[tid][0].host_ip_id or next((t.host_ip_id for t, _ in c if t.host_ip_id), None)
              for tid, c in copies.items()}
    refs = [t.id for t, _ in rows.values()]
    ingress: dict[uuid.UUID, list[CfTunnelIngress]] = defaultdict(list)
    for i in (await session.execute(select(CfTunnelIngress).where(in_values(CfTunnelIngress.tunnel_ref, refs))
                                    .order_by(CfTunnelIngress.position))).scalars():
        ingress[i.tunnel_ref].append(i)
    routes: dict[uuid.UUID, list[CfTunnelRoute]] = defaultdict(list)
    for r in (await session.execute(select(CfTunnelRoute).where(in_values(CfTunnelRoute.tunnel_ref, refs))
                                    .order_by(CfTunnelRoute.network))).scalars():
        routes[r.tunnel_ref].append(r)
    public = names if names is not None else await public_names(session)
    by_tunnel: dict[str, list[PublicName]] = defaultdict(list)
    for n in public.values():
        if n.tunnel:
            by_tunnel[n.tunnel].append(n)
    zones = tuple(z.strip().rstrip(".").lower() for z in (await session.execute(
        select(DNSZone.name).join(DNSServer, DNSServer.id == DNSZone.server_id)
        .where(DNSServer.type.in_(PUBLIC_DNS_TYPES), DNSServer.enabled.is_(True)))).scalars())

    def known_zone(host: str) -> bool:
        h = host.removeprefix("*.")
        return any(h == z or h.endswith("." + z) for z in zones)

    targets = {i.host for rs in ingress.values() for i in rs if i.host}
    ips: set[str] = {c["origin_ip"] for t, _ in rows.values() for c in t.connectors or [] if c.get("origin_ip")}
    texts: set[str] = {t.name.lower() for t, _ in rows.values()}
    for h in targets:
        try:
            ips.add(str(ipaddress.ip_address(h)))
        except ValueError:
            texts.add(h)
    lk = await _Lookup.build(session, {x for x in ips if _valid_ip(x)}, texts,
                             [i for i in pinned.values() if i])
    own, settings = await own_address_map(session), await get_settings(session)
    ranges = settings["public_ranges"]
    access = await AccessIndex.load(session)
    # 我方的公網位址是已知的，才能說「這個不是我方的」；IPv4 與 IPv6 分開看。IPv6 沒有 NAT，防火牆自己有 IPv6 位址
    # 不代表主機出去也用它，要設了我方的 IPv6 公網網段才判斷
    ours = {v for r in ranges if (v := _family(r))}
    if any(o.firewall and _family(a) == 4 and not is_internal_address(a) for a, o in own.items()):
        ours.add(4)

    out: list[Tunnel] = []
    for t, s in rows.values():
        scope = {str(x) for x in s.scope_subnet_ids or []}
        v = Tunnel(id=t.id, tunnel_id=t.tunnel_id, name=t.name, status="unknown" if old(t, s) else t.status, server_id=s.id, server=s.name,
                   account=t.account_name, config_source=t.config_source, config_ok=t.config_ok, active_at=t.active_at,
                   inactive_at=t.inactive_at, last_seen_at=t.last_seen_at, connectors=[], services=[],
                   routes=routes[t.id], names=sorted(by_tunnel.get(t.tunnel_id, []), key=lambda n: n.name))
        for c in t.connectors or []:
            ip = c.get("origin_ip")
            o = owner_of(ip, own, ranges) if ip and _valid_ip(ip) else None
            mine = lk.address(ip, scope)[0] if ip else None
            v.connectors.append(Connector(
                id=str(c.get("id") or ""), version=c.get("version"), arch=c.get("arch"), origin_ip=ip,
                colos=list(c.get("colos") or []), since=c.get("since"), firewall=o.firewall if o else None,
                foreign=bool(ip and _family(ip) in ours and o is None and mine is None)))
        _find_host(v, pinned[t.tunnel_id], lk, scope)
        for i in ingress[t.id]:
            x = Service(position=i.position, hostname=i.hostname, path=i.path, service=i.service, scheme=i.scheme,
                        host=i.host, port=i.port, no_tls_verify=i.no_tls_verify, access_required=i.access_required)
            if i.host in _LOCAL or i.scheme in ("unix", "unix+tls"):
                x.target, x.resolved_by = v.host, "tunnel_host" if v.host else None
            elif i.host:
                x.target, x.resolved_by = lk.host(i.host, scope)
            v.services.append(x)
        for n in v.names:
            for x in v.serving(n.name):
                x.names.append(n.name)
            if n.wildcard:
                # `*.example.com` 指到這條 tunnel：底下自己沒有紀錄的名稱都走這裡
                for x in v.services:
                    if x.hostname and x.hostname.endswith(n.name[1:]) and x.hostname not in public and not x.names:
                        x.names.append(x.hostname)
        for x in v.services:
            x.published = True if x.names else (False if x.hostname and known_zone(x.hostname) else None)
            x.login = effective(access.of(n, s.id, x.path) for n in x.names or [x.hostname] if n)
        out.append(v)
    return out


def _valid_ip(v: str) -> bool:
    try:
        ipaddress.ip_address(v)
    except ValueError:
        return False
    return True


def _family(net: str) -> int | None:
    try:
        return ipaddress.ip_network(net, strict=False).version
    except ValueError:
        return None


def _find_host(v: Tunnel, pinned: uuid.UUID | None, lk: _Lookup, scope: set[str]) -> None:
    if pinned and (h := lk.by_id.get(pinned)):
        v.host, v.host_by = h, "manual"
        return
    # 連線端直接用自己的位址出去（IPv6、或主機本身就是公網位址）；是防火牆的位址就不是它
    direct = {h.ip_id: h for c in v.connectors if c.origin_ip and not c.firewall
              and (h := lk.address(c.origin_ip, scope)[0])}
    if len(direct) == 1:
        v.host, v.host_by = next(iter(direct.values())), "connector"
        return
    h, how = lk.host(v.name.lower(), scope)
    if h is not None and how in ("dns", "hostname"):
        v.host, v.host_by = h, "name"


def opens(x: Service) -> bool:
    """這條服務算不算對外的開口：固定狀態碼與測試頁不通到內部；沒有寫主機名稱又沒有名稱用到的那條沒人連得到。"""
    return x.serves and x.scheme != "hello_world" and x.published is not False and bool(x.hostname or x.names)


async def surface_rows(session: AsyncSession, identity: Any) -> list[dict[str, Any]]:
    """經過 Tunnel 發布的服務，形狀照 `fw_lookup.attack_surface`（`via="tunnel"`）。

    防火牆上沒有對應的開口（cloudflared 是從裡面連出去的），只看 NAT 與規則就完全看不到這些服務。
    中斷的 tunnel 也列（`tunnel.up`＝false）：連線回來就又通了。`identity` 是那邊查 IPAM 身分的函式。
    """
    out: list[dict[str, Any]] = []
    for t in await load(session):
        for x in t.services:
            if not opens(x):
                continue
            if x.target is not None:
                ident = await identity(None, x.target.ip_id)
            elif x.host and _valid_ip(x.host) and x.host not in _LOCAL:
                # 有兩筆以上符合（重疊網段）＝不知道是哪一台，不是沒有登記
                ident = {"registered": None if x.resolved_by == "ambiguous" else False, "ip": x.host}
            else:
                ident = {"registered": None}
            # 內部 DNS 指向這台主機的名稱走不到 tunnel；連得到的是公開 DNS 上那幾個
            ident["fqdns"] = []
            out.append({
                "via": "tunnel", "source": "cloudflare", "firewall": t.name,
                "name": (x.hostname or "*") + (x.path or ""), "protocol": "tcp", "port": x.port,
                "descr": x.service[:120], "identity": ident, "origin": f"cf:{t.server_id}",
                "public_names": [{"name": n, "proxied": True, "address": None, "ambiguous": False,
                                  "login": x.login.as_dict() if x.login else None}
                                 for n in sorted(x.names) or [x.hostname]],
                "tunnel": {"id": str(t.id), "name": t.name, "status": t.status, "up": t.up, "service": x.service,
                           "access": x.access_required, "open_to_all": x.open_to_all, "published": x.published, "resolved_by": x.resolved_by,
                           "host": t.host.as_dict() if t.host else None}})
    return out
