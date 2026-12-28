"""裝置的遠端管理介面（0279）：人填的位址、IP 記錄對到的 iDRAC／iLO／IPMI／vPro，連結只收 http／https。"""
from __future__ import annotations

import uuid

import pytest
from app.core.security import hash_password
from app.models.address import IPAddress
from app.models.device import Device
from app.models.physical import DevicePort
from app.models.section import Section
from app.models.subnet import Subnet
from app.models.user import User
from app.services.auth import issue_access_token
from app.services.mgmt_link import is_bmc_name, kind_of, parse


@pytest.mark.parametrize(("value", "url"), [
    ("198.51.100.7", "https://198.51.100.7/"), ("idrac-7XK2Q12", "https://idrac-7XK2Q12/"),
    ("https://ilo.example.com:8443/ui?x=1", "https://ilo.example.com:8443/ui?x=1"),
    ("http://198.51.100.7", "http://198.51.100.7/"), ("198.51.100.7:16992", "http://198.51.100.7:16992/"),
    ("2001:db8::7", "https://[2001:db8::7]/"), ("[2001:db8::7]:8443", "https://[2001:db8::7]:8443/"),
])
def test_parse(value: str, url: str) -> None:
    assert parse(value)[0] == url


@pytest.mark.parametrize("bad", [
    "javascript:alert(1)", "javascript://x/%0aalert(1)", "data:text/html,x", "ftp://198.51.100.7", "https://", "//",
    "https://admin:secret@198.51.100.7/", "a b", "198.51.100.7:99999", 'x"onclick=1', "file:///etc/passwd", "//evil/<x>",
])
def test_only_web_addresses(bad: str) -> None:
    with pytest.raises(ValueError, match=r"invalid address|[Pp]ort|IP"):
        parse(bad)


def test_names_and_kinds() -> None:
    for n in ("idrac-7XK2Q12", "ILOCZ2345678AB", "srv01-ipmi", "esx01.bmc.example.com", "ws7-vpro"):
        assert is_bmc_name(n), n
    for n in ("bmcsoft", "ilona-laptop", "ilonalaptop", "erp", "", None):
        assert not is_bmc_name(n), n
    assert [kind_of("idrac-7XK2Q12"), kind_of("ILOCZ2345678AB")] == ["idrac", "ilo"]
    assert kind_of("198.51.100.7", vendor="Dell", dev_type="server") == "idrac"
    assert kind_of("198.51.100.7", vendor="HPE", dev_type="server") == "ilo"
    assert kind_of("198.51.100.7", vendor="Supermicro", dev_type="server") == "ipmi"
    # 桌機、交換器不能只憑廠牌就說是 iDRAC／iLO
    assert kind_of("198.51.100.7", vendor="Dell", dev_type="workstation") == "other"
    assert kind_of("198.51.100.7", port=16993) == "amt"


async def _net(db, cidr: str = "198.51.100.0/24") -> Subnet:  # type: ignore[no-untyped-def]
    sec = Section(name=f"sec-{uuid.uuid4().hex[:6]}")
    db.add(sec)
    await db.flush()
    sub = Subnet(section_id=sec.id, cidr=cidr)
    db.add(sub)
    await db.flush()
    return sub


async def test_manual_address_needs_no_ip_record(client, auth_headers) -> None:
    """IPMI 常在 jt-ipam 連不到、也沒登錄的網段：填了就有連結。"""
    r = await client.post("/api/v1/devices", headers=auth_headers, json={
        "name": "esx01", "type": "server", "vendor": "Dell", "mgmt_address": " 203.0.113.9 "})
    assert r.status_code == 201, r.text
    url = f"/api/v1/devices/{r.json()['id']}"
    d = (await client.get(url, headers=auth_headers)).json()
    assert d["mgmt_address"] == "203.0.113.9"
    assert [(x["url"], x["kind"], x["source"]) for x in d["mgmt_links"]] == [("https://203.0.113.9/", "idrac", "manual")]
    assert (await client.patch(url, headers=auth_headers, json={"mgmt_address": "javascript:alert(1)"})).status_code == 422
    assert (await client.patch(url, headers=auth_headers, json={"name": "esx02"})).json()["mgmt_address"] == "203.0.113.9"
    assert (await client.patch(url, headers=auth_headers, json={"mgmt_address": ""})).json()["mgmt_address"] is None
    assert (await client.get(url, headers=auth_headers)).json()["mgmt_links"] == []


