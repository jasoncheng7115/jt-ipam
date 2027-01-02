"""AI 對話與 MCP 規劃電源線（plan_cabling 的 power）：PDU 插座 → 設備電源；試接後還原、同一張票、沒有備援要講出來。"""
from __future__ import annotations

import pytest
from app.mcp.cabling_tools import describe_ticket
from app.mcp.tools import IPAMToolError, call_tool
from app.models.audit import AuditLog
from app.models.device import Device
from app.models.device_model import DeviceModel
from app.models.location import Location, Rack
from app.models.physical import Cable, DevicePowerPort, PowerOutlet
from sqlalchemy import func, select

from tests.sunshine_helpers import FakeRedis
from tests.test_rbac_dns_objects import _user

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def _redis(monkeypatch):
    store = FakeRedis()
    monkeypatch.setattr("app.core.rate_limit._redis_client", lambda: store)
    return store


def _iec(*names: tuple[str, str]) -> list[dict]:
    return [{"name": n, "media": f"iec-60320-{k}"} for n, k in names]


async def _site(s) -> dict[str, Device]:
    loc = Location(name="power-room")
    s.add(loc)
    await s.flush()
    rack = Rack(name="PW-R1", location_id=loc.id, u_height=42)
    pdu = DeviceModel(manufacturer="Acme", model="PDU-10", components={"ports": [], "power": [{"name": "Input"}], "outlets": _iec(
        ("Outlet 1", "c19"), ("Outlet 2", "c13"), ("Outlet 3", "c13"), ("Outlet 4", "c13"), ("Outlet 10", "c13"))})
    srv = DeviceModel(manufacturer="Acme", model="SRV-2", components={"ports": [], "power": _iec(("PSU1", "c14"), ("PSU2", "c14"))})
    big = DeviceModel(manufacturer="Acme", model="CHASSIS", components={"ports": [], "power": _iec(("PS1", "c20"))})
    s.add_all([rack, pdu, srv, big])
    await s.flush()
    out = {}
    for u, (name, kind, m) in enumerate((("PDU-A", "pdu", pdu), ("PDU-B", "pdu", pdu), ("SRV-01", "server", srv), ("SRV-02", "server", srv), ("CORE-01", "switch", big), ("BARE", "server", None)), 1):
        out[name] = Device(name=name, type=kind, rack_id=rack.id, u_position=u * 2, u_size=1, device_model_id=m.id if m else None)
    s.add_all(out.values())
    await s.commit()
    return out


def _link(a: str, ap: str, b: str, bp: str) -> dict:
    return {"a_device": a, "a_ports": ap, "b_device": b, "b_ports": bp}


async def _plan(s, user, *links: dict) -> dict:
    return await call_tool(s, user, "plan_cabling", {"links": list(links), "power": True})


async def _n(s, m) -> int:
    return await s.scalar(select(func.count()).select_from(m))


async def test_two_supplies_on_two_pdus(db_session, admin_user) -> None:
    await _site(db_session)
    r = await _plan(db_session, admin_user, _link("PDU-A", "free", "SRV-01", "PSU1"), _link("PDU-B", "free", "SRV-01", "PSU2"))
    # C14 的電源先挑 C13 的插座，不是排第一的 C19
    assert [p["link"] for p in r["pairs"]] == ["PDU-A Outlet 2 → SRV-01 PSU1", "PDU-B Outlet 2 → SRV-01 PSU2"]
    assert "warnings" not in r
    assert await _n(db_session, PowerOutlet) == await _n(db_session, DevicePowerPort) == 0, "規劃不可以寫入"
    title = await describe_ticket(admin_user, r["ticket"]) or ""
    assert title.startswith("建立 2 條電源線：")
    assert "注意" not in title

    done = await call_tool(db_session, admin_user, "apply_cabling", {"ticket": r["ticket"]})
    assert done["created"] == 2
    assert await _n(db_session, Cable) == 0, "電源線不是纜線"
    got = (await db_session.execute(select(DevicePowerPort.name, PowerOutlet.model_outlet).join(PowerOutlet, PowerOutlet.id == DevicePowerPort.outlet_id))).all()
    assert sorted(got) == [("PSU1", "Outlet 2"), ("PSU2", "Outlet 2")]
    assert await db_session.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.object_type == "device_power_port")) == 2
    again = await call_tool(db_session, admin_user, "apply_cabling", {"ticket": r["ticket"]})
    assert (again["created"], again["already_applied"]) == (0, True)


async def test_the_free_ones_skip_what_is_taken_and_what_this_plan_already_gave(db_session, admin_user) -> None:
    await _site(db_session)
    first = await _plan(db_session, admin_user, _link("PDU-A", "Outlet 2", "SRV-01", "PSU1"))
    await call_tool(db_session, admin_user, "apply_cabling", {"ticket": first["ticket"]})
    r = await _plan(db_session, admin_user, _link("PDU-A", "free", "SRV-02", "free"), _link("PDU-B", "free", "SRV-02", "free"), _link("PDU-A", "free", "CORE-01", "free"))
    assert [p["link"] for p in r["pairs"]] == ["PDU-A Outlet 3 → SRV-02 PSU1", "PDU-B Outlet 2 → SRV-02 PSU2", "PDU-A Outlet 1 → CORE-01 PS1"]


