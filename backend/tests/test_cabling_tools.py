"""接線的 MCP／AI 對話工具：看接線、規劃（試接再還原）、照票建立；權限、範圍寫法、重複按、確認卡。"""
from __future__ import annotations

import json
from contextlib import asynccontextmanager

import pytest
from app.mcp.cabling_tools import _labels, describe_ticket
from app.mcp.tools import MUTATING_TOOLS, IPAMToolError, authorize_tool, call_tool
from app.models.audit import AuditLog
from app.models.device import Device
from app.models.location import Rack
from app.models.physical import Cable, DevicePort
from sqlalchemy import func, select

from tests.sunshine_helpers import FakeRedis
from tests.test_rack_wiring import _count, _site
from tests.test_rbac_dns_objects import _user

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def _redis(monkeypatch):
    store = FakeRedis()
    monkeypatch.setattr("app.core.rate_limit._redis_client", lambda: store)
    return store


def _one(a: str, b: str, **kw) -> dict:
    return {"links": [{"a_device": "PP-A01", "a_ports": a, "b_device": "sw-01", "b_ports": b, **kw}]}


async def _plan(s, user, args: dict) -> dict:
    return await call_tool(s, user, "plan_cabling", args)


async def test_plan_shows_the_pairs_and_saves_nothing(db_session, admin_user) -> None:
    await _site(db_session)
    r = await _plan(db_session, admin_user, {**_one("F1-16", "GigabitEthernet1/0/1-16", label="A01-01"), "type": "cat6a", "color": "aqua", "length_m": 0.5})
    assert r["cables"] == 16
    assert r["pairs"][0] == {"link": "PP-A01 F1 ↔ SW-01 Gi1/0/1", "label": "A01-01"}
    assert r["pairs"][15] == {"link": "PP-A01 F16 ↔ SW-01 Gi1/0/16", "label": "A01-16"}
    assert await _count(db_session) == 0
    assert await _count(db_session, DevicePort) == 32


async def test_apply_uses_the_ticket_and_a_second_time_changes_nothing(db_session, admin_user) -> None:
    await _site(db_session)
    ticket = (await _plan(db_session, admin_user, _one("F1, F2", "Gi1/0/3, Gi1/0/4")))["ticket"]
    assert "PP-A01 F2 ↔ SW-01 Gi1/0/4" in (await describe_ticket(admin_user, ticket) or "")
    r = await call_tool(db_session, admin_user, "apply_cabling", {"ticket": ticket})
    assert r["created"] == 2
    again = await call_tool(db_session, admin_user, "apply_cabling", {"ticket": ticket})
    assert (again["created"], again["already_applied"], again["cable_ids"]) == (0, True, r["cable_ids"])
    assert set((await db_session.execute(select(Cable.status))).scalars()) == {"planned"}
    assert await _count(db_session) == 2
    n = await db_session.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.object_type == "cable", AuditLog.action == "create"))
    assert n == 2


async def test_a_model_port_that_is_not_registered_yet_is_registered_on_apply(db_session, admin_user) -> None:
    await _site(db_session)
    before = await _count(db_session, DevicePort)
    r = await _plan(db_session, admin_user, _one("R05", "Gi1/0/9"))              # 背面的孔還沒登錄成埠
    assert await _count(db_session, DevicePort) == before
    await call_tool(db_session, admin_user, "apply_cabling", {"ticket": r["ticket"]})
    assert await _count(db_session, DevicePort) == before + 1


@pytest.mark.parametrize(("args", "said"), [
    (_one("F1-4", "Gi1/0/1-3"), "same number"),
    (_one("F99", "Gi1/0/1"), "no port 'F99'"),
    (_one("F1, F1", "Gi1/0/1-2"), "wiring_port_twice"),
    ({"links": [{"a_device": "nope", "a_ports": "1", "b_device": "SW-01", "b_ports": "Gi1/0/1"}]}, "no device named"),
    ({"links": []}, "links is required"),
    ({**_one("F1", "Gi1/0/1"), "status": "decommissioned"}, "status must be"),
])
async def test_what_cannot_be_planned_says_why(db_session, admin_user, args, said) -> None:
    await _site(db_session)
    with pytest.raises(IPAMToolError, match=said):
        await _plan(db_session, admin_user, args)
    assert await _count(db_session) == 0


