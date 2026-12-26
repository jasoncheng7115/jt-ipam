"""某個 IP／某台裝置的憑證派送資訊（IP 頁與裝置頁的「憑證派送」一區）。

兩種來源：
- **憑證派送代理**（cert_agents）：裝在這台主機上、定期回來取憑證。比對方式：
  代理對應的裝置＝這台裝置，或代理最後回報的來源位址＝這個 IP。
  來源位址可能是 NAT 之後的位址：代理已經對應到別台裝置、而這個 IP 屬於另一台時，不算這個 IP 的。
- **無代理推送目標**（cert_push_targets）：jt-ipam 連過去推憑證的設備。API 位址或確認位址的主機
  是這個 IP（或這個 IP 的主機名稱）就算。

權限比照各自的清單：代理現況是全域讀取（`/cert-agents/status`），推送目標只有管理員（`/cert-push-targets`）。
"""

from __future__ import annotations

import ipaddress
import uuid
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.cert_push_target import CertPushTarget
from app.models.certificate import CertAgent, Certificate, CertVersion


async def current_versions(session: AsyncSession) -> dict[str, CertVersion]:
    """憑證名稱 → 目前版本（代理回報用的是憑證名稱）。"""
    rows = (await session.execute(
        select(Certificate, CertVersion)
        .join(CertVersion, CertVersion.certificate_id == Certificate.id)
        .where(CertVersion.is_current.is_(True))
    )).all()
    return {cert.name: ver for cert, ver in rows}


def deployments_of(agent: CertAgent, cur: dict[str, CertVersion], now: datetime) -> list[dict[str, Any]]:
    """代理回報的各部署，配上目前版本算出「是否最新／剩幾天」。"""
    deps: list[dict[str, Any]] = []
    for d in (agent.reported or []):
        if not isinstance(d, dict):
            continue
        ver = cur.get(d.get("cert"))
        na = ver.not_after if ver else None
        deps.append({
            "cert": d.get("cert"), "profile": d.get("profile"), "status": d.get("status"),
            "applied_at": d.get("applied_at"), "dry_run": d.get("dry_run"),
            "reported_fingerprint": d.get("fingerprint"),
            "current_fingerprint": ver.fingerprint_sha256 if ver else None,
            "up_to_date": bool(ver and d.get("fingerprint") == ver.fingerprint_sha256),
            "not_before": ver.not_before.isoformat() if ver and ver.not_before else None,
            "not_after": na.isoformat() if na else None,
            "days_remaining": (na - now).days if na else None,
        })
    return deps


def _host_of(value: str | None) -> str | None:
    """網址或 host:port 的主機部分（小寫、去掉結尾的點）；IPv6 的方括號拿掉。"""
    v = (value or "").strip()
    if not v:
        return None
    try:
        host = urlsplit(v if "://" in v else f"//{v}").hostname
    except ValueError:
        return None
    return host.rstrip(".").lower() if host else None


def _norm_ip(value: str) -> str | None:
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return None


async def _agents(session: AsyncSession, *, ip_texts: list[str], device_id: uuid.UUID | None,
                  ip_device: dict[str, uuid.UUID | None]) -> list[tuple[CertAgent, str]]:
    conds = []
    if device_id is not None:
        conds.append(CertAgent.device_id == device_id)
    if ip_texts:
        conds.append(CertAgent.last_source_ip.in_(ip_texts))  # bounded: IPs of one host
    if not conds:
        return []
    rows = (await session.execute(
        select(CertAgent).where(or_(*conds)).order_by(CertAgent.name)  # bounded: agents of one host
    )).scalars().all()
    out: list[tuple[CertAgent, str]] = []
    for a in rows:
        if device_id is not None and a.device_id == device_id:
            out.append((a, "device"))
            continue
        # 只靠來源位址比到：代理已對應到別台裝置、而這個 IP 屬於另一台 → 多半是 NAT 之後的位址，不算
        owner = ip_device.get(a.last_source_ip or "")
        if a.device_id is not None and owner is not None and owner != a.device_id:
            continue
        out.append((a, "source_ip"))
    return out