async def test_no_redundancy_and_another_kind_of_cord_are_pointed_out(db_session, admin_user) -> None:
    await _site(db_session)
    r = await _plan(db_session, admin_user, _link("PDU-A", "Outlet 1-2", "SRV-01", "PSU1-2"))
    assert any(w == "SRV-01: every power supply is on the same PDU, no redundancy" for w in r["warnings"])
    assert any("needs a C20 to C13 cord" in w for w in r["warnings"])
    title = await describe_ticket(admin_user, r["ticket"]) or ""
    assert "SRV-01 的電源都在同一個來源" in title
    assert "其中 1 條的插座與電源規格不同" in title
    # 第一顆早就接在 PDU-A，這次只接第二顆：一樣要講
    one = await _plan(db_session, admin_user, _link("PDU-A", "Outlet 3", "SRV-02", "PSU1"))
    await call_tool(db_session, admin_user, "apply_cabling", {"ticket": one["ticket"]})
    two = await _plan(db_session, admin_user, _link("PDU-A", "Outlet 4", "SRV-02", "PSU2"))
    assert any("SRV-02" in w and "no redundancy" in w for w in two["warnings"])


async def test_the_two_sides_may_be_swapped_and_pdus_can_be_fed(db_session, admin_user) -> None:
    await _site(db_session)
    r = await _plan(db_session, admin_user, _link("SRV-01", "PSU1", "PDU-A", "Outlet 2"), _link("PDU-A", "Outlet 1", "PDU-B", "Input"))
    assert [p["link"] for p in r["pairs"]] == ["PDU-A Outlet 2 → SRV-01 PSU1", "PDU-A Outlet 1 → PDU-B Input"]


@pytest.mark.parametrize(("link", "said"), [
    (_link("PDU-A", "Outlet 99", "SRV-01", "PSU1"), "no port 'Outlet 99'"),
    (_link("SRV-01", "PSU1", "SRV-02", "PSU1"), "must be a PDU or UPS"),
    (_link("PDU-A", "free", "BARE", "free"), "no power supplies on record"),
    (_link("PDU-A", "Outlet 2-4", "SRV-01", "PSU1-2"), "same number"),
    (_link("PDU-A", "free:9", "SRV-01", "PSU1"), "has only 5 free"),
    (_link("PDU-A", "Outlet 1", "PDU-A", "Input"), ""),
])
async def test_what_cannot_be_planned_says_why(db_session, admin_user, link, said) -> None:
    await _site(db_session)
    with pytest.raises(IPAMToolError) as e:
        await _plan(db_session, admin_user, link)
    assert said in str(e.value)
    assert await _n(db_session, PowerOutlet) == 0


async def test_an_outlet_taken_in_between_creates_nothing(db_session, admin_user) -> None:
    await _site(db_session)
    a = await _plan(db_session, admin_user, _link("PDU-A", "Outlet 2", "SRV-01", "PSU1"))
    b = await _plan(db_session, admin_user, _link("PDU-B", "Outlet 2", "SRV-02", "PSU2"), _link("PDU-A", "Outlet 2", "SRV-02", "PSU1"))
    await call_tool(db_session, admin_user, "apply_cabling", {"ticket": a["ticket"]})
    await db_session.commit()
    with pytest.raises(IPAMToolError):
        await call_tool(db_session, admin_user, "apply_cabling", {"ticket": b["ticket"]})
    await db_session.rollback()
    assert await db_session.scalar(select(func.count()).select_from(DevicePowerPort).where(DevicePowerPort.outlet_id.is_not(None))) == 1


async def test_the_rack_overview_names_supplies_without_an_outlet(db_session, admin_user) -> None:
    await _site(db_session)
    t = await _plan(db_session, admin_user, _link("PDU-A", "Outlet 2", "SRV-01", "PSU1"))
    await call_tool(db_session, admin_user, "apply_cabling", {"ticket": t["ticket"]})
    r = await call_tool(db_session, admin_user, "get_rack_wiring", {"racks": ["PW-R1"]})
    assert "SRV-01: PSU2" in r["power_supplies_without_outlet"]
    assert "SRV-02: PSU1, PSU2" in r["power_supplies_without_outlet"]
    assert "Outlet 2" not in r["free_outlets"]["PDU-A"]
    assert "Outlet 1-4" in r["free_outlets"]["PDU-B"]


async def test_looking_up_a_device_or_the_power_of_a_rack_shows_what_is_free(db_session, admin_user) -> None:
    site = await _site(db_session)
    pdu = await call_tool(db_session, admin_user, "get_device", {"name": "PDU-A"})
    assert pdu["free_outlets"] == {"PDU-A": ["Outlet 1-4", "Outlet 10"]}
    assert "plan_cabling" in pdu["to_connect_power"]
    assert (await call_tool(db_session, admin_user, "get_device", {"name": "SRV-01"}))["power_supplies_without_outlet"] == ["SRV-01: PSU1, PSU2"]
    assert "free_outlets" not in await call_tool(db_session, admin_user, "get_device", {"name": "BARE"})
    rack = await call_tool(db_session, admin_user, "list_power", {"rack_id": str(site["PDU-A"].rack_id)})
    assert set(rack["free_outlets"]) == {"PDU-A", "PDU-B"}
    assert "CORE-01: PS1" in rack["power_supplies_without_outlet"]
    # 不是管理員：看得到空的插座，但不教他呼叫用不了的工具；看不到的設備不出現
    u = await _user(db_session, ("device", site["PDU-A"].id), ("rack", site["PDU-A"].rack_id))
    seen = await call_tool(db_session, u, "get_device", {"name": "PDU-A"})
    assert "to_connect_power" not in seen
    assert seen["free_outlets"]


async def test_only_administrators(db_session) -> None:
    await _site(db_session)
    u = await _user(db_session)
    with pytest.raises(IPAMToolError):
        await _plan(db_session, u, _link("PDU-A", "free", "SRV-01", "PSU1"))
