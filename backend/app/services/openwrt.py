"""OpenWrt 唯讀同步（LuCI 的 ubus JSON-RPC）。**只呼叫讀取類的方法，永遠不寫入路由器。**

# 呼叫方式

    POST https://<router>/ubus
    {"jsonrpc":"2.0","id":1,"method":"call","params":[<session>, <物件>, <方法>, <參數>]}

先用 `session login`（session 傳 32 個 0）拿 `ubus_rpc_session`，之後每次帶它。回應的 `result` 是
`[狀態碼, 資料]`：0＝成功、6＝沒有權限（登入失敗也是 6）；session 沒有那一項的 ACL 時是
JSON-RPC 的 `error: {code: -32002, message: "Access denied"}`。

# 實機驗過的回應（OpenWrt 25.12.6 加 LuCI，開發機上的容器）

- `uci get {config: firewall}` → `values: {<區段>: {".type": "rule"|"redirect"|"ipset"|"zone"…, ".index": n, …}}`
- `luci-rpc getDHCPLeases {family: 4}` → `dhcp_leases: [{expires: 剩餘秒數, hostname, macaddr, ipaddr}]`
- `file exec /sbin/ip -4 neigh show` → `stdout`，每行 `<ip> dev <if> lladdr <mac> … <STATE>`。
  BusyBox 版的 ip 沒有 `-j`（JSON），所以讀文字版
- `network.interface dump` → 每個介面的 `ipv4-address: [{address, mask}]`（算 DHCP 範圍用）
- `system board` → `release.description`（版本）

# 唯讀帳號

可以用 root，但建議在 rpcd 開一個專用登入，ACL 只給這幾項讀取（文件附範例）。
"""

from __future__ import annotations

import ipaddress
import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.safe_http import UnsafeOutboundURL, safe_request, transport_detail
from app.core.security import decrypt_secret, encrypt_secret
from app.core.ui_error import UiError
from app.models.openwrt import OpenWrtIPSet, OpenWrtRouter, OpenWrtRule
from app.services.dhcp_leases import LeaseRun
from app.services.fw_sightings import SightingBatch
from app.services.hostname_reports import HostnameRun, enabled_peers
from app.services.ip_autocreate import match_existing
from app.services.nat_sources import single_address


class OpenWrtError(UiError, RuntimeError):
    """與這台 OpenWrt 溝通時的錯誤（訊息直接顯示給管理員，要講得出下一步）。"""


#: 只准呼叫這些（物件, 方法）—— 都是讀取。守門測試確認沒有 set／delete／exec 別的指令
READ_CALLS = frozenset({
    ("session", "login"), ("uci", "get"), ("luci-rpc", "getDHCPLeases"), ("network.interface", "dump"),
    ("system", "board"), ("file", "exec"),
})
#: file exec 只准跑這一條（LuCI 狀態頁的 ACL 就是允許這條）
NEIGH_CMD = ("/sbin/ip", ["-4", "neigh", "show"])
_ZERO_SID = "0" * 32
_DIAG_TIMEOUT = 8.0


def _aad(router_id: uuid.UUID) -> bytes:
    return f"openwrt_router:{router_id}:password".encode()


def encrypt_password(router_id: uuid.UUID, password: str) -> tuple[bytes, bytes]:
    return encrypt_secret(password, aad=_aad(router_id))


def _decrypt_password(r: OpenWrtRouter) -> str:
    return decrypt_secret(r.password_enc, r.password_nonce, aad=_aad(r.id)).decode("utf-8")


