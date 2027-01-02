"""擴充卡第二階段：在一台裝置上安裝、拆下、更換、換槽與埠對應，以及各整合不清除卡片的埠。"""
from __future__ import annotations

import uuid
from typing import Any

import pytest
from app.models.audit import AuditLog
from app.models.device import Device
from app.models.device_model import CardModel, DeviceCard, DeviceModel, ModuleLibraryEntry
from app.models.permission import Permission
from app.models.physical import Cable, CableTermination, DevicePort
from app.services.device_bays import parse as parse_bays
from app.services.device_cards import BUILTIN
from sqlalchemy import func, select

from tests.test_rbac_dns_objects import _user, auth

pytestmark = pytest.mark.anyio
API = "/api/v1/devices"
SERVER_BAYS = [{"name": "PCIe slot 1 - FH", "position": "PCIe-1"}, {"name": "PCIe slot 3 - FH", "position": "PCIe-3"},
               {"name": "PCIe slot 6 - LP", "position": "PCIe-6"}, {"name": "NDC slot 1", "position": "NDC-1"},
               {"name": "PSU-1", "position": "1"}]


async def _dev(s, *bays: Any, **kw) -> Device:
    m = DeviceModel(manufacturer="Acme", model=f"M-{uuid.uuid4().hex[:8]}", components={
        "ports": [], "power": [], "outlets": [], "bays": parse_bays(list(bays) or SERVER_BAYS)})
    s.add(m)
    await s.flush()
    d = Device(**{"name": f"d-{uuid.uuid4().hex[:8]}", "type": "server", "device_model_id": m.id, **kw})
    s.add(d)
    await s.commit()
    return d


async def _switch(s) -> Device:
    s.add(ModuleLibraryEntry(slug="cisco-c9300-nm-4m", path="module-types/x", blob_sha="0" * 40, manufacturer="Cisco", model="C9300-NM-4M",
                             kind="uplink", search="ciscoc9300nm4m", data={"power": [], "ports": [
                                 {"name": f"TenGigabitEthernet{{vc_position:1}}/{{module}}/{i}", "type": "network", "media": "10gbase-t"} for i in range(1, 5)]}))
    return await _dev(s, {"name": "Network Module", "position": "1"}, {"name": "PS-A", "position": "A"}, type="switch")


async def _port(s, d: Device, name: str, **kw) -> DevicePort:
    p = DevicePort(device_id=d.id, name=name, **{"type": "network", **kw})
    s.add(p)
    await s.commit()
    return p


async def _cable(s, a: DevicePort, *, source: str = "manual") -> Cable:
    """從這個埠接到另一台的一條線。"""
    far = Device(name=f"far-{uuid.uuid4().hex[:6]}", type="switch")
    s.add(far)
    await s.flush()
    b = DevicePort(device_id=far.id, name="Gi1/0/1", type="network")
    c = Cable(label=f"L{uuid.uuid4().hex[:5]}", status="connected", source=source)
    s.add_all([b, c])
    await s.flush()
    s.add_all([CableTermination(cable_id=c.id, side="A", object_type="device_port", object_id=a.id),
               CableTermination(cable_id=c.id, side="B", object_type="device_port", object_id=b.id)])
    await s.commit()
    return c


async def _install(client, h, d: Device, bay: str, card: dict[str, Any], status: int = 201, **kw) -> dict[str, Any]:
    r = await client.post(f"{API}/{d.id}/cards", headers=h, json={"bay_key": bay, "card": card, **kw})
    assert r.status_code == status, r.text
    return r.json()


async def _ports(s, d: Device) -> dict[str, DevicePort]:
    return {p.name: p for p in (await s.execute(select(DevicePort).where(DevicePort.device_id == d.id)
                                               .execution_options(populate_existing=True))).scalars()}


SFP2 = {"custom": {"ports": 2, "media": "10gbase-x-sfpp"}}


async def test_the_slots_of_a_device_come_from_its_model(client, auth_headers, db_session) -> None:
    d = await _dev(db_session)
    r = (await client.get(f"{API}/{d.id}/cards", headers=auth_headers)).json()
    assert [(b["key"], b["label"], b["height"], b["card"]) for b in r["bays"]] == [
        ("pcie1", "PCIe1", "fh", None), ("pcie3", "PCIe3", "fh", None), ("pcie6", "PCIe6", "lp", None), ("ocp1", "NDC1", None, None)]
    bare = Device(name="no-model", type="server")
    db_session.add(bare)
    await db_session.commit()
    assert (await client.get(f"{API}/{bare.id}/cards", headers=auth_headers)).json()["bays"] == []


