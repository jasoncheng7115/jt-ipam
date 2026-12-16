"""本站 SSL 憑證（直接模式）：網頁上傳更換，失敗自動換回（使用者 2026-12-15；說明在 app/services/server_cert.py）。

  GET    /api/v1/system/server-cert                    目前的憑證、模式、上一次更換的進度
  POST   /api/v1/system/server-cert/prepare            上傳（PEM／PFX，或從「憑證管理」挑一張）→ 檢查結果＋暫存編號
  DELETE /api/v1/system/server-cert/prepare/{id}       不套用了，刪掉暫存
  POST   /api/v1/system/server-cert/apply              套用暫存的憑證（含確認時限）
  POST   /api/v1/system/server-cert/restore            換回上一張憑證（同樣要確認）
  POST   /api/v1/system/server-cert/confirm            「新憑證正常，保留」
  POST   /api/v1/system/server-cert/rollback           「立即換回舊憑證」
  POST   /api/v1/system/server-cert/cancel             套用程式一直沒接手時收回請求
全部限管理員，每個會改東西的動作都留稽核；套用程式的結果（確認／換回）在第一次讀到時補一筆稽核。
"""
from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import CurrentUser, require_admin
from app.core.audit import append_audit
from app.core.db import get_session
from app.core.security import decrypt_secret
from app.core.ui_error import detail_of, ui_detail
from app.models.certificate import Certificate, CertVersion
from app.schemas.base import StrictModel
from app.services import server_cert as svc
from app.services.cert_service import CertError, pfx_to_pem

router = APIRouter(prefix="/system/server-cert", tags=["system"], dependencies=[Depends(require_admin)])

_AUDITED_MARK = "audited.txt"


async def _audit(session: AsyncSession, request: Request | None, user_id: str | None, action: str,
                 diff: dict[str, Any]) -> None:
    await append_audit(
        session, actor_user_id=user_id,
        actor_ip=request.client.host if request and request.client else None,
        actor_user_agent=request.headers.get("user-agent") if request else None,
        request_id=getattr(request.state, "request_id", None) if request else None,
        object_type="system", object_id=None, action=action, diff={"target": "server_cert", **diff})
    await session.commit()


def _err(exc: svc.ServerTlsError | CertError) -> HTTPException:
    return HTTPException(400, detail=detail_of(exc, "tls_invalid"))


async def _audit_outcome(session: AsyncSession, st: dict[str, Any]) -> None:
    """套用程式（root）寫不了資料庫：結果在後端第一次讀到時補記一筆，靠暫存區的標記檔避免重複。"""
    if st.get("phase") not in svc.TERMINAL_PHASES or not st.get("id"):
        return
    mark = svc.STAGE_DIR / _AUDITED_MARK
    try:
        seen = set(mark.read_text(encoding="utf-8").split())
    except OSError:
        seen = set()
    if st["id"] in seen:
        return
    try:
        svc._atomic_write(mark, "\n".join([*sorted(seen)[-50:], st["id"]]) + "\n")
    except OSError:
        return
    await _audit(session, None, None, "server_cert_result", {
        "id": st["id"], "kind": st.get("kind"), "phase": st["phase"], "reason": st.get("reason"),
        "new_fingerprint": st.get("new_fingerprint"), "old_fingerprint": st.get("old_fingerprint")})


@router.get("")
async def get_server_cert(session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, Any]:
    ov = await svc.overview()
    await _audit_outcome(session, ov["status"])
    return ov


async def _read(f: UploadFile | None) -> bytes | None:
    if f is None:
        return None
    data = await f.read(svc.MAX_UPLOAD + 1)
    if len(data) > svc.MAX_UPLOAD:
        raise HTTPException(413, detail=ui_detail("tls_upload_too_large", "檔案太大"))
    return data


def _text(b: bytes | None) -> str | None:
    return b.decode("utf-8-sig", errors="replace") if b is not None else None


