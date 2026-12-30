"""裝置的資產生命週期（0273）：欄位、篩選、批次設定、匯入與到期提醒。"""
from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest
from app.core.security import hash_password
from app.models.device import Device
from app.models.notification import Notification
from app.models.user import User
from app.services import device_lifecycle as L
from app.services.auth import issue_access_token
from app.services.domains import today as _today
from sqlalchemy import select

TODAY = _today()


async def _dev(db, name: str, **kw) -> Device:
    d = Device(name=f"{name}-{uuid.uuid4().hex[:6]}", **kw)
    db.add(d)
    await db.commit()
    return d


async def _names(client, headers, **params) -> set[str]:
    r = await client.get("/api/v1/devices", headers=headers, params=params)
    assert r.status_code == 200, r.text
    return {x["name"] for x in r.json()["items"]}


async def test_fields_round_trip_and_validation(client, auth_headers) -> None:
    r = await client.post("/api/v1/devices", headers=auth_headers, json={
        "name": "sw-a", "asset_tag": "A-001", "warranty_until": "2030-01-31"})
    assert r.status_code == 201, r.text
    d = r.json()
    assert (d["lifecycle"], d["asset_tag"], d["warranty_until"], d["support_until"]) == ("active", "A-001", "2030-01-31", None)
    url = f"/api/v1/devices/{d['id']}"
    r = await client.patch(url, headers=auth_headers, json={"lifecycle": "retired", "warranty_until": None,
                                                            "purchased_on": "2025-02-01"})
    assert r.status_code == 200, r.text
    assert (r.json()["lifecycle"], r.json()["warranty_until"], r.json()["purchased_on"]) == ("retired", None, "2025-02-01")
    for bad in ({"lifecycle": "gone"}, {"lifecycle": None}, {"warranty_until": "31/01/2030"}):
        assert (await client.patch(url, headers=auth_headers, json=bad)).status_code == 422
    # 沒送的欄位不變（整合與舊的用戶端不會送這些）
    r = await client.patch(url, headers=auth_headers, json={"name": "sw-b"})
    assert r.json()["lifecycle"] == "retired" and r.json()["asset_tag"] == "A-001"


async def test_list_filters_and_search(client, auth_headers, db_session) -> None:
    soon = await _dev(db_session, "soon", warranty_until=TODAY + timedelta(days=10), asset_tag="TAG-77")
    eos = await _dev(db_session, "eos", support_until=TODAY + timedelta(days=90))
    old = await _dev(db_session, "old", warranty_until=TODAY - timedelta(days=1))
    far = await _dev(db_session, "far", warranty_until=TODAY + timedelta(days=91), lifecycle="stock")
    gone = await _dev(db_session, "gone", warranty_until=TODAY + timedelta(days=5), lifecycle="retired")
    none = await _dev(db_session, "none")
    assert await _names(client, auth_headers, due="soon") == {soon.name, eos.name}
    assert await _names(client, auth_headers, due="expired") == {old.name}
    assert await _names(client, auth_headers, due="missing") == {none.name}
    assert await _names(client, auth_headers, lifecycle="stock") == {far.name}
    assert await _names(client, auth_headers, lifecycle="retired") == {gone.name}
    assert await _names(client, auth_headers, q="tag-77") == {soon.name}
    assert (await client.get("/api/v1/devices?due=never", headers=auth_headers)).status_code == 422


async def test_bulk_changes_only_what_was_given(client, auth_headers, db_session) -> None:
    a = await _dev(db_session, "a", warranty_until=TODAY, purchased_on=TODAY)
    b = await _dev(db_session, "b", lifecycle="stock")
    ghost = str(uuid.uuid4())
    r = await client.post("/api/v1/devices/bulk-lifecycle", headers=auth_headers, json={
        "ids": [str(a.id), str(b.id), ghost], "warranty_until": "2031-05-01", "purchased_on": None})
    assert r.status_code == 200, r.text
    assert (r.json()["updated"], [e["error"] for e in r.json()["errors"]]) == (2, ["not_found"])
    for d in (a, b):
        await db_session.refresh(d)
    assert (a.warranty_until, a.purchased_on, a.lifecycle) == (date(2031, 5, 1), None, "active")
    assert (b.warranty_until, b.lifecycle) == (date(2031, 5, 1), "stock")
    r = await client.post("/api/v1/devices/bulk-lifecycle", headers=auth_headers, json={"ids": [str(a.id)]})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "bulk_nothing_to_change"