async def test_installing_a_card_creates_its_ports_and_the_preview_writes_nothing(client, auth_headers, db_session) -> None:
    d = await _dev(db_session)
    plan = await _install(client, auth_headers, d, "pcie3", SFP2, dry_run=True)
    assert [(p["name"], p["action"]) for p in plan["ports"]] == [("PCIe3-1", "create"), ("PCIe3-2", "create")]
    assert await _ports(db_session, d) == {}
    assert not await db_session.scalar(select(func.count()).select_from(DeviceCard))
    assert not await db_session.scalar(select(func.count()).select_from(CardModel))
    await _install(client, auth_headers, d, "pcie3", SFP2, serial="SN1", notes="spare")
    ports = await _ports(db_session, d)
    assert {n: (p.card_port, p.source_origin) for n, p in ports.items()} == {"PCIe3-1": (1, "card"), "PCIe3-2": (2, "card")}
    got = next(b for b in (await client.get(f"{API}/{d.id}/cards", headers=auth_headers)).json()["bays"] if b["key"] == "pcie3")["card"]
    assert got["serial"] == "SN1"
    assert got["card"]["customized"] is True
    assert [p["name"] for p in got["ports"]] == ["PCIe3-1", "PCIe3-2"]
    log = (await db_session.execute(select(AuditLog).where(AuditLog.object_id == str(d.id), AuditLog.action == "update"))).scalars().one()
    assert log.diff["card"]["slot"] == "PCIe slot 3 - FH"
    assert log.diff["card"]["ports_added"] == ["PCIe3-1", "PCIe3-2"]
    r = await client.get(f"/api/v1/device-ports?device_id={d.id}", headers=auth_headers)
    assert {p["name"]: p["card_slot"] for p in r.json()} == {"PCIe3-1": "PCIe3-1", "PCIe3-2": "PCIe3-2"}


async def test_custom_cards_with_the_same_specification_share_one_row(client, auth_headers, db_session) -> None:
    d = await _dev(db_session)
    await _install(client, auth_headers, d, "pcie1", SFP2)
    await _install(client, auth_headers, d, "pcie3", SFP2)
    await _install(client, auth_headers, d, "pcie6", {"custom": {"ports": 2, "media": "10gbase-x-sfpp", "height": "lp"}})
    assert await db_session.scalar(select(func.count()).select_from(CardModel)) == 2


async def test_an_occupied_slot_a_wrong_slot_and_a_card_that_is_too_tall_are_refused(client, auth_headers, db_session) -> None:
    d = await _dev(db_session)
    await _install(client, auth_headers, d, "pcie3", SFP2)
    async def code(bay: str, card: dict[str, Any], status: int) -> str:
        return (await _install(client, auth_headers, d, bay, card, status))["detail"]["code"]
    assert await code("pcie3", SFP2, 409) == "card_slot_taken"
    assert await code("pcie9", SFP2, 404) == "card_slot_unknown"
    assert await code("psu1", SFP2, 409) == "card_slot_unsupported"
    assert await code("pcie6", {"custom": {"ports": 1, "media": "1000base-t", "height": "fh"}}, 409) == "card_too_tall"
    assert await code("ocp1", {"builtin": "boss-s1"}, 409) == "card_wrong_slot"
    assert await code("pcie1", {"builtin": "nothing"}, 404) == "card_model_not_found"
    assert (await client.post(f"{API}/{d.id}/cards", headers=auth_headers, json={"bay_key": "pcie1", "card": {}})).status_code == 422


async def test_cards_without_network_ports(client, auth_headers, db_session) -> None:
    d = await _dev(db_session)
    await _install(client, auth_headers, d, "pcie1", {"builtin": "gpu-fh"})
    await _install(client, auth_headers, d, "pcie3", {"builtin": "sas-2"})
    ports = await _ports(db_session, d)
    assert {n: p.type for n, p in ports.items()} == {"PCIe3-1": "sas", "PCIe3-2": "sas"}


async def test_a_switch_module_uses_the_port_names_of_its_specification(client, auth_headers, db_session) -> None:
    d = await _switch(db_session)
    r = await _install(client, auth_headers, d, "uplink1", {"library": "cisco-c9300-nm-4m"})
    assert [p["name"] for p in r["ports"]] == [f"TenGigabitEthernet1/1/{i}" for i in range(1, 5)]
    assert r["card"]["manufacturer"] == "Cisco"
    assert r["card"]["customized"] is False


async def test_existing_ports_are_offered_by_name_and_only_hinted_by_mac(client, auth_headers, db_session) -> None:
    d = await _switch(db_session)
    te = await _port(db_session, d, "Te1/1/1", source_origin="librenms:x", mac_address="00:00:5e:00:53:01")
    r = await _install(client, auth_headers, d, "uplink1", {"library": "cisco-c9300-nm-4m"}, dry_run=True)
    assert [(p["action"], p["port_id"]) for p in r["ports"]][:2] == [("map", str(te.id)), ("create", None)]
    s = await _dev(db_session)
    for i in range(2):
        await _port(db_session, s, f"enp59s0f{i}np{i}", mac_address=f"00:00:5e:00:53:1{i}")
    await _port(db_session, s, "eno1", mac_address="00:00:5e:00:53:90")
    r = await _install(client, auth_headers, s, "pcie3", SFP2, dry_run=True)
    assert [p["action"] for p in r["ports"]] == ["create", "create"]                    # 連號 MAC 只當建議，不預選
    assert [[p["name"] for p in g] for g in r["mac_hints"]] == [["enp59s0f0np0", "enp59s0f1np1"]]
    assert [p["name"] for p in r["existing"]] == ["eno1", "enp59s0f0np0", "enp59s0f1np1"]


