"""OIDC / SAML SSO endpoints。

OIDC flow：
  GET  /auth/oidc/login           → 302 到 IdP（state + nonce 寫進 short-lived JWT cookie）
  GET  /auth/oidc/callback?code=  → 換 token、抓 userinfo、auto-provision user
  GET  /auth/oidc/test            (admin) → 連線測試（discover）

SAML flow：
  GET  /auth/saml/metadata        → 回 SP metadata XML（給 IdP 註冊）
  GET  /auth/saml/login           → 302 帶 SAMLRequest 到 IdP
  POST /auth/saml/acs             → 接 IdP SAMLResponse、auto-provision、簽 token、重導前端
  GET  /auth/saml/sls             → SLO（Single Logout）
"""

from __future__ import annotations

import logging
from typing import Annotated, Any
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import CurrentUser, require_admin
from app.core.audit import append_audit
from app.core.config import get_settings
from app.core.db import get_session
from app.core.security import create_access_token, decode_access_token
from app.core.ui_error import detail_of, ui_detail
from app.services import oidc as oidc_service
from app.services import saml as saml_service
from app.services.system_config import (
    get_oidc_config,
    get_saml_config,
    set_oidc_config,
    set_saml_config,
)

router = APIRouter(prefix="/auth", tags=["sso"])


# ─────────────────── OIDC 設定（webui 管理；admin only）───────────────────
class OidcConfigOut(BaseModel):
    enabled: bool
    issuer: str | None
    client_id: str | None
    client_secret_set: bool   # 不回傳明文，只說有沒有設
    redirect_uri: str | None
    scope: str
    groups_claim: str
    username_claim: str
    admin_groups: list[str]
    default_group_id: str | None


class OidcConfigIn(BaseModel):
    enabled: bool = False
    issuer: str | None = None
    client_id: str | None = None
    # 留空 = 不變更既有密鑰；明確傳空字串需用獨立旗標，這裡語意：None/不送=不動，有值=更新
    client_secret: str | None = None
    redirect_uri: str | None = None
    scope: str = "openid profile email"
    groups_claim: str = "groups"
    username_claim: str = "preferred_username"
    admin_groups: list[str] = Field(default_factory=list)
    default_group_id: str | None = None



async def _sso_finish(session: AsyncSession, user: Any, request: Request, *, method: str,
                      login_url: str) -> RedirectResponse:
    """SSO 驗證通過之後：建立工作階段（更新權杖放 HttpOnly Cookie）再導回登入頁。

    以前把存取權杖與更新權杖放在網址的 fragment 帶回前端（瀏覽器歷史與畫面上都看得到）；
    現在網址只帶 `#sso=1`，前端再用 Cookie 換存取權杖。MFA 政策套用到 SSO 時，
    帶回的是短期的 MFA 挑戰（`#mfa_token=…`），通過驗證才發工作階段。"""
    from app.api.v1.endpoints.auth import begin_second_step
    from app.services import sessions
    from app.services.auth import clear_failures

    second = await begin_second_step(session, user, method=method)
    if second is not None:
        await session.commit()
        setup = "1" if second.mfa_setup_required else "0"
        return RedirectResponse(f"{login_url}#mfa_token={second.mfa_token}&mfa_setup={setup}", status_code=302)
    clear_failures(user)          # 還有第二步的等第二步通過才清
    issued = await sessions.create_session(session, user, request, method=method, mfa=False)
    await session.commit()
    resp = RedirectResponse(f"{login_url}#sso=1", status_code=302)
    sessions.set_refresh_cookie(resp, issued)
    return resp

@router.get("/oidc/config", response_model=OidcConfigOut,
            dependencies=[Depends(require_admin)])
