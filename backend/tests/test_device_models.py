"""站台的裝置型號：查詢、選用、套用到裝置、替既有裝置找型號、權限。"""
from __future__ import annotations

import uuid

import pytest
from app.core.config import get_settings
from app.models.device import Device
from app.models.device_model import DeviceLibraryEntry
from app.models.location import Rack
from app.models.permission import Permission
from app.models.physical import DevicePort, DevicePowerPort
from app.services import device_library as lib
from app.services import device_models as svc
from app.services.device_bays import parse as parse_bays
from sqlalchemy import select

from tests.test_rbac_dns_objects import _user, auth

pytestmark = pytest.mark.anyio
API = "/api/v1/device-models"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


def _entry(maker: str, model: str, part: str | None = None, u: float = 1, **data):
    e = {"slug": lib.norm(maker) + "-" + lib.norm(model), "manufacturer": maker, "model": model, "part_number": part, "u_height": u,
         "data": {"ports": [], "power": [], "outlets": [], **data}}
    return DeviceLibraryEntry(**lib._row(e, path=f"device-types/{model}", sha="0" * 40))


@pytest.fixture
async def library(db_session):
    db_session.add_all([
        _entry("Cisco", "Catalyst 9300-48P", "C9300-48P", weight_kg=7.8,
               ports=[{"name": f"GigabitEthernet1/0/{i}", "type": "network"} for i in (1, 2)] + [{"name": "Console", "type": "console"}],
               power=[{"name": "PS-A", "max_w": 715}, {"name": "PS-B", "max_w": 715}]),
        _entry("Cisco", "Catalyst 9300-48P-A", "C9300-48P-A"),
        _entry("Dell", "PowerEdge R450", None), _entry("Dell", "PowerEdge R750", None, 2),
        _entry("Synology", "DS918+", "DS918+", 0), _entry("TP-Link", "HS300", "HS300", 0),
        _entry("Supermicro", "SYS-E300-8D", "SYS-E300-8D"), _entry("Acme", "PDU", "ZERO-U1", 0),
        _entry("Panduit", "Panel", "CP24", ports=[{"name": "1", "type": "front", "rear": "1"}, {"name": "1", "type": "rear"}]),
    ])
    await db_session.commit()


async def _dev(s, **kw) -> Device:
    d = Device(**{"name": f"d-{uuid.uuid4().hex[:8]}", "type": "other", **kw})
    s.add(d)
    await s.commit()
    return d


async def _use(client, headers, slug: str) -> dict:
    r = await client.post(f"{API}/from-library", headers=headers, json={"slug": slug})
    assert r.status_code == 200, r.text
    return r.json()


async def test_search_finds_by_any_part_and_puts_the_exact_one_first(client, auth_headers, library) -> None:
    async def q(s: str) -> list[str]:
        return [x["model"] for x in (await client.get(f"{API}/library", headers=auth_headers, params={"q": s})).json()["items"]]
    assert (await q("c9300-48p"))[0] == "Catalyst 9300-48P"
    assert await q("cisco 9300 48p-a") == ["Catalyst 9300-48P-A"]
    assert await q("r450") == ["PowerEdge R450"]
    assert await q("%") == [] and await q("nothing here") == []


async def test_browsing_needs_no_search_text(client, auth_headers, library) -> None:
    """使用者 2026-12-26：「也要可以瀏覽 不要先搜尋才有」。"""
    async def get(**params) -> dict:
        r = await client.get(f"{API}/library", headers=auth_headers, params=params)
        assert r.status_code == 200, r.text
        return r.json()
    # 不打字：照廠牌、型號排，分頁走完剛好每筆一次
    seen: list[str] = []
    for page in (1, 2, 3):
        r = await get(limit=4, page=page)
        assert r["total"] == 9
        seen += [f"{x['manufacturer']} {x['model']}" for x in r["items"]]
    assert len(seen) == 9 and len(set(seen)) == 9 and seen == sorted(seen, key=str.lower)
    # 廠牌、高度、關鍵字可以疊加
    assert [x["model"] for x in (await get(manufacturer="Dell"))["items"]] == ["PowerEdge R450", "PowerEdge R750"]
    r = await get(manufacturer="Dell", u_height=2)
    assert [x["model"] for x in r["items"]] == ["PowerEdge R750"] and r["total"] == 1
    assert {x["model"] for x in (await get(u_height=0))["items"]} == {"DS918+", "HS300", "PDU"}
    assert (await get(q="r750", manufacturer="Cisco"))["total"] == 0
    assert (await get(q="9300", limit=1))["total"] == 2


