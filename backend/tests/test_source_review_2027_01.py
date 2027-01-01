"""源碼審查（2027-01，codex）找到、確認成立的授權問題。每一項都是「看得到或改得到別人範圍的東西」。"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from app.models.address import IPAddress
from app.models.customer import Customer
from app.models.device import Device
from app.models.device_group import DeviceGroup
from app.models.location import Location, Rack
from app.models.permission import Permission
from app.models.section import Section
from app.models.subnet import Subnet
from app.models.virt import VirtCluster, VirtualMachine, VMInterface
from app.services.permission import get_object_permission, visible_ids
from sqlalchemy import select

from tests.test_rbac_dns_objects import _user, auth

V1 = "/api/v1"


async def _add(s, *objs):
    s.add_all(objs)
    await s.commit()
    return objs[0] if len(objs) == 1 else objs


async def _grant(s, user, otype, oid, level="read"):
    await _add(s, Permission(principal_type="user", principal_id=user.id, object_type=otype, object_id=oid, level=level))


def _n(p: str) -> str:
    return f"{p}-{uuid.uuid4().hex[:8]}"


async def test_a_wide_subnet_does_not_pull_other_sections_into_its_customer(client, auth_headers, db_session) -> None:
    """建立一個把別人網段包住的子網路，別人的子網路不會因此變成自己單位的。"""
    u = await _user(db_session)
    mine, theirs = await _add(db_session, Section(name=_n("mine")), Section(name=_n("theirs")))
    cust = await _add(db_session, Customer(name=_n("cust")))
    hidden, sibling = await _add(db_session, Subnet(cidr="10.77.5.0/24", section_id=theirs.id), Subnet(cidr="10.77.6.0/24", section_id=mine.id))
    await _grant(db_session, u, "section", mine.id, "write")
    await _grant(db_session, u, "customer", cust.id, "write")
    r = await client.post(f"{V1}/subnets", headers=auth(u), json={
        "cidr": "10.77.0.0/16", "section_id": str(mine.id), "customer_id": str(cust.id), "allow_overlap": True})
    assert r.status_code == 201, r.text
    for x in (hidden, sibling):
        await db_session.refresh(x)
    assert hidden.customer_id is None
    assert str(hidden.master_subnet_id) == r.json()["id"]                 # 階層照 CIDR，只有歸屬不跟著走
    assert await get_object_permission(db_session, user=u, object_type="subnet", object_id=hidden.id) == "none"
    assert sibling.customer_id == cust.id                                 # 同一個區段的照舊繼承
    # 反過來：別的區段的上層有單位，新的子網路也不跟著
    await _add(db_session, Subnet(cidr="10.78.0.0/16", section_id=theirs.id, customer_id=cust.id))
    r = await client.post(f"{V1}/subnets", headers=auth(u), json={"cidr": "10.78.1.0/24", "section_id": str(mine.id), "allow_overlap": True})
    assert r.status_code == 201 and r.json()["customer_id"] is None


async def test_lists_agree_with_the_single_object_check_for_wildcard_grants(client, db_session) -> None:
    """「全部機櫃」「全部地點」「全部單位」的授權，不包含沒有掛在它們底下的東西。"""
    loc = await _add(db_session, Location(name=_n("loc")))
    cust = await _add(db_session, Customer(name=_n("c")))
    rack, loose_rack = await _add(db_session, Rack(name=_n("r"), location_id=loc.id, u_height=42), Rack(name=_n("r"), u_height=42))
    sec, csec = await _add(db_session, Section(name=_n("s")), Section(name=_n("s"), customer_id=cust.id))
    nets = await _add(db_session, Subnet(cidr="10.79.1.0/24", section_id=sec.id), Subnet(cidr="10.79.2.0/24", section_id=csec.id),
                      Subnet(cidr="10.79.3.0/24", section_id=sec.id, customer_id=cust.id))
    ips = await _add(db_session, *(IPAddress(ip=f"10.79.{i + 1}.9", subnet_id=n.id) for i, n in enumerate(nets)))
    devs = await _add(db_session, Device(name=_n("d"), type="server", rack_id=rack.id), Device(name=_n("d"), type="server", rack_id=loose_rack.id),
                      Device(name=_n("d"), type="server"), Device(name=_n("d"), type="server", customer_id=cust.id), Device(name=_n("d"), type="server", location_id=loc.id))
    things = {"device": devs, "subnet": nets, "ip": ips, "section": (sec, csec), "rack": (rack, loose_rack)}
    for kind in ("rack", "location", "customer", "section", "subnet"):
        u = await _user(db_session)
        await _grant(db_session, u, kind, None)
        for otype, objs in things.items():
            seen = await visible_ids(db_session, user=u, object_type=otype)
            for o in objs:
                one = await get_object_permission(db_session, user=u, object_type=otype, object_id=o.id) != "none"
                assert (seen is None or o.id in seen) == one, (kind, otype, getattr(o, "name", None) or str(getattr(o, "cidr", "")))
        if kind == "rack":
            r = (await client.get(f"{V1}/devices?limit=500", headers=auth(u))).json()
            names = {d["name"] for d in r["items"]}
            assert devs[0].name in names and devs[2].name not in names and devs[3].name not in names
            one = await client.get(f"{V1}/devices/{devs[3].id}", headers=auth(u))
            assert one.status_code in (403, 404)


async def test_a_device_group_does_not_show_addresses_or_racks_the_account_cannot_see(client, auth_headers, db_session) -> None:
    sec = await _add(db_session, Section(name=_n("s")))
    net = await _add(db_session, Subnet(cidr="10.80.0.0/24", section_id=sec.id))
    r1, r2 = await _add(db_session, Rack(name=_n("front"), u_height=42), Rack(name=_n("secret"), u_height=42))
    g = await _add(db_session, DeviceGroup(name=_n("ha"), kind="ha_active_passive"))
    a, b = await _add(db_session, Device(name=_n("fw-a"), type="firewall", rack_id=r1.id, u_position=1, u_size=1, group_id=g.id),
                      Device(name=_n("fw-b"), type="firewall", rack_id=r2.id, u_position=1, u_size=1, group_id=g.id))
    g.representative_id = b.id
    await _add(db_session, IPAddress(ip="10.80.0.1", subnet_id=net.id, device_id=b.id, device_group_id=g.id))
    u = await _user(db_session)
    await _grant(db_session, u, "rack", r1.id)
    got = (await client.get(f"{V1}/device-groups/{g.id}", headers=auth(u))).json()
    assert [m["name"] for m in got["members"]] == [a.name]
    assert got["shared_ips"] == [] and got["representative_id"] is None
    listed = next(x for x in (await client.get(f"{V1}/device-groups", headers=auth(u))).json()["items"] if x["id"] == str(g.id))
    assert listed["shared_ips"] == []
    d = (await client.get(f"{V1}/racks/{r1.id}/diagram", headers=auth(u)))
    assert d.status_code == 200 and r2.name not in d.text
    full = (await client.get(f"{V1}/device-groups/{g.id}", headers=auth_headers)).json()
    assert len(full["shared_ips"]) == 1 and len(full["members"]) == 2
    assert r2.name in (await client.get(f"{V1}/racks/{r1.id}/diagram", headers=auth_headers)).text
    await _grant(db_session, u, "subnet", net.id)
    assert len((await client.get(f"{V1}/device-groups/{g.id}", headers=auth(u))).json()["shared_ips"]) == 1
    # 看得到成員，看不到它放的機櫃：只列成員，不說在哪一座
    await _grant(db_session, u, "device", b.id)
    got = await client.get(f"{V1}/device-groups/{g.id}", headers=auth(u))
    assert {m["name"]: m["rack_name"] for m in got.json()["members"]} == {a.name: r1.name, b.name: None} and str(r2.id) not in got.text
    d = await client.get(f"{V1}/racks/{r1.id}/diagram", headers=auth(u))
    assert r2.name not in d.text and str(r2.id) not in d.text


async def test_an_address_is_not_matched_to_a_vm_of_another_customer(client, auth_headers, db_session) -> None:
    """兩個單位用同樣的網段：自己的 IP 不會帶出別的單位的虛擬機名稱與節點。"""
    ca, cb = await _add(db_session, Customer(name=_n("a")), Customer(name=_n("b")))
    cluster = await _add(db_session, VirtCluster(name=_n("pve-b"), type="proxmox", customer_id=cb.id))
    vm = await _add(db_session, VirtualMachine(name=_n("vm-b"), cluster_id=cluster.id, node="node-b"))
    await _add(db_session, VMInterface(vm_id=vm.id, name="net0", primary_ip="10.81.0.7"))
    sec = await _add(db_session, Section(name=_n("s")))
    na, nb, plain = await _add(db_session, Subnet(cidr="10.81.0.0/24", section_id=sec.id, customer_id=ca.id),
                               Subnet(cidr="10.81.0.0/25", section_id=sec.id, customer_id=cb.id), Subnet(cidr="10.81.0.0/26", section_id=sec.id))
    ia, ib, ip = await _add(db_session, *(IPAddress(ip="10.81.0.7", subnet_id=n.id) for n in (na, nb, plain)))
    u = await _user(db_session)
    await _grant(db_session, u, "section", sec.id)

    async def vm_of(i, h):
        return (await client.get(f"{V1}/addresses/{i.id}", headers=h)).json()["virt_vm"]
    assert await vm_of(ia, auth(u)) is None and await vm_of(ia, auth_headers) is None
    assert (await vm_of(ib, auth(u)))["vm"] == vm.name
    assert await vm_of(ip, auth(u)) is None                               # 沒有單位的子網路：看得到那個叢集才給
    assert (await vm_of(ip, auth_headers))["vm"] == vm.name
    await _grant(db_session, u, "virt_cluster", cluster.id)
    assert (await vm_of(ip, auth(u)))["vm"] == vm.name


async def test_infrastructure_read_does_not_open_hidden_subnets_in_the_topology(client, auth_headers, db_session) -> None:
    sec = await _add(db_session, Section(name=_n("s")))
    net = await _add(db_session, Subnet(cidr="10.82.0.0/24", section_id=sec.id, description="hidden net"))
    dev = await _add(db_session, Device(name=_n("sw"), type="switch"))
    await _add(db_session, IPAddress(ip="10.82.0.9", subnet_id=net.id, device_id=dev.id))
    u = await _user(db_session)
    await _grant(db_session, u, "infra", None)
    await _grant(db_session, u, "device", dev.id)
    t = await client.get(f"{V1}/topology", headers=auth(u))
    assert t.status_code == 200 and dev.name in t.text and "10.82.0" not in t.text
    assert "10.82.0.0/24" in (await client.get(f"{V1}/topology", headers=auth_headers)).text
    assert (await db_session.scalar(select(Subnet.id).where(Subnet.id == net.id))) is not None


async def test_all_firewalls_or_clusters_is_not_all_addresses_and_devices(client, db_session) -> None:
    """「全部防火牆」「全部叢集」的授權不包含 IPAM 裡對到的裝置與 IP；有全域資料的帳號照舊看得到。"""
    from app.models.mikrotik import MikroTikNeighbor, MikroTikRouter
    fw, vc, reader = [await _user(db_session) for _ in range(3)]
    await _grant(db_session, fw, "firewall", None)
    await _grant(db_session, vc, "virt_cluster", None)
    for t in ("firewall", "virt_cluster", "infra", "subnet", "device"):
        await _grant(db_session, reader, t, None)
    sec = await _add(db_session, Section(name=_n("sec")))
    sub = await _add(db_session, Subnet(cidr="10.79.0.0/24", section_id=sec.id))
    dev = await _add(db_session, Device(name=_n("core"), type="switch"))
    ip = await _add(db_session, IPAddress(subnet_id=sub.id, ip="10.79.0.9", mac="02:00:00:00:79:09", device_id=dev.id))
    r = await _add(db_session, MikroTikRouter(name=_n("mt"), api_url="https://10.79.0.1", api_username="x",
                                              api_password_enc=b"x", api_password_nonce=b"x"))
    await _add(db_session, MikroTikNeighbor(router_id=r.id, interface="ether1", address="10.79.0.9", mac="02:00:00:00:79:09", identity="sw"))
    cl = await _add(db_session, VirtCluster(name=_n("cl"), type="proxmox"))
    vm = await _add(db_session, VirtualMachine(cluster_id=cl.id, name=_n("vm"), status="running", primary_ip_id=ip.id))
    for who, other, names in ((fw, vc, False), (reader, reader, True)):
        row = (await client.get(f"{V1}/mikrotik/{r.id}/neighbors", headers=auth(who))).json()["items"][0]
        assert row["identity"] == "sw" and row["device_name"] == (dev.name if names else None) and bool(row["device_id"]) is names
        got = (await client.get(f"{V1}/virt/vms", headers=auth(other), params={"q": vm.name})).json()["items"][0]
        assert bool(got["primary_ip_id"]) is names and ("10.79.0.9" in got["ips_by_mac"]) is names and bool(got["ip_links"]) is names


async def test_maintenance_answers_only_for_objects_the_account_can_see(client, auth_headers, db_session) -> None:
    u = await _user(db_session)
    sec = await _add(db_session, Section(name=_n("sec")))
    mine, other = await _add(db_session, Subnet(cidr="10.80.1.0/24", section_id=sec.id), Subnet(cidr="10.80.2.0/24", section_id=sec.id))
    await _grant(db_session, u, "subnet", mine.id)
    for s in (mine, other):
        r = await client.post(f"{V1}/maintenance/quick", headers=auth_headers, json={
            "scope": {"scope_type": "subnet", "object_id": str(s.id)}, "minutes": 30})
        assert r.status_code == 201, r.text
    for s, n in ((mine, 1), (other, 0)):
        q = {"object_type": "subnet", "object_id": str(s.id)}
        assert len((await client.get(f"{V1}/maintenance/active", headers=auth(u), params=q)).json()) == n
        r = await client.post(f"{V1}/maintenance/preview", headers=auth(u), json=[{"scope_type": "subnet", "object_id": str(s.id)}])
        assert r.status_code == (200 if n else 403), r.text
    # 範圍設在看不到的物件上、剛好涵蓋到自己的裝置：知道在維護中，不知道是哪一個排程
    room = await _add(db_session, Location(name=_n("room")))
    dev = await _add(db_session, Device(name=_n("d"), type="server", location_id=room.id))
    v = await _user(db_session)
    await _grant(db_session, v, "device", dev.id)
    r = await client.post(f"{V1}/maintenance", headers=auth_headers, json={"title": "SECRET move", "schedule": {"type": "once",
        "starts_at": (datetime.now(UTC) - timedelta(minutes=5)).isoformat(), "ends_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat()},
        "scopes": [{"scope_type": "location", "object_id": str(room.id)}]})
    assert r.status_code == 201, r.text
    q = {"object_type": "device", "object_id": str(dev.id)}
    got = (await client.get(f"{V1}/maintenance/active", headers=auth(v), params=q)).json()
    assert [(x["id"], x["title"]) for x in got] == [(None, "")] and got[0]["until"]
    assert (await client.get(f"{V1}/maintenance/active", headers=auth_headers, params=q)).json()[0]["title"] == "SECRET move"
    r = await client.post(f"{V1}/maintenance/preview", headers=auth(u), json=[{"scope_type": "ip_range", "range": "10.80.0.0/16"}])
    assert r.status_code == 403
    r = await client.post(f"{V1}/maintenance/preview", headers=auth_headers, json=[{"scope_type": "ip_range", "range": "10.80.0.0/16"}])
    assert r.status_code == 200


async def test_audit_keeps_no_channel_secret_and_sso_changes_are_recorded(client, auth_headers, db_session) -> None:
    from app.models.audit import AuditLog
    r = await client.put(f"{V1}/system/notification-channels", headers=auth_headers, json={
        "telegram_token": "tg-SECRET-1", "slack_webhook": "https://hooks.example.com/SECRET-2", "webhook_url": "https://x.example.com/SECRET-3"})
    assert r.status_code == 200, r.text
    r = await client.put(f"{V1}/system/notification-channels", headers=auth_headers, json={"telegram_token": None})      # 清掉也要記
    assert r.status_code == 200, r.text
    r = await client.put(f"{V1}/auth/oidc/config", headers=auth_headers, json={
        "enabled": False, "issuer": "https://idp.example.com", "client_id": "c", "client_secret": "SECRET-4", "redirect_uri": "",
        "scope": "openid", "groups_claim": "groups", "username_claim": "sub", "admin_groups": [], "default_group_id": None})
    assert r.status_code == 200, r.text
    await db_session.rollback()                                           # 沒有 commit 的到這裡就不見了
    rows = (await db_session.execute(select(AuditLog).where(AuditLog.object_type == "system_setting"))).scalars().all()
    assert any("oidc" in (x.diff or {}) for x in rows)
    ch = [x.diff for x in rows if "notification_channels" in (x.diff or {})]
    assert sorted((x["secrets_changed"] for x in ch), key=len) == [["telegram_token"], ["slack_webhook", "telegram_token", "webhook_url"]]
    assert "SECRET" not in str([x.diff for x in rows])


async def test_ai_draft_from_a_wider_view_cannot_be_turned_into_tasks(client, auth_headers, db_session, monkeypatch) -> None:
    from app.models.change_impact import ImpactAIArtifact
    from tests import test_change_impact_api as ci
    monkeypatch.setattr(ci.jobs, "SPAWN_IN_BACKGROUND", False)
    await ci._enable(db_session)
    _sec, sub, ip = await ci._setup(db_session, customer=True)
    u = await _user(db_session)
    await _grant(db_session, u, "subnet", sub.id, "write")
    pid = (await ci._plan(client, auth(u), ip.id)).json()["id"]
    run_id = (await client.post(f"{V1}/change-plans/{pid}/runs", headers=auth(u))).json()["id"]
    art = await _add(db_session, ImpactAIArtifact(
        run_id=uuid.UUID(run_id), artifact_type="checklist", status="completed", prompt_version="1", language="en", scope_hash="0" * 64,
        output_json={"suggested_tasks": [{"phase": "before", "text": "hidden-name", "finding_ids": []}]}))
    r = await client.post(f"{V1}/change-plans/{pid}/tasks/from-ai", headers=auth(u), json={"artifact_id": str(art.id), "indices": [0]})
    assert r.status_code == 404 and "hidden-name" not in r.text, r.text


async def test_sso_settings_are_not_changed_without_an_audit_record(client, auth_headers, db_session, monkeypatch) -> None:
    from app.api.v1.endpoints import sso
    from app.services.system_config import get_oidc_config
    before = (await get_oidc_config(db_session)).issuer

    async def broken(*_a, **_k):  # type: ignore[no-untyped-def]
        raise RuntimeError("audit storage")
    monkeypatch.setattr(sso, "append_audit", broken)
    with pytest.raises(RuntimeError):
        await client.put(f"{V1}/auth/oidc/config", headers=auth_headers, json={
            "enabled": False, "issuer": "https://changed.example.com", "client_id": "c", "scope": "openid", "groups_claim": "groups",
            "username_claim": "sub", "admin_groups": []})
    await db_session.rollback()
    db_session.expire_all()
    assert (await get_oidc_config(db_session)).issuer == before
