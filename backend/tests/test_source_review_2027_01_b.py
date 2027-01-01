"""源碼審查（codex，1.0.45 發版前）找到的項目。"""
from __future__ import annotations

from datetime import timedelta

import pytest
from app.mcp import server as mcp
from app.models.address import IPAddress
from app.models.customer import Customer
from app.models.device import Device
from app.models.location import Location, Rack
from app.models.physical import Cable, CableSuggestion, CableTermination
from app.models.section import Section
from app.models.subnet import Subnet
from app.services import cable_inference as ci
from fastapi import HTTPException
from sqlalchemy import select

from tests.test_cable_inference import NOW, REAL, _cables, _dev, _fdb, _port, _switch
from tests.test_rbac_dns_objects import _user, auth
from tests.test_source_review_2027_01 import _add, _grant, _n

V1 = "/api/v1"


async def test_write_permission_on_a_customer_does_not_create_locations(client, db_session) -> None:
    """機房是頂層物件：要這個類型的萬用寫入權，對某個單位有寫入權不算。"""
    cust = await _add(db_session, Customer(name=_n("c")))
    u = await _user(db_session)
    await _grant(db_session, u, "customer", cust.id, "write")
    body = {"name": _n("room"), "customer_id": str(cust.id)}
    assert (await client.post(f"{V1}/locations", headers=auth(u), json=body)).status_code == 403
    await _grant(db_session, u, "location", None, "write")
    assert (await client.post(f"{V1}/locations", headers=auth(u), json=body)).status_code == 201


async def test_the_rack_picture_shows_only_addresses_the_reader_may_see(client, auth_headers, db_session) -> None:
    """沒有指定主要 IP 的裝置：代替的位址要照 IP 的權限；指定了主要 IP 的照舊（SECURITY.md 寫明的選擇）。"""
    loc, sec = await _add(db_session, Location(name=_n("l")), Section(name=_n("s")))
    rack = await _add(db_session, Rack(name=_n("r"), location_id=loc.id))
    net = await _add(db_session, Subnet(cidr="10.95.0.0/24", section_id=sec.id))
    dev = await _add(db_session, Device(name=_n("d"), type="server", rack_id=rack.id, u_position=1, u_size=1))
    hidden, seen = await _add(db_session, IPAddress(ip="10.95.0.5", subnet_id=net.id, device_id=dev.id), IPAddress(ip="10.95.0.9", subnet_id=net.id, device_id=dev.id))
    u = await _user(db_session)
    await _grant(db_session, u, "rack", rack.id)

    async def shown(headers: dict[str, str]) -> str | None:
        r = await client.get(f"{V1}/racks/{rack.id}/diagram", headers=headers)
        assert r.status_code == 200, r.text
        return r.json()["devices"][0]["primary_ip"]
    assert await shown(auth_headers) == "10.95.0.5"
    assert await shown(auth(u)) is None
    await _grant(db_session, u, "ip", seen.id)
    assert await shown(auth(u)) == "10.95.0.9"
    dev.primary_ip_id = hidden.id
    await db_session.commit()
    assert await shown(auth(u)) == "10.95.0.5"


async def test_a_batch_has_a_size_limit_and_every_message_counts(client, auth_headers, monkeypatch) -> None:
    assert (await client.patch(f"{V1}/system/llm", headers=auth_headers, json={"mcp_external_enabled": True})).status_code == 200
    r = await client.post(f"{V1}/system/llm/mcp-key/rotate", headers=auth_headers, json={"expires_in_days": 30})
    key = r.json()["api_key"]
    seen: list[str] = []

    async def count(bucket: str) -> None:
        seen.append(bucket)
    monkeypatch.setattr(mcp, "_limit", count)
    ping = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    h = {"X-Auth-Token": key}
    r = await client.post("/api/mcp", headers=h, json=[ping] * 4)
    assert r.status_code == 200 and len(r.json()) == 4 and len(seen) == 4
    r = await client.post("/api/mcp", headers=h, json=[ping] * (mcp.MAX_BATCH + 1))
    assert r.status_code == 400 and len(seen) == 5

    # 額度不夠整批：一筆都不執行（不然用戶端重送時，前面寫入過的會再做一次）
    done: list[int] = []

    async def spy(body, *_a, **_k):  # type: ignore[no-untyped-def]
        done.append(body["id"])
        return {"jsonrpc": "2.0", "id": body["id"], "result": {}}

    async def full(bucket: str) -> None:
        seen.append(bucket)
        if len(seen) > 7:
            raise HTTPException(429, detail="Too many requests")
    monkeypatch.setattr(mcp, "process_message", spy)
    monkeypatch.setattr(mcp, "_limit", full)
    r = await client.post("/api/mcp", headers=h, json=[ping] * 4)
    assert r.status_code == 429 and done == []


