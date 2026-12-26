"""轉送節點的管理（系統管理員）。節點自己用的端點在 relay_node_agent.py。"""
from __future__ import annotations

import hmac
import json
import secrets
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import CurrentUser, require_admin
from app.core.audit import append_audit
from app.core.db import get_session
from app.core.rate_limit import _redis_client
from app.core.sqlin import in_values
from app.core.ui_error import ui_detail
from app.models.certificate import Certificate
from app.models.relay_node import LIVE, RelayNode, RelayNodeScope, RelaySession
from app.models.section import Section
from app.models.subnet import Subnet
from app.schemas.base import StrictModel
from app.services import relay_nodes as nodes

router = APIRouter(prefix="/relay-nodes", tags=["relay-nodes"], dependencies=[Depends(require_admin)])

Kind = Literal["rdp", "vnc", "sunshine"]
Db = Annotated[AsyncSession, Depends(get_session)]


class ScopeItem(StrictModel):
    object_type: Literal["section", "subnet"]
    object_id: uuid.UUID
    #: 只在讀取時有值：區段名稱或子網路的 CIDR（已經刪除的是 None）
    label: str | None = None


class RelayNodeIn(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=128)]
    description: Annotated[str | None, Field(max_length=1024)] = None
    public_url: Annotated[str, Field(min_length=9, max_length=255)]
    kinds: Annotated[list[Kind], Field(min_length=1, max_length=3)] = ["rdp", "vnc", "sunshine"]
    max_sessions: Annotated[int, Field(ge=1, le=500)] = 20
    priority: Annotated[int, Field(ge=0, le=1000)] = 100
    all_subnets: bool = True
    scopes: Annotated[list[ScopeItem], Field(max_length=2000)] = []
    tls_source: Literal["managed", "file", "self_signed"] = "managed"
    certificate_id: uuid.UUID | None = None


class RelayNodePatch(StrictModel):
    name: Annotated[str | None, Field(min_length=1, max_length=128)] = None
    description: Annotated[str | None, Field(max_length=1024)] = None
    public_url: Annotated[str | None, Field(min_length=9, max_length=255)] = None
    kinds: Annotated[list[Kind] | None, Field(min_length=1, max_length=3)] = None
    max_sessions: Annotated[int | None, Field(ge=1, le=500)] = None
    priority: Annotated[int | None, Field(ge=0, le=1000)] = None
    all_subnets: bool | None = None
    scopes: Annotated[list[ScopeItem] | None, Field(max_length=2000)] = None
    tls_source: Literal["managed", "file", "self_signed"] | None = None
    certificate_id: uuid.UUID | None = None
    enabled: bool | None = None


class RelayNodeRead(StrictModel):
    id: uuid.UUID
    name: str
    description: str | None
    public_url: str
    enabled: bool
    kinds: list[str]
    max_sessions: int
    priority: int
    all_subnets: bool
    scopes: list[ScopeItem] = []
    tls_source: str
    certificate_id: uuid.UUID | None
    certificate_name: str | None = None
    registered: bool = False
    enroll_expires_at: datetime | None
    online: bool = False
    version: str | None
    server_version: str | None = None
    tls_mode: str | None
    last_seen_at: datetime | None
    last_source_ip: str | None
    status: dict[str, Any] | None
    verified_at: datetime | None
    active_sessions: int = 0
    checks: list[dict[str, Any]] = []
    created_at: datetime
    updated_at: datetime


class RelayNodeCreated(RelayNodeRead):
    #: 登記碼只在這時候給一次，30 分鐘內有效、只能用一次
    enroll_code: str


class RelayNodesSettings(StrictModel):
    #: 節點負責的範圍內沒有可用的節點時：main 由 jt-ipam 處理、refuse 拒絕連線
    fallback: Literal["main", "refuse"] = "main"


class RelayNodeList(StrictModel):
    items: list[RelayNodeRead]
    settings: RelayNodesSettings


class RelaySessionRead(StrictModel):
    id: uuid.UUID
    node_id: uuid.UUID | None
    node_name: str
    kind: str
    username: str
    address_id: uuid.UUID | None
    address: str
    client_ip: str | None
    status: str
    stop_reason: str | None
    started_at: datetime
    ended_at: datetime | None
    reason: str | None
    stats: dict[str, Any] | None = None


