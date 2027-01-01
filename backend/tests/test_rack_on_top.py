"""放在機櫃頂端（0283）：零食包、小主機直接擺在櫃頂，不佔 U 位；左右位置沿用橫向格位。"""
import re

import pytest
from app.api.v1.endpoints.rack_diagram import rack_diagram
from app.services import device_library as lib
from app.services.device_models import search_library
from app.services.rack_space import find_space
from app.services.rack_svg import build_rack_svg

from tests.test_rack_side_mount import ADMIN, API, _add, _rack

pytestmark = pytest.mark.anyio


async def test_on_top_takes_no_units(client, auth_headers, db_session):
    rack = await _rack(db_session, u=20)
    a = await _add(client, auth_headers, rack, side_mount="top", rack_slot=0, rack_slot_span=15)
    # 沒說朝哪一面就是正面；沒有第幾 U、長度
    assert (a["side_mount"], a["rack_face"], a["side_u"], a["side_len"], a["u_position"]) == ("top", "front", None, None, None)
    d = await rack_diagram(rack.id, ADMIN, db_session)
    assert (d.devices, d.side_devices, d.conflicts) == ([], [], [])
    assert [(str(x.device_id), x.rack_slot, x.rack_slot_span, x.rack_face, x.u_size) for x in d.top_devices] == [(a["id"], 0, 15, "front", 1)]
    got = await find_space(db_session, u_size=20, rack_face="front", power_w=None, location_id=None, visible_racks=None, with_power=False)
    mine = next(x for x in got["items"] if x["rack_id"] == str(rack.id))
    assert mine["blocks"][0]["u_size"] == 20
    assert mine["unplaced_devices"] == 0


async def test_on_top_side_by_side_but_not_over_each_other(client, auth_headers, db_session):
    rack = await _rack(db_session)
    a = await _add(client, auth_headers, rack, side_mount="top", rack_slot=0, rack_slot_span=15)
    await _add(client, auth_headers, rack, side_mount="top", rack_slot=15, rack_slot_span=15)
    r = await _add(client, auth_headers, rack, 409, side_mount="top", rack_slot=10, rack_slot_span=20)
    assert (r["detail"]["code"], r["detail"]["params"]["name"]) == ("rack_top_overlap", a["name"])
    # 朝後面擺的，左右從後面看：最左一格其實是正面的最右一格
    await _add(client, auth_headers, rack, side_mount="top", rack_face="rear", rack_slot=0, rack_slot_span=15)
    await _add(client, auth_headers, rack, 409, side_mount="top", rack_slot=45, rack_slot_span=15)
    # 超出一列的寬度
    r = await _add(client, auth_headers, rack, 409, side_mount="top", rack_slot=50, rack_slot_span=20)
    assert r["detail"]["code"] == "rack_slot_out_of_range"
    # 側邊的 PDU 跟櫃頂的互不影響
    await _add(client, auth_headers, rack, side_mount="left", side_len=20)


async def test_moving_between_units_and_top(client, auth_headers, db_session):
    rack = await _rack(db_session)
    dev = await _add(client, auth_headers, rack, u_position=3, u_size=1, rack_face="front")
    p = (await client.patch(f"{API}/{dev['id']}", headers=auth_headers, json={"side_mount": "top"})).json()
    assert (p["side_mount"], p["u_position"]) == ("top", None)
    p = (await client.patch(f"{API}/{dev['id']}", headers=auth_headers, json={"u_position": 5})).json()
    assert (p["side_mount"], p["u_position"]) == (None, 5)
    # 從側邊搬到櫃頂：第幾 U、長度、線的方向都清掉
    pdu = await _add(client, auth_headers, rack, side_mount="right", side_len=10, side_col=1, side_flip=True)
    p = (await client.patch(f"{API}/{pdu['id']}", headers=auth_headers, json={"side_mount": "top"})).json()
    assert (p["side_mount"], p["side_u"], p["side_len"], p["side_col"], p["side_flip"]) == ("top", None, None, 0, False)


async def test_shelves_use_their_own_top_level(client, auth_headers, db_session):
    shelf = await _rack(db_session, kind="shelf", u=4)
    r = await _add(client, auth_headers, shelf, 409, side_mount="top")
    assert r["detail"]["code"] == "rack_top_unsupported"


def test_embedded_picture_draws_it_above_the_roof():
    base = build_rack_svg("R", 10, [], kind="rack")
    dev = {"name": "bag", "type": "other", "side_mount": "top", "rack_slot": 0, "rack_slot_span": 30, "rack_face": "front", "u_size": 2}
    svg = build_rack_svg("R", 10, [dev], kind="rack")
    def size(s):
        return float(re.search(r'<svg[^>]* height="([\d.]+)"', s).group(1))
    assert size(svg) == size(base) + 56                     # 上面多出兩 U 高的位置
    box = re.search(r'class="rack-top-device" x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', svg)
    roof = re.search(r'class="rack-roof" x="[\d.]+" y="([\d.]+)"', svg)
    assert float(box[2]) + float(box[4]) == pytest.approx(float(roof[1]))
    assert "bag" in svg


@pytest.mark.parametrize("q", ["乖", "乖乖", "綠色乖乖", "零食", "スナック", "お菓子", "snack"])
async def test_the_snack_bag_is_found_by_what_people_call_it(db_session, q):
    await lib.ensure_bundled(db_session)
    rows, total = await search_library(db_session, q)
    assert total == 6
    assert {(r.manufacturer, r.model, float(r.u_height)) for r in rows} == {
        ("Generic", f"Green Snack Bag {g}{flat}", 0.0) for g in ("40g", "52g", "80g") for flat in ("", " (Lying Flat)")}
    # 名稱不寫品牌：圖是我們自己設計的零食包
    assert all("kuai" not in r.search for r in rows)


async def test_other_chinese_words_still_find_nothing(db_session):
    assert await search_library(db_session, "沒有這種東西") == ([], 0)
