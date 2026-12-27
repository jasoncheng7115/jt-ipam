"""機架耳與前蓋板：裝置記得有沒有裝，機櫃圖拿得到；圖也要知道機身是不是整櫃深（決定背面看不看得到背板）。"""
import pytest
from app.api.v1.endpoints.rack_diagram import rack_diagram
from app.models.device import Device
from app.models.device_model import DeviceModel
from app.models.location import Location, Rack
from app.schemas.device import DeviceCreate, DeviceUpdate

pytestmark = pytest.mark.asyncio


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
        Device(name="without", type="server", rack_id=rack.id, u_position=5, u_size=2, rack_ears=False, front_bezel=False),
        Device(name="bezel", type="server", rack_id=rack.id, u_position=8, u_size=2, front_bezel=True),
    ])
    await db_session.commit()
    out = {d.name: d for d in (await rack_diagram(rack.id, None, db_session)).devices}
    assert out["with"].rack_ears is True
    assert out["without"].rack_ears is False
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
