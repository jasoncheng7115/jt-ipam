"""VyOS 唯讀同步（HTTPS REST API）。**只呼叫 `/retrieve`、`/show`、`/info`，永遠不呼叫 `/configure`。**

# 呼叫方式

    POST https://<router>/retrieve   data={"op":"showConfig","path":["firewall"]}  key=<金鑰>
    POST https://<router>/show       data={"op":"show","path":["arp"]}             key=<金鑰>

表單欄位（`data`＋`key`）從 1.3 到 rolling 都收；回 `{"success": bool, "data": …, "error": …}`。
設定是巢狀 JSON（單一值是字串、多個值是陣列，`"disable": {}` 這種空物件表示「有設」）；
`show` 指令回的是給人看的文字表格（表頭、一排 `----`、資料列），依那排破折號切欄位。

# 實機驗過的回應（2026.11.26 rolling，開發機上的容器）

- 金鑰錯：HTTP 401 `{"success": false, "error": "Valid API key is required"}`
- 路徑底下沒有設定：HTTP 400 `"Configuration under specified path is empty"` —— **不是錯誤**，就是空的
- `show arp`：`Address  Interface  Link layer address  State`（1.3 是 `arp -n` 的格式，沒有 State）
- `show dhcp server leases`：`IP Address  MAC address  State  Lease start  Lease expiration  Remaining  Pool  Hostname  Origin`
- `show vpn ipsec connections`：`Connection  State  Type  Remote address  …`，通道列名稱是 `<peer>-tunnel-<n>`

# 1.3 與 1.4 以後的設定樹不同

- 防火牆：1.4 起 `firewall ipv4 forward filter rule N`、`firewall ipv4 name X rule N`；1.3 是 `firewall name X rule N`
- 介面名稱：1.4 起 `inbound-interface {name: eth0}`；1.3 是字串
- DHCP：1.4 起 `subnet X option default-router`；1.3 是 `subnet X default-router`、`dns-server`
兩種都收。
"""

from __future__ import annotations

import ipaddress
import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.safe_http import UnsafeOutboundURL, safe_request, transport_detail
from app.core.security import decrypt_secret, encrypt_secret
from app.core.ui_error import UiError
from app.models.vyos import VyOSGroup, VyOSRouter, VyOSRule
from app.services.dhcp_leases import LeaseRun
from app.services.fw_sightings import SightingBatch
from app.services.hostname_reports import HostnameRun, enabled_peers
from app.services.ip_autocreate import match_existing
from app.services.nat_sources import single_address


class VyOSError(UiError, RuntimeError):
    """與這台 VyOS 溝通時的錯誤（訊息直接顯示給管理員，要講得出下一步）。"""


#: jt-ipam 只會打這三支（守門測試：不可以出現 /configure、/config-file、/image、/reset…）
READ_ENDPOINTS = ("/retrieve", "/show", "/info")
_EMPTY = "configuration under specified path is empty"
_DIAG_TIMEOUT = 8.0


def _aad(router_id: uuid.UUID) -> bytes:
    return f"vyos_router:{router_id}:api_key".encode()


def encrypt_api_key(router_id: uuid.UUID, key: str) -> tuple[bytes, bytes]:
    return encrypt_secret(key, aad=_aad(router_id))


def _decrypt_key(r: VyOSRouter) -> str:
    return decrypt_secret(r.api_key_enc, r.api_key_nonce, aad=_aad(r.id)).decode("utf-8")


