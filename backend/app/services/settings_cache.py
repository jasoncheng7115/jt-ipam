"""系統設定的快取：跟著資料庫工作階段走，不放在模組裡。

正式環境有好幾個後端行程。快取放在模組裡時每個行程各有一份，存檔的那個行程只清得掉自己的，
其他行程最長一分鐘還在用舊設定：剛關掉的功能還開著、剛改的通知管道還寄到舊位址，畫面重新整理
也時好時壞。改成每個請求（一個工作階段）讀一次，下一個請求一定讀到最新的值；同一個工作階段裡
重複問（同步時每一筆都要問來源優先序）不會每次都查資料庫。

長時間的工作階段（同步程序）最久 60 秒重讀一次。
"""

from __future__ import annotations

import time
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

TTL_SECONDS = 60.0
_SLOT = "jt_ipam_settings"


def get(session: AsyncSession, key: str) -> Any | None:
    hit = session.info.get(_SLOT, {}).get(key)
    if hit is None or time.monotonic() - hit[0] >= TTL_SECONDS:
        return None
    return hit[1]


def put(session: AsyncSession, key: str, value: Any) -> None:
    session.info.setdefault(_SLOT, {})[key] = (time.monotonic(), value)


def drop(session: AsyncSession, key: str) -> None:
    session.info.get(_SLOT, {}).pop(key, None)