class Session:
    """一次同步一個 ubus session（登入一次，之後的呼叫都帶它）。"""

    def __init__(self, r: OpenWrtRouter, *, timeout: float = 20.0) -> None:
        self.r = r
        self.timeout = timeout
        self.sid: str | None = None
        self._id = 0

    async def _rpc(self, sid: str, obj: str, method: str, args: dict[str, Any]) -> Any:
        assert (obj, method) in READ_CALLS, (obj, method)            # 唯讀：只准這幾支
        if (obj, method) == ("file", "exec"):
            assert (args.get("command"), args.get("params")) == NEIGH_CMD, args
        self._id += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self._id, "method": "call",
                           "params": [sid, obj, method, args]}).encode()
        url = f"{self.r.api_url.rstrip('/')}/ubus"
        try:
            resp = await safe_request("POST", url, content=body, timeout=self.timeout, verify=self.r.verify_tls,
                                      headers={"Content-Type": "application/json"}, follow_redirects=False)
        except UnsafeOutboundURL as exc:
            raise OpenWrtError(f"SSRF guard rejected URL: {exc}", code="openwrt_ssrf", reason=str(exc)[:200]) from exc
        except httpx.HTTPError as exc:
            raise OpenWrtError(f"transport: {transport_detail(exc)}", code="openwrt_transport",
                               reason=transport_detail(exc)) from exc
        if resp.status_code == 404:
            raise OpenWrtError("404：這台沒有 /ubus（要裝 LuCI 或 uhttpd-mod-ubus）", code="openwrt_no_ubus")
        try:
            out = json.loads(resp.text)
        except ValueError as exc:
            snippet = " ".join(resp.text[:120].split())
            raise OpenWrtError(f"HTTP {resp.status_code} 回應不是 JSON：{snippet!r}", code="openwrt_not_json",
                               status=resp.status_code, snippet=snippet) from exc
        err = out.get("error") if isinstance(out, dict) else None
        if err:
            code = err.get("code") if isinstance(err, dict) else None
            if code == -32002:
                raise OpenWrtError(f"{obj}.{method}: Access denied", code="openwrt_access_denied",
                                   call=f"{obj} {method}")
            raise OpenWrtError(f"{obj}.{method}: {err}", code="openwrt_rpc_failed", call=f"{obj} {method}",
                               reason=str(err)[:200])
        res = out.get("result") if isinstance(out, dict) else None
        if not isinstance(res, list) or not res:
            raise OpenWrtError(f"{obj}.{method}: {out}", code="openwrt_rpc_failed", call=f"{obj} {method}",
                               reason=str(out)[:200])
        if res[0] != 0:
            if (obj, method) == ("session", "login"):
                raise OpenWrtError(f"login status {res[0]}", code="openwrt_login_failed")
            if res[0] == 6:
                raise OpenWrtError(f"{obj}.{method}: permission denied", code="openwrt_access_denied",
                                   call=f"{obj} {method}")
            raise OpenWrtError(f"{obj}.{method}: status {res[0]}", code="openwrt_rpc_failed",
                               call=f"{obj} {method}", reason=f"status {res[0]}")
        return res[1] if len(res) > 1 else {}

    async def login(self) -> None:
        data = await self._rpc(_ZERO_SID, "session", "login",
                               {"username": self.r.username, "password": _decrypt_password(self.r)})
        self.sid = str(data.get("ubus_rpc_session") or "")
        if not self.sid:
            raise OpenWrtError("login returned no session", code="openwrt_login_failed")

    async def call(self, obj: str, method: str, args: dict[str, Any] | None = None) -> Any:
        if self.sid is None:
            await self.login()
        return await self._rpc(self.sid or _ZERO_SID, obj, method, args or {})

    async def uci(self, config: str) -> dict[str, dict[str, Any]]:
        data = await self.call("uci", "get", {"config": config})
        vals = data.get("values") if isinstance(data, dict) else None
        return vals if isinstance(vals, dict) else {}


# ─────────────────── 小工具 ───────────────────
def _list(v: Any) -> list[str]:
    """uci 的值：單一值是字串、list 型是陣列；有些欄位（mac、entry）也會用空白分隔多個值。"""
    if v is None:
        return []
    if isinstance(v, list):
        return [str(x) for x in v if str(x).strip()]
    return [x for x in str(v).split() if x]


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


def _on(v: Any, default: bool = True) -> bool:
    if v is None:
        return default
    return str(v).strip().lower() not in ("0", "false", "no", "off", "disabled")


