"""Sunshine 連線的租約、上限、接續與收尾。"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.models.audit import AuditLog
from app.models.notification import Notification
from app.models.sunshine import SunshineHost, SunshineSession
from app.services import sunshine as S
from app.services import sunshine_sessions as SS
from tests.sunshine_helpers import (
    DESKTOP,
    VMON,
    FakeRedis,
    add_pairing,
    make_host,
    make_ip,
    make_user,
    pairings,
    running_gateway,
)

pytestmark = pytest.mark.anyio
ADDR, ADDR2 = "198.51.100.20", "198.51.100.21"


@pytest.fixture
async def gw(tmp_path, monkeypatch):
    monkeypatch.setattr(SS, "SUPERSEDE_WAIT", 0.5)
    monkeypatch.setattr(SS, "CANCEL_WAIT", 0.3)
    async with running_gateway(tmp_path, monkeypatch) as fake:
        yield fake


@pytest.fixture
async def env(db_session, gw):
    ip, user = await make_ip(db_session), await make_user(db_session)
    host = await make_host(db_session, ip, gw, grant=[user])
    await S.save_settings(db_session, S.Settings(enabled=True, capacity=2), updated_by=None)
    await db_session.commit()
    return ip, user, host


async def _new(db, ip, user, profile: str = "desk"):
    row = await SS.reserve(db, user=user, ip=ip, profile=profile, request_id=uuid.uuid4())
    await db.commit()
    return row


async def _open(db, gw, ip, user, profile: str = "desk"):
    """走完整的一次：預約、佔用、啟動。回傳 (紀錄, 是否接續)。"""
    row = await _new(db, ip, user, profile)
    await SS.claim(row.id, user.id)
    resumed = await SS.prepare(row.id)
    gw.pcs[row.address].current_game = row.app_id
    await SS.record(row.id, status="active")
    await db.refresh(row)
    return row, resumed


async def _age(db, row, **shift: float) -> None:
    """把時間往前推（秒）。"""
    await db.refresh(row)
    await db.execute(update(SunshineSession).where(SunshineSession.id == row.id).values(
        **{k: getattr(row, k) - timedelta(seconds=v) for k, v in shift.items()}))
    await db.commit()
    await db.refresh(row)


async def _fails(coro) -> SS.SessionError:
    with pytest.raises(SS.SessionError) as e:
        await coro
    return e.value


# ── 預約 ──

async def test_same_request_never_opens_two(db_session, env) -> None:
    ip, user, _ = env
    rid = uuid.uuid4()
    a = await SS.reserve(db_session, user=user, ip=ip, profile="desk", request_id=rid)
    b = await SS.reserve(db_session, user=user, ip=ip, profile="desk", request_id=rid)
    assert a.id == b.id
    await db_session.commit()
    await SS.claim(a.id, user.id)
    assert (await _fails(SS.reserve(db_session, user=user, ip=ip, profile="desk", request_id=rid))).code == "sun_ticket_invalid"


async def test_app_not_on_the_list(db_session, env) -> None:
    ip, user, _ = env
    assert (await _fails(_new(db_session, ip, user, "steam"))).code == "sun_not_permitted"


async def test_reservation_expires_and_belongs_to_one_person(db_session, env) -> None:
    ip, user, _ = env
    row = await _new(db_session, ip, user)
    assert (await _fails(SS.claim(row.id, uuid.uuid4()))).code == "sun_ticket_invalid"
    await _age(db_session, row, created_at=61)
    assert (await _fails(SS.claim(row.id, user.id))).code == "sun_ticket_invalid"
    await SS.sweep()
    await db_session.refresh(row)
    assert row.status == "expired"


# ── 佔用 ──

async def test_second_person_is_told_who_is_using_it(db_session, gw, env) -> None:
    ip, user, _ = env
    other = await make_user(db_session)
    await _open(db_session, gw, ip, user)
    row = await _new(db_session, ip, other)
    e = await _fails(SS.claim(row.id, other.id))
    assert e.code == "sun_busy" and e.params["user"] == user.username
    await db_session.refresh(row)
    assert row.status == "failed" and row.quit_at is None


async def test_own_old_session_is_taken_over(db_session, gw, env) -> None:
    ip, user, _ = env
    old, _r = await _open(db_session, gw, ip, user)
    row = await _new(db_session, ip, user)

    real = SS.asyncio.sleep

    async def holder(sec):                            # 舊連線的那一端看到 stop 就收掉
        stop = await SS.beat(old.id)
        assert stop == SS.Stop("superseded", False)
        await SS.finish(old.id, "superseded")
        await real(0)
    SS.asyncio.sleep, keep = holder, SS.asyncio.sleep
    try:
        await SS.claim(row.id, user.id)
    finally:
        SS.asyncio.sleep = keep
    assert await SS.prepare(row.id) is True           # 接續同一個畫面，不重新啟動
    assert not gw.pcs[ADDR].cancels
    await db_session.refresh(old)
    assert not old.app_open and old.quit_at is None


async def test_old_session_that_does_not_let_go(db_session, gw, env) -> None:
    ip, user, _ = env
    await _open(db_session, gw, ip, user)
    row = await _new(db_session, ip, user)
    assert (await _fails(SS.claim(row.id, user.id))).code == "sun_busy"


async def test_dead_holder_is_replaced_after_15_seconds(db_session, gw, env) -> None:
    ip, user, _ = env
    old, _r = await _open(db_session, gw, ip, user)
    await _age(db_session, old, heartbeat_at=16)
    row = await _new(db_session, ip, user)
    await SS.claim(row.id, user.id)
    await db_session.refresh(old)
    assert (old.status, old.end_reason) == ("closed", "lost")
    assert await SS.beat(old.id) == SS.Stop("lost", False)       # 舊的那一端醒來也要停


async def test_capacity_and_one_per_person(db_session, gw, env) -> None:
    ip, user, _ = env
    from app.models.address import IPAddress
    ip2 = IPAddress(subnet_id=ip.subnet_id, ip=ADDR2, state="active")
    db_session.add(ip2)
    await db_session.flush()
    gw.pc(ADDR2, unique_id="2222222222222222")
    h2 = SunshineHost(address_id=ip2.id, enabled=True, apps=[dict(a) for a in S.usable_apps(env[2])],
                      pair_state="paired", gateway_host_id=77, host_unique_id="2222222222222222", paired_address=ADDR2)
    h2.apps = [dict(a) for a in env[2].apps]
    db_session.add(h2)
    await db_session.commit()
    await add_pairing(db_session, 77, ADDR2)
    await db_session.commit()
    gw.pcs[ADDR2].paired = True
    await _open(db_session, gw, ip, user)
    row = await _new(db_session, ip2, user)
    assert (await _fails(SS.claim(row.id, user.id))).code == "sun_capacity"      # 每人一條
    await S.save_settings(db_session, S.Settings(enabled=True, capacity=1), updated_by=None)
    other = await make_user(db_session)
    row = await _new(db_session, ip2, other)
    assert (await _fails(SS.claim(row.id, other.id))).code == "sun_capacity"     # 全站上限
    await S.save_settings(db_session, S.Settings(enabled=True, capacity=2), updated_by=None)
    row = await _new(db_session, ip2, other)
    await SS.claim(row.id, other.id)


# ── 啟動前的檢查 ──

async def test_resume_after_a_disconnect(db_session, gw, env) -> None:
    ip, user, _ = env
    old, resumed = await _open(db_session, gw, ip, user)
    assert resumed is False
    await SS.finish(old.id, "left")
    await db_session.refresh(old)
    assert old.app_open and old.quit_at > datetime.now(UTC) + timedelta(minutes=25)
    _row, resumed = await _open(db_session, gw, ip, user)
    assert resumed is True and not gw.pcs[ADDR].cancels


async def test_choosing_another_app_ends_the_kept_one(db_session, gw, env) -> None:
    ip, user, _ = env
    old, _r = await _open(db_session, gw, ip, user)
    await SS.finish(old.id, "left")
    _row, resumed = await _open(db_session, gw, ip, user, "vmon")
    assert resumed is False and gw.pcs[ADDR].cancels == 1
    await db_session.refresh(old)
    assert not old.app_open


async def test_another_persons_kept_game_is_not_touched(db_session, gw, env) -> None:
    ip, user, _ = env
    old, _r = await _open(db_session, gw, ip, user)
    await SS.finish(old.id, "left")
    other = await make_user(db_session)
    row = await _new(db_session, ip, other)
    await SS.claim(row.id, other.id)
    e = await _fails(SS.prepare(row.id))
    assert (e.code, e.params["user"]) == ("sun_busy", user.username)
    await SS.finish(row.id, "sun_busy", failed=True)
    await db_session.refresh(row)
    assert not row.app_open and not gw.pcs[ADDR].cancels


async def test_a_native_moonlight_session_is_never_ended(db_session, gw, env) -> None:
    ip, user, _ = env
    gw.pcs[ADDR].current_game = VMON                  # 不是我們開的
    row = await _new(db_session, ip, user)
    await SS.claim(row.id, user.id)
    e = await _fails(SS.prepare(row.id))
    assert e.code == "sun_busy" and "user" not in e.params
    assert not gw.pcs[ADDR].cancels


async def test_pc_replaced_since_pairing(db_session, gw, env) -> None:
    ip, user, host = env
    gw.pcs[ADDR].unique_id = "FFFFFFFFFFFFFFFF"
    row = await _new(db_session, ip, user)
    await SS.claim(row.id, user.id)
    assert (await _fails(SS.prepare(row.id))).code == "sun_not_paired"
    await db_session.refresh(host)
    assert host.frozen_reason == "host_changed"


@pytest.mark.parametrize(("change", "code"), [("online", "sun_host_unreachable"), ("paired", "sun_not_paired")])
async def test_pc_not_ready(db_session, gw, env, change, code) -> None:
    ip, user, _ = env
    setattr(gw.pcs[ADDR], change, False)
    row = await _new(db_session, ip, user)
    await SS.claim(row.id, user.id)
    assert (await _fails(SS.prepare(row.id))).code == code


# ── 收尾 ──

async def test_app_is_ended_after_the_keep_time(db_session, gw, env) -> None:
    ip, user, _ = env
    row, _r = await _open(db_session, gw, ip, user)
    await SS.finish(row.id, "left")
    await SS.sweep()
    assert not gw.pcs[ADDR].cancels                   # 還在保留期
    await _age(db_session, row, quit_at=1801)
    await SS.sweep()
    await db_session.refresh(row)
    assert gw.pcs[ADDR].cancels == 1 and not gw.pcs[ADDR].current_game and not row.app_open
    got = (await db_session.execute(select(AuditLog).where(AuditLog.action == "sunshine.app_ended"))).scalars().all()
    assert len(got) == 1


@pytest.mark.parametrize("reason", ["user_quit", "revoked", "admin", "removed"])
async def test_immediate_reasons(db_session, gw, env, reason) -> None:
    ip, user, _ = env
    row, _r = await _open(db_session, gw, ip, user)
    await SS.finish(row.id, reason)
    await SS.sweep()
    assert gw.pcs[ADDR].cancels == 1


async def test_lost_holder_is_cleaned_up_by_any_process(db_session, gw, env) -> None:
    ip, user, _ = env
    row, _r = await _open(db_session, gw, ip, user, "vmon")
    await _age(db_session, row, heartbeat_at=16)
    await SS.sweep()
    await db_session.refresh(row)
    assert (row.status, row.end_reason) == ("closed", "lost") and row.app_open
    await _age(db_session, row, quit_at=61)
    await SS.sweep()
    assert gw.pcs[ADDR].cancels == 1


async def test_someone_elses_app_is_left_alone(db_session, gw, env) -> None:
    ip, user, _ = env
    row, _r = await _open(db_session, gw, ip, user)
    await SS.finish(row.id, "user_quit")
    gw.pcs[ADDR].current_game = VMON                  # 我們的結束了，別人又開了另一個
    await SS.sweep()
    await db_session.refresh(row)
    assert not row.app_open and not gw.pcs[ADDR].cancels


async def test_unreachable_pc_is_retried_then_given_up(db_session, gw, env) -> None:
    ip, user, _ = env
    row, _r = await _open(db_session, gw, ip, user)
    gw.pcs[ADDR].online = False
    await SS.finish(row.id, "user_quit")
    await SS.sweep()
    await db_session.refresh(row)
    assert row.app_open and row.quit_error == "sun_host_unreachable" and row.quit_attempts == 0
    assert row.quit_at > datetime.now(UTC)
    gw.pcs[ADDR].online = True
    await _age(db_session, row, quit_at=400)
    await SS.sweep()
    assert gw.pcs[ADDR].cancels == 1
    await db_session.refresh(row)
    assert not row.app_open
    # 整天都連不到就放棄
    row, _r = await _open(db_session, gw, ip, user)
    gw.pcs[ADDR].online = False
    await SS.finish(row.id, "user_quit")
    await _age(db_session, row, quit_at=1, ended_at=25 * 3600)
    await SS.sweep()
    await db_session.refresh(row)
    assert not row.app_open


async def test_admins_are_told_once_when_it_cannot_be_ended(db_session, gw, env) -> None:
    ip, user, _ = env
    await make_user(db_session, admin=True)
    row, _r = await _open(db_session, gw, ip, user, "vmon")
    gw.pcs[ADDR].cancel_works = False
    await SS.finish(row.id, "user_quit")
    for _ in range(5):
        await SS.sweep()
        await _age(db_session, row, quit_at=400)
    assert row.quit_attempts == 5 and row.app_open
    got = (await db_session.execute(select(Notification).where(
        Notification.title_key == "notif.sunshine_quit_failed"))).scalars().all()
    assert len({n.id for n in got}) == len({n.user_id for n in got}) > 0


async def test_kept_app_is_not_ended_while_someone_connects(db_session, gw, env) -> None:
    ip, user, _ = env
    old, _r = await _open(db_session, gw, ip, user)
    await SS.finish(old.id, "left")
    await _age(db_session, old, quit_at=1801)
    row = await _new(db_session, ip, user)
    await SS.claim(row.id, user.id)
    await SS.sweep()
    assert not gw.pcs[ADDR].cancels
    assert await SS.prepare(row.id) is True


# ── 對帳 ──

async def test_unused_pairings_are_removed(db_session, gw, env) -> None:
    _ip, _user, host = env
    redis = FakeRedis()
    for n in (5, 6):
        await add_pairing(db_session, n, ADDR2)
    await db_session.commit()
    gw.pc(ADDR2)
    await redis.set("sun:pair-host:6", "1")
    await SS.reconcile(redis)
    assert await pairings(db_session) == {host.gateway_host_id, 6}     # 使用中的與配對到一半的留著
    await S.unpair(db_session, host)
    await db_session.commit()
    await SS.reconcile(redis)
    await db_session.refresh(host)
    assert await pairings(db_session) == {6} and host.gateway_host_id is None


async def test_unpair_waits_until_the_app_is_ended(db_session, gw, env) -> None:
    ip, user, host = env
    row, _r = await _open(db_session, gw, ip, user)
    await SS.finish(row.id, "left")
    await S.unpair(db_session, host)
    await db_session.commit()
    await SS.reconcile(FakeRedis())
    assert await pairings(db_session)                 # 還要靠它結束程式
    await SS.sweep()
    await SS.reconcile(FakeRedis())
    assert gw.pcs[ADDR].cancels == 1 and not await pairings(db_session) and not gw.hosts


async def test_old_history_is_purged(db_session, gw, env) -> None:
    ip, user, _ = env
    row, _r = await _open(db_session, gw, ip, user)
    await SS.finish(row.id, "user_quit")
    await SS.sweep()
    await _age(db_session, row, created_at=91 * 86400)
    rid = row.id
    await SS.reconcile(FakeRedis())
    db_session.expunge_all()
    assert await db_session.get(SunshineSession, rid) is None
    assert DESKTOP
