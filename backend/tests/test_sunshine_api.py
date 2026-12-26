"""Sunshine 的 REST API：誰看得到什麼、設定、配對、連線列表與強制結束。"""
from __future__ import annotations

import asyncio
import uuid
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.models.audit import AuditLog
from app.models.permission import Permission
from app.models.sunshine import SunshineHost, SunshineSession
from app.models.user import Group
from app.services import sunshine
from app.services import sunshine_sessions as SS
from app.services.auth import issue_access_token
from tests.sunshine_helpers import APPS, DESKTOP, FakeRedis, make_host, make_ip, make_user, running_gateway

pytestmark = pytest.mark.anyio
B = "/api/v1"


@pytest_asyncio.fixture
async def gateway(tmp_path, monkeypatch):
    async with running_gateway(tmp_path, monkeypatch) as gw:
        yield gw


@pytest.fixture
def redis(monkeypatch) -> FakeRedis:
    from app.api.v1.endpoints import sunshine as ep
    from app.api.v1.endpoints import sunshine_console as con
    fake = FakeRedis()

    async def no_limit(*_a: Any, **_k: Any) -> None:
        return None
    for mod in (ep, con):
        monkeypatch.setattr(mod, "_redis_client", lambda: fake)
        monkeypatch.setattr(mod, "limit_per_ip", no_limit)
    return fake


def auth(user) -> dict[str, str]:
    return {"Authorization": f"Bearer {issue_access_token(user)}"}


async def _may(db, user, ip, level: str) -> None:
    db.add(Permission(principal_type="user", principal_id=user.id, object_type="subnet", object_id=ip.subnet_id,
                      level=level))
    await db.commit()


async def _on(db) -> None:
    await sunshine.save_settings(db, sunshine.Settings(enabled=True, capacity=4), updated_by=None)
    await db.commit()


def body(**kw: Any) -> dict[str, Any]:
    return {"revision": 0, "enabled": True, "apps": [{"app_id": DESKTOP, "name": "Desktop"}], **kw}


# ── 全站設定 ──

async def test_only_admins_read_and_change_the_site_settings(client, db_session, auth_headers, gateway) -> None:
    u = await make_user(db_session)
    await db_session.commit()
    assert (await client.get(f"{B}/sunshine/settings", headers=auth(u))).status_code == 403
    assert (await client.put(f"{B}/sunshine/settings", headers=auth(u), json={"enabled": True})).status_code == 403
    r = await client.get(f"{B}/sunshine/settings", headers=auth_headers)
    assert r.json()["enabled"] is False and r.json()["gateway"] == {"installed": True, "ok": True, "detail": None}
    r = await client.put(f"{B}/sunshine/settings", headers=auth_headers, json={"enabled": True, "capacity": 2})
    assert r.status_code == 200 and (r.json()["enabled"], r.json()["capacity"]) == (True, 2)
    assert (await client.put(f"{B}/sunshine/settings", headers=auth_headers, json={"capacity": 99})).status_code == 422
    log = (await db_session.execute(select(AuditLog).where(AuditLog.action == "sunshine.settings"))).scalar_one()
    assert log.diff["before"]["enabled"] is False and log.diff["after"]["enabled"] is True


async def test_settings_page_says_why_the_gateway_cannot_be_used(client, auth_headers, monkeypatch, tmp_path) -> None:
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "sunshine_gateway_secret_file", str(tmp_path / "missing"))
    r = await client.get(f"{B}/sunshine/settings", headers=auth_headers)
    assert r.json()["gateway"] == {"installed": False, "ok": False, "detail": None}
    (tmp_path / "missing").write_text("x" * 32)
    monkeypatch.setattr(get_settings(), "sunshine_gateway_url", "http://127.0.0.1:9")
    r = await client.get(f"{B}/sunshine/settings", headers=auth_headers)
    assert r.json()["gateway"]["ok"] is False and r.json()["gateway"]["detail"]


# ── 一台 PC：誰看得到什麼 ──