def _scope(r: OpenWrtRouter) -> list[uuid.UUID] | None:
    return list(r.scope_subnet_ids) if r.scope_subnet_ids else None


def _sections(vals: dict[str, dict[str, Any]], typ: str) -> list[tuple[str, dict[str, Any]]]:
    rows = [(k, v) for k, v in vals.items() if isinstance(v, dict) and v.get(".type") == typ]
    return sorted(rows, key=lambda kv: int(kv[1].get(".index") or 0))


def _side(d: dict[str, Any], ip_key: str, set_key: str = "ipset") -> str | None:
    parts = _list(d.get(ip_key))
    for s in _list(d.get(set_key)):
        parts.append(f"ipset:{s.lstrip('!')}")
    return ", ".join(parts) or None


# ─────────────────── 防火牆規則與 ipset ───────────────────
async def sync_rules(session: AsyncSession, r: OpenWrtRouter, fw: dict[str, dict[str, Any]]) -> int:
    now = datetime.now(UTC)
    existing = {x.section: x for x in (await session.execute(
        select(OpenWrtRule).where(OpenWrtRule.router_id == r.id))).scalars().all()}
    seen: set[str] = set()
    for pos, (sec, d) in enumerate(_sections(fw, "rule"), start=1):
        sec = sec[:64]
        seen.add(sec)
        row = existing.get(sec) or OpenWrtRule(router_id=r.id, section=sec)
        row.position = pos
        row.name = str(d.get("name") or "")[:255] or None
        row.target = str(d.get("target") or "")[:16] or None
        row.disabled = not _on(d.get("enabled"))
        row.src_zone = str(d.get("src") or "")[:64] or None
        row.dest_zone = str(d.get("dest") or "")[:64] or None
        row.source = _side(d, "src_ip")
        row.destination = _side(d, "dest_ip")
        row.proto = " ".join(_list(d.get("proto")))[:64] or None
        row.dest_port = " ".join(_list(d.get("dest_port")))[:128] or None
        row.raw = {k: v for k, v in d.items() if not k.startswith(".")}
        row.last_sync_at = now
        if row.id is None:
            session.add(row)
    for sec, obj in existing.items():
        if sec not in seen:
            await session.delete(obj)
    return len(seen)


async def sync_ipsets(session: AsyncSession, r: OpenWrtRouter, fw: dict[str, dict[str, Any]]) -> int:
    now = datetime.now(UTC)
    existing = {x.name: x for x in (await session.execute(
        select(OpenWrtIPSet).where(OpenWrtIPSet.router_id == r.id))).scalars().all()}
    seen: set[str] = set()
    for _sec, d in _sections(fw, "ipset"):
        name = str(d.get("name") or "")[:255]
        if not name or name in seen:
            continue
        seen.add(name)
        row = existing.get(name) or OpenWrtIPSet(router_id=r.id, name=name)
        row.match = " ".join(_list(d.get("match")))[:64] or None
        row.members = _list(d.get("entry"))
        row.last_sync_at = now
        if row.id is None:
            session.add(row)
    for name, obj in existing.items():
        if name not in seen:
            await session.delete(obj)
    return len(seen)


# ─────────────────── NAT（埠轉發）───────────────────
def _port(v: Any) -> tuple[int | None, int | None]:
    s = str(v or "").strip()
    m = re.fullmatch(r"(\d+)(?:[-:](\d+))?", s)
    if not m:
        return None, None
    a = int(m.group(1))
    b = int(m.group(2)) if m.group(2) else None
    return a, (b if b and b != a else None)


