"""機櫃接線圖（0285）：讀取、一次接一批、圖上的孔、手動走線、權限。"""
import uuid

import pytest
from app.models.audit import AuditLog
from app.models.device import Device
from app.models.device_model import DeviceModel
from app.models.location import Location, Rack
from app.models.physical import Cable, CableTermination, DevicePort
from sqlalchemy import func, select

pytestmark = pytest.mark.anyio


async def _site(s):
    loc = Location(name=f"room-{uuid.uuid4().hex[:6]}")
    s.add(loc)
    await s.flush()
    rack = Rack(name="R06", location_id=loc.id, u_height=24)
    model = DeviceModel(manufacturer="Acme", model=f"PP-{uuid.uuid4().hex[:6]}", components={"ports": [
        {"name": f"{i:02}", "type": t} for t in ("front", "rear") for i in range(1, 25)]})
    s.add_all([rack, model])
    await s.flush()
    panel = Device(name="PP-A01", type="patch_panel", rack_id=rack.id, u_position=16, u_size=1, device_model_id=model.id)
    sw = Device(name="SW-01", type="switch", rack_id=rack.id, u_position=14, u_size=1)
    s.add_all([panel, sw])
    await s.flush()
    f = [DevicePort(device_id=panel.id, name=f"F{i}", type="front", position=i) for i in range(1, 17)]
    g = [DevicePort(device_id=sw.id, name=f"Gi1/0/{i}", type="network", position=i) for i in range(1, 17)]
    s.add_all([*f, *g])
    await s.commit()
    return rack, panel, sw, f, g


def _links(f, g):
    return [{"a": {"port_id": str(a.id)}, "b": {"port_id": str(b.id)}, "label": f"A01-{i:02}"} for i, (a, b) in enumerate(zip(f, g, strict=True), 1)]


async def _count(s, m=Cable):
    return (await s.execute(select(func.count()).select_from(m))).scalar_one()


async def _reader(s, *grants):
    """只看得到這些的帳號（grants：類型與 id，id 是 None＝整類）。"""
    from app.core.security import hash_password
    from app.models.permission import Permission
    from app.models.user import User
    from app.services.auth import issue_access_token
    n = f"u-{uuid.uuid4().hex[:6]}"
    u = User(username=n, email=f"{n}@test.local", display_name=n, password_hash=hash_password("TestPassword2026!"),
             auth_provider="local", is_active=True, is_admin=False)
    s.add(u)
    await s.flush()
    s.add_all([Permission(object_type=t, object_id=i, principal_type="user", principal_id=u.id, level="read") for t, i in grants])
    await s.commit()
    return {"Authorization": f"Bearer {issue_access_token(u)}"}


async def test_sixteen_at_once_and_read_back(client, auth_headers, db_session):
    rack, _p, _s, f, g = await _site(db_session)
    r = await client.post("/api/v1/wiring/connect", headers=auth_headers, json={"links": _links(f, g), "type": "cat6a", "length_m": 0.5, "status": "planned"})
    assert r.status_code == 201, r.text
    assert r.json()["created"] == 16
    d = (await client.get("/api/v1/wiring", headers=auth_headers, params={"rack_id": str(rack.id)})).json()
    assert len(d["ports"]) == 32
    got = {c["label"]: (c["a"]["port_name"], c["b"]["port_name"], c["status"], c["length_m"], c["type"]) for c in d["cables"]}
    assert got == {f"A01-{i:02}": (f"F{i}", f"Gi1/0/{i}", "planned", 0.5, "cat6a") for i in range(1, 17)}
    assert d["cables"][0]["a"]["rack_name"] == "R06"
    # 佈線清單看到的是同一批線
    listed = (await client.get("/api/v1/cables", headers=auth_headers)).json()["items"]
    assert {c["id"] for c in listed} == set(r.json()["cable_ids"])
    n = (await db_session.execute(select(func.count()).select_from(AuditLog).where(AuditLog.object_type == "cable", AuditLog.action == "create"))).scalar_one()
    assert n == 16