async def get_oidc_config_endpoint(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> OidcConfigOut:
    cfg = await get_oidc_config(session)
    return OidcConfigOut(
        enabled=cfg.enabled, issuer=cfg.issuer, client_id=cfg.client_id,
        client_secret_set=bool(cfg.client_secret),
        redirect_uri=cfg.redirect_uri, scope=cfg.scope,
        groups_claim=cfg.groups_claim, username_claim=cfg.username_claim,
        admin_groups=cfg.admin_groups, default_group_id=cfg.default_group_id,
    )


@router.put("/oidc/config", response_model=OidcConfigOut,
            dependencies=[Depends(require_admin)])
async def put_oidc_config_endpoint(
    payload: OidcConfigIn, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> OidcConfigOut:
    data: dict[str, Any] = {
        "enabled": payload.enabled,
        "issuer": payload.issuer,
        "client_id": payload.client_id,
        "redirect_uri": payload.redirect_uri,
        "scope": payload.scope,
        "groups_claim": payload.groups_claim,
        "username_claim": payload.username_claim,
        "admin_groups": payload.admin_groups,
        "default_group_id": payload.default_group_id,
    }
    # 只有實際送了 client_secret(非 None) 才更新；空字串=清除
    if payload.client_secret is not None:
        data["client_secret"] = payload.client_secret
    await set_oidc_config(session, data=data, updated_by_user_id=user.id)
    await append_audit(
        session, actor_user_id=str(user.id),
        actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"),
        object_type="system_setting", object_id=None, action="update",
        diff={"oidc": {k: v for k, v in data.items() if k != "client_secret"}},
        request_id=getattr(request.state, "request_id", None),
    )
    await session.commit()
    cfg = await get_oidc_config(session)
    return OidcConfigOut(
        enabled=cfg.enabled, issuer=cfg.issuer, client_id=cfg.client_id,
        client_secret_set=bool(cfg.client_secret),
        redirect_uri=cfg.redirect_uri, scope=cfg.scope,
        groups_claim=cfg.groups_claim, username_claim=cfg.username_claim,
        admin_groups=cfg.admin_groups, default_group_id=cfg.default_group_id,
    )


# ─────────────────── SAML 設定（webui 管理；admin only）───────────────────
class SamlConfigOut(BaseModel):
    enabled: bool
    idp_metadata_url: str | None
    idp_metadata_xml: str | None
    sp_entity_id: str | None
    sp_acs_url: str | None
    sp_sls_url: str | None
    sp_x509_cert: str | None
    sp_private_key_set: bool
    want_assertions_signed: bool
    want_assertions_encrypted: bool
    want_name_id_encrypted: bool
    authn_requests_signed: bool
    attr_username: str
    attr_email: str
    attr_displayname: str
    attr_groups: str
    admin_groups: list[str]
    default_group_id: str | None


class SamlConfigIn(BaseModel):
    enabled: bool = False
    idp_metadata_url: str | None = None
    idp_metadata_xml: str | None = None
    sp_entity_id: str | None = None
    sp_acs_url: str | None = None
    sp_sls_url: str | None = None
    sp_x509_cert: str | None = None
    sp_private_key: str | None = None   # None/不送=不變更；空字串=清除
    want_assertions_signed: bool = True
    want_assertions_encrypted: bool = False
    want_name_id_encrypted: bool = False
    authn_requests_signed: bool = False
    attr_username: str = "uid"
    attr_email: str = "email"
    attr_displayname: str = "displayName"
    attr_groups: str = "groups"
    admin_groups: list[str] = Field(default_factory=list)
    default_group_id: str | None = None


def _saml_out(cfg: Any) -> SamlConfigOut:
    return SamlConfigOut(
        enabled=cfg.enabled, idp_metadata_url=cfg.idp_metadata_url,
        idp_metadata_xml=cfg.idp_metadata_xml, sp_entity_id=cfg.sp_entity_id,
        sp_acs_url=cfg.sp_acs_url, sp_sls_url=cfg.sp_sls_url, sp_x509_cert=cfg.sp_x509_cert,
        sp_private_key_set=bool(cfg.sp_private_key),
        want_assertions_signed=cfg.want_assertions_signed,
        want_assertions_encrypted=cfg.want_assertions_encrypted,
        want_name_id_encrypted=cfg.want_name_id_encrypted,
        authn_requests_signed=cfg.authn_requests_signed,
        attr_username=cfg.attr_username, attr_email=cfg.attr_email,
        attr_displayname=cfg.attr_displayname, attr_groups=cfg.attr_groups,
        admin_groups=cfg.admin_groups, default_group_id=cfg.default_group_id,
    )


@router.get("/saml/config", response_model=SamlConfigOut,
            dependencies=[Depends(require_admin)])
async def get_saml_config_endpoint(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SamlConfigOut:
    return _saml_out(await get_saml_config(session))


@router.put("/saml/config", response_model=SamlConfigOut,
            dependencies=[Depends(require_admin)])
async def put_saml_config_endpoint(
    payload: SamlConfigIn, user: CurrentUser, request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SamlConfigOut:
    data: dict[str, Any] = payload.model_dump(exclude={"sp_private_key"})
    if payload.sp_private_key is not None:
        data["sp_private_key"] = payload.sp_private_key
    await set_saml_config(session, data=data, updated_by_user_id=user.id)
    await append_audit(
        session, actor_user_id=str(user.id),
        actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"),
        object_type="system_setting", object_id=None, action="update",
        diff={"saml": {k: v for k, v in data.items()
                       if k not in ("sp_private_key", "idp_metadata_xml", "sp_x509_cert")}},
        request_id=getattr(request.state, "request_id", None),
    )
    await session.commit()
    return _saml_out(await get_saml_config(session))


def _state_token(state: str, nonce: str) -> str:
    """state + nonce 包成短期 JWT，cookie 帶到 callback；防 CSRF + replay。"""
    return create_access_token(
        subject="oidc-flow",
        extra_claims={"state": state, "nonce": nonce, "type": "oidc_flow"},
        expires_in_minutes=10,
    )


def _decode_state_token(token: str) -> dict[str, Any]:
    payload = decode_access_token(token)
    if payload.get("type") != "oidc_flow":
        raise ValueError("not an oidc flow token")
    return payload


@router.get("/oidc/login")
async def oidc_login(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Any:
    settings = get_settings()
    cfg = await get_oidc_config(session)
    if not cfg.enabled:
        raise HTTPException(503, detail="OIDC is disabled")
    try:
        state = oidc_service.make_state()
        nonce = oidc_service.make_nonce()
        url = await oidc_service.build_auth_url(cfg, state, nonce)
    except oidc_service.OIDCNotConfigured as exc:
        raise HTTPException(503, detail=detail_of(exc, "oidc_not_configured")) from exc
    except oidc_service.OIDCError as exc:
        raise HTTPException(502, detail=detail_of(exc, "oidc_error")) from exc

    flow_token = _state_token(state, nonce)
    resp = RedirectResponse(url, status_code=302)
    resp.set_cookie(
        "jt_oidc_flow", flow_token,
        max_age=600,
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite=settings.session_cookie_samesite,
    )
    return resp


@router.get("/oidc/callback")
async def oidc_callback(
    request: Request,
    code: Annotated[str, Query(min_length=4, max_length=4096)],
    state: Annotated[str, Query(min_length=4, max_length=512)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Any:
    settings = get_settings()
    cfg = await get_oidc_config(session)
    if not cfg.enabled:
        raise HTTPException(503, detail="OIDC is disabled")

    flow_token = request.cookies.get("jt_oidc_flow")
    if not flow_token:
        raise HTTPException(400, detail="Missing OIDC flow cookie")
    try:
        payload = _decode_state_token(flow_token)
    except Exception as exc:
        raise HTTPException(400, detail="Invalid OIDC flow cookie") from exc
    if payload.get("state") != state:
        raise HTTPException(400, detail="State mismatch")

    try:
        token_data = await oidc_service.exchange_code(cfg, code)
    except oidc_service.OIDCError as exc:
        raise HTTPException(502, detail=detail_of(exc, "oidc_error")) from exc

    access_token = token_data.get("access_token")
    if not access_token:
        raise HTTPException(502, detail="OIDC: no access_token returned")

    # 用 userinfo 取代 id_token 解析（簡化；id_token 簽章驗證由 IdP 之後 phase 3.5 補）
    try:
        claims = await oidc_service.fetch_userinfo(cfg, access_token)
    except oidc_service.OIDCError as exc:
        raise HTTPException(502, detail=detail_of(exc, "oidc_error")) from exc

    # 合併 ID Token 的 claims，補 userinfo 沒有的欄位 —— 例如 Microsoft Entra ID 的
    # graph userinfo 不含 groups，groups 只在 ID Token 裡。userinfo 已有的鍵不覆蓋。
    # 安全性（OWASP A07）：ID Token 的 claims（尤其 groups → admin 提權）必須先用 JWKS
    # 驗簽 + 檢 aud/iss/nonce 才可信任；驗證失敗則只用 userinfo（不合併未驗 claims），
    # 既擋掉偽造 groups 的提權，又不因 IdP 偶發問題把使用者鎖在登入頁外。
    id_token_raw = token_data.get("id_token") or ""
    if id_token_raw:
        try:
            id_claims = await oidc_service.verify_id_token(
                cfg, id_token_raw, nonce=payload.get("nonce"),
            )
            for k, v in id_claims.items():
                claims.setdefault(k, v)
        except oidc_service.OIDCError as exc:
            logging.getLogger("sso").warning(
                "OIDC ID Token verification failed, using userinfo only: %s", exc,
            )

    try:
        user = await oidc_service.upsert_user_from_oidc(
            session, cfg, claims,
            actor_ip=request.client.host if request.client else None,
        )
    except oidc_service.OIDCError as exc:
        raise HTTPException(409, detail=detail_of(exc, "oidc_error")) from exc

    await append_audit(
        session,
        actor_user_id=str(user.id),
        actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"),
        object_type="auth", object_id=str(user.id),
        action="oidc_login",
        diff={"sub": claims.get("sub"), "email": claims.get("email")},
        request_id=getattr(request.state, "request_id", None),
    )
    await session.commit()

    resp = await _sso_finish(session, user, request, method="oidc",
                             login_url=f"{str(settings.app_public_url).rstrip('/')}/login")
    resp.delete_cookie("jt_oidc_flow")
    return resp


@router.get("/oidc/test", dependencies=[Depends(require_admin)])
async def oidc_test(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    cfg = await get_oidc_config(session)
    try:
        info = await oidc_service.discover(cfg)
    except oidc_service.OIDCNotConfigured as exc:
        raise HTTPException(503, detail=detail_of(exc, "oidc_not_configured")) from exc
    except oidc_service.OIDCError as exc:
        raise HTTPException(502, detail=detail_of(exc, "oidc_error")) from exc
    return {
        "issuer": info.issuer,
        "authorization_endpoint": info.authorization_endpoint,
        "token_endpoint": info.token_endpoint,
        "userinfo_endpoint": info.userinfo_endpoint,
    }


# ─────────────────── SAML 2.0 ───────────────────


async def _first_use(key: str) -> bool:
    """第一次看到才回 True（一份 SAML 回應只能登入一次）。保留時間比 Cookie 與回應的有效期長。"""
    from app.core.rate_limit import _redis_client
    return bool(await _redis_client().set(key, b"1", nx=True, ex=3600))


def _saml_state_token(relay_state: str, request_id: str) -> str:
    """要回到哪一頁＋這次請求的編號，包成短期 JWT 放在這個瀏覽器的 Cookie。"""
    return create_access_token(
        subject="saml-flow",
        extra_claims={"relay_state": relay_state, "rid": request_id, "type": "saml_flow"},
        expires_in_minutes=10,
    )


def _decode_saml_state(token: str) -> tuple[str, str]:
    payload = decode_access_token(token)
    if payload.get("type") != "saml_flow":
        raise ValueError("not a saml flow token")
    return payload.get("relay_state") or "/", str(payload.get("rid") or "")


@router.get("/saml/metadata")
async def saml_metadata(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    """SP metadata XML — 給 IdP 註冊用。"""
    cfg = await get_saml_config(session)
    if not cfg.enabled:
        raise HTTPException(503, detail="SAML is disabled")
    try:
        xml = await saml_service.metadata_xml(cfg)
    except saml_service.SAMLNotConfigured as exc:
        raise HTTPException(503, detail=detail_of(exc, "saml_not_configured")) from exc
    except saml_service.SAMLError as exc:
        raise HTTPException(502, detail=detail_of(exc, "saml_error")) from exc
    return Response(content=xml, media_type="application/samlmetadata+xml")


@router.get("/saml/login")
async def saml_login(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    return_to: Annotated[str | None, Query(min_length=1, max_length=512)] = None,
    canonical: bool = False,
) -> Any:
    """SP-initiated：建 AuthnRequest → 重導 IdP。

    從別名或 IP 開的網頁，先轉到 ACS 用的那個主機名稱再開始：流程的 Cookie 只屬於發起登入的主機，回應卻是送到 ACS 的主機。
    `canonical`：已經轉過一次（代理改寫了 Host 的站台不會一直轉）。"""
    settings = get_settings()
    cfg = await get_saml_config(session)
    if not cfg.enabled:
        raise HTTPException(503, detail="SAML is disabled")

    # return_to 限本機路徑（A01）
    safe_return_to = "/"
    if return_to and return_to.startswith("/") and not return_to.startswith("//"):
        safe_return_to = return_to

    acs = urlsplit(saml_service.acs_url(cfg))
    if not canonical and acs.hostname and acs.hostname != (request.url.hostname or "").lower():
        query = urlencode({"return_to": safe_return_to, "canonical": "true"})
        return RedirectResponse(f"{acs.scheme}://{acs.netloc}/api/v1/auth/saml/login?{query}", status_code=302)

    try:
        url, request_id = await saml_service.build_auth_url(request, cfg, return_to=safe_return_to)
    except saml_service.SAMLNotConfigured as exc:
        raise HTTPException(503, detail=detail_of(exc, "saml_not_configured")) from exc
    except saml_service.SAMLError as exc:
        raise HTTPException(502, detail=detail_of(exc, "saml_error")) from exc

    flow = _saml_state_token(safe_return_to, request_id)
    resp = RedirectResponse(url, status_code=302)
    resp.set_cookie(
        "jt_saml_flow", flow,
        max_age=600,
        secure=settings.session_cookie_secure,
        httponly=True,
        # 身分提供者是用跨站的 POST 送回來，Lax／Strict 的 Cookie 不會跟著來
        samesite="none" if settings.session_cookie_secure else settings.session_cookie_samesite,
    )
    return resp


@router.post("/saml/acs")
async def saml_acs(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
    SAMLResponse: Annotated[str, Form(min_length=4, max_length=200_000)],
    RelayState: Annotated[str | None, Form(max_length=512)] = None,
) -> Any:
    """AssertionConsumerService — 收 IdP 回的 SAMLResponse。

    只接受「這個瀏覽器自己發起的登入」的回應：回應的 InResponseTo 要等於 Cookie 裡的請求編號，而且一份回應只能用一次。
    從身分提供者的入口網站點進來的（沒有對應的請求）不直接登入，轉去發起一次正常的登入；那邊已經登入過，使用者不會多一步。"""
    settings = get_settings()
    cfg = await get_saml_config(session)
    if not cfg.enabled:
        raise HTTPException(503, detail="SAML is disabled")

    post_data = {"SAMLResponse": SAMLResponse}
    if RelayState:
        post_data["RelayState"] = RelayState

    return_to, request_id = "/", ""
    flow_token = request.cookies.get("jt_saml_flow")
    if flow_token:
        try:
            return_to, request_id = _decode_saml_state(flow_token)
        except Exception:
            return_to, request_id = "/", ""

    try:
        claims = await saml_service.process_acs(request, cfg, post_data, request_id=request_id or None)
    except saml_service.SAMLError as exc:
        raise HTTPException(401, detail=detail_of(exc, "saml_error")) from exc
    answered = claims.get("in_response_to")
    if not answered and not request_id:
        return RedirectResponse("login", status_code=303)
    if not answered or answered != request_id:
        raise HTTPException(401, detail=ui_detail(
            "saml_flow_mismatch", "這份 SAML 回應不是這個瀏覽器發起的登入，請回登入頁重新登入"))
    # 一次登入請求、一份斷言都只能用一次
    used = [await _first_use(f"saml:{k}:{v}") for k, v in (("request", answered), ("assertion", claims.get("assertion_id"))) if v]
    if not all(used):
        raise HTTPException(401, detail=ui_detail("saml_replayed", "這份 SAML 回應已經用過，請回登入頁重新登入"))

    try:
        user = await saml_service.upsert_user_from_saml(
            session, claims, cfg,
            actor_ip=request.client.host if request.client else None,
        )
    except saml_service.SAMLError as exc:
        raise HTTPException(409, detail=detail_of(exc, "saml_error")) from exc

    await append_audit(
        session,
        actor_user_id=str(user.id),
        actor_ip=request.client.host if request.client else None,
        actor_user_agent=request.headers.get("user-agent"),
        object_type="auth", object_id=str(user.id),
        action="saml_login",
        diff={
            "name_id": claims.get("name_id"),
            "session_index": claims.get("session_index"),
        },
        request_id=getattr(request.state, "request_id", None),
    )
    await session.commit()

    target = settings.app_public_url
    resp = await _sso_finish(session, user, request, method="saml",
                             login_url=f"{str(target).rstrip('/')}{return_to.rstrip('/') or ''}/login")
    resp.delete_cookie("jt_saml_flow")
    return resp


@router.get("/saml/sls")
async def saml_sls(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Any:
    """SP-initiated SLO；前端登出時導到這。"""
    settings = get_settings()
    cfg = await get_saml_config(session)
    if not cfg.enabled:
        raise HTTPException(503, detail="SAML is disabled")

    name_id = request.query_params.get("name_id")
    session_index = request.query_params.get("session_index")
    try:
        url = await saml_service.build_logout_url(
            request, cfg, name_id=name_id, session_index=session_index,
        )
    except saml_service.SAMLNotConfigured as exc:
        raise HTTPException(503, detail=detail_of(exc, "saml_not_configured")) from exc
    except saml_service.SAMLError as exc:
        raise HTTPException(502, detail=detail_of(exc, "saml_error")) from exc

    if not url:
        # IdP 沒提供 SLO endpoint — 本地登出即可
        target = str(settings.app_public_url).rstrip("/") + "/login"
        return RedirectResponse(target, status_code=302)
    return RedirectResponse(url, status_code=302)


@router.get("/saml/test", dependencies=[Depends(require_admin)])
async def saml_test(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, Any]:
    """連線測試：確認可以解 IdP metadata。"""
    try:
        cfg = await get_saml_config(session)
        idp = await saml_service._fetch_idp_metadata(cfg)
    except saml_service.SAMLNotConfigured as exc:
        raise HTTPException(503, detail=detail_of(exc, "saml_not_configured")) from exc
    except saml_service.SAMLError as exc:
        raise HTTPException(502, detail=detail_of(exc, "saml_error")) from exc
    return {
        "entity_id": idp.entity_id,
        "sso_url": idp.sso_url,
        "slo_url": idp.slo_url,
    }
