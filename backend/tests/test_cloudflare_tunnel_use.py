"""Cloudflare Tunnel 的應用：對外開放服務、公開名稱、對外路徑、異常偵測、通知、AI 整理。

拉取與解讀在 test_cloudflare_tunnel.py；這裡直接建資料列。
"""
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from app.models.cloudflare import CfTunnel, CfTunnelIngress, CfTunnelRoute
from app.models.dns import DNSServer
from app.models.notification import Notification
from app.models.system_setting import SystemSetting
from app.services import public_dns as pd
from app.services import public_dns_audit as audit
from app.services import tunnel_alert
from app.services.anomaly import _item_fingerprint, detect_external_exposure, detect_new_exposure
from app.services.cloudflare_tunnel import load, parse_service
from app.services.exposure_path import build_paths
from app.services.fw_lookup import attack_surface
from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

from tests.test_public_dns import WAN1, _cf, _fw, _host, _nat

pytestmark = pytest.mark.anyio

T1, T2 = "11111111-2222-4333-8444-555555555555", "66666666-7777-4888-8999-aaaaaaaaaaaa"
OK = {"tunnel": {"ok": True}}


def cname(name: str, tid: str = T1) -> tuple[str, str, str, bool]:
    return (name, "CNAME", f"{tid}.cfargotunnel.com", True)


async def _tunnel(db, server: DNSServer, rules: list[tuple[str | None, str]], *, tid=T1, name="hq", status="healthy",
                  connectors=None, routes=(), config_ok=True, access=(), **kw) -> CfTunnel:
    """`rules`：[(主機名稱[/路徑], service)]；`access` 是要登入才看得到的名稱。"""
    server.feature_status = server.feature_status or OK
    t = CfTunnel(server_id=server.id, tunnel_id=tid, account_id="acc1", name=name, status=status, config_ok=config_ok,
                 connectors=connectors if connectors is not None else [], **kw)
    db.add(t)
    await db.flush()
    for i, (h, svc) in enumerate(rules):
        scheme, host, port = parse_service(svc)
        hn, _, path = (h or "").partition("/")
        db.add(CfTunnelIngress(tunnel_ref=t.id, position=i, hostname=hn or None, path=f"/{path}" if path else None,
                               service=svc, scheme=scheme, host=host, port=port, access_required=hn in access))
    db.add_all(CfTunnelRoute(tunnel_ref=t.id, network=n) for n in routes)
    await db.flush()
    return t


def _via(items: list[dict[str, Any]], via="tunnel") -> list[dict[str, Any]]:
    return [i for i in items if i["via"] == via]


# ── 對外開放服務 ──────────────────────────────────────────────────────

async def test_services_behind_a_tunnel_are_part_of_the_surface(db_session) -> None:
    ipa = await _host(db_session, hostname="wiki01")
    s = await _cf(db_session, [cname("wiki.example.com")])
    await _tunnel(db_session, s, [
        ("wiki.example.com/docs", "http://10.20.0.5:8080"), ("unknown.example.net", "https://10.20.0.99:8443"),
        ("local.example.net", "http://localhost:3000"), ("unused.example.com", "http://10.20.0.5:81"),
        ("test.example.net", "hello_world"), (None, "http_status:404")], access=("wiki.example.com",))
    rows = {i["name"]: i for i in _via(await attack_surface(db_session))}
    assert set(rows) == {"wiki.example.com/docs", "unknown.example.net", "local.example.net"}, \
        "沒有名稱用到的、測試頁與固定狀態碼都不是開口"
    w = rows["wiki.example.com/docs"]
    assert (w["firewall"], w["source"], w["port"], w["protocol"]) == ("hq", "cloudflare", 8080, "tcp")
    assert w["identity"]["ip_id"] == str(ipa.id) and w["identity"]["registered"] is True
    assert [n["name"] for n in w["public_names"]] == ["wiki.example.com"]
    assert (w["tunnel"]["up"], w["tunnel"]["access"], w["tunnel"]["resolved_by"]) == (True, True, "address")
    assert rows["unknown.example.net"]["identity"]["registered"] is False, "寫明位址、IPAM 沒有：未登錄"
    assert rows["local.example.net"]["identity"]["registered"] is None, "不知道 cloudflared 在哪台：不是未登錄"


