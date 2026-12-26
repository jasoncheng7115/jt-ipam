"""轉送節點自己用的端點：下載安裝程式、登記、回報、取憑證、兌換票證、結束連線。

除了下載公開的程式碼與登記（要登記碼），都要帶節點金鑰（X-Relay-Key）。節點只拿得到自己的東西，
而且一次只拿得到一條連線的內容。
"""
from __future__ import annotations

import ipaddress
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import append_audit
from app.core.db import get_session
from app.core.rate_limit import limit_agent, limit_per_ip
from app.core.security import decrypt_secret
from app.core.ui_error import UiError, detail_of, ui_detail
from app.models.certificate import Certificate, CertVersion
from app.models.relay_node import LIVE, RelayNode, RelaySession
from app.schemas.base import StrictModel
from app.services import agent_trust, relay_consoles, relay_program
from app.services import relay_nodes as nodes

router = APIRouter(prefix="/relay-node", tags=["relay-nodes"])
Db = Annotated[AsyncSession, Depends(get_session)]


# ── 公開的程式碼 ──

def _file(raw: bytes, media_type: str) -> Response:
    return Response(raw, media_type=media_type)


@router.get("/installer.sh")
async def download_installer() -> Response:
    return _file(relay_program.INSTALLER.read_bytes(), "text/x-shellscript")


@router.get("/package.tar.gz")
async def download_package() -> Response:
    return _file(relay_program.package(), "application/gzip")


@router.get("/package.sha256")
async def download_manifest() -> Response:
    """檔案包的內容與雜湊；節點先看這份有沒有變，變了才下載檔案包。"""
    return _file(relay_program.MANIFEST.read_bytes(), "text/plain")


@router.get("/package.sha256.sig")
async def download_signature() -> Response:
    return _file(relay_program.SIGNATURE.read_bytes(), "text/plain")


# ── 節點的身分 ──

async def _node(request: Request, session: Db, x_relay_key: Annotated[str | None, Header()] = None) -> RelayNode:
    node = (await session.execute(select(RelayNode).where(
        RelayNode.key_hash == nodes.hash_key(x_relay_key)))).scalar_one_or_none() if x_relay_key else None
    if node is None:
        raise HTTPException(401, detail="invalid relay node key")
    # 兌換分開算：再多人同時開連線，也不能讓節點的回報被擋下來（回報斷了，連線全部會結束）
    await limit_agent("relay-redeem" if request.url.path.endswith("/redeem") else "relay", node.id)
    return node


Node = Annotated[RelayNode, Depends(_node)]


class EnrollIn(StrictModel):
    code: Annotated[str, Field(min_length=16, max_length=128)]
    version: Annotated[str, Field(max_length=32)]
    protocol: int
    hostname: Annotated[str, Field(max_length=255)] = ""


@router.post("/enroll")
async def enroll(payload: EnrollIn, request: Request, session: Db) -> dict[str, Any]:
    """用登記碼換節點金鑰。登記碼只能用一次、30 分鐘內有效；重新登記時原本的金鑰在這一刻失效。"""
    await limit_per_ip(request, name="auth")
    node = (await session.execute(select(RelayNode).where(
        RelayNode.enroll_hash == nodes.hash_key(payload.code)).with_for_update())).scalar_one_or_none()
    if node is None or node.enroll_expires_at is None or node.enroll_expires_at < datetime.now(UTC):
        raise HTTPException(403, detail="the registration code is not valid or has expired")
    key = nodes.new_key()
    again = node.key_hash is not None
    node.key_hash, node.enroll_hash, node.enroll_expires_at = nodes.hash_key(key), None, None
    node.version, node.protocol = payload.version, payload.protocol
    source = request.client.host if request.client else None
    await append_audit(session, actor_user_id=None, actor_ip=source, actor_user_agent=f"relay-node/{node.name}"[:200],
                       object_type="relay_node", object_id=str(node.id), action="enroll",
                       diff={"name": node.name, "hostname": payload.hostname, "replaces_key": again},
                       request_id=getattr(request.state, "request_id", None))
    await session.commit()
    return {"key": key, "name": node.name, "public_url": node.public_url, "tls_source": node.tls_source,
            "protocol": nodes.PROTOCOL}


# ── 回報 ──

class BeatSession(StrictModel):
    id: uuid.UUID
    state: Annotated[str, Field(max_length=16)] = "connecting"
    #: Sunshine：協商結果與播放器回報的統計
    stream: dict[str, Any] | None = None
    stats: dict[str, Any] | None = None


