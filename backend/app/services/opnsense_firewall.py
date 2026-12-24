"""OPNsense Firewall API client + alias 同步邏輯。

OPNsense API 文件：https://docs.opnsense.org/development/api.html
Firewall alias：https://docs.opnsense.org/development/api/core/firewall.html#aliases

主要 endpoints：
  GET  /api/firewall/alias/get                  讀全部 alias / 設定
  GET  /api/firewall/alias/getItem/{uuid}       讀單筆
  POST /api/firewall/alias/addItem              新增
  POST /api/firewall/alias/setItem/{uuid}       修改
  POST /api/firewall/alias/delItem/{uuid}       刪除
  POST /api/firewall/alias/reconfigure          套用變更
  POST /api/firewall/alias_util/list/{name}     看 alias 解析後的成員（runtime view）

OWASP：
- A02：API key/secret 雙欄 AES-GCM，aad 綁 instance id
- A05：所有對外請求走 safe_http；timeout 必填
- A09：每次同步寫 audit
"""

from __future__ import annotations

import base64
import ipaddress
import logging
import re
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import delete, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.safe_http import UnsafeOutboundURL, safe_request, transport_detail
from app.core.security import decrypt_secret, encrypt_secret
from app.core.sqlin import in_values
from app.models.address import IPAddress
from app.models.firewall import OPNsenseAliasMapping, OPNsenseFirewall
from app.models.subnet import Subnet
from app.services import arp_seen as arp_seen_svc
from app.services.dhcp_leases import LeaseRun
from app.services.fw_sightings import SightingBatch, lease_inactive
from app.services.hostname_reports import HostnameRun, enabled_peers
from app.services.ip_autocreate import (
    addable_subnets,
)
from app.services.nat_sources import single_address


class OPNsenseError(RuntimeError):
    pass


# ─────────────────── 加解密 ───────────────────


def _aad_key(instance_id) -> bytes:  # type: ignore[no-untyped-def]
    return f"opnsense_firewall:{instance_id}:api_key".encode()


def _aad_secret(instance_id) -> bytes:  # type: ignore[no-untyped-def]
    return f"opnsense_firewall:{instance_id}:api_secret".encode()


def encrypt_credentials(
    instance_id: uuid.UUID, api_key: str, api_secret: str,
) -> dict[str, bytes]:
    k_ct, k_nc = encrypt_secret(api_key, aad=_aad_key(instance_id))
    s_ct, s_nc = encrypt_secret(api_secret, aad=_aad_secret(instance_id))
    return {
        "api_key_enc": k_ct, "api_key_nonce": k_nc,
        "api_secret_enc": s_ct, "api_secret_nonce": s_nc,
    }


def _decrypt_creds(fw: OPNsenseFirewall) -> tuple[str, str]:
    key = decrypt_secret(fw.api_key_enc, fw.api_key_nonce, aad=_aad_key(fw.id)).decode("utf-8")
    secret = decrypt_secret(
        fw.api_secret_enc, fw.api_secret_nonce, aad=_aad_secret(fw.id)
    ).decode("utf-8")
    return key, secret


# ─────────────────── 低階 HTTP ───────────────────


def _basic_auth_header(api_key: str, api_secret: str) -> dict[str, str]:
    token = base64.b64encode(f"{api_key}:{api_secret}".encode()).decode("ascii")
    return {"Authorization": f"Basic {token}", "Accept": "application/json"}


async def _api_get(fw: OPNsenseFirewall, path: str, *, timeout: float = 15.0) -> dict[str, Any]:
    url = f"{fw.api_url.rstrip('/')}{path}"
    key, secret = _decrypt_creds(fw)
    try:
        resp = await safe_request(
            "GET", url, headers=_basic_auth_header(key, secret),
            timeout=timeout, verify=fw.verify_tls,
        )
    except UnsafeOutboundURL as exc:
        raise OPNsenseError(f"SSRF guard rejected URL: {exc}") from exc
    except httpx.HTTPError as exc:
        raise OPNsenseError(f"transport: {transport_detail(exc)}") from exc
    if resp.status_code != 200:
        raise OPNsenseError(f"OPNsense GET {path}: {resp.status_code} {resp.text[:200]}")
    return resp.json()  # type: ignore[no-any-return]


async def _iface_name_map(fw: OPNsenseFirewall) -> dict[str, str]:
    """OPNsense 介面內部識別碼(identifier) → 顯示名稱(description)。

    例：opt2→WAN2、wan→WAN、opt1→wgopnsitea。資料取自 interfaces/overview/export
    （每筆含 identifier + description）；老版本/不可用時回空 dict（沿用原始 key）。
    """
    out: dict[str, str] = {}
    try:
        data = await _api_get(fw, "/api/interfaces/overview/export")
    except OPNsenseError:
        data = None
    if isinstance(data, list):
        for it in data:
            if not isinstance(it, dict):
                continue
            ident = str(it.get("identifier") or "").strip()
            descr = str(it.get("description") or "").strip()
            if ident and descr and descr != "Unassigned Interface":
                out[ident] = descr
    # 補上 export 沒列出的群組介面（如 wireguard 群組）：getInterfaceNames {key: descr}
    try:
        names = await _api_get(fw, "/api/diagnostics/interface/getInterfaceNames")
    except OPNsenseError:
        names = None
    if isinstance(names, dict):
        for k, v in names.items():
            if k not in out and isinstance(v, str) and v.strip():
                out[str(k)] = v.strip()
    return out


def _resolve_iface(raw: str | None, ifmap: dict[str, str]) -> str | None:
    """把規則的 interface 內部 key（可能逗號分隔多個）對應成顯示名稱。"""
    if not raw:
        return raw
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if not parts:
        return raw
    return ", ".join(ifmap.get(p, p) for p in parts)


async def _api_post(
    fw: OPNsenseFirewall, path: str, body: dict[str, Any] | None = None, *, timeout: float = 15.0,
) -> dict[str, Any]:
    url = f"{fw.api_url.rstrip('/')}{path}"
    key, secret = _decrypt_creds(fw)
    try:
        resp = await safe_request(
            "POST", url,
            headers={**_basic_auth_header(key, secret), "Content-Type": "application/json"},
            json=body or {}, timeout=timeout, verify=fw.verify_tls,
        )
    except UnsafeOutboundURL as exc:
        raise OPNsenseError(f"SSRF guard rejected URL: {exc}") from exc
    except httpx.HTTPError as exc:
        raise OPNsenseError(f"transport: {transport_detail(exc)}") from exc
    if resp.status_code not in (200, 201):
        raise OPNsenseError(f"OPNsense POST {path}: {resp.status_code} {resp.text[:200]}")
    return resp.json()  # type: ignore[no-any-return]


# ─────────────────── 高階 API ───────────────────


async def healthcheck(fw: OPNsenseFirewall) -> dict[str, Any]:
    return await _api_get(fw, "/api/firewall/alias/get", timeout=8.0)


async def list_aliases(fw: OPNsenseFirewall) -> list[dict[str, Any]]:
    """讀 OPNsense 上所有 alias（attribute view）。"""
    data = await _api_get(fw, "/api/firewall/alias/get")
    aliases_obj = data.get("alias", {}).get("aliases", {}).get("alias", {})
    out: list[dict[str, Any]] = []
    if isinstance(aliases_obj, dict):
        for uuid_, info in aliases_obj.items():
            row = {"uuid": uuid_}
            row.update(info if isinstance(info, dict) else {})
            out.append(row)
    return out


async def find_alias_uuid(fw: OPNsenseFirewall, name: str) -> str | None:
    for a in await list_aliases(fw):
        if a.get("name") == name:
            return str(a["uuid"])
    return None


async def list_alias_members(fw: OPNsenseFirewall, alias_name: str) -> list[str]:
    """OPNsense alias 解析後的成員列表（runtime）。"""
    data = await _api_post(fw, f"/api/firewall/alias_util/list/{alias_name}")
    rows = data.get("rows") or []
    return [str(r.get("ip") or r.get("entry") or "") for r in rows if r]


async def upsert_alias(
    fw: OPNsenseFirewall, *, name: str, alias_type: str, content: list[str],
    description: str | None = None,
) -> str:
    """
    新增或更新 alias，回傳 uuid。OPNsense alias.content 是 \\n 分隔字串。
    """
    body = {
        "alias": {
            "name": name,
            "type": alias_type,
            "description": description or "managed by jt-ipam",
            "content": "\n".join(content),
            "enabled": "1",
        }
    }
    existing_uuid = await find_alias_uuid(fw, name)
    if existing_uuid:
        await _api_post(fw, f"/api/firewall/alias/setItem/{existing_uuid}", body)
        await _api_post(fw, "/api/firewall/alias/reconfigure")
        return existing_uuid

    resp = await _api_post(fw, "/api/firewall/alias/addItem", body)
    new_uuid = str(resp.get("uuid") or "")
    if not new_uuid:
        raise OPNsenseError(f"addItem returned no uuid: {resp}")
    await _api_post(fw, "/api/firewall/alias/reconfigure")
    return new_uuid


async def delete_alias(fw: OPNsenseFirewall, name: str) -> bool:
    uuid_ = await find_alias_uuid(fw, name)
    if not uuid_:
        return False
    await _api_post(fw, f"/api/firewall/alias/delItem/{uuid_}")
    await _api_post(fw, "/api/firewall/alias/reconfigure")
    return True


# ─────────────────── 同步邏輯 ───────────────────