async def test_mapping_keeps_the_system_name_and_removal_never_deletes_what_the_card_did_not_create(client, auth_headers, db_session) -> None:
    d = await _dev(db_session)
    synced = await _port(db_session, d, "enp59s0f0np0", source_origin="librenms:x")
    mine = await _port(db_session, d, "uplink-b")
    r = await _install(client, auth_headers, d, "pcie3", {"custom": {"ports": 3, "media": "25gbase-x-sfp28"}},
                       ports=[{"no": 1, "port_id": str(synced.id)}, {"no": 2, "port_id": str(mine.id)}])
    cid = r["card_id"]
    ports = await _ports(db_session, d)
    assert {n: p.card_port for n, p in ports.items()} == {"enp59s0f0np0": 1, "uplink-b": 2, "PCIe3-3": 3}
    assert ports["enp59s0f0np0"].source_origin == "librenms:x"
    r = await client.post(f"{API}/{d.id}/cards/{cid}/remove", headers=auth_headers, json={"dry_run": True})
    assert {e["name"]: (e["action"], e["reason"]) for e in r.json()["released"]} == {
        "enp59s0f0np0": ("unlink", "integration"), "uplink-b": ("unlink", "existing"), "PCIe3-3": ("delete", None)}
    assert len(await _ports(db_session, d)) == 3
    assert (await client.post(f"{API}/{d.id}/cards/{cid}/remove", headers=auth_headers, json={})).status_code == 200
    ports = await _ports(db_session, d)
    assert set(ports) == {"enp59s0f0np0", "uplink-b"}
    assert all(p.card_id is None and p.card_port is None for p in ports.values())
    assert not await db_session.scalar(select(func.count()).select_from(DeviceCard))


async def test_removing_a_connected_card_keeps_the_port_and_the_cable_unless_asked(client, auth_headers, db_session) -> None:
    d = await _dev(db_session)
    cid = (await _install(client, auth_headers, d, "pcie3", SFP2))["card_id"]
    port = (await _ports(db_session, d))["PCIe3-1"]
    pid, cable = port.id, await _cable(db_session, port)
    label, cable_id = cable.label, cable.id
    plan = (await client.post(f"{API}/{d.id}/cards/{cid}/remove", headers=auth_headers, json={"dry_run": True})).json()
    kept = next(e for e in plan["released"] if e["name"] == "PCIe3-1")
    assert kept["action"] == "unlink"
    assert kept["reason"] == "cable"
    assert kept["cables"][0]["label"] == label
    assert kept["cables"][0]["far"].endswith("Gi1/0/1")
    assert plan["cables_deleted"] == []
    await client.post(f"{API}/{d.id}/cards/{cid}/remove", headers=auth_headers, json={})
    ports = await _ports(db_session, d)
    assert set(ports) == {"PCIe3-1"}
    assert ports["PCIe3-1"].id == pid
    assert ports["PCIe3-1"].source_origin is None
    assert await db_session.scalar(select(func.count()).select_from(CableTermination).where(CableTermination.object_id == pid)) == 1
    # 再裝回去：同名的埠預選，線接回同一孔
    r = await _install(client, auth_headers, d, "pcie3", SFP2)
    assert [p["action"] for p in r["ports"]] == ["map", "create"]
    r = await client.post(f"{API}/{d.id}/cards/{r['card_id']}/remove", headers=auth_headers, json={"delete_cables": True})
    assert r.status_code == 200, r.text
    assert await db_session.scalar(select(func.count()).select_from(Cable).where(Cable.id == cable_id)) == 0
    assert await db_session.scalar(select(func.count()).select_from(CableTermination).where(CableTermination.cable_id == cable_id)) == 0
    log = (await db_session.execute(select(AuditLog).where(AuditLog.object_id == str(d.id)).order_by(AuditLog.id.desc()))).scalars().first()
    assert log.diff["card"]["cables_removed"] == [label]


async def test_moving_keeps_port_ids_and_renames_only_default_names(client, auth_headers, db_session) -> None:
    d = await _dev(db_session)
    cid = (await _install(client, auth_headers, d, "pcie3", SFP2))["card_id"]
    ports = await _ports(db_session, d)
    one, two = ports["PCIe3-1"].id, ports["PCIe3-2"].id
    ports["PCIe3-2"].name = "storage-b"
    await db_session.commit()
    cable = await _cable(db_session, (await _ports(db_session, d))["PCIe3-1"])
    cable_id = cable.id
    url = f"{API}/{d.id}/cards/{cid}/move"
    plan = (await client.post(url, headers=auth_headers, json={"bay_key": "pcie1", "dry_run": True})).json()
    assert plan["renamed"] == [{"port_id": str(one), "from": "PCIe3-1", "to": "PCIe1-1"}]
    assert set(await _ports(db_session, d)) == {"PCIe3-1", "storage-b"}
    assert (await client.post(url, headers=auth_headers, json={"bay_key": "pcie1"})).status_code == 200
    ports = await _ports(db_session, d)
    assert {n: p.id for n, p in ports.items()} == {"PCIe1-1": one, "storage-b": two}
    assert await db_session.scalar(select(CableTermination.object_id).where(CableTermination.cable_id == cable_id, CableTermination.side == "A")) == one
    await _install(client, auth_headers, d, "pcie3", SFP2)
    r = await client.post(url, headers=auth_headers, json={"bay_key": "pcie3"})
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "card_slot_taken"


