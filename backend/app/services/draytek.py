"""DrayTek Vigor：SSH 直連的唯讀採集（Beta，**依原廠文件實作、尚未實機驗證**）。

# 只送查詢指令

COMMANDS（與 VPN 設定檔的三種讀法）是**常數清單**：不接受自由輸入，也不拿資料庫裡的字串拼指令（規格第 3 節）。
這不代表 SSH 帳號本身是唯讀 —— 帳號若有管理權限，持有人仍然改得了設定；所以新增、換帳密、啟用排程前都要
管理員確認警語（models/draytek.py SSH_WARNING_VERSION），確認不等於通過唯讀驗證。

# 連線

- 主機金鑰一定要先核對（fetch_host_key → 管理員確認 → host_key）；沒核對不連、金鑰變了停止採集。
- 同一台同時只開一個 SSH session（_LOCKS），每個指令有時限；認證失敗或金鑰改變時，排程不再自動重試，
  等管理員改設定或手動同步（dataset_status["login"]）。
- Vigor 的 CLI 是互動式 shell：送指令、讀到提示符（`DrayTek> `）為止；遇到 `--- MORE ---` 送空白翻頁。
  沒讀到提示符（逾時、斷線）就把讀到的交給解析器，它會判成「不完整」，不會當成零筆。

# 寫入規則（規格第 5 節）

每個資料集只有完整成功（draytek_cli.ParseResult.complete）才更新；失敗的保留上一次成功的資料與時間。
NAT 摘要（`srv nat showall`）手冊沒說會列出全部停用規則：只更新它列出的部分，完整成功時才移除消失的項目。
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

import asyncssh
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_secret, encrypt_secret
from app.core.sqlin import in_values
from app.core.ui_error import UiError
from app.models.draytek import SSH_WARNING_VERSION, DrayTekPort, DrayTekRouter, DrayTekVLAN
from app.services import draytek_cli as cli
from app.services.dhcp_leases import LeaseRun
from app.services.fw_sightings import SightingBatch
from app.services.hostname_reports import HostnameRun, enabled_peers
from app.services.ip_autocreate import match_existing
from app.services.nat_sources import single_address


class DrayTekError(UiError, RuntimeError):
    """與這台 Vigor 溝通時的錯誤（訊息直接顯示給管理員，要講得出下一步）。"""


#: 資料集 → 指令。**只會送這些**（加上 VPN 設定檔的 vpn list <1~32> com|out|net），守門測試看著
COMMANDS: dict[str, str] = {
    "version": "sys version",
    "ports": "port status",
    "vlans": "vlan status",
    "lan": "show lan",
    "arp": "ip arp status",
    "dhcp": "srv dhcp status",
    "nat": "srv nat showall",
    # Port Redirection 的埠號、協定與服務名稱以這張表為準（showall 的 R 列埠號在實機上位元組顛倒，客戶 12-16）
    "nat_portmap": "srv nat portmap table",
    "wan": "wan status",
    # LAN-to-LAN 設定檔總表：用到哪幾個、啟用與否、4.4.x 另有即時連線狀態（客戶 12-17）
    "vpn_list": "vpn list",
}
# 設定檔編號 1～200（客戶實機 12-17：「Max. LAN_to_LAN profiles: 200」）；撥入設定 `in` 也是唯讀
_VPN_CMD = re.compile(r"vpn list ([1-9]|[1-9][0-9]|1[0-9][0-9]|200) (com|out|in|net)")
VPN_PROFILES = range(1, 33)            # 讀不到總表時退回逐一讀 1～32（手冊）

CONNECT_TIMEOUT = 20.0
COMMAND_TIMEOUT = 30.0
_MAX_OUTPUT = 4 * 1024 * 1024
_PROMPT_TAIL = re.compile(r"(?:^|\n)[\w.\-]*> ?$")
_MORE = re.compile(r"-{2,} ?MORE ?-{2,}")
_LOCKS: dict[uuid.UUID, asyncio.Lock] = {}

Runner = Callable[[str], Awaitable[str]]


def is_allowed(cmd: str) -> bool:
    return cmd in COMMANDS.values() or bool(_VPN_CMD.fullmatch(cmd))


def _aad(router_id: uuid.UUID) -> bytes:
    return f"draytek_router:{router_id}:password".encode()


def encrypt_password(router_id: uuid.UUID, password: str) -> tuple[bytes, bytes]:
    return encrypt_secret(password, aad=_aad(router_id))


def _password(r: DrayTekRouter) -> str:
    return decrypt_secret(r.password_enc, r.password_nonce, aad=_aad(r.id)).decode("utf-8")


def ack_current(r: DrayTekRouter) -> bool:
    """管理員確認的是目前這一版警語嗎？"""
    return r.ssh_ack_version == SSH_WARNING_VERSION and r.ssh_ack_at is not None


def blocked_reason(r: DrayTekRouter) -> str | None:
    """排程同步不跑的原因（手動同步不受「上次認證失敗」限制，其他一樣）。"""
    if not r.host_key:
        return "host_key_unverified"
    if not ack_current(r):
        return "warning_not_acknowledged"
    login = (r.dataset_status or {}).get("login") or {}
    if login.get("status") in ("denied", "host_key_changed"):
        return str(login["status"])
    return None


# ─────────────────── SSH session ───────────────────
class CLISession:
    """一個互動式 CLI session。用 `async with CLISession(r) as s: text = await s.run("vlan status")`。"""

    def __init__(self, r: DrayTekRouter) -> None:
        self.r = r
        self._conn: asyncssh.SSHClientConnection | None = None
        self._proc: asyncssh.SSHClientProcess | None = None
        self._lock = _LOCKS.setdefault(r.id, asyncio.Lock())

    async def __aenter__(self) -> CLISession:
        from app.services.ssh_tunnel import (
            KEX_PROFILES,
            SSHHostKeyMismatch,
            SSHTunnelError,
            guard_ssh_target,
            kex_order,
            pinned_connect_options,
        )
        r = self.r
        if not r.host_key:
            raise DrayTekError("主機金鑰還沒核對：先在設定裡取得並確認指紋", code="draytek_host_key_unverified")
        await self._lock.acquire()
        try:
            await guard_ssh_target(r.host, r.port)
            # 精簡清單：DraySSH 收到太長的 KEXINIT 就不回應（客戶 2026-12-15）。有些韌體不是 group1 優先就卡在
            # 金鑰交換（PuTTY 黑畫面）：逾時就換 group1 優先再試一次，成功的那種記在 login 狀態，下次先用
            order = kex_order(((r.dataset_status or {}).get("login") or {}).get("kex"))
            for i, name in enumerate(order):
                try:
                    async with asyncio.timeout(CONNECT_TIMEOUT):
                        self._conn = await asyncssh.connect(
                            r.host, port=r.port, username=r.username, password=_password(r),
                            client_keys=None, agent_path=None, **KEX_PROFILES[name],
                            **pinned_connect_options(r.host_key))
                        self._proc = await self._conn.create_process(term_type="vt100", term_size=(250, 60),
                                                                     encoding="utf-8", errors="replace")
                        await self._read_until_prompt(CONNECT_TIMEOUT)
                except TimeoutError:
                    if self._conn is not None:
                        self._conn.close()
                        self._conn = None
                    if i == len(order) - 1:
                        raise
                    continue
                self._remember_kex(name)
                break
        except SSHHostKeyMismatch as exc:
            await self._abort()
            raise DrayTekError("主機金鑰和核對過的不一樣：已停止採集，請確認設備是否更換", code="draytek_host_key_changed",
                               expected=exc.expected[:60], actual=exc.actual[:60]) from exc
        except asyncssh.PermissionDenied as exc:
            await self._abort()
            raise DrayTekError("帳號或密碼錯誤（排程不再自動重試，改好帳密或手動同步）", code="draytek_auth_failed") from exc
        except SSHTunnelError as exc:
            await self._abort()
            raise DrayTekError(str(exc), code="draytek_target_blocked", reason=str(exc)[:200]) from exc
        except TimeoutError as exc:
            await self._abort()
            raise DrayTekError(f"{CONNECT_TIMEOUT:.0f} 秒內沒有登入完成：{r.host}:{r.port}", code="draytek_timeout",
                               host=r.host, port=r.port) from exc
        except (asyncssh.Error, OSError) as exc:
            await self._abort()
            raise DrayTekError(f"SSH 連線失敗：{exc}", code="draytek_transport", reason=str(exc)[:200]) from exc
        except BaseException:
            await self._abort()
            raise
        return self

    def _remember_kex(self, name: str) -> None:
        st = dict(self.r.dataset_status or {})
        login = dict(st.get("login") or {})
        if login.get("kex") != name:
            login["kex"] = name
            st["login"] = login
            self.r.dataset_status = st

    async def __aexit__(self, *exc: object) -> None:
        await self._abort()

    async def _abort(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None
        if self._lock.locked():
            self._lock.release()

    async def _read_until_prompt(self, timeout: float) -> str:
        assert self._proc is not None
        buf = ""
        paged = 0                                         # 已經處理過的分頁提示位置（同一個提示只翻一次）
        try:
            async with asyncio.timeout(timeout):
                while len(buf) < _MAX_OUTPUT:
                    chunk = await self._proc.stdout.read(65536)
                    if not chunk:
                        break
                    buf += chunk
                    m = _MORE.search(buf, paged)
                    if m:
                        paged = m.end()
                        self._proc.stdin.write(" ")        # 分頁：下一頁
                        continue
                    if _PROMPT_TAIL.search(buf.replace("\r", "")):
                        break
        except TimeoutError:
            pass                                          # 交給解析器判「不完整」
        return buf

    async def run(self, cmd: str) -> str:
        if not is_allowed(cmd):
            raise DrayTekError(f"not an allowed query: {cmd!r}", code="draytek_command_not_allowed")
        assert self._proc is not None
        self._proc.stdin.write(cmd + "\r")
        return cli.strip_echo(await self._read_until_prompt(COMMAND_TIMEOUT), cmd)


# ─────────────────── 小工具 ───────────────────
def _scope(r: DrayTekRouter) -> list[uuid.UUID] | None:
    return list(r.scope_subnet_ids) if r.scope_subnet_ids else None


#: 版型認不出來時留下的原始輸出上限（字）；給管理員複製回報，不是資料
SAMPLE_MAX = 8000


def _mark(status: dict[str, Any], ds: str, res: cli.ParseResult | None, *, count: int | None = None,
          error: str | None = None, state: str | None = None, raw: str | None = None) -> None:
    prev = status.get(ds) or {}
    now = datetime.now(UTC).isoformat()
    st = state or (res.status if res is not None else "error")
    entry = {"status": st, "at": now, "parser": cli.PARSER_VERSION,
             "error": (error or (res.error if res is not None else None) or None)}
    if st == "ok" or (st == "partial" and count is not None):
        entry["count"] = count
        entry["ok_at"] = now
    else:                                                  # 失敗：保留上一次成功的筆數與時間
        entry["count"] = prev.get("count")
        entry["ok_at"] = prev.get("ok_at")
    # 版型認不出來／不完整：留下原始輸出，管理員在畫面上就能複製回報，不必再登入路由器下指令
    # （客戶實機 2026-12-15：連接埠、LAN 網段「格式未知」卻沒有樣本）。成功就不留
    if raw and st in ("format_unknown", "incomplete", "partial"):
        entry["sample"] = raw[:SAMPLE_MAX]
    status[ds] = entry


# ─────────────────── 寫入各資料集 ───────────────────
async def apply_ports(session: AsyncSession, r: DrayTekRouter, rows: list[dict[str, Any]]) -> int:
    now = datetime.now(UTC)
    await session.execute(delete(DrayTekPort).where(DrayTekPort.router_id == r.id))
    for d in rows:
        session.add(DrayTekPort(router_id=r.id, port=str(d["port"])[:32], link=(d.get("link") or d.get("status")),
                                speed=d.get("speed"), duplex=d.get("duplex"), raw=d, last_sync_at=now))
    return len(rows)


async def apply_vlans(session: AsyncSession, r: DrayTekRouter, data: dict[str, Any]) -> int:
    now = datetime.now(UTC)
    await session.execute(delete(DrayTekVLAN).where(DrayTekVLAN.router_id == r.id))
    for v in data["vlans"]:
        session.add(DrayTekVLAN(router_id=r.id, vlan_index=v["index"], vid=v["vid"], enabled=v["enabled"],
                                global_enabled=data.get("enabled"), priority=v["priority"], members=v["members"],
                                subnet=v["subnet"], last_sync_at=now))
    return len(data["vlans"])


async def apply_lan(session: AsyncSession, r: DrayTekRouter, lans: list[dict[str, Any]]) -> int:
    """啟用中的 LAN：DHCP 發放範圍 → 共用 dhcp_pool_ranges；子網路的閘道只在原本空著時補（人工的值優先）。"""
    from app.models.dhcp import DHCPPoolRange
    from app.models.subnet import Subnet

    now = datetime.now(UTC)
    await session.execute(delete(DHCPPoolRange).where(
        DHCPPoolRange.source_type == "draytek", DHCPPoolRange.source_id == r.id))
    n = 0
    for lan in lans:
        if not lan["enabled"] or not lan["cidr"]:
            continue
        if lan["dhcp"] and lan["pool_start"] and lan["pool_end"]:
            session.add(DHCPPoolRange(source_type="draytek", source_id=r.id, source_name=r.name,
                                      subnet_cidr=lan["cidr"], start_ip=lan["pool_start"], end_ip=lan["pool_end"],
                                      family=4, source="draytek", synced_at=now))
            n += 1
        if lan["gateway"]:
            sub = (await session.execute(select(Subnet).where(Subnet.cidr == lan["cidr"]).limit(1))).scalars().first()
            if sub is not None and not sub.gateway:
                sub.gateway = lan["gateway"]
    return n


async def apply_leases(session: AsyncSession, r: DrayTekRouter, leases: list[dict[str, Any]]) -> int:
    hn_run = HostnameRun(session, source="draytek", origin=f"draytek:{r.id}",
                         peers=await enabled_peers(session, DrayTekRouter))
    lease_run = LeaseRun(session, source_type="draytek", source_id=r.id)
    batch = SightingBatch(session, source="draytek", subnet_ids=_scope(r), lease_run=lease_run, hn_run=hn_run)
    for d in leases:
        batch.add(d["ip"], evidence="lease:draytek", mac=d.get("mac"), hostname=d.get("host"))
    seen = sum(1 for found, _e in await batch.flush() if found)
    await hn_run.finish(complete=True)
    await lease_run.finish(complete=True)
    return seen


async def apply_arp(session: AsyncSession, r: DrayTekRouter, rows: list[dict[str, Any]]) -> int:
    """ARP 表沒有狀態欄：DrayTek 會定期重新詢問、過期就移除（`ip arp setCacheLife`），列在表上就當上線證據，
    跟其他會老化的 ARP 來源一樣算（arp:draytek）。"""
    batch = SightingBatch(session, source="draytek", subnet_ids=_scope(r))
    for d in rows:
        if d.get("mac") is None:
            continue
        batch.add(d["ip"], evidence="arp:draytek", mac=d["mac"])
    return sum(1 for found, _e in await batch.flush() if found)


def merge_port_redirection(showall: list[dict[str, Any]], portmap: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Port Redirection（R）的埠號、協定、服務名稱取 `srv nat portmap table`；WAN 位址與啟用旗標取 showall。

    客戶實機（12-16）：showall 的 R 列埠號位元組顛倒（25 → 6400、443 → 47873），協定常印「---」。portmap table
    讀不到時寧可埠號留空，也不拿那組錯的數字（對外開放服務會據此判斷誰開了哪個埠）。Open Ports、DMZ 照 showall。"""
    others = [d for d in showall if d["kind"] != "port_redirection"]
    shown = {d["number"]: d for d in showall if d["kind"] == "port_redirection"}
    if portmap is None:
        rs = [{**d, "wan_port": None, "wan_port_to": None, "private_port": None, "private_port_to": None}
              for d in shown.values()]
        return rs + others
    rs = []
    for e in sorted(portmap, key=lambda x: x["number"]):
        s = shown.get(e["number"])
        proto = e["protocol"] or (s["protocol"] if s and s["protocol"] in ("tcp", "udp", "tcp_udp") else "any")
        rs.append({
            "index": s["index"] if s else f"R{e['number']:02d}", "sub": 1, "kind": "port_redirection",
            "number": e["number"], "protocol": proto, "service": e["service"],
            "wan_ip": s["wan_ip"] if s else None,
            "wan_port": e["public_port"], "wan_port_to": e["public_port_to"],
            "private_ip": e["private_ip"], "private_port": e["private_port"], "private_port_to": e["private_port_to"],
            "active": s["active"] if s else e["enabled"],
        })
    return rs + others


