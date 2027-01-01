"""MCP server — 把 jt-ipam 工具暴露給外部 LLM client。

兩種 transport（共用同一套工具與 dispatch 核心 `process_message`）：

1. **Streamable HTTP**（掛在 /mcp）— MCP 2025 標準的單一端點：
   - `POST /mcp`：送 JSON-RPC 2.0（單筆或 batch）；request 回 application/json，
     純 notification 回 202。`initialize` 回應帶 `Mcp-Session-Id` header。
   - `GET /mcp`：本服務不主動推送 server→client，回 405（符合規範：server MAY）。
   - `DELETE /mcp`：結束 session，回 204。
   - 認證：`X-Auth-Token: jt_...`（或 `Authorization: Bearer jt_...`）。
2. **stdio**（`python -m app.mcp.stdio_server`）— 給本機啟動的 client（Claude Desktop 等）。

支援方法：`initialize` / `notifications/*`（忽略）/ `ping` / `tools/list` / `tools/call`。
寫入類工具成功後會 commit（修掉舊版 tools/call 不 commit 導致寫入被回滾的問題）。
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.core.db import SessionLocal
from app.core.security import hash_api_token
from app.mcp.tools import TOOLS, IPAMToolError
from app.version import __version__

# 我們支援的 MCP 協定版本（會盡量回 client 要的版本以利相容）
MAX_BATCH = 50      # 一次最多幾筆；每一筆各算一次限流
DEFAULT_PROTOCOL_VERSION = "2025-03-26"
_SUPPORTED_PROTOCOLS = {"2024-11-05", "2025-03-26", "2025-06-18"}


def _build_tool_list(allowed: set[str] | None = None) -> list[dict[str, Any]]:
    """產生 MCP `tools/list` 回應；allowed 給定時依 RBAC 過濾。"""
    return [
        {
            "name": name,
            "description": meta["description"],
            "inputSchema": meta["parameters"],
        }
        for name, meta in TOOLS.items()
        if allowed is None or name in allowed
    ]


async def _limit(bucket_id: str) -> None:
    """每把權杖／MCP 金鑰的限流（與 REST 共用同一個 bucket：同一把權杖兩邊加總）。"""
    from app.core.rate_limit import limit_api_token
    await limit_api_token(bucket_id)


async def resolve_token(token: str):  # type: ignore[no-untyped-def]
    """API token → `(User, readonly)`（沿用 REST 的 jt_ token 機制）。

    token 無效時回 `(None, False)`。`readonly` 取自該 token 的 scope（`read`）——
    JSON-RPC 永遠是 POST，MCP 無法用 HTTP 方法判斷，所以在這裡把唯讀旗標帶出去，
    交給既有的 readonly 模式隱藏並擋下會異動資料的工具。
    """
    from datetime import UTC, datetime

    from sqlalchemy import select

    from app.core.api_scope import token_is_readonly
    from app.models.user import APIToken, User

    async with SessionLocal() as session:
        digest = hash_api_token(token)
        api_token = (
            await session.execute(select(APIToken).where(APIToken.token_hash == digest))
        ).scalar_one_or_none()
        if api_token is None or api_token.revoked_at is not None:
            return None, False
        if api_token.expires_at <= datetime.now(UTC):
            return None, False
        user = await session.get(User, api_token.user_id)
        if user is None or not user.is_active:
            return None, False
        await _limit(f"api_token:{api_token.id}")
        return user, token_is_readonly(api_token.scopes)


async def _dispatch_call(name: str, arguments: dict[str, Any], user, session, *, readonly: bool = False):  # type: ignore[no-untyped-def]
    if name not in TOOLS:
        raise IPAMToolError(f"unknown tool: {name}")
    # 對外唯讀 MCP 金鑰：一律擋下會異動資料的工具（外部呼叫沒有「異動前確認」這道關）
    if readonly:
        from app.mcp.tools import MUTATING_TOOLS
        if name in MUTATING_TOOLS:
            raise IPAMToolError(f"read-only MCP key: tool '{name}' changes data and is disabled")
    # RBAC 閘（與 NL chat 共用）：零權限擋全部、全域基礎設施需萬用讀取、異動需 admin
    from app.mcp.tools import authorize_tool
    denied = await authorize_tool(session, user, name)
    if denied is not None:
        raise IPAMToolError(denied)
    from app.mcp.tools import call_tool
    return await call_tool(session, user, name, arguments)


def _is_notification(body: dict[str, Any]) -> bool:
    method = body.get("method") or ""
    return "id" not in body or method.startswith("notifications/")


async def process_message(body: dict[str, Any], user, *, readonly: bool = False,  # type: ignore[no-untyped-def]
                          origin: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """處理單筆 JSON-RPC 訊息；notification 回 None（不回應）。HTTP 與 stdio 共用。
    readonly=True（對外 MCP 金鑰）時，工具清單隱藏、且呼叫一律擋下會異動資料的工具。
    `origin`：{channel, ip, user_agent}，寫進異動工具的稽核記錄。"""
    if not isinstance(body, dict):
        return {"jsonrpc": "2.0", "id": None,
                "error": {"code": -32600, "message": "Invalid Request"}}
    if _is_notification(body):
        return None  # notifications/initialized、notifications/cancelled… 一律忽略

    rid = body.get("id")
    method = body.get("method")
    params = body.get("params") or {}

    try:
        if method == "initialize":
            ver = params.get("protocolVersion")
            result = {
                "protocolVersion": ver if ver in _SUPPORTED_PROTOCOLS else DEFAULT_PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "jt-ipam", "version": __version__},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            from app.mcp.tools import MUTATING_TOOLS, allowed_tool_names
            async with SessionLocal() as s:
                allowed = await allowed_tool_names(s, user)
            if readonly:
                # 唯讀金鑰：把異動工具從清單拿掉（None＝全部 → 全部扣掉異動）
                base = set(TOOLS) if allowed is None else set(allowed)
                allowed = base - MUTATING_TOOLS
            result = {"tools": _build_tool_list(allowed)}
        elif method == "tools/call":
            name = params.get("name")
            arguments = params.get("arguments") or {}
            if not isinstance(name, str):
                raise IPAMToolError("params.name is required")
            async with SessionLocal() as s:
                tool_result = await _dispatch_call(name, arguments, user, s, readonly=readonly)
                from app.mcp.tools import MUTATING_TOOLS, describe_action
                if name in MUTATING_TOOLS:
                    # 異動要留稽核（與 AI 對話按確認後的 ai_tool_exec 對齊）。以前走 MCP 的寫入什麼都沒記：
                    # 用 admin 權杖從外部建子網路、改 IP，稽核記錄裡看不到（2026-09-30 盤點 API 手冊時抓到）
                    from app.core.audit import append_audit
                    o = origin or {}
                    await append_audit(
                        s, actor_user_id=str(user.id), actor_ip=o.get("ip"),
                        actor_user_agent=o.get("user_agent"), object_type="ai", object_id=None,
                        action="mcp_tool_exec",
                        diff={"tool": name, "summary": await describe_action(user, name, arguments),
                              "channel": o.get("channel") or "mcp"},
                        request_id=None)
                await s.commit()   # 寫入類工具要 commit，否則 async with 結束會回滾
            result = {
                "content": [{"type": "text", "text": _safe_json(tool_result)}],
                "isError": False,
            }
        else:
            return {"jsonrpc": "2.0", "id": rid,
                    "error": {"code": -32601, "message": f"Method not found: {method}"}}
    except IPAMToolError as exc:
        # 工具層錯誤：照 MCP 慣例包成 isError result（不是 protocol error）
        return {"jsonrpc": "2.0", "id": rid,
                "result": {"content": [{"type": "text", "text": str(exc)}], "isError": True}}
    except Exception as exc:
        return {"jsonrpc": "2.0", "id": rid,
                "error": {"code": -32603, "message": f"Internal error: {exc.__class__.__name__}"}}

    return {"jsonrpc": "2.0", "id": rid, "result": result}


def _extract_token(request: Request) -> str:
    return (
        request.headers.get("x-auth-token")
        or request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    )


async def _load_principal(user_id: str):  # type: ignore[no-untyped-def]
    """對外 MCP 金鑰所代表的身份（須仍為啟用中的帳號）。"""
    from app.models.user import User
    try:
        uid = uuid.UUID(user_id)
    except (ValueError, TypeError):
        return None
    async with SessionLocal() as session:
        user = await session.get(User, uid)
        if user is None or not user.is_active:
            return None
        return user


def build_mcp_app() -> FastAPI:
    """掛在 /mcp 的 Streamable-HTTP 子應用。

    MCP 用 JSON-RPC（initialize → tools/list → tools/call）探索工具，**不是** OpenAPI；
    FastAPI 自動產生的 /openapi.json、/docs 對 MCP client 無意義且未經認證，故一律關閉。
    """
    sub = FastAPI(
        title="jt-ipam MCP", description="Model Context Protocol server", version=__version__,
        docs_url=None, redoc_url=None, openapi_url=None,
    )

    @sub.post("/")
    @sub.post("/messages")   # 舊路徑相容
    async def streamable_post(request: Request) -> Response:
        # 對外提供 MCP 是 opt-in：管理員未在「管理 → LLM / AI」打開就一律拒絕（deny by default）
        from app.services.system_config import get_llm_config
        async with SessionLocal() as _s:
            mcfg = await get_llm_config(_s)
        if not mcfg.mcp_external_enabled:
            return JSONResponse({"jsonrpc": "2.0", "id": None,
                                 "error": {"code": -32001, "message": "MCP external access is disabled"}},
                                status_code=403)
        token = _extract_token(request)
        if not token:
            return JSONResponse({"jsonrpc": "2.0", "id": None,
                                 "error": {"code": -32001, "message": "X-Auth-Token required"}},
                                status_code=401)
        # 兩種認證：① 對外唯讀 MCP 金鑰（jtmcp_…，擋異動工具）② 既有 API 權杖（依該使用者權限）
        user = None
        readonly = by_key = False
        from app.services.system_config import mcp_key_valid
        if mcp_key_valid(mcfg, token):          # 含到期檢查（過期的金鑰當成無效）
            user = await _load_principal(mcfg.mcp_principal_user_id)
            readonly = by_key = True
            await _limit(f"mcp_key:{mcfg.mcp_principal_user_id}")
            # 最後使用時間（設定頁顯示；重產前看得出還有沒有用戶端在用）。記不下來不影響請求本身
            try:
                from app.services.system_config import record_mcp_key_use
                async with SessionLocal() as _s:
                    await record_mcp_key_use(_s, mcfg.mcp_api_key_id, request.client.host if request.client else None)
            except Exception:  # pragma: no cover - 防護
                pass
        if user is None:
            # 一般 API 權杖：唯讀 scope 的 token 同樣進 readonly 模式
            user, readonly = await resolve_token(token)
        if user is None:
            return JSONResponse({"jsonrpc": "2.0", "id": None,
                                 "error": {"code": -32001, "message": "invalid or expired token"}},
                                status_code=401)
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"jsonrpc": "2.0", "id": None,
                                 "error": {"code": -32700, "message": "Parse error"}},
                                status_code=400)

        batch = isinstance(payload, list)
        messages = payload if batch else [payload]
        if len(messages) > MAX_BATCH:
            return JSONResponse({"jsonrpc": "2.0", "id": None,
                                 "error": {"code": -32600, "message": f"At most {MAX_BATCH} messages in one batch"}},
                                status_code=400)
        has_initialize = any(isinstance(m, dict) and m.get("method") == "initialize" for m in messages)

        # 第一筆在認證時算過了；其餘每一筆先算完才開始執行（做到一半才被擋，前面已經寫入的就會被重送一次）
        for _ in messages[1:]:
            if by_key:
                await _limit(f"mcp_key:{mcfg.mcp_principal_user_id}")
            else:
                await resolve_token(token)
        responses: list[dict[str, Any]] = []
        origin = {"channel": "mcp-http", "ip": request.client.host if request.client else None,
                  "user_agent": request.headers.get("user-agent")}
        for m in messages:
            resp = await process_message(m, user, readonly=readonly, origin=origin)
            if resp is not None:
                responses.append(resp)

        headers = {}
        if has_initialize:
            headers["Mcp-Session-Id"] = uuid.uuid4().hex

        if not responses:
            # 全是 notification → 202 Accepted，無 body
            return Response(status_code=202, headers=headers)
        out: Any = responses if batch else responses[0]
        return JSONResponse(out, headers=headers)

    @sub.get("/")
    async def streamable_get() -> Response:
        # 本服務不提供 server→client SSE 串流（規範允許 server 回 405）
        return Response(status_code=405, headers={"Allow": "POST, DELETE"})

    @sub.delete("/")
    async def streamable_delete() -> Response:
        # 無狀態：沒有要清的 session，直接回 204
        return Response(status_code=204)

    return sub


def _safe_json(obj: Any) -> str:
    import json
    return json.dumps(obj, ensure_ascii=False, default=str)