async def test_a_name_already_in_use_is_kept_when_moving(client, auth_headers, db_session) -> None:
    d = await _dev(db_session)
    cid = (await _install(client, auth_headers, d, "pcie3", SFP2))["card_id"]
    await _port(db_session, d, "PCIe1-1")
    r = (await client.post(f"{API}/{d.id}/cards/{cid}/move", headers=auth_headers, json={"bay_key": "pcie1"})).json()
    assert r["name_kept"] == ["PCIe3-1"]
    assert set(await _ports(db_session, d)) == {"PCIe1-1", "PCIe3-1", "PCIe1-2"}


async def test_replacing_carries_the_cables_to_the_same_socket_number(client, auth_headers, db_session) -> None:
    d = await _dev(db_session)
    cid = (await _install(client, auth_headers, d, "pcie3", {"custom": {"ports": 4, "media": "1000base-t"}}))["card_id"]
    ports = await _ports(db_session, d)
    ids = {n: p.id for n, p in ports.items()}
    await _cable(db_session, ports["PCIe3-1"])
    await _cable(db_session, (await _ports(db_session, d))["PCIe3-4"])
    url = f"{API}/{d.id}/cards/{cid}/replace"
    plan = (await client.post(url, headers=auth_headers, json={"card": SFP2, "dry_run": True})).json()
    assert [(p["name"], p["action"]) for p in plan["ports"]] == [("PCIe3-1", "keep"), ("PCIe3-2", "keep")]
    assert plan["connector_changed"] == ["PCIe3-1"]                                     # 換了接頭又接著線的要提醒
    assert {e["name"]: e["action"] for e in plan["released"]} == {"PCIe3-3": "delete", "PCIe3-4": "unlink"}
    r = await client.post(url, headers=auth_headers, json={"card": SFP2, "serial": "NEW"})
    assert r.status_code == 200, r.text
    ports = await _ports(db_session, d)
    assert {n: p.id for n, p in ports.items()} == {n: ids[n] for n in ("PCIe3-1", "PCIe3-2", "PCIe3-4")}
    assert ports["PCIe3-4"].card_id is None
    assert str(ports["PCIe3-1"].card_id) == cid
    # 換成孔比較多的：多出來的新增；同名而沒有主人的（上次留下、還接著線的 PCIe3-4）接回去
    await client.post(url, headers=auth_headers, json={"card": {"custom": {"ports": 4, "media": "10gbase-x-sfpp"}}})
    ports = await _ports(db_session, d)
    assert {n: p.card_port for n, p in ports.items()} == {f"PCIe3-{i}": i for i in range(1, 5)}
    assert ports["PCIe3-4"].id == ids["PCIe3-4"]


async def test_changing_which_ports_a_card_uses(client, auth_headers, db_session) -> None:
    d = await _dev(db_session)
    cid = (await _install(client, auth_headers, d, "pcie3", SFP2))["card_id"]
    real = await _port(db_session, d, "enp59s0f0np0", source_origin="librenms:x")
    rid = real.id
    url = f"{API}/{d.id}/cards/{cid}/ports"
    r = await client.put(url, headers=auth_headers, json={"ports": [{"no": 1, "port_id": str(rid)}]})
    assert r.status_code == 200, r.text
    ports = await _ports(db_session, d)
    assert {n: p.card_port for n, p in ports.items()} == {"enp59s0f0np0": 1, "PCIe3-2": 2}        # 沒接線的預設埠刪掉
    r = await client.put(url, headers=auth_headers, json={"ports": [{"no": 1, "port_id": None}]})
    assert {n: p.card_port for n, p in (await _ports(db_session, d)).items()} == {"enp59s0f0np0": None, "PCIe3-1": 1, "PCIe3-2": 2}
    # 兩個孔對調
    ports = await _ports(db_session, d)
    a, b = ports["PCIe3-1"].id, ports["PCIe3-2"].id
    r = await client.put(url, headers=auth_headers, json={"ports": [{"no": 1, "port_id": str(b)}, {"no": 2, "port_id": str(a)}]})
    assert r.status_code == 200, r.text
    assert {n: p.card_port for n, p in (await _ports(db_session, d)).items() if p.card_id} == {"PCIe3-1": 2, "PCIe3-2": 1}


async def test_a_port_of_another_device_or_another_card_cannot_be_mapped(client, auth_headers, db_session) -> None:
    d, other = await _dev(db_session), await _dev(db_session)
    foreign = await _port(db_session, other, "eth0")
    r = await _install(client, auth_headers, d, "pcie3", SFP2, 409, ports=[{"no": 1, "port_id": str(foreign.id)}])
    assert r["detail"]["code"] == "card_port_unavailable"
    await _install(client, auth_headers, d, "pcie3", SFP2)
    used = (await _ports(db_session, d))["PCIe3-1"].id
    r = await _install(client, auth_headers, d, "pcie1", SFP2, 409, ports=[{"no": 1, "port_id": str(used)}])
    assert r["detail"]["code"] == "card_port_unavailable"
    r = await _install(client, auth_headers, d, "pcie1", SFP2, 422, ports=[{"no": 7, "port_id": None}])
    assert r["detail"]["code"] == "card_port_number"
    same = await _port(db_session, d, "PCIe1-1")
    r = await _install(client, auth_headers, d, "pcie1", SFP2, 409, ports=[{"no": 1, "port_id": None}])
    assert r["detail"]["code"] == "card_port_exists"
    assert same.name == "PCIe1-1"


