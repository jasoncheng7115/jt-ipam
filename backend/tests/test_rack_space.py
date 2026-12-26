"""機櫃找空位與預留。"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from app.models.device import Device
from app.models.location import Location, Rack
from app.models.permission import Permission
from app.models.physical import DevicePowerPort, DevicePowerProfile, PowerFeed, PowerOutlet, PowerPanel
from app.models.rack_reservation import RackReservation
from app.services.rack_space import free_blocks
from sqlalchemy import select

from tests.test_rbac_dns_objects import _user, auth

pytestmark = pytest.mark.anyio
API = "/api/v1"


@pytest.fixture
async def racks(db_session):
    """a：10U，U1–U3 前面、U10 後面有裝置。b：10U 全空。c：層架。"""
    loc = Location(name=f"loc-{uuid.uuid4().hex[:6]}")
    db_session.add(loc)
    await db_session.flush()
    out = {n: Rack(name=n, u_height=10, location_id=loc.id if n == "a" else None, kind="shelf" if n == "c" else "rack") for n in "abc"}
    db_session.add_all(out.values())
    await db_session.flush()
    db_session.add_all([Device(name="low", type="server", rack_id=out["a"].id, u_position=1, u_size=3, rack_face="front"),
                        Device(name="back", type="pdu", rack_id=out["a"].id, u_position=10, u_size=1, rack_face="rear")])
    await db_session.commit()
    out["loc"] = loc
    return out


async def _find(client, headers, **kw) -> dict:
    r = await client.post(f"{API}/racks/find-space", headers=headers, json=kw)
    assert r.status_code == 200, r.text
    return r.json()


async def _reserve(client, headers, rack, pos, size, **kw):
    return await client.post(f"{API}/rack-reservations", headers=headers, json={
        "rack_id": str(rack.id), "u_position": pos, "u_size": size, "name": "專案 A", **kw})


def _blocks(res: dict) -> dict:
    return {i["rack"]: [(b["u_position"], b["u_size"]) for b in i["blocks"]] for i in res["items"]}


def test_free_blocks() -> None:
    assert free_blocks(5, set(), ("front",)) == [(1, 5)]
    assert free_blocks(5, {("front", 1), ("front", 3), ("rear", 5)}, ("front",)) == [(2, 1), (4, 2)]
    assert free_blocks(5, {("front", 3), ("rear", 5)}, ("front", "rear")) == [(1, 2), (4, 1)]
    assert free_blocks(2, {("front", 1), ("front", 2)}, ("front",)) == []


async def test_finds_the_tightest_fit_first_and_respects_depth(client, auth_headers, racks) -> None:
    r = await _find(client, auth_headers, u_size=2)
    assert _blocks(r) == {"a": [(4, 6)], "b": [(1, 10)]} and [i["rack"] for i in r["items"]] == ["a", "b"]
    assert r["shelves_skipped"] == 1 and r["racks_checked"] == 2
    assert _blocks(await _find(client, auth_headers, u_size=7, rack_face="front")) == {"a": [(4, 7)], "b": [(1, 10)]}
    assert _blocks(await _find(client, auth_headers, u_size=7)) == {"b": [(1, 10)]}
    assert _blocks(await _find(client, auth_headers, u_size=2, location_id=str(racks["loc"].id))) == {"a": [(4, 6)]}


async def test_rack_with_unplaced_devices_says_so_and_goes_last(client, auth_headers, racks, db_session) -> None:
    db_session.add(Device(name="somewhere", type="server", rack_id=racks["a"].id))
    await db_session.commit()
    r = await _find(client, auth_headers, u_size=2)
    assert [(i["rack"], i["unplaced_devices"]) for i in r["items"]] == [("b", 0), ("a", 1)]


async def test_reserved_space_is_taken_until_it_expires(client, auth_headers, racks, db_session) -> None:
    r = await _reserve(client, auth_headers, racks["b"], 1, 9)
    assert r.status_code == 201, r.text
    assert _blocks(await _find(client, auth_headers, u_size=2)) == {"a": [(4, 6)]}
    dev = {"name": "new", "type": "server", "rack_id": str(racks["b"].id), "u_position": 9, "u_size": 2}
    p = await client.post(f"{API}/devices", headers=auth_headers, json=dev)
    assert p.status_code == 409 and p.json()["detail"]["code"] == "rack_reserved" and p.json()["detail"]["params"]["positions"] == "U9"
    row = await db_session.get(RackReservation, uuid.UUID(r.json()["id"]))
    row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    await db_session.commit()
    assert (await client.post(f"{API}/devices", headers=auth_headers, json=dev)).status_code == 201
    assert (await client.get(f"{API}/rack-reservations", headers=auth_headers)).json() == []
    old = (await client.get(f"{API}/rack-reservations", headers=auth_headers, params={"include_expired": True})).json()
    assert old[0]["expired"]
    # 過期後那段已經放了別的東西：不能直接延長回來
    e = await client.patch(f"{API}/rack-reservations/{old[0]['id']}", headers=auth_headers,
                           json={"expires_at": (datetime.now(UTC) + timedelta(days=9)).isoformat()})
    assert e.status_code == 409 and e.json()["detail"]["code"] == "rack_overlap"


@pytest.mark.parametrize(("pos", "size", "face", "code"), [
    (3, 1, None, "rack_overlap"), (10, 1, None, "rack_overlap"), (10, 1, "front", None), (10, 2, "front", "rack_out_of_range")])
async def test_only_empty_space_can_be_reserved(client, auth_headers, racks, pos, size, face, code) -> None:
    r = await _reserve(client, auth_headers, racks["a"], pos, size, rack_face=face)
    assert (r.status_code == 201) if code is None else (r.json()["detail"]["code"] == code)


async def test_two_reservations_cannot_overlap_and_shelves_have_none(client, auth_headers, racks) -> None:
    assert (await _reserve(client, auth_headers, racks["b"], 1, 3, rack_face="front")).status_code == 201
    assert (await _reserve(client, auth_headers, racks["b"], 3, 1)).json()["detail"]["code"] == "rack_reserved"
    assert (await _reserve(client, auth_headers, racks["b"], 3, 1, rack_face="rear")).status_code == 201
    assert (await _reserve(client, auth_headers, racks["c"], 1, 1)).json()["detail"]["code"] == "rack_reserve_needs_units"


async def test_placing_a_device_uses_up_the_reservation(client, auth_headers, racks, db_session) -> None:
    rid = (await _reserve(client, auth_headers, racks["b"], 4, 2)).json()["id"]
    big, dev = Device(name="big", type="server", u_size=3), Device(name="fits", type="server")
    db_session.add_all([big, dev])
    await db_session.commit()
    r = await client.post(f"{API}/rack-reservations/{rid}/place", headers=auth_headers, json={"device_id": str(big.id)})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "rack_reservation_too_small"
    r = await client.post(f"{API}/rack-reservations/{rid}/place", headers=auth_headers, json={"device_id": str(dev.id)})
    assert r.json() == {"device_id": str(dev.id), "rack_id": str(racks["b"].id), "u_position": 4, "u_size": 2}
    assert (await client.get(f"{API}/rack-reservations", headers=auth_headers)).json() == []


async def test_diagram_and_height_and_level_changes_know_about_reservations(client, auth_headers, racks, db_session) -> None:
    rid = (await _reserve(client, auth_headers, racks["b"], 8, 2)).json()["id"]
    d = (await client.get(f"{API}/racks/{racks['b'].id}/diagram", headers=auth_headers)).json()
    assert [(x["name"], x["u_position"], x["u_size"]) for x in d["reservations"]] == [("專案 A", 8, 2)]
    r = await client.patch(f"{API}/racks/{racks['b'].id}", headers=auth_headers, json={"u_height": 8})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "rack_shrink_blocked"
    lv = f"{API}/racks/{racks['b'].id}/levels"
    assert (await client.post(lv, headers=auth_headers, json={"op": "remove", "at": 9})).status_code == 409
    assert (await client.post(lv, headers=auth_headers, json={"op": "remove", "at": 1})).status_code == 200
    row = await db_session.get(RackReservation, uuid.UUID(rid), populate_existing=True)
    assert row.u_position == 7


async def _feed(s, rack, cap: int | None, load: int | None) -> None:
    panel = PowerPanel(name="p")
    s.add(panel)
    await s.flush()
    feed = PowerFeed(panel_id=panel.id, name=f"f-{rack.name}", rack_id=rack.id, planning_capacity_w=cap, warning_pct=80)
    dev = Device(name=f"load-{rack.name}", type="server", rack_id=rack.id, u_position=5 if rack.name == "b" else 4, u_size=1)
    s.add_all([feed, dev])
    await s.flush()
    out = PowerOutlet(feed_id=feed.id, label="1", rack_id=rack.id)
    s.add(out)
    await s.flush()
    s.add_all([DevicePowerPort(device_id=dev.id, name="1", outlet_id=out.id),
               DevicePowerProfile(device_id=dev.id, planning_input_w=load)])
    await s.commit()


async def test_power_decides_the_order_and_unknown_is_not_called_enough(client, auth_headers, racks, db_session) -> None:
    await _feed(db_session, racks["a"], 1000, 500)          # 1000 × 80% − 500 ＝ 剩 300
    await _feed(db_session, racks["b"], 5000, None)         # 有裝置沒填用電：不能說夠
    r = await _find(client, auth_headers, u_size=1, rack_face="front", power_w=200)
    assert [(i["rack"], i["power"]["status"], i["power"]["remaining_w"]) for i in r["items"]] == [("a", "ok", 300), ("b", "unknown", 4000)]
    # 別人預留的用電也要扣
    assert (await _reserve(client, auth_headers, racks["a"], 7, 1, planning_w=200)).status_code == 201
    r = await _find(client, auth_headers, u_size=1, rack_face="front", power_w=200)
    assert [(i["rack"], i["power"]["status"]) for i in r["items"]] == [("b", "unknown"), ("a", "short")]


async def test_permissions(client, racks, db_session) -> None:
    u = await _user(db_session)
    h = auth(u)
    assert (await _find(client, h, u_size=1))["items"] == []
    assert (await _reserve(client, h, racks["b"], 1, 1)).status_code == 404

    async def grant(level: str) -> None:
        for p in (await db_session.execute(select(Permission).where(Permission.principal_id == u.id))).scalars():
            await db_session.delete(p)
        await db_session.flush()
        db_session.add(Permission(object_type="rack", object_id=racks["b"].id, principal_type="user", principal_id=u.id, level=level))
        await db_session.commit()

    await grant("read")
    r = await _find(client, h, u_size=1)
    assert [i["rack"] for i in r["items"]] == ["b"] and r["items"][0]["power"] is None and not r["power_visible"]
    assert (await _reserve(client, h, racks["b"], 1, 1)).status_code == 403
    await grant("write")
    rid = (await _reserve(client, h, racks["b"], 1, 1)).json()["id"]
    hidden = Device(name="hidden", type="server")
    db_session.add(hidden)
    await db_session.commit()
    assert (await client.post(f"{API}/rack-reservations/{rid}/place", headers=h, json={"device_id": str(hidden.id)})).status_code == 404
    stranger = auth(await _user(db_session))
    assert (await client.delete(f"{API}/rack-reservations/{rid}", headers=stranger)).status_code == 404
    assert (await client.delete(f"{API}/rack-reservations/{rid}", headers=h)).status_code == 204