async def _resolve_selector_ips(
    session: AsyncSession, selector: dict[str, Any],
) -> list[str]:
    """根據 selector 抓出要送進 alias 的 IP 列表。"""
    sel_type = selector.get("type")
    stmt = None
    if sel_type == "subnet":
        sub_id = selector.get("subnet_id")
        if not sub_id:
            return []
        stmt = select(IPAddress.ip).where(IPAddress.subnet_id == sub_id)
    elif sel_type == "section":
        sec_id = selector.get("section_id")
        if not sec_id:
            return []
        stmt = (
            select(IPAddress.ip)
            .join(Subnet, Subnet.id == IPAddress.subnet_id)
            .where(Subnet.section_id == sec_id)
        )
    elif sel_type == "tag":
        # IPAddress.tags 是 ARRAY(String)（可能無；schema 沒有就忽略）
        # 退而求其次：用 custom_fields["tag"] 比對
        stmt = select(IPAddress.ip).where(
            IPAddress.custom_fields["tag"].astext == selector.get("tag")
        )
    elif sel_type == "custom_field":
        field = selector.get("field")
        value = selector.get("value")
        if not field or value is None:
            return []
        stmt = select(IPAddress.ip).where(
            IPAddress.custom_fields[field].astext == str(value)
        )
    else:
        raise OPNsenseError(f"unsupported selector type: {sel_type}")

    rows = (await session.execute(stmt)).scalars().all()
    out: list[str] = []
    for r in rows:
        # asyncpg 給 inet 物件，str() 會帶 prefix；alias 要單一 IP
        s = str(r).split("/", 1)[0]
        try:
            ipaddress.ip_address(s)
        except ValueError:
            continue
        out.append(s)
    # 去重 + 排序穩定 diff
    return sorted(set(out))


async def sync_mapping(
    session: AsyncSession, mapping: OPNsenseAliasMapping,
) -> dict[str, Any]:
    """執行單一 mapping 的同步；回傳 summary。"""
    fw = (
        await session.execute(
            select(OPNsenseFirewall).where(OPNsenseFirewall.id == mapping.firewall_id)
        )
    ).scalar_one()
    if not fw.enabled:
        raise OPNsenseError(f"firewall {fw.name!r} disabled")

    summary: dict[str, Any] = {"alias": mapping.alias_name, "direction": mapping.direction}

    try:
        if mapping.direction in ("push", "both"):
            ips = await _resolve_selector_ips(session, mapping.selector)
            uuid_ = await upsert_alias(
                fw, name=mapping.alias_name, alias_type=mapping.alias_type,
                content=ips, description=f"jt-ipam → {mapping.alias_name}",
            )
            mapping.last_alias_uuid = uuid_
            mapping.last_synced_count = len(ips)
            summary["pushed"] = len(ips)
        if mapping.direction in ("pull", "both"):
            members = await list_alias_members(fw, mapping.alias_name)
            summary["pulled"] = len(members)
            summary["pull_sample"] = members[:5]
        mapping.last_sync_at = datetime.now(UTC)
        mapping.last_error = None
    except OPNsenseError as exc:
        mapping.last_error = str(exc)
        raise

    return summary


async def _dnsmasq_state(fw: OPNsenseFirewall) -> str:
    """dnsmasq（OPNsense 25.1 起新安裝的預設 DHCP）：on／off／absent（沒裝）／forbidden（這把 key 沒有權限）。

    範圍與主機在 dnsmasq 停用時還是查得到，不先看開關會把沒在發的設定當成發放範圍。
    API key 的權限是逐項授予的：只給 Kea 的 key 讀 dnsmasq 會 401／403 —— 以前不讀 dnsmasq 時這種站台是
    正常的，不可以因此整段失敗，回 forbidden 讓結果註明讀不到。
    """
    try:
        cfg = await _api_get(fw, "/api/dnsmasq/settings/get", timeout=8.0)
    except OPNsenseError as exc:
        text = str(exc)
        if ": 404" in text:
            return "absent"
        if ": 401" in text or ": 403" in text:
            return "forbidden"
        raise OPNsenseError(f"dnsmasq settings: {exc}（保留既有資料）") from exc
    on = _truthy(((cfg or {}).get("dnsmasq") or {}).get("enable")) if isinstance(cfg, dict) else False
    return "on" if on else "off"


def _parse_dnsmasq_ranges(rows: list[Any]) -> list[tuple[str | None, str, str, int]]:
    """dnsmasq 的 dhcp_ranges → (CIDR, 起, 迄, 家族)。

    IPv6 可以設 constructor（以介面前綴組出位址，start_addr 只寫 ::1000）：那不是完整位址，略過；
    沒有結束位址的（static 模式）不是發放範圍。
    """
    out: list[tuple[str | None, str, str, int]] = []
    for r in rows:
        if not isinstance(r, dict) or str(r.get("constructor") or "").strip():
            continue
        try:
            a = ipaddress.ip_address(str(r.get("start_addr") or "").strip())
            b = ipaddress.ip_address(str(r.get("end_addr") or "").strip())
        except ValueError:
            continue
        if a.version != b.version:
            continue
        cidr = None
        mask = str(r.get("subnet_mask") or "").strip()
        if a.version == 4 and mask:
            try:
                cidr = str(ipaddress.ip_network(f"{a}/{mask}", strict=False))
            except ValueError:
                cidr = None
        out.append((cidr, str(a), str(b), a.version))
    return out


def _parse_legacy_ranges(xml_text: str) -> list[tuple[str | None, str, str, int]]:
    """config.xml 的 ISC 設定（`<dhcpd>`／`<dhcpdv6>` 底下每個介面的 `<range>`）→ 發放範圍。

    ISC 沒有 API（固定分配也是從這裡讀）。沒啟用的介面不算；CIDR 由 `<interfaces>` 的介面位址推，
    介面是 DHCP 用戶端或 track6 這種推不出來的就留空（交給歸屬判斷依範圍找子網路）。
    """
    import xml.etree.ElementTree as ET

    from defusedxml.ElementTree import fromstring as _safe_xml_fromstring

    try:
        root = _safe_xml_fromstring(xml_text)
    except ET.ParseError as exc:
        raise OPNsenseError(f"config.xml parse error: {exc}") from exc
    nets: dict[tuple[str, int], str] = {}
    for iface in list(root.find("interfaces") if root.find("interfaces") is not None else []):
        for fam, addr_tag, plen_tag in ((4, "ipaddr", "subnet"), (6, "ipaddrv6", "subnetv6")):
            addr, plen = (iface.findtext(addr_tag) or "").strip(), (iface.findtext(plen_tag) or "").strip()
            try:
                nets[(iface.tag, fam)] = str(ipaddress.ip_network(f"{addr}/{plen}", strict=False))
            except ValueError:
                continue
    out: list[tuple[str | None, str, str, int]] = []
    for tag, fam in (("dhcpd", 4), ("dhcpdv6", 6)):
        sec = root.find(tag)
        for iface in list(sec) if sec is not None else []:
            en = iface.find("enable")
            if en is None or (en.text or "1").strip().lower() in ("0", "false", "no"):
                continue
            for rg in [*iface.findall("range"), *iface.findall("pool/range")]:
                try:
                    a = ipaddress.ip_address((rg.findtext("from") or "").strip())
                    b = ipaddress.ip_address((rg.findtext("to") or "").strip())
                except ValueError:
                    continue
                if a.version == b.version == fam:
                    out.append((nets.get((iface.tag, fam)), str(a), str(b), fam))
    return out


async def sync_dhcp_ranges(
    session: AsyncSession, fw: OPNsenseFirewall,
) -> dict[str, Any]:
    """從 DHCP server 取得「發放範圍（pool）」並鏡像進 dhcp_pool_ranges（多段都抓）。

    三種引擎都要看（2026-10-12；以前只讀 Kea）：
    - Kea：`/api/kea/dhcpv{4,6}/searchSubnet`，每個 subnet 的 `pools` 是換行（或逗號）分隔的 `from-to`
    - dnsmasq（25.1 起新安裝的預設）：`/api/dnsmasq/settings/searchRange`，有啟用才算
    - ISC：沒有 API，前兩種都沒有範圍時才下載 config.xml 讀（固定分配也是這樣讀）
    任何一種讀取失敗都往外拋、保留既有範圍。
    """
    from app.models.dhcp import DHCPPoolRange

    now = datetime.now(UTC)
    parsed: list[tuple[str | None, str, str, int, str]] = []
    for path, family in (("/api/kea/dhcpv4/searchSubnet", 4), ("/api/kea/dhcpv6/searchSubnet", 6)):
        try:
            data = await _api_get(fw, path, timeout=8.0)
        except OPNsenseError as exc:
            if "404" in str(exc):
                continue          # 沒有 Kea（或沒有 v6）→ 這台沒有範圍可同步
            # 讀取失敗：往外拋、保留既有範圍。以前吞掉後照樣「刪光再重建」→ 連不上就清空
            raise OPNsenseError(f"dhcp ranges {path}: {exc}（保留既有範圍）") from exc
        for row in (data.get("rows") or []):
            cidr = row.get("subnet")
            pools = row.get("pools") or ""
            if not cidr or not pools:
                continue
            for line in str(pools).replace(",", "\n").splitlines():
                line = line.strip()
                if not line or "-" not in line:
                    continue
                a, _, b = line.partition("-")
                a, b = a.strip(), b.strip()
                if a and b:
                    parsed.append((str(cidr), a, b, family, "kea"))

    dnsmasq = await _dnsmasq_state(fw)
    if dnsmasq == "on":
        try:
            data = await _api_get(fw, "/api/dnsmasq/settings/searchRange", timeout=8.0)
        except OPNsenseError as exc:
            raise OPNsenseError(f"dhcp ranges dnsmasq: {exc}（保留既有範圍）") from exc
        parsed += [(*r, "dnsmasq") for r in _parse_dnsmasq_ranges(data.get("rows") or [])]
    if not parsed:
        try:
            xml_text = await _download_config_xml(fw)
        except OPNsenseError as exc:
            raise OPNsenseError(f"dhcp ranges isc: {exc}（保留既有範圍）") from exc
        parsed += [(*r, "isc") for r in _parse_legacy_ranges(xml_text)]

    # 鏡像同步：只清掉「此防火牆自己」既有範圍後重建（不碰其他來源的列）
    await session.execute(delete(DHCPPoolRange).where(
        DHCPPoolRange.source_type == "opnsense", DHCPPoolRange.source_id == fw.id,
    ))
    for cidr, a, b, fam, engine in parsed:
        session.add(DHCPPoolRange(
            source_type="opnsense", source_id=fw.id, source_name=fw.name,
            subnet_cidr=cidr, start_ip=a, end_ip=b,
            family=fam, source=engine, synced_at=now,
        ))
    out: dict[str, Any] = {"ranges": len(parsed)}
    if dnsmasq == "forbidden":
        out["dnsmasq"] = "forbidden"      # 這把 API key 沒有 dnsmasq 權限：用 dnsmasq 發位址的話要補權限
    return out