async def test_only_admins_change_cards_and_only_readers_see_them(client, auth_headers, db_session) -> None:
    d = await _dev(db_session)
    cid = (await _install(client, auth_headers, d, "pcie3", SFP2))["card_id"]
    nobody, reader, writer = [await _user(db_session) for _ in range(3)]
    for u, level in ((reader, "read"), (writer, "write")):
        db_session.add(Permission(object_type="device", object_id=d.id, principal_type="user", principal_id=u.id, level=level))
    await db_session.commit()
    assert (await client.get(f"{API}/{d.id}/cards", headers=auth(nobody))).status_code == 404
    assert (await client.get(f"{API}/{d.id}/cards", headers=auth(reader))).status_code == 200
    # 對端裝置看不到：知道有接線，但不透露對端的名稱
    await _cable(db_session, (await _ports(db_session, d))["PCIe3-1"])
    def cables(r) -> list:
        return next(b for b in r.json()["bays"] if b["key"] == "pcie3")["card"]["ports"][0]["cables"]
    assert cables(await client.get(f"{API}/{d.id}/cards", headers=auth_headers))[0]["far"]
    mine = cables(await client.get(f"{API}/{d.id}/cards", headers=auth(reader)))
    assert len(mine) == 1
    assert mine[0]["far"] is None
    for u in (nobody, reader, writer):
        for method, path, body in (("post", "", {"bay_key": "pcie1", "card": SFP2}), ("post", f"/{cid}/remove", {}), ("post", f"/{cid}/move", {"bay_key": "pcie1"}),
                                   ("post", f"/{cid}/replace", {"card": SFP2}), ("put", f"/{cid}/ports", {"ports": []}), ("patch", f"/{cid}", {"serial": "x"})):
            assert (await getattr(client, method)(f"{API}/{d.id}/cards{path}", headers=auth(u), json=body)).status_code == 403, path
    # 換成別台的網址拿不到這張卡
    other = await _dev(db_session)
    assert (await client.post(f"{API}/{other.id}/cards/{cid}/remove", headers=auth_headers, json={})).status_code == 404


async def test_the_slot_summary_counts_the_cards_that_fit_by_type(client, auth_headers, db_session) -> None:
    async def get(q: str) -> dict:
        r = (await client.get(f"/api/v1/card-models/summary?{q}", headers=auth_headers)).json()
        return {**r, "by": {t["type"]: (t["n"], t["speeds"]) for t in r["types"]}}
    s = await _dev(db_session)
    full = await get("kind=pcie")
    assert full["total"] == sum(n for n, _ in full["by"].values())
    assert full["by"]["rj45"] == (9, ["1G", "2.5G", "10G"])
    assert full["by"]["sfp"] == (9, ["1G", "10G", "25G"])
    assert full["by"]["boot"][0] == full["by"]["sas"][0] == 2
    gpus = [b for k, b in BUILTIN.items() if k.startswith("gpu-")]
    assert full["by"]["gpu"][0] == len(gpus)
    # 半高的插槽裝不下全高的卡
    assert (await get("kind=pcie&height=lp"))["total"] == full["total"] - sum(b["height"] == "fh" for b in gpus)
    # 站台用過的內建卡不重複算；自訂的卡是新的一種
    await _install(client, auth_headers, s, "pcie3", {"builtin": "sfpp-2"})
    assert (await get("kind=pcie"))["total"] == full["total"]
    await _install(client, auth_headers, s, "pcie1", {"custom": {"ports": 3, "media": "16gfc-sfpp"}})
    assert (await get("kind=pcie"))["by"]["fc"] == (1, ["16G"])
    # 型號庫的卡也算
    await _switch(db_session)
    assert (await get("kind=uplink"))["by"] == {"rj45": (1, ["10G"])}
    assert (await client.get("/api/v1/card-models/summary?kind=psu", headers=auth_headers)).status_code == 422
    assert (await client.get("/api/v1/card-models/summary?kind=pcie")).status_code == 401


async def test_the_card_picker_lists_used_built_in_and_library_cards(client, auth_headers, db_session) -> None:
    d = await _switch(db_session)
    s = await _dev(db_session)
    await _install(client, auth_headers, s, "pcie3", SFP2)
    r = (await client.get("/api/v1/card-models?kind=pcie", headers=auth_headers)).json()
    assert [c["used"] for c in r["used"]] == [1]
    assert {"sfpp-2", "boss-s1", "sas-2", "gpu-fh"} <= {c["builtin"] for c in r["builtin"]}
    assert all(c["kind"] == "pcie" for c in r["builtin"])
    # 40G 曾經漏在清單外（使用者 2026-12-29）；照速度排在 25G 與 100G 之間
    keys = [c["builtin"] for c in r["builtin"]]
    assert keys.index("sfp28-4") < keys.index("qsfpp-1") < keys.index("qsfpp-2") < keys.index("qsfp28-1")
    ocp = (await client.get("/api/v1/card-models?kind=ocp", headers=auth_headers)).json()
    assert {"ocp-qsfpp-1", "ocp-qsfpp-2"} <= {c["builtin"] for c in ocp["builtin"]}
    # 2.5G RJ45 與 1G SFP（使用者 2026-12-29）：銅線照速度排、光纖照速度排
    assert keys.index("rj1g-4") < keys.index("rj2g5-1") < keys.index("rj2g5-4") < keys.index("rj10g-1") < keys.index("sfp-1") < keys.index("sfp-4") < keys.index("sfpp-1")
    assert {f"ocp-{t}-{n}" for t in ("rj2g5", "sfp") for n in (1, 2, 4)} <= {c["builtin"] for c in ocp["builtin"]}
    media = {c["builtin"]: {p["media"] for p in c["ports"]} for c in r["builtin"]}
    assert (media["rj2g5-2"], media["sfp-2"]) == ({"2.5gbase-t"}, {"1000base-x-sfp"})
    await _install(client, auth_headers, s, "pcie1", {"builtin": "qsfpp-2"})
    r = (await client.get("/api/v1/card-models?kind=uplink&q=nm-4m", headers=auth_headers)).json()
    assert [c["library"] for c in r["library"]["items"]] == ["cisco-c9300-nm-4m"]
    assert r["library"]["total"] == 1
    mid = (await client.get(f"{API}/{s.id}/cards", headers=auth_headers)).json()["bays"][1]["card"]["card"]["id"]
    r = await client.delete(f"/api/v1/card-models/{mid}", headers=auth_headers)
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "card_model_in_use"
    plain = await _user(db_session)
    assert (await client.delete(f"/api/v1/card-models/{mid}", headers=auth(plain))).status_code == 403
    assert d.id