async def test_internal_dns_names_are_not_credited_to_the_tunnel(db_session) -> None:
    """內部 DNS 指向主機的名稱走不到 tunnel；同一台的 NAT 開口照常帶名稱。"""
    from tests.test_public_dns import _internal
    ipa = await _host(db_session, hostname="wiki01")
    await _internal(db_session, [("wiki.corp.example", "10.20.0.5")])
    fw = await _fw(db_session, {WAN1: ["wan"]})
    db_session.add(_nat(fw, ipa, 443))
    s = await _cf(db_session, [cname("wiki.example.com")])
    await _tunnel(db_session, s, [("wiki.example.com", "http://10.20.0.5:8080")])
    items = await attack_surface(db_session)
    assert _via(items)[0]["identity"]["fqdns"] == []
    assert "wiki.corp.example" in str(_via(items, "nat")[0]["identity"]["fqdns"])
    assert not _via(items, "nat")[0].get("public_names"), "tunnel 的名稱不會被配到 NAT"


async def test_a_disabled_integration_adds_nothing(db_session) -> None:
    await _host(db_session)
    s = await _cf(db_session, [cname("wiki.example.com")], enabled=False)
    await _tunnel(db_session, s, [("wiki.example.com", "http://10.20.0.5:8080")])
    assert _via(await attack_surface(db_session)) == []


async def test_a_wildcard_name_publishes_the_specific_services_below_it(db_session) -> None:
    await _host(db_session)
    s = await _cf(db_session, [cname("*.example.com"), ("own.example.com", "A", WAN1, False)])
    await _tunnel(db_session, s, [("app.example.com", "http://10.20.0.5:80"), ("own.example.com", "http://10.20.0.5:81")])
    [t] = await load(db_session)
    assert {x.hostname: x.published for x in t.services} == {"app.example.com": True, "own.example.com": False}, \
        "自己有紀錄的名稱不走萬用字元"


async def test_public_names_of_a_host_include_the_ones_through_a_tunnel(db_session) -> None:
    ipa = await _host(db_session)
    s = await _cf(db_session, [cname("wiki.example.com")])
    await _tunnel(db_session, s, [("wiki.example.com", "http://10.20.0.5:8080")], status="down")
    [n] = await pd.names_for_host(db_session, "10.20.0.5", ipa.id)
    assert (n["name"], n["via"], n["tunnel"], n["tunnel_up"], n["address"], n["ports"]) == (
        "wiki.example.com", "tunnel", "hq", False, None, [8080])


async def test_the_exposure_path_goes_through_cloudflare_to_the_host(db_session) -> None:
    web = await _host(db_session)
    conn = await _host(db_session, ip="10.21.0.9", cidr="10.21.0.0/24", hostname="cfd01")
    s = await _cf(db_session, [cname("a.example.com"), cname("b.example.com")])
    t = await _tunnel(db_session, s, [("a.example.com", "http://10.20.0.5:8080"), ("b.example.com", "http://10.20.0.5:8080"),
                                      ("c.example.net", "http://10.20.0.5:9090")],
                      host_ip_id=conn.id, access=("a.example.com",))
    s.feature_status = {"access": {"ok": True}}
    await db_session.flush()
    paths = {p["id"]: p for p in await build_paths(db_session, SimpleNamespace(is_admin=True), web)}
    assert set(paths) == {f"tunnel:{t.id}:8080", f"tunnel:{t.id}:9090"}, "同一個埠的名稱併成一條"
    p = paths[f"tunnel:{t.id}:8080"]
    assert [h["kind"] for h in p["hops"]] == ["internet", "cloudflare", "tunnel", "cloudflared", "target"]
    assert p["hops"][1]["names"] == ["a.example.com", "b.example.com"]
    assert p["hops"][1]["access"] is False, "其中一個不用登入就算不用"
    assert p["hops"][3]["hostname"] == "cfd01" and p["via"] == "tunnel" and p["nat_id"] is None
    t.host_ip_id = web.id
    await db_session.flush()
    assert "cloudflared" not in [h["kind"] for h in (await build_paths(db_session, SimpleNamespace(is_admin=True), web))[0]["hops"]], "同一台就不重複畫"