async def test_what_each_person_sees(client, db_session, auth_headers, gateway) -> None:
    await _on(db_session)
    player, reader, manager, outsider = [await make_user(db_session) for _ in range(4)]
    ip = await make_ip(db_session)
    await make_host(db_session, ip, gateway, grant=[player])
    for u, level in ((player, "read"), (reader, "write"), (manager, "admin")):
        await _may(db_session, u, ip, level)
    url = f"{B}/addresses/{ip.id}/sunshine"
    assert (await client.get(url, headers=auth(outsider))).status_code == 404

    r = (await client.get(url, headers=auth(reader))).json()      # 有寫入權也不代表可以連
    assert (r["can_connect"], r["can_manage"], r["apps"], r["config"], r["host_name"]) == (False, False, [], None, None)

    r = (await client.get(url, headers=auth(player))).json()
    assert r["can_connect"] and not r["can_manage"] and r["paired"] and r["config"] is None
    assert [a["id"] for a in r["apps"]] == ["desk", "vmon"] and "app_id" not in r["apps"][0]
    assert r["limits"]["fps"] == 30                               # PC 設 60，全站預設 30，取低的

    r = (await client.get(url, headers=auth(manager))).json()     # 能管理不代表能連
    assert not r["can_connect"] and r["can_manage"]
    assert [u["name"] for u in r["config"]["users"]] == [player.username] and r["config"]["apps"][0]["app_id"] == DESKTOP

    r = (await client.get(url, headers=auth_headers)).json()      # 系統管理員也要列進名單才能連
    assert not r["can_connect"] and r["can_manage"]


async def test_who_is_using_the_pc_is_only_told_to_managers(client, db_session, auth_headers, gateway) -> None:
    await _on(db_session)
    a, b = await make_user(db_session), await make_user(db_session)
    ip = await make_ip(db_session)
    await make_host(db_session, ip, gateway, grant=[a, b])
    for u in (a, b):
        await _may(db_session, u, ip, "read")
    row = await SS.reserve(db_session, user=a, ip=ip, profile="desk", request_id=uuid.uuid4())
    await db_session.commit()
    await SS.claim(row.id, a.id)
    url = f"{B}/addresses/{ip.id}/sunshine"
    busy = (await client.get(url, headers=auth(b))).json()["busy"]
    assert (busy["mine"], busy["live"], busy["user"], busy["app"]) == (False, True, None, None)
    assert (await client.get(url, headers=auth(a))).json()["busy"]["mine"] is True
    assert (await client.get(url, headers=auth_headers)).json()["busy"]["user"] == a.username


async def test_managers_can_look_people_up_without_seeing_the_whole_directory(client, db_session, auth_headers) -> None:
    await _on(db_session)
    manager, player, gone, writer = [await make_user(db_session) for _ in range(4)]
    player.display_name, gone.is_active = "Zed Player_1", False
    db_session.add(Group(name="zed-gamers"))
    ip = await make_ip(db_session)
    await _may(db_session, manager, ip, "admin")
    await _may(db_session, writer, ip, "write")
    url = f"{B}/addresses/{ip.id}/sunshine/principals"
    r = (await client.get(url, headers=auth(manager), params={"q": "zed"})).json()
    assert [(u["name"], u["display_name"]) for u in r["users"]] == [(player.username, "Zed Player_1")]
    assert [g["name"] for g in r["groups"]] == ["zed-gamers"]
    r = (await client.get(url, headers=auth(manager), params={"q": gone.username})).json()   # 停用的帳號不列
    assert r["users"] == []
    r = (await client.get(url, headers=auth(manager), params={"q": "%"})).json()             # 不能用萬用字元一次倒出來
    assert r == {"users": [], "groups": []}
    assert (await client.get(url, headers=auth(manager))).status_code == 422
    assert (await client.get(url, headers=auth(writer), params={"q": "zed"})).status_code == 403


# ── 設定 ──