async def sync_dhcp_reservations(
    session: AsyncSession, fw: OPNsenseFirewall,
) -> int:
    """OPNsense 的 DHCP 固定分配。三種引擎都要看：

    - **Kea**：`/api/kea/dhcpv4/searchReservation`
    - **dnsmasq**（25.1 起新安裝的預設）：`/api/dnsmasq/settings/searchHost` 裡有 MAC（或 client id）的主機
    - **ISC dhcpd**：沒有對應 API，只能從 config.xml 的 `<dhcpd><介面><staticmap>` 讀

    實機上兩台防火牆一台走 Kea（8 筆）、一台只有 ISC（9 筆），所以兩條路都要走，
    不能抓到其中一種就收工。
    """
    from app.services.dhcp_reservations import Reservation, replace_reservations

    rows: list[Reservation] = []
    engine = "kea"
    kea_error: str | None = None
    try:
        resp = await _api_get(fw, "/api/kea/dhcpv4/searchReservation")
        for d in (resp.get("rows") or []) if isinstance(resp, dict) else []:
            if not isinstance(d, dict):
                continue
            ip = str(d.get("ip_address") or "").strip()
            if ip:
                rows.append(Reservation(
                    ip=ip, mac=d.get("hw_address"),
                    hostname=(d.get("hostname") or None),
                    description=(d.get("description") or None)))
    except OPNsenseError as exc:
        if "404" not in str(exc):
            kea_error = str(exc)      # 不是「沒開 Kea」，是讀取失敗
        # 沒開 Kea → 走 dnsmasq／ISC

    if await _dnsmasq_state(fw) == "on":
        try:
            hosts = await _api_get(fw, "/api/dnsmasq/settings/searchHost")
        except OPNsenseError as exc:
            raise OPNsenseError(f"dhcp reservations dnsmasq: {exc}（保留既有資料）") from exc
        got = _parse_dnsmasq_hosts(hosts.get("rows") or [] if isinstance(hosts, dict) else [])
        if got and not rows:
            engine = "dnsmasq"
        rows += got

    if not rows:
        engine = "isc"
        try:
            rows = _parse_legacy_static_maps(await _download_config_xml(fw))
        except OPNsenseError as exc:
            # 兩條路都沒讀到：往外拋、保留既有固定分配。以前拿空清單去取代 → 連不上就全刪，
            # 連帶「DHCP 固定分配」旗標被重算清掉（2026-09-26 稽核）
            raise OPNsenseError(f"dhcp reservations: {kea_error or ''} {exc}（保留既有資料）") from exc
        if not rows and kea_error:
            raise OPNsenseError(f"dhcp reservations: kea {kea_error}（保留既有資料）")

    return await replace_reservations(
        session, source_type="opnsense", source_id=fw.id, source_name=fw.name,
        engine=engine, rows=rows,
    )


def _parse_dnsmasq_hosts(rows: list[Any]) -> list[Any]:
    """dnsmasq 的主機（hosts）→ 固定分配。

    同一張表也放 DNS 主機覆寫：沒有 MAC 也沒有 client id 的只是 DNS 用，不是固定分配；
    ignore＝這台不回應 DHCP。ip、hwaddr 都可以是多筆（逗號分隔），每個組合各一筆。
    """
    from app.services.dhcp_reservations import Reservation

    out: list[Any] = []
    for r in rows:
        if not isinstance(r, dict) or _truthy(r.get("ignore")):
            continue
        macs = [m.strip() for m in str(r.get("hwaddr") or "").split(",") if m.strip()]
        if not macs and not str(r.get("client_id") or "").strip():
            continue
        ips: list[str] = []
        for x in str(r.get("ip") or "").split(","):
            try:
                ips.append(str(ipaddress.ip_address(x.strip())))
            except ValueError:
                continue
        name = str(r.get("host") or "").split(",")[0].strip() or None
        descr = str(r.get("descr") or "").strip() or None
        for ip in ips:
            for mac in macs or [None]:
                out.append(Reservation(ip=ip, mac=mac, hostname=name, description=descr))
    return out


def _parse_legacy_static_maps(xml_text: str) -> list[Any]:
    """config.xml 的 `<dhcpd><介面><staticmap>` → 固定分配。

    **沒有 `<ipaddr>` 的項目要略過**：那是「認得這張網卡」的靜態對映（可套用不同選項），
    並沒有保留任何位址。實機上就有這種資料，全收會憑空多出一批沒有 IP 的固定分配。
    """
    import xml.etree.ElementTree as ET

    from defusedxml.ElementTree import fromstring as _safe_xml_fromstring

    from app.services.dhcp_reservations import Reservation

    try:
        root = _safe_xml_fromstring(xml_text)
    except ET.ParseError as exc:
        raise OPNsenseError(f"config.xml parse error: {exc}") from exc
    out: list[Any] = []
    dhcpd = root.find("dhcpd")
    if dhcpd is None:
        return out

    def _t(node: Any, tag: str) -> str | None:
        el = node.find(tag)
        return (el.text or "").strip() or None if el is not None else None

    for iface in list(dhcpd):
        # 跟發放範圍同一條規則：介面沒啟用 DHCP，它的固定分配不會生效（使用者 2026-10-13：「停用的不要抓」）
        en = iface.find("enable")
        if en is None or (en.text or "1").strip().lower() in ("0", "false", "no"):
            continue
        for sm in iface.findall("staticmap"):
            ip = _t(sm, "ipaddr")
            if not ip:
                continue
            out.append(Reservation(ip=ip, mac=_t(sm, "mac"),
                                   hostname=_t(sm, "hostname"),
                                   description=_t(sm, "descr")))
    return out


async def _download_config_xml(fw: OPNsenseFirewall) -> str:
    """下載 config.xml（legacy NAT 與 ISC 固定分配共用）。"""
    url = f"{fw.api_url.rstrip('/')}/api/core/backup/download/this"
    key, secret = _decrypt_creds(fw)
    try:
        resp = await safe_request(
            "GET", url, headers=_basic_auth_header(key, secret),
            timeout=30.0, verify=fw.verify_tls,
        )
    except (UnsafeOutboundURL, httpx.HTTPError) as exc:
        raise OPNsenseError(f"legacy config download: {exc}") from exc
    if resp.status_code != 200 or "<opnsense>" not in resp.text:
        raise OPNsenseError(
            f"legacy config download: HTTP {resp.status_code}, len={len(resp.text)}")
    return resp.text


async def sync_dhcp_leases(
    session: AsyncSession, fw: OPNsenseFirewall,
) -> dict[str, int]:
    """拉 OPNsense DHCP leases（多路 try：Kea v4/v6 → ISC v4/v6 → dnsmasq）。

    OPNsense 內建 ISC 已被官方標停，新版改用 Kea；社群也有人用 dnsmasq。
    """
    # (path, kind) — 依序試；每個成功的都會 merge 進來
    sources = [
        # Kea: 24.7+ 提供 leases4/leases6
        ("/api/kea/leases4/search", "kea4"),
        ("/api/kea/leases6/search", "kea6"),
        # ISC dhcpd (legacy)
        ("/api/dhcpv4/leases/searchLease", "isc4"),
        ("/api/dhcpv6/leases/searchLease", "isc6"),
        # dnsmasq plugin
        ("/api/dnsmasq/leases/search", "dnsmasq"),
    ]

    seen = matched = 0
    used_sources: list[str] = []
    errors: list[str] = []
    scope_ids = list(fw.scope_subnet_ids) if fw.scope_subnet_ids else None
    # 開了自動建立才去查候選子網路（沒開就省一次查詢）
    create_in = await addable_subnets(session, scope_ids) if fw.auto_create_ips else None
    before_created = 0
    hn_run = HostnameRun(session, source="opnsense", origin=f"opnsense:{fw.id}",
                         peers=await enabled_peers(session, OPNsenseFirewall))
    lease_run = LeaseRun(session, source_type="opnsense", source_id=fw.id)
    batch = SightingBatch(session, source="opnsense", subnet_ids=scope_ids, lease_run=lease_run,
                          create_in=create_in, hn_run=hn_run)

    for path, kind in sources:
        try:
            data = await _api_get(fw, path)
        except OPNsenseError as exc:
            # 404 / endpoint not found 是正常 (那台沒裝該 plugin)，記下但不擋
            if "404" not in str(exc):
                errors.append(f"{path}: {str(exc)[:80]}")
            continue
        rows = (data or {}).get("rows") or (data or {}).get("leases") or []
        if not rows:
            continue
        used_sources.append(kind)
        for r in rows:
            ip = (r.get("address") or r.get("ip") or "").strip()
            mac = (r.get("hwaddr") or r.get("mac") or "").strip() or None
            host = (
                r.get("hostname") or r.get("client-hostname") or r.get("client_hostname")
                or ""
            ).strip() or None
            if not ip:
                continue
            # 明確過期／被拒絕的不算（Kea 用數字：1 拒絕、2 過期回收；ISC 用文字）
            if lease_inactive(r, kea=kind.startswith("kea")):
                continue
            seen += 1
            batch.add(ip, evidence="lease:opnsense", mac=mac, hostname=host)
    # 整批寫（以前每筆租約各查 4、5 次；見 services/fw_sightings.py）
    for found, existed in await batch.flush():
        if found:
            matched += 1
            if not existed:
                before_created += 1

    # 主機名稱：每支租約端點都讀成功（404＝沒裝那個 plugin，不算失敗）才清掉不再出現的
    hn = await hn_run.finish(complete=not errors)
    if hn["breaker"]:
        errors.append(f"hostname cleanup skipped: {hn['breaker']}")

    # 租約旗標：同樣只在每支端點都讀成功時清掉這台不再發的（逐來源，不會清到別台的）
    lr = await lease_run.finish(complete=not errors)
    if lr["breaker"]:
        errors.append(f"lease cleanup skipped: {lr['breaker']}")

    out: dict[str, int] = {"seen": seen, "matched": matched}
    # 對不到的筆數要說出來：原本完全靜默，客戶只能自己讀原始碼才知道資料被丟掉
    out["skipped_no_ipam_record"] = seen - matched
    if before_created:
        out["created"] = before_created
    if used_sources:
        out["sources"] = ",".join(used_sources)  # type: ignore[assignment]
    if errors:
        out["endpoint_errors"] = errors  # type: ignore[assignment]
    return out


