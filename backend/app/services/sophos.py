"""Sophos Firewall（SFOS）唯讀同步。**只送 `<Get>`，永遠不寫入防火牆。**

# 呼叫方式

`POST https://<防火牆>:4444/webconsole/APIController`，表單欄位 `reqxml`：

    <Request>
      <Login><Username>…</Username><Password>…</Password></Login>
      <Get><FirewallRule/></Get>
    </Request>

回應是 `<Response APIVersion="…">`，底下一個跟要求同名的元素清單。沒有 API 金鑰：每次請求都帶帳密，
所以帳密一律經過 XML 跳脫（帶 `<`、`&` 的密碼不跳脫會讓整份請求變成另一份 XML）。回應一律走
`defusedxml`（外部裝置回來的內容算不受信任的輸入）。

# 幾個一定要講清楚的錯誤（新設整合最常見）

- **532**：API 沒開（Backup & firmware → API → API configuration）
- **534**：jt-ipam 的位址不在「Allowed IP address」
- `<Login><status>Authentication Failure</status>`：帳密錯，或帳號沒有 API 的管理權限
- `<狀態>Number of records Zero.</狀態>`：**不是錯誤**，就是 0 筆

# 欄位名稱

依官方文件的參數表與 Sophos 官方 SDK（sophos-firewall-sdk）的範本；同一個意思有不只一種寫法的，
解析時都收。拿不到的欄位留空，不用推測補值。
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
import uuid
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode
from xml.sax.saxutils import escape

import httpx
from defusedxml import ElementTree as DefusedET
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.safe_http import UnsafeOutboundURL, safe_request, transport_detail
from app.core.security import decrypt_secret, encrypt_secret
from app.core.ui_error import UiError
from app.models.sophos import SophosFirewall, SophosHostObject, SophosRule
from app.services.fw_sightings import SightingBatch
from app.services.ip_autocreate import match_existing


class SophosError(UiError, RuntimeError):
    """與這台 Sophos Firewall 溝通時的錯誤（訊息直接顯示給管理員，要講得出下一步）。"""


_PATH = "/webconsole/APIController"
#: 診斷時每支查詢的逾時。並行探測，所以最壞情況約等於單一逾時。
_DIAG_TIMEOUT = 8.0

#: `<Get>` 用的實體名稱
E_RULE = "FirewallRule"
E_NAT = "NATRule"
E_IPHOST = "IPHost"
E_IPHOSTGROUP = "IPHostGroup"
E_FQDNHOST = "FQDNHost"
E_IPSEC = "IPSecConnection"
#: 動態 ARP（文件：Network → ARP →「Get Dynamic Neighbour Entries」）
E_ARP = "ARP"

_ZERO = re.compile(r"(number|no\.?) of records zero", re.I)


def _aad(fw_id: uuid.UUID) -> bytes:
    return f"sophos_firewall:{fw_id}:password".encode()


def encrypt_password(fw_id: uuid.UUID, password: str) -> tuple[bytes, bytes]:
    """回 (密文, nonce)；AAD 綁這一列的 id（比照 Palo Alto 的金鑰）。"""
    return encrypt_secret(password, aad=_aad(fw_id))


def _decrypt_password(fw: SophosFirewall) -> str:
    return decrypt_secret(fw.password_enc, fw.password_nonce, aad=_aad(fw.id)).decode("utf-8")


# ─────────────────── 傳輸層 ───────────────────
def _request_xml(fw: SophosFirewall, body: str) -> str:
    return (f"<Request><Login><Username>{escape(fw.username)}</Username>"
            f"<Password>{escape(_decrypt_password(fw))}</Password></Login>{body}</Request>")


async def _post(fw: SophosFirewall, body: str, *, timeout: float = 20.0) -> Any:
    """送一份請求，回傳 `<Response>` 元素。登入失敗、API 沒開、不在允許清單一律在這裡講清楚。"""
    url = f"{fw.api_url.rstrip('/')}{_PATH}"
    data = urlencode({"reqxml": _request_xml(fw, body)}).encode()
    try:
        resp = await safe_request(
            "POST", url, content=data, timeout=timeout, verify=fw.verify_tls,
            headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/xml"},
            follow_redirects=False,
        )
    except UnsafeOutboundURL as exc:
        raise SophosError(f"SSRF guard rejected URL: {exc}", code="sophos_ssrf", reason=str(exc)[:200]) from exc
    except httpx.HTTPError as exc:
        # 連線類錯誤一定要帶底層原文：ConnectError 分不出 DNS／拒絕／路由／憑證
        raise SophosError(f"transport: {transport_detail(exc)}",
                          code="sophos_transport", reason=transport_detail(exc)) from exc
    if resp.status_code != 200:
        raise SophosError(f"HTTP {resp.status_code}: {resp.text[:200]}",
                          code="sophos_http", status=resp.status_code, body=resp.text[:200])
    try:
        root = DefusedET.fromstring(resp.text)
    except Exception as exc:      # defusedxml 會丟多種例外，一律當成「不是 XML」
        snippet = " ".join(resp.text[:120].split())
        raise SophosError(f"回應不是 XML：{exc} 內容開頭={snippet!r}",
                          code="sophos_not_xml", reason=str(exc), snippet=snippet) from exc
    if root.tag != "Response":
        raise SophosError(f"回應不是 Sophos API 的格式（根元素 {root.tag}）", code="sophos_not_api", tag=root.tag[:40])
    if api_version := root.get("APIVersion"):
        fw.api_version = api_version[:32]
    status = root.find("Status")
    if status is not None:
        code = (status.get("code") or "").strip()
        text_ = "".join(status.itertext()).strip()
        if code == "532":
            raise SophosError(f"532 {text_}", code="sophos_api_disabled")
        if code == "534":
            raise SophosError(f"534 {text_}", code="sophos_ip_not_allowed")
        if code and not code.startswith("2"):
            raise SophosError(f"{code} {text_}", code="sophos_api_failed", status=code, reason=text_[:200])
    login = root.find("Login")
    if login is not None:
        st = (login.findtext("status") or login.findtext("Status") or "").strip()
        if st and "success" not in st.lower():
            raise SophosError(st, code="sophos_login_failed")
    return root


async def get_entity(fw: SophosFirewall, entity: str, *, inner: str = "", timeout: float = 20.0) -> list[Any]:
    """`<Get><實體/></Get>` → 該實體的元素清單（0 筆回空清單）。

    0 筆時 SFOS 回的是一個只帶 `<Status>Number of records Zero.</Status>` 的同名元素，
    不能當成一筆資料，也不是錯誤。
    """
    root = await _post(fw, f"<Get><{entity}>{inner}</{entity}></Get>", timeout=timeout)
    out = []
    for el in root.findall(entity):
        st = el.find("Status")
        if st is not None and len(el) == 1:
            msg = "".join(st.itertext()).strip()
            code = (st.get("code") or "").strip()
            if _ZERO.search(msg):
                continue
            if code and not code.startswith("2"):
                raise SophosError(f"{entity}: {code} {msg}", code="sophos_entity_failed",
                                  entity=entity, status=code, reason=msg[:200])
            if msg:
                # 沒有權限讀這個實體時也是這個形狀（只有狀態、沒有資料）
                raise SophosError(f"{entity}: {msg}", code="sophos_entity_failed",
                                  entity=entity, status=code or "?", reason=msg[:200])
            continue
        out.append(el)
    return out


# ─────────────────── 小工具 ───────────────────
def _t(el: Any, *names: str) -> str:
    """第一個有值的子元素文字（同一個意思不只一種寫法時都收）。"""
    for n in names:
        v = (el.findtext(n) or "").strip()
        if v:
            return v
    return ""


def _list(el: Any, container: str, item: str | None = None) -> list[str]:
    """`<SourceNetworks><Network>a</Network><Network>b</Network></SourceNetworks>` → ['a','b']。"""
    box = el.find(container)
    if box is None:
        return []
    kids = box.findall(item) if item else list(box)
    return [(k.text or "").strip() for k in kids if (k.text or "").strip()]


def _joined(values: list[str]) -> str | None:
    return ", ".join(values) or None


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


def _scope(fw: SophosFirewall) -> list[uuid.UUID] | None:
    return list(fw.scope_subnet_ids) if fw.scope_subnet_ids else None


def _to_dict(el: Any) -> Any:
    """元素轉成 JSON（存 raw 用）：只有文字的回字串，同名子元素收成清單。"""
    kids = list(el)
    if not kids:
        return (el.text or "").strip()
    out: dict[str, Any] = {}
    for k in kids:
        v = _to_dict(k)
        if k.tag in out:
            if not isinstance(out[k.tag], list):
                out[k.tag] = [out[k.tag]]
            out[k.tag].append(v)
        else:
            out[k.tag] = v
    return out


# ─────────────────── 主機物件 ───────────────────
def _host_value(el: Any) -> tuple[str | None, str | None]:
    """IP Host 的值：依 HostType 是單一 IP、網段、範圍或清單。"""
    htype = _t(el, "HostType") or None
    ip = _t(el, "IPAddress")
    if htype == "Network":
        mask = _t(el, "Subnet")
        if ip and mask:
            try:
                return htype, str(ipaddress.ip_network(f"{ip}/{mask}", strict=False))
            except ValueError:
                return htype, f"{ip}/{mask}"
        return htype, ip or None
    if htype == "IPRange":
        a, b = _t(el, "StartIPAddress"), _t(el, "EndIPAddress")
        return htype, f"{a}-{b}" if a and b else (a or b or None)
    if htype == "IPList":
        return htype, _t(el, "ListOfIPAddresses") or None
    return htype, ip or None


async def fetch_hosts(fw: SophosFirewall) -> dict[str, list[dict[str, Any]]]:
    """三種主機物件（IP Host、IP Host Group、FQDN Host）。NAT 解析位址也用得到。"""
    hosts, groups, fqdns = await asyncio.gather(
        get_entity(fw, E_IPHOST), get_entity(fw, E_IPHOSTGROUP), get_entity(fw, E_FQDNHOST))
    out: dict[str, list[dict[str, Any]]] = {"address": [], "group": [], "fqdn": []}
    for el in hosts:
        name = _t(el, "Name")
        if not name:
            continue
        htype, value = _host_value(el)
        out["address"].append({"name": name, "obj_type": htype, "value": value, "members": None,
                               "description": _t(el, "Description") or None})
    for el in groups:
        name = _t(el, "Name")
        if not name:
            continue
        members = _list(el, "HostList", "Host")
        out["group"].append({"name": name, "obj_type": "group", "value": _joined(members), "members": members,
                             "description": _t(el, "Description") or None})
    for el in fqdns:
        name = _t(el, "Name")
        if not name:
            continue
        out["fqdn"].append({"name": name, "obj_type": "fqdn", "value": _t(el, "FQDN") or None, "members": None,
                            "description": _t(el, "Description") or None})
    return out


async def sync_hosts(session: AsyncSession, fw: SophosFirewall,
                     fetched: dict[str, list[dict[str, Any]]] | None = None) -> int:
    """主機物件鏡像：整批取代（來源才是真相）。三種都讀到才動資料庫。"""
    data = fetched if fetched is not None else await fetch_hosts(fw)
    now = datetime.now(UTC)
    existing = {(h.name, h.kind): h for h in (await session.execute(
        select(SophosHostObject).where(SophosHostObject.firewall_id == fw.id))).scalars().all()}
    seen: set[tuple[str, str]] = set()
    for kind, rows in data.items():
        for r in rows:
            key = (r["name"][:255], kind)
            if key in seen:
                continue
            seen.add(key)
            h = existing.get(key) or SophosHostObject(firewall_id=fw.id, name=key[0], kind=kind)
            h.obj_type, h.value, h.members, h.description = r["obj_type"], r["value"], r["members"], r["description"]
            h.last_sync_at = now
            if h.id is None:
                session.add(h)
    for key, obj in existing.items():
        if key not in seen:
            await session.delete(obj)
    return len(seen)


# ─────────────────── 防火牆規則 ───────────────────
def _rule_fields(el: Any) -> dict[str, Any]:
    """一條 FirewallRule。網路規則的細節在 `<NetworkPolicy>`，使用者規則在 `<UserPolicy>`。"""
    ptype = _t(el, "PolicyType") or None
    body = None
    for tag in ("NetworkPolicy", "UserPolicy", "HTTPBasedPolicy", "NonHTTPBasedPolicy"):
        body = el.find(tag)
        if body is not None:
            break
    body = body if body is not None else el
    status = _t(el, "Status").lower()
    return {
        "policy_type": ptype[:16] if ptype else None,
        "action": (_t(body, "Action") or None) and _t(body, "Action")[:16],
        "disabled": (status == "disable") if status else None,
        "source_zones": _joined(_list(body, "SourceZones", "Zone")),
        "dest_zones": _joined(_list(body, "DestinationZones", "Zone")),
        "source": _joined(_list(body, "SourceNetworks", "Network")),
        "destination": _joined(_list(body, "DestinationNetworks", "Network")),
        "service": _joined(_list(body, "Services", "Service")),
        "description": _t(el, "Description") or None,
    }


async def sync_rules(session: AsyncSession, fw: SophosFirewall) -> int:
    """防火牆規則鏡像。回應的順序就是比對順序（由上而下），存成 position。"""
    rows = await get_entity(fw, E_RULE)
    now = datetime.now(UTC)
    existing = {r.name: r for r in (await session.execute(
        select(SophosRule).where(SophosRule.firewall_id == fw.id))).scalars().all()}
    seen: set[str] = set()
    for idx, el in enumerate(rows):
        name = _t(el, "Name")[:255]
        if not name or name in seen:
            continue
        seen.add(name)
        r = existing.get(name) or SophosRule(firewall_id=fw.id, name=name)
        for k, v in _rule_fields(el).items():
            setattr(r, k, v)
        r.position = idx + 1
        r.raw = _to_dict(el)
        r.last_sync_at = now
        if r.id is None:
            session.add(r)
    for name, obj in existing.items():
        if name not in seen:
            await session.delete(obj)
    return len(seen)


# ─────────────────── NAT ───────────────────
_ORIGINAL = {"", "original", "any"}


def _nat_fields(el: Any) -> dict[str, Any]:
    """NATRule 的原始／轉換後目的地與服務。容錯：容器名稱有單複數兩種寫法。"""
    def _many(*containers: str) -> list[str]:
        for c in containers:
            vals = _list(el, c)
            if vals:
                return vals
        return []
    return {
        "name": _t(el, "Name"),
        "status": _t(el, "Status").lower(),
        "orig_dst": _many("OriginalDestinationNetworks", "OriginalDestination") or
                    ([_t(el, "OriginalDestination")] if _t(el, "OriginalDestination") else []),
        "trans_dst": _t(el, "TranslatedDestination"),
        "orig_svc": _many("OriginalServices", "OriginalService") or
                    ([_t(el, "OriginalService")] if _t(el, "OriginalService") else []),
        "trans_svc": _t(el, "TranslatedService"),
        "in_if": _many("InboundInterfaces", "InboundInterface"),
        "description": _t(el, "Description"),
    }


async def sync_nat(session: AsyncSession, fw: SophosFirewall,
                   hosts: dict[str, list[dict[str, Any]]]) -> int:
    """NAT 規則 → 共用的 `nat_translations`（`source_origin = sophos:<id>`）。

    只收**有轉換目的地**的規則（DNAT／對外公開服務）：那才是「對外開了什麼」。只做來源轉換（SNAT／
    MASQ）的是出向流量，混進對外開放清單會製造假曝險（與 Palo Alto 同一個判斷）。
    規則裡寫的是**主機物件名稱**，用同一輪讀到的 IP Host 換成位址才連得到 IPAM 記錄。
    """
    from app.models.nat import NATTranslation

    rows = await get_entity(fw, E_NAT)
    origin = f"sophos:{fw.id}"
    ip_of = {h["name"]: h["value"] for h in hosts.get("address", []) if h.get("obj_type") in (None, "IP")}
    scope_ids = _scope(fw)
    existing = {n.external_id: n for n in (await session.execute(
        select(NATTranslation).where(NATTranslation.source_origin == origin))).scalars().all()}

    async def _ip_id(obj_name: str) -> uuid.UUID | None:
        ip = _valid_ip(ip_of.get(obj_name) or obj_name)
        if ip is None or ipaddress.ip_address(ip).is_unspecified:
            return None
        hit, amb = await match_existing(session, ip, scope_ids)
        if hit is None and not amb and scope_ids:
            hit, _amb = await match_existing(session, ip, None)   # 對外位址常不在關聯子網路裡
        return hit.id if hit is not None else None

    now = datetime.now(UTC)
    seen: set[str] = set()
    for el in rows:
        f = _nat_fields(el)
        if not f["name"] or f["trans_dst"].lower() in _ORIGINAL:
            continue
        ext_id = f["name"][:64]
        if ext_id in seen:
            continue
        seen.add(ext_id)
        n = existing.get(ext_id) or NATTranslation(source_origin=origin, external_id=ext_id)
        n.name = f["name"][:255]
        n.type = "port_forward"
        n.disabled = f["status"] == "disable"
        n.description = f["description"] or None
        n.src_ip_id = await _ip_id(f["orig_dst"][0]) if len(f["orig_dst"]) == 1 else None
        n.dst_ip_id = await _ip_id(f["trans_dst"])
        n.src_interface = (", ".join(f["in_if"])[:64] or None) if f["in_if"] else None
        n.dst_alias = f["trans_dst"][:64]
        # protocol 是 String(8) 且不可為空；Sophos 的服務是物件名稱，塞不進去也不該截成半個名字
        n.protocol = "any"
        n.updated_at = now
        if n.id is None:
            session.add(n)
    for ext_id, obj in existing.items():
        if ext_id not in seen:
            await session.delete(obj)
    return len(seen)


# ─────────────────── ARP ───────────────────
async def sync_arp(session: AsyncSession, fw: SophosFirewall) -> int:
    """動態 ARP（鄰居）表。

    SFOS 是 Linux：鄰居項目帶狀態時，**只有 REACHABLE 算上線證據**（定義就是「在可達性逾時內確認過」，
    跟 MikroTik 只收 reachable 同一個判斷）；STALE 等其他狀態只補 MAC，不宣稱現在活著。
    沒帶狀態的一律只補 MAC —— 不知道能撐多久，就不要拿它宣稱上線。
    """
    rows = await get_entity(fw, E_ARP, inner="<IPFamily>IPv4</IPFamily>")
    batch = SightingBatch(session, source="sophos", subnet_ids=_scope(fw))
    for el in rows:
        ip = _t(el, "IPAddress", "IP", "Address")
        mac = _norm_mac(_t(el, "MACAddress", "MAC", "HWAddress"))
        state = _t(el, "State", "Status").lower()
        if state in ("permanent", "static", "noarp"):
            continue          # 靜態項目不會逾時淘汰，拿它宣稱上線＝說這台永遠活著
        live = state == "reachable"
        batch.add(ip, evidence="arp:sophos" if live else None, mac=mac)
    return sum(1 for found, _e in await batch.flush() if found)


# ─────────────────── 站對站 VPN ───────────────────
async def sync_vpn(session: AsyncSession, fw: SophosFirewall) -> dict[str, Any]:
    """IPsec 連線 → 共用 vpn_tunnels（拓樸圖據此畫出與對端之間的 VPN）。

    只收站對站（ConnectionType＝SiteToSite）；遠端存取（RemoteAccess）是使用者連線，不是兩個站台之間的通道。
    """
    from app.models.physical import VPNTunnel
    from app.services.vpn_pairing import link_peers, resolve_device_for

    rows = await get_entity(fw, E_IPSEC)
    origin = f"sophos:{fw.id}"
    prefix = f"{fw.name}/ipsec/"
    fw_dev = await resolve_device_for(session, api_url=fw.api_url, name=fw.name)
    seen: set[str] = set()
    for el in rows:
        name = _t(el, "Name")
        ctype = _t(el, "ConnectionType", "Type").lower().replace(" ", "").replace("-", "")
        if not name or (ctype and ctype not in ("sitetosite", "hostonsite", "hosttohost")):
            continue
        tname = f"{prefix}{name}"[:128]
        seen.add(tname)
        t = (await session.execute(select(VPNTunnel).where(VPNTunnel.name == tname))).scalars().first()
        if t is None:
            t = VPNTunnel(name=tname, type="ipsec_ikev2")
            session.add(t)
        t.source_origin = origin
        # 設定裡的狀態（Active＝啟用）；有連線狀態欄位時以它為準
        conn = _t(el, "ConnectionStatus", "Connection").lower()
        active = conn in ("active", "connected", "up") if conn else _t(el, "Status").lower() in ("active", "enable")
        t.status = "active" if active else "offline"
        local, remote = _t(el, "LocalAddress", "LocalWANPort", "AliasLocalWANPort"), _t(el, "RemoteHost", "RemoteGateway")
        t.a_endpoint = _valid_ip(local) or (local[:255] or None)
        t.b_endpoint = _valid_ip(remote) or (remote[:255] or None)
        t.a_device_id = fw_dev
    for t in (await session.execute(select(VPNTunnel).where(VPNTunnel.source_origin == origin))).scalars().all():
        if t.name not in seen:
            await session.delete(t)
    await link_peers(session)
    return {"tunnels": len(seen)}


# ─────────────────── 診斷 ───────────────────
async def diagnose(fw: SophosFirewall) -> dict[str, Any]:
    """測試連線：先登入，再逐實體回報讀不讀得到與筆數（並行，對不可達的主機不會累加逾時）。"""
    out: dict[str, Any] = {"api_url": fw.api_url}
    await _post(fw, "", timeout=_DIAG_TIMEOUT)          # 只登入：帳密、532、534 在這裡就會講清楚
    out["api_version"] = fw.api_version

    async def _probe(label: str, entity: str, inner: str = "") -> dict[str, Any]:
        try:
            rows = await get_entity(fw, entity, inner=inner, timeout=_DIAG_TIMEOUT)
            return {"endpoint": label, "ok": True, "rows": len(rows)}
        except SophosError as exc:
            return {"endpoint": label, "ok": False, "error": str(exc)[:200]}

    checks = list(await asyncio.gather(
        _probe("firewall_rules", E_RULE), _probe("nat_rules", E_NAT),
        _probe("ip_hosts", E_IPHOST), _probe("ip_host_groups", E_IPHOSTGROUP), _probe("fqdn_hosts", E_FQDNHOST),
        _probe("arp", E_ARP, "<IPFamily>IPv4</IPFamily>"), _probe("ipsec", E_IPSEC),
    ))
    out["checks"] = checks
    out["ok_count"] = sum(1 for c in checks if c["ok"])
    return out


# ─────────────────── 主流程 ───────────────────
async def sync_instance(session: AsyncSession, fw: SophosFirewall) -> dict[str, Any]:
    """跑此實例所有啟用的同步；設定 `last_sync_at` / `last_error`。

    **每個區段各自隔離**：管理員角色讀不到某個實體很常見，一支失敗不該讓其他全部不同步。
    主機物件 NAT 也要用（物件名稱換位址），所以只要開了主機或 NAT 就讀一次、兩邊共用。
    """
    counts: dict[str, Any] = {}
    errors: dict[str, str] = {}

    async def _section(name: str, coro_factory: Any) -> None:
        try:
            counts[name] = await coro_factory()
        except SophosError as exc:
            errors[name] = str(exc)[:200]

    hosts: dict[str, list[dict[str, Any]]] | None = None
    if fw.sync_hosts or fw.sync_nat:
        try:
            hosts = await fetch_hosts(fw)
        except SophosError as exc:
            errors["hosts"] = str(exc)[:200]
    if fw.sync_arp:
        await _section("arp", lambda: sync_arp(session, fw))
    if fw.sync_rules:
        await _section("rules", lambda: sync_rules(session, fw))
        if "rules" not in errors:
            # 規則異動偵測：與 OPNsense / pfSense / FortiGate / Palo Alto 同一套
            from app.services.fw_review import run_sentinel
            await run_sentinel(session, source_type="sophos", instance=fw)
    if fw.sync_hosts and hosts is not None:
        await _section("hosts", lambda: sync_hosts(session, fw, hosts))
    if fw.sync_nat:
        if hosts is None:
            errors.setdefault("nat", "讀不到主機物件，NAT 的位址無法換算，這一輪不更新 NAT")
        else:
            await _section("nat", lambda: sync_nat(session, fw, hosts))
    if fw.sync_vpn:
        await _section("vpn", lambda: sync_vpn(session, fw))

    fw.last_sync_at = datetime.now(UTC)
    fw.last_error = ("部分區段失敗：" + "；".join(f"{k}: {v}" for k, v in errors.items())
                     if errors else None)
    if errors:
        counts["errors"] = errors
    return counts
