"""公開 DNS 的異動歷史：哪個名稱在什麼時候指到別的地方（使用者 2026-12-22）。

同步時比對「上一次存的」與「這一次讀到的」，以名稱加類型為單位：同一個名稱的 A 換了位址是一筆「變更」，不是一刪一增。
看的是值與有沒有經過代理；TTL 與註解不算。第一次同步只建立基準，不算異動。

Cloudflare 的稽核記錄看得到是誰改的，但要另外一項權限；這裡回答的是「變了什麼、什麼時候」。
"""
from __future__ import annotations

import logging
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Text, cast, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.sqlin import in_values
from app.models.cloudflare import DNSPublicChange
from app.models.dns import PUBLIC_DNS_TYPES, DNSServer, DNSZone

_log = logging.getLogger("jt_ipam.public_dns_changes")

KEEP_DAYS = 90
#: 一筆異動最多留幾個值
MAX_VALUES = 50
#: 七天內已經變了這麼多次的名稱（浮動 IP 的動態 DNS）：照樣記錄，但不再通知
NOISY, NOISY_DAYS = 3, 7
ZONE = "ZONE"
#: 一筆紀錄：名稱、類型、值、有沒有經過代理
Row = tuple[str, str, str, bool]


def _key(name: str, typ: str) -> tuple[str, str]:
    return name.strip().rstrip(".").lower(), typ.upper()


def _state(rows: list[tuple[str, bool]]) -> dict[str, Any]:
    values = sorted({v for v, _p in rows})
    out: dict[str, Any] = {"values": values[:MAX_VALUES], "proxied": any(p for _v, p in rows)}
    if len(values) > MAX_VALUES:
        out["more"] = len(values) - MAX_VALUES
    return out


@dataclass
class ChangeRun:
    """一次同步裡的異動。`active`＝false（第一次同步、不是公開 DNS）時什麼都不記。"""
    server_id: uuid.UUID
    at: datetime
    active: bool
    items: list[DNSPublicChange] = field(default_factory=list)

    @classmethod
    def of(cls, server: DNSServer, at: datetime) -> ChangeRun:
        return cls(server.id, at, server.type in PUBLIC_DNS_TYPES and server.last_sync_at is not None)

    def _add(self, zone: str, name: str, typ: str, before: dict[str, Any] | None, after: dict[str, Any] | None) -> None:
        self.items.append(DNSPublicChange(
            server_id=self.server_id, zone=zone, name=name, type=typ, at=self.at, before=before, after=after,
            change="added" if before is None else "removed" if after is None else "changed"))

    def zone_added(self, zone: str, records: int) -> None:
        if self.active:
            self._add(zone, zone, ZONE, None, {"records": records})

    def zone_removed(self, zone: str, records: int) -> None:
        if self.active:
            self._add(zone, zone, ZONE, {"records": records}, None)

    def records(self, zone: str, before: Iterable[Row], after: Iterable[Row]) -> None:
        """`before`：原本存著的；`after`：這次讀到的。"""
        if not self.active:
            return
        sides: list[dict[tuple[str, str], list[tuple[str, bool]]]] = [{}, {}]
        for side, rows in zip(sides, (before, after), strict=True):
            for name, typ, value, proxied in rows:
                side.setdefault(_key(name, typ), []).append((value, proxied))
        for name, typ in sorted(sides[0].keys() | sides[1].keys()):
            old, new = sides[0].get((name, typ)), sides[1].get((name, typ))
            if old is None or new is None or sorted(set(old)) != sorted(set(new)):
                self._add(zone, name, typ, _state(old) if old else None, _state(new) if new else None)

    async def save(self, session: AsyncSession) -> int:
        session.add_all(self.items)
        await session.flush()
        await session.execute(delete(DNSPublicChange).where(
            DNSPublicChange.server_id == self.server_id, DNSPublicChange.at < self.at - timedelta(days=KEEP_DAYS)))
        return len(self.items)


async def _worth_telling(session: AsyncSession, run: ChangeRun) -> list[str]:
    """要通知的名稱。申請憑證時的驗證紀錄（`_acme-challenge`）每兩個月自己來去一次，不通知。"""
    names = sorted({c.name for c in run.items if not c.name.startswith("_acme-challenge.")})
    if not names:
        return []
    noisy = set((await session.execute(
        select(DNSPublicChange.name).where(
            DNSPublicChange.server_id == run.server_id, in_values(DNSPublicChange.name, names),
            DNSPublicChange.change == "changed", DNSPublicChange.at > run.at - timedelta(days=NOISY_DAYS),
            DNSPublicChange.at < run.at)
        .group_by(DNSPublicChange.name).having(func.count() >= NOISY))).scalars())
    return [n for n in names if n not in noisy]


async def announce(session: AsyncSession, run: ChangeRun, server_name: str) -> None:
    """同步已經存好之後才通知；通知送不出去不影響同步。"""
    names = await _worth_telling(session, run) if run.items else []
    if not names:
        return
    from app.services.notification import notify_admins_event
    shown = "、".join(names[:5]) + ("…" if len(names) > 5 else "")
    await notify_admins_event(
        session, event="public_dns.changed", severity="warning",
        title=f"公開 DNS 有異動：{len(names)} 個名稱（{server_name}）", body=shown,
        link="/attack-surface?tab=changes", object_type="system",
        title_key="notif.public_dns_changed", body_key="notif.public_dns_changed_body",
        params={"n": len(names), "names": shown, "server": server_name})


#: 可以點標題排序的欄位
SORTS = {"at": DNSPublicChange.at, "change": DNSPublicChange.change, "name": func.lower(DNSPublicChange.name),
         "type": DNSPublicChange.type, "server": func.lower(DNSServer.name)}


async def page(session: AsyncSession, *, q: str | None = None, name: str | None = None,
               sort: str | None = None, order: str = "asc", limit: int = 100, offset: int = 0,
               zone_ids: set[uuid.UUID] | None = None) -> dict[str, Any]:
    """`zone_ids`：只看這幾個網域的（依授權過濾）。歷史記的是名稱，所以要伺服器與網域名稱一起比；
    已經移走的網域沒有授權可以對，只有看得到全部的人看得到。"""
    stmt = (select(DNSPublicChange, DNSServer.name).join(DNSServer, DNSServer.id == DNSPublicChange.server_id)
            .where(DNSServer.enabled.is_(True)))
    if zone_ids is not None:
        stmt = stmt.where(select(DNSZone.id).where(
            DNSZone.server_id == DNSPublicChange.server_id, func.lower(DNSZone.name) == func.lower(DNSPublicChange.zone),
            in_values(DNSZone.id, zone_ids)).correlate(DNSPublicChange).exists())
    if name:
        stmt = stmt.where(DNSPublicChange.name == name)
    if text := (q or "").strip().lower():
        like = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(DNSPublicChange.name.ilike(like) | DNSPublicChange.zone.ilike(like)
                          | cast(DNSPublicChange.before["values"], Text).ilike(like)
                          | cast(DNSPublicChange.after["values"], Text).ilike(like))
    total = await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    first = [] if not sort else [SORTS[sort].desc() if order == "desc" else SORTS[sort].asc()]
    rows = (await session.execute(stmt.order_by(
        *first, DNSPublicChange.at.desc(), DNSPublicChange.name, DNSPublicChange.type, DNSPublicChange.id)
        .limit(limit).offset(offset))).all()
    return {"total": total, "keep_days": KEEP_DAYS, "items": [
        {"id": str(c.id), "at": c.at, "server": s, "zone": c.zone, "name": c.name, "type": c.type,
         "change": c.change, "before": c.before, "after": c.after} for c, s in rows]}