async def sync_nat(session: AsyncSession, r: OpenWrtRouter, fw: dict[str, dict[str, Any]]) -> int:
    """`redirect`（target 預設 DNAT）→ 共用 nat_translations（`source_origin = openwrt:<id>`）。
    SNAT 型的 redirect 是出向流量，不算對外開放。"""
    from app.models.nat import NATTranslation

    origin = f"openwrt:{r.id}"
    scope_ids = _scope(r)
    existing = {n.external_id: n for n in (await session.execute(
        select(NATTranslation).where(NATTranslation.source_origin == origin))).scalars().all()}

    async def _ip_id(v: Any, *, external: bool) -> uuid.UUID | None:
        ip = _valid_ip(v)
        if ip is None or ipaddress.ip_address(ip).is_unspecified:
            return None
        hit, amb = await match_existing(session, ip, scope_ids)
        if external and hit is None and not amb and scope_ids:
            hit, _amb = await match_existing(session, ip, None)
        return hit.id if hit is not None else None

    now = datetime.now(UTC)
    seen: set[str] = set()
    for sec, d in _sections(fw, "redirect"):
        if str(d.get("target") or "DNAT").upper() != "DNAT":
            continue
        ext_id = sec[:64]
        seen.add(ext_id)
        n = existing.get(ext_id) or NATTranslation(source_origin=origin, external_id=ext_id)
        n.name = (str(d.get("name") or "") or f"redirect {sec}")[:255]
        n.type = "port_forward"
        n.disabled = not _on(d.get("enabled"))
        n.description = str(d.get("name") or "") or None
        n.src_ip_id = await _ip_id(d.get("src_dip"), external=True)
        n.ext_address = single_address(d.get("src_dip"))
        n.dst_ip_id = await _ip_id(d.get("dest_ip"), external=False)
        n.src_port, n.src_port_to = _port(d.get("src_dport"))
        n.dst_port, n.dst_port_to = _port(d.get("dest_port") or d.get("src_dport"))
        n.src_interface = str(d.get("src") or "")[:64] or None
        protos = _list(d.get("proto"))
        n.protocol = ("tcp_udp" if set(protos) == {"tcp", "udp"} else protos[0] if len(protos) == 1 and
                      protos[0] in ("tcp", "udp", "icmp") else "any")
        n.updated_at = now
        if n.id is None:
            session.add(n)
    for ext_id, obj in existing.items():
        if ext_id not in seen:
            await session.delete(obj)
    return len(seen)


# ─────────────────── ARP ───────────────────
_NEIGH = re.compile(r"^(\S+)\s+dev\s+(\S+)(?:\s+lladdr\s+([0-9a-fA-F:]{17}))?.*?\b([A-Z]+)\s*$")


def parse_neigh(text: str) -> list[tuple[str, str | None, str]]:
    """`ip -4 neigh show` 的文字 → (位址, MAC, 狀態)。BusyBox 與 ip-full 的格式相同（狀態在最後）。"""
    out = []
    for ln in text.splitlines():
        m = _NEIGH.match(ln.strip())
        if m and _valid_ip(m.group(1)):
            out.append((m.group(1), _norm_mac(m.group(3)), m.group(4)))
    return out


async def sync_arp(session: AsyncSession, r: OpenWrtRouter, s: Session) -> int:
    """鄰居表：**只有 REACHABLE 算上線證據**（`arp:openwrt`）；STALE／DELAY 等只補 MAC，靜態與失敗的不採用。"""
    data = await s.call("file", "exec", {"command": NEIGH_CMD[0], "params": NEIGH_CMD[1]})
    if int(data.get("code") or 0) != 0:
        raise OpenWrtError(f"ip neigh: {str(data.get('stderr') or '')[:160]}", code="openwrt_rpc_failed",
                           call="file exec", reason=str(data.get("stderr") or "")[:160])
    batch = SightingBatch(session, source="openwrt", subnet_ids=_scope(r))
    for ip, mac, state in parse_neigh(str(data.get("stdout") or "")):
        if mac is None or state in ("PERMANENT", "NOARP", "FAILED", "INCOMPLETE"):
            continue
        batch.add(ip, evidence="arp:openwrt" if state == "REACHABLE" else None, mac=mac)
    return sum(1 for found, _e in await batch.flush() if found)


