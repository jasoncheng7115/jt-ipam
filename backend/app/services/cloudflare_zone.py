"""網域在 Cloudflare 邊緣的 TLS：加密模式、最低 TLS 版本、憑證（使用者 2026-12-22）。

需要 `Zone Settings Read` 與 `SSL and Certificates Read`，兩項各自選用。逐項讀取設定（整批讀的端點官方已標為停用），
每個網域四次呼叫，所以每輪只讀 `ZONES_PER_RUN` 個，從最久沒讀的開始。

憑證只看「有沒有名稱用到」：帳號裡過期的舊憑證很常見，沒有名稱靠它就不是問題。
"""
from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.sqlin import in_values
from app.models.cloudflare import CfZoneSecurity
from app.models.dns import DNSServer, DNSZone
from app.services.cloudflare import CloudflareClient, CloudflareError
from app.services.public_dns import PublicName

ZONES_PER_RUN = 60
SETTINGS = ("ssl", "min_tls_version", "always_use_https")
#: 同一項權限連續被拒這麼多個網域，就當成整把 token 都沒有這項，這一輪不再試
GIVE_UP = 3
#: 超過這麼久沒讀到的憑證資料不拿來判斷（權限被拿掉之後，續約了也看不到）
FRESH = timedelta(days=7)
#: 正在換掉或移除，但在到期之前仍然部署在邊緣的憑證：有它就還連得上，也不必催著處理（官方的 certificate pack 狀態）
LEAVING = frozenset({"pending_cleanup", "pending_expiration", "pending_deletion", "deactivating", "deletion_timed_out"})
#: Cloudflare 自動續約在到期前一個月就會做；剩兩週還沒換就是續約失敗
EXPIRING = timedelta(days=14)