async def test_an_occupied_port_is_refused_when_planning_and_when_applying(db_session, admin_user) -> None:
    await _site(db_session)
    first = await _plan(db_session, admin_user, _one("F1", "Gi1/0/1"))
    second = await _plan(db_session, admin_user, _one("F1-2", "Gi1/0/7-8"))
    await call_tool(db_session, admin_user, "apply_cabling", {"ticket": first["ticket"]})
    with pytest.raises(IPAMToolError, match="port_occupied"):
        await _plan(db_session, admin_user, _one("F1", "Gi1/0/2"))
    with pytest.raises(IPAMToolError, match="port_occupied"):                       # 規劃之後才被別人接走：整批都不建
        await call_tool(db_session, admin_user, "apply_cabling", {"ticket": second["ticket"]})
    assert await _count(db_session) == 1


async def test_a_ticket_belongs_to_who_planned_it(db_session, admin_user) -> None:
    await _site(db_session)
    ticket = (await _plan(db_session, admin_user, _one("F1", "Gi1/0/1")))["ticket"]
    other = await _user(db_session)
    other.is_admin = True
    await db_session.flush()
    for who, t in ((other, ticket), (admin_user, "A" * 32), (admin_user, "../x")):
        with pytest.raises(IPAMToolError, match="ticket"):
            await call_tool(db_session, who, "apply_cabling", {"ticket": t})
        assert await describe_ticket(who, t) is None
    assert await _count(db_session) == 0


async def test_only_administrators_plan_and_apply(db_session) -> None:
    u = await _user(db_session)
    assert "apply_cabling" in MUTATING_TOOLS                                        # 唯讀 MCP 金鑰看不到、也不能用
    for name in ("plan_cabling", "apply_cabling", "get_rack_wiring"):
        assert await authorize_tool(db_session, u, name)


async def test_the_overview_lists_cables_and_free_ports(db_session, admin_user) -> None:
    await _site(db_session)
    t = (await _plan(db_session, admin_user, {**_one("F1", "Gi1/0/1", label="A-01"), "status": "connected"}))["ticket"]
    await call_tool(db_session, admin_user, "apply_cabling", {"ticket": t})
    r = await call_tool(db_session, admin_user, "get_rack_wiring", {"racks": ["r06"]})
    by = {d["device"]: d for d in r["devices"]}
    assert by["SW-01"]["connected"] == [{"port": "Gi1/0/1", "to": "PP-A01 F1", "cable": "A-01", "status": "connected"}]
    assert (by["SW-01"]["free_count"], by["SW-01"]["free_ports"][0]) == (15, "Gi1/0/2-16")
    assert by["PP-A01"]["free_ports"] == ["F2-16"]
    assert by["PP-A01"]["unregistered_sockets"][0] == "F17-24"                                      # 型號有、還沒登錄的孔
    json.dumps(r)
    assert "plan_cabling" in r["next_step"]                                                   # 模型看完清單要接著呼叫，不是用文字描述
    only = await call_tool(db_session, admin_user, "get_rack_wiring", {"racks": ["R06"], "device": "sw"})
    assert [d["device"] for d in only["devices"]] == ["SW-01"]
    with pytest.raises(IPAMToolError, match="rack not found"):
        await call_tool(db_session, admin_user, "get_rack_wiring", {"racks": ["R06", "zzz"]})


async def test_console_ports_are_listed_apart_and_pointed_out(db_session, admin_user) -> None:
    """主控台孔不可以混在空的網路孔裡：AI 會拿第一個去接（2027-01-01 正式站台試出來的）。"""
    _rack, _panel, sw, *_ = await _site(db_session)
    db_session.add_all([DevicePort(device_id=sw.id, name="Console", type="console"), DevicePort(device_id=sw.id, name="Gi1/0/100", type="network")])
    await db_session.commit()
    r = await call_tool(db_session, admin_user, "get_rack_wiring", {"racks": ["R06"], "device": "SW-01"})
    d = r["devices"][0]
    assert d["console_ports"] == ["Console"]
    assert (d["free_count"], d["free_ports"][:2], d["free_ports"][-1]) == (17, ["Gi1/0/1-16", "Gi1/0/100"], "Gi1/0/100")
    p = await _plan(db_session, admin_user, _one("F1", "Console"))
    assert p["warnings"] == ["PP-A01 F1 ↔ SW-01 Console: SW-01 Console is a console port"]
    assert (await describe_ticket(admin_user, p["ticket"]) or "").endswith("（其中 1 條的一端是主控台孔，請確認）")
    assert "warnings" not in await _plan(db_session, admin_user, _one("F1", "Gi1/0/2"))