def _agent_out(a: CertAgent, match: str, cur: dict[str, CertVersion], now: datetime) -> dict[str, Any]:
    return {
        "id": str(a.id), "name": a.name, "enabled": a.enabled, "match": match,
        "device_id": str(a.device_id) if a.device_id else None,
        "last_seen_at": a.last_seen_at.isoformat() if a.last_seen_at else None,
        "last_source_ip": a.last_source_ip, "agent_version": a.agent_version, "tls_mode": a.tls_mode,
        "deployments": deployments_of(a, cur, now),
    }


async def _push_targets(session: AsyncSession, *, ip_texts: list[str], hostnames: list[str]) -> list[dict[str, Any]]:
    want_ips = {x for x in (_norm_ip(t) for t in ip_texts) if x}
    want_names = {h.rstrip(".").lower() for h in hostnames if h}
    if not want_ips and not want_names:
        return []
    out: list[dict[str, Any]] = []
    # 推送目標是管理員一筆一筆設的，數量小：整張讀進來比對主機（網址格式各家不同，SQL 比不準）
    targets = (await session.execute(select(CertPushTarget).order_by(CertPushTarget.name))).scalars().all()
    for t in targets:  # bounded: admin-configured push targets
        fields = []
        for field, val in (("api_url", t.api_url), ("verify_endpoint", t.verify_endpoint)):
            h = _host_of(val)
            if h and ((_norm_ip(h) or "") in want_ips or h in want_names):
                fields.append(field)
        if not fields:
            continue
        cert = await session.get(Certificate, t.certificate_id)
        cur = (await session.execute(select(CertVersion).where(
            CertVersion.certificate_id == t.certificate_id, CertVersion.is_current.is_(True)))).scalar_one_or_none()
        out.append({
            "id": str(t.id), "name": t.name, "kind": t.kind, "enabled": t.enabled, "auto_push": t.auto_push,
            "match": fields, "certificate_name": cert.name if cert else None,
            "last_push_at": t.last_push_at.isoformat() if t.last_push_at else None,
            "last_status": t.last_status,
            "up_to_date": bool(cur and t.last_fingerprint == cur.fingerprint_sha256),
            "not_after": cur.not_after.isoformat() if cur and cur.not_after else None,
        })
    return out


async def for_host(session: AsyncSession, user: Any, *, ip_texts: list[str], device_id: uuid.UUID | None,
                   hostnames: list[str]) -> dict[str, Any] | None:
    """這台主機（一個 IP 或一台裝置的所有 IP）的憑證派送資訊；看不到或什麼都沒有回 None。"""
    from app.services.permission import has_global_read
    agents: list[dict[str, Any]] = []
    targets: list[dict[str, Any]] = []
    if await has_global_read(session, user):
        from app.models.address import IPAddress
        ip_device: dict[str, uuid.UUID | None] = {}
        if ip_texts:
            for ipv, did in (await session.execute(
                select(IPAddress.ip, IPAddress.device_id)
                .where(func.host(IPAddress.ip).in_(ip_texts))  # bounded: IPs of one host
            )).all():
                key = str(ipv).split("/")[0]
                # 重疊網段同一個位址有多筆：取第一筆有掛裝置的（用來擋 NAT 誤認）
                ip_device[key] = ip_device.get(key) or did
        hits = await _agents(session, ip_texts=ip_texts, device_id=device_id, ip_device=ip_device)
        if hits:
            cur = await current_versions(session)
            now = datetime.now(UTC)
            agents = [_agent_out(a, m, cur, now) for a, m in hits]
    if getattr(user, "is_admin", False):
        targets = await _push_targets(session, ip_texts=ip_texts, hostnames=hostnames)
    if not agents and not targets:
        return None
    return {"agents": agents, "push_targets": targets}