class TestTicket(StrictModel):
    ticket: str
    url: str
    page: str


class TestAnswer(StrictModel):
    answer: Annotated[str, Field(min_length=8, max_length=128)]


async def _audit(session: AsyncSession, request: Request, user: Any, node: RelayNode | None, action: str,
                 diff: dict[str, Any]) -> None:
    await append_audit(session, actor_user_id=str(user.id), actor_ip=request.client.host if request.client else None,
                       actor_user_agent=request.headers.get("user-agent"), object_type="relay_node",
                       object_id=str(node.id) if node else None, action=action, diff=diff,
                       request_id=getattr(request.state, "request_id", None))


async def _reads(session: AsyncSession, rows: list[RelayNode]) -> list[RelayNodeRead]:
    from app.services.relay_program import program_version

    ids = [r.id for r in rows]
    live = await nodes.live_counts(session, ids)
    scopes = (await session.execute(select(RelayNodeScope).where(
        in_values(RelayNodeScope.node_id, ids)))).scalars().all() if ids else []
    sections = dict((await session.execute(select(Section.id, Section.name).where(in_values(
        Section.id, [s.object_id for s in scopes if s.object_type == "section"])))).tuples().all())
    subnets = {i: str(c) for i, c in (await session.execute(select(Subnet.id, Subnet.cidr).where(in_values(
        Subnet.id, [s.object_id for s in scopes if s.object_type == "subnet"])))).tuples()}
    certs = dict((await session.execute(select(Certificate.id, Certificate.name).where(in_values(
        Certificate.id, [r.certificate_id for r in rows if r.certificate_id])))).tuples().all())
    out = []
    for r in rows:
        m = RelayNodeRead.model_validate(r)
        m.registered, m.online = bool(r.key_hash), nodes.is_online(r)
        m.server_version, m.active_sessions = program_version(), live.get(r.id, 0)
        m.checks = nodes.checklist(r)
        m.certificate_name = certs.get(r.certificate_id) if r.certificate_id else None
        m.scopes = sorted((ScopeItem(object_type=s.object_type, object_id=s.object_id,
                                     label=(sections if s.object_type == "section" else subnets).get(s.object_id))
                           for s in scopes if s.node_id == r.id), key=lambda s: (s.object_type, s.label or ""))
        out.append(m)
    return out


async def _one(session: AsyncSession, node: RelayNode) -> RelayNodeRead:
    await session.refresh(node)
    return (await _reads(session, [node]))[0]


async def _get(session: AsyncSession, node_id: uuid.UUID) -> RelayNode:
    node = await session.get(RelayNode, node_id)
    if node is None:
        raise HTTPException(404, detail=ui_detail("relay_node_not_found", "找不到這個轉送節點"))
    return node


def _url(raw: str) -> str:
    try:
        return nodes.clean_url(raw)
    except nodes.RelayNodeError as exc:
        raise HTTPException(422, detail=ui_detail(exc.code or "", "對外網址要是 https://主機[:連接埠]")) from exc


async def _set_scopes(session: AsyncSession, node: RelayNode, scopes: list[ScopeItem]) -> None:
    for kind, model in (("section", Section), ("subnet", Subnet)):
        want = {s.object_id for s in scopes if s.object_type == kind}
        if want and len((await session.execute(select(model.id).where(in_values(model.id, want)))).all()) != len(want):
            raise HTTPException(422, detail=ui_detail("relay_node_bad_scope", "指定的區段或子網路不存在"))
    await session.execute(delete(RelayNodeScope).where(RelayNodeScope.node_id == node.id))
    for key in {(s.object_type, s.object_id) for s in scopes}:
        session.add(RelayNodeScope(node_id=node.id, object_type=key[0], object_id=key[1]))


async def _check_certificate(session: AsyncSession, node: RelayNode) -> None:
    if node.certificate_id is not None and await session.get(Certificate, node.certificate_id) is None:
        raise HTTPException(422, detail=ui_detail("relay_node_bad_certificate", "找不到這張憑證"))


def _new_code(node: RelayNode) -> str:
    code = nodes.new_key()
    node.enroll_hash, node.enroll_expires_at = nodes.hash_key(code), datetime.now(UTC) + nodes.ENROLL_FOR
    return code