async def test_cable_ends_tell_their_vlan(client, auth_headers, db_session):
    rack, _p, _s, f, g = await _site(db_session)
    g[0].vlan_mode, g[0].pvid, g[0].untagged_vlans = "access", 20, [20]
    g[1].vlan_mode, g[1].pvid, g[1].untagged_vlans, g[1].tagged_vlans = "trunk", 1, [1], [10, 20]
    g[2].pvid = 30                                        # 只知道 PVID（LibreNMS）
    g[3].vlan_mode, g[3].pvid, g[3].untagged_vlans = "access", 30, [10, 30]        # 好幾個不帶標籤的：進來的歸 PVID
    await db_session.commit()
    await client.post("/api/v1/wiring/connect", headers=auth_headers, json={"links": _links(f, g)[:4]})
    f[0].untagged_vlans = [10, 20]                        # 兩個不帶標籤、又沒有 PVID：不知道是哪一個，不猜
    await db_session.commit()
    d = (await client.get("/api/v1/wiring", headers=auth_headers, params={"rack_id": str(rack.id)})).json()
    got = {c["label"]: (c["a"]["vlan"], c["b"]["vlan"]) for c in d["cables"]}
    assert got == {"A01-01": ({"mode": "access", "id": None}, {"mode": "access", "id": 20}), "A01-02": (None, {"mode": "trunk", "id": 1}),
                   "A01-03": (None, {"mode": "access", "id": 30}), "A01-04": (None, {"mode": "access", "id": 30})}


async def test_one_busy_port_stops_the_whole_batch(client, auth_headers, db_session):
    _r, _p, _s, f, g = await _site(db_session)
    one = [{"a": {"port_id": str(f[0].id)}, "b": {"port_id": str(g[8].id)}, "label": "C-098"}]
    assert (await client.post("/api/v1/wiring/connect", headers=auth_headers, json={"links": one})).status_code == 201
    r = await client.post("/api/v1/wiring/connect", headers=auth_headers, json={"links": _links(f[1:], g[1:])})
    assert r.status_code == 409
    d = r.json()["detail"]
    assert (d["code"], d["params"]["port"], d["params"]["cable"]) == ("port_occupied", "Gi1/0/9", "C-098")
    assert await _count(db_session) == 1
    # 兩個以上被占用：一次全部列出來
    r = await client.post("/api/v1/wiring/connect", headers=auth_headers, json={"links": _links(f, g)})
    assert r.json()["detail"]["code"] == "wiring_ports_busy"
    assert r.json()["detail"]["params"]["n"] == 2


async def test_planned_cable_holds_its_ports(client, auth_headers, db_session):
    _r, _p, _s, f, g = await _site(db_session)
    a = {"links": _links(f[:1], g[:1]), "status": "planned"}
    assert (await client.post("/api/v1/wiring/connect", headers=auth_headers, json=a)).status_code == 201
    assert (await client.post("/api/v1/wiring/connect", headers=auth_headers, json={"links": _links(f[:1], g[1:2])})).status_code == 409


async def test_same_port_twice_or_unknown_is_refused(client, auth_headers, db_session):
    _r, _p, _s, f, g = await _site(db_session)
    twice = [*_links(f[:1], g[:1]), *_links(f[1:2], g[:1])]
    r = await client.post("/api/v1/wiring/connect", headers=auth_headers, json={"links": twice})
    assert (r.status_code, r.json()["detail"]["code"]) == (422, "wiring_port_twice")
    bad = [{"a": {"port_id": str(f[0].id)}, "b": {"port_id": str(uuid.uuid4())}}]
    assert (await client.post("/api/v1/wiring/connect", headers=auth_headers, json={"links": bad})).status_code == 422
    assert await _count(db_session) == 0