async def apply_nat(session: AsyncSession, r: DrayTekRouter, rows: list[dict[str, Any]]) -> int:
    """Port Redirection／Open Ports／DMZ → 共用 nat_translations（`source_origin = draytek:<id>`，外部 id 用原生索引）。

    WAN 位址是 0.0.0.0 的（＝那個 WAN 自己的位址）不推定成真實公網 IP；DMZ 是整台主機，不展開成每個埠。"""
    from app.models.nat import NATTranslation

    origin = f"draytek:{r.id}"
    scope_ids = _scope(r)
    existing = {n.external_id: n for n in (await session.execute(
        select(NATTranslation).where(NATTranslation.source_origin == origin))).scalars().all()}

    async def _ip_id(ip: str | None, *, external: bool) -> uuid.UUID | None:
        if ip is None:
            return None
        hit, amb = await match_existing(session, ip, scope_ids)
        if external and hit is None and not amb and scope_ids:
            hit, _amb = await match_existing(session, ip, None)
        return hit.id if hit is not None else None

    label = {"port_redirection": "Port Redirection", "open_ports": "Open Ports", "dmz": "DMZ"}
    now = datetime.now(UTC)
    seen: set[str] = set()
    for d in rows:
        # 同一組的第一行沿用原生索引（既有資料不重建），其他行加序號：O01、O01#2、O01#3
        sub = d.get("sub", 1)
        ext_id = (d["index"] if sub == 1 else f"{d['index']}#{sub}")[:64]
        seen.add(ext_id)
        n = existing.get(ext_id) or NATTranslation(source_origin=origin, external_id=ext_id)
        n.name = f"{label[d['kind']]} {d['number']}"[:255]
        n.type = "port_forward"
        n.disabled = not d["active"]
        ref = f"DrayTek {d['index']}" + (f" #{sub}" if sub > 1 else "")
        # 規則的 Service Name 放進說明（客戶 12-16：兩台各有一條 R01，說明都只寫 R01 分不出來）
        n.description = ((f"{d['service']} ({ref})" if d.get("service") else ref)
                         + (" (DMZ host: all ports)" if d["kind"] == "dmz" else ""))[:500]
        n.src_ip_id = await _ip_id(d["wan_ip"], external=True)
        n.ext_address = single_address(d["wan_ip"])
        n.dst_ip_id = await _ip_id(d["private_ip"], external=False)
        n.src_port, n.src_port_to = d["wan_port"], d["wan_port_to"]
        n.dst_port, n.dst_port_to = d["private_port"], d["private_port_to"]
        n.protocol = d["protocol"] if d["protocol"] in ("tcp", "udp", "tcp_udp", "icmp", "any") else "any"
        n.category = d["kind"]
        n.updated_at = now
        if n.id is None:
            session.add(n)
    for ext_id, obj in existing.items():
        if ext_id not in seen:
            await session.delete(obj)
    return len(seen)