async def test_the_confirmation_card_lists_the_real_pairs(db_session, admin_user) -> None:
    from app.services.ai import _describe_pending, _pending_mutations
    await _site(db_session)
    t = (await _plan(db_session, admin_user, _one("F1", "Gi1/0/1")))["ticket"]
    calls = [{"function": {"name": "apply_cabling", "arguments": {"ticket": t}}}]
    card = await _describe_pending(admin_user, _pending_mutations(calls))
    assert card[0]["title"] == "建立 1 條纜線（規劃中）：PP-A01 F1 ↔ SW-01 Gi1/0/1"


@pytest.mark.parametrize("text", ["Gi1/0/2-5", "Gi1/0/2-Gi1/0/5", "Gi1/0/2 - 1/0/5", "Gi1/0/2-0/5"])
async def test_ranges_may_repeat_the_front_part(db_session, admin_user, text) -> None:
    await _site(db_session)
    r = await _plan(db_session, admin_user, _one("F2-F5", text))
    assert [p["link"] for p in r["pairs"]] == [f"PP-A01 F{i} ↔ SW-01 Gi1/0/{i}" for i in range(2, 6)]


def test_runs_read_back_as_the_same_ports() -> None:
    from types import SimpleNamespace

    from app.mcp.cabling_tools import _Holes, _runs
    names = ["01", "02", "03", "09", "10", "11", "LAN", "MGMT", "PCIe3-1", "PCIe3-2", "PCIe3-3", "swp1", "swp2", "swp4s0"]
    got = _runs(names)
    assert got == ["01-03", "09-11", "LAN", "MGMT", "PCIe3-1-3", "swp1", "swp2", "swp4s0"]
    holes = _Holes(SimpleNamespace(name="x", id="d"), [SimpleNamespace(id=n, name=n, type="network", model_port=None) for n in names], None)
    assert [n for g in got for n, _ in holes.pick(g)] == names
    assert _runs([]) == []


async def test_a_plan_brings_the_confirmation_card_even_if_the_model_only_talks(db_session, admin_user, monkeypatch) -> None:
    """模型規劃完就用文字收尾，使用者等不到確認卡（2027-01-01 正式站台的模型試出來的）。"""
    from types import SimpleNamespace

    from app.services import ai
    from app.services.system_config import LLMConfig
    await _site(db_session)
    args = [_one("F1", "Gi1/0/1")]

    async def reply(*_a, **_k):
        call = {"message": {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "plan_cabling", "arguments": x}} for x in args]}}
        return SimpleNamespace(status_code=200, json=lambda: call, text="")

    async def cfg(_s):
        return LLMConfig(enabled=True, url="http://llm:11434", embedding_model="e", chat_model="m", timeout=30.0, provider="ollama", num_ctx=16384)

    @asynccontextmanager
    async def stream(*_a, **_k):
        async def lines():
            yield json.dumps({**(await reply()).json(), "done": True})
        yield SimpleNamespace(status_code=200, aiter_lines=lines)
    monkeypatch.setattr(ai, "_post_chat", reply)
    monkeypatch.setattr(ai, "_chat_stream", stream)
    monkeypatch.setattr("app.services.system_config.get_llm_config", cfg)
    ask = [{"role": "user", "content": "接起來"}]
    r = await ai.chat(db_session, user=admin_user, messages=ask)
    assert r["pending_actions"][0]["title"] == "建立 1 條纜線（規劃中）：PP-A01 F1 ↔ SW-01 Gi1/0/1"
    events = [e async for e in ai.chat_stream(db_session, user=admin_user, messages=ask)]                  # 對話視窗走串流
    assert (events[-1]["type"], events[-1]["actions"][0]["title"]) == ("pending_action", r["pending_actions"][0]["title"])
    assert await _count(db_session) == 0                                                                  # 按確認之前什麼都沒寫
    assert await call_tool(db_session, admin_user, "apply_cabling", r["pending_actions"][0]["args"])
    # 同一輪有一條規劃失敗：不附確認卡，讓模型先處理
    bad = await ai._run_tool_calls(db_session, admin_user, [{"function": {"name": "plan_cabling", "arguments": x}} for x in (_one("F2", "Gi1/0/2"), _one("F3", "nope"))])
    assert await ai._planned_actions(admin_user, bad, None) == []
    good = bad[:1]
    assert len(await ai._planned_actions(admin_user, good, None)) == 1
    assert await ai._planned_actions(admin_user, good, {"plan_cabling"}) == []                 # 不能寫入的情境
    assert await ai._planned_actions(await _user(db_session), good, None) == []                 # 別人的票
    assert await ai._planned_actions(admin_user, [{"name": "get_device", "content": good[0]["content"]}], None) == []


