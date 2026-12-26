"""轉送節點：挑選、票證、連線的租約與檢查清單。

瀏覽器向 jt-ipam 要票證時，這裡看有沒有合適的節點；有的話回應多帶節點的網址，瀏覽器改連那裡。
節點不發票證也不判斷權限，它拿瀏覽器給的票證來兌換，才拿得到要連哪裡、用什麼帳密。

- 節點每 2 秒回報一次所有連線，回應帶要結束的連線：帳號停用、登出、權限收回、管理員按中斷，都靠這個生效
- 節點 15 秒沒有回報就當它不在了，它的連線在這裡結束；節點那邊 15 秒連不到 jt-ipam 也會自己全部結束
- 節點負責的範圍內沒有可用的節點時，照設定由 jt-ipam 自己處理（預設）或拒絕
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import append_audit
from app.core.db import SessionLocal
from app.core.rate_limit import _redis_client
from app.core.sqlin import in_values
from app.core.tickets import take_once
from app.core.ui_error import UiError
from app.models.address import IPAddress
from app.models.relay_node import KINDS, LIVE, RelayNode, RelayNodeScope, RelaySession
from app.models.section import Section
from app.models.subnet import Subnet
from app.models.system_setting import SystemSetting
from app.models.user import User

_log = logging.getLogger(__name__)

log = logging.getLogger("jt_ipam.relay")

#: 節點程式與 jt-ipam 之間的格式版本；不同就不分配連線（節點會自己更新）
PROTOCOL = 1
SEEN_WITHIN = timedelta(seconds=15)
TICKET_TTL = 30
TEST_TTL = 60
ENROLL_FOR = timedelta(minutes=30)
KEEP_HISTORY = timedelta(days=90)
NOTIFY_OFFLINE_AFTER = timedelta(seconds=90)
SETTINGS_KEY = "relay_nodes"
FALLBACKS = ("main", "refuse")


class RelayNodeError(UiError):
    pass


def hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def new_key() -> str:
    return secrets.token_urlsafe(32)


def clean_url(raw: str) -> str:
    """對外網址 → `https://主機[:埠]`；不是的話丟 RelayNodeError。這個值會寫進 CSP，所以格式要嚴格。"""
    try:
        p = urlsplit(raw.strip())
        host, port = p.hostname or "", p.port
    except ValueError:
        host, port, p = "", None, urlsplit("")
    ok = p.scheme == "https" and bool(host) and p.path in ("", "/") and not p.query and not p.fragment \
        and p.username is None and all(c.isascii() and (c.isalnum() or c in ".-:") for c in host)
    if ok and ":" in host:
        try:
            ipaddress.IPv6Address(host)
        except ValueError:
            ok = False
    if not ok:
        raise RelayNodeError("the address must be https://host[:port]", code="relay_node_bad_url")
    shown = f"[{host}]" if ":" in host else host
    return f"https://{shown}" + (f":{port}" if port and port != 443 else "")


def ws_url(node: RelayNode, kind: str) -> str:
    return f"wss://{node.public_url.removeprefix('https://')}/relay/v1/{kind}"


# ── 設定 ──

async def load_fallback(session: AsyncSession) -> str:
    row = await session.get(SystemSetting, SETTINGS_KEY)
    value = row.value.get("fallback") if row is not None and isinstance(row.value, dict) else None
    return value if value in FALLBACKS else "main"


async def save_fallback(session: AsyncSession, value: str, *, user_id: uuid.UUID) -> None:
    row = await session.get(SystemSetting, SETTINGS_KEY)
    if row is None:
        row = SystemSetting(key=SETTINGS_KEY, value={}, updated_by=user_id)
        session.add(row)
    row.value = {**(row.value or {}), "fallback": value}
    row.updated_by = user_id


# ── 節點的狀態 ──

def cert_facts(pem: str) -> dict[str, Any]:
    """節點出示的憑證（第一張）→ 指紋、到期日、名稱、是不是自簽。"""
    cert = x509.load_pem_x509_certificate(pem.encode())
    names: list[str] = []
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        names = [str(n) for n in san.get_values_for_type(x509.DNSName)]
        names += [str(n) for n in san.get_values_for_type(x509.IPAddress)]
    except x509.ExtensionNotFound:
        pass
    return {"fingerprint": cert.fingerprint(hashes.SHA256()).hex(), "not_after": cert.not_valid_after_utc.isoformat(),
            "names": names[:50], "issuer": cert.issuer.rfc4514_string()[:200],
            "self_signed": cert.issuer == cert.subject}


def name_matches(host: str, names: list[str]) -> bool:
    host = host.lower().rstrip(".")
    for raw in names:
        n = raw.lower().rstrip(".")
        if n == host:
            return True
        if n.startswith("*.") and "." in host and host.split(".", 1)[1] == n[2:]:
            return True
    return False


def is_online(node: RelayNode, now: datetime | None = None) -> bool:
    return node.last_seen_at is not None and node.last_seen_at > (now or datetime.now(UTC)) - SEEN_WITHIN


def component_problem(node: RelayNode, kind: str) -> str | None:
    """這種連線要用的元件能不能用；能用回 None，否則回原因。"""
    parts = (node.status or {}).get("components") or {}
    part = parts.get("gateway" if kind == "sunshine" else "guacd") or {}
    if kind == "sunshine":
        return None if part.get("ok") else str(part.get("problem") or "not installed")[:200]
    if (part.get("protocols") or {}).get(kind):
        return None
    return str(part.get("problem") or f"guacd: no {kind}")[:200]


def checklist(node: RelayNode, now: datetime | None = None) -> list[dict[str, Any]]:
    """啟用前要全部通過的項目。`ok` 為假時 `code` 說明原因（前端翻譯 relayNodes.check_<code>）。"""
    now = now or datetime.now(UTC)
    out: list[dict[str, Any]] = []

    def add(key: str, code: str | None, **params: Any) -> None:
        out.append({"key": key, "ok": code is None, "code": code or f"{key}_ok", "params": params})

    add("registered", None if node.key_hash else "not_registered")
    if node.last_seen_at is None:
        add("online", "never_seen")
    else:
        add("online", None if is_online(node, now) else "offline", at=node.last_seen_at.isoformat())
    if node.protocol is None:
        add("version", "version_unknown")
    else:
        add("version", None if node.protocol == PROTOCOL else "version_mismatch", version=node.version or "?")
    for kind in node.kinds:
        problem = component_problem(node, kind) if node.status else "no report yet"
        out.append({"key": f"component_{kind}", "ok": problem is None,
                    "code": "component_ok" if problem is None else "component_missing",
                    "params": {"kind": kind, "reason": problem or ""}})
    out.append({"key": "certificate", **_cert_check(node, now)})
    add("browser", None if node.verified_at and node.verified_url == node.public_url else "not_tested",
        at=node.verified_at.isoformat() if node.verified_at else "")
    return out


def _cert_check(node: RelayNode, now: datetime) -> dict[str, Any]:
    cert = (node.status or {}).get("cert") or {}
    if not cert.get("fingerprint"):
        reason = str(cert.get("problem") or "")[:200]
        return {"ok": False, "code": "cert_missing", "params": {"reason": reason}}
    host = urlsplit(node.public_url).hostname or ""
    not_after = datetime.fromisoformat(cert["not_after"])
    params = {"not_after": cert["not_after"], "host": host, "names": ", ".join(cert.get("names") or [])[:300]}
    if not_after <= now:
        return {"ok": False, "code": "cert_expired", "params": params}
    if not name_matches(host, cert.get("names") or []):
        return {"ok": False, "code": "cert_name", "params": params}
    if cert.get("self_signed"):
        return {"ok": False, "code": "cert_self_signed", "params": params}
    return {"ok": True, "code": "certificate_ok", "params": params}


# ── 挑節點 ──

async def live_counts(session: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not ids:
        return {}
    rows = await session.execute(select(RelaySession.node_id, func.count()).where(
        in_values(RelaySession.node_id, ids), RelaySession.status.in_(LIVE)).group_by(RelaySession.node_id))
    return {i: n for i, n in rows if i is not None}


async def _section_chain(session: AsyncSession, subnet_id: uuid.UUID | None) -> list[uuid.UUID]:
    """這個子網路所在的區段與它上面的每一層。"""
    if subnet_id is None:
        return []
    out: list[uuid.UUID] = []
    cur = await session.scalar(select(Subnet.section_id).where(Subnet.id == subnet_id))
    while cur is not None and cur not in out and len(out) < 50:
        out.append(cur)
        cur = await session.scalar(select(Section.parent_id).where(Section.id == cur))
    return out


async def pick(session: AsyncSession, *, kind: str, ip: IPAddress) -> RelayNode | None:
    """替這次連線挑一個節點；None＝由 jt-ipam 自己處理。

    指定範圍的節點優先於「全部子網路」的，再看優先順序，再選目前用量比例最低的。
    """
    nodes = [n for n in (await session.execute(select(RelayNode).where(
        RelayNode.enabled.is_(True)))).scalars() if kind in n.kinds]
    if not nodes:
        return None
    chain = set(await _section_chain(session, ip.subnet_id))
    scoped: set[uuid.UUID] = set()
    for s in (await session.execute(select(RelayNodeScope).where(
            in_values(RelayNodeScope.node_id, [n.id for n in nodes])))).scalars():
        if (s.object_type == "subnet" and s.object_id == ip.subnet_id) or (
                s.object_type == "section" and s.object_id in chain):
            scoped.add(s.node_id)
    cover = [n for n in nodes if n.all_subnets or n.id in scoped]
    if not cover:
        return None
    now = datetime.now(UTC)
    ready = [n for n in cover if n.key_hash and is_online(n, now) and n.protocol == PROTOCOL
             and component_problem(n, kind) is None]
    live = await live_counts(session, [n.id for n in ready])
    ready = [n for n in ready if live.get(n.id, 0) < n.max_sessions]
    if ready:
        return min(ready, key=lambda n: (n.all_subnets, n.priority, live.get(n.id, 0) / n.max_sessions, n.name))
    if await load_fallback(session) == "refuse":
        raise RelayNodeError("no relay node is available for this address", code="relay_no_node",
                             names=", ".join(sorted(n.name for n in cover))[:200])
    return None


# ── 票證 ──

def _ticket_key(ticket: str) -> str:
    return "relay-node:tk:" + hash_key(ticket)


def _signed(node: RelayNode, kind: str) -> str:
    """票證自己帶驗證碼（鑰匙是兩邊都有的節點金鑰雜湊）：亂填的票證節點當場就能拒絕，不必來問，
    所以沒有登入的人灌不滿節點回報要用的額度。"""
    token = secrets.token_urlsafe(32)
    mac = hmac.new((node.key_hash or "").encode(), f"{kind}:{token}".encode(), hashlib.sha256).digest()[:16]
    return token + base64.urlsafe_b64encode(mac).decode().rstrip("=")


async def issue_ticket(node: RelayNode, *, kind: str, ttl: int = TICKET_TTL, **data: Any) -> str:
    ticket = _signed(node, kind)
    await _redis_client().set(_ticket_key(ticket), json.dumps({"node_id": str(node.id), "kind": kind, **data}), ex=ttl)
    return ticket


async def take_ticket(node: RelayNode, ticket: str, kind: str) -> dict[str, Any] | None:
    """兌換（單次）。不是發給這個節點、或種類不對的票證不會被用掉。"""
    redis, key = _redis_client(), _ticket_key(ticket)

    def mine(raw: bytes | str | None) -> dict[str, Any] | None:
        data = json.loads(raw) if raw else None
        return data if data and data.get("node_id") == str(node.id) and data.get("kind") == kind else None

    if mine(await redis.get(key)) is None:
        return None
    return mine(await take_once(redis, key))


# ── 連線 ──

@dataclass(frozen=True)
class Stop:
    id: str
    reason: str
    #: Sunshine：給播放器看的原因（None＝直接關閉，它會自己重連）與可不可以再接續
    shown: str | None = None
    resumable: bool = False


async def open_session(session: AsyncSession, node: RelayNode, *, kind: str, user: User, ip: IPAddress, address: str,
                       login_session: str | None, client_ip: str | None, detail: dict[str, Any],
                       sunshine_session_id: uuid.UUID | None = None) -> RelaySession:
    """兌換成功後佔一個名額。同時兌換時以節點那一列排隊，不會超過上限。"""
    await session.execute(select(RelayNode.id).where(RelayNode.id == node.id).with_for_update())
    if (await live_counts(session, [node.id])).get(node.id, 0) >= node.max_sessions:
        raise RelayNodeError("the relay node is full", code="relay_node_full", name=node.name)
    now = datetime.now(UTC)
    row = RelaySession(id=uuid.uuid4(), node_id=node.id, node_name=node.name, kind=kind, user_id=user.id,
                       username=user.username, address_id=ip.id, address=address, login_session=login_session,
                       client_ip=(client_ip or "")[:64] or None, status="connecting", started_at=now, last_beat_at=now,
                       detail=detail, sunshine_session_id=sunshine_session_id)
    session.add(row)
    await session.flush()
    return row


async def audit_session(session: AsyncSession, row: RelaySession, action: str, **diff: Any) -> None:
    await append_audit(session, actor_user_id=str(row.user_id) if row.user_id else None, actor_ip=row.client_ip,
                       actor_user_agent=(row.detail or {}).get("user_agent"), object_type="ip",
                       object_id=str(row.address_id) if row.address_id else None, action=f"{row.kind}.{action}",
                       diff={"host": row.address, "relay_node": row.node_name, "relay_session": str(row.id), **diff},
                       request_id=None)


async def close(session: AsyncSession, row: RelaySession, reason: str, *, failed: bool = False,
                stats: dict[str, Any] | None = None) -> None:
    """結束一筆連線並寫稽核。已經結束的不動。"""
    if row.status not in LIVE:
        return
    now = datetime.now(UTC)
    was_active = row.status == "active"
    row.status, row.ended_at, row.reason = ("failed" if failed or not was_active else "closed"), now, reason[:64]
    if stats:
        row.detail = {**(row.detail or {}), "stats": stats}
    if row.kind == "sunshine":
        from app.services.relay_consoles import sunshine_closed
        await sunshine_closed(session, row, reason, failed=failed, stats=stats)
        return
    if was_active:
        began = row.connected_at or row.started_at
        await audit_session(session, row, "session_close", reason=reason,
                            duration_seconds=round((now - began).total_seconds(), 1), **({"stats": stats} if stats else {}))
    else:
        await audit_session(session, row, "session_failed", reason=reason)


async def mark_connected(session: AsyncSession, row: RelaySession) -> None:
    if row.status != "connecting":
        return
    row.status, row.connected_at = "active", datetime.now(UTC)
    if row.kind == "sunshine":                        # 取得 PC 的使用權時就寫過 session_start
        return
    shown = {k: v for k, v in (row.detail or {}).items() if k not in ("user_agent", "stats")}
    await audit_session(session, row, "session_open", **shown)


async def beat(session: AsyncSession, node: RelayNode, reported: dict[str, dict[str, Any]]) -> list[Stop]:
    """節點的定期回報：續租、記下已連上的，回傳要它結束的連線。"""
    from app.core.console_guard import revoked_reason

    now = datetime.now(UTC)
    rows = {str(r.id): r for r in await lock_live(session, node.id)}
    stops = [Stop(i, "lost") for i in reported if i not in rows]
    for i, row in rows.items():
        got = reported.get(i)
        if got is None:
            # 剛兌換、節點這一輪的回報還沒帶到它
            if now - row.last_beat_at > SEEN_WITHIN:
                await close(session, row, "node_lost")
            continue
        row.last_beat_at = now
        if got.get("state") == "active":
            await mark_connected(session, row)
        if row.stop_reason is None:
            row.stop_reason = await revoked_reason(row.kind, row.user_id, row.address_id, row.login_session,
                                                   row.started_at) if row.user_id and row.address_id else "removed"
        if row.kind == "sunshine":
            from app.services.relay_consoles import sunshine_beat
            stop = await sunshine_beat(session, row, got)
            if stop is not None:
                stops.append(stop)
        elif row.stop_reason:
            stops.append(Stop(i, row.stop_reason))
    return stops


async def lock_live(session: AsyncSession, node_id: uuid.UUID) -> list[RelaySession]:
    """鎖住這個節點進行中的連線。

    寫稽核要拿全站一把的鎖，所以要用到的列（含 Sunshine 那一筆）都在寫稽核之前、照同樣的順序鎖好，
    回報、管理員中斷與刪除節點同時發生時才不會互相等。
    """
    rows = list((await session.execute(select(RelaySession).where(
        RelaySession.node_id == node_id, RelaySession.status.in_(LIVE),
    ).order_by(RelaySession.id).with_for_update())).scalars())
    sunshine = [r.sunshine_session_id for r in rows if r.sunshine_session_id]
    if sunshine:
        from app.models.sunshine import SunshineSession
        await session.execute(select(SunshineSession.id).where(
            in_values(SunshineSession.id, sunshine)).order_by(SunshineSession.id).with_for_update())
    return rows


async def stop_all(session: AsyncSession, node_id: uuid.UUID, reason: str) -> int:
    rows = await lock_live(session, node_id)
    for r in rows:
        r.stop_reason = r.stop_reason or reason
    return len(rows)


async def sweep() -> None:
    """節點不見了的收尾、離線通知、過期紀錄。每個行程都跑，靠列鎖不重複。"""
    now = datetime.now(UTC)
    lost = (RelaySession.status.in_(LIVE), RelaySession.last_beat_at < now - SEEN_WITHIN)
    async with SessionLocal() as s:
        ids = (await s.execute(select(RelaySession.id).where(*lost))).scalars().all()
    for i in ids:                                         # 一筆一個交易：有一筆收不掉也不擋住其他的
        try:
            async with SessionLocal() as s:
                row = (await s.execute(select(RelaySession).where(
                    RelaySession.id == i, *lost).with_for_update(skip_locked=True))).scalar_one_or_none()
                if row is not None:
                    await close(s, row, "node_lost")
                    await s.commit()
        except Exception:
            _log.exception("relay session %s could not be closed", i)
    async with SessionLocal() as s:
        for node in (await s.execute(select(RelayNode).where(
                RelayNode.enabled.is_(True), RelayNode.offline_notified_at.is_(None),
                RelayNode.last_seen_at < now - NOTIFY_OFFLINE_AFTER,
        ).with_for_update(skip_locked=True))).scalars():
            node.offline_notified_at = now
            await _notify_offline(s, node)
        await s.commit()


async def prune() -> None:
    async with SessionLocal() as s:
        await s.execute(text("DELETE FROM relay_sessions WHERE started_at < :t"
                             " AND status NOT IN ('connecting', 'active')"), {"t": datetime.now(UTC) - KEEP_HISTORY})
        await s.commit()


async def _notify_offline(session: AsyncSession, node: RelayNode) -> None:
    from app.services.notification import notify_admins_event
    await notify_admins_event(
        session, event="relay_node.offline", severity="warning", title=f"轉送節點「{node.name}」離線",
        body="新的連線會改由其他節點或 jt-ipam 處理。請確認那台主機與網路。",
        title_key="notif.relay_node_offline", body_key="notif.relay_node_offline_body", params={"name": node.name},
        object_type="relay_node", object_id=node.id, link="/relay-nodes")


async def page_origins(session: AsyncSession, *, only: uuid.UUID | None = None) -> list[str]:
    """連線頁的 CSP 要允許的節點網址：啟用中的，或測試頁指定的那一個。wss 與 https 是不同的來源，只給 wss。"""
    cond = RelayNode.id == only if only else RelayNode.enabled.is_(True)
    rows = (await session.execute(select(RelayNode.public_url).where(cond).order_by(RelayNode.public_url))).scalars()
    return ["wss://" + clean_url(u).removeprefix("https://") for u in rows]


__all__ = ["KINDS", "PROTOCOL", "RelayNodeError", "beat", "checklist", "clean_url", "close", "issue_ticket", "pick",
           "sweep", "take_ticket"]