async def sync_arp_table(
    session: AsyncSession, fw: OPNsenseFirewall,
) -> dict[str, int]:
    """拉 OPNsense ARP table。

    Endpoint: GET /api/diagnostics/interface/searchArp（OPNsense ≥ 22）；
    舊版可能是 /api/diagnostics/interface/getArp。
    """
    try:
        data = await _api_get(fw, "/api/diagnostics/interface/searchArp")
    except OPNsenseError:
        data = await _api_get(fw, "/api/diagnostics/interface/getArp")
    rows = data.get("rows") or data if isinstance(data, list) else data.get("rows") or []
    if isinstance(data, list):
        rows = data
    seen = 0
    scope_ids = list(fw.scope_subnet_ids) if fw.scope_subnet_ids else None
    batch = SightingBatch(session, source="opnsense", subnet_ids=scope_ids)
    # 每一筆帶 `expires`＝剩餘秒數，從 max_age 往下數（FreeBSD 預設 1200 秒，
    # 實機兩台都是 1200）。**用整批的最大值當 max_age**，站台調過 net.link.ether.inet.max_age
    # 也還是對得上；抓不到就退回 1200。
    max_age = 1200.0
    for r in rows:
        try:
            max_age = max(max_age, float(r.get("expires")))
        except (TypeError, ValueError):
            continue
    for r in rows:
        ip = (r.get("ip") or "").strip()
        mac = (r.get("mac") or "").strip() or None
        if not ip:
            continue
        seen += 1
        # 靜態／永久項目不會因為機器關機而消失 → 不能拿來宣稱上線
        perm = str(r.get("permanent") or r.get("type") or "").strip().lower() in (
            "1", "true", "yes", "permanent", "static")
        # 已過期但還列在表上的條目：那是「曾經看過」，不是「現在還在」
        if str(r.get("expired") or "").strip().lower() in ("1", "true", "yes"):
            perm = True
        # 條目自己說了它是什麼時候被更新的 —— 用那個時間，不要一律蓋「現在」
        when = arp_seen_svc.seen_from_remaining(r.get("expires"), max_age)
        batch.add(ip, evidence="arp:opnsense", mac=mac, permanent=perm, seen_at=when)
    matched = sum(1 for found, _e in await batch.flush() if found)
    return {"seen": seen, "matched": matched}


async def _fetch_legacy_nat_rules(fw: OPNsenseFirewall) -> list[dict[str, Any]]:
    """OPNsense 的 legacy NAT (Firewall: NAT: Port Forward) 沒 REST API；
    只能下載 config.xml 直接 parse <nat><rule>。

    回傳 dict 列表，欄位對齊 new-API（uuid / description / protocol /
    target / target_port / destination_port / interface）。
    """


    return _parse_legacy_nat_xml(await _download_config_xml(fw))


def _truthy(v: Any) -> bool:
    """把 API 回來的布林值正規化。

    OPNsense 依端點不同會回 bool / "0" / "1" / {"selected": 1} 等形式。直接 bool()
    會把字串 "0" 當成 True（非空字串皆為真），整批規則因此被標成停用。
    """
    if isinstance(v, bool):
        return v
    if v is None:
        return False
    if isinstance(v, (int, float)):
        return v != 0
    if isinstance(v, dict):   # {"0": {"value": "...", "selected": 1}} 這類
        return any(_truthy(x.get("selected")) for x in v.values() if isinstance(x, dict))
    return str(v).strip().lower() not in ("", "0", "false", "no", "off")


def _xml_flag(node: Any, tag: str) -> bool:
    """OPNsense config.xml 的布林欄位，兩種寫法都要吃。

    - 舊式「存在即為真」：`<disabled/>`（元素不存在＝False）
    - 新式明寫值：`<disabled>0</disabled>` / `<disabled>1</disabled>`

    只判斷元素在不在的話，新式寫法的 `0` 也會被當成 True —— 實機上整份 NAT 規則
    因此全被標成停用，NAT 頁面全灰，「找出對外開放的規則」也會靜靜地回 0 筆。
    """
    if node is None:
        return False
    el = node.find(tag)
    if el is None:
        return False
    text = (el.text or "").strip().lower()
    if text == "":
        return True   # 舊式：元素存在、沒有值 → 為真
    return text not in ("0", "false", "no", "off")


def _parse_legacy_nat_xml(xml_text: str) -> list[dict[str, Any]]:
    """把 config.xml 的 <nat><rule> 解析成與 new-API 對齊的 dict 列表。

    抽成純函式是為了測得到 —— 這段的布林判斷曾經整批解錯，而網路那層擋著看不出來。
    """
    import xml.etree.ElementTree as ET

    from defusedxml.ElementTree import fromstring as _safe_xml_fromstring

    try:
        root = _safe_xml_fromstring(xml_text)
    except ET.ParseError as exc:
        raise OPNsenseError(f"config.xml parse error: {exc}") from exc

    out: list[dict[str, Any]] = []
    nat_node = root.find("nat")
    if nat_node is None:
        return out

    def _text(n: ET.Element | None) -> str | None:
        if n is None:
            return None
        t = (n.text or "").strip()
        return t or None

    for idx, rule in enumerate(nat_node.findall("rule")):
        # 不再跳過 disabled rule —— 改用 disabled 欄位呈現（legacy 把 disabled 當 element 存在）
        rule_id = _text(rule.find("associated-rule-id")) or f"legacy-{idx}"
        dest = rule.find("destination")
        src = rule.find("source")
        out.append({
            "uuid": rule_id,
            "description": _text(rule.find("descr")),
            "protocol": _text(rule.find("protocol")) or "any",
            "ipprotocol": _text(rule.find("ipprotocol")),
            "target": _text(rule.find("target")),
            "target_port": _text(rule.find("local-port")),
            "destination_port": _text(dest.find("port")) if dest is not None else None,
            "destination_net": (_text(dest.find("network")) or _text(dest.find("address"))
                                if dest is not None else None),
            "destination_not": _xml_flag(dest, "not"),
            "source_port": _text(src.find("port")) if src is not None else None,
            "source_net": (_text(src.find("network")) or _text(src.find("address"))
                           if src is not None else None),
            "source_not": _xml_flag(src, "not"),
            "interface": _text(rule.find("interface")),
            "disabled": _xml_flag(rule, "disabled"),
            "nordr": _xml_flag(rule, "nordr"),
            "log": _xml_flag(rule, "log"),
            "category": _text(rule.find("category")),
            "natreflection": _text(rule.find("natreflection")),
            "poolopts": _text(rule.find("poolopts")),
            "filter_rule": _text(rule.find("associated-rule-id")),
            "_legacy": True,
        })
    return out


def _flat_nat_fields(r: dict[str, Any]) -> dict[str, Any]:
    """新版 API 的巢狀欄位是用點串起來的（`destination.port`、`source.network`）、內部埠叫 `local-port`；
    換成 legacy XML 與 1:1、Outbound NAT 共用的底線名稱。原本就有底線名稱的不動。"""
    out = dict(r)
    for side in ("source", "destination"):
        for new, old in (("network", "net"), ("port", "port"), ("not", "not")):
            if (v := r.get(f"{side}.{new}")) not in (None, ""):
                out.setdefault(f"{side}_{old}", v)
    if r.get("local-port") not in (None, ""):
        out.setdefault("target_port", r["local-port"])
    return out