async def test_a_drawn_hole_becomes_a_port_only_when_the_model_has_it(client, auth_headers, db_session):
    rack, panel, _s, _f, g = await _site(db_session)
    hole = lambda n: {"device_id": str(panel.id), "model_port": n}  # noqa: E731
    r = await client.post("/api/v1/wiring/connect", headers=auth_headers, json={"links": [
        {"a": hole("20"), "b": {"port_id": str(g[0].id)}}, {"a": hole("rear:20"), "b": {"port_id": str(g[1].id)}}]})
    assert r.status_code == 201, r.text
    d = (await client.get("/api/v1/wiring", headers=auth_headers, params={"rack_id": str(rack.id)})).json()
    new = {p["model_port"]: (p["name"], p["type"], p["position"], p["peer_port_id"]) for p in d["ports"] if p["model_port"]}
    assert new == {"20": ("F20", "front", 20, None), "rear:20": ("R20", "rear", 20, None)}      # 正背面不會自動配對
    r = await client.post("/api/v1/wiring/connect", headers=auth_headers, json={"links": [{"a": hole("99"), "b": {"port_id": str(g[2].id)}}]})
    assert (r.status_code, r.json()["detail"]["code"]) == (422, "wiring_no_such_hole")
    # 有一條不能接：這一批順便登錄的埠也不留下
    before = await _count(db_session, DevicePort)
    r = await client.post("/api/v1/wiring/connect", headers=auth_headers, json={"links": [
        {"a": hole("21"), "b": {"port_id": str(g[2].id)}}, {"a": hole("22"), "b": {"port_id": str(g[0].id)}}]})
    assert r.status_code == 409
    assert await _count(db_session, DevicePort) == before


async def test_a_socket_the_model_does_not_name_is_told_by_its_place(client, auth_headers, db_session):
    """很多儲存設備的型號資料沒有列連接埠，圖上卻有孔（使用者 2026-12-31：17~23U 的孔不能點）。"""
    _r, panel, sw, f, g = await _site(db_session)
    def end(key, name=None, dev=panel):
        return {"device_id": str(dev.id), "model_port": key, **({"name": name} if name else {})}
    async def go(a, b):
        return await client.post("/api/v1/wiring/connect", headers=auth_headers, json={"links": [{"a": a, "b": {"port_id": str(b.id)}}]})
    r = await go(end("@rear:-120,31", "e0M"), g[0])
    assert r.status_code == 201, r.text
    made = (await db_session.execute(select(DevicePort).where(DevicePort.model_port == "@rear:-120,31"))).scalar_one()
    assert (made.name, made.type, made.device_id) == ("e0M", "network", panel.id)
    # 同一個孔不會再建一個；名稱已經用在別的孔要說；同名但還沒指定孔的埠就是它
    assert (await go(end("@rear:-120,31", "x"), g[1])).json()["detail"]["code"] == "port_occupied"
    assert (await go(end("@rear:40,31", "e0M"), g[1])).json()["detail"]["code"] == "wiring_hole_taken"
    assert (await go(end("@front:10,5", f[3].name), g[1])).status_code == 201
    await db_session.refresh(f[3])
    assert f[3].model_port == "@front:10,5"
    # 代號亂寫、裝置沒有型號：一樣拒絕
    assert (await go(end("@side:1,2", "a"), g[2])).status_code == 422
    assert (await go(end("@rear:1,2", "a", sw), g[2])).status_code == 422


async def test_a_port_can_be_told_which_hole_it_is(client, auth_headers, db_session):
    _r, _p, _s, _f, g = await _site(db_session)
    r = await client.patch(f"/api/v1/device-ports/{g[0].id}", headers=auth_headers, json={"model_port": "LAN 1"})
    assert r.json()["model_port"] == "LAN 1"
    r = await client.patch(f"/api/v1/device-ports/{g[0].id}", headers=auth_headers, json={"model_port": None})
    assert (r.json()["model_port"], r.json()["name"]) == (None, "Gi1/0/1")


async def test_route_changes_only_the_picture(client, auth_headers, db_session):
    rack, _p, _s, f, g = await _site(db_session)
    cid = (await client.post("/api/v1/wiring/connect", headers=auth_headers, json={"links": _links(f[:1], g[:1])})).json()["cable_ids"][0]
    c = await db_session.get(Cable, uuid.UUID(cid))
    c.source = "auto"
    await db_session.commit()
    route = {"side": "right", "out_mm": 42.5, "a_mm": -12}
    r = await client.put(f"/api/v1/cables/{cid}/route", headers=auth_headers, json=route)
    assert r.json() == {"route": route}
    d = (await client.get("/api/v1/wiring", headers=auth_headers, params={"rack_id": str(rack.id)})).json()["cables"][0]
    assert (d["route"], d["source"], d["status"], d["a"]["port_name"]) == (route, "auto", "connected", "F1")
    assert (await client.put(f"/api/v1/cables/{cid}/route", headers=auth_headers, json={})).json() == {"route": None}
    assert (await client.put(f"/api/v1/cables/{cid}/route", headers=auth_headers, json={"side": "up"})).status_code == 422