async def test_a_card_in_a_slot_the_model_no_longer_has_stays_visible(client, auth_headers, db_session) -> None:
    d = await _dev(db_session)
    await _install(client, auth_headers, d, "pcie3", SFP2)
    m = await db_session.get(DeviceModel, d.device_model_id)
    m.components = {**m.components, "bays": parse_bays([{"name": "PCIe slot 1", "position": "PCIe-1"}])}
    await db_session.commit()
    bays = (await client.get(f"{API}/{d.id}/cards", headers=auth_headers)).json()["bays"]
    assert [(b["key"], b["missing"]) for b in bays] == [("pcie1", False), ("pcie3", True)]
    assert bays[1]["card"]


async def test_the_rack_diagram_carries_the_cards_of_every_device_in_one_query(client, auth_headers, db_session) -> None:
    from app.models.location import Rack
    from sqlalchemy import event
    rack = Rack(name="R-cards", u_height=42)
    db_session.add(rack)
    await db_session.flush()
    devs = [await _dev(db_session, rack_id=rack.id, u_position=i, u_size=1) for i in (1, 2, 3)]
    for d in devs:
        await _install(client, auth_headers, d, "pcie3", SFP2)
    seen: list[str] = []
    from app.core.db import engine
    target = engine.sync_engine

    def spy(_c, _cur, sql, *_a):
        if "device_cards" in sql:
            seen.append(sql)
    event.listen(target, "before_cursor_execute", spy)
    try:
        r = await client.get(f"/api/v1/racks/{rack.id}/diagram", headers=auth_headers)
    finally:
        event.remove(target, "before_cursor_execute", spy)
    assert r.status_code == 200, r.text
    assert [[(c["bay_key"], len(c["ports"])) for c in s["cards"]] for s in r.json()["devices"]] == [[("pcie3", 2)]] * 3
    assert len(seen) == 1


# ───────────────────────── 各整合的清除都不動卡片的埠 ─────────────────────────

async def _card_port(client, h, s, origin: str) -> tuple[Device, DevicePort]:
    """一張卡對應到某個來源匯入的埠，而且那個來源之後不再回報它。"""
    d = await _dev(s)
    p = await _port(s, d, "ethernet_7", source_origin=origin)
    await _install(client, h, d, "pcie3", {"custom": {"ports": 1, "media": "1000base-t"}}, ports=[{"no": 1, "port_id": str(p.id)}])
    return d, p


async def test_librenms_does_not_clear_card_ports(client, auth_headers, db_session) -> None:
    from app.services.librenms import reconcile_librenms_ports
    d, _p = await _card_port(client, auth_headers, db_session, "librenms:a")
    gone = await _port(db_session, d, "eth9", source_origin="librenms:a")
    assert gone.id
    assert await reconcile_librenms_ports(db_session, d.id, "librenms:a", {"eth0"}) == 1
    await db_session.commit()
    assert set(await _ports(db_session, d)) == {"ethernet_7"}


async def test_librenms_does_not_claim_a_port_the_card_created(client, auth_headers, db_session) -> None:
    """先裝卡、之後同步到同名的埠：不重複建，也不會變成 LibreNMS 的（不然拆卡時就刪不掉了）。"""
    from app.services.librenms import reconcile_librenms_ports
    d = await _dev(db_session)
    await _install(client, auth_headers, d, "pcie3", SFP2)
    await reconcile_librenms_ports(db_session, d.id, "librenms:a", {"PCIe3-1", "PCIe3-2"})
    await db_session.commit()
    assert {p.source_origin for p in (await _ports(db_session, d)).values()} == {"card"}


async def test_the_pseudo_interface_filter_does_not_clear_card_ports(client, auth_headers, db_session) -> None:
    import re

    from app.services.device_port_filter import prune_pseudo_ports
    d, _p = await _card_port(client, auth_headers, db_session, "librenms:a")
    await _port(db_session, d, "ethernet_8")
    assert await prune_pseudo_ports(db_session, d.id, [re.compile("ethernet_\\d+")]) == 1
    await db_session.commit()
    assert set(await _ports(db_session, d)) == {"ethernet_7"}


