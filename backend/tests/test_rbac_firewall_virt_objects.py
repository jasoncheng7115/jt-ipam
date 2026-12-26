"""防火牆（含路由器）可以逐台、虛擬化平台可以逐個叢集授權（使用者 2026-12-25）。

以前這些只有「全域資料」一個開關：要讓某人看一台防火牆，就得連別台、NAT、VPN、VLAN 一起給。
"""
from __future__ import annotations

import uuid

import pytest
from app.models.fortigate import FortiGateFirewall, FortiGatePolicy
from app.models.nat import NATTranslation
from app.models.permission import Permission
from app.models.pfsense import PfSenseFirewall
from app.models.physical import VPNTunnel
from app.models.pve_firewall import PVEFirewallGroup, PVEFirewallIPSet, PVEFirewallRule, PVEFirewallState
from app.models.virt import ProxmoxInstance, VirtCluster, VirtualMachine, VMInterface
from app.services import permission as perm
from sqlalchemy import select

from tests.sunshine_helpers import make_ip, make_user
from tests.test_rbac_dns_objects import _user, auth

pytestmark = pytest.mark.anyio
API = "/api/v1"


def _new(model, **kw):
    """補上沒有預設值的必填文字欄，測試只寫在意的欄位。"""
    for c in model.__table__.columns:
        if c.name in kw or c.nullable or c.default is not None or c.server_default is not None or c.primary_key:
            continue
        try:
            t = c.type.python_type
        except NotImplementedError:
            continue
        kw[c.name] = {str: "x", int: 1, bool: False, bytes: b"x", dict: {}, list: []}.get(t, "x")
    return model(**kw)


class World:
    fg1: FortiGateFirewall
    fg2: FortiGateFirewall
    pf: PfSenseFirewall
    c1: VirtCluster
    c2: VirtCluster


@pytest.fixture
async def world(db_session) -> World:
    w = World()
    w.fg1, w.fg2 = (_new(FortiGateFirewall, name=n, api_url=f"https://{n}.example") for n in ("rbacfg1", "rbacfg2"))
    w.pf = _new(PfSenseFirewall, name="rbacpf", api_url="https://rbacpf.example", rules=[{"descr": "r"}])
    w.c1, w.c2 = (VirtCluster(name=n, type=t) for n, t in (("rbacpve", "proxmox"), ("rbacesx", "vmware")))
    db_session.add_all([w.fg1, w.fg2, w.pf, w.c1, w.c2])
    await db_session.flush()
    w.ip = await make_ip(db_session)
    for i, fw in enumerate((w.fg1, w.fg2)):
        db_session.add(_new(FortiGatePolicy, firewall_id=fw.id, vdom="root", policyid=str(i + 1), name=f"pol-{fw.name}"))
    for name, origin in (("rbacnat1", f"fortigate:{w.fg1.id}"), ("rbacnat2", f"fortigate:{w.fg2.id}"),
                         ("rbacnat3", f"pfsense:{w.pf.id}"), ("rbacnat4", None)):
        db_session.add(NATTranslation(name=name, type="port_forward", dst_ip_id=w.ip.id, source_origin=origin, external_id=name))
    for name, origin in (("rbacvpn1", f"fortigate:{w.fg1.id}"), ("rbacvpn2", f"fortigate:{w.fg2.id}"), ("rbacvpn3", None)):
        db_session.add(VPNTunnel(name=name, type="ipsec_ikev2", source_origin=origin))
    w.vms = {}
    for vmid, cl in ((901, w.c1), (902, w.c2)):
        vm = w.vms[vmid] = VirtualMachine(cluster_id=cl.id, legacy_vmid=vmid, name=f"rbacvm{vmid}", status="running",
                                          primary_ip_id=w.ip.id)
        db_session.add(vm)
        await db_session.flush()
        db_session.add(VMInterface(vm_id=vm.id, name="net0", mac=f"02:00:00:00:09:0{vmid - 900}"))
    for cl, vmid in ((w.c1, 901), (w.c2, 902)):
        inst = _new(ProxmoxInstance, cluster_id=cl.id, api_url=f"https://{cl.name}.example:8006")
        db_session.add(inst)
        await db_session.flush()
        db_session.add_all([
            _new(PVEFirewallState, instance_id=inst.id, vmid=vmid, posture="open"),
            _new(PVEFirewallRule, instance_id=inst.id, scope="guest", vmid=vmid, pos=0, comment=f"rule{vmid}"),
            _new(PVEFirewallGroup, instance_id=inst.id, name=f"grp{vmid}"),
            _new(PVEFirewallIPSet, instance_id=inst.id, scope="cluster", name=f"set{vmid}")])
    await db_session.commit()
    return w