async def sync_nat_rules(
    session: AsyncSession, fw: OPNsenseFirewall,
) -> dict[str, int]:
    """從 OPNsense 拉 NAT 規則進 jt-ipam nat_translations 表。

    優先用 core REST API（一條條 endpoint 試）：
      - /api/firewall/d_nat/searchRule        — Port Forward (新 Automation 引擎；舊版 OPNsense 404)
      - /api/firewall/one_to_one/searchRule   — 1:1 NAT
      - /api/firewall/source_nat/searchRule   — Outbound NAT

    對舊版 OPNsense / 仍在 legacy Firewall: NAT: Port Forward 的環境，
    legacy 沒 REST API，改下載 config.xml parse `<nat><rule>` 補上 port_forward。

    `source_origin = "opnsense:<fw_id>"`、`external_id = OPNsense rule uuid 或
    legacy associated-rule-id` 為唯一鍵。
    OPNsense 端被刪的 rule → jt-ipam 這邊也刪（鏡像）。
    """
    import ipaddress as _ip

    from app.models.address import IPAddress
    from app.models.nat import NATTranslation

    origin = f"opnsense:{fw.id}"

    # 此防火牆對應的 device：NAT 規則的 dst_ip 沒掛 device 時，fallback 用防火牆本身的
    # device，讓「裝置」欄位至少指到這條規則所在的防火牆。
    # 解析順序：API host IP 對到的 IPAddress.device → 名為該 IP 的 device → 名為防火牆名稱的 device。
    from urllib.parse import urlsplit

    from app.models.device import Device

    _fw_host = (urlsplit(fw.api_url).hostname or "").strip()
    fw_device_id = None
    if _fw_host:
        fw_device_id = (
            await session.execute(
                select(IPAddress.device_id)
                .where(func.host(IPAddress.ip) == _fw_host, IPAddress.device_id.isnot(None))
                .limit(1)
            )
        ).scalar_one_or_none()
        if not fw_device_id:
            fw_device_id = (
                await session.execute(
                    select(Device.id).where(func.lower(Device.name) == _fw_host.lower()).limit(1)
                )
            ).scalar_one_or_none()
    if not fw_device_id:
        fw_device_id = (
            await session.execute(
                select(Device.id).where(func.lower(Device.name) == fw.name.lower()).limit(1)
            )
        ).scalar_one_or_none()

    endpoints = [
        ("/api/firewall/d_nat/searchRule", "port_forward"),
        ("/api/firewall/one_to_one/searchRule", "one_to_one"),
        ("/api/firewall/source_nat/searchRule", "many_to_one"),
    ]

    # ── 關聯範圍（NAT 對應）：多台防火牆共用 RFC1918 子網時，限定此防火牆的
    #    NAT 規則只對應到範圍內子網的 IP。allowed_subnet_ids 為空 → 沿用全域比對。
    from app.models.subnet import Subnet

    allowed_subnet_ids: set[uuid.UUID] = set()
    if fw.scope_subnet_ids:
        allowed_subnet_ids.update(fw.scope_subnet_ids)
    if fw.iface_subnet_map:
        for _sid in fw.iface_subnet_map.values():
            try:
                allowed_subnet_ids.add(uuid.UUID(str(_sid)))
            except (ValueError, AttributeError, TypeError):
                continue
    _derived_conds = []
    if fw.scope_location_id is not None:
        _derived_conds.append(Subnet.location_id == fw.scope_location_id)
    if fw.scope_customer_id is not None:
        _derived_conds.append(Subnet.customer_id == fw.scope_customer_id)
    if _derived_conds:
        derived = (
            await session.execute(
                select(Subnet.id).where(or_(*_derived_conds))
            )
        ).scalars().all()
        allowed_subnet_ids.update(derived)
    scoped = len(allowed_subnet_ids) > 0

    # IP 文字 → jt-ipam ip uuid 的小 cache
    _ip_cache: dict[str, str | None] = {}

    async def _resolve_ip_id(ip_text: str | None) -> str | None:
        if not ip_text:
            return None
        s = ip_text.strip()
        # 排除 alias / 字串（"wanip", "allowlist_xxx"）
        try:
            addr = _ip.ip_address(s)
        except ValueError:
            return None
        key = str(addr)
        if key in _ip_cache:
            return _ip_cache[key]
        if scoped:
            # 限定範圍內子網：找不到就回 None，不退回全域（這正是 scope 的目的）
            stmt = (
                select(IPAddress.id).where(
                    func.host(IPAddress.ip) == key,
                    in_values(IPAddress.subnet_id, allowed_subnet_ids),
                ).limit(1)
            )
        else:
            stmt = select(IPAddress.id).where(func.host(IPAddress.ip) == key).limit(1)
        row = (await session.execute(stmt)).scalar_one_or_none()
        _ip_cache[key] = str(row) if row else None
        return _ip_cache[key]

    nat_ifmap = await _iface_name_map(fw)   # opt2→WAN2 等介面顯示名
    seen_uuids: set[str] = set()
    inserted = updated = 0
    errors: list[str] = []
    legacy_fallback_used = False

    def _port(v) -> int | None:  # type: ignore[no-untyped-def]
        try:
            n = int(str(v).strip())
            return n if 1 <= n <= 65535 else None
        except (TypeError, ValueError):
            return None

    async def _upsert(r: dict[str, Any], default_type: str) -> None:
        nonlocal inserted, updated
        ruuid = (r.get("uuid") or "").strip()
        if not ruuid:
            return
        seen_uuids.add(ruuid)
        r = _flat_nat_fields(r)

        proto = (r.get("protocol") or "any").strip().lower()
        if proto not in ("tcp", "udp", "any", "icmp", "esp", "gre", "tcp/udp"):
            proto = "any"

        def _is_ipish(s: object) -> bool:
            s = str(s or "")
            return bool(s) and any(c.isdigit() for c in s) and ("." in s or ":" in s)

        ipv = (r.get("ipprotocol") or "inet").strip().lower()
        if ipv not in ("inet", "inet6"):
            ipv = "inet"
        # 來源 / 目的 / 埠：非數字 / 非 IP 的值 → 視為 alias 名稱（可連到 alias 內容）
        sp_raw = r.get("destination_port") if default_type == "port_forward" else r.get("source_port")
        dp_raw = r.get("target_port")
        src_net = r.get("source_net")
        dst_net = r.get("destination_net")
        tgt = r.get("target")
        ext = dst_net if default_type == "port_forward" else None
        if default_type == "one_to_one":
            # 1:1 沒有 target：external 是對外位址，source_net 是內部主機
            ext, tgt, src_net = r.get("external"), tgt or src_net, None
        extra = {
            "ext_address": single_address(ext),
            # 不能用 bool()：API 有時回字串 "0"/"1"，而 bool("0") 是 True ——
            # 整批規則會被標成停用（legacy XML 那條路徑就是這樣壞掉的）
            # Port forward（d_nat）的欄位叫 disabled；Outbound NAT／1:1 的模型用 enabled（OPNsense 原始碼）
            "disabled": _truthy(r.get("disabled")) or ("enabled" in r and not _truthy(r.get("enabled"))),
            "no_rdr": _truthy(r.get("nordr")),
            "ip_version": ipv,
            "src_not": _truthy(r.get("source_not")),
            "dst_not": _truthy(r.get("destination_not")),
            "log": _truthy(r.get("log")),
            "category": (str(r.get("category"))[:128] if r.get("category") else None),
            "nat_reflection": (str(r.get("natreflection"))[:16] if r.get("natreflection") else None),
            "pool_options": (str(r.get("poolopts"))[:32] if r.get("poolopts") else None),
            "filter_rule": (str(r.get("filter_rule"))[:128] if r.get("filter_rule") else None),
            "src_port_alias": (str(sp_raw)[:64] if sp_raw and _port(sp_raw) is None else None),
            "dst_port_alias": (str(dp_raw)[:64] if dp_raw and _port(dp_raw) is None else None),
            "src_alias": (str(src_net)[:64] if src_net and not _is_ipish(src_net) and str(src_net).lower() != "any" else None),
            "dst_alias": (str(dst_net)[:64] if dst_net and not _is_ipish(dst_net) and str(dst_net).lower() != "any" else None),
            "redirect_alias": (str(tgt)[:64] if tgt and not _is_ipish(tgt) else None),
        }

        name = (
            r.get("description") or r.get("descr")
            or f"opnsense-{default_type}-{ruuid[:8]}"
        )

        # port 對應：對 port_forward —
        #   src_port = 外部 port (destination.port / destination_port)
        #   dst_port = 內部 port (target_port / local-port)
        # searchRule 各版本 key 名不一：redirect 目的埠可能叫 target_port / local_port / local-port
        ext_port_raw = r.get("destination_port") or r.get("dstport") or r.get("dst_port")
        redir_port_raw = (r.get("target_port") or r.get("local_port")
                          or r.get("local-port") or r.get("localport"))
        src_port = _port(r.get("source_port") or r.get("srcport") or ext_port_raw)
        dst_port = _port(redir_port_raw or ext_port_raw)
        if default_type == "port_forward":
            src_port = _port(ext_port_raw)
            dst_port = _port(redir_port_raw)
            # 反向代理等「外部=內部」port-forward，legacy config 有時只存 local-port；
            # 外部埠沒抓到時退用 redirect 埠，來源埠才不會空白。
            if src_port is None and dst_port is not None:
                src_port = dst_port

        # 目的 IP（port_forward 的 target = 內部 IP）
        dst_ip_id = await _resolve_ip_id(single_address(tgt))

        # 從 dst_ip 反查 owner device（IPAddress.device_id）；沒有就 fallback 到防火牆 device
        device_id = None
        if dst_ip_id:
            device_id = (
                await session.execute(
                    select(IPAddress.device_id).where(IPAddress.id == dst_ip_id)
                )
            ).scalar_one_or_none()
        if not device_id:
            device_id = fw_device_id

        existing = (
            await session.execute(
                select(NATTranslation).where(
                    NATTranslation.source_origin == origin,
                    NATTranslation.external_id == ruuid,
                )
            )
        ).scalar_one_or_none()

        if existing is None:
            obj = NATTranslation(
                name=name[:200],
                type=default_type,
                protocol=proto,
                src_port=src_port,
                dst_port=dst_port,
                src_interface=_resolve_iface(r.get("interface"), nat_ifmap),
                dst_ip_id=dst_ip_id,
                device_id=device_id,
                description=(r.get("description") or r.get("descr") or None),
                source_origin=origin,
                external_id=ruuid,
                **extra,
            )
            session.add(obj)
            inserted += 1
        else:
            existing.name = name[:200]
            existing.type = default_type
            existing.protocol = proto
            existing.src_port = src_port
            existing.dst_port = dst_port
            existing.src_interface = _resolve_iface(r.get("interface"), nat_ifmap)
            existing.dst_ip_id = dst_ip_id  # type: ignore[assignment]
            existing.device_id = device_id
            existing.description = r.get("description") or r.get("descr") or None
            for _k, _v in extra.items():
                setattr(existing, _k, _v)
            updated += 1

    # 有任何一類規則沒讀到（連線失敗、逾時、legacy 退路也失敗），這一輪就不刪 ——
    # 以前照刪：連不上時整台的 NAT 全部被清空、同步卻顯示成功（2026-09-26 稽核）。
    # 404＝這台沒有那支 API（功能不存在），不算沒讀到。
    incomplete = False
    for path, default_type in endpoints:
        try:
            data = await _api_post(fw, path, {"current": 1, "rowCount": -1})
        except OPNsenseError as exc:
            msg = str(exc)
            errors.append(f"{path}: {msg[:80]}")
            if "404" not in msg:
                incomplete = True
            # d_nat 404 → 用 legacy XML fallback 補 port_forward
            if default_type == "port_forward" and "404" in msg:
                try:
                    legacy_rules = await _fetch_legacy_nat_rules(fw)
                    legacy_fallback_used = True
                    for r in legacy_rules:
                        await _upsert(r, "port_forward")
                except OPNsenseError as exc2:
                    errors.append(f"legacy fallback: {str(exc2)[:80]}")
                    incomplete = True
            continue
        for r in (data or {}).get("rows") or []:
            await _upsert(r, default_type)

    # 刪掉已不存在的（鏡像同步）——只在每一類都讀到時
    removed = 0
    all_for_fw = (
        await session.execute(
            select(NATTranslation).where(NATTranslation.source_origin == origin)
        )
    ).scalars().all()
    for obj in all_for_fw:
        if not incomplete and obj.external_id not in seen_uuids:
            await session.delete(obj)
            removed += 1

    out: dict[str, int] = {
        "seen": len(seen_uuids),
        "inserted": inserted,
        "updated": updated,
        "removed": removed,
    }
    if legacy_fallback_used:
        out["legacy_xml_fallback"] = 1
    if errors:
        out["endpoint_errors"] = errors  # type: ignore[assignment]
    if incomplete:
        # 讓整批同步的 last_error 看得到（sync_all_for_firewall 依 "error" 彙整）
        out["error"] = "部分 NAT 規則讀取失敗，這一輪不刪除任何 NAT：" + "；".join(errors)  # type: ignore[assignment]
    return out


