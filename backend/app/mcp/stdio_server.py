"""stdio MCP transport — 給本機啟動的 client（Claude Desktop、mcp CLI…）。

執行：`python -m app.mcp.stdio_server`
認證：環境變數 `JT_IPAM_MCP_TOKEN`（或 `JT_IPAM_API_TOKEN`）帶 jt_ API token。
另需正確的 DB/環境變數（如 source /etc/jt-ipam/backend.env）才能連到 jt-ipam 資料庫。

協定：讀 stdin 的 newline-delimited JSON-RPC 2.0，dispatch 後把回應寫到 stdout
（與 Streamable HTTP 共用 `app.mcp.server.process_message`）。notification 不回應。
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from typing import Any

from fastapi import HTTPException

#: stdio 模式的稽核來源（跑在 jt-ipam 主機上，沒有遠端位址）
_ORIGIN = {"channel": "mcp-stdio", "ip": None, "user_agent": None}


def _write(obj: Any) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, default=str) + "\n")
    sys.stdout.flush()


async def _amain() -> int:
    from app.mcp.server import process_message, resolve_token

    token = os.environ.get("JT_IPAM_MCP_TOKEN") or os.environ.get("JT_IPAM_API_TOKEN") or ""
    if not token:
        print("stdio MCP: set JT_IPAM_MCP_TOKEN (a jt_ API token)", file=sys.stderr, flush=True)
        return 1
    user, readonly = await resolve_token(token)
    if user is None:
        print("stdio MCP: invalid or expired token", file=sys.stderr, flush=True)
        return 1

    while True:
        line = await asyncio.to_thread(sys.stdin.readline)
        if line == "":            # EOF → client 關閉
            break
        line = line.strip()
        if not line:
            continue
        try:
            body = json.loads(line)
        except json.JSONDecodeError:
            _write({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
            continue
        # 每個請求重新確認權杖與帳號：連線開著的時候權杖可能過期、被撤銷，帳號可能被停用或降權
        try:
            user, readonly = await resolve_token(token)
        except HTTPException as exc:          # 超過每分鐘次數：這個請求回錯誤，連線留著
            err = {"code": -32000, "message": str(exc.detail), "data": {"retry_after": (exc.headers or {}).get("Retry-After")}}
            outs = [{"jsonrpc": "2.0", "id": m["id"], "error": err} for m in (body if isinstance(body, list) else [body])
                    if isinstance(m, dict) and m.get("id") is not None]
            if outs:
                _write(outs if isinstance(body, list) else outs[0])
            continue
        if user is None:
            print("stdio MCP: token expired or revoked", file=sys.stderr, flush=True)
            return 1
        if isinstance(body, list):           # batch
            outs = [r for m in body
                    if (r := await process_message(m, user, readonly=readonly, origin=_ORIGIN)) is not None]
            if outs:
                _write(outs)
        else:
            resp = await process_message(body, user, readonly=readonly, origin=_ORIGIN)
            if resp is not None:
                _write(resp)
    return 0


def main() -> None:
    raise SystemExit(asyncio.run(_amain()))


if __name__ == "__main__":
    main()