async def _get(client, user, path, code=200, **params):
    r = await client.get(f"{API}{path}", params=params, headers=auth(user))
    assert r.status_code == code, (path, r.status_code, r.text)
    return r.json()


async def test_firewall_grant_shows_only_that_firewall(client, db_session, world) -> None:
    u = await _user(db_session, ("firewall", world.fg1.id))
    got = await _get(client, u, "/fortigate")
    assert [f["name"] for f in got["items"]] == ["rbacfg1"] and got["total"] == 1
    assert [p["name"] for p in (await _get(client, u, f"/fortigate/{world.fg1.id}/policies"))["items"]] == ["pol-rbacfg1"]
    await _get(client, u, f"/fortigate/{world.fg2.id}/policies", 403)
    # 有別家的防火牆，這個帳號看不到：清單是空的而不是錯誤
    pf = await _get(client, u, "/pfsense")
    assert pf["items"] == [] and pf["total"] == 0
    await _get(client, u, f"/pfsense/{world.pf.id}/rules", 403)
    # 其他全域資料照樣看不到
    for path in ("/vlans", "/vrfs", "/virt/vms", "/virt/clusters", "/cables", "/circuits", "/librenms/devices", "/draytek/acs"):
        await _get(client, u, path, 403)


async def test_nat_and_vpn_follow_the_firewall(client, db_session, world) -> None:
    u = await _user(db_session, ("firewall", world.fg1.id))
    nat = await _get(client, u, "/nat")
    assert [n["name"] for n in nat["items"]] == ["rbacnat1"] and nat["total"] == 1
    # 規則寫的位址看得到（那是防火牆的資料），但沒有權限的 IP 記錄不給連結
    assert nat["items"][0]["dst_ip"] and nat["items"][0]["dst_ip_id"] is None
    vpn = await _get(client, u, "/vpn-tunnels")
    assert [t["name"] for t in vpn["items"]] == ["rbacvpn1"] and vpn["total"] == 1
    others = (await db_session.execute(select(NATTranslation.id).where(NATTranslation.name.in_(["rbacnat2", "rbacnat4"])))).scalars().all()
    for i in others:                       # 直接用編號也拿不到；不透露它存在
        await _get(client, u, f"/nat/{i}", 404)
    # 指定別台、或手動建立的：空的
    assert (await _get(client, u, "/nat", source_kind="fortigate", source_firewall_id=str(world.fg2.id)))["items"] == []
    assert (await _get(client, u, "/nat", source_kind="manual"))["items"] == []


async def test_nat_links_an_ip_the_user_can_see(client, db_session, world) -> None:
    u = await _user(db_session, ("firewall", world.fg1.id), ("subnet", world.ip.subnet_id))
    assert (await _get(client, u, "/nat"))["items"][0]["dst_ip_id"] == str(world.ip.id)


async def test_all_firewalls_but_no_other_global_data(client, db_session, world) -> None:
    u = await _user(db_session, ("firewall", None))
    assert not await perm.has_global_read(db_session, u)
    assert {f["name"] for f in (await _get(client, u, "/fortigate"))["items"]} >= {"rbacfg1", "rbacfg2"}
    assert {"rbacnat1", "rbacnat2", "rbacnat3"} <= {n["name"] for n in (await _get(client, u, "/nat"))["items"]}
    # 手動建立的 NAT 與 VPN 不屬於任何防火牆：全域資料才看得到
    assert "rbacnat4" not in {n["name"] for n in (await _get(client, u, "/nat"))["items"]}
    assert "rbacvpn3" not in {n["name"] for n in (await _get(client, u, "/vpn-tunnels"))["items"]}
    await _get(client, u, "/virt/vms", 403)
    await _get(client, u, "/vlans", 403)