def _certs(packs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from app.services.cloudflare_tunnel import _dt, _text
    out = []
    for p in packs:
        status = str(p.get("status") or "").lower()
        if status in ("deleted", "inactive"):
            continue
        certs = [c for c in p.get("certificates") or [] if isinstance(c, dict)] if isinstance(p.get("certificates"), list) else []
        ends = [d for c in certs if (d := _dt(c.get("expires_on")))]
        hosts = p.get("hosts") if isinstance(p.get("hosts"), list) else []
        out.append({"type": _text(p.get("type"), 40), "status": status[:40],
                    "hosts": sorted({str(h).lower().rstrip(".") for h in hosts if h})[:200],
                    "issuer": next((t for c in certs if (t := _text(c.get("issuer"), 100))), None)
                    or _text(p.get("certificate_authority"), 100),
                    # 一組裡有 ECDSA 與 RSA 各一張：先到期的那張到期，就有一部分的人連不上
                    "expires_at": min(ends).isoformat() if ends else None})
    return sorted(out, key=lambda c: (c["status"] != "active", c["expires_at"] or "", c["hosts"]))


async def sync_zones(session: AsyncSession, server: DNSServer, client: CloudflareClient,
                     zones: dict[str, str]) -> dict[str, Any]:
    """`zones`：網域名稱 → Cloudflare 的 zone id。回傳狀況（feature_status["zone_tls"]）。"""
    now = datetime.now(UTC)
    epoch = datetime.min.replace(tzinfo=UTC)
    rows: dict[str, tuple[DNSZone, CfZoneSecurity | None]] = {z.name: (z, s) for z, s in (await session.execute(
        select(DNSZone, CfZoneSecurity).outerjoin(CfZoneSecurity, CfZoneSecurity.zone_id == DNSZone.id)
        .where(DNSZone.server_id == server.id))).all() if z.name in zones}
    order = sorted(rows, key=lambda n: ((s.tried_at if (s := rows[n][1]) else None) or epoch, n))[:ZONES_PER_RUN]
    denied = {"settings": 0, "certs": 0}
    good = {"settings": 0, "certs": 0}
    problems: list[dict[str, Any]] = []
    limited = False

    for name in order:
        zone, sec = rows[name]
        if sec is None:
            sec = CfZoneSecurity(zone_id=zone.id, certs=[])
            session.add(sec)
        base = f"/zones/{zones[name]}"
        for part in ("settings", "certs"):
            if limited or (denied[part] >= GIVE_UP and not good[part]):
                continue
            try:
                if part == "settings":
                    vals = {k: ((await client.get(f"{base}/settings/{k}")).get("result") or {}).get("value") for k in SETTINGS}
                    sec.ssl_mode = str(vals["ssl"] or "").lower()[:32] or None
                    sec.min_tls_version = str(vals["min_tls_version"] or "")[:8] or None
                    https = vals["always_use_https"]
                    sec.always_use_https = None if https is None else str(https).lower() == "on"
                    sec.settings_at = now
                else:
                    sec.certs = _certs(await client.get_all(f"{base}/ssl/certificate_packs", per_page=50,
                                                            params={"status": "all"}))
                    sec.certs_at = now
                good[part] += 1
            except CloudflareError as exc:
                if exc.code == "cloudflare_denied":
                    denied[part] += 1
                else:
                    problems.append({"what": f"{name}: {part}"[:200], "code": exc.code, **exc.params})
                    limited = limited or exc.code == "cloudflare_rate_limited"
        if limited:
            break
        sec.tried_at = now
    await session.flush()
    out: dict[str, Any] = {"ok": bool(good["settings"] or good["certs"]) or not order, "checked_at": now.isoformat(),
                           "settings": bool(good["settings"]), "certs": bool(good["certs"]), "zones": len(rows),
                           "read": len(order), "problems": problems[:20]}
    if any(denied.values()):
        out["denied_zones"] = max(denied.values())
    if not out["ok"]:
        out["code"] = problems[0]["code"] if problems else "cloudflare_denied"
    return out


# ── 解讀 ─────────────────────────────────────────────────────────────

@dataclass
class ZoneTLS:
    zone: str
    server: str
    server_id: Any
    ssl_mode: str | None
    min_tls_version: str | None
    always_use_https: bool | None
    settings_at: datetime | None
    certs_at: datetime | None
    certs: list[dict[str, Any]]
    #: 經過 Cloudflare 的名稱（代理，含 Tunnel）
    names: list[str] = field(default_factory=list)
    #: 其中有來源站的（加密模式只管這些；Tunnel 自己就是加密的）
    origin_names: list[str] = field(default_factory=list)
    #: 沒有任何有效憑證涵蓋的名稱：https 連不上
    uncovered: list[str] = field(default_factory=list)
    #: 名稱實際在用的憑證裡，最早到期的
    expires_at: datetime | None = None
    #: 靠快到期（或已到期）憑證的名稱
    expiring: list[str] = field(default_factory=list)

    @property
    def certs_known(self) -> bool:
        return self.certs_at is not None and datetime.now(UTC) - self.certs_at < FRESH

    @property
    def settings_known(self) -> bool:
        return self.settings_at is not None and datetime.now(UTC) - self.settings_at < FRESH


def _fill(z: ZoneTLS, mine: list[PublicName], now: datetime) -> None:
    from app.services.cloudflare_access import host_match
    from app.services.cloudflare_tunnel import _dt
    z.names = sorted(n.name for n in mine)
    z.origin_names = sorted(n.name for n in mine if not n.tunnel)
    if not z.certs_known:
        return
    live = [(c, _dt(c.get("expires_at"))) for c in z.certs if c.get("status") == "active"]
    leaving = [c for c in z.certs if c.get("status") in LEAVING and ((e := _dt(c.get("expires_at"))) is None or e > now)]
    ends: list[datetime] = []
    for n in mine:
        fit = [e for c, e in live if any(host_match(h, n.name) for h in c.get("hosts") or [])]
        if not fit:
            # 指到代管服務（Pages、R2、別家的 SaaS）的名稱可能由對方出憑證，這裡看不到
            if not n.external and z.ssl_mode != "off" and not any(
                    host_match(h, n.name) for c in leaving for h in c.get("hosts") or []):
                z.uncovered.append(n.name)
            continue
        dated = [e for e in fit if e]
        if len(dated) < len(fit):
            continue                                   # 有一張不知道到期日：不下結論
        end = max(dated)                               # 續約期間新舊並存，看比較晚的
        ends.append(end)
        if end - now < EXPIRING:
            z.expiring.append(n.name)
    z.uncovered.sort()
    z.expiring.sort()
    z.expires_at = min(ends, default=None)


async def load(session: AsyncSession, names: dict[str, PublicName], *,
               zone_ids: set[uuid.UUID] | None = None) -> list[ZoneTLS]:
    """啟用中的 Cloudflare 整合讀到的網域。同一個網域兩個整合都讀到時，留資料比較新的。"""
    by_zone: dict[str, list[PublicName]] = defaultdict(list)
    for n in names.values():
        if n.proxied:
            by_zone[n.zone.lower()].append(n)
    now = datetime.now(UTC)
    out: dict[str, ZoneTLS] = {}
    for s, z, server in (await session.execute(
            select(CfZoneSecurity, DNSZone, DNSServer).join(DNSZone, DNSZone.id == CfZoneSecurity.zone_id)
            .join(DNSServer, DNSServer.id == DNSZone.server_id)
            .where(DNSServer.enabled.is_(True), DNSServer.type == "cloudflare",
                   *([] if zone_ids is None else [in_values(DNSZone.id, zone_ids)]))
            .order_by(DNSZone.name, CfZoneSecurity.tried_at.desc().nulls_last()))).all():
        if z.name in out:
            continue
        t = out[z.name] = ZoneTLS(zone=z.name, server=server.name, server_id=server.id, ssl_mode=s.ssl_mode,
                                  min_tls_version=s.min_tls_version, always_use_https=s.always_use_https,
                                  settings_at=s.settings_at, certs_at=s.certs_at, certs=list(s.certs or []))
        _fill(t, by_zone[z.name.lower()], now)
    return list(out.values())