async def test_removing_an_integration_keeps_card_ports(client, auth_headers, db_session) -> None:
    from app.services.integration_cleanup import release_origin_ports
    d, _p = await _card_port(client, auth_headers, db_session, "snmp:a")
    await _port(db_session, d, "eth9", source_origin="snmp:a")
    assert await release_origin_ports(db_session, "snmp:a") == 1
    await db_session.commit()
    ports = await _ports(db_session, d)
    assert set(ports) == {"ethernet_7"}
    assert ports["ethernet_7"].source_origin is None
    assert ports["ethernet_7"].card_id


async def test_cable_inference_does_not_clear_card_ports(client, auth_headers, db_session) -> None:
    from app.services.cable_inference import AUTO_PORT_ORIGIN, run
    d, _p = await _card_port(client, auth_headers, db_session, AUTO_PORT_ORIGIN)
    await _port(db_session, d, "NIC x", source_origin=AUTO_PORT_ORIGIN)
    await run(db_session)
    await db_session.commit()
    assert set(await _ports(db_session, d)) == {"ethernet_7"}


async def test_sas_ports_take_no_part_in_network_inference(client, auth_headers, db_session) -> None:
    from app.services.cable_inference import _load_ports
    from app.services.change_impact.adapters_m2 import _Cabling
    d = await _dev(db_session)
    await _install(client, auth_headers, d, "pcie3", {"builtin": "sas-2"})
    await _port(db_session, d, "eth0")
    assert [p.name for p in (await _load_ports(db_session)).by_id.values()] == ["eth0"]

    class Ctx:
        session = db_session
    assert [p.name for p in await _Cabling(Ctx()).ports(d.id)] == ["eth0"]  # type: ignore[arg-type]


async def test_the_ai_device_tool_returns_the_cards(client, auth_headers, db_session, admin_user) -> None:
    from app.mcp.tools import get_device
    d = await _dev(db_session)
    await _install(client, auth_headers, d, "pcie3", SFP2, serial="SN9")
    out = await get_device(db_session, user=admin_user, device_id=str(d.id))
    assert out["cards"] == [{"slot": "PCIe3", "card": "2 x SFP+ 10G", "serial": "SN9", "notes": None, "ports": ["PCIe3-1", "PCIe3-2"]}]


async def test_hyperv_does_not_clear_card_ports(client, auth_headers, db_session, monkeypatch) -> None:
    from app.services import hyperv

    from tests.test_hyperv import _fake, _host, _inst
    d = await _dev(db_session, name="hv1")
    inst = await _inst(db_session)
    nics = [{"name": f"NIC{i}", "desc": f"X710 #{i}", "mac": f"00-00-5e-00-53-0{i}", "up": True} for i in (1, 2, 3)]
    _fake(monkeypatch, {"hv1": _host("hv1", cluster=None, adapters=nics)})
    await hyperv.sync_instance(db_session, inst)
    await db_session.commit()
    ports = await _ports(db_session, d)
    await _install(client, auth_headers, d, "pcie3", {"custom": {"ports": 1, "media": "10gbase-t"}}, ports=[{"no": 1, "port_id": str(ports["NIC2"].id)}])
    await _ports(db_session, d)                                                        # 讀回剛才由 API 改的 card_id
    _fake(monkeypatch, {"hv1": _host("hv1", cluster=None, adapters=nics[:1])})
    await hyperv.sync_instance(db_session, inst)
    await db_session.commit()
    assert set(await _ports(db_session, d)) == {"NIC1", "NIC2"}


@pytest.mark.parametrize("mode", ["replace", "merge"])
async def test_export_and_import_keep_the_relation_between_cards_and_ports(client, auth_headers, db_session, mode) -> None:
    from app.services.system_transfer import exporter, importer
    d = await _dev(db_session)
    cid = (await _install(client, auth_headers, d, "pcie3", SFP2, serial="SN1"))["card_id"]
    dev_id = d.id
    db_session.expire_all()
    dump = await exporter.build_export(db_session, ["core"])
    report = await importer.apply_import(db_session, dump, mode=mode, dry_run=False)
    for name in ("card_models", "device_cards", "device_ports"):
        assert report["tables"][name]["errored"] == 0, report["tables"][name]
    db_session.expire_all()
    rows = (await db_session.execute(select(DevicePort.name, DevicePort.card_id, DevicePort.card_port, DeviceCard.serial, CardModel.model)
                                     .join(DeviceCard, DeviceCard.id == DevicePort.card_id).join(CardModel, CardModel.id == DeviceCard.card_model_id)
                                     .where(DevicePort.device_id == dev_id).order_by(DevicePort.card_port))).all()
    assert [tuple(r) for r in rows] == [(f"PCIe3-{i}", uuid.UUID(cid), i, "SN1", "2 x SFP+ 10G") for i in (1, 2)]


