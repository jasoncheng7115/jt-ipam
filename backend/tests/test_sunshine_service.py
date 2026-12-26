"""Sunshine：全站設定、可以連的人、PC 檢查、配對。"""
from __future__ import annotations

import asyncio
import uuid

import pytest
from sqlalchemy import select

from app.models.permission import Permission as P
from app.models.sunshine import SunshineGrant, SunshineHost, SunshineSession
from app.models.user import Group, UserGroupMember
from app.services import sunshine as S
from app.services import sunshine_gateway as G
from app.services.permission import can_use_sunshine
from tests.sunshine_helpers import DESKTOP, FakeRedis, make_host, make_ip, make_user, pairings, running_gateway

pytestmark = pytest.mark.anyio
ADDR = "198.51.100.20"


@pytest.fixture
async def gw(tmp_path, monkeypatch):
    async with running_gateway(tmp_path, monkeypatch) as fake:
        yield fake


async def _on(db, **kw) -> None:
    await S.save_settings(db, S.Settings(enabled=True, **kw), updated_by=None)
    await db.commit()


async def _read(db, user, ip, level: str = "read") -> None:
    db.add(P(principal_type="user", principal_id=user.id, object_type="subnet", object_id=ip.subnet_id, level=level))
    await db.commit()


def _live(host, ip, user, **kw) -> SunshineSession:
    v = {"host_id": host.id, "address_id": ip.id, "user_id": user.id, "address": ADDR, "username": user.username,
         "host_unique_id": host.host_unique_id, "gateway_host_id": host.gateway_host_id, "request_id": uuid.uuid4(),
         "profile_id": "desk", "app_id": DESKTOP, "app_name": "Desktop", "end_mode": "keep", "keep_seconds": 1800,
         "status": "active", "app_open": True, **kw}
    return SunshineSession(**v)


# ── 設定 ──

async def test_off_by_default_and_bad_values_are_clamped(db_session) -> None:
    got = await S.load_settings(db_session)
    assert (got.enabled, got.capacity) == (False, 1)
    await S.save_settings(db_session, S.Settings(enabled=True, capacity=99, idle_minutes=0, max_minutes=60), updated_by=None)
    got = await S.load_settings(db_session)
    assert (got.capacity, got.idle_minutes, got.max_minutes) == (4, 5, 60)
    assert got.max_fps == 30                               # 沒設過＝30（使用者 2026-12-25 指定的預設）


async def test_site_frame_rate_limit_and_the_pc_limit_use_the_lower_one(db_session) -> None:
    await S.save_settings(db_session, S.Settings(enabled=True, max_fps=30), updated_by=None)
    host = await make_host(db_session, await make_ip(db_session))
    host.max_fps = 120
    assert S.limits_of(host, await S.load_settings(db_session))["fps"] == 30
    assert S.limits_of(host, S.Settings(max_fps=240))["fps"] == 120


async def test_turning_it_off_stops_everything(db_session) -> None:
    await _on(db_session)
    ip, user = await make_ip(db_session), await make_user(db_session)
    host = await make_host(db_session, ip)
    live, kept = _live(host, ip, user), _live(host, ip, user, status="closed")
    db_session.add_all([live, kept])
    await db_session.commit()
    await S.save_settings(db_session, S.Settings(enabled=False), updated_by=None)
    assert (live.stop_reason, live.stop_quit) == ("removed", True)
    assert kept.quit_at is not None


# ── 誰可以連 ──

