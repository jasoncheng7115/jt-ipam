"""FortiGate SD-WAN（services/fortigate_sdwan.py，Beta：依 Fortinet 文件實作、尚未實機驗證）。

health-check 的回應照抄 Fortinet 管理指南「SLA monitoring using the REST API」的範例；設定是依 CLI 參考組出來的
（見 tests/fixtures/fortigate_sdwan/README.md）。守門的是：讀不到設定不清資料、讀不到狀態只缺即時值、
6.2 的舊端點退回、ADVPN 捷徑各自一列、只發 GET。
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import pytest
from app.models.fortigate import FortiGateFirewall, FortiGateSdwanHealth, FortiGateSdwanMember, FortiGateSdwanRule
from app.services import fortigate as fgt
from app.services import fortigate_sdwan as svc
from sqlalchemy import select

pytestmark = pytest.mark.anyio

FX = Path(__file__).parent / "fixtures" / "fortigate_sdwan"
CONFIG = json.loads((FX / "sdwan_config.json").read_text())["results"]
HEALTH = json.loads((FX / "health_check.json").read_text())["results"]


class FakeFGT:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.config: Any = CONFIG
        self.health: Any = HEALTH
        self.fail: dict[str, fgt.FortiGateError] = {}

    async def __call__(self, fw: Any, path: str, *, vdom: Any = None, **_kw: Any) -> Any:
        self.calls.append((path, vdom))
        if path in self.fail:
            raise self.fail[path]
        if path in (svc.EP_SDWAN, svc.EP_SDWAN_LEGACY):
            return self.config
        if path == svc.EP_SDWAN_HEALTH:
            return self.health
        raise AssertionError(path)


@pytest.fixture
def fake(monkeypatch) -> FakeFGT:
    f = FakeFGT()
    monkeypatch.setattr(fgt, "_api_get", f)
    return f


async def _fw(db) -> FortiGateFirewall:
    fw = FortiGateFirewall(name=f"fgt-{uuid.uuid4().hex[:6]}", api_url="https://192.0.2.9",
                           api_token_enc=b"x", api_token_nonce=b"x")
    db.add(fw)
    await db.flush()
    return fw


def test_parse_config_from_cli_reference_shape() -> None:
    cfg = svc.parse_config(CONFIG)
    assert cfg is not None
    assert cfg["zones"] == ["virtual-wan-link", "overlay"]
    by = {m["seq_num"]: m for m in cfg["members"]}
    assert by[1]["gateway"] is None                       # 0.0.0.0 是動態閘道，不是位址
    assert by[3]["gateway"] == "203.0.113.1"
    assert by[4]["enabled"] is False
    checks = {h["name"]: h for h in cfg["health_checks"]}
    assert checks["ping"]["members"] == ["spoke11-p1", "spoke12-p1"]
    assert checks["Default_DNS"]["server"] == "192.0.2.53 192.0.2.54"   # CLI 的引號拿掉
    assert checks["ping"]["sla"] == [{"id": 1, "latency": 200, "jitter": 50, "packetloss": 5}]
    rules = {r["rule_id"]: r for r in cfg["rules"]}
    assert rules[2]["members"] == ["port1", "port2"]
    assert rules[1]["health_checks"] == ["ping"]
    assert rules[1]["dst"] == "HQ-subnets"


def test_members_zero_means_all_and_unrecognised_config_is_none() -> None:
    cfg = svc.parse_config({"members": [{"seq-num": 1, "interface": "wan1"}, {"seq-num": 2, "interface": "wan2"}],
                            "health-check": [{"name": "hc", "members": [{"seq-num": 0}]}]})
    assert cfg is not None
    assert cfg["health_checks"][0]["members"] == ["wan1", "wan2"]
    assert svc.parse_config({"something": "else"}) is None
    assert svc.parse_config("<html>") is None


def test_parse_health_documented_example_with_advpn_shortcuts() -> None:
    rows = svc.parse_health(HEALTH)
    assert rows is not None
    by = {r["interface"]: r for r in rows}
    assert set(by) == {"spoke11-p1", "spoke11-p1_0", "spoke12-p1", "spoke12-p1_0"}
    assert by["spoke11-p1_0"]["parent"] == "spoke11-p1"
    assert by["spoke11-p1"]["status"] == "up"
    assert by["spoke11-p1"]["latency_ms"] == 0.134
    assert by["spoke11-p1"]["sla_met"] == [1]
    assert by["spoke11-p1"]["state_changed_at"] is not None
    assert by["spoke11-p1_0"]["state_changed_at"] is None  # 0＝沒有變過
    assert svc.parse_health({}) == []
    assert svc.parse_health(["x"]) is None


async def test_sync_writes_members_health_and_rules(db_session, fake) -> None:
    fw = await _fw(db_session)
    counts = await svc.sync_sdwan(db_session, fw, ["root"])
    await db_session.flush()
    assert counts["sdwan_members"] == 4
    assert counts["sdwan_rules"] == 2
    assert "sdwan_notes" not in counts
    assert all(path in (svc.EP_SDWAN, svc.EP_SDWAN_HEALTH) for path, _v in fake.calls)
    health = {(h.name, h.interface): h for h in (await db_session.execute(
        select(FortiGateSdwanHealth).where(FortiGateSdwanHealth.firewall_id == fw.id))).scalars()}
    assert health[("ping", "spoke12-p1_0")].parent == "spoke12-p1"
    assert health[("ping", "spoke11-p1")].server == "10.10.10.10"
    # 設定裡有、狀態沒回報的成員也列出（狀態空白＝沒回報，不是 down）
    assert health[("Default_DNS", "port1")].status is None
    assert health[("Default_DNS", "port1")].protocol == "dns"


async def test_config_unreadable_keeps_previous_data(db_session, fake) -> None:
    fw = await _fw(db_session)
    await svc.sync_sdwan(db_session, fw, ["root"])
    fake.fail[svc.EP_SDWAN] = fgt.FortiGateError("403", code="fgt_403")
    with pytest.raises(fgt.FortiGateError):
        await svc.sync_sdwan(db_session, fw, ["root"])
    await db_session.flush()
    n = len((await db_session.execute(select(FortiGateSdwanMember).where(
        FortiGateSdwanMember.firewall_id == fw.id))).scalars().all())
    assert n == 4


async def test_health_unreadable_keeps_config_update_and_last_state(db_session, fake) -> None:
    fw = await _fw(db_session)
    await svc.sync_sdwan(db_session, fw, ["root"])
    fake.fail[svc.EP_SDWAN_HEALTH] = fgt.FortiGateError("timeout", code="fgt_transport")
    fake.config = {**CONFIG, "service": CONFIG["service"][:1]}
    counts = await svc.sync_sdwan(db_session, fw, ["root"])
    await db_session.flush()
    assert counts["sdwan_rules"] == 1                       # 設定照樣更新
    assert counts["sdwan_notes"]
    kept = (await db_session.execute(select(FortiGateSdwanHealth).where(
        FortiGateSdwanHealth.firewall_id == fw.id, FortiGateSdwanHealth.interface == "spoke11-p1"))).scalars().one()
    assert kept.status == "up"                              # 上一次的即時值留著
    rules = (await db_session.execute(select(FortiGateSdwanRule).where(
        FortiGateSdwanRule.firewall_id == fw.id))).scalars().all()
    assert [r.name for r in rules] == ["to-hq"]


async def test_fortios_62_falls_back_to_virtual_wan_link(db_session, fake) -> None:
    fw = await _fw(db_session)
    fake.fail[svc.EP_SDWAN] = fgt.FortiGateError("404", code="fgt_http", status=404)
    counts = await svc.sync_sdwan(db_session, fw, ["root"])
    assert counts["sdwan_members"] == 4
    assert (svc.EP_SDWAN_LEGACY, "root") in fake.calls


async def test_sdwan_disabled_is_zero_rows_not_an_error(db_session, fake) -> None:
    fw = await _fw(db_session)
    fake.config = {"status": "disable", "zone": [{"name": "virtual-wan-link"}], "members": [],
                   "health-check": [], "service": []}
    counts = await svc.sync_sdwan(db_session, fw, ["root"])
    assert counts == {"sdwan_members": 0, "sdwan_health": 0, "sdwan_rules": 0}
    assert all(path != svc.EP_SDWAN_HEALTH for path, _v in fake.calls)   # 沒有成員就不問狀態


async def test_api_view_returns_sdwan(client, auth_headers, db_session, fake) -> None:
    fw = await _fw(db_session)
    await svc.sync_sdwan(db_session, fw, ["root"])
    await db_session.commit()
    r = await client.get(f"/api/v1/fortigate/{fw.id}/sdwan", headers=auth_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert [m["interface"] for m in body["members"]] == ["spoke11-p1", "spoke12-p1", "port1", "port2"]
    assert {h["name"] for h in body["health"]} == {"ping", "Default_DNS"}
    assert [x["name"] for x in body["rules"]] == ["to-hq", "internet"]


# ─────────────────── IP 變更評估 ───────────────────

async def test_change_impact_finds_sdwan_gateway_source_and_probe(db_session, admin_user) -> None:
    from datetime import UTC, datetime

    from tests.test_change_impact_engine import _ip, _net, _run
    sub = await _net(db_session)
    gw = await _ip(db_session, sub, "198.51.100.1")
    probe = await _ip(db_session, sub, "198.51.100.53")
    fw = FortiGateFirewall(name=f"fgt-{uuid.uuid4().hex[:6]}", api_url="https://192.0.2.9", api_token_enc=b"x",
                           api_token_nonce=b"x", last_sync_at=datetime.now(UTC))
    db_session.add(fw)
    await db_session.flush()
    db_session.add(FortiGateSdwanMember(firewall_id=fw.id, vdom="root", seq_num=3, interface="port1",
                                        gateway="198.51.100.1", source="198.51.100.53"))
    db_session.add(FortiGateSdwanHealth(firewall_id=fw.id, vdom="root", name="Default_DNS", interface="port1",
                                        server="192.0.2.53 198.51.100.53", protocol="dns"))
    db_session.add(FortiGateSdwanHealth(firewall_id=fw.id, vdom="root", name="Default_DNS", interface="port2",
                                        server="192.0.2.53 198.51.100.53", protocol="dns"))
    # 字串包含但不是同一個位址（198.51.100.5 是 198.51.100.53 的前綴）
    db_session.add(FortiGateSdwanHealth(firewall_id=fw.id, vdom="root", name="other", interface="port1",
                                        server="198.51.100.530.example"))
    await db_session.flush()

    res = await _run(db_session, admin_user, gw, "198.51.100.254")
    found = [f for f in res.findings if f.rule_id == "fw.sdwan_gateway"]
    assert len(found) == 1
    assert found[0].rule.severity == "critical"
    assert found[0].params["interface"] == "port1"

    res = await _run(db_session, admin_user, probe, "198.51.100.250")
    rules = [f.rule_id for f in res.findings]
    assert rules.count("fw.sdwan_source") == 1
    assert rules.count("fw.sdwan_health_server") == 1          # 同一個 health-check 在兩個成員上只列一次
    hc = next(f for f in res.findings if f.rule_id == "fw.sdwan_health_server")
    assert hc.params["health_check"] == "Default_DNS"

    fw.sync_sdwan = False                                       # 關掉就不是這台的能力
    await db_session.flush()
    res = await _run(db_session, admin_user, gw, "198.51.100.254")
    assert not [f for f in res.findings if f.rule_id.startswith("fw.sdwan")]