async def test_bulk_needs_write_permission_on_each_device(client, db_session) -> None:
    from app.models.permission import Permission
    a, b, c = [await _dev(db_session, n) for n in ("a", "b", "c")]
    user = User(username=f"u-{uuid.uuid4().hex[:6]}", email=f"{uuid.uuid4().hex[:6]}@example.com", is_admin=False,
                is_active=True, password_hash=hash_password("Test-pass-1234"))
    db_session.add(user)
    await db_session.commit()
    headers = {"Authorization": f"Bearer {issue_access_token(user)}"}
    for d, level in ((a, "write"), (b, "read")):
        db_session.add(Permission(principal_type="user", principal_id=user.id, object_type="device",
                                  object_id=d.id, level=level))
    await db_session.commit()
    r = await client.post("/api/v1/devices/bulk-lifecycle", headers=headers, json={
        "ids": [str(a.id), str(b.id), str(c.id)], "lifecycle": "retired"})
    assert r.json()["updated"] == 1
    # 看不到的那台只說找不到，不透露名稱
    assert {(e["error"], "name" in e) for e in r.json()["errors"]} == {("no_permission", True), ("not_found", False)}
    for d in (a, b, c):
        await db_session.refresh(d)
    assert [d.lifecycle for d in (a, b, c)] == ["retired", "active", "active"]


@pytest.mark.parametrize(("days", "expected"), [(91, None), (90, 90), (31, 90), (30, 30), (7, 7), (1, 7), (0, 0),
                                                (-1, 0), (-2, None)])
def test_buckets(days, expected) -> None:
    assert L.bucket(TODAY + timedelta(days=days), TODAY) == expected


async def test_one_reminder_for_a_batch_and_once_per_threshold(db_session, admin_user) -> None:
    day = date(2030, 6, 1)
    for i in range(7):
        await _dev(db_session, f"d{i}", warranty_until=day)
    await _dev(db_session, "retired", warranty_until=day, lifecycle="retired")
    await _dev(db_session, "ancient", warranty_until=date(2020, 1, 1))

    async def run(on: date) -> tuple[int, int]:
        got = await L.check_device_lifecycle(db_session, today=on)
        await db_session.commit()
        rows = (await db_session.execute(select(Notification).where(
            Notification.user_id == admin_user.id, Notification.title_key == "notif.device_lifecycle"))).scalars().all()
        return got["notified"], len(rows)

    assert await run(day - timedelta(days=120)) == (0, 0)
    assert await run(day - timedelta(days=60)) == (7, 1)
    n = (await db_session.execute(select(Notification).where(
        Notification.title_key == "notif.device_lifecycle"))).scalars().first()
    assert n.params["count"] == 7 and n.params["names"].endswith("…") and n.link == "/devices?due=soon"
    assert await run(day - timedelta(days=59)) == (0, 1)
    assert await run(day - timedelta(days=30)) == (7, 2)
    # 換了日期就重新計算
    d = (await db_session.execute(select(Device).where(Device.name.like("d0-%")))).scalar_one()
    d.warranty_until = day - timedelta(days=5)
    await db_session.commit()
    assert await run(day - timedelta(days=29)) == (1, 3)


async def test_reminder_can_be_turned_off(db_session, admin_user, monkeypatch) -> None:
    from app.services import system_config
    await _dev(db_session, "x", warranty_until=TODAY)

    async def off(_s) -> dict:
        return {L.EVENT: {"in_app": False, "email": False}}
    monkeypatch.setattr(system_config, "get_notification_matrix", off)
    assert (await L.check_device_lifecycle(db_session))["notified"] == 0


@pytest.mark.parametrize(("text", "expected"), [
    ("2027-03-31", date(2027, 3, 31)), ("2027/3/31", date(2027, 3, 31)), ("20270331", date(2027, 3, 31)),
    ("46477", date(2027, 3, 31)), ("2027-03-31 00:00:00", date(2027, 3, 31)),
    ("31/03/2027", None), ("2027-13-01", None), ("soon", None)])
def test_import_dates(text, expected) -> None:
    from app.services.device_import import RowResult, _date
    res = RowResult(line=2, name="x")
    assert _date(text, "warranty_until", res) == expected
    assert [m["code"] for m in res.messages] == ([] if expected else ["bad_date"])