async def sync_filter_rules(
    session: AsyncSession, fw: OPNsenseFirewall,
) -> dict[str, int]:
    """拉 OPNsense filter rules（防火牆規則）。

    Endpoint: POST /api/firewall/filter/searchRule（OPNsense ≥ 22.7 firewall plugin）。
    回傳每條 rule 的關鍵欄位 + 原始 raw 存 jsonb。對既有 rule 用 (firewall_id, uuid)
    upsert，沒在這次回傳的 rule 視為被刪 → 從 jt-ipam 那邊清掉（保持鏡像一致）。
    """
    from datetime import UTC
    from datetime import datetime as dt

    from app.models.firewall_rule import OPNsenseRule

    try:
        data = await _api_post(fw, "/api/firewall/filter/searchRule",
                                {"current": 1, "rowCount": -1})
    except OPNsenseError:
        # 老版本端點可能在 firewall_filter 而非 filter；先 fallback 試
        try:
            data = await _api_get(fw, "/api/firewall/filter/get")
        except OPNsenseError as exc:
            return {"seen": 0, "inserted": 0, "updated": 0, "removed": 0,
                    "error": str(exc)[:120]}  # type: ignore[dict-item]

    rows: list[dict[str, Any]] = []
    if isinstance(data, dict):
        rows = data.get("rows") or []
        # /filter/get 那個型態是巢狀 {filter: {rules: {rule: {<uuid>: {...}}}}}（多一層 rule），盡量解
        if not rows and isinstance(data.get("filter"), dict):
            rule_obj = data["filter"].get("rules") or {}
            if isinstance(rule_obj, dict) and isinstance(rule_obj.get("rule"), dict):
                rule_obj = rule_obj["rule"]
            if isinstance(rule_obj, dict):
                rows = [{"uuid": uid, **v} for uid, v in rule_obj.items()
                        if isinstance(v, dict)]

    # 升級中的防火牆會回不完整或形狀不對的資料（使用者 10-22：一台 OPNsense 升級時 20 條規則被當成刪除、
    # 多出一條 uuid="rule" 的空白規則，九分鐘後又全部加回來）。有任何一列 uuid 不像 UUID、
    # 或從有規則變成零條，就當作這一輪沒讀完整：不新增、不刪除，只回報錯誤。
    bad = [r for r in rows if not isinstance(r, dict) or not _UUID_RE.match(str(r.get("uuid") or "").strip())]
    if bad:
        return {"seen": len(rows), "inserted": 0, "updated": 0, "removed": 0,
                "error": f"規則清單格式不符（{len(bad)} 列沒有有效的 uuid），可能正在升級，這一輪不更新規則"}  # type: ignore[dict-item]
    if not rows:
        had = (await session.execute(
            select(OPNsenseRule.id).where(OPNsenseRule.firewall_id == fw.id).limit(1))).first()
        if had is not None:
            return {"seen": 0, "inserted": 0, "updated": 0, "removed": 0,
                    "error": "防火牆回傳零條規則，可能正在升級或重新載入，這一輪不刪除規則"}  # type: ignore[dict-item]

    now = dt.now(UTC)
    seen_uuids: set[str] = set()
    inserted = updated = 0
    ifmap = await _iface_name_map(fw)   # opt2→WAN2、wgX→友善名

    for r in rows:
        ruuid = (r.get("uuid") or "").strip()
        if not ruuid:
            continue
        seen_uuids.add(ruuid)

        # OPNsense 回傳的欄位可能是 "1"/"0" 字串、或 {"value": "..."} 結構
        def _v(field: str, r: Any = r) -> str | None:   # r=r：綁定當前迴圈值（B023）
            x = r.get(field)
            if isinstance(x, dict):
                # selected 結構：{"key": {"value": "...", "selected": 1}, ...} 取 selected=1 的 key
                for k, vv in x.items():
                    if isinstance(vv, dict) and vv.get("selected"):
                        return str(k)
                return None
            if x in (None, ""):
                return None
            return str(x)

        enabled_raw = r.get("enabled")
        enabled = enabled_raw in (1, "1", True, "yes")

        existing = (
            await session.execute(
                select(OPNsenseRule).where(
                    OPNsenseRule.firewall_id == fw.id,
                    OPNsenseRule.legacy_uuid == ruuid,
                )
            )
        ).scalar_one_or_none()

        if existing is None:
            obj = OPNsenseRule(
                firewall_id=fw.id,
                legacy_uuid=ruuid,
                enabled=enabled,
                sequence=_int_or_none(r.get("sequence")),
                action=_v("action"),
                interface=_resolve_iface(_v("interface"), ifmap),
                direction=_v("direction"),
                protocol=_v("protocol") or _v("ipprotocol"),
                source_net=_v("source_net") or _v("from") or _v("src"),
                source_port=_v("source_port") or _v("srcport"),
                destination_net=_v("destination_net") or _v("to") or _v("dst"),
                destination_port=_v("destination_port") or _v("dstport"),
                description=_v("description") or _v("descr"),
                raw=r,
                last_synced_at=now,
            )
            session.add(obj)
            inserted += 1
        else:
            existing.enabled = enabled
            existing.sequence = _int_or_none(r.get("sequence"))
            existing.action = _v("action")
            existing.interface = _resolve_iface(_v("interface"), ifmap)
            existing.direction = _v("direction")
            existing.protocol = _v("protocol") or _v("ipprotocol")
            existing.source_net = _v("source_net") or _v("from") or _v("src")
            existing.source_port = _v("source_port") or _v("srcport")
            existing.destination_net = _v("destination_net") or _v("to") or _v("dst")
            existing.destination_port = _v("destination_port") or _v("dstport")
            existing.description = _v("description") or _v("descr")
            existing.raw = r
            existing.last_synced_at = now
            updated += 1

    # 清掉這次沒回傳的（已從 OPNsense 移除）
    removed = 0
    existing_all = (
        await session.execute(
            select(OPNsenseRule).where(OPNsenseRule.firewall_id == fw.id)
        )
    ).scalars().all()
    for obj in existing_all:
        if obj.legacy_uuid not in seen_uuids:
            await session.delete(obj)
            removed += 1

    return {"seen": len(rows), "inserted": inserted, "updated": updated, "removed": removed}


#: 規則識別碼：一般規則是標準 UUID；系統自動規則（is_automatic）是 32 位十六進位、沒有連字號
#: （10-23 正式站台：只認 UUID 的話這些合法的列會被當成格式錯誤，整批規則同步每輪失敗）
_UUID_RE = re.compile(r"^(?:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}|[0-9a-fA-F]{32})$")