async def test_the_external_dns_view_names_the_tunnel(db_session) -> None:
    from app.services.external_dns import view
    await _host(db_session)
    s = await _cf(db_session, [cname("wiki.example.com"), cname("gone.example.com", T2)])
    await _tunnel(db_session, s, [("wiki.example.com", "http://10.20.0.5:8080")])
    v = {k: i["public"] for k, i in (await view(db_session))["names"].items()}
    assert (v["wiki.example.com"]["tunnel_name"], v["wiki.example.com"]["tunnel_up"]) == ("hq", True)
    assert v["gone.example.com"]["tunnel_name"] is None and v["gone.example.com"]["tunnel"] == T2


async def test_war_room_counts_services_by_risk(db_session) -> None:
    """以前讀錯欄位，這幾個數字永遠是 0。"""
    from app.services.warroom.anomalies import _evidence
    ipa = await _host(db_session)
    fw = await _fw(db_session, {WAN1: ["wan"]})
    db_session.add_all([_nat(fw, ipa, 443), _nat(fw, ipa, 3389)])
    await db_session.flush()
    e = await _evidence(db_session)
    assert e["total"] == 2 and sum(e["counts"].values()) == 2, e
    assert e["sensitive"] == 0 and e["counts"]["port_guess"] == 2, "只有埠號：猜的，不算敏感服務"


async def test_ai_summary_knows_the_tunnel_and_the_missing_login(db_session) -> None:
    from app.services.attack_surface_ai import surface_facts
    from app.services.surface_service import enrich
    await _host(db_session)
    s = await _cf(db_session, [cname("wiki.example.com"), cname("hr.example.com")])
    s.feature_status = {"access": {"ok": True}}
    await _tunnel(db_session, s, [("wiki.example.com", "http://10.20.0.5:8080"), ("hr.example.com", "http://10.20.0.5:8081"),
                                  ("x.example.net", "http://localhost:1")], access=("hr.example.com",))
    f = surface_facts(await enrich(db_session, await attack_surface(db_session)))
    assert "Cloudflare Tunnel hq" in str(f["by_firewall"])
    assert [h in str(f["tunnel_no_access"]) for h in ("wiki.example.com", "hr.example.com")] == [True, False]
    assert not f["tunnel_access_unknown"]
    # token 讀不到 Access：不可以對模型說「不用登入」
    s.feature_status = {"access": {"ok": False}}
    await db_session.flush()
    f = surface_facts(await enrich(db_session, await attack_surface(db_session)))
    assert not f["tunnel_no_access"] and str(f["tunnel_access_unknown"]).count("wiki.example.com") >= 1


# ── 異常偵測 ──────────────────────────────────────────────────────────

async def test_a_tunnel_counts_as_exposure(db_session) -> None:
    ipa = await _host(db_session)
    s = await _cf(db_session, [cname("wiki.example.com")])
    await _tunnel(db_session, s, [("wiki.example.com", "http://10.20.0.5:8080")])
    rows = [r for r in await detect_external_exposure(db_session) if r.get("ip_address_id") == str(ipa.id)]
    assert rows and rows[0]["rules"][0]["type"] == "tunnel" and rows[0]["rules"][0]["interface"] == "hq"