async def test_only_listed_people_may_connect(db_session) -> None:
    await _on(db_session)
    ip = await make_ip(db_session)
    admin, writer, listed = (await make_user(db_session, admin=True), await make_user(db_session),
                             await make_user(db_session))
    writer.can_ssh = True
    await _read(db_session, writer, ip, "admin")
    await _read(db_session, listed, ip)
    host = await make_host(db_session, ip, grant=[listed])
    assert not await can_use_sunshine(db_session, user=admin, ip=ip)
    assert not await can_use_sunshine(db_session, user=writer, ip=ip)
    assert await can_use_sunshine(db_session, user=listed, ip=ip)
    # 管理與連線是兩回事
    assert await S.can_manage(db_session, user=admin, ip=ip) and await S.can_manage(db_session, user=writer, ip=ip)
    assert not await S.can_manage(db_session, user=listed, ip=ip)
    host.enabled = False
    await db_session.flush()
    assert not await can_use_sunshine(db_session, user=listed, ip=ip)


async def test_listed_but_cannot_see_the_ip(db_session) -> None:
    await _on(db_session)
    ip, user = await make_ip(db_session), await make_user(db_session)
    await make_host(db_session, ip, grant=[user])
    assert not await can_use_sunshine(db_session, user=user, ip=ip)


async def test_group_grant(db_session) -> None:
    await _on(db_session)
    ip, user = await make_ip(db_session), await make_user(db_session)
    g = Group(name=f"g-{uuid.uuid4().hex[:6]}")
    db_session.add(g)
    await db_session.flush()
    host = await make_host(db_session, ip)
    db_session.add_all([UserGroupMember(user_id=user.id, group_id=g.id), SunshineGrant(host_id=host.id, group_id=g.id)])
    await _read(db_session, user, ip)
    assert await can_use_sunshine(db_session, user=user, ip=ip)


async def test_global_switch_overrides_grants(db_session) -> None:
    ip, user = await make_ip(db_session), await make_user(db_session)
    await make_host(db_session, ip, grant=[user])
    await _read(db_session, user, ip)
    assert not await can_use_sunshine(db_session, user=user, ip=ip)


async def test_removing_a_grant_ends_that_persons_session_only(db_session) -> None:
    await _on(db_session)
    ip, a, b = await make_ip(db_session), await make_user(db_session), await make_user(db_session)
    for u in (a, b):
        await _read(db_session, u, ip)
    host = await make_host(db_session, ip, grant=[b])
    ra, rb = _live(host, ip, a), _live(host, ip, b, status="closed")
    db_session.add_all([ra, rb])
    await db_session.commit()
    await S.drop_unauthorised(db_session, host, ip)
    assert ra.stop_reason == "revoked" and rb.quit_at is None


# ── 檢查 ──

async def test_check_all_good(db_session, gw) -> None:
    ip = await make_ip(db_session)
    host = await make_host(db_session, ip, gw)
    out = await S.check(host, ip)
    assert out["gateway"] and out["reachable"] and out["paired"] and out["identity"] and out["error"] is None
    assert any(a["app_id"] == DESKTOP for a in out["apps"])
    assert host.last_check == out


@pytest.mark.parametrize(("change", "code"), [
    ({"online": False}, "sun_host_unreachable"), ({"paired": False}, "sun_not_paired")])
async def test_check_reports_the_stage_that_failed(db_session, gw, change, code) -> None:
    ip = await make_ip(db_session)
    host = await make_host(db_session, ip, gw)
    for k, v in change.items():
        setattr(gw.pcs[ADDR], k, v)
    out = await S.check(host, ip)
    assert out["error"] == code and out["gateway"]
    assert host.pair_state == "paired"                # 暫時連不到不可以凍結