async def test_a_cable_type_written_as_the_label_is_the_type(db_session, admin_user) -> None:
    """「用 cat6a」被模型寫進線標，就會編成 cat7a、cat8a（2027-01-01 實測）。"""
    await _site(db_session)
    r = await _plan(db_session, admin_user, _one("F1-3", "Gi1/0/1-3", label="Cat6A"))
    assert not any("label" in p for p in r["pairs"])
    assert (await describe_ticket(admin_user, r["ticket"]) or "").startswith("建立 3 條纜線（規劃中，cat6a）：")
    await call_tool(db_session, admin_user, "apply_cabling", {"ticket": r["ticket"]})
    assert set((await db_session.execute(select(Cable.type))).scalars()) == {"cat6a"}


async def test_a_panel_registered_as_01_and_01_rear_is_the_same_hole_as_f01(db_session, admin_user) -> None:
    """型號庫套用時埠名是 01 與 01 (rear)：說 F10 要接到既有的 10，不可以再建一個 F10（2027-01-01 正式站台試出來的）。"""
    _rack, panel, *_ = await _site(db_session)
    twin = Device(name="PP-B01", type="patch_panel", rack_id=panel.rack_id, u_position=17, u_size=1, device_model_id=panel.device_model_id)
    db_session.add(twin)
    await db_session.flush()
    for i in range(1, 25):
        db_session.add_all([DevicePort(device_id=twin.id, name=f"{i:02}", type="front", position=i), DevicePort(device_id=twin.id, name=f"{i:02} (rear)", type="rear", position=i)])
    await db_session.commit()
    # 配線架的正面與背面互相對接（穿過面板），不是接了線
    mine = {p.name: p for p in (await db_session.execute(select(DevicePort).where(DevicePort.device_id == twin.id))).scalars()}
    for i in range(1, 25):
        a, b = mine[f"{i:02}"], mine[f"{i:02} (rear)"]
        a.peer_port_id, b.peer_port_id = b.id, a.id
    await db_session.commit()
    assert (await call_tool(db_session, admin_user, "get_device", {"name": "PP-B01"}))["free_ports"] == ["01-24", "01-24 (rear)"]
    p = await _plan(db_session, admin_user, {"links": [{"a_device": "PP-B01", "a_ports": "free:2", "b_device": "SW-01", "b_ports": "free:2"}]})
    assert p["pairs"][0]["link"] == "PP-B01 01 ↔ SW-01 Gi1/0/1"
    n = await _count(db_session, DevicePort)
    d = (await call_tool(db_session, admin_user, "get_rack_wiring", {"racks": ["R06"], "device": "PP-B01"}))["devices"][0]
    assert (d["free_ports"], d["free_count"], "unregistered_sockets" in d) == (["01-24", "01-24 (rear)"], 48, False)
    r = await _plan(db_session, admin_user, {"links": [{"a_device": "PP-B01", "a_ports": "F10, R11, 12-13 (rear)", "b_device": "SW-01", "b_ports": "Gi1/0/1-4"}]})
    assert [p["link"].split(" ↔ ")[0] for p in r["pairs"]] == ["PP-B01 10", "PP-B01 11 (rear)", "PP-B01 12 (rear)", "PP-B01 13 (rear)"]
    await call_tool(db_session, admin_user, "apply_cabling", {"ticket": r["ticket"]})
    assert await _count(db_session, DevicePort) == n
    # 直接用型號上的孔接（不經過 AI 工具）也一樣
    from app.services.wiring import End, connect_many
    sw = await db_session.scalar(select(DevicePort.id).where(DevicePort.name == "Gi1/0/9"))
    await connect_many(db_session, [{"a": End(device_id=twin.id, model_port="rear:20"), "b": End(port_id=sw), "label": None}],
                       {"type": None, "color": None, "length_m": None, "description": None, "status": "planned"})
    assert await _count(db_session, DevicePort) == n
    assert await db_session.scalar(select(DevicePort.model_port).where(DevicePort.device_id == twin.id, DevicePort.name == "20 (rear)")) == "rear:20"