# ─────────────────── 傳輸層 ───────────────────
async def _call(r: VyOSRouter, endpoint: str, payload: dict[str, Any] | None, *, timeout: float = 20.0) -> Any:
    """打一支唯讀端點，回 `data`。路徑底下沒有設定時回 None（不是錯誤）。"""
    assert endpoint in READ_ENDPOINTS, endpoint                     # 唯讀：只准這三支
    url = f"{r.api_url.rstrip('/')}{endpoint}"
    try:
        if payload is None:            # /info 只收 GET、不需要金鑰
            resp = await safe_request("GET", url, timeout=timeout, verify=r.verify_tls,
                                      headers={"Accept": "application/json"}, follow_redirects=False)
        else:
            form = {"data": json.dumps(payload), "key": _decrypt_key(r)}
            resp = await safe_request(
                "POST", url, content=urlencode(form).encode(), timeout=timeout, verify=r.verify_tls,
                headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
                follow_redirects=False,
            )
    except UnsafeOutboundURL as exc:
        raise VyOSError(f"SSRF guard rejected URL: {exc}", code="vyos_ssrf", reason=str(exc)[:200]) from exc
    except httpx.HTTPError as exc:
        raise VyOSError(f"transport: {transport_detail(exc)}", code="vyos_transport",
                        reason=transport_detail(exc)) from exc
    try:
        body = json.loads(resp.text)
    except ValueError as exc:
        if resp.status_code == 404:
            raise VyOSError("404：這台沒有開 REST API（service https api rest）", code="vyos_rest_off") from exc
        snippet = " ".join(resp.text[:120].split())
        raise VyOSError(f"HTTP {resp.status_code} 回應不是 JSON：{snippet!r}", code="vyos_not_json",
                        status=resp.status_code, snippet=snippet) from exc
    err = str(body.get("error") or "").strip() if isinstance(body, dict) else ""
    if resp.status_code == 401 or "api key" in err.lower():
        raise VyOSError(f"{resp.status_code} {err or 'unauthorized'}", code="vyos_bad_key")
    if not isinstance(body, dict) or not body.get("success"):
        if _EMPTY in err.lower():
            return None
        raise VyOSError(f"{endpoint}: {err or body}", code="vyos_api_failed",
                        endpoint=endpoint, reason=(err or str(body))[:200])
    return body.get("data")


async def config(r: VyOSRouter, *path: str) -> dict[str, Any]:
    data = await _call(r, "/retrieve", {"op": "showConfig", "path": list(path)})
    return data if isinstance(data, dict) else {}


async def show(r: VyOSRouter, *path: str) -> str:
    data = await _call(r, "/show", {"op": "show", "path": list(path)})
    return data if isinstance(data, str) else ""


async def info(r: VyOSRouter) -> dict[str, Any]:
    """`/info`：版本與主機名稱（1.5 起才有；舊版沒有這支就回空）。"""
    try:
        data = await _call(r, "/info", None, timeout=10.0)
    except VyOSError as exc:
        if exc.code in ("vyos_not_json", "vyos_rest_off", "vyos_api_failed"):
            return {}
        raise
    if isinstance(data, dict) and data.get("version"):
        r.version = str(data["version"])[:64]
    return data if isinstance(data, dict) else {}


# ─────────────────── 小工具 ───────────────────
def parse_table(text: str) -> list[dict[str, str]]:
    """VyOS 的 show 表格 → 每列一個 dict（鍵是表頭）。

    格式是「表頭、一排破折號、資料列」，破折號的每一段就是一欄的範圍；表頭前面的說明行（`Codes: …`）不算。
    欄位內容可能比破折號長（最後一欄）或空白；續行（第一欄空白）併進上一列，不另成一筆。
    """
    lines = text.splitlines()
    dash = next((i for i, ln in enumerate(lines) if ln.strip() and set(ln.strip()) <= {"-", " "}), None)
    if dash is None or dash == 0:
        return []
    spans = [(m.start(), m.end()) for m in re.finditer(r"-+", lines[dash])]
    header = lines[dash - 1]

    def cut(ln: str) -> list[str]:
        out = []
        for i, (a, b) in enumerate(spans):
            end = spans[i + 1][0] if i + 1 < len(spans) else len(ln)
            out.append(ln[a:max(b, end)].strip())
        return out

    keys = cut(header)
    rows: list[dict[str, str]] = []
    for ln in lines[dash + 1:]:
        if not ln.strip():
            continue
        vals = cut(ln)
        if not vals[0] and rows:
            continue                       # 續行（例如介面的第二個位址）
        rows.append(dict(zip(keys, vals, strict=False)))
    return rows


