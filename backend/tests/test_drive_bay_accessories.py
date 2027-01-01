"""5.25 吋與 3.5 吋外接槽的配件：清單、占好幾槽的抽取架、自訂，與滑過時的統計。"""
from __future__ import annotations

from typing import Any

import pytest
from app.models.device_model import CardModel
from app.services import device_cards as svc
from app.services.device_bays import parse
from sqlalchemy import select

from tests.test_device_cards import API, _dev, _install

pytestmark = pytest.mark.anyio
TOWER = ['5.25" Bay 1', '5.25" Bay 2', '5.25" Bay 3', 'External 3.5" Bay 1', "PCIe Slot 1"]
SIX = {"builtin": "gs-rw625-12g"}
THREE = {"builtin": "gs-rw335-12g"}                 # 3 顆 3.5 吋，占兩個 5.25 吋槽


async def _bays(client, h, d) -> dict[str, dict[str, Any]]:
    return {b["key"]: b for b in (await client.get(f"{API}/{d.id}/cards", headers=h)).json()["bays"]}


def test_external_bays_have_their_own_kind_and_key() -> None:
    assert [(b["key"], b["kind"]) for b in parse([*TOWER, 'Drive Bay 1', '2.5" Drive Bay 1'])] == [
        ("od1", "od"), ("od2", "od"), ("od3", "od"), ("fd1", "fd"), ("pcie1", "pcie"), ("drivebay1", "other"), ("25drivebay1", "other")]


def test_bays_stored_before_the_kind_existed_are_upgraded_when_read() -> None:
    old = [{"key": "525bay1", "name": '5.25" Bay 1', "kind": "other"}, {"key": "external35bay1", "name": 'External 3.5" Bay 1', "kind": "other"},
           {"key": "fan1", "name": "Fan 1", "kind": "other"}]
    assert [(b["key"], b["kind"]) for b in parse(old)] == [("od1", "od"), ("fd1", "fd"), ("fan1", "other")]


def test_the_accessory_list_is_complete_and_consistent() -> None:
    items = {k: b for k, b in svc.BUILTIN.items() if b["kind"] in ("od", "fd") or b.get("manufacturer") == "GeneSys"}
    assert len(items) >= 50
    for k, b in items.items():
        assert len(f"builtin:{k}") <= 40, k
        assert 1 <= b["span"] <= 3, k
        assert b["drives"] is None or svc.DRIVES.fullmatch(b["drives"]), k
        assert b["ports"] == [], k
    assert (svc.BUILTIN["gs-rw625-12g"]["drives"], svc.BUILTIN["gs-rw625-12g"]["span"]) == ("6x2.5", 1)
    assert (svc.BUILTIN["gs-rw335-12g"]["drives"], svc.BUILTIN["gs-rw335-12g"]["span"]) == ("3x3.5", 2)
    assert svc.BUILTIN["gs-25-35-bk"]["drives"] is None


async def test_a_cage_goes_into_one_bay_and_creates_no_ports(client, auth_headers, db_session) -> None:
    d = await _dev(db_session, *TOWER, type="server")
    plan = await _install(client, auth_headers, d, "od1", SIX)
    assert plan["ports"] == []
    assert (plan["card"]["drives"], plan["card"]["span"], plan["card"]["manufacturer"]) == ("6x2.5", 1, "GeneSys")
    bays = await _bays(client, auth_headers, d)
    assert (bays["od1"]["label"], bays["od1"]["kind"], bays["od1"]["card"]["card"]["model"]) == ('5.25" Bay 1', "od", "RW625-12G")
    assert [bays[k]["covered_by"] for k in ("od1", "od2", "od3")] == [None, None, None]
    assert [bays[k]["room"] for k in ("od1", "od2", "od3", "fd1", "pcie1")] == [3, 2, 1, 1, 1]
    row = (await db_session.execute(select(CardModel))).scalars().one()
    assert (row.drives, row.span) == ("6x2.5", 1)


async def test_a_cage_over_two_bays_blocks_the_second_one(client, auth_headers, db_session) -> None:
    d = await _dev(db_session, *TOWER)
    cid = (await _install(client, auth_headers, d, "od1", THREE))["card_id"]
    bays = await _bays(client, auth_headers, d)
    assert bays["od2"]["covered_by"] == "GeneSys RW335-12G"
    assert bays["od2"]["card"] is None
    assert [bays[k]["room"] for k in ("od1", "od2", "od3")] == [3, 0, 1]
    r = await _install(client, auth_headers, d, "od2", SIX, 409)
    assert r["detail"]["code"] == "card_slot_covered"
    assert (r["detail"]["params"]["slot"], r["detail"]["params"]["card"]) == ('5.25" Bay 2', "GeneSys RW335-12G")
    # 要兩槽，後面只剩一槽
    assert (await _install(client, auth_headers, d, "od3", THREE, 409))["detail"]["code"] == "card_no_room"
    # 拆掉之後兩槽都空出來
    assert (await client.post(f"{API}/{d.id}/cards/{cid}/remove", headers=auth_headers, json={})).status_code == 200
    await _install(client, auth_headers, d, "od2", SIX)
    r = await _install(client, auth_headers, d, "od1", THREE, 409)
    assert (r["detail"]["code"], r["detail"]["params"]["slot"]) == ("card_slot_covered", '5.25" Bay 2')