# ─────────────────── LAN-to-LAN VPN ───────────────────
_VPN_TYPE = {"ipsec": "ipsec_ikev1", "ikev2": "ipsec_ikev2", "l2tp": "l2tp", "openvpn": "openvpn",
             "wireguard": "wireguard"}


def vpn_type(server_type: str | None) -> str:
    s = (server_type or "").lower()
    if "ikev2" in s:
        return "ipsec_ikev2"
    if "l2tp" in s:
        return "l2tp"
    if "ipsec" in s:
        return "ipsec_ikev1"
    for k, v in _VPN_TYPE.items():
        if k in s:
            return v
    return "other"


def _profile_in_use(com: dict[str, str]) -> bool:
    name = (com.get("Profile Name") or "").strip()
    return (bool(name) and name != "???") or (com.get("Profile Status") or "").lower() == "enable"


def _net(kv: dict[str, str], ip_key: str, mask_key: str) -> str | None:
    ip, mask = cli._ip(kv.get(ip_key)), (kv.get(mask_key) or "").strip()
    if not ip:
        return None
    try:
        return str(ipaddress.ip_interface(f"{ip}/{mask or 32}").network)
    except ValueError:
        return ip


_HOSTNAME = re.compile(r"^(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z][A-Za-z0-9-]{0,62}$")