# ─────────────────── DHCP ───────────────────
def dhcp_layout(dhcp: dict[str, dict[str, Any]], ifaces: dict[str, str]) -> tuple[list[dict[str, Any]], list[Any]]:
    """dhcp 設定＋介面網段 → (發放範圍, 固定配置)。純函式。

    OpenWrt 的範圍是**相對於介面網段**寫的：`start 100`、`limit 150` 在 192.0.2.0/24 上是 .100～.249
    （超過網段的部分截掉）；`ignore 1` 的介面不發放。`ifaces` 是 {介面名稱: CIDR}。
    """
    from app.services.dhcp_reservations import Reservation
    pools: list[dict[str, Any]] = []
    for _sec, d in _sections(dhcp, "dhcp"):
        iface = str(d.get("interface") or "")
        if _on(d.get("ignore"), default=False) or iface not in ifaces:
            continue
        if str(d.get("dhcpv4") or "server") == "disabled":
            continue
        net = ipaddress.ip_network(ifaces[iface], strict=False)
        if net.version != 4 or net.num_addresses < 4:
            continue
        try:
            start, limit = int(d.get("start") or 100), int(d.get("limit") or 150)
        except ValueError:
            continue
        first = int(net.network_address) + start
        last = min(first + limit - 1, int(net.broadcast_address) - 1)
        if first > last:
            continue
        pools.append({"subnet_cidr": str(net), "start_ip": str(ipaddress.ip_address(first)),
                      "end_ip": str(ipaddress.ip_address(last)), "family": 4, "interface": iface})
    res: list[Any] = []
    for _sec, d in _sections(dhcp, "host"):
        ip = _valid_ip(d.get("ip"))
        if not ip or not _on(d.get("enabled")):
            continue
        macs = _list(d.get("mac"))
        res.append(Reservation(ip=ip, mac=_norm_mac(macs[0]) if macs else None,
                               hostname=str(d.get("name") or "")[:255] or None, description=None))
    return pools, res


async def _interface_cidrs(s: Session) -> dict[str, str]:
    data = await s.call("network.interface", "dump")
    out: dict[str, str] = {}
    for itf in data.get("interface") or []:
        addrs = itf.get("ipv4-address") or []
        if itf.get("interface") and addrs:
            a = addrs[0]
            out[str(itf["interface"])] = f"{a.get('address')}/{a.get('mask')}"
    return out


async def sync_dhcp(session: AsyncSession, r: OpenWrtRouter, s: Session) -> dict[str, Any]:
    from app.models.dhcp import DHCPPoolRange
    from app.services.dhcp_reservations import replace_reservations

    pools, res = dhcp_layout(await s.uci("dhcp"), await _interface_cidrs(s))
    leases = (await s.call("luci-rpc", "getDHCPLeases", {"family": 4})).get("dhcp_leases") or []
    now = datetime.now(UTC)
    n_res = await replace_reservations(session, source_type="openwrt", source_id=r.id, source_name=r.name,
                                       engine="openwrt", rows=res)
    await session.execute(delete(DHCPPoolRange).where(
        DHCPPoolRange.source_type == "openwrt", DHCPPoolRange.source_id == r.id))
    for p in pools:
        session.add(DHCPPoolRange(source_type="openwrt", source_id=r.id, source_name=r.name,
                                  subnet_cidr=p["subnet_cidr"], start_ip=p["start_ip"], end_ip=p["end_ip"],
                                  family=p["family"], source="openwrt", synced_at=now))
    hn_run = HostnameRun(session, source="openwrt", origin=f"openwrt:{r.id}",
                         peers=await enabled_peers(session, OpenWrtRouter))
    lease_run = LeaseRun(session, source_type="openwrt", source_id=r.id)
    batch = SightingBatch(session, source="openwrt", subnet_ids=_scope(r), lease_run=lease_run, hn_run=hn_run)
    for d in leases:
        if not isinstance(d, dict):
            continue
        exp = d.get("expires")
        if isinstance(exp, (int, float)) and exp < 0:
            continue                       # 已過期
        host = str(d.get("hostname") or "").strip()
        batch.add(d.get("ipaddr"), evidence="lease:openwrt", mac=_norm_mac(d.get("macaddr")),
                  hostname=host if host and host != "*" else None)
    seen = sum(1 for found, _e in await batch.flush() if found)
    await hn_run.finish(complete=True)
    await lease_run.finish(complete=True)
    return {"dhcp_ranges": len(pools), "dhcp_reservations": n_res, "dhcp": seen}