def _int_or_none(v: Any) -> int | None:
    if v in (None, ""):
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


async def sync_openvpn_sessions(
    session: AsyncSession, fw: OPNsenseFirewall,
) -> dict[str, int]:
    """拉 OpenVPN 目前連線 session。

    Endpoint: GET /api/openvpn/service/searchSessions（OPNsense ≥ 23）
    每 session 通常有 `virtual_addr`（tunnel IP）跟 `real_address`。
    """
    try:
        data = await _api_get(fw, "/api/openvpn/service/searchSessions")
    except OPNsenseError:
        return {"seen": 0, "matched": 0, "error": "endpoint not available"}  # type: ignore[dict-item]
    rows = data.get("rows") or []
    seen = 0
    batch = SightingBatch(session, source="opnsense")
    for r in rows:
        # 用 virtual_addr 對到 jt-ipam IPAddress（tunnel 內的 IP）
        ip = (r.get("virtual_addr") or r.get("vpn_ip") or "").strip()
        if not ip:
            continue
        seen += 1
        batch.add(ip, evidence="vpn:opnsense")
    matched = sum(1 for found, _e in await batch.flush() if found)
    return {"seen": seen, "matched": matched}


async def _resolve_fw_device_id(session: AsyncSession, fw: OPNsenseFirewall):  # type: ignore[no-untyped-def]
    """防火牆對應的 jt-ipam device（共用規則見 services/vpn_pairing.resolve_device_for）。"""
    from app.services.vpn_pairing import resolve_device_for
    return await resolve_device_for(session, api_url=fw.api_url, name=fw.name)


async def sync_vpn_tunnels(
    session: AsyncSession, fw: OPNsenseFirewall,
) -> dict[str, Any]:
    """從 OPNsense 拉 site-to-site VPN（WireGuard / IPsec）進 vpn_tunnels。

    a 端 = 此防火牆的 device；b 端為外部站點（b_device_id 留空，b_endpoint = 對端位址），
    拓樸圖會以「遠端站點」節點呈現。以 name 首碼 `<fw.name>/` 為唯一鍵做鏡像同步。
    """
    from urllib.parse import urlsplit

    from app.models.physical import VPNTunnel

    fw_dev = await _resolve_fw_device_id(session, fw)
    host = urlsplit(fw.api_url).hostname or None
    origin = f"opnsense:{fw.id}"
    seen: set[str] = set()
    inserted = updated = 0

    def _on(v) -> bool:  # type: ignore[no-untyped-def]
        return str(v).lower() in ("1", "true", "yes", "on")

    async def _upsert(label: str, vtype: str, b_endpoint: str | None, status: str, desc: str,
                      local_pk: str | None = None, peer_pk: str | None = None) -> None:
        nonlocal inserted, updated
        full = f"{fw.name}/{label}"[:128]
        seen.add(full)
        obj = (await session.execute(
            select(VPNTunnel).where(VPNTunnel.name == full)
        )).scalar_one_or_none()
        if obj is None:
            session.add(VPNTunnel(
                name=full, type=vtype, status=status, a_device_id=fw_dev, source_origin=origin,
                a_endpoint=host, b_endpoint=b_endpoint or None, description=desc or None,
                local_public_key=local_pk or None, peer_public_key=peer_pk or None,
            ))
            inserted += 1
        else:
            obj.type, obj.status = vtype, status
            obj.source_origin = origin
            obj.a_device_id, obj.a_endpoint = fw_dev, host
            obj.b_endpoint, obj.description = (b_endpoint or None), (desc or None)
            obj.local_public_key = local_pk or None
            obj.peer_public_key = peer_pk or None
            updated += 1

    def _pk(d: dict[str, Any]) -> str:  # 容錯不同欄位命名
        for k in ("pubkey", "publickey", "public_key", "pubKey"):
            v = (d.get(k) or "").strip()
            if v:
                return v
        return ""

    # 哪一類通道這一輪有完整讀到：只刪讀到的那一類裡沒出現的（404＝沒裝那個外掛，算讀到、沒有通道）。
    # 以前讀取失敗被吞掉後照刪：連不上就清空，拓樸圖上的 VPN 連線跟著消失（2026-09-26 稽核）
    read_ok = {"wg": True, "ipsec": True}
    # ── WireGuard：先抓本地 server（instance）公鑰，client = 對端 peer ──
    try:
        # 本地 instance 公鑰；單一 server 時直接當 local_public_key，
        # 多 server 時用 peers(含 client uuid) 對應到正確的 server。
        servers: list[dict[str, Any]] = []
        try:
            sdata = await _api_get(fw, "/api/wireguard/server/searchServer")
            servers = list(sdata.get("rows") or [])
        except OPNsenseError:
            servers = []
        local_pks = [_pk(s) for s in servers if _pk(s)]
        single_local_pk = local_pks[0] if len(local_pks) == 1 else None

        def _server_pk_for_client(client_uuid: str) -> str | None:
            if single_local_pk:
                return single_local_pk
            for s in servers:
                peers = s.get("peers") or s.get("clients") or ""
                if client_uuid and client_uuid in str(peers):
                    return _pk(s) or None
            return single_local_pk

        data = await _api_get(fw, "/api/wireguard/client/searchClient")
        for r in (data.get("rows") or []):
            nm = (r.get("name") or str(r.get("uuid", ""))[:8]).strip()
            remote = (r.get("serveraddress") or r.get("endpoint") or "").strip()
            allowed = (r.get("tunneladdress") or "").strip()
            peer_pk = _pk(r)                                   # 對端公鑰
            local_pk = _server_pk_for_client(str(r.get("uuid", "")))  # 本地公鑰
            await _upsert(f"wg/{nm}", "wireguard", remote,
                          "active" if _on(r.get("enabled")) else "offline",
                          f"allowed-ips: {allowed}" if allowed else "",
                          local_pk=local_pk, peer_pk=peer_pk)
    except OPNsenseError as exc:
        if "404" not in str(exc):
            read_ok["wg"] = False

    # ── IPsec connections（swanctl 新版 API）──
    try:
        data = await _api_post(fw, "/api/ipsec/connections/search_connection",
                               {"current": 1, "rowCount": -1})
        for r in (data.get("rows") or []):
            nm = (r.get("description") or r.get("name") or str(r.get("uuid", ""))[:8]).strip()
            remote = (r.get("remote_addrs") or r.get("remote_addr") or "").strip()
            await _upsert(f"ipsec/{nm}", "ipsec_ikev2", remote,
                          "active" if _on(r.get("enabled")) else "offline", "")
    except OPNsenseError as exc:
        if "404" not in str(exc):
            read_ok["ipsec"] = False

    # 鏡像刪除：此防火牆建立的（名稱 `防火牆/wg/…`、`防火牆/ipsec/…`）、這次沒看到的，
    # 而且那一類這一輪有讀到。只比對自己建立的兩種前綴 —— 以前用 `LIKE 防火牆/%`，
    # 會連使用者手動建立、名字剛好以防火牆名開頭的通道一起刪（萬用字元也沒跳脫）
    # 歸屬看 source_origin（防火牆改名後，舊名字的通道也是這台的）；兩類都讀到才能整批比對，
    # 只讀到一類時只動那一類目前名稱的前綴
    removed = 0
    if all(read_ok.values()):
        mine = [VPNTunnel.source_origin == origin]
    else:
        mine = [VPNTunnel.source_origin == origin,
                or_(*[VPNTunnel.name.startswith(f"{fw.name}/{k}/", autoescape=True)
                      for k, ok in read_ok.items() if ok] or [false()])]
    for o in (await session.execute(select(VPNTunnel).where(*mine))).scalars().all():
        if o.name not in seen:
            await session.delete(o)
            removed += 1

    await session.flush()
    paired = await link_wireguard_peers(session)
    paired += await link_ipsec_peers(session)
    out: dict[str, Any] = {"seen": len(seen), "inserted": inserted, "updated": updated,
                           "removed": removed, "paired": paired}
    failed = [k for k, ok in read_ok.items() if not ok]
    if failed:
        out["error"] = f"VPN 讀取失敗（{', '.join(failed)}），這一類通道這一輪不刪除"
    return out


# 配對規則搬到 services/vpn_pairing（各廠牌共用）；保留名稱給既有呼叫端
from app.services.vpn_pairing import link_ipsec_peers, link_wireguard_peers  # noqa: E402


def _opn_selected(v: Any) -> str:
    """OPNsense get-view 的 select 欄位 → 取被選中的 key（逗號分隔）；純量原樣回字串。"""
    if isinstance(v, dict):
        sel = [k for k, o in v.items()
               if isinstance(o, dict) and str(o.get("selected")) in ("1", "true", "True")]
        return ",".join(sel)
    return "" if v is None else str(v)


def _opn_members(content: Any) -> list[str]:
    """OPNsense alias content → 成員字串列表。"""
    if isinstance(content, dict):
        sel = [k for k, o in content.items()
               if isinstance(o, dict) and str(o.get("selected")) in ("1", "true", "True")]
        return sel or list(content.keys())
    if isinstance(content, str):
        return [x.strip() for x in content.replace(",", "\n").split("\n") if x.strip()]
    if isinstance(content, list):
        return [str(x) for x in content]
    return []