def _peer(v: str | None) -> str | None:
    """對端位址只收合法的 IP 或主機名稱。客戶 12-18：2962 的 CLI 把 198.51.100.221 印成
    `198.51.100.2200000000000000000`（網頁上是 .221），砍掉後面的 0 會得到錯的 .220，所以認不得就不存、不猜。"""
    s = (v or "").strip()
    if not s:
        return None
    ip = cli._ip(s)
    if ip:
        return ip
    return s if _HOSTNAME.match(s) and not re.fullmatch(r"[\d.]+", s) else None


def _dial_in_type(allowed: str | None) -> str | None:
    """撥入設定的「Allow Dial-in Type」（例如 `ISDN PPTP IPsec`）：去掉 ISDN 後只剩一種才當成類型，多種就不猜。"""
    kinds = [k for k in (allowed or "").split() if k.lower() != "isdn"]
    return kinds[0] if len(kinds) == 1 else None


async def read_vpn_profiles(run: Runner) -> tuple[list[dict[str, Any]], bool]:
    """(使用中的設定檔, 全部讀完整了沒)。

    先讀總表（`vpn list`，上限 200 個）挑出用到的設定檔；總表認不得時退回逐一讀 1～32 的 `com`。每個設定檔再依撥號方向
    讀撥出（`out`）或撥入（`in`）設定與網路設定：撥入設定檔的撥出欄位只是沒用到的預設值，類型與對端要看撥入設定
    （客戶實機 12-17）。帳號、密碼、PSK 在解析時就丟掉。"""
    out: list[dict[str, Any]] = []
    complete = True
    summary = cli.parse_vpn_list(await run(COMMANDS["vpn_list"]))
    if summary.complete:
        candidates = [(p["index"], p) for p in summary.data["profiles"] if p["name"] or p["enabled"]]
    else:
        candidates = [(i, None) for i in VPN_PROFILES]
    for i, row in candidates:
        com = cli.parse_kv(await run(f"vpn list {i} com"))
        if not com.complete:
            complete = False
            continue
        if row is None and not _profile_in_use(com.data):
            continue
        direction = (com.data.get("Call Direction") or "").strip()
        prof: dict[str, Any] = {"index": i, "name": com.data.get("Profile Name") or (row or {}).get("name"),
                                "enabled": (com.data.get("Profile Status") or "").lower() == "enable",
                                "direction": direction, "online": (row or {}).get("online")}
        dial_in = direction.lower() == "dial-in"
        dial_out = direction.lower() != "dial-in"            # Dial-Out、Both、或不知道
        reads = []
        if dial_out:
            reads.append(("out", cli.parse_kv(await run(f"vpn list {i} out"))))
        if dial_in or direction.lower() == "both":
            reads.append(("in", cli.parse_kv(await run(f"vpn list {i} in"))))
        net = cli.parse_kv(await run(f"vpn list {i} net"))
        if not (net.complete and all(r.complete for _k, r in reads)):
            complete = False
        got = {k: ((r.data or {}) if r.complete else {}) for k, r in reads}
        d, di = got.get("out", {}), got.get("in", {})
        n = (net.data or {}) if net.complete else {}
        if dial_in:
            server_type = _dial_in_type(di.get("Allow Dial-in Type"))
            specified = (di.get("Specify CLID/Number/IP") or "").strip().lower() == "on"
            peer = _peer(di.get("Allow Dial-in from")) if specified else None
            prof["allowed_types"] = (di.get("Allow Dial-in Type") or "").strip() or None
        else:
            server_type = d.get("Type of Server")
            peer = _peer(d.get("Server IP/Host Name for VPN") or d.get("Server IP/Host Name"))
        prof.update({"server_type": server_type, "peer": peer or None,
                     "remote_network": _net(n, "Remote Network IP", "Remote Network Mask"),
                     "local_network": _net(n, "Local Network IP", "Local Network Mask")})
        out.append(prof)
    return out, complete


