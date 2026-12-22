"""公開 DNS（Cloudflare）的設定問題：異常偵測的 `public_dns` 類別。

只讀已同步的紀錄與最近一輪外部 DNS 的結果，不連任何外部服務。每一項都是算得出來的事實：

- `internal_address`：公開的 A／AAAA 是內部位址，等於把內部網段告訴所有人，外面也連不到
- `origin_exposed`：同一個來源站，有的名稱經過代理、有的沒有。查沒有代理的那個就拿到來源站位址，代理形同虛設。
  一個來源站一列（同一個位址上的名稱常常十幾個）
- `dangling_cname`：CNAME 指到公開 DNS 以外的名稱，而外面每一台都回答那個名稱不存在（NXDOMAIN）。代管服務退租之後
  名稱還留著，別人註冊到那個目標就接管了這個名稱。看不出來的不列：經過代理的名稱永遠查得到 Cloudflare 的位址；
  目標存在、只是沒有位址（NODATA）的不是懸空；`_acme-challenge`、`_domainkey` 這類本來就沒有位址
- `mail_no_spf`／`mail_no_dmarc`／`spf_permissive`：有 MX 的網域缺少寄件驗證，或 SPF 放行所有人。子網域的 DMARC 沿用
  組織網域的，組織網域沒有同步進來時不下結論
- `tunnel_*`／`cloudflared_old`：Cloudflare Tunnel 的狀況（`_tunnels`，2026-12-23）。要 token 讀得到 Tunnel 才會有
- `access_*`／`tunnel_admin_open`：Cloudflare Access 沒有擋到該擋的（`_access`）。要讀得到 Access 才會有
- `origin_plaintext`／`tls_off`／`edge_cert_*`：網域在 Cloudflare 邊緣的加密與憑證（`_edge_tls`）。要讀得到那兩項才會有
- `origin_open`：名稱都經過代理，防火牆卻對所有來源開放同一個來源站（`_origin_open`）

`id` 是給通知去重用的穩定識別碼（services/anomaly._item_fingerprint）。
"""
from __future__ import annotations

import re
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.sqlin import in_values
from app.services.public_dns import (
    PublicName,
    PublicRecord,
    build_names,
    is_internal_address,
    public_records,
)

_KINDS: dict[str, str] = {
    "internal_address": "公開 DNS 上的位址是內部位址：外面連不到，還把內部網段告訴所有人",
    "origin_exposed": "這些名稱沒有經過代理，查得到來源站位址；同一個來源站的其他名稱有經過代理",
    "dangling_cname": "CNAME 指向的名稱在外面已經不存在；目標如果可以被別人註冊，這個名稱就會被接管",
    "mail_no_spf": "這個網域收信，但沒有 SPF 紀錄：任何人都可以冒用它寄信",
    "mail_no_dmarc": "這個網域收信，但沒有 DMARC 紀錄：收件端不知道驗證失敗的信要怎麼處理",
    "spf_permissive": "SPF 以 +all 結尾：等於允許任何主機用這個網域寄信",
    "tunnel_missing": "這個名稱指向的 Tunnel 已經不存在，外面會看到錯誤頁",
    "tunnel_down": "Tunnel 沒有任何 cloudflared 連線：經過它發布的服務全部連不到",
    "tunnel_no_rule": "名稱指到這條 Tunnel，但 Tunnel 沒有設定要送到哪個服務，外面會看到錯誤頁",
    "tunnel_foreign": "這條 Tunnel 有一個 cloudflared 從我方不認得的公網位址連線：可能是沒登記的線路，也可能是 Tunnel 的金鑰外流",
    "cloudflared_old": "cloudflared 的版本超過一年，Cloudflare 不再支援",
    "tunnel_admin_open": "遠端管理用的服務經過 Tunnel 發布，而且不用先登入 Cloudflare Access",
    "access_bypass": "這個 Access 應用程式對所有人略過登入，等於沒有保護",
    "access_everyone": "這個 Access 應用程式允許所有人：只要收得到驗證信，誰都進得去",
    "access_not_proxied": "這個名稱有 Access 應用程式，但沒有經過 Cloudflare 代理：連線不會經過 Access，登入擋不到任何人",
    "origin_plaintext": "網域預設的加密模式讓 Cloudflare 到來源站是明文，訪客看到的卻是 https。個別名稱用 Configuration Rules 改過的不在此限",
    "tls_off": "網域預設的加密模式是關閉：訪客到 Cloudflare 就已經沒有加密。個別名稱用 Configuration Rules 改過的不在此限",
    "edge_cert_expiring": "這些名稱在 Cloudflare 上用的憑證快到期或已經到期，而且沒有更新的可以接替",
    "edge_cert_missing": "Cloudflare 上沒有任何有效憑證涵蓋這些名稱，用 https 連不上",
    "origin_open": "名稱都經過 Cloudflare 代理，但防火牆讓所有來源都連得到來源站：知道位址的人可以繞過 Cloudflare",
}
KINDS: tuple[str, ...] = tuple(_KINDS)
_SPF_ALL = re.compile(r"(?:^|\s)\+?all\s*$", re.I)