async def test_import_writes_and_reports(db_session) -> None:
    from app.services.device_import import import_devices
    rows = [["名稱", "狀態", "資產編號", "採購日", "保固到期日", "停止支援日"],
            ["imp-1", "庫存", "T1", "2025-01-02", "2028/01/02", ""],
            ["imp-2", "壞掉", "", "", "", ""],
            ["imp-3", "", "", "02/01/2025", "", ""]]
    out = await import_devices(db_session, rows, dry_run=False)
    assert [r.action for r in out.rows] == ["create", "error", "error"]
    assert [m["code"] for r in out.rows for m in r.messages] == ["bad_lifecycle", "bad_date"]
    d = (await db_session.execute(select(Device).where(Device.name == "imp-1"))).scalar_one()
    assert (d.lifecycle, d.asset_tag, d.purchased_on, d.warranty_until, d.support_until) == (
        "stock", "T1", date(2025, 1, 2), date(2028, 1, 2), None)


async def test_ai_tools_show_it(db_session, admin_user) -> None:
    from app.mcp.tools import get_device, list_devices
    d = await _dev(db_session, "ai", warranty_until=TODAY + timedelta(days=3), asset_tag="Z9")
    await _dev(db_session, "other")
    got = await list_devices(db_session, user=admin_user, due="soon")
    assert [x["name"] for x in got["devices"]] == [d.name]
    one = await get_device(db_session, user=admin_user, device_id=str(d.id))
    assert (one["lifecycle"], one["asset_tag"], one["warranty_until"]) == ("active", "Z9", d.warranty_until.isoformat())


async def test_list_by_model(client, auth_headers, db_session) -> None:
    """型號頁的裝置數點進來：只列使用這個型號的裝置，總數也要一致。"""
    from app.models.device_model import DeviceModel
    m = DeviceModel(manufacturer="Acme", model=f"X-{uuid.uuid4().hex[:6]}", u_height=1, components={})
    db_session.add(m)
    await db_session.flush()
    mine = await _dev(db_session, "with-model", device_model_id=m.id)
    await _dev(db_session, "without")
    assert await _names(client, auth_headers, model_id=str(m.id)) == {mine.name}
    r = await client.get("/api/v1/devices", headers=auth_headers, params={"model_id": str(m.id), "page_size": 1})
    assert r.json()["total"] == 1
    assert await _names(client, auth_headers, model_id=str(uuid.uuid4())) == set()


async def test_expiry_and_replacement_interval(client, auth_headers, db_session, admin_user) -> None:
    """要定期更換的東西（UPS 電池、零食包）：到期日 30 天前才開始提醒，換新之後重新計算。"""
    r = await client.post("/api/v1/devices", headers=auth_headers, json={"name": "bag", "expires_on": (TODAY + timedelta(days=60)).isoformat(), "replace_months": 6})
    assert r.status_code == 201, r.text
    url = f"/api/v1/devices/{r.json()['id']}"
    assert r.json()["replace_months"] == 6
    for bad in (0, 121):
        assert (await client.patch(url, headers=auth_headers, json={"replace_months": bad})).status_code == 422
    assert await _names(client, auth_headers, due="soon") == set()
    assert await _names(client, auth_headers, due="missing") == set()              # 有到期日就不算沒填
    assert (await L.check_device_lifecycle(db_session))["notified"] == 0
    await client.patch(url, headers=auth_headers, json={"expires_on": (TODAY + timedelta(days=30)).isoformat()})
    assert await _names(client, auth_headers, due="soon") == {"bag"}
    assert (await L.check_device_lifecycle(db_session))["notified"] == 1
    assert (await L.check_device_lifecycle(db_session))["notified"] == 0
    await client.patch(url, headers=auth_headers, json={"expires_on": (TODAY + timedelta(days=183)).isoformat()})
    assert await _names(client, auth_headers, due="soon") == set()
    await client.patch(url, headers=auth_headers, json={"expires_on": (TODAY - timedelta(days=1)).isoformat()})
    assert await _names(client, auth_headers, due="expired") == {"bag"}
    r = await client.post("/api/v1/devices/bulk-lifecycle", headers=auth_headers, json={"ids": [url.rsplit("/", 1)[1]], "expires_on": None, "replace_months": 3})
    assert r.json()["updated"] == 1
    got = (await client.get(url, headers=auth_headers)).json()
    assert (got["expires_on"], got["replace_months"]) == (None, 3)


async def test_import_expiry(db_session) -> None:
    from app.services.device_import import import_devices
    out = await import_devices(db_session, [["名稱", "到期日", "每幾個月更換"], ["exp-1", "2027-06-30", "6"], ["exp-2", "", "500"]], dry_run=False)
    assert [r.action for r in out.rows] == ["create", "error"]
    d = (await db_session.execute(select(Device).where(Device.name == "exp-1"))).scalar_one()
    assert (d.expires_on, d.replace_months) == (date(2027, 6, 30), 6)
