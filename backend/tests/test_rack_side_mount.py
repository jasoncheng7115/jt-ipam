"""直立安裝（0282）：長條 PDU 裝在機櫃側邊的走線空間，不佔 U 位；同一側可以並排好幾支。"""
import uuid

import pytest
from app.api.v1.endpoints.rack_diagram import rack_diagram
from app.models.device import Device
from app.models.location import Location, Rack
from app.models.user import User
from app.services.rack_space import find_space
from app.services.rack_svg import build_rack_svg

pytestmark = pytest.mark.anyio
ADMIN = User(username="rack-admin", is_admin=True)
API = "/api/v1/devices"


async def _rack(s, kind="rack", u=42, width=800) -> Rack:
    loc = Location(name=f"room-{uuid.uuid4().hex[:6]}")
    s.add(loc)
    await s.flush()
    r = Rack(name=f"R-{uuid.uuid4().hex[:6]}", location_id=loc.id, u_height=u, kind=kind, width_mm=width)
    s.add(r)
    await s.commit()
    return r


async def _add(client, h, rack, status=201, **kw):
    r = await client.post(API, headers=h, json={"name": f"pdu-{uuid.uuid4().hex[:6]}", "type": "pdu", "rack_id": str(rack.id), **kw})
    assert r.status_code == status, r.text
    return r.json()


async def test_upright_pdus_take_no_units_and_share_a_side(client, auth_headers, db_session):
    rack = await _rack(db_session)
    a = await _add(client, auth_headers, rack, side_mount="left", side_len=41)
    # 沒說裝在哪一面就是背面；下緣預設從 U1 起
    assert (a["rack_face"], a["side_u"], a["side_col"], a["side_flip"], a["u_position"]) == ("rear", 1, 0, False, None)
    b = await _add(client, auth_headers, rack, side_mount="left", side_col=1, side_len=41, side_flip=True)
    d = await rack_diagram(rack.id, ADMIN, db_session)
    assert d.devices == []
    assert d.conflicts == []
    assert [(str(x.device_id), x.side_mount, x.side_col, x.side_u, x.side_len, x.side_flip, x.rack_face) for x in d.side_devices] == [
        (a["id"], "left", 0, 1, 41, False, "rear"), (b["id"], "left", 1, 1, 41, True, "rear")]
    # 整櫃的 U 位都還空著，也不算「沒填位置」
    got = await find_space(db_session, u_size=42, rack_face="rear", power_w=None, location_id=None, visible_racks=None, with_power=False)
    mine = next(x for x in got["items"] if x["rack_id"] == str(rack.id))
    assert mine["blocks"][0]["u_size"] == 42
    assert mine["unplaced_devices"] == 0


async def test_two_cannot_be_in_the_same_place(client, auth_headers, db_session):
    rack = await _rack(db_session)
    await _add(client, auth_headers, rack, side_mount="right", side_len=20)
    r = await _add(client, auth_headers, rack, 409, side_mount="right", side_u=20, side_len=10)
    assert r["detail"]["code"] == "rack_side_overlap"
    await _add(client, auth_headers, rack, side_mount="right", side_u=21, side_len=10)               # 上下接著裝
    await _add(client, auth_headers, rack, side_mount="right", side_len=20, rack_face="front")       # 另一面
    await _add(client, auth_headers, rack, side_mount="left", side_len=20)                          # 另一側


async def test_units_and_side_are_one_or_the_other(client, auth_headers, db_session):
    rack = await _rack(db_session)
    r = await _add(client, auth_headers, rack, 409, side_mount="left", u_position=3, u_size=1)
    assert r["detail"]["code"] == "rack_side_and_u"
    dev = await _add(client, auth_headers, rack, u_position=3, u_size=1, rack_face="front")
    p = await client.patch(f"{API}/{dev['id']}", headers=auth_headers, json={"side_mount": "left", "side_len": 30})
    assert p.status_code == 200, p.text
    assert (p.json()["side_mount"], p.json()["u_position"]) == ("left", None)
    # 改回佔 U 位：側邊的位置跟著清掉
    p = await client.patch(f"{API}/{dev['id']}", headers=auth_headers, json={"u_position": 5, "u_size": 1})
    assert (p.json()["side_mount"], p.json()["side_len"], p.json()["u_position"]) == (None, None, 5)
    # 改別的欄位不動位置
    await client.patch(f"{API}/{dev['id']}", headers=auth_headers, json={"side_mount": "right"})
    p = await client.patch(f"{API}/{dev['id']}", headers=auth_headers, json={"description": "x"})
    assert (p.json()["side_mount"], p.json()["side_len"]) == ("right", 42)                           # 沒給長度就是整櫃高


async def test_only_cabinets_have_side_channels(client, auth_headers, db_session):
    shelf = await _rack(db_session, kind="shelf", u=4)
    r = await _add(client, auth_headers, shelf, 409, side_mount="left", side_len=2)
    assert r["detail"]["code"] == "rack_side_unsupported"


async def test_longer_than_the_rack_is_kept_and_reported(client, auth_headers, db_session):
    """實物就是比較長：照實記錄，圖上提醒，不是默默縮短。"""
    rack = await _rack(db_session, u=36)
    dev = await _add(client, auth_headers, rack, side_mount="left", side_len=41)
    r = await _add(client, auth_headers, rack, 409, side_mount="right", side_u=40, side_len=1)
    assert r["detail"]["code"] == "rack_out_of_range"
    d = await rack_diagram(rack.id, ADMIN, db_session)
    assert [(c["type"], c["device_id"], c["over"]) for c in d.conflicts] == [("side_too_long", dev["id"], 5)]


async def test_embedded_picture_draws_them_in_the_side_channel(db_session):
    base = {"name": "p<1>", "type": "pdu", "u_position": None, "u_size": None, "rack_face": "rear",
            "side_col": 0, "side_u": 1, "side_len": 20, "side_flip": False}
    svg = build_rack_svg("R1", 42, [{**base, "side_mount": "left"}, {**base, "side_mount": "right", "side_col": 1}], width_mm=800)
    assert svg.count('class="rack-side-device"') == 2
    assert "p&lt;1&gt;" in svg
    plain = build_rack_svg("R1", 42, [], width_mm=800)
    assert "rack-side-device" not in plain
    # 沒有側邊裝置的圖一個字都不變
    assert build_rack_svg("R1", 42, [{**base, "side_mount": None}], width_mm=800) == plain


async def test_moving_into_a_reservation_leaves_the_side(db_session):
    from app.services.device_write import settle_mount
    d = Device(name="x", type="pdu", side_mount="left", side_col=1, side_u=1, side_len=40, u_position=4)
    settle_mount(d, {"u_position": 4})
    assert (d.side_mount, d.side_u, d.side_len, d.side_col, d.u_position) == (None, None, None, 0, 4)
