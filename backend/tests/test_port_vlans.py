"""連接埠的 VLAN 設定（0256）：API 與 VLAN 頁。

資料來源各自有測試（test_agent_snmp / test_snmp_collector / test_device_ports_reconcile / test_mikrotik_phase2）；
這裡守的是：裝置連接埠清單帶出 VLAN 欄位、VLAN 頁列出「設定上」的成員埠與數量（跟 MAC 表觀察到的分開）。
"""
from __future__ import annotations

import uuid

from app.models.device import Device
from app.models.physical import DevicePort
from app.models.vlan import VLAN, VLANDomain
from app.services import port_vlans


async def _setup(db) -> dict:
    dom = VLANDomain(name=f"d-{uuid.uuid4().hex[:6]}")
    db.add(dom)
    await db.flush()
    v30 = VLAN(domain_id=dom.id, number=30, name="servers")
    db.add(v30)
    sw = Device(name=f"sw-{uuid.uuid4().hex[:6]}", type="switch")
    db.add(sw)
    await db.flush()
    p1 = DevicePort(device_id=sw.id, name="Gi1/0/1", **port_vlans.normalize(30, [30], []))
    p2 = DevicePort(device_id=sw.id, name="Gi1/0/24", **port_vlans.normalize(1, [1], [30, 40]))
    p3 = DevicePort(device_id=sw.id, name="Gi1/0/5", **port_vlans.normalize(30, None, None, pvid_only=True))
    p4 = DevicePort(device_id=sw.id, name="Gi1/0/6")
    db.add_all([p1, p2, p3, p4])
    await db.commit()
    return {"vlan": v30, "sw": sw, "dom": dom}


async def test_device_ports_carry_vlan_fields(client, auth_headers, db_session) -> None:
    s = await _setup(db_session)
    r = await client.get("/api/v1/device-ports", params={"device_id": str(s["sw"].id)}, headers=auth_headers)
    assert r.status_code == 200, r.text
    by = {p["name"]: p for p in r.json()}
    assert (by["Gi1/0/1"]["vlan_mode"], by["Gi1/0/1"]["untagged_vlans"]) == ("access", [30])
    assert (by["Gi1/0/24"]["vlan_mode"], by["Gi1/0/24"]["tagged_vlans"]) == ("trunk", [30, 40])
    assert (by["Gi1/0/5"]["vlan_mode"], by["Gi1/0/5"]["pvid"]) == (None, 30)
    assert by["Gi1/0/6"]["vlan_mode"] is None and by["Gi1/0/6"]["pvid"] is None