async def test_browsing_can_be_sorted_by_any_column(client, auth_headers, library) -> None:
    async def names(**q):
        return [i["model"] for i in (await client.get(f"{API}/library", headers=auth_headers, params=q)).json()["items"]]
    assert (await names(sort="ports", desc=True))[0] == "Catalyst 9300-48P"
    assert (await names(sort="u_height", desc=True))[0] == "PowerEdge R750"
    down = await names(sort="model", desc=True)
    assert down == sorted(down, key=str.lower, reverse=True) and len(down) == 9
    assert await names(q="catalyst", sort="model", desc=True) == ["Catalyst 9300-48P-A", "Catalyst 9300-48P"]
    assert (await client.get(f"{API}/library", headers=auth_headers, params={"sort": "data"})).status_code == 422


async def test_browsing_marks_what_the_site_already_has(client, auth_headers, library) -> None:
    m = await _use(client, auth_headers, "dell-poweredger450")
    items = (await client.get(f"{API}/library", headers=auth_headers, params={"manufacturer": "Dell"})).json()["items"]
    assert {x["model"]: x["model_id"] for x in items} == {"PowerEdge R450": m["id"], "PowerEdge R750": None}
    makers = (await client.get(f"{API}/library/manufacturers", headers=auth_headers)).json()["items"]
    assert [(x["name"], x["models"], x["in_use"]) for x in makers] == [
        ("Acme", 1, False), ("Cisco", 2, False), ("Dell", 2, True), ("Panduit", 1, False),
        ("Supermicro", 1, False), ("Synology", 1, False), ("TP-Link", 1, False)]
    assert (await client.get(f"{API}/library/manufacturers")).status_code == 401


async def test_aruba_has_an_entry_of_its_own(client, auth_headers, library, db_session) -> None:
    """型號庫把 Aruba 歸在 HPE：廠牌清單上兩邊都找得到。"""
    from app.models.device_model import DeviceLibraryEntry
    for slug, model in (("hpe-aruba-6100-24g", "Aruba 6100 24G"), ("hpe-proliant-dl20", "ProLiant DL20")):
        db_session.add(DeviceLibraryEntry(slug=slug, path=f"x/{slug}", blob_sha="0" * 40, manufacturer="HPE", model=model, u_height=1, data={}, search=slug.replace("-", "")))
    await db_session.commit()
    makers = {x["name"]: x for x in (await client.get(f"{API}/library/manufacturers", headers=auth_headers)).json()["items"]}
    assert (makers["Aruba"]["models"], makers["Aruba"]["in_use"], makers["HPE"]["models"]) == (1, False, 2)
    r = (await client.get(f"{API}/library", headers=auth_headers, params={"manufacturer": "Aruba"})).json()
    assert [x["model"] for x in r["items"]] == ["Aruba 6100 24G"]


async def test_choosing_twice_gives_the_same_model(client, auth_headers, library) -> None:
    a, b = [await _use(client, auth_headers, "cisco-catalyst930048p") for _ in range(2)]
    assert a["id"] == b["id"] and a["weight_kg"] == 7.8 and len(a["components"]["ports"]) == 3
    r = await client.post(f"{API}/from-library", headers=auth_headers, json={"slug": "nope"})
    assert r.status_code == 404 and r.json()["detail"]["code"] == "device_model_not_in_library"


