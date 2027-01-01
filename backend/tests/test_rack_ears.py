"""機架耳與前蓋板：裝置記得有沒有裝，機櫃圖拿得到；圖也要知道機身是不是整櫃深（決定背面看不看得到背板）。"""
import pytest
from app.api.v1.endpoints.rack_diagram import rack_diagram
from app.models.device import Device
from app.models.device_model import DeviceModel
from app.models.location import Location, Rack
from app.models.user import User
from app.schemas.device import DeviceCreate, DeviceUpdate

pytestmark = pytest.mark.asyncio
ADMIN = User(username="rack-admin", is_admin=True)


async def test_ears_and_depth_reach_the_diagram(db_session):
    loc = Location(name="ears-room")
    db_session.add(loc)
    await db_session.flush()
    rack = Rack(name="ears-rack", location_id=loc.id, u_height=10)
    model = DeviceModel(manufacturer="Dell", model="R740-ears", u_height=2, full_depth=True)
    db_session.add_all([rack, model])
    await db_session.flush()
    db_session.add_all([
        Device(name="with", type="server", rack_id=rack.id, u_position=1, u_size=2, device_model_id=model.id),
        Device(name="without", type="server", rack_id=rack.id, u_position=5, u_size=2, rack_ears=False, front_bezel=False, on_edge=True),
        Device(name="bezel", type="server", rack_id=rack.id, u_position=8, u_size=2, front_bezel=True),
    ])
    await db_session.commit()
    out = {d.name: d for d in (await rack_diagram(rack.id, ADMIN, db_session)).devices}
    assert out["with"].rack_ears is True
    assert out["without"].rack_ears is False
    assert (out["with"].on_edge, out["without"].on_edge) == (False, True)
    assert out["with"].photo["full_depth"] is True
    assert out["without"].photo is None
    # 前蓋板：沒設定的照型號預設（None），有設定的照設定
    assert [out[n].front_bezel for n in ("with", "without", "bezel")] == [None, False, True]


async def test_ears_default_on_and_patch_leaves_them_alone():
    assert DeviceCreate(name="a", type="server").rack_ears is True
    assert "rack_ears" not in DeviceUpdate(name="b").model_dump(exclude_unset=True)


async def test_front_bezel_follows_the_model_until_it_is_set():
    assert DeviceCreate(name="a", type="server").front_bezel is None
    assert DeviceUpdate(front_bezel=None).model_dump(exclude_unset=True) == {"front_bezel": None}     # 改回「照型號預設」
    assert "front_bezel" not in DeviceUpdate(name="b").model_dump(exclude_unset=True)


async def test_drive_layout_is_kept_per_device(client, auth_headers, db_session):
    """同一型號有 24×2.5 吋、12×3.5 吋等不同機箱：選的是哪一種記在裝置上，機櫃圖拿得到，清掉就回到型號預設。"""
    loc = Location(name="layout-room")
    db_session.add(loc)
    await db_session.flush()
    rack = Rack(name="layout-rack", location_id=loc.id, u_height=10)
    db_session.add(rack)
    await db_session.commit()
    r = await client.post("/api/v1/devices", headers=auth_headers, json={
        "name": "srv", "type": "server", "rack_id": str(rack.id), "u_position": 1, "u_size": 2, "front_layout": "12x3.5"})
    assert r.status_code == 201, r.text
    d = r.json()
    assert (d["front_layout"], d["rear_layout"]) == ("12x3.5", None)
    url = f"/api/v1/devices/{d['id']}"
    r = await client.patch(url, headers=auth_headers, json={"rear_layout": "4x3.5+2x2.5:NVMe"})
    assert (r.json()["front_layout"], r.json()["rear_layout"]) == ("12x3.5", "4x3.5+2x2.5:NVMe")
    out = (await rack_diagram(rack.id, ADMIN, db_session)).devices[0]
    assert (out.front_layout, out.rear_layout) == ("12x3.5", "4x3.5+2x2.5:NVMe")
    assert (await client.patch(url, headers=auth_headers, json={"front_layout": None})).json()["front_layout"] is None
    for bad in ("<b>", "x" * 41, ""):
        assert (await client.patch(url, headers=auth_headers, json={"front_layout": bad})).status_code == 422