async def test_vlan_page_lists_configured_member_ports(client, auth_headers, db_session) -> None:
    s = await _setup(db_session)
    r = await client.get("/api/v1/vlans", params={"domain_id": str(s["dom"].id)}, headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json()["items"][0]["config_port_count"] == 3
    r = await client.get(f"/api/v1/vlans/{s['vlan'].id}/members", headers=auth_headers)
    assert r.status_code == 200, r.text
    got = {c["port"]: (c["membership"], c["mode"]) for c in r.json()["config_ports"]}
    assert got == {"Gi1/0/1": ("untagged", "access"), "Gi1/0/24": ("tagged", "trunk"), "Gi1/0/5": ("pvid", None)}


async def test_ip_switch_port_shows_port_vlan_and_flags_a_mismatch(client, auth_headers, db_session) -> None:
    from app.models.address import IPAddress
    from app.models.librenms import FDBEntry
    from app.models.section import Section
    from app.models.subnet import Subnet
    s = await _setup(db_session)
    v40 = VLAN(domain_id=s["dom"].id, number=40, name="voice")
    sec = Section(name=f"s-{uuid.uuid4().hex[:6]}")
    db_session.add_all([v40, sec])
    await db_session.flush()
    good = Subnet(section_id=sec.id, cidr="198.51.100.0/24", vlan_id=s["vlan"].id)       # VLAN 30
    bad = Subnet(section_id=sec.id, cidr="203.0.113.0/24", vlan_id=v40.id)               # VLAN 40
    db_session.add_all([good, bad])
    await db_session.flush()
    ip_ok = IPAddress(subnet_id=good.id, ip="198.51.100.10", mac="00:00:5e:00:53:10")
    ip_bad = IPAddress(subnet_id=bad.id, ip="203.0.113.10", mac="00:00:5e:00:53:11")
    db_session.add_all([ip_ok, ip_bad])
    db_session.add_all([FDBEntry(mac="00:00:5e:00:53:10", port_name="Gi1/0/1", vlan_id_num=30, source="snmp",
                                 switch_device_id=s["sw"].id),
                        FDBEntry(mac="00:00:5e:00:53:11", port_name="Gi1/0/1", vlan_id_num=30, source="snmp",
                                 switch_device_id=s["sw"].id)])
    await db_session.commit()
    r = await client.get(f"/api/v1/addresses/{ip_ok.id}/switch-port", headers=auth_headers)
    body = r.json()
    assert body["likely_access_port"]["port_vlan"]["mode"] == "access"
    assert (body["subnet_vlan"], body["vlan_mismatch"]) == (30, False)
    r = await client.get(f"/api/v1/addresses/{ip_bad.id}/switch-port", headers=auth_headers)
    body = r.json()
    assert (body["subnet_vlan"], body["vlan_mismatch"]) == (40, True)     # access 30 的埠上出現 VLAN 40 的主機


async def test_change_impact_flags_the_switch_port_when_moving_to_another_vlan(db_session, admin_user) -> None:
    from app.models.librenms import FDBEntry

    from tests.test_change_impact_engine import _ip, _net, _run
    s = await _setup(db_session)
    v40 = VLAN(domain_id=s["dom"].id, number=40, name="voice")
    v50 = VLAN(domain_id=s["dom"].id, number=50, name="lab")
    db_session.add_all([v40, v50])
    await db_session.flush()
    old = await _net(db_session, "198.51.100.0/24", vlan_id=s["vlan"].id)        # VLAN 30
    to40 = await _net(db_session, "203.0.113.0/24", vlan_id=v40.id)
    to30 = await _net(db_session, "192.0.2.0/24", vlan_id=s["vlan"].id)
    host = await _ip(db_session, old, "198.51.100.10", mac="00:00:5e:00:53:10")
    db_session.add(FDBEntry(mac="00:00:5e:00:53:10", port_name="Gi1/0/1", vlan_id_num=30, source="snmp",
                            switch_device_id=s["sw"].id))                        # access 30 的埠
    await db_session.flush()
    res = await _run(db_session, admin_user, host, "203.0.113.10")
    found = [f for f in res.findings if f.rule_id == "network.port_vlan"]
    assert len(found) == 1
    assert found[0].params["vlan"] == "40"
    assert found[0].params["port"].endswith("/ Gi1/0/1")
    assert found[0].rule.severity == "high"
    # 新子網路同一個 VLAN：不用改埠
    res = await _run(db_session, admin_user, host, "192.0.2.10")
    assert not [f for f in res.findings if f.rule_id == "network.port_vlan"]
    assert to30 and to40


async def test_deleting_the_integration_clears_its_port_vlans(db_session) -> None:
    from app.services.integration_cleanup import forget_instance
    s = await _setup(db_session)
    sid = uuid.uuid4()
    p = DevicePort(device_id=s["sw"].id, name="Gi1/0/9", vlan_source=f"snmp:{sid}", **port_vlans.normalize(30, [30], []))
    keep = DevicePort(device_id=s["sw"].id, name="Gi1/0/10", vlan_source="snmp:other",
                      **port_vlans.normalize(40, [40], []))
    db_session.add_all([p, keep])
    await db_session.flush()
    await forget_instance(db_session, source="snmp", source_id=sid)
    await db_session.flush()
    await db_session.refresh(p)
    await db_session.refresh(keep)
    assert (p.vlan_mode, p.pvid, p.vlan_source) == (None, None, None)
    assert keep.pvid == 40