async def test_found_from_ip_records(client, auth_headers, db_session) -> None:
    sub = await _net(db_session)
    dev = Device(name="esx01", type="server", vendor="HPE", serial="CZ2345678A", mgmt_address="198.51.100.21")
    db_session.add(dev)
    await db_session.flush()
    db_session.add(DevicePort(device_id=dev.id, name="iLO", mac_address="02:00:00:00:00:24"))
    db_session.add_all([
        IPAddress(subnet_id=sub.id, ip="198.51.100.20", hostname="esx01", device_id=dev.id),              # 作業系統：不是
        IPAddress(subnet_id=sub.id, ip="198.51.100.21", hostname="esx01-ilo", device_id=dev.id),          # 與人填的相同：不重複
        IPAddress(subnet_id=sub.id, ip="198.51.100.22", hostname="ILOCZ2345678A.example.com"),            # 出廠名稱帶序號
        IPAddress(subnet_id=sub.id, ip="198.51.100.23", hostname="ipmi-esx01"),                           # 裝置名稱＋ipmi
        IPAddress(subnet_id=sub.id, ip="198.51.100.24", mac="02:00:00:00:00:24"),                         # iLO 埠的 MAC
        IPAddress(subnet_id=sub.id, ip="198.51.100.25", hostname="esx011-ilo"),                           # 別台
        IPAddress(subnet_id=sub.id, ip="198.51.100.26", hostname="esx01-vpro"),
    ])
    await db_session.commit()
    got = (await client.get(f"/api/v1/devices/{dev.id}", headers=auth_headers)).json()["mgmt_links"]
    assert [(x["text"], x["source"], x["kind"]) for x in got] == [
        ("198.51.100.21", "manual", "ilo"), ("198.51.100.22", "ip", "ilo"), ("198.51.100.23", "ip", "ipmi"),
        ("198.51.100.24", "ip", "ilo"), ("198.51.100.26", "ip", "amt")]
    assert got[-1]["url"] == "http://198.51.100.26:16992/"


async def test_ips_the_user_cannot_see_are_left_out(client, db_session) -> None:
    from app.models.permission import Permission
    a, b = await _net(db_session), await _net(db_session, "203.0.113.0/24")
    dev = Device(name="srv7", type="server")
    db_session.add(dev)
    await db_session.flush()
    db_session.add_all([IPAddress(subnet_id=a.id, ip="198.51.100.30", hostname="srv7-ipmi", device_id=dev.id),
                        IPAddress(subnet_id=b.id, ip="203.0.113.30", hostname="srv7-bmc", device_id=dev.id)])
    u = User(username=f"u-{uuid.uuid4().hex[:6]}", email=f"{uuid.uuid4().hex[:6]}@example.com", is_admin=False,
             is_active=True, password_hash=hash_password("Test-pass-1234"))
    db_session.add(u)
    await db_session.flush()
    for t, oid in (("device", dev.id), ("subnet", a.id)):
        db_session.add(Permission(principal_type="user", principal_id=u.id, object_type=t, object_id=oid, level="read"))
    await db_session.commit()
    r = await client.get(f"/api/v1/devices/{dev.id}", headers={"Authorization": f"Bearer {issue_access_token(u)}"})
    assert [x["text"] for x in r.json()["mgmt_links"]] == ["198.51.100.30"]


async def test_import_and_ai_tool(db_session, admin_user) -> None:
    from app.mcp.tools import get_device
    from app.services.device_import import import_devices
    from sqlalchemy import select
    out = await import_devices(db_session, [["名稱", "遠端管理位址"], ["imp-1", "203.0.113.9"], ["imp-2", "ftp://x"]],
                               dry_run=False)
    assert [r.action for r in out.rows] == ["create", "error"]
    d = (await db_session.execute(select(Device).where(Device.name == "imp-1"))).scalar_one()
    assert (await get_device(db_session, user=admin_user, device_id=str(d.id)))["mgmt_address"] == "203.0.113.9"


async def test_change_impact_lists_it(db_session, admin_user) -> None:
    """管理介面改址：寫著舊位址的裝置要列出來；同段字開頭的別的位址不算。"""
    from app.services.change_impact.config import DEFAULTS
    from app.services.change_impact.engine import analyze
    sub = await _net(db_session)
    ip = IPAddress(subnet_id=sub.id, ip="198.51.100.2", state="active", hostname="bmc")
    db_session.add_all([ip, Device(name="hit", mgmt_address="https://198.51.100.2:8443/"),
                        Device(name="miss", mgmt_address="198.51.100.20")])
    await db_session.commit()
    res = await analyze(db_session, user=admin_user, scenario_type="ip_renumber", target_type="ip_address",
                        target_id=ip.id, parameters={"new_ip": "198.51.100.80"}, cfg={**DEFAULTS, "enabled": True})
    assert [f.subject_label for f in res.findings if f.rule_id == "config.device_mgmt_address"] == ["hit"]