async def test_reading_hides_what_you_cannot_see(client, auth_headers, db_session):
    rack, _p, sw, f, g = await _site(db_session)
    await client.post("/api/v1/wiring/connect", headers=auth_headers, json={"links": _links(f[:1], g[:1])})
    q = {"params": {"rack_id": str(rack.id)}}
    assert (await client.get("/api/v1/wiring", headers=await _reader(db_session), **q)).status_code == 403
    assert (await client.get("/api/v1/wiring", headers=await _reader(db_session, ("infra", None)), **q)).status_code == 404
    # 交換器搬到看不到的機櫃：線還在，那一端不說是誰
    other = Rack(name="SECRET-RACK", location_id=rack.location_id, u_height=24)
    db_session.add(other)
    await db_session.flush()
    sw.rack_id = other.id
    await db_session.commit()
    h = await _reader(db_session, ("infra", None), ("rack", rack.id))
    r = await client.get("/api/v1/wiring", headers=h, **q)
    assert r.status_code == 200, r.text
    c = r.json()["cables"][0]
    assert (c["a"]["port_name"], c["b"]) == ("F1", {"kind": "no_permission"})
    assert not any(x in r.text for x in ("SW-01", "SECRET-RACK", "Gi1/0/1", str(sw.id)))
    # 唯讀帳號不能接線，也不能改走線
    assert (await client.post("/api/v1/wiring/connect", headers=h, json={"links": _links(f[1:2], g[1:2])})).status_code == 403
    assert (await client.put(f"/api/v1/cables/{c['id']}/route", headers=h, json={"side": "left"})).status_code == 403
    assert await _count(db_session, CableTermination) == 2


async def test_move_one_end_to_another_socket(client, auth_headers, db_session):
    rack, panel, _sw, f, g = await _site(db_session)
    made = (await client.post("/api/v1/wiring/connect", headers=auth_headers, json={"links": _links(f[:2], g[:2]), "type": "cat6"})).json()["cable_ids"]
    first = await db_session.get(Cable, uuid.UUID(made[0]))
    first.source, first.route = "auto", {"cross": "over", "out_mm": 30, "b_mm": 5}
    await db_session.commit()
    at = f"/api/v1/cables/{made[0]}/ends"
    # 換到空的埠：另一端與線標不變，拖過的位置重算、繞哪邊留著，自動推斷的變成人確認過
    r = await client.put(f"{at}/B", headers=auth_headers, json={"port_id": str(g[9].id)})
    assert r.status_code == 200, r.text
    assert r.json() == {"changed": True, "from_port_id": str(g[0].id)}
    c = next(x for x in (await client.get("/api/v1/wiring", headers=auth_headers, params={"rack_id": str(rack.id)})).json()["cables"] if x["id"] == made[0])
    assert (c["a"]["port_name"], c["b"]["port_name"], c["label"], c["source"], c["route"]) == ("F1", "Gi1/0/10", "A01-01", "manual", {"cross": "over"})
    # 放回原來的孔：不算改動，也不寫稽核
    n = await _count(db_session, AuditLog)
    assert (await client.put(f"{at}/B", headers=auth_headers, json={"port_id": str(g[9].id)})).json()["changed"] is False
    assert await _count(db_session, AuditLog) == n
    # 別條線占著、自己的另一端、不存在的：不能接，原本的不動
    for port, code in ((g[1].id, 409), (f[0].id, 422), (uuid.uuid4(), 422)):
        assert (await client.put(f"{at}/B", headers=auth_headers, json={"port_id": str(port)})).status_code == code
    assert (await client.put(f"/api/v1/cables/{uuid.uuid4()}/ends/A", headers=auth_headers, json={"port_id": str(g[5].id)})).status_code == 404
    # 圖上還沒登錄的孔：一併登錄
    r = await client.put(f"{at}/A", headers=auth_headers, json={"device_id": str(panel.id), "model_port": "20"})
    assert r.status_code == 200, r.text
    c = next(x for x in (await client.get("/api/v1/wiring", headers=auth_headers, params={"rack_id": str(rack.id)})).json()["cables"] if x["id"] == made[0])
    assert (c["a"]["port_name"], c["b"]["port_name"]) == ("F20", "Gi1/0/10")
    reader = await _reader(db_session, ("rack", None), ("device", None))
    assert (await client.put(f"{at}/A", headers=reader, json={"port_id": str(g[5].id)})).status_code == 403