class BeatIn(StrictModel):
    version: Annotated[str, Field(max_length=32)]
    protocol: int
    sessions: Annotated[list[BeatSession], Field(max_length=600)] = []
    #: 元件、憑證與主機狀況；節點每 30 秒或有變化時才帶
    status: dict[str, Any] | None = None


def _clean_status(raw: dict[str, Any]) -> dict[str, Any]:
    """只留認得的欄位：這份內容會原樣存進資料庫、顯示在管理頁。"""
    comp = raw.get("components") if isinstance(raw.get("components"), dict) else {}
    guacd = comp.get("guacd") if isinstance(comp.get("guacd"), dict) else {}
    gateway = comp.get("gateway") if isinstance(comp.get("gateway"), dict) else {}
    protocols = guacd.get("protocols") if isinstance(guacd.get("protocols"), dict) else {}
    system = raw.get("system") if isinstance(raw.get("system"), dict) else {}
    cert: dict[str, Any] = {"problem": str(raw.get("cert_problem") or "")[:200]}
    if isinstance(raw.get("cert_pem"), str) and len(raw["cert_pem"]) < 32_768:
        try:
            cert = nodes.cert_facts(raw["cert_pem"])
        except ValueError as exc:
            cert = {"problem": f"{type(exc).__name__}: {exc}"[:200]}
    return {
        "components": {
            "guacd": {"protocols": {k: bool(protocols.get(k)) for k in ("rdp", "vnc")},
                      "version": str(guacd.get("version") or "")[:64], "problem": str(guacd.get("problem") or "")[:200]},
            "gateway": {"ok": gateway.get("ok") is True, "version": str(gateway.get("version") or "")[:64],
                        "problem": str(gateway.get("problem") or "")[:200]}},
        "cert": cert,
        "system": {"hostname": str(system.get("hostname") or "")[:255], "os": str(system.get("os") or "")[:128],
                   "cpus": _number(system.get("cpus")), "cpu_percent": _number(system.get("cpu_percent")),
                   "memory_percent": _number(system.get("memory_percent"))},
        "at": datetime.now(UTC).isoformat(),
    }


def _number(value: Any) -> float | None:
    return round(float(value), 2) if isinstance(value, (int, float)) and not isinstance(value, bool) \
        and 0 <= value < 1e6 else None


async def _certificate(session: AsyncSession, node: RelayNode) -> CertVersion | None:
    if node.tls_source != "managed" or node.certificate_id is None:
        return None
    return (await session.execute(select(CertVersion).where(
        CertVersion.certificate_id == node.certificate_id, CertVersion.is_current.is_(True)))).scalar_one_or_none()


@router.post("/beat")
async def beat(payload: BeatIn, node: Node, request: Request, session: Db,
               x_agent_tls: Annotated[str | None, Header()] = None) -> dict[str, Any]:
    """節點每 2 秒一次：續租進行中的連線，拿回要結束的與目前的設定。"""
    source = request.client.host if request.client else None
    now = datetime.now(UTC)
    if node.offline_notified_at is not None:
        node.offline_notified_at = None
    node.last_seen_at, node.version, node.protocol = now, payload.version, payload.protocol
    if node.last_source_ip != source:
        node.last_source_ip = source
    if x_agent_tls != node.tls_mode:
        node.tls_mode = await agent_trust.record_tls_mode(
            session, request, object_type="relay_node", object_id=node.id, name=node.name, old=node.tls_mode,
            header=x_agent_tls)
    if payload.status is not None:
        node.status = _clean_status(payload.status)
    stops = await nodes.beat(session, node, {str(s.id): s.model_dump(exclude={"id"}) for s in payload.sessions})
    ver = await _certificate(session, node)
    out = {
        "stop": [asdict(s) for s in stops],
        "config": {"kinds": node.kinds, "max_sessions": node.max_sessions, "tls_source": node.tls_source,
                   "certificate": ver.fingerprint_sha256.lower() if ver else None, "public_url": node.public_url},
    }
    await session.commit()
    return out