async def test_cluster_grant_shows_only_that_cluster(client, db_session, world) -> None:
    u = await _user(db_session, ("virt_cluster", world.c1.id))
    assert [c["name"] for c in (await _get(client, u, "/virt/clusters"))["items"]] == ["rbacpve"]
    vms = await _get(client, u, "/virt/vms")
    assert [v["name"] for v in vms["items"]] == ["rbacvm901"] and vms["total"] == 1
    # 位址來自 IPAM 而不是平台回報的：看不到那筆 IP 就不帶
    assert vms["items"][0]["ips_by_mac"] == [] and vms["items"][0]["ip_links"] == {}
    assert vms["items"][0]["primary_ip_id"] is None
    assert (await _get(client, u, "/virt/vms", cluster_id=str(world.c2.id)))["items"] == []
    assert len(await _get(client, u, f"/virt/vms/{world.vms[901].id}/interfaces")) == 1
    await _get(client, u, f"/virt/vms/{world.vms[902].id}/interfaces", 404)
    fw = await _get(client, u, "/virt/pve-firewall")
    assert {s["vmid"] for s in fw["states"]} == {901} and {r["vmid"] for r in fw["rules"]} == {901}
    assert [g["name"] for g in fw["groups"]] == ["grp901"] and [s["name"] for s in fw["ipsets"]] == ["set901"]
    assert sum(fw["posture_counts"].values()) == 1
    for path in ("/nat", "/fortigate", "/vpn-tunnels", "/vlans"):
        await _get(client, u, path, 403)


async def test_global_data_still_covers_everything(client, db_session, world) -> None:
    u = await _user(db_session, ("infra", None))
    assert {"rbacnat1", "rbacnat2", "rbacnat3", "rbacnat4"} <= {n["name"] for n in (await _get(client, u, "/nat"))["items"]}
    assert {"rbacvm901", "rbacvm902"} <= {v["name"] for v in (await _get(client, u, "/virt/vms"))["items"]}
    assert (await _get(client, u, "/nat"))["items"][0]["dst_ip_id"] == str(world.ip.id)   # 行為不變
    assert await perm.firewall_scope(db_session, u) is None and await perm.virt_scope(db_session, u) is None


async def test_no_grant_still_gets_403(client, db_session, world) -> None:
    u = await _user(db_session, ("subnet", None))
    for path in ("/nat", "/fortigate", "/pfsense", "/sophos", "/paloalto", "/mikrotik", "/vyos", "/openwrt", "/draytek",
                 "/vpn-tunnels", "/virt/vms", "/virt/clusters", "/virt/pve-firewall"):
        await _get(client, u, path, 403)


async def test_grants_do_not_open_settings(client, db_session, world) -> None:
    u = await _user(db_session, ("firewall", world.fg1.id), ("virt_cluster", world.c1.id))
    h = auth(u)
    assert (await client.delete(f"{API}/fortigate/{world.fg1.id}", headers=h)).status_code == 403
    assert (await client.post(f"{API}/fortigate/{world.fg1.id}/sync", headers=h)).status_code == 403
    assert (await client.get(f"{API}/virt/proxmox", headers=h)).status_code == 403
    assert (await client.delete(f"{API}/virt/clusters/{world.c1.id}", headers=h)).status_code == 403


async def test_search_follows_the_grants(client, db_session, world) -> None:
    async def hits(u):
        r = await client.get(f"{API}/search", params={"q": "rbac"}, headers=auth(u))
        assert r.status_code == 200, r.text
        return {(x["type"], x["label"]) for x in r.json()["results"]}
    fw = await hits(await _user(db_session, ("firewall", world.fg1.id)))
    assert not [x for x in fw if any(s in x[1] for s in ("rbacfg2", "rbacnat2", "rbacnat3", "rbacnat4", "rbacvpn2", "rbacvpn3", "rbacvm"))], fw
    assert [x for x in fw if "rbacnat1" in x[1]], fw
    vm = await hits(await _user(db_session, ("virt_cluster", world.c1.id)))
    assert not [x for x in vm if "rbacvm902" in x[1] or "rbacnat" in x[1] or "rbacfg" in x[1]], vm