# ─────────────────── 診斷與主流程 ───────────────────
async def version(r: OpenWrtRouter, s: Session) -> str | None:
    try:
        board = await s.call("system", "board")
    except OpenWrtError:
        return None
    rel = board.get("release") if isinstance(board, dict) else None
    desc = (rel or {}).get("description") or " ".join(x for x in ((rel or {}).get("distribution"),
                                                                    (rel or {}).get("version")) if x)
    if desc:
        r.version = str(desc)[:64]
    return r.version


async def diagnose(r: OpenWrtRouter) -> dict[str, Any]:
    """測試連線：登入（帳密錯在這裡就講清楚），再逐項回報讀不讀得到與筆數。"""
    import asyncio

    s = Session(r, timeout=_DIAG_TIMEOUT)
    await s.login()
    await version(r, s)

    async def _probe(label: str, coro: Any, count: Any) -> dict[str, Any]:
        try:
            return {"endpoint": label, "ok": True, "rows": count(await coro)}
        except OpenWrtError as exc:
            return {"endpoint": label, "ok": False, "error": str(exc)[:200]}

    checks = list(await asyncio.gather(
        _probe("firewall", s.uci("firewall"), lambda v: len(_sections(v, "rule"))),
        _probe("nat", s.uci("firewall"), lambda v: len(_sections(v, "redirect"))),
        _probe("dhcp_config", s.uci("dhcp"), lambda v: len(_sections(v, "dhcp")) + len(_sections(v, "host"))),
        _probe("dhcp_leases", s.call("luci-rpc", "getDHCPLeases", {"family": 4}),
               lambda d: len(d.get("dhcp_leases") or [])),
        _probe("interfaces", s.call("network.interface", "dump"), lambda d: len(d.get("interface") or [])),
        _probe("arp", s.call("file", "exec", {"command": NEIGH_CMD[0], "params": NEIGH_CMD[1]}),
               lambda d: len(parse_neigh(str(d.get("stdout") or "")))),
    ))
    return {"api_url": r.api_url, "version": r.version, "checks": checks,
            "ok_count": sum(1 for c in checks if c["ok"])}


async def sync_instance(session: AsyncSession, r: OpenWrtRouter) -> dict[str, Any]:
    """跑所有啟用的同步；每個區段各自隔離。登入失敗直接往外拋（每一段都會是同一個錯）。"""
    s = Session(r)
    await s.login()
    await version(r, s)
    counts: dict[str, Any] = {}
    errors: dict[str, str] = {}

    async def _section(name: str, coro_factory: Any) -> None:
        try:
            counts[name] = await coro_factory()
        except OpenWrtError as exc:
            errors[name] = str(exc)[:200]

    fw: dict[str, dict[str, Any]] | None = None
    if r.sync_rules or r.sync_nat:
        try:
            fw = await s.uci("firewall")
        except OpenWrtError as exc:
            errors["firewall"] = str(exc)[:200]
    if r.sync_rules and fw is not None:
        await _section("rules", lambda: sync_rules(session, r, fw))
        await _section("ipsets", lambda: sync_ipsets(session, r, fw))
        if "rules" not in errors:
            from app.services.fw_review import run_sentinel
            await run_sentinel(session, source_type="openwrt", instance=r)
    if r.sync_nat and fw is not None:
        await _section("nat", lambda: sync_nat(session, r, fw))
    if r.sync_arp:
        await _section("arp", lambda: sync_arp(session, r, s))
    if r.sync_dhcp:
        await _section("dhcp", lambda: sync_dhcp(session, r, s))

    r.last_sync_at = datetime.now(UTC)
    r.last_error = ("部分區段失敗：" + "；".join(f"{k}: {v}" for k, v in errors.items())) if errors else None
    if errors:
        counts["errors"] = errors
    return counts