@router.get("/certificate")
async def certificate(node: Node, request: Request, session: Db) -> dict[str, Any]:
    """節點要出示的憑證與私鑰（只有指定給這個節點的那一張）。"""
    ver = await _certificate(session, node)
    if ver is None:
        raise HTTPException(404, detail="no certificate is assigned to this relay node")
    cert = await session.get(Certificate, ver.certificate_id)
    key = decrypt_secret(ver.key_enc, ver.key_nonce,
                         aad=f"cert_version:{ver.certificate_id}:{ver.fingerprint_sha256}".encode()).decode()
    await append_audit(session, actor_user_id=None, actor_ip=request.client.host if request.client else None,
                       actor_user_agent=f"relay-node/{node.name}"[:200], object_type="certificate",
                       object_id=str(ver.certificate_id), action="cert_bundle_download",
                       diff={"agent": f"relay node {node.name}", "certificate": cert.name if cert else None,
                             "fingerprint": ver.fingerprint_sha256},
                       request_id=getattr(request.state, "request_id", None))
    await session.commit()
    chain = "\n".join(p.strip() for p in (ver.cert_pem, ver.chain_pem or "") if p.strip()) + "\n"
    return {"fingerprint": ver.fingerprint_sha256.lower(), "chain_pem": chain, "key_pem": key}


# ── 連線 ──

class RedeemIn(StrictModel):
    kind: Annotated[str, Field(max_length=16)]
    ticket: Annotated[str, Field(min_length=16, max_length=128)]
    origin: Annotated[str | None, Field(max_length=300)] = None
    client_ip: Annotated[str | None, Field(max_length=64)] = None
    user_agent: Annotated[str | None, Field(max_length=500)] = None
    #: 瀏覽器的連線設定，**不含使用者打的密碼**
    config: dict[str, Any] = {}

    @field_validator("client_ip")
    @classmethod
    def _address(cls, v: str | None) -> str | None:
        try:
            return str(ipaddress.ip_address((v or "").split("%")[0]))
        except ValueError:
            return None


@router.post("/redeem")
async def redeem(payload: RedeemIn, node: Node, session: Db, response: Response) -> dict[str, Any]:
    """拿瀏覽器給的票證換這一次連線要的內容。票證只能用一次，而且一定要是發給這個節點的。"""
    response.headers["Cache-Control"] = "no-store"
    if payload.kind == "check":
        data = await nodes.take_ticket(node, payload.ticket, "check")
        if data is None or (data.get("origin") and data["origin"] != payload.origin):
            raise HTTPException(403, detail=ui_detail("relay_ticket_invalid", "the ticket is not valid"))
        return {"answer": data["answer"]}
    if not node.enabled or payload.kind not in node.kinds:
        # 發出票證之後才停用的
        raise HTTPException(403, detail=ui_detail(
            "sun_ticket_invalid" if payload.kind == "sunshine" else "relay_ticket_invalid", "this node is disabled"))
    if payload.kind == "sunshine":
        try:
            return await relay_consoles.redeem_sunshine(
                session, node, ticket=payload.ticket, origin=payload.origin, client_ip=payload.client_ip,
                user_agent=payload.user_agent, start=payload.config)
        except UiError as exc:
            await session.rollback()
            raise HTTPException(403, detail=detail_of(exc, "relay_ticket_invalid")) from exc
    if payload.kind not in ("rdp", "vnc"):
        raise HTTPException(422, detail="unknown kind")
    if payload.config.get("password"):
        raise HTTPException(422, detail="passwords must stay on the relay node")
    try:
        _row, out = await relay_consoles.redeem(
            session, node, kind=payload.kind, ticket=payload.ticket, origin=payload.origin,
            client_ip=payload.client_ip, user_agent=payload.user_agent, config=payload.config)
    except UiError as exc:
        await session.rollback()
        raise HTTPException(403, detail=detail_of(exc, "relay_ticket_invalid")) from exc
    await session.commit()
    return out


class EndIn(StrictModel):
    id: uuid.UUID
    reason: Annotated[str, Field(max_length=64)]
    failed: bool = False
    stats: dict[str, Any] | None = None


@router.post("/end")
async def end(payload: EndIn, node: Node, session: Db) -> dict[str, bool]:
    """節點上的一條連線結束了。寫稽核（nodes.close → audit_session）並交還名額；重送沒有影響。"""
    row = (await session.execute(select(RelaySession).where(
        RelaySession.id == payload.id, RelaySession.node_id == node.id, RelaySession.status.in_(LIVE),
    ).with_for_update())).scalar_one_or_none()
    if row is not None:
        given = payload.stats or {}
        stats = {k: given[k] for k in ("bytes_to_browser", "bytes_to_target")
                 if isinstance(given.get(k), int) and 0 <= given[k] < 2**53}
        await nodes.close(session, row, row.stop_reason or payload.reason, failed=payload.failed, stats=stats)
        await session.commit()
    return {"ok": True}