async def test_a_subnet_manager_sets_up_a_pc(client, db_session) -> None:
    await _on(db_session)
    manager, player, writer = [await make_user(db_session) for _ in range(3)]
    ip = await make_ip(db_session)
    await _may(db_session, manager, ip, "admin")
    await _may(db_session, writer, ip, "write")
    await _may(db_session, player, ip, "read")
    url = f"{B}/addresses/{ip.id}/sunshine"
    assert (await client.put(url, headers=auth(writer), json=body())).status_code == 403
    r = await client.put(url, headers=auth(manager), json=body(user_ids=[str(player.id)]))
    assert r.status_code == 200, r.text
    cfg = r.json()["config"]
    assert cfg["revision"] == 1 and cfg["pair_state"] == "unpaired" and len(cfg["apps"][0]["id"]) >= 4
    assert not r.json()["paired"]
    assert (await client.get(url, headers=auth(player))).json()["can_connect"] is True

    # 改名稱時代號不變（瀏覽器記住的設定還對得上）；自己編的代號不採用
    app = {**cfg["apps"][0], "name": "桌面"}
    r = await client.put(url, headers=auth(manager), json=body(
        revision=1, apps=[app, {"id": "mine1234", "app_id": 5, "name": "X"}], user_ids=[str(player.id)]))
    apps = r.json()["config"]["apps"]
    assert apps[0]["id"] == app["id"] and apps[0]["name"] == "桌面" and apps[1]["id"] != "mine1234"

    stale = await client.put(url, headers=auth(manager), json=body(revision=1))
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "sun_conflict"
    assert (await client.put(url, headers=auth(manager), json=body(revision=2, user_ids=[str(uuid.uuid4())]))
            ).status_code == 422
    twice = [{"app_id": 5, "name": "a"}, {"app_id": 5, "name": "b"}]
    assert (await client.put(url, headers=auth(manager), json=body(revision=2, apps=twice))).status_code == 422
    log = (await db_session.execute(select(AuditLog).where(AuditLog.action == "sunshine.host_updated")
                                    .order_by(AuditLog.id))).scalars().first()
    assert log.diff["after"]["users"] == [player.username] and log.diff["before"]["enabled"] is False


async def test_taking_someone_off_the_list_stops_their_session(client, db_session, auth_headers, gateway) -> None:
    await _on(db_session)
    a = await make_user(db_session)
    ip = await make_ip(db_session)
    host = await make_host(db_session, ip, gateway, grant=[a])
    await _may(db_session, a, ip, "read")
    row = await SS.reserve(db_session, user=a, ip=ip, profile="desk", request_id=uuid.uuid4())
    await db_session.commit()
    await SS.claim(row.id, a.id)
    r = await client.put(f"{B}/addresses/{ip.id}/sunshine", headers=auth_headers,
                         json=body(revision=host.revision, apps=APPS))
    assert r.status_code == 200, r.text
    assert await SS.beat(row.id) == SS.Stop("revoked", True)


async def test_changing_the_port_needs_a_new_pairing(client, db_session, auth_headers, gateway) -> None:
    await _on(db_session)
    ip = await make_ip(db_session)
    host = await make_host(db_session, ip, gateway)
    r = await client.put(f"{B}/addresses/{ip.id}/sunshine", headers=auth_headers,
                         json=body(revision=host.revision, base_port=48989))
    cfg = r.json()["config"]
    assert (cfg["pair_state"], cfg["frozen_reason"], cfg["base_port"]) == ("frozen", "port_changed", 48989)
    assert r.json()["paired"] is False


async def test_check_and_unpair(client, db_session, auth_headers, gateway) -> None:
    ip = await make_ip(db_session)
    url = f"{B}/addresses/{ip.id}/sunshine"
    assert (await client.post(f"{url}/check", headers=auth_headers)).status_code == 404   # 還沒設定
    await make_host(db_session, ip, gateway)
    r = await client.post(f"{url}/check", headers=auth_headers)
    last = r.json()["config"]["last_check"]
    assert last["error"] is None and last["identity"] is True and len(last["apps"]) == 2
    r = await client.delete(f"{url}/pairing", headers=auth_headers)
    assert r.status_code == 200 and r.json()["config"]["pair_state"] == "unpaired"
    actions = set((await db_session.execute(select(AuditLog.action))).scalars())
    assert {"sunshine.checked", "sunshine.unpaired"} <= actions


async def test_loopback_and_reserved_targets_are_refused(client, db_session, auth_headers, gateway, redis) -> None:
    ip = await make_ip(db_session, "127.0.0.1")
    await make_host(db_session, ip, paired=False)
    for path in ("check", "pairings"):
        r = await client.post(f"{B}/addresses/{ip.id}/sunshine/{path}", headers=auth_headers)
        assert r.status_code == 403 and r.json()["detail"]["code"] == "console_target_blocked"