async def apply_vpn(session: AsyncSession, r: DrayTekRouter, profiles: list[dict[str, Any]], *,
                    complete: bool) -> int:
    """使用中的 LAN-to-LAN 設定檔 → 共用 vpn_tunnels（拓樸圖、站對站配對都看這張表）。

    CLI 沒有文件化的「通道連線狀態」查詢：status 只表示設定檔啟用（active）或停用（offline），不是「已連線」；
    說明欄寫明這點，畫面不可以把它當成即時狀態。"""
    from app.models.physical import VPNTunnel
    from app.services.vpn_pairing import link_peers, resolve_device_for

    origin = f"draytek:{r.id}"
    dev = await resolve_device_for(session, api_url=f"ssh://{r.host}:{r.port}", name=r.name)
    wan_ip = next((w["ip"] for w in (r.wan_status or []) if w.get("online") and w.get("ip")), None)
    seen: set[str] = set()
    for p in profiles:
        tname = f"{r.name}/l2l/{p['index']}"[:128]
        seen.add(tname)
        t = (await session.execute(select(VPNTunnel).where(VPNTunnel.name == tname))).scalars().first()
        if t is None:
            t = VPNTunnel(name=tname, type=vpn_type(p.get("server_type")))
            session.add(t)
        t.type = vpn_type(p.get("server_type"))
        t.source_origin = origin
        # 4.4.x 的總表有即時連線狀態：啟用而且連著才算 active；3.9.x 沒有，只能看設定檔是否啟用
        live = p.get("online")
        t.status = "active" if p["enabled"] and (live is None or live) else "offline"
        t.a_endpoint = wan_ip or r.host
        t.b_endpoint = (p.get("peer") or "")[:255] or None
        t.remote_name = (p.get("name") or "").strip()[:255] or None
        t.a_networks = [p["local_network"]] if p.get("local_network") else None
        t.b_networks = [p["remote_network"]] if p.get("remote_network") else None
        t.a_device_id = dev
        nets = " → ".join(x for x in (p.get("local_network"), p.get("remote_network")) if x)
        live_txt = ("；設定檔狀態，非即時連線狀態" if live is None
                    else "；路由器回報的連線狀態：" + ("Online" if live else "未連線"))
        extra = "".join(x for x in (
            f"；{p['direction']}" if p.get("direction") else "",
            f"；允許撥入：{p['allowed_types']}" if p.get("allowed_types") else "") if x)
        t.description = (f"DrayTek LAN-to-LAN {p['index']}「{p.get('name') or ''}」"
                         + (f"：{nets}" if nets else "") + extra + live_txt)[:1000]
    if complete:                                       # 讀不完整時不刪（可能只是那幾個設定檔沒讀到）
        for t in (await session.execute(select(VPNTunnel).where(VPNTunnel.source_origin == origin))).scalars().all():
            if t.name not in seen:
                await session.delete(t)
    await link_peers(session)
    return len(seen)


