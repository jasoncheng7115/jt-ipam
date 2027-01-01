"""FastAPI dependency：取得當前使用者與權限檢查。

OWASP A01 / A07：
- 每個受保護 endpoint 都要 Depends(get_current_user) 或 require_*
- API Token 經過 hash 比對，常數時間
- JWT 拒絕 type 不符或過期
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.api_scope import enforce_method_scope, forbid_readonly_reveal
from app.core.db import get_session
from app.core.security import hash_api_token
from app.models.user import APIToken, User
from app.services.auth import TokenInvalid, decode_token
from app.services.permission import (
    ObjectType,
    PermLevel,
    get_object_permission,
    has_permission,
)

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> User:
    """JWT access token 或 API Token 認證。

    優先順序：
      1. Authorization: Bearer <jwt>          — 一般 web user
      2. Authorization: Bearer jt_xxx         — API Token（首碼 jt_）
    兩者都沒提供 → 401。
    """
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    raw = credentials.credentials

    # ── API Token ──
    if raw.startswith("jt_"):
        digest = hash_api_token(raw)
        stmt = select(APIToken).where(APIToken.token_hash == digest)
        token = (await session.execute(stmt)).scalar_one_or_none()
        if token is None or token.revoked_at is not None:
            raise HTTPException(status_code=401, detail="Invalid token")
        from datetime import UTC, datetime

        now = datetime.now(UTC)
        if token.expires_at <= now:
            raise HTTPException(status_code=401, detail="Token expired")
        # 每把權杖的限流（rate_limit_api_token）：定義了好幾版卻從沒套用（2026-10-09 合規核對）。
        # 與 MCP 共用同一個 bucket（mcp/server._limit），同一把權杖兩邊加總
        from app.core.rate_limit import limit_api_token
        await limit_api_token(f"api_token:{token.id}")
        # 更新 last_used（不阻塞請求）
        token.last_used_at = now
        if request.client:
            token.last_used_ip = request.client.host
        await session.commit()

        user = await session.get(User, token.user_id)
        if user is None or not user.is_active:
            raise HTTPException(status_code=401, detail="Account inactive")
        # scope 檢驗：唯讀 token 不得用會改資料的 HTTP 方法
        enforce_method_scope(token.scopes, request.method)
        request.state.api_token = token
        request.state.user_id = user.id        # 稽核的操作者（見下方 JWT 分支的說明）
        return user

    # ── JWT ──
    try:
        payload = decode_token(raw, expected_type="access")
    except TokenInvalid as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired token") from exc

    sub = payload.get("sub")
    if not isinstance(sub, str):
        raise HTTPException(status_code=401, detail="Invalid token subject")
    try:
        user_id = uuid.UUID(sub)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid token subject") from exc

    user = await session.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Account inactive")
    # 伺服器端撤銷（2026-10-09）：強制登出／停用／管理員重設密碼之前簽發的權杖一律無效；
    # 帶 sid 的權杖要那個工作階段還在（登出、撤銷之後立即失效，不必等 15 分鐘到期）
    from app.services.sessions import session_alive, token_issued_too_early
    if token_issued_too_early(user, payload.get("iat")):
        raise HTTPException(status_code=401, detail="Session revoked")
    sid = payload.get("sid")
    if sid is not None:
        if not await session_alive(session, user, sid):
            raise HTTPException(status_code=401, detail="Session revoked")
        request.state.session_id = sid
    # 稽核的操作者：使用者管理、OPNsense、Wazuh 等 20 處稽核從這裡讀 —— 以前沒有人設定它，
    # 那些紀錄的操作者一律是空的（正式機 45 筆，含建立帳號、改權限；2026-09-30 發現）
    request.state.user_id = user.id
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(user: CurrentUser) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin required")
    return user


async def forbid_zero_visibility(
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    """全域基礎設施類端點（NAT / 防火牆 / 進階 / 實體）讀取門檻：
    非管理員且對所有物件類型皆無可見範圍（零權限帳號）→ 403。
    有任一可見範圍（含唯讀檢視者的 wildcard）或管理員則放行。"""
    if user.is_admin:
        return
    from app.services.permission import visible_types
    if await visible_types(session, user):
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No visible resources")


async def require_global_read(
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    """全域基礎設施（VLAN / VRF / NAT / 防火牆 / DNS / 虛擬化 / 站對站 VPN / 佈線…）
    這些無法逐件授權，看得到的是「管理員」或「有全域資料（infra）授權者（如唯讀檢視者）」；
    其他帳號 → 403，不得窺見全域資料。DNS 可以逐網域授權，用 dns_scope。"""
    from app.services.permission import has_global_read
    if await has_global_read(session, user):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Global resource requires full visibility",
    )


async def dns_scope(
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> set[uuid.UUID] | None:
    """看得到哪些 DNS 網域（None＝全部）；一個都看不到 → 403。"""
    from app.services.permission import dns_zone_scope
    scope = await dns_zone_scope(session, user)
    if scope is not None and not scope:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No visible DNS zones")
    return scope


DnsScope = Annotated[set[uuid.UUID] | None, Depends(dns_scope)]


async def firewall_scope(
    request: Request,
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> set[uuid.UUID] | None:
    """看得到哪些防火牆與路由器（None＝全部）；一台都看不到 → 403。

    掛在各家的檢視 router 上：路徑帶某一台（fw_id／router_id）而它不在範圍內也是 403，
    所以單台的端點不必各自檢查；清單端點要自己用這個範圍過濾。
    """
    from app.services import permission as svc
    scope = await svc.firewall_scope(session, user)
    if scope is None:
        return None
    raw = request.path_params.get("fw_id") or request.path_params.get("router_id")
    denied = not scope
    if raw and not denied:
        try:
            denied = uuid.UUID(str(raw)) not in scope
        except ValueError:
            denied = True
    if denied:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No permission to view this firewall")
    return scope


FirewallScope = Annotated[set[uuid.UUID] | None, Depends(firewall_scope)]


async def firewall_data_scope(
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> set[uuid.UUID] | None:
    """NAT 與 VPN：None＝全部（含手動建立的）；否則只有這些防火牆同步來的。一台都看不到 → 403。"""
    from app.services import permission as svc
    if await svc.firewall_scope(session, user) == set():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No visible firewalls")
    return await svc.firewall_data_scope(session, user)




async def no_readonly_reveal(request: Request, _user: CurrentUser) -> None:
    """給「顯示金鑰」的 GET 端點：登入後再看這次用的是不是唯讀權杖。"""
    forbid_readonly_reveal(request)


FirewallDataScope = Annotated[set[uuid.UUID] | None, Depends(firewall_data_scope)]


async def virt_scope(
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> set[uuid.UUID] | None:
    """看得到哪些虛擬化叢集（None＝全部）；一個都看不到 → 403。"""
    from app.services import permission as svc
    scope = await svc.virt_scope(session, user)
    if scope is not None and not scope:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No visible virtualization clusters")
    return scope


VirtScope = Annotated[set[uuid.UUID] | None, Depends(virt_scope)]


def require_object_perm(
    object_type: ObjectType,
    required: PermLevel,
    *,
    path_param: str,
) -> Any:
    """產生 dependency：檢查當前 user 對 path_param 指定的 object 是否達到 required。

    用法：
        @router.get("/sections/{section_id}",
                    dependencies=[Depends(require_object_perm("section", "read", path_param="section_id"))])
        async def get_section(...): ...
    """

    async def _dep(
        request: Request,
        user: CurrentUser,
        session: Annotated[AsyncSession, Depends(get_session)],
    ) -> None:
        raw = request.path_params.get(path_param)
        if raw is None:
            raise HTTPException(
                status_code=500,
                detail=f"require_object_perm: path_param '{path_param}' not in route",
            )
        try:
            oid = uuid.UUID(str(raw))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid object id") from exc

        level = await get_object_permission(
            session, user=user, object_type=object_type, object_id=oid
        )
        if not has_permission(level, required):
            # A01：不洩漏「物件存在但無權限」與「不存在」的差異
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    return _dep