async def test_apply_fills_what_is_empty_and_never_overwrites(client, auth_headers, library, db_session) -> None:
    m = await _use(client, auth_headers, "cisco-catalyst930048p")
    d = await _dev(db_session, vendor="iosxe", u_size=2)
    url = f"/api/v1/devices/{d.id}/apply-model"
    plan = (await client.post(url, headers=auth_headers, json={"device_model_id": m["id"], "dry_run": True})).json()
    assert plan["fields"] == {"model": [None, "Catalyst 9300-48P"]} and plan["u_differs"] == [2, 1]
    assert len(plan["ports"]) == 3 and plan["power"] == ["PS-A", "PS-B"]
    assert not (await db_session.execute(select(DevicePort).where(DevicePort.device_id == d.id))).first()   # 預覽不寫入

    assert (await client.post(url, headers=auth_headers, json={"device_model_id": m["id"]})).json() == plan
    await db_session.refresh(d)
    assert (d.vendor, d.model, d.u_size, str(d.device_model_id)) == ("iosxe", "Catalyst 9300-48P", 2, m["id"])
    psu = (await db_session.execute(select(DevicePowerPort).where(DevicePowerPort.device_id == d.id))).scalars().all()
    assert {(p.name, p.max_watts) for p in psu} == {("PS-A", 715), ("PS-B", 715)}
    # 再套一次：什麼都不會重複；明講要改才改
    again = (await client.post(url, headers=auth_headers, json={"device_model_id": m["id"], "set_u": True, "set_names": True})).json()
    assert again["ports"] == [] and again["power"] == []
    assert again["fields"] == {"u_size": [2, 1], "vendor": ["iosxe", "Cisco"]}


async def test_ports_read_from_the_network_are_not_doubled(client, auth_headers, library, db_session) -> None:
    m = await _use(client, auth_headers, "cisco-catalyst930048p")
    d = await _dev(db_session)
    db_session.add(DevicePort(device_id=d.id, name="Gi1/0/1", type="network", source_origin="librenms:x"))
    await db_session.commit()
    plan = (await client.post(f"/api/v1/devices/{d.id}/apply-model", headers=auth_headers, json={"device_model_id": m["id"]})).json()
    assert plan["ports"] == ["Console"] and plan["network_ports_skipped"]


async def test_patch_panel_ports_are_paired(client, auth_headers, library, db_session) -> None:
    m = await _use(client, auth_headers, "panduit-panel")
    d = await _dev(db_session)
    await client.post(f"/api/v1/devices/{d.id}/apply-model", headers=auth_headers, json={"device_model_id": m["id"]})
    ports = {p.name: p for p in (await db_session.execute(select(DevicePort).where(DevicePort.device_id == d.id))).scalars()}
    assert ports["1"].type == "front" and ports["1 (rear)"].type == "rear"
    assert ports["1"].peer_port_id == ports["1 (rear)"].id and ports["1 (rear)"].peer_port_id == ports["1"].id


async def test_new_size_that_does_not_fit_is_refused_and_nothing_changes(client, auth_headers, library, db_session) -> None:
    m = await _use(client, auth_headers, "dell-poweredger750")
    rack = Rack(name="r", u_height=10)
    db_session.add(rack)
    await db_session.commit()
    d = await _dev(db_session, rack_id=rack.id, u_position=1, u_size=1)
    await _dev(db_session, rack_id=rack.id, u_position=2, u_size=1, name="above")
    r = await client.post(f"/api/v1/devices/{d.id}/apply-model", headers=auth_headers, json={"device_model_id": m["id"], "set_u": True})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "rack_overlap"
    await db_session.refresh(d)
    assert d.u_size == 1 and d.device_model_id is None