async def test_a_newly_connected_source_is_learned_quietly(db_session) -> None:
    """token 剛補上 Tunnel 權限：既有的服務是「剛看到」，不是「剛開的」。過了學習期，新的才報。"""
    ipa = await _host(db_session)
    fw = await _fw(db_session, {WAN1: ["wan"]})
    db_session.add(_nat(fw, ipa, 443))
    s = await _cf(db_session, [cname("wiki.example.com"), cname("new.example.com"), cname("me.example.com")])
    await db_session.flush()
    assert await detect_new_exposure(db_session) == []
    t = await _tunnel(db_session, s, [("wiki.example.com", "http://10.20.0.5:8080")])
    assert await detect_new_exposure(db_session) == [], "剛接上的來源"

    db_session.add(_nat(fw, ipa, 22))
    await db_session.flush()
    assert [r["ports"] for r in await detect_new_exposure(db_session)] == [["tcp/22"]], "早就在看的來源照報"

    row = await db_session.get(SystemSetting, "attack_surface_baseline")
    assert f"cf:{s.id}" in row.value["origins"]
    row.value["origins"][f"cf:{s.id}"] = (datetime.now(UTC) - timedelta(days=2)).isoformat()
    flag_modified(row, "value")
    db_session.add_all([
        CfTunnelIngress(tunnel_ref=t.id, position=5, hostname="new.example.com", service="http://10.20.0.5:9000",
                        scheme="http", host="10.20.0.5", port=9000),
        CfTunnelIngress(tunnel_ref=t.id, position=6, hostname="me.example.com", service="http://localhost:3000",
                        scheme="http", host="localhost", port=3000)])
    await db_session.flush()
    out = await detect_new_exposure(db_session)
    assert any("tcp/9000" in r["ports"] for r in out)
    [nohost] = [r for r in out if r["ip"] is None]
    assert nohost["name"] == "me.example.com", "對不到主機的用名稱認"
    assert len({_item_fingerprint(r) for r in out}) == len(out)


async def test_rows_without_an_address_can_be_stored_as_observations(db_session) -> None:
    from app.services import anomaly
    s = await _cf(db_session, [cname("a.example.com"), cname("b.example.com")])
    await detect_new_exposure(db_session)
    await _tunnel(db_session, s, [])
    row = await db_session.get(SystemSetting, "attack_surface_baseline")
    row.value["origins"] = {f"cf:{s.id}": None}
    flag_modified(row, "value")
    t = (await db_session.execute(select(CfTunnel))).scalar_one()
    db_session.add_all([CfTunnelIngress(tunnel_ref=t.id, position=i, hostname=h, service="http://localhost:80",
                                        scheme="http", host="localhost", port=80)
                        for i, h in enumerate(("a.example.com", "b.example.com"))])
    await db_session.flush()
    out = await detect_new_exposure(db_session)
    assert sorted(r["name"] for r in out) == ["a.example.com", "b.example.com"]
    assert len({anomaly._item_fingerprint(r) for r in out}) == 2, "兩個名稱是兩件事"
    await anomaly.attach_liveness(db_session, {"external_exposure": out})   # 沒有位址也不會壞


async def _kinds(db) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for r in await audit.findings(db):
        out.setdefault(r["kind"], []).append(r)
    return out


async def test_tunnel_problems_are_listed(db_session) -> None:
    await _fw(db_session, {WAN1: ["wan"]})
    s = await _cf(db_session, [cname("wiki.example.com"), cname("typo.example.com"), cname("gone.example.com", T2)])
    await _tunnel(db_session, s, [("wiki.example.com", "http://10.20.0.5:8080"), (None, "http_status:404")], connectors=[
        {"id": "c1", "version": "2026.11.0", "origin_ip": WAN1}, {"id": "c2", "version": "2020.1.2", "origin_ip": "192.0.2.50"}])
    k = await _kinds(db_session)
    assert [r["name"] for r in k["tunnel_missing"]] == ["gone.example.com"]
    assert [r["name"] for r in k["tunnel_no_rule"]] == ["typo.example.com"]
    assert [(r["name"], r["value"]) for r in k["tunnel_foreign"]] == [("hq", "192.0.2.50")]
    assert [r["value"] for r in k["cloudflared_old"]] == ["2020.1.2"]
    assert "tunnel_down" not in k
    assert all(r["detail_key"] == f"anomaly.pdns.{r['kind']}" for rs in k.values() for r in rs)


