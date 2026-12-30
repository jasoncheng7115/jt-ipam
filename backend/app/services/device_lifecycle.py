"""裝置的資產生命週期：保固、停止支援與更換期限到期前提醒管理員。

門檻 90／30／7 天（要更換的東西從 30 天起）與到期當天各一次，同一個日期的同一個門檻只提醒一次，所以排程每輪都可以呼叫。
同一批採購的設備常常同一天到期，所以每一輪合成**一則**通知（列出幾台與最近的幾個名稱），不是一台一則。
已除役的不提醒；早就過期的（匯入舊資料時很多）也不補發，在裝置清單用「已過期」篩選看。

通知事件：`device.lifecycle`（通知設定頁可以關、可以加 Email 與其他管道）。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.device import Device

THRESHOLDS = (90, 30, 7, 0)
SOON_DAYS = THRESHOLDS[0]
EVENT = "device.lifecycle"
STATE_KEY = "device_lifecycle_notified"
#: 欄位 → 幾天前開始提醒。要更換的東西（電池、零食包）本來就放不久，三個月前就提醒太早
KINDS = {"warranty_until": SOON_DAYS, "support_until": SOON_DAYS, "expires_on": 30}
#: 通知裡最多列幾個名稱
_NAMES = 5


def due_condition(due: str, today: date) -> ColumnElement[bool]:
    """裝置清單的篩選條件（soon／expired／missing），都不含已除役。"""
    cols = {getattr(Device, k): days for k, days in KINDS.items()}
    if due == "soon":
        cond = or_(*(c.between(today, today + timedelta(days=days)) for c, days in cols.items()))
    elif due == "expired":
        cond = or_(*(c < today for c in cols))
    else:
        cond = and_(*(c.is_(None) for c in cols))
    return and_(cond, Device.lifecycle != "retired")


def bucket(until: date, today: date, soon: int = SOON_DAYS) -> int | None:
    """落在哪個門檻；還沒到 `soon` 天內、或已經過期超過一天回 None。"""
    days = (until - today).days
    if days > soon or days < -1:
        return None
    return min(t for t in THRESHOLDS if days <= t)


@dataclass
class Due:
    name: str
    kind: str
    until: date
    days: int


async def _state(session: AsyncSession) -> tuple[Any, dict[str, int]]:
    from app.models.system_setting import SystemSetting
    row = await session.get(SystemSetting, STATE_KEY)
    return row, (dict(row.value) if row is not None and isinstance(row.value, dict) else {})


async def check_device_lifecycle(session: AsyncSession, *, today: date | None = None) -> dict[str, int]:
    """提醒即將到期的保固、停止支援與更換期限。回傳 {checked, notified}（notified＝這次提醒了幾個日期）。"""
    from app.models.system_setting import SystemSetting
    from app.models.user import User
    from app.services.domains import today as local_today
    from app.services.notification import email_users, push_notification
    from app.services.notify_channels import broadcast_channels
    from app.services.system_config import get_notification_matrix, notify_wanted

    ch = (await get_notification_matrix(session)).get(EVENT, {"in_app": True, "email": False})
    if not notify_wanted(ch):
        return {"checked": 0, "notified": 0}
    today = today or local_today()
    rows = (await session.execute(
        select(Device.id, Device.name, *(getattr(Device, k) for k in KINDS))
        .where(Device.lifecycle != "retired",
               or_(*(getattr(Device, k).between(today - timedelta(days=1), today + timedelta(days=days)) for k, days in KINDS.items())))
        .order_by(Device.name))).all()

    row, state = await _state(session)
    live: dict[str, int] = {}
    new: list[Due] = []
    for r in rows:
        for kind, soon in KINDS.items():
            until = getattr(r, kind)
            b = bucket(until, today, soon) if until is not None else None
            if b is None:
                continue
            key = f"{r.id}:{kind}:{until.isoformat()}"
            live[key] = b
            if state.get(key) != b:
                new.append(Due(r.name, kind, until, max((until - today).days, 0)))
    if new:
        new.sort(key=lambda d: (d.until, d.name))
        names = list(dict.fromkeys(d.name for d in new))
        listed = "、".join(names[:_NAMES]) + (" …" if len(names) > _NAMES else "")
        first = new[0]
        params = {"count": len(names), "names": listed, "date": first.until.isoformat(), "days": first.days}
        title = f"{len(names)} 台裝置的保固、支援或更換期限即將到期"
        body = f"{listed}。最早的在 {params['date']}（剩 {first.days} 天）。"
        link = "/devices?due=soon"
        admins = list((await session.execute(
            select(User).where(User.is_admin.is_(True), User.is_active.is_(True)))).scalars())
        if ch.get("in_app"):
            for u in admins:
                await push_notification(
                    session, user_id=u.id, title=title, body=body, severity="warning", link=link,
                    title_key="notif.device_lifecycle", body_key="notif.device_lifecycle_body", params=params)
        if ch.get("email"):
            await email_users(session, [u.email for u in admins if u.email], f"[jt-ipam] {title}", body, link=link)
        await broadcast_channels(session, subject=title, text=body, link=link, severity="warning", event=EVENT)
    if live != state:
        if row is None:
            session.add(SystemSetting(key=STATE_KEY, value=live))
        else:
            row.value = live
        await session.flush()
    return {"checked": len(rows), "notified": len(new)}
