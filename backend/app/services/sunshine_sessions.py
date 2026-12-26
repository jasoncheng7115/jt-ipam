"""Sunshine 連線的租約、上限與收尾。

一筆 SunshineSession 同時是三件事：連線紀錄、「這台 PC 有人在用」的鎖、以及「PC 上的程式還沒結束」的待辦。
都放資料庫，所以多個行程、重啟都不會漏：

- 持有連線的行程每秒更新 heartbeat_at，並順便看有沒有人要它停（stop_reason）；15 秒沒更新就當它不在了
- 同一台 PC 同時一條、每人一條、全站有上限。同一個人重新開（重新整理、換裝置）會接手自己的舊連線
- 中斷連線時 Sunshine **不會**自己結束程式，虛擬螢幕也不會還原。quit_at 到了由 sweep() 結束它，
  結束前一定先確認在跑的是 jt-ipam 啟動的那一個：別人用原生 Moonlight 開的不可以關
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import SessionLocal
from app.core.ui_error import UiError
from app.models.address import IPAddress
from app.models.sunshine import LIVE_STATUSES, OPEN_STATUSES, SunshineHost, SunshineSession
from app.models.user import User
from app.services import sunshine
from app.services import sunshine_gateway as gw

log = logging.getLogger("jt_ipam.sunshine")

STALE_AFTER = timedelta(seconds=15)
RESERVE_FOR = timedelta(seconds=60)
SUPERSEDE_WAIT = 8.0                 # 等自己的舊連線讓出來（經由轉送節點的每 2 秒才問一次）
CANCEL_WAIT = 10.0                   # 結束程式後，等 PC 回報沒有執行中的項目
GIVE_UP_AFTER = timedelta(hours=24)
KEEP_HISTORY = timedelta(days=90)
_NOTIFY_AT = 3                       # PC 連得到卻連續幾次結束不了，就通知管理員
#: 不留寬限、馬上結束 PC 上的程式
IMMEDIATE = frozenset({"user_quit", "revoked", "admin", "removed"})


class SessionError(UiError):
    def __init__(self, code: str, **params: Any) -> None:
        super().__init__(code, code=code, **params)


# ── 預約 ──

async def reserve(session: AsyncSession, *, user: User, ip: IPAddress, profile: str,
                  request_id: uuid.UUID) -> SunshineSession:
    """建立一筆預約（還不佔用 PC）。同一個 request_id 重送會拿到同一筆，不會多開一條。"""
    host = await sunshine.host_for(session, ip.id)
    app = next((a for a in (host.apps or []) if a.get("id") == profile), None) if host else None
    if host is None or app is None:
        raise SessionError("sun_not_permitted")
    problem = sunshine.binding_problem(host, ip)
    if problem:
        raise SessionError(problem)
    await session.execute(insert(SunshineSession).values(
        id=uuid.uuid4(), host_id=host.id, address_id=ip.id, user_id=user.id, address=sunshine.address_of(ip),
        username=user.username, host_name=host.host_name, host_unique_id=host.host_unique_id,
        gateway_host_id=host.gateway_host_id, request_id=request_id, profile_id=profile, app_id=app["app_id"],
        app_name=app["name"], end_mode=app["end_mode"], keep_seconds=app["keep_seconds"], status="reserved",
    ).on_conflict_do_nothing(index_elements=["user_id", "request_id"]))
    row = (await session.execute(select(SunshineSession).where(
        SunshineSession.user_id == user.id, SunshineSession.request_id == request_id,
    ).execution_options(populate_existing=True))).scalar_one()
    if row.status != "reserved" or row.address_id != ip.id or row.profile_id != profile:
        raise SessionError("sun_ticket_invalid")
    return row


def _close(row: SunshineSession, reason: str, now: datetime, *, status: str = "closed") -> None:
    row.status, row.ended_at, row.end_reason = status, now, reason
    if row.app_open:
        row.quit_at = now if row.stop_quit or reason in IMMEDIATE else now + timedelta(seconds=row.keep_seconds)


async def _close_stale(session: AsyncSession, now: datetime) -> None:
    for r in (await session.execute(select(SunshineSession).where(
            SunshineSession.status.in_(LIVE_STATUSES), SunshineSession.heartbeat_at < now - STALE_AFTER,
    ).with_for_update(skip_locked=True))).scalars():      # 正被鎖著的就是有人在用
        _close(r, "lost", now)
    await session.flush()                             # 先放掉唯一鍵，再讓別筆佔用


# ── 佔用 PC ──

async def claim(session_id: uuid.UUID, user_id: uuid.UUID) -> SunshineSession:
    """票證兌換之後取得 PC 的使用權。成功後呼叫端要每秒 beat()。"""
    deadline = time.monotonic() + SUPERSEDE_WAIT
    while True:
        async with SessionLocal() as s:
            # 跨行程排隊：容量與「每人一條」都要看全部的連線，逐列鎖不夠
            await s.execute(text("SELECT pg_advisory_xact_lock(hashtext('sunshine-claim'))"))
            now = datetime.now(UTC)
            await _close_stale(s, now)
            row = await s.get(SunshineSession, session_id, with_for_update=True)
            if row is None or row.user_id != user_id or row.status != "reserved" or row.created_at < now - RESERVE_FOR:
                await s.commit()
                raise SessionError("sun_ticket_invalid")
            live = (await s.execute(select(SunshineSession).where(
                SunshineSession.status.in_(LIVE_STATUSES)).order_by(SunshineSession.id).with_for_update())).scalars().all()
            same_pc = next((r for r in live if r.host_unique_id == row.host_unique_id), None)
            error: SessionError | None = None
            if same_pc is not None and same_pc.user_id == user_id:
                same_pc.stop_reason = same_pc.stop_reason or "superseded"
                if time.monotonic() > deadline:
                    error = SessionError("sun_busy")
            elif same_pc is not None:
                error = SessionError("sun_busy", user=same_pc.username)
            elif any(r.user_id == user_id for r in live) or len(live) >= (await sunshine.load_settings(s)).capacity:
                error = SessionError("sun_capacity")
            else:
                row.status, row.heartbeat_at = "connecting", now
                await s.commit()
                return row
            if error is not None:
                _close(row, error.code or "", now, status="failed")
            await s.commit()
            if error is not None:
                raise error
        await asyncio.sleep(0.2)


async def prepare(session_id: uuid.UUID) -> bool:
    """啟動前確認 PC 的狀態；回傳是否接續自己留著的程式（False＝全新啟動）。

    Gateway 遇到 PC 上已經有東西在跑時會**直接接上去**，不管是不是要求的那一個，所以一定要先看。
    """
    async with SessionLocal() as s:
        row = await s.get(SunshineSession, session_id, with_for_update=True)
        if row is None or row.status not in LIVE_STATUSES:
            raise SessionError("sun_ticket_invalid")
        # 先鎖住還沒結束的項目再問 PC：背景工作可能正在結束它，要等它做完看到的才準
        ours = (await s.execute(select(SunshineSession).where(
            SunshineSession.host_unique_id == row.host_unique_id, SunshineSession.app_open.is_(True),
            SunshineSession.id != row.id).order_by(SunshineSession.created_at.desc()).with_for_update())).scalars().all()
        info = await gw.host(row.gateway_host_id)
        if not info.online:
            pc = await s.get(SunshineHost, row.host_id) if row.host_id else None
            raise SessionError(await sunshine.why_offline(row.address, pc.base_port) if pc else "sun_host_unreachable")
        if info.paired and info.unique_id != row.host_unique_id:
            host = await s.get(SunshineHost, row.host_id) if row.host_id else None
            if host is not None:
                sunshine.freeze(host, "host_changed")
                await s.commit()
            raise SessionError("sun_not_paired")
        if not info.paired:
            raise SessionError("sun_not_paired")
        resume = False
        if info.current_game:
            mine = ours[0] if ours else None
            if mine is None or mine.app_id != info.current_game:
                raise SessionError("sun_busy")        # 別的裝置在用，不搶也不關
            if mine.user_id != row.user_id:
                # 別人中斷之後保留著的（遊戲可能還沒存檔），保留期內不動它
                raise SessionError("sun_busy", user=mine.username)
            if mine.app_id == row.app_id:
                resume = True
            elif not await _cancel(row.gateway_host_id):
                raise SessionError("sun_start_failed", detail="the previous application could not be ended")
        for r in ours:
            r.app_open, r.quit_at = False, None
        row.app_open, row.started_at = True, datetime.now(UTC)   # 先記下來：啟動到一半失敗也會被收掉
        await s.commit()
        return resume


async def _cancel(gateway_host_id: int) -> bool:
    """結束執行中的程式並等 PC 確認。**呼叫前要先確認那是 jt-ipam 啟動的。**"""
    await gw.cancel(gateway_host_id)
    deadline = time.monotonic() + CANCEL_WAIT
    while True:
        info = await gw.host(gateway_host_id)
        if info.online and not info.current_game:
            return True
        if time.monotonic() > deadline:
            return False
        await asyncio.sleep(0.5)


# ── 連線期間 ──

@dataclass(frozen=True)
class Stop:
    reason: str
    quit: bool


async def beat(session_id: uuid.UUID) -> Stop | None:
    """續租；回傳有沒有人要這條連線停。這筆已經被當成斷線收掉的話也要停。"""
    async with SessionLocal() as s:
        got = (await s.execute(update(SunshineSession).where(
            SunshineSession.id == session_id, SunshineSession.status.in_(LIVE_STATUSES),
        ).values(heartbeat_at=datetime.now(UTC)).returning(
            SunshineSession.stop_reason, SunshineSession.stop_quit))).first()
        await s.commit()
    if got is None:
        return Stop("lost", False)
    return Stop(got[0], got[1]) if got[0] else None


#: 別的地方要這條停的原因 → 給瀏覽器看的
_SHOWN = {"superseded": "superseded", "admin": "admin", "revoked": "revoked", "removed": "revoked"}


def stop_answer(stop: Stop) -> tuple[str, str | None, bool]:
    """（記在紀錄裡的原因, 給瀏覽器看的, 可不可以再接續）。沒有給瀏覽器看的＝直接關閉，播放器會自己重連。"""
    if stop.reason == "user":                         # 自己在連線列表按的
        return ("user_quit" if stop.quit else "left"), "user", not stop.quit
    shown = _SHOWN.get(stop.reason)
    return (stop.reason if shown else "lost"), shown, False


async def record(session_id: uuid.UUID, **values: Any) -> None:
    """更新狀態、協商結果或統計（只限還在進行中的）。"""
    async with SessionLocal() as s:
        await s.execute(update(SunshineSession).where(
            SunshineSession.id == session_id, SunshineSession.status.in_(LIVE_STATUSES)).values(**values))
        await s.commit()


async def finish(session_id: uuid.UUID, reason: str, *, failed: bool = False) -> None:
    async with SessionLocal() as s:
        await finish_in(s, session_id, reason, failed=failed)
        await s.commit()


async def finish_in(s: AsyncSession, session_id: uuid.UUID, reason: str, *, failed: bool = False) -> SunshineSession | None:
    row = await s.get(SunshineSession, session_id, with_for_update=True, populate_existing=True)
    if row is not None and row.status in LIVE_STATUSES:
        _close(row, reason, datetime.now(UTC), status="failed" if failed else "closed")
    return row


# ── 背景收尾（每個行程都跑，靠列鎖不重複）──

async def sweep() -> None:
    now = datetime.now(UTC)
    async with SessionLocal() as s:
        await _close_stale(s, now)
        await s.execute(update(SunshineSession).where(
            SunshineSession.status == "reserved", SunshineSession.created_at < now - RESERVE_FOR,
        ).values(status="expired", ended_at=now, end_reason="unused"))
        await s.commit()
        due = (await s.execute(select(SunshineSession.id).where(
            SunshineSession.app_open.is_(True), SunshineSession.quit_at <= now,
            SunshineSession.status.not_in(LIVE_STATUSES)).order_by(SunshineSession.quit_at).limit(20))).scalars().all()
    for session_id in due:
        try:
            await _quit(session_id)
        except Exception:                             # 一台 PC 的問題不可以擋住其他台
            log.exception("sunshine: ending the application failed")


async def _quit(session_id: uuid.UUID) -> None:
    async with SessionLocal() as s:
        row = (await s.execute(select(SunshineSession).where(
            SunshineSession.id == session_id, SunshineSession.app_open.is_(True),
            SunshineSession.status.not_in(LIVE_STATUSES)).with_for_update(skip_locked=True))).scalar_one_or_none()
        now = datetime.now(UTC)
        if row is None or row.quit_at is None or row.quit_at > now:
            return
        if (await s.execute(select(SunshineSession.id).where(
                SunshineSession.host_unique_id == row.host_unique_id,
                SunshineSession.status.in_(LIVE_STATUSES)).limit(1))).first():
            return                                    # 有人正在連這台：由它決定接手還是拒絕，下一輪再看
        since = now - (row.ended_at or now)
        ended = False
        failed = False
        try:
            info = await gw.host(row.gateway_host_id)
            if not info.online:
                row.quit_error = "sun_host_unreachable"
            elif not info.paired:
                row.quit_error, failed = "sun_not_paired", True
            elif (info.unique_id != row.host_unique_id or not info.current_game
                  or info.current_game != row.app_id):
                row.app_open = False                  # 已經結束，或在跑的不是我們開的
            elif await _cancel(row.gateway_host_id):
                row.app_open, ended = False, True
            else:
                row.quit_error, failed = "quit_failed", True
        except gw.GatewayError as exc:
            row.quit_error = exc.code
        if not row.app_open:
            row.quit_at, row.quit_error = None, None
        elif since > GIVE_UP_AFTER:
            row.app_open, row.quit_at = False, None
            log.warning("sunshine: gave up ending %s on %s (%s)", row.app_name, row.address, row.quit_error)
        else:
            row.quit_attempts += int(failed)
            row.quit_at = now + timedelta(seconds=max(5.0, min(300.0, since.total_seconds() / 4)))
        if ended:
            await _audit(s, row, "sunshine.app_ended", {"app": row.app_name, "after": row.end_reason})
        if failed and row.quit_attempts == _NOTIFY_AT:
            await _notify(s, row)
        await s.commit()


async def _audit(s: AsyncSession, row: SunshineSession, action: str, diff: dict[str, Any]) -> None:
    from app.core.audit import append_audit
    await append_audit(s, actor_user_id=None, actor_ip=None, actor_user_agent=None, object_type="ip",
                       object_id=str(row.address_id) if row.address_id else None, action=action, request_id=None,
                       diff={"session_id": str(row.id), "address": row.address, "host_name": row.host_name,
                             "user": row.username, **diff})


async def _notify(s: AsyncSession, row: SunshineSession) -> None:
    from app.services.notification import notify_admins_event
    pc = row.host_name or row.address
    await notify_admins_event(
        s, event="sunshine.quit_failed", severity="warning",
        title=f"{pc} 上的「{row.app_name}」結束不了", body="PC 的螢幕可能還沒恢復，請到那台 PC 上確認。",
        title_key="notif.sunshine_quit_failed", body_key="notif.sunshine_quit_failed_body",
        params={"pc": pc, "address": row.address, "app": row.app_name},
        object_type="ip", object_id=row.address_id, link=f"/addresses/{row.address_id}" if row.address_id else None)


async def reconcile(redis: Any) -> None:
    """清掉 Gateway 上沒有人用的配對（解除配對、IP 或 PC 設定被刪掉之後），以及過期的連線紀錄。"""
    async with SessionLocal() as s:
        await s.execute(text("DELETE FROM sunshine_sessions WHERE created_at < :t AND NOT app_open"
                             " AND status NOT IN ('connecting', 'active')"),
                        {"t": datetime.now(UTC) - KEEP_HISTORY})
        await s.commit()
    if not gw.installed():
        return
    known = await gw.host_ids()                       # 先問 Gateway 再查資料庫：中間剛配對好的不會被誤刪
    async with SessionLocal() as s:
        used = set((await s.execute(select(SunshineHost.gateway_host_id).where(
            SunshineHost.gateway_host_id.is_not(None), SunshineHost.pair_state != "unpaired"))).scalars())
        used |= set((await s.execute(select(SunshineSession.gateway_host_id).where(
            SunshineSession.app_open.is_(True)
            | SunshineSession.status.in_(OPEN_STATUSES)))).scalars())
        for host_id in known - used:
            if await redis.get(f"sun:pair-host:{host_id}"):
                continue                              # 正在配對
            await gw.delete_host(host_id)
            await s.execute(update(SunshineHost).where(
                SunshineHost.gateway_host_id == host_id, SunshineHost.pair_state == "unpaired",
            ).values(gateway_host_id=None))
        await s.commit()
