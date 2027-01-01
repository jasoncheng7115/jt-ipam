"""API Token 的 scope 檢驗。

目前只支援一個 scope 值 `read`（唯讀）：

- `scopes == []`       → 不限制，沿用該 token 擁有者的 RBAC 權限
- `scopes == ["read"]` → 唯讀，任何會改資料的操作一律 403

其餘值在建立 token 時就被擋掉（見 `schemas/api_token.py`），所以這裡只認 `read`。
之所以「空＝不限制」而不是「空＝什麼都不能做」，是為了讓既有 token 不會因為
這道檢驗上線而全部失效。

要限制 token 只能碰特定物件：另建一個低權限使用者、用 RBAC 授權指定物件，再以該帳號
建立 token。以前有一個 `object_filters` 欄位可以填、卻沒有任何地方讀它（看似限制了其實沒有），
0199 已移除（2026-10-09 合規核對）。
"""

from __future__ import annotations

from collections.abc import Iterable

from fastapi import HTTPException, Request, status

READ_SCOPE = "read"

#: 建立 token 時允許填的 scope 值（其餘一律拒絕，避免出現看似有用其實沒作用的欄位）
ALLOWED_SCOPES: frozenset[str] = frozenset({READ_SCOPE})

#: 不會改資料的 HTTP 方法
SAFE_METHODS: frozenset[str] = frozenset({"GET", "HEAD", "OPTIONS"})

_DENIED = (
    "This API token is read-only (scope 'read'); "
    "it cannot perform operations that change data."
)


def token_is_readonly(scopes: Iterable[str] | None) -> bool:
    """這把 token 是否為唯讀。"""
    return READ_SCOPE in set(scopes or ())


def forbid_readonly_reveal(request: Request) -> None:
    """顯示「可以重複使用的憑證」的 GET 端點用（路由的 dependencies）：唯讀權杖不可以拿到能寫入的金鑰。"""
    token = getattr(request.state, "api_token", None)
    if token is not None and token_is_readonly(token.scopes):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=(
            "This API token is read-only (scope 'read'); it cannot read keys that allow changes."))


def enforce_method_scope(scopes: Iterable[str] | None, method: str) -> None:
    """唯讀 token 碰到會改資料的 HTTP 方法 → 403。

    給 REST（含 phpIPAM 相容層）用；MCP 走 JSON-RPC（永遠是 POST），
    改由 `token_is_readonly()` 決定 readonly 模式、擋下異動類工具。
    """
    if token_is_readonly(scopes) and method.upper() not in SAFE_METHODS:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=_DENIED)