async def test_moving_and_replacing_follow_the_same_rule(client, auth_headers, db_session) -> None:
    d = await _dev(db_session, *TOWER)
    cid = (await _install(client, auth_headers, d, "od1", THREE))["card_id"]
    url = f"{API}/{d.id}/cards/{cid}"
    # 往下移一槽：跟自己原本占的那一槽重疊沒關係
    r = await client.post(f"{url}/move", headers=auth_headers, json={"bay_key": "od2"})
    assert r.status_code == 200, r.text
    bays = await _bays(client, auth_headers, d)
    assert [bays[k]["covered_by"] for k in ("od1", "od2", "od3")] == [None, None, "GeneSys RW335-12G"]
    assert (await client.post(f"{url}/move", headers=auth_headers, json={"bay_key": "od3"})).json()["detail"]["code"] == "card_no_room"
    # 換成一槽的，再換回兩槽的
    assert (await client.post(f"{url}/replace", headers=auth_headers, json={"card": SIX})).status_code == 200
    await _install(client, auth_headers, d, "od3", {"builtin": "od-odd"})
    r = await client.post(f"{url}/replace", headers=auth_headers, json={"card": THREE})
    assert (r.status_code, r.json()["detail"]["code"]) == (409, "card_slot_covered")


async def test_the_kind_of_the_bay_must_match(client, auth_headers, db_session) -> None:
    d = await _dev(db_session, *TOWER)
    for bay, card in (("fd1", SIX), ("od1", {"builtin": "fd-2x2.5"}), ("pcie1", SIX), ("od1", {"builtin": "rj1g-2"})):
        assert (await _install(client, auth_headers, d, bay, card, 409))["detail"]["code"] == "card_wrong_slot"
    await _install(client, auth_headers, d, "fd1", {"builtin": "gs-rw225-sas"})


async def test_a_custom_cage_is_a_count_and_a_size(client, auth_headers, db_session) -> None:
    d = await _dev(db_session, *TOWER)
    plan = await _install(client, auth_headers, d, "od1", {"custom": {"drives": 5, "size": "2.5"}})
    assert (plan["card"]["model"], plan["card"]["drives"], plan["card"]["customized"]) == ('5 x 2.5"', "5x2.5", True)
    await _install(client, auth_headers, d, "od2", {"custom": {"drives": 3, "size": "3.5", "span": 2}})
    assert (await _bays(client, auth_headers, d))["od3"]["covered_by"] == '3 x 3.5"'
    # 磁碟的寫法不能裝在 PCIe 槽，網路孔的寫法不能裝在磁碟槽
    assert (await _install(client, auth_headers, d, "pcie1", {"custom": {"drives": 2, "size": "2.5"}}, 409))["detail"]["code"] == "card_wrong_slot"
    assert (await _install(client, auth_headers, d, "fd1", {"custom": {"ports": 2, "media": "1000base-t"}}, 409))["detail"]["code"] == "card_wrong_slot"
    for bad in ({"drives": 2}, {"size": "2.5"}, {}, {"drives": 2, "size": "2.5", "ports": 1, "media": "1000base-t"}, {"drives": 0, "size": "2.5"}, {"drives": 2, "size": "9"}):
        assert (await client.post(f"{API}/{d.id}/cards", headers=auth_headers, json={"bay_key": "fd1", "card": {"custom": bad}})).status_code == 422, bad


async def test_the_picker_and_the_summary_know_the_accessories(client, auth_headers, db_session) -> None:
    r = (await client.get("/api/v1/card-models?kind=od", headers=auth_headers)).json()
    models = {c["model"]: c for c in r["builtin"]}
    assert {"RW625-12G", "RW335-12G", "25-35-BK", "Optical drive"} <= set(models)
    assert models["RW625-12G"]["description"] == '6 x 2.5" SATA/SAS 12G'
    assert r["library"]["total"] == 0

    async def get(q: str) -> dict:
        r = (await client.get(f"/api/v1/card-models/summary?{q}", headers=auth_headers)).json()
        assert r["total"] == sum(t["n"] for t in r["types"])
        return {t["type"]: (t["n"], t["speeds"]) for t in r["types"]} | {"total": r["total"]}
    od = await get("kind=od")
    assert od["d25"][1] == ["2 x", "4 x", "6 x", "8 x", "12 x", "16 x"]
    assert od["d35"][1] == ["1 x", "2 x", "3 x", "4 x", "5 x"]
    assert {"dm2", "odd", "panel", "bracket"} <= set(od)
    assert od["panel"][1] == []
    # 只剩一槽：占兩槽、三槽的不算
    one = await get("kind=od&room=1")
    assert one["d35"][1] == ["1 x"]
    assert one["total"] < (await get("kind=od&room=2"))["total"] < od["total"]
    assert set(await get("kind=fd")) == {"d25", "dm2", "de3", "panel", "total"}


async def test_the_rack_diagram_gets_what_it_needs_to_draw_the_cage(client, auth_headers, db_session) -> None:
    d = await _dev(db_session, *TOWER)
    await _install(client, auth_headers, d, "od1", THREE)
    got = (await svc.cards_of_many(db_session, {d.id}))[d.id]
    assert [(c["bay_key"], c["drives"], c["span"]) for c in got] == [("od1", "3x3.5", 2)]