def _row(kind: str, *, name: str, zone: str, server: str, type_: str | None = None, value: str | None = None,
         names: list[str] | None = None, key: str = "") -> dict[str, Any]:
    return {"id": f"{kind}:{name}:{key or value or ''}", "kind": kind, "name": name, "type": type_, "value": value,
            "names": names or [], "zone": zone, "server": server,
            "detail": _KINDS[kind], "detail_key": f"anomaly.pdns.{kind}"}


def _txt(value: str) -> str:
    """TXT 的值可能帶引號，超過 255 字會切成好幾段。"""
    v = value.strip()
    return "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', v)) if v.startswith('"') else v


def _internal(records: list[PublicRecord]) -> list[dict[str, Any]]:
    return [_row("internal_address", name=r.name, zone=r.zone, server=r.server, type_=r.type, value=r.value)
            for r in records if r.type in ("A", "AAAA") and is_internal_address(r.value)]


def _origins(names: dict[str, PublicName]) -> list[dict[str, Any]]:
    by_ip: dict[str, tuple[list[PublicName], list[PublicName]]] = {}
    for n in names.values():
        for ip in n.addresses:
            if not is_internal_address(ip):
                by_ip.setdefault(ip, ([], []))[0 if n.proxied else 1].append(n)
    out = []
    for ip, (hidden, bare) in sorted(by_ip.items()):
        if hidden and bare:
            out.append(_row("origin_exposed", name=", ".join(sorted(n.name for n in hidden)[:3]),
                            zone=", ".join(sorted({n.zone for n in bare})), server=", ".join(sorted({n.server for n in bare})),
                            value=ip, names=sorted(n.name for n in bare), key=ip))
            # 識別碼只看位址：多一個名稱不該再通知一次
            out[-1]["id"] = f"origin_exposed:{ip}"
    return out


async def _dangling(session: AsyncSession, names: dict[str, PublicName]) -> list[dict[str, Any]]:
    from app.models.external_dns import ExternalDnsResult
    ext = {n.name: n for n in names.values() if n.external and not n.wildcard and not n.proxied
           and not any(x.startswith("_") for x in n.name.split("."))}
    if not ext:
        return []
    seen: dict[str, set[str]] = {}
    for fqdn, rcode in (await session.execute(
            select(ExternalDnsResult.fqdn, ExternalDnsResult.rcode)
            .where(in_values(ExternalDnsResult.fqdn, ext), ExternalDnsResult.authoritative.is_(False)))).all():
        seen.setdefault(fqdn, set()).add(rcode)
    out = []
    for name, answers in sorted(seen.items()):
        # 每一台都明確回答「不存在」才算；有逾時的不下結論
        if answers == {"NXDOMAIN"}:
            n = ext[name]
            out.append(_row("dangling_cname", name=name, zone=n.zone, server=n.server, type_="CNAME", value=n.external))
    return out


#: 國碼網域底下由註冊局開放註冊的那一層（com.tw、co.uk、or.jp…）
_SECOND_LEVEL = frozenset({"com", "net", "org", "edu", "gov", "mil", "co", "ac", "or", "ne", "go", "gob", "idv", "nom", "ltd", "plc"})


def _org_domain(zone: str) -> str:
    """組織網域（DMARC 往上找的終點）。沒有帶整份 public suffix 清單，只認常見的國碼第二層。"""
    labels = zone.split(".")
    keep = 3 if len(labels) > 2 and len(labels[-1]) == 2 and labels[-2] in _SECOND_LEVEL else 2
    return ".".join(labels[-keep:])