# ─────────────────── 路由器在 jt-ipam 的裝置 ───────────────────
async def ensure_router_device(session: AsyncSession, r: DrayTekRouter) -> uuid.UUID:
    """這台 Vigor 在 jt-ipam 的裝置：管理位址的 IP 記錄連到的裝置 → 同名（或名稱就是位址）的裝置 → 都沒有就新建。

    客戶 12-21：新加的分店與總部沒有建裝置，VPN 通道沒有本端裝置，一條都配不起來、拓樸也畫不出來。
    新建的是 type router、vendor DrayTek，型號序號取 sys version；既有裝置只補空著的欄位，使用者填的不改。
    管理位址有 IP 記錄、還沒連裝置時順手連上（只在剛好一筆時，重疊網段分不出是誰的就不連）。"""
    from app.models.address import IPAddress
    from app.models.device import Device
    from app.services.vpn_pairing import resolve_device_for

    scope = _scope(r)
    stmt = select(IPAddress).where(func.host(IPAddress.ip) == r.host)
    if scope:
        stmt = stmt.where(in_values(IPAddress.subnet_id, scope))
    cands = (await session.execute(stmt.limit(2))).scalars().all()
    ipa = cands[0] if len(cands) == 1 else None

    dev_id = await resolve_device_for(session, api_url=f"ssh://{r.host}", name=r.name)
    dev = await session.get(Device, dev_id) if dev_id else None
    if dev is None:
        dev = Device(name=r.name, type="router", type_source="draytek", vendor="DrayTek",
                     model=r.model, serial=r.serial)
        session.add(dev)
        await session.flush()
    else:
        if not dev.vendor:
            dev.vendor = "DrayTek"
        if not dev.model and r.model:
            dev.model = r.model
        if not dev.serial and r.serial:
            dev.serial = r.serial
    if ipa is not None and ipa.device_id is None:
        ipa.device_id = dev.id
    return dev.id