@router.post("/prepare")
async def prepare(
    user: CurrentUser, request: Request, session: Annotated[AsyncSession, Depends(get_session)],
    cert_file: Annotated[UploadFile | None, File()] = None,
    key_file: Annotated[UploadFile | None, File()] = None,
    chain_file: Annotated[UploadFile | None, File()] = None,
    pfx_file: Annotated[UploadFile | None, File()] = None,
    pfx_password: Annotated[str | None, Form(max_length=256)] = None,
    key_password: Annotated[str | None, Form(max_length=256)] = None,
    certificate_id: Annotated[uuid.UUID | None, Form()] = None,
) -> dict[str, Any]:
    """檢查上傳的憑證並放進暫存區；這一步不會動到正在用的憑證。"""
    if svc.target_problem():
        raise HTTPException(409, detail=ui_detail("tls_mode_not_direct", "這台不是直接模式"))
    source = "pem"
    try:
        if certificate_id is not None:
            source = "certificate"
            cert = await session.get(Certificate, certificate_id)
            ver = (await session.execute(select(CertVersion).where(
                CertVersion.certificate_id == certificate_id, CertVersion.is_current.is_(True)).limit(1))
            ).scalar_one_or_none() if cert else None
            if ver is None:
                raise HTTPException(404, detail=ui_detail("tls_certificate_not_found", "找不到這張憑證或它還沒有版本"))
            key_pem = decrypt_secret(ver.key_enc, ver.key_nonce,
                                     aad=f"cert_version:{certificate_id}:{ver.fingerprint_sha256}".encode()
                                     ).decode("utf-8")
            bundle = svc.check_bundle(ver.cert_pem, key_pem, ver.chain_pem)
        elif pfx_file is not None:
            source = "pfx"
            p_cert, p_key, p_chain = pfx_to_pem(await _read(pfx_file) or b"", pfx_password)
            if not p_key:
                raise HTTPException(400, detail=ui_detail("tls_pfx_no_key", "PFX 裡沒有私鑰"))
            extra = _text(await _read(chain_file))
            bundle = svc.check_bundle(p_cert, p_key, (p_chain or "") + (extra or "") or None)
        else:
            u_cert, u_key = _text(await _read(cert_file)), _text(await _read(key_file))
            if not u_cert or not u_key:
                raise HTTPException(400, detail=ui_detail("tls_cert_and_key_required", "請選擇憑證檔與私鑰檔"))
            bundle = svc.check_bundle(u_cert, u_key, _text(await _read(chain_file)), key_password=key_password)
        sid = svc.stage(bundle)
    except (svc.ServerTlsError, CertError) as exc:
        raise _err(exc) from exc
    s = bundle["summary"]
    await _audit(session, request, str(user.id), "server_cert_upload", {
        "stage_id": sid, "source": source, "fingerprint": s["fingerprint_sha256"], "subject": s["subject"],
        "not_after": s["not_after"], "warnings": [w["code"] for w in s["warnings"]],
        **({"certificate_id": str(certificate_id)} if certificate_id else {})})
    return {"stage_id": sid, **s}


@router.delete("/prepare/{stage_id}", status_code=204)
async def discard(stage_id: str, user: CurrentUser, request: Request,
                  session: Annotated[AsyncSession, Depends(get_session)]) -> None:
    try:
        svc.discard(stage_id)
    except svc.ServerTlsError as exc:
        raise _err(exc) from exc
    await _audit(session, request, str(user.id), "server_cert_discard", {"stage_id": stage_id})


class ApplyIn(StrictModel):
    stage_id: Annotated[str, Field(min_length=32, max_length=32)]
    confirm_seconds: int = 300


class RestoreIn(StrictModel):
    confirm_seconds: int = 300


class AnswerIn(StrictModel):
    id: Annotated[str, Field(min_length=32, max_length=32)]


@router.post("/apply")
async def apply(payload: ApplyIn, user: CurrentUser, request: Request,
                session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, Any]:
    try:
        summary = svc.staged_summary(payload.stage_id)
        aid = svc.request("apply", sid=payload.stage_id, confirm_seconds=payload.confirm_seconds, by=user.username)
    except svc.ServerTlsError as exc:
        raise _err(exc) from exc
    await _audit(session, request, str(user.id), "server_cert_apply", {
        "id": aid, "fingerprint": summary.get("fingerprint_sha256"), "subject": summary.get("subject"),
        "confirm_seconds": payload.confirm_seconds})
    return {"id": aid}


@router.post("/restore")
async def restore(payload: RestoreIn, user: CurrentUser, request: Request,
                  session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, Any]:
    try:
        aid = svc.request("restore", sid=None, confirm_seconds=payload.confirm_seconds, by=user.username)
    except svc.ServerTlsError as exc:
        raise _err(exc) from exc
    await _audit(session, request, str(user.id), "server_cert_restore",
                 {"id": aid, "confirm_seconds": payload.confirm_seconds})
    return {"id": aid}


@router.post("/confirm")
async def confirm(payload: AnswerIn, user: CurrentUser, request: Request,
                  session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, Any]:
    try:
        svc.answer("confirm", payload.id, by=user.username)
    except svc.ServerTlsError as exc:
        raise _err(exc) from exc
    await _audit(session, request, str(user.id), "server_cert_confirm", {"id": payload.id})
    return {"ok": True}


@router.post("/rollback")
async def rollback(payload: AnswerIn, user: CurrentUser, request: Request,
                   session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, Any]:
    try:
        svc.answer("rollback", payload.id, by=user.username)
    except svc.ServerTlsError as exc:
        raise _err(exc) from exc
    await _audit(session, request, str(user.id), "server_cert_rollback", {"id": payload.id})
    return {"ok": True}


@router.post("/cancel")
async def cancel(user: CurrentUser, request: Request,
                 session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, Any]:
    pend = svc.pending_request()
    svc.cancel_pending()
    await _audit(session, request, str(user.id), "server_cert_cancel", {"id": (pend or {}).get("id")})
    return {"ok": True}