def _list(v: Any) -> list[str]:
    if v is None:
        return []
    if isinstance(v, list):
        return [str(x) for x in v]
    if isinstance(v, dict):
        return [str(k) for k in v]
    return [str(v)]


def _valid_ip(v: object) -> str | None:
    s = str(v or "").strip().split("/")[0]
    if not s:
        return None
    try:
        return str(ipaddress.ip_address(s))
    except ValueError:
        return None


def _norm_mac(v: object) -> str | None:
    s = re.sub(r"[^0-9a-fA-F]", "", str(v or ""))
    if len(s) != 12 or s in ("000000000000", "ffffffffffff"):
        return None
    return ":".join(s[i:i + 2] for i in range(0, 12, 2)).lower()


def _iface(v: Any) -> str | None:
    """1.4 起 `{"name": "eth0"}`、1.3 是字串；`group` 型的介面群組也接受。"""
    if isinstance(v, dict):
        if v.get("name"):
            return str(v["name"])
        if v.get("group"):
            return f"group:{v['group']}"
        return None
    return str(v) if v else None


def _scope(r: VyOSRouter) -> list[uuid.UUID] | None:
    return list(r.scope_subnet_ids) if r.scope_subnet_ids else None


def _side(d: Any) -> str | None:
    """規則的來源／目的：位址或群組名稱（群組寫成 `group:<名稱>`，跟其他廠牌的物件名稱同一個意思）。"""
    if not isinstance(d, dict):
        return None
    parts = _list(d.get("address")) + _list(d.get("fqdn"))
    grp = d.get("group") if isinstance(d.get("group"), dict) else {}
    for kind in ("address-group", "network-group", "domain-group"):
        parts += [f"group:{g}" for g in _list(grp.get(kind))]
    return ", ".join(parts) or None