@pytest.mark.parametrize(("vendor", "model", "slug", "match"), [
    ("Cisco", "C9300-48P", "cisco-catalyst930048p", "exact"),
    ("iosxe", "C9300-48P", "cisco-catalyst930048p", "exact"),
    ("Dell", "R450", "dell-poweredger450", "similar"), ("Dell Inc.", "PowerEdge R450", "dell-poweredger450", "exact"),
    ("dsm", "DS918+", "synology-ds918", "exact"), ("tplink", "TP-Link HS300", "tplink-hs300", "exact"),
    ("proxmox", "Supermicro SYS-E300-8D", "supermicro-syse3008d", "exact"),
    ("Panduit", "CP24", "panduit-panel", "exact"), ("Cisco", "C9300-48P Rev. A1", "cisco-catalyst930048p", "exact"),
    ("proxmox", "Generic x86 64-bit", None, None), ("QEMU", "Standard PC (i440FX + PIIX, 1996)", None, None),
    ("opnsense", "amd64", None, None), ("linux", "R450", None, None), ("Cisco", "C9300", None, None), ("Synology", "DS9", None, None)])
async def test_matching_existing_devices(client, auth_headers, library, db_session, vendor, model, slug, match) -> None:
    await _dev(db_session, vendor=vendor, model=model)
    items = (await client.get(f"{API}/suggestions", headers=auth_headers)).json()["items"]
    assert [(i["slug"], i["match"]) for i in items] == ([(slug, match)] if slug else [])


async def test_detecting_a_model_from_what_integrations_report(client, auth_headers, library, db_session) -> None:
    from app.models.address import IPAddress
    from app.models.librenms import LibreNMSDevice, LibreNMSInstance
    from app.models.section import Section
    from app.models.snmp import SnmpCredential, SnmpTarget
    from app.models.subnet import Subnet
    from app.services import snmp as snmp_svc
    d = await _dev(db_session)

    async def detect(h=auth_headers, **q):
        r = await client.get(f"{API}/detect", headers=h, params=q)
        return r.json() if r.status_code == 200 else r.status_code
    assert await detect(device_id=d.id) == {"items": [], "seen": []}
    typed = await detect(vendor="Dell", model="R450")
    assert [(i["entry"]["slug"], i["source"], i["match"]) for i in typed["items"]] == [("dell-poweredger450", "typed", "similar")]

    inst = LibreNMSInstance(name="l", api_url="https://l.example", api_token_enc=b"x", api_token_nonce=b"x")
    db_session.add(inst)
    await db_session.flush()
    db_session.add(LibreNMSDevice(instance_id=inst.id, legacy_device_id=1, os="dsm", hardware="DS918+", jt_ipam_device_id=d.id))
    sec = Section(name=f"s-{uuid.uuid4().hex[:6]}")
    db_session.add(sec)
    await db_session.flush()
    net = Subnet(section_id=sec.id, cidr="10.99.7.0/24")
    db_session.add(net)
    await db_session.flush()
    ip = IPAddress(subnet_id=net.id, ip="10.99.7.5", ocs_hw={"system": {"vendor": "Dell Inc.", "model": "PowerEdge R750"}, "board": {}})
    db_session.add(ip)
    cred = SnmpCredential(id=uuid.uuid4(), name="c", version="v2c")
    snmp_svc.set_secret(cred, "community", "x")
    db_session.add(cred)
    await db_session.flush()
    db_session.add(SnmpTarget(device_id=d.id, credential_id=cred.id,
                              last_summary={"system": {"sys_descr": "Cisco IOS Software, C9300-48P Software"}}))
    await db_session.commit()
    got = await detect(device_id=d.id)
    assert [(i["entry"]["slug"], i["source"]) for i in got["items"]] == [("synology-ds918", "librenms"), ("cisco-catalyst930048p", "snmp")]
    assert [i["entry"]["slug"] for i in (await detect(ip_id=ip.id))["items"]] == ["dell-poweredger750"], "新裝置：看主要 IP 的硬體資料"
    none = await detect(vendor="QEMU", model="Standard PC")
    assert none["items"] == [] and none["seen"][0]["text"] == "QEMU Standard PC", "對不到要說看到了什麼"

    h = auth(await _user(db_session))
    assert await detect(h, device_id=d.id) == 404
    assert await detect(h, ip_id=ip.id) == {"items": [], "seen": []}, "看不到的 IP 不透露硬體"


