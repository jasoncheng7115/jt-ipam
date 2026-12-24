"""Sunshine Gateway 的 CLI —— 安裝／升級腳本與 doctor 用：以後端的身分登入一次，確認真的能用。

    python -m app.cli.sunshine_gateway check

第一次登入會在 Gateway 建立它的管理帳號，所以安裝時一定要由這裡先登入。
"""
from __future__ import annotations

import asyncio
import sys

from app.services import sunshine_gateway as gw


async def _check() -> int:
    if not gw.installed():
        print("not installed")
        return 2
    try:
        await gw.ping()
    except gw.GatewayError as exc:
        print(f"error\t{exc.reason}")
        return 1
    print("ok")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] != ["check"]:
        sys.exit("usage: python -m app.cli.sunshine_gateway check")
    sys.exit(asyncio.run(_check()))