async def test_a_socket_made_by_a_card_gives_way_to_the_real_port(client, auth_headers, db_session):
    """整合回報的 eno1（接著線）放到主機板或網卡的孔上：線不動，卡片自己建的空埠讓位；復原後各歸各位。"""
    rack, _p, _s, _f, g = await _site(db_session)
    m = DeviceModel(manufacturer="Acme", model=f"BOX-{uuid.uuid4().hex[:6]}", components={"ports": [], "bays": [{"key": "pcie1", "name": "PCIe Slot 1", "kind": "pcie"}]})
    db_session.add(m)
    await db_session.flush()
    pc = Device(name="PC-01", type="server", rack_id=rack.id, u_position=2, u_size=4, device_model_id=m.id)
    db_session.add(pc)
    await db_session.flush()
    eno = DevicePort(device_id=pc.id, name="eno1", type="network", source_origin="librenms", mac_address="00:AA:BB:00:10:01")
    db_session.add(eno)
    await db_session.commit()
    cable = (await client.post("/api/v1/wiring/connect", headers=auth_headers, json={"links": [{"a": {"port_id": str(eno.id)}, "b": {"port_id": str(g[0].id)}}]})).json()["cable_ids"][0]
    card = (await client.post(f"/api/v1/devices/{pc.id}/cards", headers=auth_headers, json={"bay_key": "pcie1", "card": {"builtin": "rj1g-2"}})).json()["card_id"]

    async def ports():
        got = (await client.get(f"/api/v1/wiring?rack_id={rack.id}", headers=auth_headers)).json()
        assert [c["a"]["port_name"] for c in got["cables"] if c["id"] == cable] == ["eno1"]
        return sorted((p["name"], p["card_port"], p["blank"]) for p in got["ports"] if p["device_id"] == str(pc.id))
    before = await ports()
    got = (await client.get(f"/api/v1/wiring?rack_id={rack.id}", headers=auth_headers)).json()["ports"]
    assert [p["mac"] for p in got if p["name"] == "eno1"] == ["00aabb001001"]      # 畫面用它認出橋接與改名前的埠
    assert before == [("PCIe1-1", 1, True), ("PCIe1-2", 2, True), ("eno1", None, False)]
    r = await client.put(f"/api/v1/devices/{pc.id}/cards/{card}/ports", headers=auth_headers, json={"ports": [{"no": 1, "port_id": str(eno.id)}]})
    assert r.status_code == 200, r.text
    assert await ports() == [("PCIe1-2", 2, True), ("eno1", 1, False)]
    r = await client.put(f"/api/v1/devices/{pc.id}/cards/{card}/ports", headers=auth_headers, json={"ports": [{"no": 1, "port_id": None}]})
    assert r.status_code == 200, r.text
    assert await ports() == before


# ─── 電力線（0287） ───
async def _power_site(s):
    from app.models.physical import DevicePowerPort, PowerFeed, PowerOutlet, PowerPanel
    rack, *_ = await _site(s)
    pdu_m = DeviceModel(manufacturer="Acme", model=f"PDU-{uuid.uuid4().hex[:6]}", components={"ports": [], "power": [{"name": "Input"}], "outlets": [{"name": f"Outlet {i}"} for i in range(1, 9)]})
    srv_m = DeviceModel(manufacturer="Acme", model=f"SRV-{uuid.uuid4().hex[:6]}", components={"ports": [], "power": [{"name": "PSU1"}, {"name": "PSU2"}]})
    panel = PowerPanel(name=f"P-{uuid.uuid4().hex[:6]}")
    s.add_all([pdu_m, srv_m, panel])
    await s.flush()
    feed = PowerFeed(panel_id=panel.id, name="A")
    pdu = Device(name="PDU-01", type="pdu", rack_id=rack.id, u_position=1, u_size=1, device_model_id=pdu_m.id)
    srv = Device(name="SRV-01", type="server", rack_id=rack.id, u_position=3, u_size=1, device_model_id=srv_m.id)
    s.add_all([feed, pdu, srv])
    await s.flush()
    wall = PowerOutlet(label="A-01", feed_id=feed.id, rack_id=rack.id)
    psu = DevicePowerPort(device_id=srv.id, name="PSU1")
    s.add_all([wall, psu])
    await s.commit()
    return rack, pdu, srv, feed, wall, psu