# ─────────────────── 主流程 ───────────────────
async def sync_with(session: AsyncSession, r: DrayTekRouter, run: Runner) -> dict[str, Any]:
    """用一個已登入的 runner 跑所有啟用的資料集；每個資料集各自判斷完整性、各自寫入或保留舊資料。"""
    status: dict[str, Any] = dict(r.dataset_status or {})
    counts: dict[str, Any] = {}

    async def _dataset(ds: str, parse: Callable[[str], cli.ParseResult],
                       apply: Callable[[Any], Awaitable[int]] | None) -> cli.ParseResult:
        text = await run(COMMANDS[ds])
        res = parse(text)
        if res.complete and apply is not None:
            counts[ds] = await apply(res.data)
            _mark(status, ds, res, count=counts[ds])
        else:
            _mark(status, ds, res, count=len(res.data) if res.complete and isinstance(res.data, list) else None,
                  raw=text)
        return res

    ver = await _dataset("version", cli.parse_sys_version, None)
    if ver.complete:
        r.model, r.firmware, r.serial = ver.data["model"][:64], (ver.data["firmware"] or "")[:64] or None, \
            (ver.data["serial"] or "")[:128] or None
    wan = await _dataset("wan", cli.parse_wan_status, None)
    if wan.complete:
        r.wan_status = wan.data
    # VPN 配對與拓樸都要這台的裝置（型號序號上面剛讀到）
    await ensure_router_device(session, r)
    if r.sync_ports:
        await _dataset("ports", cli.parse_port_status, lambda rows: apply_ports(session, r, rows))
    if r.sync_vlans:
        await _dataset("vlans", cli.parse_vlan_status, lambda data: apply_vlans(session, r, data))
    if r.sync_dhcp:
        await _dataset("lan", cli.parse_show_lan, lambda lans: apply_lan(session, r, lans))
        await _dataset("dhcp", cli.parse_dhcp_status, lambda data: apply_leases(session, r, data["leases"]))
    if r.sync_arp:
        await _dataset("arp", cli.parse_arp, lambda rows: apply_arp(session, r, rows))
    if r.sync_nat:
        text = await run(COMMANDS["nat"])
        res = cli.parse_nat_showall(text)
        if not res.complete:
            _mark(status, "nat", res, raw=text)
        else:
            pm_text = await run(COMMANDS["nat_portmap"])
            pm = cli.parse_nat_portmap_table(pm_text)
            counts["nat"] = await apply_nat(session, r, merge_port_redirection(res.data, pm.data if pm.complete else None))
            if pm.complete:
                _mark(status, "nat", res, count=counts["nat"])
            else:
                _mark(status, "nat", None, count=counts["nat"], state="partial", raw=pm_text,
                      error=f"srv nat portmap table: {pm.status}" + (f" ({pm.error})" if pm.error else ""))
    if r.sync_vpn:
        profiles, complete = await read_vpn_profiles(run)
        counts["vpn"] = await apply_vpn(session, r, profiles, complete=complete)
        _mark(status, "vpn", None, count=counts["vpn"], state="ok" if complete else "partial",
              error=None if complete else "some LAN-to-LAN profiles could not be read")

    kex = (status.get("login") or {}).get("kex")          # 這台要用哪種金鑰交換順序（CLISession 記的），保留
    status["login"] = {"status": "ok", "at": datetime.now(UTC).isoformat(), **({"kex": kex} if kex else {})}
    r.dataset_status = status
    r.last_sync_at = datetime.now(UTC)
    failed = {k: v for k, v in status.items() if k != "login" and v.get("status") not in ("ok",)}
    r.last_error = ("部分資料集未完成：" + "；".join(f"{k}: {v['status']}" for k, v in failed.items())) if failed else None
    if failed:
        counts["errors"] = {k: v["status"] for k, v in failed.items()}
    return counts