def _mail(records: list[PublicRecord]) -> list[dict[str, Any]]:
    by_name: dict[str, list[PublicRecord]] = {}
    for r in records:
        by_name.setdefault(r.name, []).append(r)
    out = []
    zones = {r.zone for r in records}
    for zone in sorted(zones):
        apex = by_name.get(zone, [])
        # public_records 去掉了結尾的點：不收信的網域（RFC 7505 的「0 .」）只剩優先序
        mx = [r for r in apex if r.type == "MX" and len(r.value.split()) > 1]
        if not mx:
            continue
        spf = [t for r in apex if r.type == "TXT" and (t := _txt(r.value)).lower().startswith("v=spf1")]
        if not spf:
            out.append(_row("mail_no_spf", name=zone, zone=zone, server=mx[0].server))
        elif any(_SPF_ALL.search(t) for t in spf):
            out.append(_row("spf_permissive", name=zone, zone=zone, server=mx[0].server, type_="TXT", value=spf[0][:200]))
        # 子網域沒有自己的 DMARC 時沿用上層網域的
        labels = zone.split(".")
        dmarc = [r for i in range(max(1, len(labels) - 1)) for r in by_name.get("_dmarc." + ".".join(labels[i:]), [])
                 if r.type == "CNAME" or (r.type == "TXT" and _txt(r.value).lower().startswith("v=dmarc1"))]
        # 上層網域在別的地方管、這裡沒有同步：看不到它的 DMARC，不能說沒有
        if not dmarc and (org := _org_domain(zone)) and (org == zone or org in zones):
            out.append(_row("mail_no_dmarc", name=zone, zone=zone, server=mx[0].server))
    return out


def _version_age(version: str | None, today: date) -> int | None:
    """cloudflared 的版本就是發布的年月（2026.11.0）→ 幾個月前。看不懂的回 None。"""
    m = re.match(r"^(20\d\d)\.(\d{1,2})\.", version or "")
    if not m or not 1 <= int(m.group(2)) <= 12:
        return None
    return (today.year - int(m.group(1))) * 12 + today.month - int(m.group(2))


async def _tunnels(session: AsyncSession, names: dict[str, PublicName]) -> list[dict[str, Any]]:
    from app.models.dns import DNSServer
    from app.services.cloudflare import feature_ok
    from app.services.cloudflare_tunnel import load
    pointing = [n for n in names.values() if n.tunnel]
    tunnels = {t.tunnel_id: t for t in await load(session, names=names)}
    if not pointing and not tunnels:
        return []
    # 每個帳號的 tunnel 都讀到了，才能說某一條不存在
    complete = {s.id for s in (await session.execute(select(DNSServer).where(DNSServer.type == "cloudflare"))).scalars()
                if feature_ok(s, "tunnel", whole=True)}
    out: list[dict[str, Any]] = []

    def add(kind: str, name: str, zone: str, server: str, value: str | None, *, key: str, hosts: list[str] | None = None) -> None:
        out.append(_row(kind, name=name, zone=zone, server=server, type_="Tunnel", value=value, names=hosts))
        out[-1]["id"] = f"{kind}:{key}"        # 名稱多一個、狀態文字改了都不該再通知一次

    for n in sorted(pointing, key=lambda x: x.name):
        if n.tunnel not in tunnels and n.records[0].server_id in complete:
            add("tunnel_missing", n.name, n.zone, n.server, n.tunnel, key=n.name)
    today = datetime.now(UTC).date()
    for t in sorted(tunnels.values(), key=lambda x: x.name.lower()):
        hosts = sorted({n.name for n in t.names} | {x.hostname for x in t.services if x.hostname})
        zone = ", ".join(sorted({n.zone for n in t.names}))
        if t.up is False and (hosts or t.routes):
            add("tunnel_down", t.name, zone, t.server, t.status, key=t.tunnel_id, hosts=hosts)
        for n in t.names if t.config_ok else []:
            covered = n.wildcard and any(x.serves and x.hostname and x.hostname.endswith(n.name[1:]) for x in t.services)
            if not covered and not t.serving(n.name):
                add("tunnel_no_rule", n.name, n.zone, t.server, t.name, key=n.name)
        for ip in sorted({c.origin_ip for c in t.connectors if c.foreign and c.origin_ip}):
            add("tunnel_foreign", t.name, zone, t.server, ip, key=f"{t.tunnel_id}:{ip}", hosts=hosts)
        for ver in sorted({c.version for c in t.connectors if c.version and (_version_age(c.version, today) or 0) > 12}):
            add("cloudflared_old", t.name, zone, t.server, ver, key=f"{t.tunnel_id}:{ver}")
    return out


#: 遠端管理的協定與埠：經過 Tunnel 發布時，沒有 Access 就等於放在網際網路上
_ADMIN_SCHEMES = frozenset({"ssh", "rdp", "smb"})
_ADMIN_PORTS = frozenset({22, 23, 445, 3389, 5900, 5901, 5985, 5986, 8006})