async def test_mcp_tools_follow_the_grants(db_session, world) -> None:
    from app.mcp import tools
    u = await _user(db_session, ("firewall", world.fg1.id))
    v = await _user(db_session, ("virt_cluster", world.c1.id))
    none = await _user(db_session, ("subnet", None))
    for name in tools.FIREWALL_SCOPED_TOOLS:
        assert await tools.authorize_tool(db_session, user=u, name=name) is None, name
        assert await tools.authorize_tool(db_session, user=v, name=name), name
        assert await tools.authorize_tool(db_session, user=none, name=name), name
    assert await tools.authorize_tool(db_session, user=v, name="list_vms") is None
    assert await tools.authorize_tool(db_session, user=u, name="list_vms")
    assert await tools.authorize_tool(db_session, user=u, name="check_ip_exposure")     # 跨全部防火牆，仍是全域資料
    fws = await tools.list_firewalls(db_session, user=u)
    assert [f["name"] for f in fws["firewalls"]] == ["rbacfg1"] and "rbacfg2" not in str(fws)
    pol = await tools.list_fortigate_policies(db_session, user=u)
    assert {p["firewall"] for p in pol["policies"]} == {"rbacfg1"}
    assert (await tools.list_fortigate_policies(db_session, user=u, firewall_name="rbacfg2"))["policies"] == []
    assert {n["name"] for n in (await tools.list_nat(db_session, user=u))["nat_rules"]} == {"rbacnat1"}
    assert {t["name"] for t in (await tools.list_vpn_tunnels(db_session, user=u))["vpn_tunnels"]} == {"rbacvpn1"}
    assert {m["name"] for m in (await tools.list_vms(db_session, user=v))["vms"]} == {"rbacvm901"}


async def test_every_firewall_tool_is_scoped(db_session, world) -> None:
    """防火牆類的工具都要依授權過濾：漏一支，只看得到一台的人就能從 AI 對話問出別台。"""
    import inspect

    from app.mcp import tools
    for name in tools.FIREWALL_SCOPED_TOOLS:
        src = inspect.getsource(tools.TOOLS[name]["fn"])
        assert any(s in src for s in ("firewall_scope(", "firewall_data_scope(", "_only_firewalls(")), name


async def test_me_and_presence_follow_the_grants(client, db_session, world) -> None:
    u = await _user(db_session, ("firewall", world.fg1.id), ("virt_cluster", world.c1.id))
    me = await _get(client, u, "/auth/me")
    assert me["visible_types"] == ["firewall", "virt_cluster"] and not me["has_global_read"] and me["create_types"] == []
    p = await _get(client, u, "/system/integration-presence")
    # 看不到的整合不透露這個站台有沒有
    assert p["fortigate"] and p["proxmox"] and not p["pfsense"] and not p["esxi"] and not p.get("wazuh") and not p.get("graylog")


async def test_grant_choices_and_rules(client, auth_headers, db_session, world) -> None:
    r = await client.get(f"{API}/system/permissions/firewalls", headers=auth_headers)
    assert r.status_code == 200, r.text
    got = {i["id"]: (i["name"], i["vendor"]) for i in r.json()["items"]}
    assert got[str(world.fg1.id)] == ("rbacfg1", "FortiGate") and got[str(world.pf.id)] == ("rbacpf", "pfSense")
    u = await _user(db_session)
    assert (await client.get(f"{API}/system/permissions/firewalls", headers=auth(u))).status_code == 403
    async def post(otype, oid, level="read"):
        return await client.post(f"{API}/system/permissions", headers=auth_headers, json={
            "object_type": otype, "object_id": oid and str(oid), "principal_type": "user", "principal_id": str(u.id), "level": level})
    assert (await post("firewall", world.fg1.id)).status_code == 200
    assert (await post("virt_cluster", None)).status_code == 200
    assert (await post("firewall", world.fg1.id, "write")).status_code == 422


async def test_deleting_an_integration_removes_its_grants(client, auth_headers, db_session, world) -> None:
    await _user(db_session, ("firewall", world.fg1.id), ("firewall", world.fg2.id), ("virt_cluster", world.c1.id), ("virt_cluster", world.c2.id))
    assert (await client.delete(f"{API}/fortigate/{world.fg1.id}", headers=auth_headers)).status_code == 204
    assert (await client.delete(f"{API}/virt/clusters/{world.c1.id}", headers=auth_headers)).status_code == 204
    left = (await db_session.execute(select(Permission.object_id).where(
        Permission.object_type.in_(["firewall", "virt_cluster"])))).scalars().all()
    assert set(left) == {world.fg2.id, world.c2.id}


async def test_every_firewall_kind_can_be_granted() -> None:
    """新增防火牆整合時要跟著能授權：NAT 來源登記、MCP 清單與刪除時清授權用的是同一份。"""
    from app.mcp.tools import _firewall_vendor_models
    from app.services.nat_sources import SOURCES, _model
    assert {k for k, _ in _firewall_vendor_models()} == set(SOURCES)
    assert {_model(k) for k in SOURCES} == {m for _, m in _firewall_vendor_models()}


async def test_unknown_ids_are_not_visible(db_session, world) -> None:
    u = await _user(db_session, ("firewall", uuid.uuid4()))
    assert world.fg1.id not in (await perm.firewall_scope(db_session, u) or set())