# ── 配對 ──

async def test_pairing_through_the_api(client, db_session, auth_headers, gateway, redis) -> None:
    ip = await make_ip(db_session)
    await make_host(db_session, ip, paired=False)
    gateway.pc("198.51.100.20")
    url = f"{B}/addresses/{ip.id}/sunshine/pairings"
    r = await client.post(url, headers=auth_headers)
    assert r.status_code == 201 and r.json()["pin"] == gateway.pin and r.headers["cache-control"] == "no-store"
    again = await client.post(url, headers=auth_headers)
    assert again.status_code == 409 and again.json()["detail"]["code"] == "sun_pair_running"

    status = f"{B}/sunshine/pairings/{r.json()['pairing_id']}"
    stranger = await make_user(db_session)
    await db_session.commit()
    assert (await client.get(status, headers=auth(stranger))).status_code == 404
    waiting = await client.get(status, headers=auth_headers)
    assert waiting.json()["state"] == "waiting" and gateway.pin not in waiting.text
    gateway.pair_answer.set_result(True)
    for _ in range(50):
        await asyncio.sleep(0.05)
        if (await client.get(status, headers=auth_headers)).json()["state"] != "waiting":
            break
    assert (await client.get(status, headers=auth_headers)).json()["state"] == "paired"
    assert (await client.get(f"{B}/addresses/{ip.id}/sunshine", headers=auth_headers)).json()["paired"] is True
    pins = [a for a in (await db_session.execute(select(AuditLog))).scalars() if gateway.pin in str(a.diff)]
    assert not pins                                       # PIN 不進稽核


async def test_pairing_with_an_unreachable_pc_says_so(client, db_session, auth_headers, gateway, redis) -> None:
    ip = await make_ip(db_session)
    await make_host(db_session, ip, paired=False)
    r = await client.post(f"{B}/addresses/{ip.id}/sunshine/pairings", headers=auth_headers)
    assert r.status_code == 502 and r.json()["detail"]["code"] == "sun_host_unreachable"


async def test_cancelling_a_pairing(client, db_session, auth_headers, gateway, redis) -> None:
    ip = await make_ip(db_session)
    await make_host(db_session, ip, paired=False)
    gateway.pc("198.51.100.20")
    r = await client.post(f"{B}/addresses/{ip.id}/sunshine/pairings", headers=auth_headers)
    status = f"{B}/sunshine/pairings/{r.json()['pairing_id']}"
    assert (await client.delete(status, headers=auth_headers)).status_code == 204
    for _ in range(60):
        await asyncio.sleep(0.05)
        state = (await client.get(status, headers=auth_headers)).json()["state"]
        if state != "waiting":
            break
    assert state == "cancelled"


# ── 票證 ──

async def test_ticket_is_for_people_on_the_list_only(client, db_session, auth_headers, gateway, redis) -> None:
    await _on(db_session)
    a = await make_user(db_session)
    ip = await make_ip(db_session)
    host = await make_host(db_session, ip, gateway, grant=[a])
    await _may(db_session, a, ip, "read")
    url, req = f"{B}/addresses/{ip.id}/sunshine/sessions", {"profile": "desk", "request_id": str(uuid.uuid4())}
    denied = await client.post(url, headers=auth_headers, json=req)
    assert denied.status_code == 403 and denied.json()["detail"]["code"] == "sun_not_permitted"
    r = await client.post(url, headers=auth(a), json=req)
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["ticket"] not in out["ws_path"] and out["ws_path"].endswith(f"/sunshine/ws?session={out['session_id']}")
    assert out["limits"] == {"width": host.max_width, "height": host.max_height, "fps": 30,
                             "bitrate_kbps": host.max_bitrate_kbps}
    assert all(out["ticket"] not in k for k in redis.store) and list(redis.ttl.values()) == [30]
    again = await client.post(url, headers=auth(a), json=req)
    assert again.json()["session_id"] == out["session_id"] and again.json()["ticket"] != out["ticket"]
    other = await client.post(url, headers=auth(a), json={"profile": "nope", "request_id": str(uuid.uuid4())})
    assert other.status_code == 409 and other.json()["detail"]["code"] == "sun_not_permitted"

    host = await db_session.get(SunshineHost, host.id)
    host.paired_address = "198.51.100.99"                 # IP 改號：配對凍結，而且要留在資料庫
    await db_session.commit()
    r = await client.post(url, headers=auth(a), json={"profile": "desk", "request_id": str(uuid.uuid4())})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "sun_not_paired"
    await db_session.refresh(host)
    assert host.frozen_reason == "address_changed"