async def _flush(session: AsyncSession, name: str) -> None:
    try:
        await session.flush()
    except IntegrityError as exc:
        raise HTTPException(409, detail=ui_detail("relay_node_name_taken", "這個名稱已經有人用了", name=name)) from exc


@router.get("", response_model=RelayNodeList)
async def list_nodes(session: Db) -> RelayNodeList:
    rows = list((await session.execute(select(RelayNode).order_by(RelayNode.priority, RelayNode.name))).scalars())
    return RelayNodeList(items=await _reads(session, rows),
                         settings=RelayNodesSettings(fallback=await nodes.load_fallback(session)))  # type: ignore[arg-type]


@router.put("/settings", response_model=RelayNodesSettings)
async def put_settings(payload: RelayNodesSettings, user: CurrentUser, request: Request,
                       session: Db) -> RelayNodesSettings:
    before = await nodes.load_fallback(session)
    await nodes.save_fallback(session, payload.fallback, user_id=user.id)
    await _audit(session, request, user, None, "settings", {"fallback": {"from": before, "to": payload.fallback}})
    await session.commit()
    return payload


@router.post("", response_model=RelayNodeCreated, status_code=201)
async def create_node(payload: RelayNodeIn, user: CurrentUser, request: Request, session: Db) -> RelayNodeCreated:
    """新增節點（停用中）。回應帶 30 分鐘內有效、只能用一次的登記碼，用在另一台主機的安裝指令。"""
    node = RelayNode(id=uuid.uuid4(), **payload.model_dump(exclude={"scopes", "public_url"}),
                     public_url=_url(payload.public_url))
    await _check_certificate(session, node)
    session.add(node)
    await _flush(session, payload.name)
    await _set_scopes(session, node, payload.scopes)
    code = _new_code(node)
    await _audit(session, request, user, node, "create", payload.model_dump(mode="json"))
    await session.commit()
    return RelayNodeCreated(**(await _one(session, node)).model_dump(), enroll_code=code)


@router.patch("/{node_id}", response_model=RelayNodeRead)
async def update_node(node_id: uuid.UUID, payload: RelayNodePatch, user: CurrentUser, request: Request,
                      session: Db) -> RelayNodeRead:
    node = await _get(session, node_id)
    data = payload.model_dump(exclude_unset=True, exclude={"scopes", "enabled", "public_url"})
    before = {k: getattr(node, k) for k in (*data, "public_url", "enabled")}
    for k, v in data.items():
        if v is not None or k in ("description", "certificate_id"):
            setattr(node, k, v)
    await _check_certificate(session, node)
    if payload.public_url is not None:
        node.public_url = _url(payload.public_url)
        if node.verified_url != node.public_url:      # 換了網址：之前的測試不算數
            node.verified_at, node.enabled = None, False
    if payload.scopes is not None:
        await _set_scopes(session, node, payload.scopes)
    if payload.enabled is not None:
        failed = [c["key"] for c in nodes.checklist(node) if not c["ok"]] if payload.enabled else []
        if failed and not before["enabled"]:
            raise HTTPException(409, detail=ui_detail("relay_node_not_ready", "檢查清單還沒有全部通過", items=failed))
        node.enabled = payload.enabled and node.verified_url == node.public_url
    await _flush(session, node.name)
    after = {k: getattr(node, k) for k in before}
    await _audit(session, request, user, node, "update", json.loads(json.dumps(
        {k: {"from": before[k], "to": after[k]} for k in before if before[k] != after[k]}
        | ({"scopes": [s.model_dump(mode="json", exclude={"label"}) for s in payload.scopes]}
           if payload.scopes is not None else {}), default=str)))
    await session.commit()
    return await _one(session, node)


@router.delete("/{node_id}", status_code=204)
async def delete_node(node_id: uuid.UUID, user: CurrentUser, request: Request, session: Db) -> None:
    """刪除節點：金鑰立即失效，進行中的連線由節點自己在下一次回報被拒之後結束。"""
    node = await _get(session, node_id)
    for row in await nodes.lock_live(session, node.id):
        await nodes.close(session, row, "node_deleted")
    await _audit(session, request, user, node, "delete", {"name": node.name, "public_url": node.public_url})
    await session.flush()
    await session.delete(node)
    await session.commit()