async def test_a_full_rack_keeps_every_cable_and_says_what_was_left_out(db_session, admin_user) -> None:
    """整座機櫃的結果被對話的長度上限截斷，AI 就回答「這台沒有接線」（2027-01-01 實測）：線一定要在，省掉的是空孔。"""
    from app.services.ai import _TOOL_RESULT_CAP
    rack, *_ = await _site(db_session)
    for i in range(40):
        dev = Device(name=f"srv-with-a-long-name-{i:02}", type="server", rack_id=rack.id, u_position=1, u_size=1)
        db_session.add(dev)
        await db_session.flush()
        db_session.add_all([DevicePort(device_id=dev.id, name=f"slot{j}/ethernet{j * 7}", type="network") for j in range(1, 21)])
    await db_session.commit()
    t = (await _plan(db_session, admin_user, _one("F1-16", "Gi1/0/1-16", label="A-01")))["ticket"]
    await call_tool(db_session, admin_user, "apply_cabling", {"ticket": t})
    r = await call_tool(db_session, admin_user, "get_rack_wiring", {"racks": ["R06"]})
    assert len(json.dumps(r, ensure_ascii=False)) < _TOOL_RESULT_CAP
    assert "Every cable is listed" in r["note"]
    by = {d["device"]: d for d in r["devices"]}
    assert (len(by), by["SW-01"]["connected"][1], len(by["PP-A01"]["connected"])) == (42, "Gi1/0/2 → PP-A01 F2 [A-02] (planned)", 16)
    assert by["srv-with-a-long-name-39"]["free_count"] == 20
    assert len(r["devices_without_cables"]) == 40
    # 只問一台：空孔的名稱就有了
    one = await call_tool(db_session, admin_user, "get_rack_wiring", {"racks": ["R06"], "device": "name-39"})
    assert "slot1/ethernet7" in one["devices"][0]["free_ports"]
    assert by["PP-A01"].get("free_ports") is None                                            # 16 個都接了
    # 問一台：裝置明細與纜線清單都看得到線接到哪裡
    d = await call_tool(db_session, admin_user, "get_device", {"name": "SW-01"})
    assert next(p for p in d["ports"] if p["name"] == "Gi1/0/2")["cable"] == {"label": "A-02", "status": "planned", "to": "PP-A01 F2"}
    assert "cable" in next(p for p in d["ports"] if p["name"] == "Gi1/0/16")
    assert d["free_ports"] == []
    assert "slot1/ethernet7" in (await call_tool(db_session, admin_user, "get_device", {"name": "srv-with-a-long-name-39"}))["free_ports"]
    c = await call_tool(db_session, admin_user, "list_cables", {"device": "srv-with"})
    assert (c["count"], c["cables"]) == (0, [])
    assert (await call_tool(db_session, admin_user, "list_cables", {"device": "sw-01"}))["count"] == 16


async def test_a_port_with_a_known_neighbour_is_not_free(db_session, admin_user) -> None:
    """LLDP 等來源知道對面是誰、只是還沒登錄纜線：孔上其實有線，不可以當成空的去接。"""
    _rack, _panel, _sw, f, g = await _site(db_session)
    g[0].peer_port_id, f[0].peer_port_id = f[0].id, g[0].id
    await db_session.commit()
    d = (await call_tool(db_session, admin_user, "get_rack_wiring", {"racks": ["R06"], "device": "SW-01"}))["devices"][0]
    assert (d["free_ports"], d["free_count"], d["linked_without_cable"]) == (["Gi1/0/2-16"], 15, ["Gi1/0/1"])
    assert (await call_tool(db_session, admin_user, "get_device", {"name": "SW-01"}))["free_ports"] == ["Gi1/0/2-16"]
    r = await _plan(db_session, admin_user, _one("free", "free"))
    assert r["pairs"][0]["link"] == "PP-A01 F2 ↔ SW-01 Gi1/0/2"