async def test_applying_suggestions_reports_each_failure(client, auth_headers, library, db_session) -> None:
    rack = Rack(name="r", u_height=10)
    db_session.add(rack)
    await db_session.commit()
    ok = await _dev(db_session, vendor="Dell", model="R450")
    await _dev(db_session, rack_id=rack.id, u_position=10, u_size=1, name="top")
    # 沒填 U 數、已經放在 U9：R750 要 2U，會撞到上面那台
    clash = await _dev(db_session, vendor="Dell", model="R750", rack_id=rack.id, u_position=9)
    r = await client.post(f"{API}/suggestions/apply", headers=auth_headers, json={"items": [
        {"device_id": str(ok.id), "slug": "dell-poweredger450"}, {"device_id": str(clash.id), "slug": "dell-poweredger750"},
        {"device_id": str(uuid.uuid4()), "slug": "dell-poweredger450"}]})
    b = r.json()
    assert b["applied"] == 1 and [e["code"] for e in b["errors"]] == ["rack_overlap", "not_found"]
    await db_session.refresh(ok)
    await db_session.refresh(clash)
    assert (ok.u_size, ok.model) == (1, "R450") and clash.device_model_id is None and clash.u_size is None


async def test_editing_marks_the_model_and_reset_restores_it(client, auth_headers, library) -> None:
    m = await _use(client, auth_headers, "dell-poweredger450")
    u = f"{API}/{m['id']}"
    a = (await client.patch(u, headers=auth_headers, json={"device_type": "server", "planning_w": 300})).json()
    assert not a["customized"] and a["device_type"] == "server"           # 站台自己的資料，不算改了規格
    b = (await client.patch(u, headers=auth_headers, json={"u_height": 2})).json()
    assert b["customized"] and b["u_height"] == 2
    c = (await client.post(f"{u}/reset", headers=auth_headers)).json()
    assert not c["customized"] and c["u_height"] == 1 and c["planning_w"] == 300


async def test_editing_ports_keeps_the_shape_and_slots(client, auth_headers, db_session) -> None:
    body = {"manufacturer": "Acme", "model": "Cam", "u_height": 0, "components": {"ports": [{"name": "eth0", "type": "network"}], "shape": "cam-dome", "bays": ["PSU1"]}}
    m = (await client.post("/api/v1/device-models", headers=auth_headers, json=body)).json()
    assert m["components"]["shape"] == "cam-dome"
    url = f"/api/v1/device-models/{m['id']}"
    m = (await client.patch(url, headers=auth_headers, json={"components": {"ports": []}})).json()
    assert (m["components"]["ports"], m["components"]["shape"], m["components"]["bays"]) == ([], "cam-dome", [{"key": "psu1", "name": "PSU1", "kind": "psu"}])
    m = (await client.patch(url, headers=auth_headers, json={"components": {"ports": [], "shape": None}})).json()
    assert "shape" not in m["components"]