@pytest.mark.parametrize("kind", ["mgmt", "host"])
async def test_a_port_named_by_a_neighbour_gets_no_second_cable(db_session, kind: str) -> None:
    """鄰居資料說這個孔接在甲交換器，乙交換器的 MAC 表又像是直接接著它：不畫第二條，列成建議。"""
    sw, other = await _switch(db_session), await _switch(db_session)
    far = await _dev(db_session, "sw3" if kind == "mgmt" else "pve1", ("mgmt0" if kind == "mgmt" else "eno1", REAL % 1), type_="switch" if kind == "mgmt" else "server")
    hole = await _port(db_session, far, "mgmt0" if kind == "mgmt" else "eno1")
    first = await _port(db_session, sw, "Gi1/0/1")
    _fdb(db_session, other, "Gi1/0/2", REAL % 1)
    if kind == "mgmt":
        _fdb(db_session, far, "Eth1/1", REAL % 9)
    await db_session.flush()
    ends, far_id = (first.id, hole.id), far.id

    async def neighbours(_s, _ports, _now):  # type: ignore[no-untyped-def]
        return [ci.Finding(*ends, "lldp", True, {"kind": "lldp"}, b_device=far_id)]
    mp = pytest.MonkeyPatch()
    mp.setattr(ci, "_neighbor_findings", neighbours)
    try:
        for _ in range(2):
            await ci.run(db_session, now=NOW)
            (c,) = await _cables(db_session)
            assert c["ends"] == set(ends)
    finally:
        mp.undo()
    assert {s.reason for s in (await db_session.execute(select(CableSuggestion))).scalars()} == {"conflicting_evidence"}


async def test_a_second_cable_from_an_earlier_version_is_removed(db_session, monkeypatch) -> None:
    """升級前已經畫了兩條：鄰居確認的留下，另一條這一輪就收掉。"""
    sw, other = await _switch(db_session), await _switch(db_session)
    far = await _dev(db_session, "pve1", ("eno1", REAL % 1))
    hole, first = await _port(db_session, far, "eno1"), await _port(db_session, sw, "Gi1/0/1")
    _fdb(db_session, other, "Gi1/0/2", REAL % 1)
    await db_session.flush()
    ends, far_id = (first.id, hole.id), far.id
    await ci.run(db_session, now=NOW)                     # 只有 MAC 表：接在乙
    assert (await _cables(db_session))[0]["ends"] != set(ends)
    cable = Cable(status="connected", source="auto", evidence={"kind": "lldp"}, verified_at=NOW)
    await _add(db_session, cable)
    await _add(db_session, *[CableTermination(cable_id=cable.id, side=s, object_type="device_port", object_id=i) for s, i in zip("AB", ends, strict=True)])
    assert len(await _cables(db_session)) == 2

    async def neighbours(_s, _ports, _now):  # type: ignore[no-untyped-def]
        return [ci.Finding(*ends, "lldp", True, {"kind": "lldp"}, b_device=far_id)]
    monkeypatch.setattr(ci, "_neighbor_findings", neighbours)
    await ci.run(db_session, now=NOW)
    (c,) = await _cables(db_session)
    assert c["ends"] == set(ends)