async def sync_aliases(session: AsyncSession, fw: OPNsenseFirewall) -> dict[str, Any]:
    """把 OPNsense 上的 alias 定義拉回 jt-ipam（唯讀檢視用）。"""
    from app.models.firewall import OPNsenseSyncedAlias

    aliases = await list_aliases(fw)
    now = datetime.now(UTC)
    existing = {
        a.name: a for a in (await session.execute(
            select(OPNsenseSyncedAlias).where(OPNsenseSyncedAlias.firewall_id == fw.id)
        )).scalars().all()
    }
    seen: set[str] = set()
    for a in aliases:
        raw_name = a.get("name")
        name = raw_name if isinstance(raw_name, str) and raw_name else _opn_selected(raw_name)
        if not name:
            continue
        seen.add(name)
        desc = a.get("description")
        desc = desc if isinstance(desc, str) else _opn_selected(desc)
        en_raw = a.get("enabled")
        en = _opn_selected(en_raw) if isinstance(en_raw, dict) else str(en_raw if en_raw is not None else "1")
        members = _opn_members(a.get("content"))
        row = existing.get(name)
        if row is None:
            row = OPNsenseSyncedAlias(firewall_id=fw.id, name=name)
            session.add(row)
        row.alias_type = (_opn_selected(a.get("type")) or None)
        row.description = desc or None
        row.enabled = en in ("1", "true", "True")
        row.content = members
        row.member_count = len(members)
        row.opn_uuid = str(a.get("uuid")) if a.get("uuid") else None
        row.last_synced_at = now
    for name, row in existing.items():
        if name not in seen:
            await session.delete(row)
    return {"count": len(seen)}


# pf 規則文字解析（給 Graylog DSV）：label "<rid>"、alias 引用 <name:count>、action、interface
# rid（filterlog 的 rule label）有兩種格式：32 碼 md5（純 hex）與 UUID（含「-」）。
# 舊樣式 [0-9A-Za-z]+ 不含「-」→ UUID label 整條比對失敗、規則被整個漏掉（只剩 md5 那幾條）。
# 直接抓引號內全部內容（label 內容即 filterlog 的 rid），md5／UUID／自訂 label 都涵蓋。
_RL_LABEL = re.compile(r'label "([^"]+)"')
_RL_ALIAS = re.compile(r"<([^>:\s]+)(?::\d+)?>")
_RL_ACTION = re.compile(r"^@\d+\s+(\w+)")
_RL_IFACE = re.compile(r"\bon\s+!?\s*([A-Za-z0-9_.]+)")


def _parse_pf_rule_labels(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """pf_statistics/rules → {label: {action, interface, alias_names[]}}；只收有引用 alias 的規則。

    規則文字是 dict 的 key（例：'@55 pass in log quick on pppoe0 inet proto tcp from
    <jasontools:1> to (pppoe0:1) port = 39443 ... label "7df315ceb66d..."'）。
    """
    out: dict[str, dict[str, Any]] = {}
    for _grp, rules in (data.get("rules") or {}).items():
        if not isinstance(rules, dict):
            continue
        for txt in rules:
            m = _RL_LABEL.search(txt)
            if not m:
                continue
            aliases = [a for a in _RL_ALIAS.findall(txt) if a != "self"]
            if not aliases:
                continue
            ent = out.setdefault(m.group(1), {"action": None, "interface": None, "alias_names": []})
            am = _RL_ACTION.search(txt)
            if am and not ent["action"]:
                ent["action"] = am.group(1)
            fm = _RL_IFACE.search(txt)
            if fm and not ent["interface"]:
                ent["interface"] = fm.group(1)
            for a in aliases:
                if a not in ent["alias_names"]:
                    ent["alias_names"].append(a)
    return out


async def sync_rule_labels(session: AsyncSession, fw: OPNsenseFirewall) -> dict[str, Any]:
    """抓 pf_statistics 規則、解析 label→alias，upsert 進 opnsense_rule_labels（Graylog DSV 用）。"""
    from app.models.firewall import OPNsenseRuleLabel

    data = await _api_get(fw, "/api/diagnostics/firewall/pf_statistics/rules", timeout=20.0)
    parsed = _parse_pf_rule_labels(data if isinstance(data, dict) else {})
    now = datetime.now(UTC)
    existing = {
        r.label: r for r in (await session.execute(
            select(OPNsenseRuleLabel).where(OPNsenseRuleLabel.firewall_id == fw.id)
        )).scalars().all()
    }
    seen: set[str] = set()
    for label, e in parsed.items():
        seen.add(label)
        row = existing.get(label)
        if row is None:
            row = OPNsenseRuleLabel(firewall_id=fw.id, label=label)
            session.add(row)
        row.action = e["action"]
        row.interface = e["interface"]
        row.alias_names = e["alias_names"]
        row.last_seen_at = now
    for label, row in existing.items():
        if label not in seen:
            await session.delete(row)
    return {"count": len(seen)}


async def sync_interface_ips(session: AsyncSession, fw: OPNsenseFirewall) -> dict[str, Any]:
    """這台防火牆自己啟用中的介面位址＝上線證據 iface:opnsense（多 LAN 的閘道常不回 ping；services/iface_evidence）。"""
    from app.services import iface_evidence
    data = await _api_get(fw, "/api/interfaces/overview/export")
    scope = list(fw.scope_subnet_ids) if fw.scope_subnet_ids else None
    return await iface_evidence.stamp(session, "iface:opnsense", iface_evidence.opnsense_addrs(data), scope_ids=scope,
                                      instance=(fw.id, fw.name),
                                      ifaces=iface_evidence.iface_names("opnsense", data))


async def sync_all_for_firewall(
    session: AsyncSession, fw: OPNsenseFirewall,
) -> list[dict[str, Any]]:
    rows = (
        await session.execute(
            select(OPNsenseAliasMapping).where(OPNsenseAliasMapping.firewall_id == fw.id)
        )
    ).scalars().all()
    out: list[dict[str, Any]] = []
    for m in rows:
        try:
            out.append(await sync_mapping(session, m))
        except OPNsenseError as exc:
            out.append({
                "alias": m.alias_name, "error": str(exc), "direction": m.direction,
            })

    # 擴展同步（DHCP / ARP / OpenVPN）— 各自獨立 try，失敗只記錄不中斷
    if fw.sync_dhcp:
        try:
            out.append({"task": "dhcp", **(await sync_dhcp_leases(session, fw))})
        except OPNsenseError as exc:
            out.append({"task": "dhcp", "error": str(exc)})
    if fw.sync_arp:
        try:
            out.append({"task": "arp", **(await sync_arp_table(session, fw))})
        except OPNsenseError as exc:
            out.append({"task": "arp", "error": str(exc)})
    if fw.sync_openvpn:
        try:
            out.append({"task": "openvpn", **(await sync_openvpn_sessions(session, fw))})
        except OPNsenseError as exc:
            out.append({"task": "openvpn", "error": str(exc)})
    if fw.sync_rules:
        try:
            out.append({"task": "rules", **(await sync_filter_rules(session, fw))})
            # 規則異動偵測：跟上一份快照 diff，變了就通知（sync 完才看得到完整清單）
            from app.services.fw_review import run_sentinel
            await run_sentinel(session, source_type="opnsense", instance=fw)
        except OPNsenseError as exc:
            out.append({"task": "rules", "error": str(exc)})
    if fw.sync_nat:
        try:
            out.append({"task": "nat", **(await sync_nat_rules(session, fw))})
        except OPNsenseError as exc:
            out.append({"task": "nat", "error": str(exc)})
    # alias 定義（唯讀檢視）；sync_aliases 開關或 expose_dsv（alias DSV 需要 alias 內容）控制
    if fw.sync_aliases or fw.expose_dsv:
        try:
            out.append({"task": "aliases", **(await sync_aliases(session, fw))})
        except OPNsenseError as exc:
            out.append({"task": "aliases", "error": str(exc)})
    # pf 規則 label→alias（Graylog DSV 用）；expose_dsv 開才抓；失敗只記錄
    if fw.expose_dsv:
        try:
            out.append({"task": "rule_labels", **(await sync_rule_labels(session, fw))})
        except OPNsenseError as exc:
            out.append({"task": "rule_labels", "error": str(exc)})
    # DHCP 發放範圍（Kea pools，多段都抓）；失敗只記錄
    try:
        out.append({"task": "dhcp_ranges", **(await sync_dhcp_ranges(session, fw))})
    except OPNsenseError as exc:
        out.append({"task": "dhcp_ranges", "error": str(exc)})
    # DHCP 固定分配（Kea reservation ／ ISC staticmap）；失敗只記錄
    try:
        out.append({"task": "dhcp_reservations",
                    "count": await sync_dhcp_reservations(session, fw)})
    except OPNsenseError as exc:
        out.append({"task": "dhcp_reservations", "error": str(exc)})
    # VPN（site-to-site WireGuard / IPsec）一律嘗試；外掛 / API 不存在會被容錯吞掉
    try:
        out.append({"task": "vpn", **(await sync_vpn_tunnels(session, fw))})
    except OPNsenseError as exc:
        out.append({"task": "vpn", "error": str(exc)})

    # 自己的介面位址（多 LAN 的閘道）：舊版沒有這支 API 也不算失敗，只記日誌
    try:
        out.append({"task": "interface_ips", **(await sync_interface_ips(session, fw))})
    except OPNsenseError as exc:
        logging.getLogger(__name__).warning("opnsense %s interface ips: %s", fw.name, exc)

    fw.last_sync_at = datetime.now(UTC)
    # 部分失敗要留下痕跡：以前一律設回 None，連不上時每個區段都失敗、畫面卻顯示成功，
    # 健康告警也永遠不會響（2026-09-26 稽核）。格式比照 FortiGate
    failed = [(o.get("task"), o.get("error")) for o in out if o.get("error")]
    fw.last_error = ("部分區段失敗：" + "；".join(f"{t}: {str(e)[:160]}" for t, e in failed)
                     if failed else None)
    return out