# ── 連線列表 ──

async def _live(db, user, ip) -> SunshineSession:
    row = await SS.reserve(db, user=user, ip=ip, profile="desk", request_id=uuid.uuid4())
    await db.commit()
    await SS.claim(row.id, user.id)
    return row


async def test_the_list_shows_own_and_managed_sessions(client, db_session, auth_headers, gateway) -> None:
    await _on(db_session)
    a, b, manager = [await make_user(db_session) for _ in range(3)]
    ip = await make_ip(db_session)
    await make_host(db_session, ip, gateway, grant=[a, b])
    for u, level in ((a, "read"), (b, "read"), (manager, "admin")):
        await _may(db_session, u, ip, level)
    row = await _live(db_session, a, ip)
    url = f"{B}/sunshine/sessions"
    for u, n in ((a, 1), (b, 0), (manager, 1)):
        r = (await client.get(url, headers=auth(u))).json()
        assert r["total"] == n, u.username
    r = (await client.get(url, headers=auth_headers)).json()["items"][0]
    assert (r["username"], r["mine"], r["status"], r["app_name"]) == (a.username, False, "connecting", "Desktop")
    await SS.finish(row.id, "left")
    assert (await client.get(url, headers=auth_headers)).json()["total"] == 0
    assert (await client.get(url, headers=auth_headers, params={"state": "all"})).json()["total"] == 1


async def test_the_list_is_sorted_by_the_server(client, db_session, auth_headers, gateway) -> None:
    await _on(db_session)
    rows = {}
    for app in ("Beta", "Alpha", "Gamma"):
        row = SunshineSession(username="u", app_name=app, address="198.51.100.9", host_unique_id=app, status="closed",
                              request_id=uuid.uuid4(), profile_id="desk", app_id=1, gateway_host_id=1,
                              end_mode="keep", keep_seconds=60)
        db_session.add(row)
        rows[app] = row
    await db_session.commit()
    url = f"{B}/sunshine/sessions"
    for order, want in (("asc", ["Alpha", "Beta", "Gamma"]), ("desc", ["Gamma", "Beta", "Alpha"])):
        r = await client.get(url, headers=auth_headers, params={"state": "all", "sort": "app_name", "order": order})
        assert [i["app_name"] for i in r.json()["items"]] == want
    assert (await client.get(url, headers=auth_headers, params={"sort": "password"})).status_code == 422


async def test_ending_sessions(client, db_session, auth_headers, gateway) -> None:
    await _on(db_session)
    a, b = await make_user(db_session), await make_user(db_session)
    ip = await make_ip(db_session)
    await make_host(db_session, ip, gateway, grant=[a])
    await _may(db_session, a, ip, "read")
    await _may(db_session, b, ip, "write")
    row = await _live(db_session, a, ip)
    url = f"{B}/sunshine/sessions/{row.id}"
    assert (await client.delete(url, headers=auth(b))).status_code == 404
    r = await client.delete(url, headers=auth_headers)
    assert r.status_code == 422 and r.json()["detail"]["code"] == "sun_reason_required"

    # 自己：只中斷畫面
    assert (await client.delete(url, headers=auth(a), params={"mode": "disconnect"})).status_code == 200
    assert await SS.beat(row.id) == SS.Stop("user", False)
    # 管理員：不管選哪個都連程式一起結束
    r = await client.delete(url, headers=auth_headers, params={"mode": "disconnect", "reason": "維護"})
    assert r.status_code == 200 and await SS.beat(row.id) == SS.Stop("admin", True)
    log = (await db_session.execute(select(AuditLog).where(AuditLog.action == "sunshine.session_stopped")
                                    .order_by(AuditLog.id.desc()))).scalars().first()
    assert log.diff["reason"] == "維護" and log.diff["mode"] == "quit"