async def _access(session: AsyncSession, names: dict[str, PublicName]) -> list[dict[str, Any]]:
    from app.services.cloudflare_access import AccessIndex
    from app.services.cloudflare_tunnel import load, opens
    index = await AccessIndex.load(session)
    out: list[dict[str, Any]] = []
    for t in await load(session, names=names):
        for x in t.services:
            if x.open_to_all and opens(x) and (x.scheme in _ADMIN_SCHEMES or x.port in _ADMIN_PORTS):
                pub = names.get(x.names[0]) if x.names else None
                label = x.names[0] if x.names else x.hostname or t.name
                out.append(_row("tunnel_admin_open", name=label, zone=pub.zone if pub else "", server=t.server,
                                type_="Tunnel", value=x.service, names=sorted(x.names)))
                out[-1]["id"] = f"tunnel_admin_open:{t.tunnel_id}:{label}:{x.path or ''}"
    if not index.apps:
        return out
    weak: dict[str, tuple[str, list[PublicName]]] = {}       # 應用程式的名稱可以重複，用 app_id 分
    ids = {a.app_id: a for a in index.apps}
    for n in sorted(names.values(), key=lambda x: x.name):
        login = index.for_name(n)
        if login is None or login.app is None:
            continue
        if login.kind in ("bypass", "everyone"):
            if login.app_id:
                weak.setdefault(login.app_id, (login.kind, []))[1].append(n)
        elif login.kind == "dns_only" and any(h.partition("/")[0] == n.name for a in index.apps for h in a.hosts):
            # 只看指名這個名稱的應用程式：`*.example.com` 的應用程式遇到刻意不代理的名稱（VPN、郵件）很正常
            out.append(_row("access_not_proxied", name=n.name, zone=n.zone, server=n.server, type_="Access",
                            value=login.app, key="dns"))
    for aid, (kind, hit) in sorted(weak.items(), key=lambda kv: (ids[kv[0]].name, kv[0])):
        out.append(_row(f"access_{kind}", name=ids[aid].name, zone=", ".join(sorted({n.zone for n in hit})),
                        server=ids[aid].server, type_="Access", names=[n.name for n in hit]))
        out[-1]["id"] = f"access_{kind}:{aid}"
    return out


async def _edge_tls(session: AsyncSession, names: dict[str, PublicName]) -> list[dict[str, Any]]:
    from app.services.cloudflare_zone import load
    out: list[dict[str, Any]] = []
    for z in await load(session, names):
        def add(kind: str, value: str | None, hosts: list[str], key: str = "", z: Any = z) -> None:
            out.append(_row(kind, name=z.zone, zone=z.zone, server=z.server, type_="TLS", value=value, names=hosts))
            out[-1]["id"] = f"{kind}:{z.zone}:{key}"
        if z.settings_known and z.ssl_mode == "flexible" and z.origin_names:
            add("origin_plaintext", z.ssl_mode, z.origin_names)
        if z.settings_known and z.ssl_mode == "off" and z.names:
            add("tls_off", z.ssl_mode, z.names)
        if z.expiring:
            day = z.expires_at.date().isoformat() if z.expires_at else None
            add("edge_cert_expiring", day, z.expiring, day or "")
        if z.uncovered:
            add("edge_cert_missing", None, z.uncovered)
    return out


def _anywhere(item: dict[str, Any]) -> bool:
    src = str(item.get("src") or "").strip().lower()
    if not src:
        return item.get("source") == "opnsense"      # OPNsense 的空白就是任意來源；pfSense 沒有給就是不知道
    return src in ("any", "*", "0.0.0.0/0", "::/0") or src.startswith("any=")


async def _origin_open(session: AsyncSession, names: dict[str, PublicName]) -> list[dict[str, Any]]:
    if not any(n.proxied and n.addresses for n in names.values()):
        return []
    from app.services.fw_lookup import attack_surface
    out: dict[str, dict[str, Any]] = {}
    for it in await attack_surface(session, limit=None, nat_limit=None):
        pub = it.get("public_names") or []
        if it.get("via") != "rule" or not pub or not _anywhere(it) or any(p["ambiguous"] or not p["proxied"] for p in pub):
            continue
        ip, port, hosts = it["identity"].get("ip"), str(it.get("port") or ""), sorted(p["name"] for p in pub)
        key = f"origin_open:{it.get('origin')}:{ip}:{port}"
        out[key] = {**_row("origin_open", name=", ".join(hosts[:3]), zone=", ".join(sorted({names[h].zone for h in hosts})),
                           server=str(it.get("firewall") or ""), value=f"{ip}:{port}" if port else str(ip), names=hosts),
                    "id": key}
    return [out[k] for k in sorted(out)]


async def findings(session: AsyncSession) -> list[dict[str, Any]]:
    records = await public_records(session, ("A", "AAAA", "CNAME", "MX", "TXT"))
    names = build_names([r for r in records if r.type in ("A", "AAAA", "CNAME")])
    return [*_internal(records), *_origins(names), *await _dangling(session, names), *_mail(records),
            *await _tunnels(session, names), *await _access(session, names), *await _edge_tls(session, names),
            *await _origin_open(session, names)]