def _login_failed(r: DrayTekRouter, exc: DrayTekError) -> None:
    status = dict(r.dataset_status or {})
    state = {"draytek_auth_failed": "denied", "draytek_host_key_changed": "host_key_changed"}.get(exc.code or "", "error")
    kex = (status.get("login") or {}).get("kex")
    status["login"] = {"status": state, "at": datetime.now(UTC).isoformat(), "error": str(exc)[:200],
                       **({"kex": kex} if kex else {})}
    r.dataset_status = status
    r.last_sync_at = datetime.now(UTC)
    r.last_error = str(exc)[:500]


async def sync_instance(session: AsyncSession, r: DrayTekRouter) -> dict[str, Any]:
    if not ack_current(r):
        raise DrayTekError("管理員還沒確認 SSH 警語", code="draytek_warning_not_acknowledged")
    try:
        async with CLISession(r) as s:
            return await sync_with(session, r, s.run)
    except DrayTekError as exc:
        _login_failed(r, exc)
        raise


async def diagnose_with(r: DrayTekRouter, run: Runner) -> dict[str, Any]:
    """測試連線：逐個資料集回報讀不讀得到、版型認不認得、幾筆（不寫資料庫）。"""
    parsers: dict[str, Callable[[str], cli.ParseResult]] = {
        "version": cli.parse_sys_version, "wan": cli.parse_wan_status, "ports": cli.parse_port_status,
        "vlans": cli.parse_vlan_status, "lan": cli.parse_show_lan, "dhcp": cli.parse_dhcp_status,
        "arp": cli.parse_arp, "nat": cli.parse_nat_showall,
    }
    checks = []
    version: dict[str, Any] = {}
    for ds, parse in parsers.items():
        res = parse(await run(COMMANDS[ds]))
        rows = None
        if res.complete:
            rows = (len(res.data["vlans"]) if ds == "vlans" else len(res.data["leases"]) if ds == "dhcp"
                    else len(res.data) if isinstance(res.data, list) else None)
            if ds == "version":
                version = res.data
        checks.append({"endpoint": ds, "ok": res.complete, "status": res.status, "rows": rows,
                       "error": res.error})
    vpn = cli.parse_kv(await run("vpn list 1 com"))
    checks.append({"endpoint": "vpn", "ok": vpn.complete, "status": vpn.status, "rows": None, "error": vpn.error})
    return {"host": r.host, "model": version.get("model"), "firmware": version.get("firmware"),
            "serial": version.get("serial"), "checks": checks, "ok_count": sum(1 for c in checks if c["ok"])}


async def diagnose(r: DrayTekRouter) -> dict[str, Any]:
    async with CLISession(r) as s:
        return await diagnose_with(r, s.run)