async def test_free_picks_the_first_free_ports(db_session, admin_user) -> None:
    await _site(db_session)
    t = (await _plan(db_session, admin_user, _one("F1", "Gi1/0/1")))["ticket"]
    await call_tool(db_session, admin_user, "apply_cabling", {"ticket": t})
    r = await _plan(db_session, admin_user, _one("free:2", "free: 2", label="T-01"))
    assert [(p["link"], p["label"]) for p in r["pairs"]] == [("PP-A01 F2 ↔ SW-01 Gi1/0/2", "T-01"), ("PP-A01 F3 ↔ SW-01 Gi1/0/3", "T-02")]
    # 分兩筆寫也不會給到同一個孔
    r = await _plan(db_session, admin_user, {"links": [*_one("free", "free")["links"], *_one("free:1", "free:1")["links"]]})
    assert [p["link"] for p in r["pairs"]] == ["PP-A01 F2 ↔ SW-01 Gi1/0/2", "PP-A01 F3 ↔ SW-01 Gi1/0/3"]
    with pytest.raises(IPAMToolError, match=r"SW-01 has only 15 free port\(s\), 40 wanted"):
        await _plan(db_session, admin_user, _one("F1", "free:40"))


async def test_a_rack_name_given_as_the_device_points_to_the_right_tool(db_session, admin_user) -> None:
    await _site(db_session)
    with pytest.raises(IPAMToolError, match=r"r06 is a rack.*get_rack_wiring"):
        await call_tool(db_session, admin_user, "list_cables", {"device": "r06"})


async def test_cables_between_two_racks_are_named(db_session, admin_user) -> None:
    rack, _panel, sw, *_ = await _site(db_session)
    second = Rack(name="R07", location_id=rack.location_id, u_height=24)
    db_session.add(second)
    await db_session.flush()
    sw.rack_id = second.id
    await db_session.commit()
    t = (await _plan(db_session, admin_user, _one("F1", "Gi1/0/1", label="X-1")))["ticket"]
    await call_tool(db_session, admin_user, "apply_cabling", {"ticket": t})
    r = await call_tool(db_session, admin_user, "get_rack_wiring", {"racks": ["R06", "R07"]})
    assert (r["cables_between_racks"], r["cables_between_racks_count"]) == (["R06 PP-A01 F1 ↔ R07 SW-01 Gi1/0/1 [X-1]"], 1)
    assert "cables_between_racks" not in await call_tool(db_session, admin_user, "get_rack_wiring", {"racks": ["R07"]})


def test_a_very_long_answer_gives_numbers_and_says_so() -> None:
    from app.mcp.cabling_tools import MAX_CHARS, _shorten
    dev = {"type": "switch", "rack": "R1", "u": 1, "free_count": 3, "free_ports": ["1-3"], "connected": [{"port": f"Gi1/0/{i}", "to": f"SRV-{i} eth0", "status": "connected"} for i in range(1, 49)]}
    out, note = _shorten([{"device": f"SW-{i}", **dev} for i in range(40)], one_rack=False)
    assert out[7] == {"device": "SW-7", "rack": "R1", "u": 1, "free_count": 3, "cables": 48}
    assert note is not None
    assert note.startswith("Too long")
    assert len(json.dumps(out)) < MAX_CHARS
    assert _shorten([{"device": "SW-0", **dev}], one_rack=True)[1] is None


async def test_an_occupied_port_names_the_free_ones(db_session, admin_user) -> None:
    await _site(db_session)
    t = (await _plan(db_session, admin_user, _one("F1", "Gi1/0/1")))["ticket"]
    await call_tool(db_session, admin_user, "apply_cabling", {"ticket": t})
    with pytest.raises(IPAMToolError, match=r"free on SW-01: Gi1/0/2-16"):
        await _plan(db_session, admin_user, _one("F2", "Gi1/0/1"))


def test_labels_count_up() -> None:
    assert _labels("A-09", 3) == ["A-09", "A-10", "A-11"]
    assert _labels("uplink", 2) == ["uplink-1", "uplink-2"]
    assert _labels(" ", 2) == [None, None]