async def test_what_could_not_be_read_is_not_a_problem(db_session) -> None:
    s = await _cf(db_session, [cname("wiki.example.com"), cname("gone.example.com", T2)])
    await _tunnel(db_session, s, [], config_ok=False)
    s.feature_status = {"tunnel": {"ok": True, "partial": True}}
    await db_session.flush()
    assert await _kinds(db_session) == {}, "有帳號讀不到：tunnel 可能在那裡；服務清單讀不到：不能說沒有對應"
    s.feature_status = {"tunnel": {"ok": False}}
    await db_session.flush()
    assert await _kinds(db_session) == {}


async def test_a_wildcard_name_with_specific_rules_is_covered(db_session) -> None:
    s = await _cf(db_session, [cname("*.example.com")])
    await _tunnel(db_session, s, [("app.example.com", "http://10.20.0.5"), (None, "http_status:404")])
    assert await _kinds(db_session) == {}


async def test_a_tunnel_that_is_down_is_one_problem_whatever_uses_it(db_session) -> None:
    s = await _cf(db_session, [cname("a.example.com"), cname("b.example.com")])
    t = await _tunnel(db_session, s, [("a.example.com", "http://10.20.0.5"), ("b.example.com", "http://10.20.0.5")], status="down")
    await _tunnel(db_session, s, [], tid=T2, name="empty", status="inactive")
    [r] = (await _kinds(db_session))["tunnel_down"]
    assert r["names"] == ["a.example.com", "b.example.com"] and r["value"] == "down"
    before = _item_fingerprint(r)
    t.status = "inactive"
    await db_session.flush()
    assert _item_fingerprint((await _kinds(db_session))["tunnel_down"][0]) == before, "不再通知一次"


async def test_tunnel_problems_are_found_without_any_dns_record(db_session) -> None:
    s = await _cf(db_session, [])
    await _tunnel(db_session, s, [], status="down", routes=("10.20.0.0/24",))
    assert list(await _kinds(db_session)) == ["tunnel_down"]


@pytest.mark.parametrize(("ver", "months"), [("2025.12.1", 12), ("2024.6.0", 30), ("2026.12.0", 0), ("DEV", None),
                                             (None, None), ("2026.13.0", None)])
def test_version_age(ver, months) -> None:
    assert audit._version_age(ver, date(2026, 12, 23)) == months


# ── 通知 ──────────────────────────────────────────────────────────────

async def _sent(db) -> list[Notification]:
    return list((await db.execute(select(Notification).where(Notification.title_key.like("notif.tunnel_%"))
                                  .order_by(Notification.created_at))).scalars())


async def test_notified_once_when_a_tunnel_goes_down_and_once_when_it_is_back(db_session, admin_user) -> None:
    s = await _cf(db_session, [cname("a.example.com")])
    t = await _tunnel(db_session, s, [("a.example.com", "http://10.20.0.5")])
    assert await tunnel_alert.check_tunnels(db_session) == 0
    t.status = "down"
    await db_session.flush()
    assert [await tunnel_alert.check_tunnels(db_session) for _ in range(4)] == [0, 1, 0, 0]
    s.feature_status = {"tunnel": {"ok": False}}
    t.status = "healthy"
    await db_session.flush()
    assert await tunnel_alert.check_tunnels(db_session) == 0, "讀不到的時候不能說恢復"
    s.feature_status = OK
    await db_session.flush()
    assert await tunnel_alert.check_tunnels(db_session) == 1
    n = await _sent(db_session)
    assert [x.title_key for x in n] == ["notif.tunnel_down", "notif.tunnel_up"]
    assert n[0].params["names"] == "a.example.com" and n[0].link == "/attack-surface?tab=tunnel"


