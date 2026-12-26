"""Sunshine 遠端桌面：全站設定、PC 的設定與檢查、配對。連線的租約與收尾在 sunshine_sessions。

- **可以連的人要另外列**（SunshineGrant）：看得到 IP、可以用 RDP／VNC、是管理員都不自動取得
- 能管理的人＝系統管理員，或對那個子網路有管理權的人；管理權也不等於可以連
- PC 的身分看它配對時的識別（unique_id，連線由 Gateway 以配對憑證驗證），不看 MAC：同一台電腦改接
  無線網路不需要重新配對；換成另一台、IP 改號、改埠都會凍結，等管理的人確認後重新配對
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.core.console_guard import console_target_blocked
from app.core.sqlin import in_values
from app.models.address import IPAddress
from app.models.sunshine import (
    LIVE_STATUSES,
    OPEN_STATUSES,
    SunshineGrant,
    SunshineHost,
    SunshineSession,
)
from app.models.system_setting import SystemSetting
from app.models.user import User
from app.services import sunshine_gateway as gw
from app.services.permission import _user_group_ids, get_object_permission, has_permission

log = logging.getLogger("jt_ipam.sunshine")

SETTINGS_KEY = "sunshine"
#: 配對作業的上限（秒）：在 PC 上輸入 PIN 的時間
PAIR_SECONDS = 120


# ── 全站設定 ──

@dataclass(frozen=True)
class Settings:
    enabled: bool = False
    capacity: int = 1                # 整台 jt-ipam 同時幾路
    idle_minutes: int = 15
    max_minutes: int = 240
    max_fps: int = 30                # 全站的更新率上限；每台 PC 自己的上限再低就照它


#: 各數值的允許範圍（schemas 與這裡共用）
LIMITS = {"capacity": (1, 4), "idle_minutes": (5, 240), "max_minutes": (15, 1440), "max_fps": (30, 240)}


async def load_settings(session: AsyncSession) -> Settings:
    row = await session.get(SystemSetting, SETTINGS_KEY)
    v = row.value if row and isinstance(row.value, dict) else {}
    nums = {}
    for key, (lo, hi) in LIMITS.items():
        x = v.get(key)
        if isinstance(x, int) and not isinstance(x, bool):
            nums[key] = max(lo, min(hi, x))
    return Settings(enabled=v.get("enabled") is True, **nums)


async def save_settings(session: AsyncSession, new: Settings, *, updated_by: uuid.UUID | None) -> None:
    row = await session.get(SystemSetting, SETTINGS_KEY)
    if row is None:
        row = SystemSetting(key=SETTINGS_KEY, value={}, updated_by=updated_by)
        session.add(row)
    row.value, row.updated_by = asdict(new), updated_by
    flag_modified(row, "value")
    if not new.enabled:                               # 關掉＝馬上停，開著的連線與保留中的程式都收掉
        await stop_sessions(session, SunshineSession.address_id.isnot(None), reason="removed")


def limits_of(host: SunshineHost, site: Settings) -> dict[str, int]:
    """這台 PC 實際的上限（跟全站的取低的），給播放器與連線用同一個算法。"""
    return {"width": host.max_width, "height": host.max_height, "fps": min(host.max_fps, site.max_fps),
            "bitrate_kbps": host.max_bitrate_kbps}


# ── 權限 ──

async def host_for(session: AsyncSession, address_id: uuid.UUID) -> SunshineHost | None:
    return (await session.execute(
        select(SunshineHost).where(SunshineHost.address_id == address_id))).scalar_one_or_none()


async def is_granted(session: AsyncSession, *, user: User, host_id: uuid.UUID) -> bool:
    groups = await _user_group_ids(session, user.id)
    return (await session.execute(select(SunshineGrant.id).where(
        SunshineGrant.host_id == host_id,
        or_(SunshineGrant.user_id == user.id, in_values(SunshineGrant.group_id, groups))).limit(1))).first() is not None


async def can_manage(session: AsyncSession, *, user: User, ip: IPAddress) -> bool:
    return bool(user.is_admin) or has_permission(await get_object_permission(
        session, user=user, object_type="subnet", object_id=ip.subnet_id), "admin")


def address_of(ip: IPAddress) -> str:
    return str(ip.ip).split("/")[0]


def usable_apps(host: SunshineHost) -> list[dict[str, Any]]:
    """給使用者看的項目：不含 PC 上的應用程式代號。"""
    return [{k: a.get(k) for k in ("id", "name", "note", "end_mode", "keep_seconds")} for a in host.apps or []]


# ── 停止連線 ──

async def stop_sessions(session: AsyncSession, *where: Any, reason: str) -> int:
    """要求符合條件的連線結束，並且馬上結束 PC 上的程式。由持有連線的行程與背景工作執行。"""
    rows = (await session.execute(select(SunshineSession).where(
        *where, or_(SunshineSession.status.in_(OPEN_STATUSES), SunshineSession.app_open.is_(True)),
    ).with_for_update().execution_options(populate_existing=True))).scalars().all()
    now = datetime.now(UTC)
    for r in rows:
        if r.status in LIVE_STATUSES:
            r.stop_reason, r.stop_quit = r.stop_reason or reason, True
        elif r.status == "reserved":
            r.status, r.ended_at, r.end_reason = "expired", now, reason
        elif r.quit_at is None or r.quit_at > now:
            r.quit_at = now
    await session.flush()
    return len(rows)


async def drop_unauthorised(session: AsyncSession, host: SunshineHost, ip: IPAddress) -> None:
    """設定或授權改了之後：不再能連的人，連線與保留中的程式都結束。"""
    from app.services.permission import can_use_sunshine
    users = (await session.execute(select(SunshineSession.user_id).distinct().where(
        SunshineSession.host_id == host.id, or_(SunshineSession.status.in_(OPEN_STATUSES),
                                                SunshineSession.app_open.is_(True))))).scalars().all()
    for uid in users:
        user = await session.get(User, uid) if uid else None
        if user is None or not user.is_active or not await can_use_sunshine(session, user=user, ip=ip):
            await stop_sessions(session, SunshineSession.host_id == host.id, SunshineSession.user_id == uid,
                                reason="revoked")


# ── 身分與檢查 ──

def freeze(host: SunshineHost, reason: str) -> None:
    host.pair_state, host.frozen_reason = "frozen", reason
    host.revision += 1


def binding_problem(host: SunshineHost, ip: IPAddress) -> str | None:
    """不必連 PC 就看得出來的問題；IP 改號時順便凍結。"""
    if host.pair_state == "paired" and host.paired_address != address_of(ip):
        freeze(host, "address_changed")
    if host.pair_state != "paired" or host.gateway_host_id is None or not host.host_unique_id:
        return "sun_not_paired"
    return None


async def why_offline(address: str, port: int) -> str:
    """Gateway 說 PC 不在線上時，分清楚兩種情況，處理方法不一樣：

    位址有回應但拒絕連線＝PC 開著、Sunshine 沒有在聽（沒啟動，或 Linux 桌面還在等人按允許）；
    其他（沒有回應、沒有路由）＝PC 關機、位址不對或防火牆擋掉。
    """
    if await console_target_blocked(address):          # 開始連線這條路沒有換發票券那一步的檢查，這裡自己擋
        return "sun_host_unreachable"
    try:
        async with asyncio.timeout(3):
            _r, w = await asyncio.open_connection(address, port)
        w.close()
    except ConnectionRefusedError:
        return "sun_not_running"
    except (OSError, TimeoutError):
        pass
    return "sun_host_unreachable"


async def check(host: SunshineHost, ip: IPAddress) -> dict[str, Any]:
    """分階段檢查，不會啟動任何東西。結果存進 last_check（呼叫端負責 commit）。"""
    out: dict[str, Any] = {"gateway": False, "reachable": False, "paired": False, "identity": None,
                           "running": None, "version": None, "apps": [], "error": None, "detail": None}
    try:
        await gw.ping()
        out["gateway"] = True
        problem = binding_problem(host, ip)
        if problem:
            raise gw.GatewayError(problem, host.frozen_reason or "")
        info = await gw.host(host.gateway_host_id or 0)
        out.update(reachable=info.online, version=info.version or None, running=bool(info.current_game))
        if not info.online:
            raise gw.GatewayError(await why_offline(address_of(ip), host.base_port))
        out["paired"] = info.paired
        if not info.paired:
            raise gw.GatewayError("sun_not_paired", "the PC does not accept the pairing")
        out["identity"] = info.unique_id == host.host_unique_id
        if not out["identity"]:
            freeze(host, "host_changed")
            raise gw.GatewayError("sun_not_paired", "another PC answers at this address")
        out["apps"] = await gw.apps(host.gateway_host_id or 0)
    except gw.GatewayError as exc:
        out["error"], out["detail"] = exc.code, exc.reason or None
    host.last_check, host.last_check_at = out, datetime.now(UTC)
    return out


# ── 配對 ──
# 等 PC 端輸入 PIN 的期間要保持對 Gateway 的請求開著，所以由收到請求的那個行程在背景等。
# 狀態放 Redis：查詢與取消可能落在別的行程。PIN 只在發起的那一次回應裡出現，不寫進任何地方。

_tasks: set[asyncio.Task[None]] = set()


def _key(pairing_id: str) -> str:
    return f"sun:pair:{pairing_id}"


async def _put(redis: Any, pairing_id: str, **values: Any) -> None:
    await redis.set(_key(pairing_id), json.dumps(values), ex=PAIR_SECONDS + 300)


async def pairing_status(redis: Any, pairing_id: uuid.UUID) -> dict[str, Any] | None:
    raw = await redis.get(_key(str(pairing_id)))
    return json.loads(raw) if raw else None


async def cancel_pairing(redis: Any, pairing_id: uuid.UUID) -> None:
    await redis.set(f"{_key(str(pairing_id))}:cancel", "1", ex=PAIR_SECONDS + 60)


async def start_pairing(redis: Any, *, host: SunshineHost, ip: IPAddress, user_id: uuid.UUID,
                        actor_ip: str | None) -> dict[str, Any]:
    """在 Gateway 建立這台 PC 並開始配對，回傳 PIN。同一台 PC 一次只能有一個進行中的配對。"""
    pairing_id = str(uuid.uuid4())
    slot = f"sun:pairing:{host.id}"
    if not await redis.set(slot, pairing_id, ex=PAIR_SECONDS + 15, nx=True):
        raise gw.GatewayError("sun_pair_running")
    try:
        try:
            info = await gw.add_host(address_of(ip), host.base_port)
        except gw.GatewayError as exc:
            if exc.code != "sun_host_unreachable":
                raise
            raise gw.GatewayError(await why_offline(address_of(ip), host.base_port), exc.reason) from exc
        await gw.clear_pending(address_of(ip), host.base_port)      # 上一次逾時、或後端重啟時留下的
        await redis.set(f"sun:pair-host:{info.host_id}", "1", ex=PAIR_SECONDS + 60)   # 清孤兒時不要動它
        expires = datetime.now(UTC) + timedelta(seconds=PAIR_SECONDS)
        base = {"address_id": str(ip.id), "user_id": str(user_id), "host_name": info.name,
                "expires_at": expires.isoformat()}
        pin: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        task = asyncio.create_task(_pairing(redis, pairing_id, host.id, info, address_of(ip), host.base_port, base, pin,
                                            actor_ip, slot))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)
    except BaseException:
        await redis.delete(slot)
        raise
    value = await pin                                 # 拿不到 PIN 時由背景工作丟出來並清乾淨
    return {"pairing_id": pairing_id, "pin": value, "host_name": info.name, "expires_at": base["expires_at"]}


async def _pairing(redis: Any, pairing_id: str, host_id: uuid.UUID, info: gw.HostInfo, address: str, port: int,
                   base: dict[str, Any], pin: asyncio.Future[str], actor_ip: str | None, slot: str) -> None:
    state, error, detail = "failed", "sun_pair_failed", ""
    done: gw.HostInfo | None = None
    try:
        async with gw.pair(info.host_id, timeout=PAIR_SECONDS) as (code, answer):
            await _put(redis, pairing_id, state="waiting", **base)
            pin.set_result(code)
            while not answer.done():
                await asyncio.wait({answer}, timeout=1)
                if not answer.done() and await redis.get(f"{_key(pairing_id)}:cancel"):
                    state, error = "cancelled", ""
                    break
            else:
                done = answer.result()
        if done is not None:
            if not done.paired or not done.unique_id:
                raise gw.GatewayError("sun_pair_failed", "the PC did not confirm the pairing")
            await _paired(host_id, done, address, base["user_id"], actor_ip)
            state, error = "paired", ""
    except Exception as exc:
        error = getattr(exc, "code", None) or "sun_pair_failed"
        detail = str(getattr(exc, "reason", "") or type(exc).__name__)[:200]
        if not isinstance(exc, gw.GatewayError):
            log.exception("sunshine pairing failed")
        if not pin.done():
            pin.set_exception(exc if isinstance(exc, gw.GatewayError) else gw.GatewayError("sun_pair_failed", detail))
    finally:
        if state != "paired":
            await gw.clear_pending(address, port)
            with contextlib.suppress(gw.GatewayError):
                await gw.delete_host(info.host_id)
        with contextlib.suppress(Exception):
            await _put(redis, pairing_id, state=state, error=error or None, detail=detail or None, **base)
            await redis.delete(slot, f"sun:pair-host:{info.host_id}")


async def _paired(host_id: uuid.UUID, info: gw.HostInfo, address: str, user_id: str, actor_ip: str | None) -> None:
    from app.core.audit import append_audit
    from app.core.db import SessionLocal

    async with SessionLocal() as s:
        host = (await s.execute(select(SunshineHost).where(SunshineHost.id == host_id)
                                .with_for_update())).scalar_one_or_none()
        if host is None:
            raise gw.GatewayError("sun_pair_failed", "the address was removed")
        old, old_uid = host.gateway_host_id, host.host_unique_id
        host.pair_state, host.frozen_reason = "paired", None
        host.gateway_host_id, host.host_name, host.host_unique_id = info.host_id, info.name, info.unique_id
        host.paired_address, host.paired_at = address, datetime.now(UTC)
        host.revision += 1
        # 還沒結束的程式改用新的配對去結束（同一台 PC 才行）
        for r in (await s.execute(select(SunshineSession).where(
                SunshineSession.app_open.is_(True), SunshineSession.gateway_host_id == old,
                SunshineSession.host_unique_id == info.unique_id))).scalars():
            r.gateway_host_id = info.host_id
        await append_audit(s, actor_user_id=user_id, actor_ip=actor_ip, actor_user_agent=None, object_type="ip",
                           object_id=str(host.address_id), action="sunshine.paired", request_id=None,
                           diff={"host_name": info.name, "unique_id": info.unique_id, "address": address,
                                 "same_pc": old_uid == info.unique_id if old_uid else None})
        await s.commit()
    if old is not None and old != info.host_id:
        with contextlib.suppress(gw.GatewayError):
            await gw.delete_host(old)


async def unpair(session: AsyncSession, host: SunshineHost) -> None:
    """停止使用這台 PC。Gateway 上的配對金鑰由背景工作在程式結束之後刪除（sunshine_sessions.reconcile）。"""
    await stop_sessions(session, SunshineSession.host_id == host.id, reason="removed")
    host.pair_state, host.frozen_reason = "unpaired", None
    host.revision += 1
