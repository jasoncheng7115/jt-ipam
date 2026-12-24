"""pfSense 同步服務（Phase 1：DHCP / ARP / 別名）。

走第三方 pfSense-pkg-RESTAPI（pfrest.org）：base path /api/v2、X-API-Key 標頭認證、
回應外層為 {code,status,data,...}（結果在 data）。

重疊網段安全：所有 IP 比對都 scope 到 fw.scope_subnet_ids（留空＝全域）+ .limit(1).first()，
不用 .scalar_one_or_none()（多客戶共用 RFC1918 同 IP 會 MultipleResultsFound 炸整批 sync）。
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.safe_http import UnsafeOutboundURL, safe_request, transport_detail
from app.core.security import decrypt_secret, encrypt_secret
from app.models.pfsense import PfSenseFirewall, PfSenseSyncedAlias
from app.services import arp_seen as arp_seen_svc
from app.services.dhcp_leases import LeaseRun
from app.services.fw_sightings import SightingBatch, lease_inactive
from app.services.hostname_reports import HostnameRun, enabled_peers
from app.services.ip_autocreate import (
    addable_subnets,
    match_existing,
)
from app.services.nat_sources import single_address

# pfSense-pkg-RESTAPI v2 端點（如不同版本路徑有異，於此集中調整）
EP_VERSION = "/api/v2/system/version"
EP_DHCP_LEASES = "/api/v2/status/dhcp_server/leases"
# 發放範圍：每個介面一筆 DHCP server 設定（含主範圍 range_from/range_to 與巢狀額外集區）
# 複數形才是列表端點（單數需要 id，會回 MODEL_REQUIRES_ID）——已對實機確認。
EP_DHCP_SERVERS = "/api/v2/services/dhcp_servers"
EP_DHCP_ADDRESS_POOLS = "/api/v2/services/dhcp_server/address_pools"
EP_DHCP_STATIC_MAPPINGS = "/api/v2/services/dhcp_server/static_mappings"
EP_ARP_TABLE = "/api/v2/diagnostics/arp_table"
EP_STATUS_INTERFACES = "/api/v2/status/interfaces"
EP_ALIASES = "/api/v2/firewall/aliases"
EP_RULES = "/api/v2/firewall/rules"
EP_NAT_PF = "/api/v2/firewall/nat/port_forwards"
EP_NAT_OUT = "/api/v2/firewall/nat/outbound/mappings"


class PfSenseError(Exception):
    pass


# ─────────────────── 認證 / 請求 ───────────────────
def _aad(fw_id: uuid.UUID) -> bytes:
    return f"pfsense_firewall:{fw_id}:api_key".encode()


def encrypt_api_key(fw_id: uuid.UUID, api_key: str) -> tuple[bytes, bytes]:
    return encrypt_secret(api_key, aad=_aad(fw_id))


def _decrypt_key(fw: PfSenseFirewall) -> str:
    return decrypt_secret(fw.api_key_enc, fw.api_key_nonce, aad=_aad(fw.id)).decode("utf-8")


def _headers(key: str) -> dict[str, str]:
    return {"X-API-Key": key, "Accept": "application/json"}


def _status_error(path: str, status: int, content_type: str, text: str) -> str:
    """非 200 的錯誤訊息。404 而且回的是 HTML：REST API（pfrest）套件不在，webConfigurator 自己回了 404 頁
    （pfSense 升級會移除非官方套件，要針對新版本重新安裝；10-23 正式站台的一台 pfSense）。"""
    if status == 404 and ("html" in content_type.lower() or text.lstrip().lower().startswith("<!doctype html")):
        return (f"pfSense GET {path}: 404，REST API 套件（pfrest）沒有回應，可能尚未安裝或在 pfSense 升級後被移除，"
                "請針對目前的 pfSense 版本重新安裝")
    return f"pfSense GET {path}: {status} {text[:200]}"


async def _api_get(fw: PfSenseFirewall, path: str, *, timeout: float = 15.0) -> Any:
    url = f"{fw.api_url.rstrip('/')}{path}"
    key = _decrypt_key(fw)
    try:
        resp = await safe_request(
            "GET", url, headers=_headers(key), timeout=timeout, verify=fw.verify_tls,
        )
    except UnsafeOutboundURL as exc:
        raise PfSenseError(f"SSRF guard rejected URL: {exc}") from exc
    except httpx.HTTPError as exc:
        raise PfSenseError(f"transport: {transport_detail(exc)}") from exc
    if resp.status_code != 200:
        raise PfSenseError(_status_error(path, resp.status_code, resp.headers.get("content-type", ""), resp.text))
    body = resp.json()
    if isinstance(body, dict) and "data" in body:  # pfrest 外層 envelope
        return body["data"]
    return body


async def test_connection(fw: PfSenseFirewall) -> dict[str, Any]:
    """驗證 API key + 連線；回傳 pfSense 版本資訊（若有）。"""
    data = await _api_get(fw, EP_VERSION, timeout=10.0)
    return data if isinstance(data, dict) else {"raw": data}


# ─────────────────── IP stamp（重疊網段安全）───────────────────
#: pfSense 也是 FreeBSD → ARP 的 max_age 預設同樣是 1200 秒
_PF_ARP_MAX_AGE = 1200.0




def _first(d: dict[str, Any], *keys: str) -> Any:
    for k in keys:
        v = d.get(k)
        if v not in (None, ""):
            return v
    return None


def _ip_of(d: dict[str, Any]) -> Any:
    return _first(d, "ip_address", "ip", "address")


def _as_text(v: object) -> str | None:
    """pfSense 某些欄位（如別名的 detail）會回 list；存進 Text 欄位前先攤平成字串。"""
    if v is None:
        return None
    if isinstance(v, list):
        return "; ".join(str(x) for x in v if x not in (None, "")) or None
    return str(v)


def _valid_ip(v: object) -> str | None:
    """回傳去掉首碼後的合法 IP 字串；不是 IP（例如別名名稱 Web_Test）就回 None。"""
    import ipaddress
    if not v:
        return None
    s = str(v).split("/")[0].strip()
    try:
        ipaddress.ip_address(s)
    except ValueError:
        return None
    return s


def _mac_of(d: dict[str, Any]) -> Any:
    return _first(d, "mac_address", "mac", "mac_addr")


def _host_of(d: dict[str, Any]) -> str | None:
    h = _first(d, "hostname", "host", "client-hostname")
    h = str(h).strip() if h else ""
    return h or None if h not in ("?", "-") else None


# ─────────────────── 同步：DHCP / ARP / 別名 ───────────────────
async def sync_dhcp_leases(session: AsyncSession, fw: PfSenseFirewall) -> int:
    rows = await _api_get(fw, EP_DHCP_LEASES)
    if not isinstance(rows, list):
        return 0
    scope_ids = list(fw.scope_subnet_ids) if fw.scope_subnet_ids else None
    create_in = await addable_subnets(session, scope_ids) if fw.auto_create_ips else None
    seen = 0
    hn_run = HostnameRun(session, source="pfsense", origin=f"pfsense:{fw.id}:lease",
                         peers=await enabled_peers(session, PfSenseFirewall))
    lease_run = LeaseRun(session, source_type="pfsense", source_id=fw.id)
    batch = SightingBatch(session, source="pfsense", subnet_ids=scope_ids, lease_run=lease_run,
                          create_in=create_in, hn_run=hn_run)
    for d in rows:
        if not isinstance(d, dict):
            continue
        ip = _ip_of(d)
        if not ip or lease_inactive(d):    # 明確過期的租約（active_status: expired）不算
            continue
        batch.add(str(ip).split("/")[0], evidence="lease:pfsense", mac=_mac_of(d), hostname=_host_of(d))
    seen = sum(1 for found, _e in await batch.flush() if found)
    # _api_get 失敗會往外拋、整輪還原 → 走到這裡就是完整的租約清單
    await hn_run.finish(complete=True)
    await lease_run.finish(complete=True)
    return seen


def _range_pairs(d: dict) -> list[tuple[str, str]]:
    """從一筆 pfSense DHCP 設定取出所有 (起, 迄)。

    主範圍是 range_from / range_to；額外集區放在巢狀 `pool`（同樣的欄位名）。
    不同版本欄位名可能微調，故多給幾個別名；抓不到就回空（不猜、不硬湊）。
    """
    out: list[tuple[str, str]] = []

    def _pick(src: dict) -> tuple[str, str] | None:
        for a_key, b_key in (("range_from", "range_to"), ("from", "to"), ("start", "end")):
            a, b = src.get(a_key), src.get(b_key)
            if isinstance(a, str) and isinstance(b, str) and a.strip() and b.strip():
                return a.strip(), b.strip()
        return None

    main = _pick(d)
    if main:
        out.append(main)
    for extra in (d.get("pool") or []):
        if isinstance(extra, dict):
            got = _pick(extra)
            if got:
                out.append(got)
    return out


async def sync_dhcp_ranges(session: AsyncSession, fw: PfSenseFirewall) -> int:
    """把 pfSense 的 DHCP 發放範圍鏡像進 dhcp_pool_ranges（pfSense 自己的同步，與其他來源互不干涉）。

    來源：每個介面一筆的 dhcp_servers（含巢狀額外集區），再補獨立的 address_pools 端點。
    只有啟用中的介面才算（enable=false 的範圍不會被發放）。
    """
    from app.models.dhcp import DHCPPoolRange

    now = datetime.now(UTC)
    parsed: list[tuple[str | None, str, str]] = []   # (介面/來源標示, 起, 迄)

    rows = await _api_get(fw, EP_DHCP_SERVERS, timeout=10.0)
    for d in rows if isinstance(rows, list) else []:
        if not isinstance(d, dict):
            continue
        if d.get("enable") is False:      # 明確關閉才跳過；欄位不存在視為啟用
            continue
        iface = d.get("interface") or d.get("id")
        for a, b in _range_pairs(d):
            parsed.append((str(iface) if iface else None, a, b))

    # 額外位址集區（獨立端點；舊版套件沒有 → 404 算「沒有」）。其他讀取錯誤要往外拋、
    # 保留既有範圍：以前吞掉之後照樣整批取代，集區的範圍就被刪掉（2026-09-26 稽核）
    try:
        pools = await _api_get(fw, EP_DHCP_ADDRESS_POOLS, timeout=10.0)
    except PfSenseError as exc:
        if "404" not in str(exc):
            raise
        pools = []
    for d in pools if isinstance(pools, list) else []:
        if not isinstance(d, dict):
            continue
        iface = d.get("parent_id") or d.get("interface")
        for a, b in _range_pairs(d):
            pair = (str(iface) if iface else None, a, b)
            if pair not in parsed:
                parsed.append(pair)

    # 鏡像同步：只清掉「這台 pfSense 自己」的列
    await session.execute(delete(DHCPPoolRange).where(
        DHCPPoolRange.source_type == "pfsense", DHCPPoolRange.source_id == fw.id,
    ))
    for iface, a, b in parsed:
        session.add(DHCPPoolRange(
            source_type="pfsense", source_id=fw.id, source_name=fw.name,
            subnet_cidr=iface,          # pfSense 以介面為單位，沒有 CIDR → 存介面名
            start_ip=a, end_ip=b,
            family=6 if ":" in a else 4, source="pfsense", synced_at=now,
        ))
    return len(parsed)


async def sync_dhcp_reservations(session: AsyncSession, fw: PfSenseFirewall) -> int:
    """pfSense 的 DHCP 固定分配（static mappings）。

    欄名以 pfSense-pkg-RESTAPI 為準：`mac` / `ipaddr` / `hostname` / `descr`。
    沒有 `ipaddr` 的項目略過 —— 那只是「認得這張網卡」，沒有保留位址。
    """
    from app.services.dhcp_reservations import Reservation, replace_reservations

    rows: list[Reservation] = []
    try:
        data = await _api_get(fw, EP_DHCP_STATIC_MAPPINGS, timeout=10.0)
    except PfSenseError as exc:
        # 404＝這個套件版本沒有這支端點（沒有固定分配可同步）。其他錯誤要往外拋、保留既有資料：
        # 以前吞掉後用空清單取代，連不上就把固定分配全刪、「DHCP 固定分配」旗標跟著被清掉
        if "404" not in str(exc):
            raise
        data = []
    # 停用 DHCP 的介面：它底下的固定分配不生效（發放範圍早就這樣跳過；使用者 2026-10-13：「停用的不要抓」）。
    # 固定分配以 parent_id 指回介面 —— 欄位沒有逐版實機驗證，讀不到伺服器清單或沒有這個欄位就照收
    off: set[str] = set()
    try:
        servers = await _api_get(fw, EP_DHCP_SERVERS, timeout=10.0)
        off = {str(x.get("id") or x.get("interface")) for x in servers if isinstance(x, dict)
               and x.get("enable") is False} if isinstance(servers, list) else set()
    except PfSenseError:
        off = set()
    for d in data if isinstance(data, list) else []:
        if not isinstance(d, dict):
            continue
        ip = str(_first(d, "ipaddr", "ip_address", "ip") or "").strip()
        if not ip:
            continue
        parent = _first(d, "parent_id", "interface")
        if parent is not None and str(parent) in off:
            continue
        rows.append(Reservation(
            ip=ip, mac=_first(d, "mac", "mac_address"),
            hostname=_as_text(_first(d, "hostname", "cid")),
            description=_as_text(_first(d, "descr", "description"))))
    return await replace_reservations(
        session, source_type="pfsense", source_id=fw.id, source_name=fw.name,
        engine="pfsense", rows=rows,
    )


async def sync_arp_table(session: AsyncSession, fw: PfSenseFirewall) -> int:
    rows = await _api_get(fw, EP_ARP_TABLE)
    if not isinstance(rows, list):
        return 0
    scope_ids = list(fw.scope_subnet_ids) if fw.scope_subnet_ids else None
    seen = 0
    hn_run = HostnameRun(session, source="pfsense", origin=f"pfsense:{fw.id}:arp",
                         peers=await enabled_peers(session, PfSenseFirewall))
    batch = SightingBatch(session, source="pfsense", subnet_ids=scope_ids, hn_run=hn_run)
    for d in rows:
        if not isinstance(d, dict):
            continue
        ip = _ip_of(d)
        if not ip:
            continue
        # 靜態項目不會隨機器關機消失 → 不能拿來宣稱上線
        perm = str(d.get("permanent") or d.get("type") or "").strip().lower() in (
            "1", "true", "yes", "permanent", "static")
        if str(d.get("expired") or "").strip().lower() in ("1", "true", "yes"):
            perm = True          # 已過期還列著＝「曾經看過」，不是「現在還在」
        # 條目自己帶時間就用它（OPNsense 實機是 `expires` 剩餘秒數、FortiOS 是 `age`）。
        # pfSense 的 REST 套件版本之間欄位不一定有 —— 兩種都試，都沒有就退回同步當下時間，
        # 那時這筆的意思只剩「這一輪還在表裡」（ARP 逾時之內，仍然是有界的）。
        when = (arp_seen_svc.seen_from_remaining(d.get("expires"), _PF_ARP_MAX_AGE)
                or arp_seen_svc.seen_from_age(d.get("age")))
        batch.add(str(ip).split("/")[0], evidence="arp:pfsense", mac=_mac_of(d),
                  hostname=_host_of(d), permanent=perm, seen_at=when)
    seen = sum(1 for found, _e in await batch.flush() if found)
    await hn_run.finish(complete=True)
    return seen


async def sync_aliases(session: AsyncSession, fw: PfSenseFirewall) -> int:
    rows = await _api_get(fw, EP_ALIASES)
    if not isinstance(rows, list):
        return 0
    await session.execute(
        delete(PfSenseSyncedAlias).where(PfSenseSyncedAlias.firewall_id == fw.id))
    now = datetime.now(UTC)
    n = 0
    for d in rows:
        if not isinstance(d, dict):
            continue
        name = _first(d, "name")
        if not name:
            continue
        addr = _first(d, "address", "content", "members")
        if isinstance(addr, str):
            members = [x for x in addr.replace(",", " ").split() if x]
        elif isinstance(addr, list):
            members = addr
        else:
            members = []
        session.add(PfSenseSyncedAlias(
            firewall_id=fw.id, name=str(name)[:128],
            alias_type=str(_first(d, "type") or "")[:32] or None,
            members=members, descr=_as_text(_first(d, "descr", "detail")), last_sync_at=now,
        ))
        n += 1
    return n


async def sync_rules(session: AsyncSession, fw: PfSenseFirewall) -> int:
    """同步防火牆規則為精簡清單存進 fw.rules（檢視 + tracker→descr DSV）。"""
    rows = await _api_get(fw, EP_RULES)
    if not isinstance(rows, list):
        fw.rules = []
        return 0
    compact: list[dict[str, Any]] = []
    for d in rows:
        if not isinstance(d, dict):
            continue
        iface = d.get("interface")
        compact.append({
            "tracker": d.get("tracker"),
            "type": d.get("type"),
            "interface": ",".join(iface) if isinstance(iface, list) else (iface or ""),
            "protocol": d.get("protocol"),
            "source": d.get("source"),
            "destination": d.get("destination"),
            "destination_port": d.get("destination_port"),
            "descr": _as_text(d.get("descr")) or "",
            "disabled": bool(d.get("disabled")),
        })
    fw.rules = compact
    return len(compact)


async def fetch_nat(fw: PfSenseFirewall) -> dict[str, list]:
    """即時抓 NAT（檢視用，不儲存）：port forward + outbound mappings。"""
    pf = await _api_get(fw, EP_NAT_PF)
    out = await _api_get(fw, EP_NAT_OUT)
    return {
        "port_forwards": pf if isinstance(pf, list) else [],
        "outbound": out if isinstance(out, list) else [],
    }


def _to_port(v: object) -> int | None:
    if v in (None, ""):
        return None
    try:
        return int(str(v).split("-")[0].split(":")[-1].strip())
    except (ValueError, TypeError):
        return None


async def sync_nat(session: AsyncSession, fw: PfSenseFirewall) -> int:
    """同步 pfSense NAT port forward → nat_translations（source_origin=pfsense:<id>）。

    與 OPNsense 並列出現在「NAT 規則」頁，可用「來源＝pfSense」篩選。delete+reinsert 該防火牆範圍，
    不動其他來源。欄位防禦式解析（pfSense-pkg-RESTAPI 各版本欄名略有差異）。
    """
    from sqlalchemy import delete as _delete

    from app.models.nat import NATTranslation
    origin = f"pfsense:{fw.id}"
    await session.execute(_delete(NATTranslation).where(NATTranslation.source_origin == origin))
    rows = await _api_get(fw, EP_NAT_PF)
    if not isinstance(rows, list):
        return 0
    # 欄名以 pfSense-pkg-RESTAPI 實機回應為準（已對照）：interface / protocol / source /
    # source_port / destination / destination_port / target（內部 IP）/ local_port / disabled / descr。
    scope_ids = list(fw.scope_subnet_ids) if fw.scope_subnet_ids else None
    n = 0
    for d in rows:
        if not isinstance(d, dict):
            continue
        # target（轉發到的內部 IP）→ 連到 jt-ipam IPAddress（scope + limit(1) 防重疊網段）
        # target 可能是別名（如 Web_Test）而非實際 IP → 只在是合法 IP 時才解析，否則留 None
        target_ip = _valid_ip(_first(d, "target", "local_ip"))
        dst_ip_id = None
        if target_ip:
            hit, _amb = await match_existing(session, target_ip, scope_ids)   # 唯一才連
            dst_ip_id = hit.id if hit is not None else None
        session.add(NATTranslation(
            name=str(_first(d, "descr", "name") or "port forward")[:200],
            type="port_forward",
            protocol=str(d.get("protocol") or "any")[:8],
            src_interface=(str(d.get("interface"))[:64] if d.get("interface") else None),
            ext_address=single_address(d.get("destination")),
            dst_ip_id=dst_ip_id,
            dst_port=_to_port(_first(d, "destination_port", "local_port", "dst_port")),
            src_port=_to_port(_first(d, "source_port", "src_port")),
            description=_as_text(_first(d, "descr", "description")),
            source_origin=origin,
            disabled=bool(d.get("disabled")),
        ))
        n += 1
    return n


async def sync_interface_ips(session: AsyncSession, fw: PfSenseFirewall) -> int:
    """這台防火牆自己 up 的介面位址＝上線證據 iface:pfsense（多 LAN 的閘道常不回 ping；services/iface_evidence）。"""
    from app.services import iface_evidence
    data = await _api_get(fw, EP_STATUS_INTERFACES)
    scope = list(fw.scope_subnet_ids) if fw.scope_subnet_ids else None
    return (await iface_evidence.stamp(session, "iface:pfsense", iface_evidence.pfsense_addrs(data),
                                       scope_ids=scope, instance=(fw.id, fw.name),
                                       ifaces=iface_evidence.iface_names("pfsense", data)))["matched"]


async def sync_instance(session: AsyncSession, fw: PfSenseFirewall) -> dict[str, int]:
    """跑此實例所有啟用的同步；設定 last_sync_at / last_error。"""
    counts: dict[str, int] = {}
    partial: list[str] = []
    if fw.sync_dhcp:
        counts["dhcp"] = await sync_dhcp_leases(session, fw)
    if fw.sync_dhcp_ranges:
        # 這兩個區段讀取失敗時各自保留既有資料（函式在取代之前就往外拋），但不拖垮整台的其他
        # 同步 —— 以前是吞掉錯誤後拿空清單取代；改成往外拋又會讓一支沒權限的端點害整台每輪失敗
        for key, fn in (("dhcp_ranges", sync_dhcp_ranges),
                        # 固定分配與發放範圍同屬「DHCP 設定」，沿用同一個開關，不再多一個設定項
                        ("dhcp_reservations", sync_dhcp_reservations)):
            try:
                counts[key] = await fn(session, fw)
            except PfSenseError as exc:
                partial.append(f"{key}: {str(exc)[:160]}（保留既有資料）")
    if fw.sync_arp:
        counts["arp"] = await sync_arp_table(session, fw)
    if fw.sync_aliases:
        counts["aliases"] = await sync_aliases(session, fw)
    if fw.sync_rules:
        counts["rules"] = await sync_rules(session, fw)
        from app.services.fw_review import run_sentinel
        await run_sentinel(session, source_type="pfsense", instance=fw)
        counts["nat"] = await sync_nat(session, fw)
    # 自己的介面位址（多 LAN 的閘道）：舊版 REST API 沒有這支也不算失敗，只記日誌
    try:
        counts["interface_ips"] = await sync_interface_ips(session, fw)
    except PfSenseError as exc:
        logging.getLogger(__name__).warning("pfsense %s interface ips: %s", fw.name, exc)
    fw.last_sync_at = datetime.now(UTC)
    fw.last_error = ("部分區段失敗：" + "；".join(partial)) if partial else None
    return counts