async def test_manual_model_names_are_unique_and_used_models_cannot_be_deleted(client, auth_headers, db_session) -> None:
    body = {"manufacturer": "Acme", "model": "Box", "u_height": 1.5}
    m = (await client.post(API, headers=auth_headers, json=body)).json()
    r = await client.post(API, headers=auth_headers, json={**body, "model": "box"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "device_model_exists"
    d = await _dev(db_session, device_model_id=uuid.UUID(m["id"]))
    r = await client.delete(f"{API}/{m['id']}", headers=auth_headers)
    assert r.status_code == 409 and r.json()["detail"]["params"]["count"] == 1
    await db_session.delete(d)
    await db_session.commit()
    assert (await client.delete(f"{API}/{m['id']}", headers=auth_headers)).status_code == 204


async def test_pictures(client, auth_headers, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))
    m = (await client.post(API, headers=auth_headers, json={"manufacturer": "Acme", "model": "Box"})).json()
    u = f"{API}/{m['id']}/image"
    r = await client.post(f"{u}/front", headers=auth_headers, files={"file": ("a.png", b"<svg onload=alert(1)>", "image/png")})
    assert r.status_code == 415 and r.json()["detail"]["code"] == "device_model_image_type"
    assert (await client.post(f"{u}/side", headers=auth_headers, files={"file": ("a", PNG)})).status_code == 422
    assert (await client.post(f"{u}/front", headers=auth_headers, files={"file": ("a", PNG)})).json()["has_front_image"]
    g = await client.get(f"{u}/front", headers=auth_headers)
    assert g.content == PNG and g.headers["content-type"] == "image/png"
    assert (await client.get(f"{u}/front")).status_code == 401 and (await client.get(f"{u}/rear", headers=auth_headers)).status_code == 404
    assert (await client.delete(f"{API}/{m['id']}", headers=auth_headers)).status_code == 204
    assert not list((tmp_path / "device-models").glob("*"))


async def test_permissions(client, library, db_session) -> None:
    mine, other = await _dev(db_session, vendor="Dell", model="R450"), await _dev(db_session, vendor="Dell", model="R750")
    u = await _user(db_session)
    h = auth(u)
    assert (await client.get(f"{API}/library", headers=h, params={"q": "r450"})).json()["items"]
    assert (await client.post(f"{API}/from-library", headers=h, json={"slug": "dell-poweredger450"})).status_code == 403
    db_session.add(Permission(object_type="device", object_id=mine.id, principal_type="user", principal_id=u.id, level="write"))
    await db_session.commit()
    m = await _use(client, h, "dell-poweredger450")
    assert [i["device_id"] for i in (await client.get(f"{API}/suggestions", headers=h)).json()["items"]] == [str(mine.id)]
    body = {"device_model_id": m["id"]}
    r = await client.post(f"/api/v1/devices/{mine.id}/apply-model", headers=h, json=body)
    assert r.status_code == 200 and r.json()["components_need_admin"]
    assert (await client.post(f"/api/v1/devices/{other.id}/apply-model", headers=h, json=body)).status_code in (403, 404)
    for call in (client.post(API, headers=h, json={"manufacturer": "a", "model": "b"}),
                 client.patch(f"{API}/{m['id']}", headers=h, json={"u_height": 3}), client.delete(f"{API}/{m['id']}", headers=h),
                 client.post(f"{API}/library/update", headers=h), client.put(f"{API}/library/settings", headers=h, json={"auto_update": False})):
        assert (await call).status_code == 403
    db_session.add(Device(name="hidden", type="other", device_model_id=uuid.UUID(m["id"])))
    await db_session.commit()
    assert (await client.get(f"{API}/{m['id']}", headers=h)).json()["device_count"] == 1       # 只數看得到的


def test_zero_u_and_half_u() -> None:
    from app.models.device_model import DeviceModel
    assert [svc.u_units(DeviceModel(u_height=h)) for h in (0, 0.5, 1, 1.5)] == [None, 1, 1, 2]


# ───────────────────────── 可抽換的電源：規格只寫插槽 ─────────────────────────

R740 = {"ports": [{"name": "iDRAC", "type": "network"}],
        "bays": parse_bays([{"name": "PSU-1"}, {"name": "PSU-2"}, {"name": "PCIe slot 1", "position": "PCIe-1"}])}


async def test_power_ports_follow_the_power_slots(client, auth_headers, library, db_session) -> None:
    """R740、C9300 這類型號的電源是抽換的，規格只列插槽：以前套用後沒有電源埠，之後畫電源線沒有端點。"""
    db_session.add(_entry("Dell", "PowerEdge R740", None, 2, **R740))
    await db_session.commit()
    items = (await client.get(f"{API}/library", headers=auth_headers, params={"sort": "power", "desc": True})).json()["items"]
    assert {x["model"]: (x["power"], x.get("power_from_slots")) for x in items[:2]} == {"Catalyst 9300-48P": (2, None), "PowerEdge R740": (2, True)}
    m = await _use(client, auth_headers, "dell-poweredger740")
    assert m["components"]["power"] == [] and [b["key"] for b in m["components"]["bays"]] == ["psu1", "psu2", "pcie1"]

    async def apply(dev, **body) -> dict:
        r = await client.post(f"/api/v1/devices/{dev.id}/apply-model", headers=auth_headers, json={"device_model_id": m["id"], **body})
        assert r.status_code == 200, r.text
        return r.json()

    async def psus(dev) -> list[str]:
        return sorted((await db_session.execute(select(DevicePowerPort.name).where(DevicePowerPort.device_id == dev.id))).scalars())
    a, b, c = [await _dev(db_session) for _ in range(3)]
    plan = await apply(a, dry_run=True)
    assert plan["power"] == ["PSU-1", "PSU-2"] and plan["power_from_slots"] and await psus(a) == []
    assert (await apply(a)) == plan and await psus(a) == ["PSU-1", "PSU-2"]
    assert (await apply(a))["power"] == [] and (await apply(a))["power_skipped"]                         # 再套一次不會變四個
    await apply(b, power_count=1)                                                                         # 只裝一顆電源
    await apply(c, power_count=0)
    assert await psus(b) == ["PSU-1"] and await psus(c) == []
    r = await client.post(f"/api/v1/devices/{c.id}/apply-model", headers=auth_headers, json={"device_model_id": m["id"], "power_count": -1})
    assert r.status_code == 422


async def test_editing_a_model_keeps_its_slots(client, auth_headers, library, db_session) -> None:
    """還沒重新整理的舊畫面只送連接埠與電源：插槽要留著。"""
    db_session.add(_entry("Dell", "PowerEdge R740", None, 2, **R740))
    await db_session.commit()
    m = await _use(client, auth_headers, "dell-poweredger740")
    url = f"{API}/{m['id']}"
    r = await client.patch(url, headers=auth_headers, json={"components": {"ports": [], "power": [], "outlets": []}})
    assert r.status_code == 200 and r.json()["components"]["bays"] == m["components"]["bays"]
    # 整份送回去、或只送名稱，都收
    r = await client.patch(url, headers=auth_headers, json={"components": m["components"]})
    assert r.status_code == 200 and r.json()["components"]["bays"] == m["components"]["bays"]
    r = await client.patch(url, headers=auth_headers, json={"components": {"bays": ["OCP1"]}})
    assert r.json()["components"]["bays"] == [{"key": "ocp1", "name": "OCP1", "kind": "ocp"}]
    r = await client.patch(url, headers=auth_headers, json={"components": {"bays": [{"key": "Bad Key", "name": "x"}]}})
    assert r.status_code == 422


async def test_many_models_are_read_in_one_request(client, auth_headers, db_session, library) -> None:
    """一排機櫃有上百種型號：一次讀完，不要一種一個請求（會被頻率限制擋下）。"""
    a, b = await _use(client, auth_headers, "dell-poweredger450"), await _use(client, auth_headers, "dell-poweredger750")
    await _dev(db_session, device_model_id=uuid.UUID(a["id"]))
    r = await client.get(f"{API}/by-ids", headers=auth_headers, params={"ids": [a["id"], b["id"], str(uuid.uuid4()), a["id"]]})
    assert r.status_code == 200, r.text
    got = {m["id"]: m for m in r.json()["items"]}
    assert set(got) == {a["id"], b["id"]}
    one = await client.get(f"{API}/{a['id']}", headers=auth_headers)
    assert got[a["id"]] == one.json() and got[a["id"]]["device_count"] == 1
    outsider = await _user(db_session)
    r = await client.get(f"{API}/by-ids", headers=auth(outsider), params={"ids": [a["id"]]})
    assert r.json()["items"][0]["device_count"] == 0
    assert (await client.get(f"{API}/by-ids", params={"ids": [a["id"]]})).status_code == 401
    assert (await client.get(f"{API}/by-ids", headers=auth_headers)).status_code == 422
    assert (await client.get(f"{API}/by-ids", headers=auth_headers, params={"ids": [str(uuid.uuid4())] * 101})).status_code == 422