async def test_power_lines_connect_move_and_unplug(client, auth_headers, db_session):
    from app.models.physical import DevicePowerPort, PowerOutlet
    rack, pdu, srv, feed, wall, psu = await _power_site(db_session)

    async def view():
        return (await client.get("/api/v1/wiring", headers=auth_headers, params={"rack_id": str(rack.id)})).json()
    assert (await view())["power_cables"] == [] and (await view())["cables"] == []
    # PDU 自己插在迴路 A 的牆上插座；之後從它接出去的插座自動屬於同一個迴路
    hole = lambda d, n: {"device_id": str(d.id), "model_port": n}  # noqa: E731
    r = await client.post("/api/v1/wiring/power", headers=auth_headers, json={"outlet": {"port_id": str(wall.id)}, "inlet": hole(pdu, "Input")})
    assert r.status_code == 201, r.text
    r = await client.post("/api/v1/wiring/power", headers=auth_headers, json={"outlet": hole(pdu, "Outlet 3"), "inlet": {"port_id": str(psu.id)}})
    assert r.status_code == 201, r.text
    d = await view()
    line = next(c for c in d["power_cables"] if c["b"]["device_name"] == "SRV-01")
    assert (line["id"], line["a"]["device_name"], line["a"]["port_name"], line["b"]["port_name"]) == (str(psu.id), "PDU-01", "Outlet 3", "PSU1")
    assert line["a"]["feed"].endswith(" A")
    top = next(c for c in d["power_cables"] if c["b"]["device_name"] == "PDU-01")
    assert (top["a"]["kind"], top["a"]["port_name"]) == ("outlet", "A-01")
    assert {(p["type"], p["model_port"]) for p in d["power_ports"]} == {("power", "Input"), ("power", None), ("outlet", "Outlet 3")}
    # 裝置頁與電力頁看到的是同一筆
    out = (await client.get("/api/v1/power-outlets", headers=auth_headers)).json()["items"]
    mine = next(o for o in out if o["label"] == "Outlet 3")
    assert "PDU-01 / Outlet 3" in mine["path"] and mine["occupied_by"] == ["SRV-01 PSU1"] and mine["feed_id"] == str(feed.id)
    # 占用、自己接自己、型號沒有的孔
    busy = await client.post("/api/v1/wiring/power", headers=auth_headers, json={"outlet": hole(pdu, "Outlet 3"), "inlet": hole(srv, "PSU2")})
    assert busy.status_code == 409 and busy.json()["detail"]["code"] == "outlet_occupied"
    again = await client.post("/api/v1/wiring/power", headers=auth_headers, json={"outlet": hole(pdu, "Outlet 4"), "inlet": hole(srv, "PSU1")})
    assert again.status_code == 409 and again.json()["detail"]["code"] == "power_inlet_busy"
    for bad in ({"outlet": hole(pdu, "Outlet 99"), "inlet": hole(srv, "PSU2")}, {"outlet": hole(pdu, "Outlet 5"), "inlet": hole(srv, "PSU9")}):
        assert (await client.post("/api/v1/wiring/power", headers=auth_headers, json=bad)).status_code == 422
    # 改接插座、改接電源、走線、拔掉
    r = await client.put(f"/api/v1/wiring/power/{psu.id}/ends/A", headers=auth_headers, json=hole(pdu, "Outlet 7"))
    assert r.status_code == 200 and r.json()["changed"], r.text
    r = await client.put(f"/api/v1/wiring/power/{psu.id}/route", headers=auth_headers, json={"side": "left", "out_mm": 40})
    assert r.json()["route"] == {"side": "left", "out_mm": 40}
    r = await client.put(f"/api/v1/wiring/power/{psu.id}/ends/B", headers=auth_headers, json=hole(srv, "PSU2"))
    assert r.status_code == 200, r.text
    new = r.json()["id"]
    line = next(c for c in (await view())["power_cables"] if c["b"]["device_name"] == "SRV-01")
    assert (line["id"], line["a"]["port_name"], line["b"]["port_name"], line["route"]) == (new, "Outlet 7", "PSU2", None)
    own = await client.put(f"/api/v1/wiring/power/{new}/ends/B", headers=auth_headers, json=hole(pdu, "Input"))
    assert own.status_code == 409                                    # PDU 的輸入已經接著牆上插座
    assert (await client.delete(f"/api/v1/wiring/power/{new}", headers=auth_headers)).status_code == 204
    assert [c["b"]["device_name"] for c in (await view())["power_cables"]] == ["PDU-01"]
    assert await _count(db_session, PowerOutlet) == 3 and await _count(db_session, DevicePowerPort) == 3      # 插座與電源都留著