async def test_unused_and_never_connected_tunnels_are_not_notified(db_session, admin_user) -> None:
    s = await _cf(db_session, [cname("b.example.com", T2)])
    await _tunnel(db_session, s, [], status="down")
    await _tunnel(db_session, s, [("b.example.com", "http://10.20.0.5")], tid=T2, name="new", status="inactive")
    assert [await tunnel_alert.check_tunnels(db_session) for _ in range(3)] == [0, 0, 0]


async def test_maintenance_of_the_cloudflared_host_mutes_it(db_session, admin_user) -> None:
    from app.models.maintenance import MaintenanceScope, MaintenanceSuppression, MaintenanceWindow
    from app.services.maintenance import invalidate
    host = await _host(db_session)
    s = await _cf(db_session, [cname("a.example.com")])
    await _tunnel(db_session, s, [("a.example.com", "http://10.20.0.5")], status="down", host_ip_id=host.id)
    now = datetime.now(UTC)
    w = MaintenanceWindow(title="m", starts_at=now - timedelta(hours=1), ends_at=now + timedelta(hours=1),
                          behavior="mute", created_by=admin_user.id)
    db_session.add(w)
    await db_session.flush()
    db_session.add(MaintenanceScope(window_id=w.id, scope_type="ip", object_id=host.id))
    await db_session.flush()
    invalidate(db_session)
    assert [await tunnel_alert.check_tunnels(db_session) for _ in range(3)] == [0, 0, 0]
    sup = (await db_session.execute(select(MaintenanceSuppression))).scalars().all()
    assert [x.event for x in sup] == ["tunnel.down"]
    await db_session.delete(w)
    await db_session.flush()
    invalidate(db_session)
    assert [await tunnel_alert.check_tunnels(db_session) for _ in range(2)] == [0, 1], "維護結束還斷著就發"


# ── IP 變更評估 ──────────────────────────────────────────────────────

def _impact(res, prefix="dns.tunnel") -> list[tuple[str, dict[str, Any], str]]:
    return sorted(((f.rule_id, {k: v for k, v in f.params.items() if k not in ("server", "tunnel", "address")},
                    f.strength or f.rule.strength) for f in res.findings if f.rule_id.startswith(prefix)),
                  key=lambda x: (x[0], str(x[1])))


async def test_changing_an_address_lists_the_tunnel_services_that_use_it(db_session, admin_user) -> None:
    from tests.test_change_impact_engine import _dns, _run
    ipa = await _host(db_session, hostname="wiki.corp.example")
    await _dns(db_session, [("wiki.corp.example", "A", "10.20.0.5")], zone="corp.example")
    s = await _cf(db_session, [cname("wiki.example.com"), cname("api.example.com")])
    await _tunnel(db_session, s, [("wiki.example.com", "http://10.20.0.5:8080"), ("api.example.com/v1", "http://wiki.corp.example:81"),
                                  ("other.example.com", "http://10.20.0.99"), (None, "http_status:404")],
                  routes=["10.20.0.0/24", "10.20.0.5/32"])
    res = await _run(db_session, admin_user, ipa, "10.20.0.77")
    assert _impact(res) == [
        ("dns.tunnel_route", {"network": "10.20.0.5/32"}, "explicit"),
        ("dns.tunnel_service", {"name": "wiki.example.com", "service": "http://10.20.0.5:8080"}, "explicit"),
        ("dns.tunnel_service_name", {"name": "api.example.com/v1", "service": "http://wiki.corp.example:81"}, "explicit")]


async def test_a_route_that_does_not_cover_the_new_address_is_listed(db_session, admin_user) -> None:
    from tests.test_change_impact_engine import _net, _run
    ipa = await _host(db_session)
    await _net(db_session, "10.30.0.0/24")
    s = await _cf(db_session, [])
    await _tunnel(db_session, s, [], routes=["10.20.0.0/24", "10.0.0.0/8", "192.168.0.0/16"])
    res = await _run(db_session, admin_user, ipa, "10.30.0.7")
    assert [p["network"] for _, p, _ in _impact(res)] == ["10.20.0.0/24"]