async def test_ending_a_kept_application(client, db_session, gateway) -> None:
    await _on(db_session)
    a = await make_user(db_session)
    ip = await make_ip(db_session)
    await make_host(db_session, ip, gateway, grant=[a])
    await _may(db_session, a, ip, "read")
    row = await _live(db_session, a, ip)
    await SS.prepare(row.id)
    gateway.pcs["198.51.100.20"].current_game = DESKTOP
    await SS.finish(row.id, "left")
    item = (await client.get(f"{B}/sunshine/sessions", headers=auth(a))).json()["items"][0]
    assert item["app_open"] and item["quit_at"] and item["status"] == "closed"
    busy = (await client.get(f"{B}/addresses/{ip.id}/sunshine", headers=auth(a))).json()["busy"]
    assert busy["mine"] and not busy["live"] and busy["until"] and busy["app"] == "Desktop"
    await client.delete(f"{B}/sunshine/sessions/{row.id}", headers=auth(a))
    await SS.sweep()
    assert gateway.pcs["198.51.100.20"].cancels == 1
    assert (await client.get(f"{B}/sunshine/sessions", headers=auth(a))).json()["total"] == 0


# ── IP 詳細資料、連線管理、系統檢查 ──

async def test_connection_list_follows_the_grant(client, db_session, auth_headers, gateway) -> None:
    from app.mcp.tools import list_connection_targets
    a, b = await make_user(db_session), await make_user(db_session)
    ip = await make_ip(db_session)
    ip.ssh_enabled = True
    await make_host(db_session, ip, gateway, grant=[a])
    for u, level in ((a, "read"), (b, "write")):
        await _may(db_session, u, ip, level)
    url = f"{B}/addresses/connections/targets"

    async def shown(headers) -> list[tuple[bool, bool]]:
        rows = (await client.get(url, headers=headers)).json()
        return [(r["ssh_available"], r["sunshine_available"]) for r in rows]
    assert await shown(auth(a)) == []                     # 全站還沒開
    await _on(db_session)
    assert await shown(auth(a)) == [(False, True)]        # 名單裡的人：只有 Sunshine，沒有 SSH
    assert await shown(auth(b)) == [(True, False)]        # 有寫入權：有 SSH，沒有 Sunshine
    assert await shown(auth_headers) == [(True, False)]
    out = await list_connection_targets(db_session, user=a)
    assert [(i["ssh"], i["sunshine"]) for i in out["items"]] == [(False, True)]
    assert (await list_connection_targets(db_session, user=a, protocol="ssh"))["total"] == 0
    assert (await list_connection_targets(db_session, user=a, protocol="sunshine"))["total"] == 1
    assert (await list_connection_targets(db_session, user=b, protocol="sunshine"))["total"] == 0
    for u, yes in ((a, True), (b, False)):
        assert (await client.get(f"{B}/addresses/{ip.id}", headers=auth(u))).json()["sunshine_available"] is yes


async def test_a_grant_does_not_reveal_an_ip_the_person_cannot_read(client, db_session, gateway) -> None:
    await _on(db_session)
    a = await make_user(db_session)
    ip = await make_ip(db_session)
    await make_host(db_session, ip, gateway, grant=[a])
    await _may(db_session, a, await make_ip(db_session, "198.51.100.200"), "read")
    assert (await client.get(f"{B}/addresses/connections/targets", headers=auth(a))).json() == []


async def test_self_check_only_mentions_the_gateway_when_it_matters(db_session, gateway, monkeypatch, tmp_path) -> None:
    from app.core.config import get_settings
    from app.services.self_check import _sunshine_check
    assert (await _sunshine_check(db_session)).status == "ok"
    monkeypatch.setattr(get_settings(), "sunshine_gateway_secret_file", str(tmp_path / "missing"))
    assert await _sunshine_check(db_session) is None      # 沒裝也沒開：不列
    await _on(db_session)
    missing = await _sunshine_check(db_session)
    assert missing.status == "warn" and missing.fix
    (tmp_path / "missing").write_text("x" * 32)
    monkeypatch.setattr(get_settings(), "sunshine_gateway_url", "http://127.0.0.1:9")
    assert (await _sunshine_check(db_session)).status == "bad"