async def test_a_wall_outlet_can_be_placed_on_the_pdu_and_others_stay_hidden(client, auth_headers, db_session):
    rack, pdu, srv, _feed, wall, psu = await _power_site(db_session)
    hole = {"hole": {"device_id": str(pdu.id), "model_port": "Outlet 1"}}
    await client.post("/api/v1/wiring/power", headers=auth_headers, json={"outlet": {"port_id": str(wall.id)}, "inlet": {"port_id": str(psu.id)}})
    # 以前只登錄在迴路上的插座「A-01」就是 PDU 的第一孔：線與迴路都不變
    r = await client.put(f"/api/v1/wiring/power-holes/outlet/{wall.id}", headers=auth_headers, json=hole)
    assert r.status_code == 200, r.text
    d = (await client.get("/api/v1/wiring", headers=auth_headers, params={"rack_id": str(rack.id)})).json()
    assert (d["power_cables"][0]["a"]["device_name"], d["power_cables"][0]["a"]["port_name"]) == ("PDU-01", "A-01")
    r = await client.put(f"/api/v1/wiring/power-holes/power/{psu.id}", headers=auth_headers, json={"hole": {"device_id": str(pdu.id), "model_port": "Input"}})
    assert r.status_code == 409                                      # 別台的電源孔
    assert (await client.put(f"/api/v1/wiring/power-holes/outlet/{wall.id}", headers=auth_headers, json={"hole": None})).status_code == 200
    # 復原：放上去之前登錄在哪個機櫃也要回去
    wall.rack_id = None
    await db_session.commit()
    r = await client.put(f"/api/v1/wiring/power-holes/outlet/{wall.id}", headers=auth_headers, json=hole)
    await db_session.refresh(wall)
    assert r.json()["previous_rack_id"] is None and wall.rack_id == rack.id
    assert (await client.put(f"/api/v1/wiring/power-holes/outlet/{wall.id}", headers=auth_headers, json={"hole": None, "rack_id": None})).status_code == 200
    await db_session.refresh(wall)
    assert wall.rack_id is None
    assert (await client.put(f"/api/v1/wiring/power-holes/outlet/{wall.id}", headers=auth_headers, json={"hole": None, "rack_id": str(wall.id)})).status_code == 422
    await client.put(f"/api/v1/wiring/power-holes/outlet/{wall.id}", headers=auth_headers, json=hole)
    # PDU 搬到看不到的機櫃：線還在，另一端不寫是哪一台、接在哪個迴路
    other = Rack(name="SECRET-RACK", location_id=rack.location_id, u_height=24)
    db_session.add(other)
    await db_session.flush()
    pdu.rack_id = other.id
    await db_session.commit()
    h = await _reader(db_session, ("infra", None), ("rack", rack.id))
    got = await client.get("/api/v1/wiring", headers=h, params={"rack_id": str(rack.id)})
    assert got.status_code == 200, got.text
    assert "PDU-01" not in got.text and str(pdu.id) not in got.text
    cable = got.json()["power_cables"][0]
    assert cable["a"] == {"kind": "no_permission"} and cable["b"]["device_name"] == "SRV-01" and "SECRET-RACK" not in got.text
    assert (await client.post("/api/v1/wiring/power", headers=h, json={"outlet": hole["hole"], "inlet": {"port_id": str(psu.id)}})).status_code == 403