async def test_changing_the_host_that_runs_cloudflared_affects_every_published_name(db_session, admin_user) -> None:
    from tests.test_change_impact_engine import _run
    ipa = await _host(db_session, hostname="edge")
    s = await _cf(db_session, [cname("a.example.com"), cname("b.example.com")])
    t = await _tunnel(db_session, s, [("a.example.com", "http://localhost:80"), ("b.example.com", "http://10.20.0.99")], name="edge")
    res = await _run(db_session, admin_user, ipa, "10.20.0.77")
    # 名稱相同是推定的；使用者指定之後就是確定的
    assert _impact(res) == [("dns.tunnel_host", {"names": "a.example.com, b.example.com", "count": 2}, "inferred")]
    t.host_ip_id = ipa.id
    res = await _run(db_session, admin_user, ipa, "10.20.0.77")
    assert [x[2] for x in _impact(res)] == ["explicit"]


async def _device_host(db, name: str):
    from app.models.device import Device
    d = Device(name=name, type="server")
    db.add(d)
    await db.flush()
    return d


async def test_node_downtime_lists_the_public_names_that_go_down(db_session, admin_user) -> None:
    """登錄服務是選用的；公開名稱會不會連不到不用登錄就知道。"""
    from tests.test_change_impact_m2 import _run as run_m2
    dev = await _device_host(db_session, "app-01")
    ipa = await _host(db_session, hostname="app-01")
    ipa.device_id = dev.id
    fw = await _fw(db_session, {WAN1: ["wan"]})
    db_session.add(_nat(fw, ipa, 443))
    s = await _cf(db_session, [("www.example.com", "A", WAN1, True), cname("wiki.example.com"), cname("both.example.com"),
                               cname("else.example.com")])
    t = await _tunnel(db_session, s, [("wiki.example.com", "http://10.20.0.5:8080"), ("both.example.com/a", "http://10.20.0.5"),
                                      ("both.example.com", "http://10.20.0.99"), ("else.example.com", "http://10.20.0.99")])
    res = await run_m2(db_session, admin_user, dev, "node_downtime", mode="direct")
    assert _impact(res, "service.public_name") == [
        ("service.public_name_down", {"name": "wiki.example.com", "via": "Cloudflare Tunnel hq"}, "explicit"),
        ("service.public_name_down", {"name": "www.example.com", "via": "NAT"}, "explicit"),
        ("service.public_name_unverified", {"name": "both.example.com", "via": "Cloudflare Tunnel hq"}, "explicit")]
    # cloudflared 就跑在這台：整條 tunnel 的名稱都連不到；別台也有一份 cloudflared 時不說死
    t.host_ip_id = ipa.id
    res = await run_m2(db_session, admin_user, dev, "node_downtime", mode="direct")
    assert {p["name"]: r.rpartition("_")[2] for r, p, _ in _impact(res, "service.public_name")} == {
        "www.example.com": "down", "wiki.example.com": "down", "both.example.com": "down", "else.example.com": "down"}
    t.connectors = [{"id": "c1", "version": "2026.11.0"}, {"id": "c2", "version": "2026.11.0"}]
    res = await run_m2(db_session, admin_user, dev, "node_downtime", mode="direct")
    assert {p["name"]: r.rpartition("_")[2] for r, p, _ in _impact(res, "service.public_name")} == {
        "www.example.com": "down", "wiki.example.com": "down", "both.example.com": "unverified", "else.example.com": "unverified"}


async def test_no_public_dns_means_no_public_name_findings(db_session, admin_user) -> None:
    from tests.test_change_impact_m2 import _run as run_m2
    dev = await _device_host(db_session, "app-01")
    ipa = await _host(db_session)
    ipa.device_id = dev.id
    res = await run_m2(db_session, admin_user, dev, "node_downtime", mode="direct")
    assert _impact(res, "service.public_name") == []