@router.post("/{node_id}/enroll-code", response_model=RelayNodeCreated)
async def new_enroll_code(node_id: uuid.UUID, user: CurrentUser, request: Request, session: Db) -> RelayNodeCreated:
    """重新產生登記碼（重裝、換主機）。原本的節點金鑰在新的登記完成之前仍然有效。"""
    node = await _get(session, node_id)
    code = _new_code(node)
    await _audit(session, request, user, node, "enroll_code", {"name": node.name})
    await session.commit()
    return RelayNodeCreated(**(await _one(session, node)).model_dump(), enroll_code=code)


# ── 從管理員的瀏覽器測試 ──

def _test_key(node: RelayNode) -> str:
    return f"relay-node:test:{node.id}"


@router.post("/{node_id}/test", response_model=TestTicket)
async def start_test(node_id: uuid.UUID, request: Request, session: Db) -> TestTicket:
    """瀏覽器拿這張票證直接連節點；節點兌換之後會得到一組亂數，瀏覽器再把它交回來。"""
    node = await _get(session, node_id)
    answer = secrets.token_urlsafe(24)
    await _redis_client().set(_test_key(node), answer, ex=nodes.TEST_TTL)
    ticket = await nodes.issue_ticket(node, kind="check", ttl=nodes.TEST_TTL, answer=answer,
                                      origin=request.headers.get("origin"))
    return TestTicket(ticket=ticket, url=nodes.ws_url(node, "check"), page=f"/relay-check/{node.id}")


@router.post("/{node_id}/test/result", response_model=RelayNodeRead)
async def finish_test(node_id: uuid.UUID, payload: TestAnswer, user: CurrentUser, request: Request,
                      session: Db) -> RelayNodeRead:
    node = await _get(session, node_id)
    want = await _redis_client().get(_test_key(node))
    want = want.decode() if isinstance(want, bytes) else want
    if not want or not hmac.compare_digest(want.encode(), payload.answer.encode()):
        raise HTTPException(409, detail=ui_detail("relay_node_test_failed", "測試結果不符，請重新測試"))
    await _redis_client().delete(_test_key(node))
    node.verified_at, node.verified_url = datetime.now(UTC), node.public_url
    await _audit(session, request, user, node, "test", {"public_url": node.public_url})
    await session.commit()
    return await _one(session, node)


# ── 連線 ──

@router.get("/sessions", response_model=list[RelaySessionRead])
async def list_sessions(session: Db, node_id: uuid.UUID | None = None, live: bool = True) -> list[RelaySessionRead]:
    q = select(RelaySession).order_by(RelaySession.started_at.desc()).limit(200)
    if node_id is not None:
        q = q.where(RelaySession.node_id == node_id)
    if live:
        q = q.where(RelaySession.status.in_(LIVE))
    out = []
    for r in (await session.execute(q)).scalars():
        m = RelaySessionRead.model_validate(r)
        m.stats = (r.detail or {}).get("stats")
        out.append(m)
    return out


@router.post("/sessions/{session_id}/stop", status_code=202)
async def stop_session(session_id: uuid.UUID, user: CurrentUser, request: Request, session: Db) -> dict[str, bool]:
    """要節點結束這條連線（最慢約 4 秒生效）。"""
    row = await session.get(RelaySession, session_id, with_for_update=True)
    if row is None or row.status not in LIVE:
        raise HTTPException(404, detail=ui_detail("relay_session_gone", "這條連線已經結束"))
    row.stop_reason = row.stop_reason or "admin"
    node = await session.get(RelayNode, row.node_id) if row.node_id else None
    await _audit(session, request, user, node, "session_stop", {
        "session_id": str(row.id), "user": row.username, "address": row.address, "kind": row.kind})
    await session.commit()
    return {"stopping": True}


@router.post("/{node_id}/stop-sessions", status_code=202)
async def stop_node_sessions(node_id: uuid.UUID, user: CurrentUser, request: Request, session: Db) -> dict[str, int]:
    """結束這個節點上所有的連線（停用之後不想等它們自然結束時用）。"""
    node = await _get(session, node_id)
    n = await nodes.stop_all(session, node.id, "admin")
    await _audit(session, request, user, node, "stop_sessions", {"name": node.name, "count": n})
    await session.commit()
    return {"stopping": n}
