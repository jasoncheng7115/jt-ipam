"""「這個位址屬於 DHCP」的查詢條件（IP 異動記錄的「排除 DHCP」）。

範圍歸屬與 IP 清單的「DHCP 範圍」標示同一套（dhcp_usage.pool_subnet）：認子網路，重疊網段判斷不了的
集區不算，另一個單位的集區不會影響這邊的位址。
"""
from __future__ import annotations

import ipaddress
import uuid
from typing import Any

from sqlalchemy import ColumnElement, and_, cast, column, func, or_, select
from sqlalchemy.dialects.postgresql import ARRAY, INET, UUID
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.address import IPAddress
from app.models.dhcp import DHCPPoolRange
from app.models.ip_change_log import IPChangeLog
from app.services.dhcp_usage import pool_subnet
from app.services.ip_ranges import manual_dhcp_pools

#: 只做 DHCP 的整合：它們回報的異動就是 DHCP 上的異動
DHCP_SOURCES = ("kea_dhcp", "isc_dhcp", "windows_dhcp")


async def dhcp_ranges_by_subnet(session: AsyncSession) -> list[tuple[uuid.UUID, str, str]]:
    """每個子網路的 DHCP 範圍（整合同步的集區＋手動範圍）：(子網路, 起, 迄)。"""
    out: set[tuple[uuid.UUID, str, str]] = set()
    pools: list[Any] = [*(await session.execute(select(DHCPPoolRange))).scalars().all(),
                        *await manual_dhcp_pools(session)]
    for pool in pools:
        try:
            # 整合同步來的是文字欄位：壞掉的一筆略過，不可以讓查詢失敗
            lo, hi = ipaddress.ip_address(str(pool.start_ip)), ipaddress.ip_address(str(pool.end_ip))
        except ValueError:
            continue
        if lo.version != hi.version or int(lo) > int(hi):
            continue
        sid = await pool_subnet(session, pool)
        if sid is not None:
            out.add((sid, str(lo), str(hi)))
    return sorted(out, key=str)


async def change_log_not_dhcp(session: AsyncSession, ip_inet: ColumnElement[Any]) -> list[ColumnElement[bool]]:
    """異動記錄不屬於 DHCP 的條件（全部成立才算）。`ip_inet` 是轉成 inet 的位址（不是位址的要是 NULL）。

    分成各自獨立的 NOT EXISTS：PostgreSQL 才能用 anti join 整批比對，包進同一個 OR 或 CASE 會變成逐筆查。
    位址看不懂或子網路已刪除時 NOT EXISTS 成立，記錄會留著。
    """
    conds: list[ColumnElement[bool]] = [
        IPChangeLog.source.not_in(DHCP_SOURCES),
        ~select(IPAddress.id).where(
            IPAddress.id == IPChangeLog.ip_id,
            or_(IPAddress.in_dhcp_lease.is_(True), IPAddress.dhcp_reserved.is_(True))).exists(),
    ]
    ranges = await dhcp_ranges_by_subnet(session)
    if ranges:
        # 陣列參數：範圍再多也只有三個綁定參數（逐段寫 OR 會撞到 32767 個參數的上限）
        r = func.unnest(
            cast([x[0] for x in ranges], ARRAY(UUID(as_uuid=True))),
            cast([x[1] for x in ranges], ARRAY(INET)),
            cast([x[2] for x in ranges], ARRAY(INET)),
        ).table_valued(column("sid", UUID(as_uuid=True)), column("lo", INET), column("hi", INET),
                       name="dhcp_r").render_derived()
        conds.append(~select(r.c.sid).where(
            and_(r.c.sid == IPChangeLog.subnet_id, ip_inet.between(r.c.lo, r.c.hi))).exists())
    return conds