async def test_a_renamed_nic_named_by_a_neighbour_is_still_one_socket(db_session, monkeypatch) -> None:
    sw, other = await _switch(db_session), await _switch(db_session)
    far = await _dev(db_session, "pve1", ("eno2", REAL % 1), ("nic1", REAL % 1))
    for name, days in (("eno2", 90), ("nic1", 10)):
        p = await _port(db_session, far, name)
        p.source_origin, p.created_at = "librenms:x", NOW - timedelta(days=days)
    ends, far_id = ((await _port(db_session, sw, "Gi1/0/1")).id, (await _port(db_session, far, "eno2")).id), far.id
    _fdb(db_session, other, "Gi1/0/2", REAL % 1)
    await db_session.flush()

    async def neighbours(_s, _ports, _now):  # type: ignore[no-untyped-def]
        return [ci.Finding(*ends, "lldp", True, {"kind": "lldp"}, b_device=far_id)]
    monkeypatch.setattr(ci, "_neighbor_findings", neighbours)
    await ci.run(db_session, now=NOW)
    (c,) = await _cables(db_session)
    assert c["ends"] == set(ends)


@pytest.mark.parametrize("renamed", ["far", "switch"])
async def test_a_cable_on_the_other_name_of_a_socket_is_found(db_session, monkeypatch, renamed: str) -> None:
    """改名前後兩個埠是同一個孔：新名稱上舊的自動線要收掉；交換器那一端改過名稱也一樣認得。"""
    old, new = ("eno2", "nic1") if renamed == "far" else ("Gi1/0/1", "port1")
    sw, other = await _dev(db_session, "sw", ("Gi1/0/1", REAL % 7), ("port1", REAL % 7 if renamed == "switch" else None), type_="switch"), await _switch(db_session)
    far = await _dev(db_session, "pve1", ("eno2", REAL % 1), ("nic1", REAL % (1 if renamed == "far" else 2)))
    box = far if renamed == "far" else sw
    for name, days in ((old, 90), (new, 10)):
        p = await _port(db_session, box, name)
        p.source_origin, p.created_at = "librenms:x", NOW - timedelta(days=days)
    ends, far_id = ((await _port(db_session, sw, "Gi1/0/1")).id, (await _port(db_session, far, "eno2")).id), far.id
    if renamed == "far":
        _fdb(db_session, other, "Gi1/0/2", REAL % 1)
    else:
        host = await _dev(db_session, "pve2", ("eth0", REAL % 3))
        assert host is not None
        _fdb(db_session, sw, "port1", REAL % 3)
    await db_session.flush()
    await ci.run(db_session, now=NOW)
    (c,) = await _cables(db_session)
    assert c["ends"] != set(ends)

    async def neighbours(_s, _ports, _now):  # type: ignore[no-untyped-def]
        return [ci.Finding(*ends, "lldp", True, {"kind": "lldp"}, b_device=far_id)]
    monkeypatch.setattr(ci, "_neighbor_findings", neighbours)
    await ci.run(db_session, now=NOW)
    (c,) = await _cables(db_session)
    assert c["ends"] == set(ends)


async def test_ports_that_share_one_mac_are_not_one_socket() -> None:
    import uuid
    ports, dev = ci._Ports(), uuid.uuid4()
    ids = []
    for name, days in (("Gi1/0/1", 90), ("Gi1/0/2", 90), ("Te1/1/1", 10)):
        ids.append(uuid.uuid4())
        ports.add(ci._Port(ids[-1], dev, name, "network", REAL % 1, "librenms:x", NOW - timedelta(days=days)))
    assert [ports.aliases(i) for i in ids] == [[i] for i in ids]


async def test_two_switches_claim_a_device_without_ports(db_session) -> None:
    """只有 IP 記錄、還沒有埠的裝置：兩台交換器都像是直接接著它，就都不接。"""
    sec = await _add(db_session, Section(name=_n("s")))
    net = await _add(db_session, Subnet(cidr="10.96.0.0/24", section_id=sec.id))
    dev = await _add(db_session, Device(name=_n("box"), type="server"))
    await _add(db_session, IPAddress(ip="10.96.0.5", subnet_id=net.id, device_id=dev.id, mac=REAL % 1))
    for sw in (await _switch(db_session), await _switch(db_session)):
        _fdb(db_session, sw, "Gi1/0/1", REAL % 1)
    await db_session.flush()
    st = await ci.run(db_session, now=NOW)
    assert await _cables(db_session) == [] and st["conflicts"] == 1