@pytest.mark.parametrize(("listening", "code"), [(True, "sun_host_unreachable"), (False, "sun_not_running")])
async def test_pc_up_but_sunshine_not_running(listening, code, monkeypatch) -> None:
    """拒絕連線＝PC 開著、Sunshine 沒在聽，跟連不到 PC 的處理方法不同。"""
    server = await asyncio.start_server(lambda _r, w: w.close(), "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    if not listening:
        server.close()
        await server.wait_closed()
    # 預設不准連本機：不可以拿來探測 jt-ipam 主機自己的連接埠
    assert await S.why_offline("127.0.0.1", port) == "sun_host_unreachable"

    async def allow(_address: str) -> bool:
        return False
    monkeypatch.setattr(S, "console_target_blocked", allow)
    assert await S.why_offline("127.0.0.1", port) == code
    server.close()


async def test_check_and_pairing_pass_the_reason_on(db_session, gw, monkeypatch) -> None:
    asked = []

    async def refused(address: str, port: int) -> str:
        asked.append((address, port))
        return "sun_not_running"
    monkeypatch.setattr(S, "why_offline", refused)
    ip, admin = await make_ip(db_session), await make_user(db_session, admin=True)
    host = await make_host(db_session, ip, gw, base_port=50000)
    gw.pcs[ADDR].online = False
    assert (await S.check(host, ip))["error"] == "sun_not_running"
    gw.pcs.clear()
    with pytest.raises(G.GatewayError) as e:
        await _start(db_session, gw, FakeRedis(), host, ip, admin)
    assert e.value.code == "sun_not_running"
    assert asked == [(ADDR, 50000)] * 2


async def test_another_pc_at_the_address_freezes(db_session, gw) -> None:
    ip = await make_ip(db_session)
    host = await make_host(db_session, ip, gw)
    gw.pcs[ADDR].unique_id = "FFFFFFFFFFFFFFFF"
    out = await S.check(host, ip)
    assert out["error"] == "sun_not_paired" and (host.pair_state, host.frozen_reason) == ("frozen", "host_changed")


async def test_renumbered_ip_freezes(db_session) -> None:
    ip = await make_ip(db_session)
    host = await make_host(db_session, ip)
    assert S.binding_problem(host, ip) is None
    ip.ip = "198.51.100.21"
    assert S.binding_problem(host, ip) == "sun_not_paired" and host.frozen_reason == "address_changed"


async def test_check_without_gateway(db_session, tmp_path, monkeypatch) -> None:
    # 跑測試的主機自己可能裝了 Gateway
    monkeypatch.setattr(S.gw.get_settings(), "sunshine_gateway_secret_file", str(tmp_path / "none"))
    ip = await make_ip(db_session)
    host = await make_host(db_session, ip)
    out = await S.check(host, ip)
    assert out["gateway"] is False and out["error"] == "sun_gateway_unavailable"


# ── 配對 ──

async def _wait(redis, pairing_id, *states) -> dict:
    for _ in range(100):
        got = await S.pairing_status(redis, uuid.UUID(pairing_id))
        if got and got["state"] in states:
            return got
        await asyncio.sleep(0.05)
    raise AssertionError(got)


async def _start(db, gw, redis, host, ip, user):
    return await S.start_pairing(redis, host=host, ip=ip, user_id=user.id, actor_ip="198.51.100.9")


async def test_pairing(db_session, gw) -> None:
    gw.pc(ADDR)
    redis = FakeRedis()
    ip, admin = await make_ip(db_session), await make_user(db_session, admin=True)
    host = await make_host(db_session, ip, paired=False)
    got = await _start(db_session, gw, redis, host, ip, admin)
    assert got["pin"] == gw.pin
    assert (await S.pairing_status(redis, uuid.UUID(got["pairing_id"])))["state"] == "waiting"
    assert not any(gw.pin.encode() in v for v in redis.store.values())     # PIN 不落地
    with pytest.raises(G.GatewayError) as e:                               # 一次一個
        await _start(db_session, gw, redis, host, ip, admin)
    assert e.value.code == "sun_pair_running"
    gw.pair_answer.set_result(True)
    await _wait(redis, got["pairing_id"], "paired")
    await db_session.refresh(host)
    assert host.pair_state == "paired" and host.host_unique_id == gw.pcs[ADDR].unique_id
    assert host.paired_address == ADDR and await pairings(db_session) == {host.gateway_host_id}
    assert not [k for k in redis.store if k.startswith(("sun:pairing", "sun:pair-host"))]


async def test_wrong_pin_leaves_nothing_behind(db_session, gw) -> None:
    gw.pc(ADDR)
    redis = FakeRedis()
    ip, admin = await make_ip(db_session), await make_user(db_session, admin=True)
    host = await make_host(db_session, ip, paired=False)
    got = await _start(db_session, gw, redis, host, ip, admin)
    gw.pair_answer.set_result(False)
    assert (await _wait(redis, got["pairing_id"], "failed"))["error"] == "sun_pair_failed"
    await db_session.refresh(host)
    assert host.pair_state == "unpaired" and not gw.hosts and not await pairings(db_session)


async def test_cancel(db_session, gw) -> None:
    gw.pc(ADDR)
    redis = FakeRedis()
    ip, admin = await make_ip(db_session), await make_user(db_session, admin=True)
    host = await make_host(db_session, ip, paired=False)
    got = await _start(db_session, gw, redis, host, ip, admin)
    await S.cancel_pairing(redis, uuid.UUID(got["pairing_id"]))
    await _wait(redis, got["pairing_id"], "cancelled")
    assert not gw.hosts


async def test_unfinished_pairings_are_cleared_on_the_pc(db_session, gw, monkeypatch) -> None:
    """開始之前（上次逾時或後端重啟留下的）與沒有成功之後都要清；成功之後不可以碰。"""
    cleared: list[tuple[str, int]] = []

    async def clear(host: str, port: int) -> None:
        cleared.append((host, port))

    monkeypatch.setattr(G, "clear_pending", clear)
    gw.pc(ADDR)
    redis = FakeRedis()
    ip, admin = await make_ip(db_session), await make_user(db_session, admin=True)
    host = await make_host(db_session, ip, paired=False)
    got = await _start(db_session, gw, redis, host, ip, admin)
    assert cleared == [(ADDR, host.base_port)]
    await S.cancel_pairing(redis, uuid.UUID(got["pairing_id"]))
    await _wait(redis, got["pairing_id"], "cancelled")
    assert cleared == [(ADDR, host.base_port)] * 2
    got = await _start(db_session, gw, redis, host, ip, admin)
    gw.pair_answer.set_result(True)
    await _wait(redis, got["pairing_id"], "paired")
    assert len(cleared) == 3


async def test_pairing_an_unreachable_pc(db_session, gw) -> None:
    redis = FakeRedis()
    ip, admin = await make_ip(db_session), await make_user(db_session, admin=True)
    host = await make_host(db_session, ip, paired=False)
    with pytest.raises(G.GatewayError) as e:
        await _start(db_session, gw, redis, host, ip, admin)
    assert e.value.code == "sun_host_unreachable"
    assert not redis.store                            # 馬上可以再試


async def test_pairing_again_replaces_the_old_key(db_session, gw) -> None:
    redis = FakeRedis()
    ip, admin = await make_ip(db_session), await make_user(db_session, admin=True)
    host = await make_host(db_session, ip, gw)
    old = host.gateway_host_id
    kept = _live(host, ip, admin, status="closed")
    db_session.add(kept)
    await db_session.commit()
    got = await _start(db_session, gw, redis, host, ip, admin)
    gw.pair_answer.set_result(True)
    await _wait(redis, got["pairing_id"], "paired")
    await db_session.refresh(host)
    await db_session.refresh(kept)
    assert host.gateway_host_id != old and await pairings(db_session) == {host.gateway_host_id} and old not in gw.hosts
    assert kept.gateway_host_id == host.gateway_host_id


async def test_unpair_ends_kept_programs(db_session) -> None:
    ip, user = await make_ip(db_session), await make_user(db_session)
    host = await make_host(db_session, ip)
    kept = _live(host, ip, user, status="closed")
    db_session.add(kept)
    await db_session.commit()
    await S.unpair(db_session, host)
    assert host.pair_state == "unpaired" and host.gateway_host_id is not None and kept.quit_at is not None
    assert (await db_session.execute(select(SunshineHost).where(SunshineHost.id == host.id))).scalar_one()
