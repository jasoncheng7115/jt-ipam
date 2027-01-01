"""機房平面圖改版（遷移 0280，2026-12-28）：沒有底圖也能用的真實比例房間、房間物件、機櫃狀態。

- 房間寬深、房間物件與底圖透明度跟機櫃位置一起存、同一個版本檢查；舊用戶端只送 positions 時其他維持原樣
- 物件有型別允許清單、大小範圍與數量上限
- 沒有底圖時改房間大小，機櫃留在原本的公分位置（有底圖是校正比例，跟著底圖走）
- /floor-stats：每櫃的使用列數、裝置、電力、離線、異常；只算看得到的，異常只給管理員
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from app.models.address import IPAddress
from app.models.anomaly_observation import AnomalyObservation
from app.models.device import Device
from app.models.location import Location, Rack
from app.models.physical import DevicePowerProfile
from app.models.section import Section
from app.models.subnet import Subnet


async def _room(db, **kw):  # type: ignore[no-untyped-def]
    loc = Location(name="範例機房", **kw)
    db.add(loc)
    await db.flush()
    r1, r2 = Rack(name="R01", location_id=loc.id, u_height=10), Rack(name="R02", location_id=loc.id)
    db.add_all([r1, r2])
    await db.commit()
    return loc, r1, r2


def _pos(r, x, y=0.5):  # type: ignore[no-untyped-def]
    return {"id": str(r.id), "pos_x": x, "pos_y": y, "pos_rot": 0}


def _obj(**kw):  # type: ignore[no-untyped-def]
    return {"id": "a1", "type": "door", "x": 0.5, "y": 0.5, "w": 0.1, "h": 0.02, "rot": 0, "label": None, **kw}


async def _racks(client, auth_headers, loc):  # type: ignore[no-untyped-def]
    items = (await client.get(f"/api/v1/racks?location_id={loc.id}", headers=auth_headers)).json()["items"]
    return {x["name"]: x for x in items}


@pytest.mark.anyio
async def test_room_and_objects_are_saved_with_the_positions(client, auth_headers, db_session) -> None:
    loc, r1, _r2 = await _room(db_session)
    url = f"/api/v1/locations/{loc.id}"
    before = (await client.get(f"{url}/layout", headers=auth_headers)).json()
    assert before["room"] is None and before["objects"] == [] and before["has_floor_plan"] is False
    r = await client.put(f"{url}/rack-positions", headers=auth_headers, json={
        "positions": [_pos(r1, 0.25)], "room": {"width_mm": 9000, "depth_mm": 6000},
        "objects": [_obj(flip=True), _obj(id="t", type="text", label="備品區")], "plan_opacity": 40,
        "revision": before["revision"]})
    assert r.status_code == 200, r.text
    after = (await client.get(f"{url}/layout", headers=auth_headers)).json()
    assert after["revision"] == r.json()["revision"] != before["revision"]
    assert after["room"] == {"width_mm": 9000, "depth_mm": 6000}
    assert after["plan_opacity"] == 40
    assert [o["type"] for o in after["objects"]] == ["door", "text"]
    assert after["objects"][1]["label"] == "備品區"
    assert after["objects"][0]["flip"] is True and "flip" not in after["objects"][1]      # 右開的門；沒換邊的跟以前存的一樣
    got = (await client.get(url, headers=auth_headers)).json()
    assert (got["room_width_mm"], got["room_depth_mm"]) == (9000, 6000)


@pytest.mark.anyio
async def test_objects_alone_change_the_revision_and_are_audited(client, auth_headers, db_session) -> None:
    from app.models.audit import AuditLog
    from sqlalchemy import select
    loc, _r1, _r2 = await _room(db_session)
    url = f"/api/v1/locations/{loc.id}"
    rev = (await client.get(f"{url}/layout", headers=auth_headers)).json()["revision"]
    r = await client.put(f"{url}/rack-positions", headers=auth_headers,
                         json={"positions": [], "objects": [_obj()], "revision": rev})
    assert r.status_code == 200 and r.json()["revision"] != rev
    stale = await client.put(f"{url}/rack-positions", headers=auth_headers,
                             json={"positions": [], "objects": [], "revision": rev})
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "floorplan_conflict"
    diffs = [a.diff for a in (await db_session.execute(select(AuditLog).where(
        AuditLog.object_type == "location", AuditLog.object_id == str(loc.id)))).scalars()]
    assert any("floor_objects" in (d or {}).get("changes", {}) for d in diffs)


@pytest.mark.anyio
async def test_old_clients_do_not_wipe_the_room(client, auth_headers, db_session) -> None:
    loc, r1, _r2 = await _room(db_session, room_width_mm=9000, room_depth_mm=6000, floor_objects=[_obj()],
                               floor_plan_opacity=50)
    url = f"/api/v1/locations/{loc.id}"
    r = await client.put(f"{url}/rack-positions", headers=auth_headers, json={"positions": [_pos(r1, 0.3)]})
    assert r.status_code == 200
    lay = (await client.get(f"{url}/layout", headers=auth_headers)).json()
    assert lay["room"]["width_mm"] == 9000 and len(lay["objects"]) == 1 and lay["plan_opacity"] == 50


@pytest.mark.anyio
@pytest.mark.parametrize("bad", [
    {"objects": [_obj(type="script")]},
    {"objects": [_obj(w=0)]},
    {"objects": [_obj(x=1.5)]},
    {"objects": [_obj(label="x" * 65)]},
    {"objects": [_obj(), _obj()]},                                   # 代號重複
    {"objects": [_obj(id=f"o{i}") for i in range(201)]},
    {"objects": [_obj(color="red")]},                                # 沒有的欄位
    {"room": {"width_mm": 500, "depth_mm": 6000}},
    {"room": {"width_mm": 9000, "depth_mm": 900_000}},
    {"room": {"width_mm": 9000}},
    {"plan_opacity": 101},
])
async def test_bad_layout_is_refused(client, auth_headers, db_session, bad) -> None:
    loc, _r1, _r2 = await _room(db_session)
    r = await client.put(f"/api/v1/locations/{loc.id}/rack-positions", headers=auth_headers,
                         json={"positions": [], **bad})
    assert r.status_code == 422, r.text


@pytest.mark.anyio
async def test_resizing_a_room_without_a_picture_keeps_racks_where_they_stand(client, auth_headers, db_session) -> None:
    loc, r1, _r2 = await _room(db_session, room_width_mm=10_000, room_depth_mm=5_000, floor_objects=[_obj()])
    r1.pos_x, r1.pos_y = 0.2, 0.4                                    # 2 m、2 m
    await db_session.commit()
    url = f"/api/v1/locations/{loc.id}"
    r = await client.patch(url, headers=auth_headers, json={"room_width_mm": 20_000, "room_depth_mm": 8_000})
    assert r.status_code == 200, r.text
    got = (await _racks(client, auth_headers, loc))["R01"]
    assert got["pos_x"] == pytest.approx(0.1) and got["pos_y"] == pytest.approx(0.25)
    o = (await client.get(f"{url}/layout", headers=auth_headers)).json()["objects"][0]
    assert o["x"] == pytest.approx(0.25) and o["w"] == pytest.approx(0.05)


@pytest.mark.anyio
async def test_door_on_the_far_wall_follows_the_wall(client, auth_headers, db_session) -> None:
    """房間加大時，靠右牆的門跟著牆走，不會留在房間中間；中間的門照原本的位置。"""
    doors = [_obj(id="d1", type="door", x=0.994, y=0.5, w=0.1, h=0.024, rot=90),
             _obj(id="d2", type="door", x=0.5, y=0.012, w=0.1, h=0.024, rot=0)]
    loc, _r1, _r2 = await _room(db_session, room_width_mm=10_000, room_depth_mm=5_000, floor_objects=doors)
    await db_session.commit()
    url = f"/api/v1/locations/{loc.id}"
    r = await client.patch(url, headers=auth_headers, json={"room_width_mm": 20_000, "room_depth_mm": 5_000})
    assert r.status_code == 200, r.text
    a, b = (await client.get(f"{url}/layout", headers=auth_headers)).json()["objects"]
    assert a["x"] == pytest.approx(0.997) and a["y"] == pytest.approx(0.5)
    assert b["x"] == pytest.approx(0.25)


@pytest.mark.anyio
async def test_first_size_or_a_picture_keeps_the_proportions(client, auth_headers, db_session) -> None:
    """第一次設定尺寸，或有底圖（尺寸是在校正底圖的比例）：0..1 的座標不動，畫面才不會跑掉。"""
    loc, r1, _r2 = await _room(db_session, floor_plan_path="floorplans/x.png")
    r1.pos_x, r1.pos_y = 0.2, 0.4
    await db_session.commit()
    url = f"/api/v1/locations/{loc.id}"
    for size in (10_000, 20_000):
        r = await client.patch(url, headers=auth_headers, json={"room_width_mm": size, "room_depth_mm": size})
        assert r.status_code == 200
        assert (await _racks(client, auth_headers, loc))["R01"]["pos_x"] == pytest.approx(0.2)


@pytest.mark.anyio
async def test_layout_needs_write_permission(client, db_session) -> None:
    from app.core.security import hash_password
    from app.models.permission import Permission
    from app.models.user import User
    from app.services.auth import issue_access_token
    loc, _r1, _r2 = await _room(db_session)
    u = User(username="ro", email="ro@t.local", display_name="U", password_hash=hash_password("TestPassword2026!"),
             auth_provider="local", is_active=True)
    db_session.add(u)
    await db_session.commit()
    h = {"Authorization": f"Bearer {issue_access_token(u)}"}
    assert (await client.get(f"/api/v1/locations/{loc.id}/floor-stats", headers=h)).status_code in (403, 404)
    db_session.add(Permission(object_type="location", object_id=loc.id, principal_type="user", principal_id=u.id, level="read"))
    await db_session.commit()
    url = f"/api/v1/locations/{loc.id}"
    assert (await client.put(f"{url}/rack-positions", headers=h, json={"positions": [], "objects": []})).status_code in (403, 404)
    st = (await client.get(f"{url}/floor-stats", headers=h)).json()
    assert st["alerts_visible"] is False
    assert {r["alerts"] for r in st["racks"]} == {None}


@pytest.mark.anyio
async def test_floor_stats_per_rack(client, auth_headers, db_session) -> None:
    loc, r1, r2 = await _room(db_session)
    now = datetime.now(UTC)
    sec = Section(name="s")
    db_session.add(sec)
    await db_session.flush()
    sub = Subnet(cidr="198.51.100.0/24", section_id=sec.id, scan_enabled=True)
    db_session.add(sub)
    d = {n: Device(name=n, type="server", rack_id=r1.id, u_position=p, u_size=s, rack_face=f, lifecycle=lc) for n, p, s, f, lc in (
        ("up", 1, 2, "front", "active"), ("rear", 2, 1, "rear", "active"), ("down", 5, 1, "front", "active"),
        ("spare", 8, 1, "front", "stock"))}
    db_session.add_all(d.values())
    await db_session.flush()
    for i, (n, seen) in enumerate((("up", now), ("down", now - timedelta(days=9)), ("spare", now - timedelta(days=9)))):
        db_session.add(IPAddress(subnet_id=sub.id, ip=f"198.51.100.{i + 1}", device_id=d[n].id, state="active",
                                 last_seen_scanner=seen))
    db_session.add(DevicePowerProfile(device_id=d["up"].id, planning_input_w=Decimal(450)))
    db_session.add(AnomalyObservation(category="ip_conflict", fingerprint="f1", ip="198.51.100.1", subnet_id=sub.id,
                                      first_seen_at=now, last_seen_at=now))
    db_session.add(AnomalyObservation(category="ip_conflict", fingerprint="f2", ip="198.51.100.2", subnet_id=sub.id,
                                      first_seen_at=now, last_seen_at=now, resolved_at=now))
    await db_session.commit()
    st = (await client.get(f"/api/v1/locations/{loc.id}/floor-stats", headers=auth_headers)).json()
    a = next(x for x in st["racks"] if x["name"] == "R01")
    assert (a["used"], a["rows"], a["unit"]) == (4, 10, "u"), "U1、U2（前後共用只算一次）、U5、U8"
    assert a["devices"] == 4 and a["known_total_w"] == 450
    assert a["offline"] == 1, "庫存中的裝置本來就不在線上，不算問題"
    assert a["alerts"] == 1, "已經消失的異常不算"
    assert {p["name"]: (p["offline"], p["alerts"]) for p in a["problems"]} == {"down": (True, 0), "up": (False, 1)}
    b = next(x for x in st["racks"] if x["id"] == str(r2.id))
    assert (b["used"], b["devices"], b["offline"], b["alerts"], b["problems"]) == (0, 0, 0, 0, [])