async def test_a_graphics_card_covers_the_slots_beside_it(client, auth_headers, db_session) -> None:
    """顯示卡：占幾槽照規格，蓋住的槽不能再裝；實際占的槽數可以改，改過的是另一種卡。"""
    key = "gpu-nvidia-rtx-pro-6000-blackwell-max-q-workstation-edit"
    d = await _dev(db_session, *({"name": f"PCIe slot {i} - FH", "position": f"PCIe-{i}"} for i in (1, 2, 3, 5)))
    plan = await _install(client, auth_headers, d, "pcie1", {"builtin": key})
    assert (plan["card"]["type"], plan["card"]["span"], plan["ports"], {p["k"] for p in plan["card"]["panel"]}) == ("gpu", 2, [], {"dp"})
    bays = {b["key"]: b for b in (await client.get(f"{API}/{d.id}/cards", headers=auth_headers)).json()["bays"]}
    assert bays["pcie2"]["covered_by"].startswith("NVIDIA RTX PRO 6000") and bays["pcie3"]["covered_by"] is None
    r = await client.post(f"{API}/{d.id}/cards", headers=auth_headers, json={"bay_key": "pcie2", "card": SFP2})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "card_slot_covered"
    # 3 號槽往後沒有 4 號：散熱器超出去，不擋；5 號不算相鄰
    await _install(client, auth_headers, d, "pcie3", {"builtin": key})
    await _install(client, auth_headers, d, "pcie5", SFP2)
    # 第一張換成水冷頭只占一槽：2 號槽就空出來了；改回兩槽是原本那一種
    cid, used = bays["pcie1"]["card"]["id"], bays["pcie1"]["card"]["card"]["id"]
    body = {"card": {"card_model_id": used, "span": 1}}
    r = await client.post(f"{API}/{d.id}/cards/{cid}/replace", headers=auth_headers, json=body)
    assert r.status_code == 200 and r.json()["card"]["span"] == 1
    bays = {b["key"]: b for b in (await client.get(f"{API}/{d.id}/cards", headers=auth_headers)).json()["bays"]}
    assert bays["pcie2"]["covered_by"] is None and bays["pcie1"]["card"]["card"]["id"] != used
    again = {"card": {"card_model_id": bays["pcie1"]["card"]["card"]["id"], "span": 2}, "dry_run": True}
    assert (await client.post(f"{API}/{d.id}/cards/{cid}/replace", headers=auth_headers, json=again)).json()["card"]["span"] == 2
    keys = set((await db_session.scalars(select(CardModel.library_key))).all())
    assert {f"builtin:{key}", f"builtin:{key}|1"} <= keys
    bad = await client.post(f"{API}/{d.id}/cards", headers=auth_headers, json={"bay_key": "pcie2", "card": {"builtin": "gpu-fh", "span": 5}})
    assert bad.status_code == 422


async def test_the_library_of_cards_can_be_filtered_by_type(client, auth_headers, db_session) -> None:
    async def ask(**kw):
        return (await client.get("/api/v1/card-models", headers=auth_headers, params={"kind": "pcie", "limit": 5, **kw})).json()
    everything = await ask()
    assert not [b for b in everything["builtin"] if b["builtin"].startswith("gpu-nvidia")] and "gpu" in everything["library"]["types"]
    gpus = (await ask(type="gpu"))["library"]
    assert gpus["total"] > 300 and {c["type"] for c in gpus["items"]} == {"gpu"} and len(gpus["items"]) == 5
    second = (await ask(type="gpu", page=2))["library"]["items"]
    assert not {c["builtin"] for c in second} & {c["builtin"] for c in gpus["items"]}
    t400 = (await ask(q="nvidia t400"))["library"]["items"]
    assert "gpu-nvidia-t400-4gb" in [c["builtin"] for c in t400] and all("T400" in c["model"] for c in t400)
    assert (await ask(q="nvidia t400", type="sas"))["library"]["total"] == 0
    assert (await client.get("/api/v1/card-models", headers=auth_headers, params={"kind": "pcie", "type": "x"})).status_code == 422


async def test_serial_ports_of_a_board_are_not_part_of_the_mac_hint(client, auth_headers, db_session) -> None:
    """主機板背板有 COM 又有兩個 LAN：MAC 連號的建議只算網路孔（以前把 COM 也算進去，永遠湊不到數量，湊到了又放錯孔）。"""
    d = await _dev(db_session, {"name": "Motherboard 1"})
    for i in range(2):
        await _port(db_session, d, f"eno{i + 1}", mac_address=f"00:00:5e:00:53:1{i}")
    await _port(db_session, d, "ttyS0", type="console", mac_address="00:00:5e:00:53:12")
    panel = [{"k": "com", "x": 20, "y": 10, "n": "COM 1"}, {"k": "rj", "x": 60, "y": 10, "n": "LAN 1"}, {"k": "rj", "x": 80, "y": 10, "n": "LAN 2"}]
    r = await _install(client, auth_headers, d, "mb1", {"custom": {"name": "Board", "panel": panel}}, dry_run=True)
    assert [p["type"] for p in r["ports"]] == ["console", "network", "network"]
    assert [[p["name"] for p in g] for g in r["mac_hints"]] == [["eno1", "eno2"]]
    # 過時的畫面把網路埠指到序列埠的孔：不收
    nic = r["mac_hints"][0][0]["id"]
    bad = await _install(client, auth_headers, d, "mb1", {"custom": {"name": "Board", "panel": panel}}, ports=[{"no": 1, "port_id": nic}], dry_run=True, status=409)
    assert bad["detail"]["code"] == "card_port_unavailable"
