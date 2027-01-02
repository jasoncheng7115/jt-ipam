"""主機板的背板：範本檔、裝在機殼的開口、改排列與名稱時埠與線跟著走。"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from app.models.device_model import CardModel, DeviceLibraryEntry, DeviceModel
from app.models.physical import Cable, DevicePort
from app.services import board_panels as boards
from app.services import device_library as lib
from app.services.device_bays import parse as parse_bays
from app.services.device_library_extra import parse_line
from sqlalchemy import func, select

from tests.test_device_cards import API, _cable, _dev, _install, _port
from tests.test_rbac_dns_objects import _user, auth

ROOT = Path(__file__).resolve().parents[2]
PANELS = boards.parse(boards.FILE.read_text("utf-8"))
CHASSIS = [{"name": "PCIe Slot 1"}, {"name": "PSU 1"}, {"name": "Motherboard 1"}]


def _rj(name: str, x: float, media: str = "1000base-t") -> dict:
    return {"k": "rj", "x": x, "y": 28, "n": name, "m": media}


def test_every_template_is_valid_and_names_its_ports() -> None:
    assert len(PANELS) >= 30
    assert all(len(f"mb-{k}") <= 64 for k in PANELS)               # 安裝時收得下的長度
    assert {b["group"] for b in PANELS.values()} == set(boards.GROUPS)
    real = [b for b in PANELS.values() if "RJ45" not in b["name"]]
    assert all(sum(b["group"] == g for b in real) >= 50 for g in boards.GROUPS)
    assert len({b["name"].lower() for b in real}) == len(real)
    assert {"Supermicro X11SDV-8C+-TLN2F", "ASRock Rack X570D4I-2T", "Supermicro X13SAZ-F"} <= {b["name"] for b in real}
    for key, b in PANELS.items():
        assert boards.problem(b["panel"]) is None, key
        ports = boards.ports_of(b["panel"])
        assert ports, key
        # 通用範本：名稱寫的 RJ45 數量跟畫的一樣（IPMI 另外寫）；型號的名稱就是型號
        if "RJ45" in b["name"]:
            said = sum(int(n) for n in re.findall(r"(\d+) x RJ45", b["name"])) + ("IPMI" in b["name"])
            assert said == sum(p["k"] == "rj" for p in b["panel"]), key
        assert boards.clean(b["panel"]) == b["panel"], key


def test_the_quick_index_has_every_board() -> None:
    assert {k: (b["group"], b["name"]) for k, b in PANELS.items()} == {k: v[:2] for k, v in boards.BOARDS.items()}
    assert all(boards.panel_of(k) == PANELS[k]["panel"] for k in list(PANELS)[::97])


def test_parts_can_stand_side_by_side_in_a_column() -> None:
    p = boards.parse("a ; desktop ; A ; vga hdmi&dp/usb2 rj1:LAN_1")["a"]["panel"]
    vga, hdmi, dp, usb, lan = p
    assert hdmi["y"] == dp["y"] < usb["y"] and hdmi["x"] + boards.SIZE["hdmi"][0] < dp["x"]
    assert abs((hdmi["x"] + dp["x"] + boards.SIZE["dp"][0]) / 2 - (usb["x"] + boards.SIZE["usb2"][0] / 2)) < 0.2
    assert vga["x"] + boards.SIZE["vga"][0] < hdmi["x"] and dp["x"] + boards.SIZE["dp"][0] < lan["x"]


@pytest.mark.parametrize("line", [
    "a ; desktop ; A ; usb&",
    "a ; desktop ; A ; ps3",                                         # 沒有這種零件
    "a ; desktop ; A ; rj3:LAN_1",                                   # 沒有這種速率
    "a ; desktop ; A ; rj1:LAN_1 rj1:lan_1",                         # 名稱重複
    "a ; desktop ; A ; usb2/usb2/usb2/usb2",                         # 疊太高
    "a ; desktop ; A ; vga vga vga vga vga vga vga",                 # 太寬
    "a ; laptop ; A ; usb",
    "a ; desktop ; A ; usb@4 hdmi",                                  # 位置要寫就每一欄都寫
    "a ; desktop ; A ; usb@4 hdmi@8",                                # 疊在一起
    "a ; desktop ; A ; usb@150",                                     # 超出背板
])
def test_a_bad_template_line_is_refused(line: str) -> None:
    with pytest.raises(ValueError):
        boards.parse(line)


def test_a_serial_console_on_an_rj45_socket_is_not_a_network_port() -> None:
    p = boards.parse("a ; server ; A ; rjc:COM_1/usb2 rj1:LAN_1")["a"]["panel"]
    assert [(x["name"], x["type"], x["media"]) for x in boards.ports_of(p)] == [("COM 1", "console", "rj-45"), ("LAN 1", "network", "1000base-t")]
    with pytest.raises(ValueError, match="unknown part"):
        boards.parse("a ; server ; A ; rjc1:COM_1")


@pytest.mark.skipif(not (ROOT / "frontend/src/faceplate/board.ts").is_file(), reason="no frontend source")
def test_the_part_sizes_match_the_ones_the_drawing_uses() -> None:
    src = (ROOT / "frontend/src/faceplate/board.ts").read_text("utf-8")
    block = src.split("BOARD_SIZE: Record<BoardKind, [number, number]> = {")[1].split("};")[0]
    drawn = {k: (float(w), float(h)) for k, w, h in re.findall(r"(\w+): \[([\d.]+), ([\d.]+)\]", block)}
    assert drawn == boards.SIZE
    media = src.split("BOARD_MEDIA")[1].split("};")[0]
    assert set(re.findall(r'\["([^"]+)", "', media)) == {m for of in boards.MEDIA.values() for m in of.values()}


def test_a_bare_chassis_gets_the_opening_and_a_server_with_ports_does_not() -> None:
    text = (ROOT / "backend/app/resources/device_models_extra.txt").read_text("utf-8")
    line = next(x for x in text.splitlines() if "MINI-203B" in x)
    assert any(b["name"] == "Motherboard 1" for d in parse_line(line) for b in d["module-bays"])
    assert parse_bays([{"name": "Motherboard 1"}])[0] == {"key": "mb1", "name": "Motherboard 1", "kind": "mb"}


@pytest.mark.anyio
async def test_a_board_brings_its_named_ports(client, auth_headers, db_session) -> None:
    d = await _dev(db_session, *CHASSIS)
    r = (await client.get("/api/v1/card-models?kind=mb", headers=auth_headers)).json()
    one = next(c for c in r["builtin"] if c["builtin"] == "mb-s-2x1g-com")
    assert one == {"builtin": "mb-s-2x1g-com", "group": "server", "model": PANELS["s-2x1g-com"]["name"]}
    r = await client.get("/api/v1/card-models/boards?key=mb-s-2x1g-com&key=mb-nothing", headers=auth_headers)
    assert list(r.json()["panels"]) == ["mb-s-2x1g-com"]
    panel = r.json()["panels"]["mb-s-2x1g-com"]
    assert [p["n"] for p in panel if "n" in p] == ["COM 1", "IPMI", "LAN 1", "LAN 2"]
    assert (await client.get("/api/v1/card-models/boards", headers=auth_headers)).status_code == 422
    assert (await client.get("/api/v1/card-models/boards?" + "&".join(["key=mb-a"] * 101), headers=auth_headers)).status_code == 422
    assert (await client.get("/api/v1/card-models/boards?key=mb-s-2x1g-com")).status_code == 401
    await _install(client, auth_headers, d, "mb1", {"builtin": "mb-s-2x1g-com"})
    ports = {p.name: p.type for p in (await db_session.execute(select(DevicePort).where(DevicePort.device_id == d.id))).scalars()}
    assert ports == {"COM 1": "console", "IPMI": "network", "LAN 1": "network", "LAN 2": "network"}
    bay = next(b for b in (await client.get(f"{API}/{d.id}/cards", headers=auth_headers)).json()["bays"] if b["key"] == "mb1")
    assert bay["card"]["card"]["panel"] == panel
    # 裝不進別的槽，別的卡也裝不進來
    for key, card in (("pcie1", {"builtin": "mb-s-2x1g"}), ("pcie1", {"custom": {"name": "X", "panel": [_rj("LAN 1", 10)]}}), ("mb1", {"custom": {"ports": 2, "media": "1000base-t"}})):
        x = await client.post(f"{API}/{d.id}/cards", headers=auth_headers, json={"bay_key": key, "card": card, "dry_run": True})
        assert (x.status_code, x.json()["detail"]["code"]) == (409, "card_wrong_slot"), (key, card)


@pytest.mark.anyio
async def test_editing_the_board_keeps_ports_and_cables_by_name(client, auth_headers, db_session) -> None:
    d = await _dev(db_session, *CHASSIS)
    await _install(client, auth_headers, d, "mb1", {"custom": {"name": "Board A", "panel": [_rj("LAN 1", 10), _rj("LAN 2", 40), {"k": "usb2", "x": 70, "y": 20}]}})
    of = {p.name: p for p in (await db_session.execute(select(DevicePort).where(DevicePort.device_id == d.id))).scalars()}
    wire = await _cable(db_session, of["LAN 2"])
    ids, did, wid = {n: p.id for n, p in of.items()}, d.id, wire.id
    cid = next(b for b in (await client.get(f"{API}/{d.id}/cards", headers=auth_headers)).json()["bays"] if b["key"] == "mb1")["card"]["id"]
    # 前面插進一孔 IPMI、把 LAN 1 改名成 MGMT、LAN 2 換到最左邊
    body = {"card": {"custom": {"name": "Board A", "panel": [_rj("LAN 2", 5, "2.5gbase-t"), _rj("IPMI", 25), _rj("MGMT", 45)]}}}
    dry = (await client.post(f"{API}/{d.id}/cards/{cid}/replace", headers=auth_headers, json={**body, "dry_run": True})).json()
    assert [(p["name"], p["action"]) for p in dry["ports"]][0] == ("LAN 2", "keep")
    assert not dry["released"]
    assert not dry["connector_changed"]
    r = await client.post(f"{API}/{d.id}/cards/{cid}/replace", headers=auth_headers, json=body)
    assert r.status_code == 200, r.text
    db_session.expire_all()
    now = {p.name: p for p in (await db_session.execute(select(DevicePort).where(DevicePort.device_id == did))).scalars()}
    assert set(now) == {"LAN 2", "IPMI", "MGMT"}
    assert (now["LAN 2"].id, now["LAN 2"].card_port) == (ids["LAN 2"], 1)
    assert ids["LAN 1"] in {now["IPMI"].id, now["MGMT"].id}                    # 同一種孔，沿用同一個埠
    assert await db_session.get(Cable, wid)


@pytest.mark.anyio
async def test_a_corrected_template_does_not_reuse_the_old_picture(client, auth_headers, db_session) -> None:
    """範本更正過（多了一孔）：已經裝著的維持原樣，新裝的用新的排列，埠與圖上的孔才對得起來。"""
    key = "mb-s-2x1g-com"
    a, b, c = [await _dev(db_session, *CHASSIS, name=n) for n in ("old-a", "old-b", "old-c")]
    ids = [x.id for x in (a, b, c)]
    await _install(client, auth_headers, a, "mb1", {"builtin": key})
    old = (await db_session.execute(select(CardModel).where(CardModel.library_key == f"builtin:{key}"))).scalar_one()
    old.panel, old.ports = old.panel[1:], old.ports[1:]                       # 當時的範本還沒有 COM 1
    await db_session.commit()
    for d in ids[1:]:
        r = await client.post(f"{API}/{d}/cards", headers=auth_headers, json={"bay_key": "mb1", "card": {"builtin": key}})
        assert r.status_code == 201, r.text
    seen = []
    for d in ids:
        card = next(x for x in (await client.get(f"{API}/{d}/cards", headers=auth_headers)).json()["bays"] if x["key"] == "mb1")["card"]
        names = [p["n"] for p in card["card"]["panel"] if "n" in p]
        ports = {p.card_port: p.name for p in (await db_session.execute(select(DevicePort).where(DevicePort.device_id == d))).scalars()}
        seen.append((card["card"]["id"], names))
        if d != ids[0]:
            assert [ports[i] for i in range(1, len(names) + 1)] == names
    assert seen[0][1] == ["IPMI", "LAN 1", "LAN 2"]
    assert seen[1][1] == ["COM 1", "IPMI", "LAN 1", "LAN 2"]
    assert seen[1][0] == seen[2][0] != seen[0][0]                             # 新的那一種也只存一筆


@pytest.mark.anyio
async def test_swapping_the_console_socket_is_told(client, auth_headers, db_session) -> None:
    d = await _dev(db_session, *CHASSIS)
    await _install(client, auth_headers, d, "mb1", {"custom": {"name": "Old", "panel": [{"k": "com", "x": 10, "y": 28, "n": "COM 1", "m": "de-9"}, _rj("LAN 1", 50)]}})
    port = (await db_session.execute(select(DevicePort).where(DevicePort.device_id == d.id, DevicePort.name == "COM 1"))).scalar_one()
    await _cable(db_session, port)
    cid = next(b for b in (await client.get(f"{API}/{d.id}/cards", headers=auth_headers)).json()["bays"] if b["key"] == "mb1")["card"]["id"]
    body = {"card": {"custom": {"name": "New", "panel": [{"k": "rjc", "x": 10, "y": 28, "n": "COM 1", "m": "rj-45"}, _rj("LAN 1", 50)]}}, "dry_run": True}
    assert (await client.post(f"{API}/{d.id}/cards/{cid}/replace", headers=auth_headers, json=body)).json()["connector_changed"] == ["COM 1"]


@pytest.mark.anyio
async def test_a_board_can_use_the_ports_the_system_already_has(client, auth_headers, db_session) -> None:
    d = await _dev(db_session, *CHASSIS)
    eno = await _port(db_session, d, "eno1", source_origin="librenms")
    r = await client.post(f"{API}/{d.id}/cards", headers=auth_headers, json={"bay_key": "mb1", "card": {"builtin": "mb-d-1g-hdmi-dp"}, "ports": [{"no": 1, "port_id": str(eno.id)}]})
    assert r.status_code in (200, 201), r.text
    names = (await db_session.execute(select(DevicePort.name).where(DevicePort.device_id == d.id))).scalars().all()
    assert names == ["eno1"]


@pytest.mark.anyio
@pytest.mark.parametrize(("custom", "code"), [
    ({"name": "B", "panel": [_rj("LAN 1", 5), _rj("lan 1", 40)]}, "board_port_repeated"),
    ({"name": "B", "panel": [_rj("LAN 1", 150)]}, "board_out_of_plate"),
    ({"name": "B", "panel": [_rj("", 5)]}, None),
    ({"name": " ", "panel": [_rj("LAN 1", 5)]}, None),
    ({"name": "B", "panel": []}, None),
    ({"name": "B", "panel": [{"k": "usb", "x": 5, "y": 5, "n": "USB 1"}]}, None),
    ({"name": "B", "panel": [_rj("LAN 1", 5, "100gbase-x-qsfp28")]}, None),
    ({"name": "B", "panel": [_rj("LAN 1", 5)], "ports": 2, "media": "1000base-t"}, None),
])
async def test_a_board_that_cannot_be_saved_is_refused(client, auth_headers, db_session, custom, code) -> None:
    d = await _dev(db_session, *CHASSIS)
    r = await client.post(f"{API}/{d.id}/cards", headers=auth_headers, json={"bay_key": "mb1", "card": {"custom": custom}})
    assert r.status_code == 422, r.text
    if code:
        assert r.json()["detail"]["code"] == code
    assert not await db_session.scalar(select(func.count()).select_from(DevicePort).where(DevicePort.device_id == d.id))


@pytest.mark.anyio
async def test_only_admins_choose_a_board(client, db_session) -> None:
    d = await _dev(db_session, *CHASSIS)
    u = await _user(db_session)
    r = await client.post(f"{API}/{d.id}/cards", headers=auth(u), json={"bay_key": "mb1", "card": {"builtin": "mb-d-1g-basic"}})
    assert r.status_code in (403, 404)


@pytest.mark.anyio
async def test_a_model_changed_by_hand_still_gets_the_opening(db_session) -> None:
    bays = parse_bays(CHASSIS)
    db_session.add(DeviceLibraryEntry(slug="acme-box", path="extra/acme-box", blob_sha="0" * 40, manufacturer="Acme", model="Box", u_height=4, search="acmebox", data={"bays": bays}))
    m = DeviceModel(manufacturer="Acme", model="Box", library_slug="acme-box", customized=True, components={"ports": [{"name": "Mine"}], "bays": bays[:2]})
    db_session.add(m)
    await db_session.flush()
    await lib.sync_site_models(db_session)
    assert [b["key"] for b in m.components["bays"]] == ["pcie1", "psu1", "mb1"]
    assert m.components["ports"] == [{"name": "Mine"}]
    assert await lib.sync_site_models(db_session) == 0