# ─────────────────── 防火牆規則與群組 ───────────────────
def iter_rulesets(fw: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """設定樹裡所有規則集 → (名稱, {編號: 規則})。1.4 起的 ipv4／ipv6 樹與 1.3 的 name 樹都收。"""
    out: list[tuple[str, dict[str, Any]]] = []
    for fam in ("ipv4", "ipv6"):
        tree = fw.get(fam) if isinstance(fw.get(fam), dict) else {}
        for hook in ("forward", "input", "output", "prerouting"):
            for table, body in (tree.get(hook) or {}).items() if isinstance(tree.get(hook), dict) else []:
                if isinstance(body, dict) and isinstance(body.get("rule"), dict):
                    out.append((f"{fam} {hook} {table}", body["rule"]))
        for name, body in (tree.get("name") or {}).items() if isinstance(tree.get("name"), dict) else []:
            if isinstance(body, dict) and isinstance(body.get("rule"), dict):
                out.append((f"{fam} name {name}", body["rule"]))
    for key in ("name", "ipv6-name"):                                # 1.3
        for name, body in (fw.get(key) or {}).items() if isinstance(fw.get(key), dict) else []:
            if isinstance(body, dict) and isinstance(body.get("rule"), dict):
                out.append((f"{key} {name}", body["rule"]))
    return out


async def sync_rules(session: AsyncSession, r: VyOSRouter, fw: dict[str, Any]) -> int:
    now = datetime.now(UTC)
    existing = {(x.ruleset, x.number): x for x in (await session.execute(
        select(VyOSRule).where(VyOSRule.router_id == r.id))).scalars().all()}
    seen: set[tuple[str, int]] = set()
    for ruleset, rules in iter_rulesets(fw):
        for num, d in rules.items():
            if not str(num).isdigit() or not isinstance(d, dict):
                continue
            key = (ruleset[:160], int(num))
            seen.add(key)
            row = existing.get(key) or VyOSRule(router_id=r.id, ruleset=key[0], number=key[1])
            row.action = str(d.get("action") or "")[:16] or None
            row.disabled = "disable" in d
            row.description = str(d.get("description") or "") or None
            row.source = _side(d.get("source"))
            row.destination = _side(d.get("destination"))
            row.protocol = str(d.get("protocol") or "")[:32] or None
            dst = d.get("destination") if isinstance(d.get("destination"), dict) else {}
            row.dst_port = ", ".join(_list(dst.get("port")))[:128] or None
            row.raw = d
            row.last_sync_at = now
            if row.id is None:
                session.add(row)
    for key, obj in existing.items():
        if key not in seen:
            await session.delete(obj)
    return len(seen)


_GROUP_MEMBER_KEY = {"address-group": "address", "network-group": "network", "ipv6-address-group": "address",
                     "ipv6-network-group": "network", "port-group": "port", "domain-group": "address"}


async def sync_groups(session: AsyncSession, r: VyOSRouter, fw: dict[str, Any]) -> int:
    now = datetime.now(UTC)
    groups = fw.get("group") if isinstance(fw.get("group"), dict) else {}
    existing = {(g.kind, g.name): g for g in (await session.execute(
        select(VyOSGroup).where(VyOSGroup.router_id == r.id))).scalars().all()}
    seen: set[tuple[str, str]] = set()
    for kind, member_key in _GROUP_MEMBER_KEY.items():
        for name, d in (groups.get(kind) or {}).items() if isinstance(groups.get(kind), dict) else []:
            if not isinstance(d, dict):
                continue
            key = (kind, str(name)[:255])
            seen.add(key)
            g = existing.get(key) or VyOSGroup(router_id=r.id, kind=kind, name=key[1])
            g.members = _list(d.get(member_key)) + [f"group:{x}" for x in _list(d.get("include"))]
            g.description = str(d.get("description") or "") or None
            g.last_sync_at = now
            if g.id is None:
                session.add(g)
    for key, obj in existing.items():
        if key not in seen:
            await session.delete(obj)
    return len(seen)


# ─────────────────── NAT ───────────────────
def _port(v: Any) -> tuple[int | None, int | None]:
    """`443`、`8000-8010`；`http`、多個埠（逗號）這種寫法只留在原始設定，不硬塞數字。"""
    s = str(v or "").strip()
    m = re.fullmatch(r"(\d+)(?:-(\d+))?", s)
    if not m:
        return None, None
    a = int(m.group(1))
    b = int(m.group(2)) if m.group(2) else None
    return a, (b if b and b != a else None)


async def sync_nat(session: AsyncSession, r: VyOSRouter) -> int:
    """目的地 NAT → 共用 `nat_translations`（`source_origin = vyos:<id>`）。來源 NAT 是出向，不算對外開放。"""
    from app.models.nat import NATTranslation

    dest = (await config(r, "nat", "destination")).get("rule") or {}
    origin = f"vyos:{r.id}"
    scope_ids = _scope(r)
    existing = {n.external_id: n for n in (await session.execute(
        select(NATTranslation).where(NATTranslation.source_origin == origin))).scalars().all()}

    async def _ip_id(v: Any, *, external: bool) -> uuid.UUID | None:
        ip = _valid_ip(v)
        if ip is None or ipaddress.ip_address(ip).is_unspecified:
            return None
        hit, amb = await match_existing(session, ip, scope_ids)
        if external and hit is None and not amb and scope_ids:
            hit, _amb = await match_existing(session, ip, None)      # 對外位址常不在關聯子網路裡
        return hit.id if hit is not None else None

    now = datetime.now(UTC)
    seen: set[str] = set()
    for num, d in dest.items() if isinstance(dest, dict) else []:
        if not isinstance(d, dict):
            continue
        tr = d.get("translation") if isinstance(d.get("translation"), dict) else {}
        if not tr.get("address") and not tr.get("port"):
            continue
        ext_id = f"destination:{num}"[:64]
        seen.add(ext_id)
        n = existing.get(ext_id) or NATTranslation(source_origin=origin, external_id=ext_id)
        dst = d.get("destination") if isinstance(d.get("destination"), dict) else {}
        n.name = (str(d.get("description") or "") or f"destination {num}")[:255]
        n.type = "port_forward"
        n.disabled = "disable" in d
        n.description = str(d.get("description") or "") or None
        n.src_ip_id = await _ip_id(dst.get("address"), external=True)
        n.ext_address = single_address(dst.get("address"))
        n.dst_ip_id = await _ip_id(tr.get("address"), external=False)
        n.src_port, n.src_port_to = _port(dst.get("port"))
        n.dst_port, n.dst_port_to = _port(tr.get("port"))
        n.src_interface = (_iface(d.get("inbound-interface")) or "")[:64] or None
        proto = str(d.get("protocol") or "any").strip().lower()
        n.protocol = proto if proto in ("tcp", "udp", "tcp_udp", "icmp", "any") else "any"
        n.updated_at = now
        if n.id is None:
            session.add(n)
    for ext_id, obj in existing.items():
        if ext_id not in seen:
            await session.delete(obj)
    return len(seen)


# ─────────────────── ARP ───────────────────
async def sync_arp(session: AsyncSession, r: VyOSRouter) -> int:
    """`show arp`：有 State 欄（1.4 起）時**只有 REACHABLE 算上線證據**（`arp:vyos`）；
    其他狀態、以及 1.3 那種沒有狀態的格式只補 MAC —— 不知道能撐多久，就不拿它宣稱上線。"""
    text = await show(r, "arp")
    rows = parse_table(text)
    if not rows:
        # 1.3：`arp -n` 的格式（沒有分隔線、沒有狀態）→ 逐行抓位址與 MAC，只補 MAC
        for ln in text.splitlines():
            m = re.match(r"\s*(\S+)\s+\S+\s+([0-9a-fA-F:]{17})\s", ln + " ")
            if m and _valid_ip(m.group(1)):
                rows.append({"Address": m.group(1), "Link layer address": m.group(2), "State": ""})
    batch = SightingBatch(session, source="vyos", subnet_ids=_scope(r))
    for d in rows:
        ip = d.get("Address") or d.get("IP Address") or ""
        mac = _norm_mac(d.get("Link layer address") or d.get("HWaddress") or d.get("MAC"))
        state = (d.get("State") or "").upper()
        if state in ("PERMANENT", "NOARP", "FAILED", "INCOMPLETE") or mac is None:
            continue
        batch.add(ip, evidence="arp:vyos" if state == "REACHABLE" else None, mac=mac)
    return sum(1 for found, _e in await batch.flush() if found)


# ─────────────────── DHCP ───────────────────
def dhcp_layout(cfg: dict[str, Any]) -> tuple[list[dict[str, Any]], list[Any]]:
    """DHCP 伺服器設定 → (發放範圍, 固定配置)。純函式，1.3 與 1.4 起的寫法都收。"""
    from app.services.dhcp_reservations import Reservation
    pools: list[dict[str, Any]] = []
    res: list[Any] = []
    for _net_name, net in (cfg.get("shared-network-name") or {}).items():
        if not isinstance(net, dict) or "disable" in net:
            continue
        for cidr, sub in (net.get("subnet") or {}).items():
            if not isinstance(sub, dict):
                continue
            opt = sub.get("option") if isinstance(sub.get("option"), dict) else {}
            gw = opt.get("default-router") or sub.get("default-router")
            dns = _list(opt.get("name-server") or sub.get("name-server") or sub.get("dns-server"))
            ranges = sub.get("range") if isinstance(sub.get("range"), dict) else {}
            for rng in ranges.values():
                if not isinstance(rng, dict):
                    continue
                a, b = _valid_ip(rng.get("start")), _valid_ip(rng.get("stop"))
                if a and b:
                    pools.append({"subnet_cidr": str(cidr), "start_ip": a, "end_ip": b,
                                  "family": 6 if ":" in a else 4, "gateway": _valid_ip(gw),
                                  "dns_servers": ", ".join(dns)[:255] or None})
            for host, sm in (sub.get("static-mapping") or {}).items():
                if not isinstance(sm, dict) or "disable" in sm:
                    continue
                ip = _valid_ip(sm.get("ip-address"))
                if ip:
                    res.append(Reservation(ip=ip, mac=_norm_mac(sm.get("mac") or sm.get("mac-address")),
                                           hostname=str(host)[:255], description=str(sm.get("description") or "")[:255] or None))
    return pools, res


async def sync_dhcp(session: AsyncSession, r: VyOSRouter) -> dict[str, Any]:
    """發放範圍、固定配置（設定）＋目前的租約（`show dhcp server leases`）。"""
    from app.models.dhcp import DHCPPoolRange
    from app.models.subnet import Subnet
    from app.services.dhcp_reservations import replace_reservations

    cfg = await config(r, "service", "dhcp-server")
    pools, res = dhcp_layout(cfg)
    leases = parse_table(await show(r, "dhcp", "server", "leases")) if cfg else []

    now = datetime.now(UTC)
    n_res = await replace_reservations(session, source_type="vyos", source_id=r.id, source_name=r.name,
                                       engine="vyos", rows=res)
    await session.execute(delete(DHCPPoolRange).where(
        DHCPPoolRange.source_type == "vyos", DHCPPoolRange.source_id == r.id))
    for p in pools:
        session.add(DHCPPoolRange(source_type="vyos", source_id=r.id, source_name=r.name,
                                  subnet_cidr=p["subnet_cidr"], start_ip=p["start_ip"], end_ip=p["end_ip"],
                                  family=p["family"], source="vyos", synced_at=now))
    # 子網路的閘道／DNS 只在原本空著時補（人工填的值優先，跟 MikroTik 一樣）
    for p in pools:
        if not (p["gateway"] or p["dns_servers"]):
            continue
        sub = (await session.execute(select(Subnet).where(Subnet.cidr == p["subnet_cidr"]).limit(1))).scalars().first()
        if sub is None:
            continue
        if p["gateway"] and not sub.gateway:
            sub.gateway = p["gateway"]
        if p["dns_servers"] and not sub.dns_servers:
            sub.dns_servers = p["dns_servers"]

    hn_run = HostnameRun(session, source="vyos", origin=f"vyos:{r.id}", peers=await enabled_peers(session, VyOSRouter))
    lease_run = LeaseRun(session, source_type="vyos", source_id=r.id)
    batch = SightingBatch(session, source="vyos", subnet_ids=_scope(r), lease_run=lease_run, hn_run=hn_run)
    for d in leases:
        if (d.get("State") or "active").lower() not in ("active", "bound"):
            continue                       # expired／released 不是有效租約
        host = (d.get("Hostname") or "").strip()
        batch.add(d.get("IP Address") or d.get("IP address") or "", evidence="lease:vyos",
                  mac=_norm_mac(d.get("MAC address") or d.get("Hardware address")),
                  hostname=host if host and host != "-" else None)
    seen = sum(1 for found, _e in await batch.flush() if found)
    await hn_run.finish(complete=True)
    await lease_run.finish(complete=True)
    return {"dhcp_ranges": len(pools), "dhcp_reservations": n_res, "dhcp": seen}


# ─────────────────── 站對站 VPN ───────────────────
async def sync_vpn(session: AsyncSession, r: VyOSRouter) -> dict[str, Any]:
    """IPsec 站對站 peer → 共用 vpn_tunnels；狀態看 `show vpn ipsec connections`（有任何通道 up 就算通）。"""
    from app.models.physical import VPNTunnel
    from app.services.vpn_pairing import link_peers, resolve_device_for

    peers = (await config(r, "vpn", "ipsec", "site-to-site")).get("peer") or {}
    up: set[str] = set()
    if peers:
        for row in parse_table(await show(r, "vpn", "ipsec", "connections")):
            name = row.get("Connection") or ""
            if (row.get("State") or "").lower() == "up":
                up.add(name.split("-tunnel-")[0])
    origin = f"vyos:{r.id}"
    prefix = f"{r.name}/ipsec/"
    dev = await resolve_device_for(session, api_url=r.api_url, name=r.name)
    seen: set[str] = set()
    for peer, d in peers.items() if isinstance(peers, dict) else []:
        if not isinstance(d, dict) or "disable" in d:
            continue
        tname = f"{prefix}{peer}"[:128]
        seen.add(tname)
        t = (await session.execute(select(VPNTunnel).where(VPNTunnel.name == tname))).scalars().first()
        if t is None:
            t = VPNTunnel(name=tname, type="ipsec_ikev2")
            session.add(t)
        t.source_origin = origin
        t.status = "active" if str(peer) in up else "offline"
        local, remote = str(d.get("local-address") or ""), str(d.get("remote-address") or peer)
        t.a_endpoint = _valid_ip(local) or (local[:255] or None)
        t.b_endpoint = _valid_ip(remote) or (remote[:255] or None)
        t.a_device_id = dev
    for t in (await session.execute(select(VPNTunnel).where(VPNTunnel.source_origin == origin))).scalars().all():
        if t.name not in seen:
            await session.delete(t)
    await link_peers(session)
    return {"tunnels": len(seen)}


# ─────────────────── 診斷與主流程 ───────────────────
async def diagnose(r: VyOSRouter) -> dict[str, Any]:
    """測試連線：版本，再逐項回報讀不讀得到與筆數。金鑰錯直接丟錯（每一項都會是同一個錯）。"""
    import asyncio

    meta = await info(r)
    await config(r, "system", "host-name")             # 金鑰、REST 沒開在這裡就講清楚
    out: dict[str, Any] = {"api_url": r.api_url, "version": r.version, "hostname": meta.get("hostname")}

    async def _probe(label: str, coro: Any, count: Any) -> dict[str, Any]:
        try:
            return {"endpoint": label, "ok": True, "rows": count(await coro)}
        except VyOSError as exc:
            return {"endpoint": label, "ok": False, "error": str(exc)[:200]}

    fw_rules = lambda fw: sum(len(x) for _n, x in iter_rulesets(fw))  # noqa: E731
    checks = list(await asyncio.gather(
        _probe("firewall_rules", config(r, "firewall"), fw_rules),
        _probe("nat", config(r, "nat", "destination"), lambda d: len(d.get("rule") or {})),
        _probe("dhcp_config", config(r, "service", "dhcp-server"), lambda c: sum(len(p) for p in dhcp_layout(c))),
        _probe("dhcp_leases", show(r, "dhcp", "server", "leases"), lambda t: len(parse_table(t))),
        _probe("arp", show(r, "arp"), lambda t: len(parse_table(t))),
        _probe("ipsec", config(r, "vpn", "ipsec", "site-to-site"), lambda c: len(c.get("peer") or {})),
    ))
    out["checks"] = checks
    out["ok_count"] = sum(1 for c in checks if c["ok"])
    return out


async def sync_instance(session: AsyncSession, r: VyOSRouter) -> dict[str, Any]:
    """跑所有啟用的同步；每個區段各自隔離（一段失敗不拖垮其他段）。"""
    counts: dict[str, Any] = {}
    errors: dict[str, str] = {}

    async def _section(name: str, coro_factory: Any) -> None:
        try:
            counts[name] = await coro_factory()
        except VyOSError as exc:
            errors[name] = str(exc)[:200]

    await info(r)
    if r.sync_rules:
        fw: dict[str, Any] | None = None
        try:
            fw = await config(r, "firewall")
        except VyOSError as exc:
            errors["rules"] = str(exc)[:200]
        if fw is not None:
            await _section("rules", lambda: sync_rules(session, r, fw))
            await _section("groups", lambda: sync_groups(session, r, fw))
            if "rules" not in errors:
                from app.services.fw_review import run_sentinel
                await run_sentinel(session, source_type="vyos", instance=r)
    if r.sync_arp:
        await _section("arp", lambda: sync_arp(session, r))
    if r.sync_dhcp:
        await _section("dhcp", lambda: sync_dhcp(session, r))
    if r.sync_nat:
        await _section("nat", lambda: sync_nat(session, r))
    if r.sync_vpn:
        await _section("vpn", lambda: sync_vpn(session, r))

    r.last_sync_at = datetime.now(UTC)
    r.last_error = ("部分區段失敗：" + "；".join(f"{k}: {v}" for k, v in errors.items())) if errors else None
    if errors:
        counts["errors"] = errors
    return counts
