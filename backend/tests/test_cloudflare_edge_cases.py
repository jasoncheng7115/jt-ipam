"""Cloudflare 整合在不順的情況下不可以說錯話：帳號看不到了、讀不完、資料過期、兩個整合讀到同一條 tunnel、
整合換了類型；以及幾個容易誤判的公開 DNS 狀況。

規則本身在 test_cloudflare_tunnel(_use).py、test_cloudflare_security.py、test_public_dns.py。
"""
from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from app.models.audit import AuditLog
from app.models.cloudflare import CfAccessApp, CfTunnel, CfTunnelIngress, DNSPublicChange
from app.models.dns import DNSServer, DNSZone
from app.models.external_dns import ExternalDnsResult
from app.services import cloudflare as cf
from app.services import cloudflare_tunnel as ct
from app.services import dns_sync, tunnel_alert
from app.services import external_dns as ed
from app.services import public_dns_audit as audit
from app.services.cloudflare_access import AccessIndex
from app.services.exposure_path import build_paths
from app.services.fw_lookup import attack_surface
from sqlalchemy import func, select

from tests.test_cloudflare_dns import TOKEN, bad, ok, rec
from tests.test_cloudflare_security import _app, app_row, pack, security
from tests.test_cloudflare_tunnel import (  # noqa: F401 — srv 是 fixture
    BASE,
    T1,
    T2,
    A,
    one,
    page,
    server,
    setup,
    srv,
    tunnel,
)
from tests.test_cloudflare_tunnel_use import OK, _kinds, _tunnel, cname
from tests.test_external_dns_round import SETTINGS, world  # noqa: F401 — world 是 fixture
from tests.test_public_dns import WAN1, _cf, _fw, _host, _nat

pytestmark = pytest.mark.anyio

B = f"{BASE}/accounts/acc2"
OLD = datetime.now(UTC) - timedelta(days=3)


async def _rows(session, model) -> list:
    return list((await session.execute(select(model))).scalars())


# ── 帳號看不到了、只讀到一部分 ────────────────────────────────────────

async def test_an_account_the_token_no_longer_sees_is_cleaned_up(db_session, srv) -> None:  # noqa: F811
    """token 換成只看得到另一個帳號的：原本帳號的 tunnel 與應用程式不可以永遠留著。"""
    setup(srv)
    security(srv, apps=[app_row("a1", "Wiki", "wiki.example.com")])
    srv.route("GET", f"{BASE}/accounts", ok([{"id": "acc1", "name": "One"}, {"id": "acc2", "name": "Two"}]))
    srv.route("GET", f"{B}/cfd_tunnel", page([tunnel(T2, "branch", "down")]))
    srv.route("GET", f"{B}/cfd_tunnel/{T2}/configurations", one({"config": {"ingress": []}}))
    srv.route("GET", f"{B}/teamnet/routes", page([]))
    srv.route("GET", f"{B}/access/apps", ok([app_row("b1", "Branch", "b.example.com")]))
    s = await server(db_session, srv)
    await dns_sync.pull_server(db_session, s)
    assert {t.tunnel_id for t in await _rows(db_session, CfTunnel)} == {T1, T2}
    assert {a.app_id for a in await _rows(db_session, CfAccessApp)} == {"a1", "b1"}

    # 列帳號失敗、或沒有權限列帳號：不知道 acc2 還在不在，留著
    for reply, partial in ((bad(500, 1, "boom"), True), (bad(403, 10000, "Authentication error"), False)):
        srv.route("GET", f"{BASE}/accounts", reply)
        await dns_sync.pull_server(db_session, s)
        assert {t.tunnel_id for t in await _rows(db_session, CfTunnel)} == {T1, T2}
        assert {a.app_id for a in await _rows(db_session, CfAccessApp)} == {"a1", "b1"}
        for key in ("tunnel", "access"):
            assert bool(s.feature_status[key].get("partial")) is partial, f"{key}：帳號清單讀不到就不是完整的"
            assert ("accounts" in [p["what"] for p in s.feature_status[key]["problems"]]) is partial

    srv.route("GET", f"{BASE}/accounts", ok([{"id": "acc1", "name": "One"}]))
    await dns_sync.pull_server(db_session, s)
    assert {t.tunnel_id for t in await _rows(db_session, CfTunnel)} == {T1}
    assert {a.app_id for a in await _rows(db_session, CfAccessApp)} == {"a1"}
    assert len(await _rows(db_session, CfTunnelIngress)) == 2


async def test_an_account_the_token_may_not_read_is_a_missing_permission(db_session, srv) -> None:  # noqa: F811
    """9109 的另一種意思：token 是好的，只是看不到這個帳號。說成「token 無效」會讓人重建一把好的 token。"""
    setup(srv)
    srv.route("GET", f"{A}/cfd_tunnel", bad(403, 9109, "Unauthorized to access requested resource"))
    s = await server(db_session, srv)
    await dns_sync.pull_server(db_session, s)
    assert s.feature_status["tunnel"]["code"] == "cloudflare_denied"
    assert s.last_error is None
    with pytest.raises(cf.CloudflareError) as ei:
        await cf.CloudflareClient(token=TOKEN, api_url=srv.url + BASE).get("/accounts/acc1/cfd_tunnel")
    assert ei.value.code == "cloudflare_denied"


# ── 一條一條讀的部分 ─────────────────────────────────────────────────

async def test_connectors_and_services_share_one_budget_and_take_turns(db_session, srv, monkeypatch) -> None:  # noqa: F811
    monkeypatch.setattr(ct, "MAX_CONFIGS_PER_RUN", 2)
    ids = [f"0000000{i}-2222-4333-8444-555555555555" for i in range(4)]
    rows = [tunnel(t, f"t{i}") for i, t in enumerate(ids)]
    for r in rows:
        del r["connections"]
    setup(srv, tunnels=rows)
    for i, t in enumerate(ids):
        srv.route("GET", f"{A}/cfd_tunnel/{t}/connections", one([
            {"id": f"c{i}", "version": "2026.11.0", "conns": [{"colo_name": "tpe01", "origin_ip": "198.51.100.4"}]}]))
        # t0 的服務清單一直讀不到：不可以每次都排在最前面，把後面的擠掉
        srv.route("GET", f"{A}/cfd_tunnel/{t}/configurations",
                  bad(500, 1, "boom") if i == 0 else one({"config": {"ingress": [{"service": "http_status:404"}]}}))
    s = await server(db_session, srv)

    def asked() -> list[str]:
        got = [q["path"].rsplit("/", 2)[1:] for q in srv.requests if q["path"].endswith(("/connections", "/configurations"))]
        srv.requests.clear()
        return [f"t{ids.index(t)}:{what[:4]}" for t, what in got]

    await dns_sync.pull_server(db_session, s)
    assert asked() == ["t0:conn", "t0:conf", "t1:conn", "t1:conf"]
    await dns_sync.pull_server(db_session, s)
    assert asked() == ["t2:conn", "t2:conf", "t3:conn", "t3:conf"]
    got = {t.name: (len(t.connectors), t.config_ok) for t in await _rows(db_session, CfTunnel)}
    assert got == {"t0": (1, False), "t1": (1, True), "t2": (1, True), "t3": (1, True)}


async def test_connectors_that_cannot_be_read_this_time_are_kept(db_session, srv) -> None:  # noqa: F811
    row = tunnel()
    del row["connections"]
    setup(srv, tunnels=[row])
    path = f"{A}/cfd_tunnel/{T1}/connections"
    srv.route("GET", path, one([{"id": "c9", "version": "2026.11.0", "conns": [{"origin_ip": "198.51.100.4"}]}]))
    s = await server(db_session, srv)
    await dns_sync.pull_server(db_session, s)
    srv.route("GET", path, bad(500, 1, "boom"))
    await dns_sync.pull_server(db_session, s)
    [t] = await _rows(db_session, CfTunnel)
    assert [c["id"] for c in t.connectors] == ["c9"], "讀不到不等於沒有連線端"
    assert s.feature_status["tunnel"]["problems"]
    srv.route("GET", f"{A}/cfd_tunnel", page([tunnel(status="down")]))
    await dns_sync.pull_server(db_session, s)
    assert t.connectors == [], "確定斷線的就清掉"


# ── 太久沒確認的資料 ─────────────────────────────────────────────────

def test_how_old_is_too_old() -> None:
    now = datetime.now(UTC)
    hourly = DNSServer(name="a", type="cloudflare", sync_interval_seconds=3600)
    weekly = DNSServer(name="b", type="cloudflare", sync_interval_seconds=7 * 86400)
    assert not cf.is_stale(now - timedelta(hours=20), cf.stale_before(hourly)), "同步週期短的至少給一天"
    assert cf.is_stale(now - timedelta(hours=30), cf.stale_before(hourly))
    assert not cf.is_stale(now - timedelta(days=20), cf.stale_before(weekly))
    assert cf.is_stale(now - timedelta(days=22), cf.stale_before(weekly))
    assert not cf.is_stale(None, cf.stale_before(hourly))
    for st, want in (({"ok": True}, True), ({"ok": True, "checked_at": now.isoformat()}, True), ({"ok": False}, False),
                     ({"ok": True, "checked_at": OLD.isoformat()}, False), ({"ok": True, "checked_at": "x"}, True),
                     ({"ok": True, "partial": True}, True), (None, False)):
        hourly.feature_status = {"tunnel": st}
        assert cf.feature_ok(hourly, "tunnel") is want, st
    hourly.feature_status = {"tunnel": {"ok": True, "partial": True}}
    assert cf.feature_ok(hourly, "tunnel", whole=True) is False


async def test_a_status_that_has_not_been_confirmed_for_days_is_unknown(db_session, admin_user) -> None:
    """同步停了三天：不說它正常，也不說它斷了，也不說恢復。"""
    ipa = await _host(db_session)
    s = await _cf(db_session, [cname("a.example.com"), cname("gone.example.com", T2)])
    t = await _tunnel(db_session, s, [("a.example.com", "http://10.20.0.5")], status="down", last_seen_at=datetime.now(UTC))
    assert [await tunnel_alert.check_tunnels(db_session) for _ in range(2)] == [0, 1]
    s.feature_status = {"tunnel": {"ok": True, "checked_at": OLD.isoformat()}}
    for status in ("healthy", "down"):
        t.status, t.last_seen_at = status, OLD
        await db_session.flush()
        [v] = await ct.load(db_session)
        assert (v.status, v.up) == ("unknown", None)
        assert await tunnel_alert.check_tunnels(db_session) == 0
        assert not {"tunnel_down", "tunnel_missing"} & set(await _kinds(db_session))
        [p] = [p for p in await build_paths(db_session, SimpleNamespace(is_admin=True), ipa) if p["id"].startswith("tunnel:")]
        assert p["hops"][1].get("up") is None
    t.status, t.last_seen_at, s.feature_status = "healthy", datetime.now(UTC), OK
    await db_session.flush()
    assert await tunnel_alert.check_tunnels(db_session) == 1, "再讀到的時候才說恢復"


async def test_an_application_not_seen_for_days_protects_nothing(db_session) -> None:
    s = await _cf(db_session, [("wiki.example.com", "A", WAN1, True)])
    s.feature_status = {"access": {"ok": True, "checked_at": OLD.isoformat()}}
    a = _app(s, "wiki.example.com", "Wiki")
    a.last_seen_at = OLD
    db_session.add(a)
    await db_session.flush()
    assert (await AccessIndex.load(db_session)).of("wiki.example.com", s.id) is None, "不知道，不說有也不說沒有"


@pytest.mark.parametrize(("reply", "known"), [(bad(403, 9109, "Invalid access token"), False), (bad(500, 1, "boom"), True)])
async def test_a_dead_token_stops_the_old_conclusions(db_session, srv, reply, known) -> None:  # noqa: F811
    setup(srv)
    security(srv, apps=[app_row("a1", "Wiki", "wiki.example.com")])
    s = await server(db_session, srv)
    await dns_sync.pull_server(db_session, s)
    assert (await AccessIndex.load(db_session)).of("other.example.com", s.id).kind == "none"
    srv.route("GET", f"{BASE}/zones", reply)
    with pytest.raises(Exception, match=r"token|boom"):
        await dns_sync.pull_server(db_session, s)
    await db_session.refresh(s)
    assert {k: v["ok"] for k, v in s.feature_status.items()} == dict.fromkeys(("tunnel", "access", "zone_tls"), known)
    assert ((await AccessIndex.load(db_session)).of("other.example.com", s.id) is not None) is known


# ── 兩個整合讀到同一條 ───────────────────────────────────────────────

async def test_the_freshest_copy_of_a_tunnel_wins(db_session) -> None:
    a = await _cf(db_session, [], name="cf-a")
    b = await _cf(db_session, [], name="cf-b", zone="example.net")
    now = datetime.now(UTC)
    await _tunnel(db_session, a, [("a.example.com", "http://10.20.0.5")], status="down", last_seen_at=OLD)
    tb = await _tunnel(db_session, b, [], status="healthy", last_seen_at=now, config_ok=False)
    [v] = await ct.load(db_session)
    assert (v.server, v.status) == ("cf-b", "healthy"), "舊的那一份狀態是三天前的"
    a_row = (await db_session.execute(select(CfTunnel).where(CfTunnel.server_id == a.id))).scalar_one()
    a_row.last_seen_at, a_row.status = now, "healthy"
    await db_session.flush()
    assert (await ct.load(db_session))[0].server == "cf-a", "一樣新就用讀得到服務清單的"
    a.feature_status = {"tunnel": {"ok": False}}
    await db_session.flush()
    assert (await ct.load(db_session))[0].id == tb.id


async def test_the_chosen_host_belongs_to_the_tunnel_not_the_integration(client, auth_headers, db_session) -> None:
    ipa = await _host(db_session, hostname="edge1")
    rows = []
    for name, zone_ in (("cf-a", "example.com"), ("cf-b", "example.net")):
        s = await _cf(db_session, [], name=name, zone=zone_)
        rows.append(await _tunnel(db_session, s, []))
    await db_session.commit()
    refs, host_id = [r.id for r in rows], ipa.id
    for ref, value in ((refs[0], str(host_id)), (refs[1], None)):
        r = await client.patch(f"/api/v1/cloudflare/tunnels/{ref}", headers=auth_headers, json={"host_ip_id": value})
        assert r.status_code == 200, r.text
        db_session.expire_all()
        got = (await db_session.execute(select(CfTunnel.host_ip_id))).scalars().all()
        assert [str(x) if x else None for x in got] == [value, value]
    # 只有一筆有指定（先後加入的整合）：換成另一筆讀到時指定不可以不見
    (await db_session.get(CfTunnel, refs[0])).host_ip_id = host_id
    await db_session.commit()
    for best in refs:
        for x in refs:
            (await db_session.get(CfTunnel, x)).config_ok = x == best
        await db_session.flush()
        [v] = await ct.load(db_session)
        assert (v.id, v.host.ip_id, v.host_by) == (best, host_id, "manual")


async def test_switching_between_integrations_does_not_notify_again(db_session, admin_user) -> None:
    now = datetime.now(UTC)
    ts = []
    for name, zone_ in (("cf-a", "example.com"), ("cf-b", "example.net")):
        s = await _cf(db_session, [], name=name, zone=zone_)
        ts.append(await _tunnel(db_session, s, [], status="down", last_seen_at=now, routes=("10.20.0.0/24",)))
    assert [await tunnel_alert.check_tunnels(db_session) for _ in range(2)] == [0, 1]
    for i in (0, 1):
        ts[i].config_ok, ts[1 - i].config_ok = False, True
        await db_session.flush()
        assert [await tunnel_alert.check_tunnels(db_session) for _ in range(3)] == [0, 0, 0]


async def test_connector_addresses_are_judged_per_family(db_session) -> None:
    """只知道我方的 IPv4：連線端用 IPv6 出去很正常，不可以說「不是我方的位址」。"""
    await _fw(db_session, {WAN1: ["wan"], "2001:db8:1::1": ["wan"]})
    s = await _cf(db_session, [])
    await _tunnel(db_session, s, [], connectors=[{"id": "c4", "origin_ip": "192.0.2.50"}, {"id": "c6", "origin_ip": "2001:db8:99::5"}])
    assert {c.id: c.foreign for c in (await ct.load(db_session))[0].connectors} == {"c4": True, "c6": False}


async def test_the_chosen_range_decides_for_ipv6(db_session, admin_user) -> None:
    await ed.save_settings(db_session, {**SETTINGS, "public_ranges": ["2001:db8:1::/48"]}, user_id=admin_user.id)
    s = await _cf(db_session, [])
    await _tunnel(db_session, s, [], connectors=[{"id": "ours", "origin_ip": "2001:db8:1::5"}, {"id": "not", "origin_ip": "2001:db8:99::5"},
                                                 {"id": "v4", "origin_ip": "192.0.2.50"}])
    assert {c.id: c.foreign for c in (await ct.load(db_session))[0].connectors} == {"ours": False, "not": True, "v4": False}


# ── 容易誤判的公開 DNS 狀況 ──────────────────────────────────────────

async def test_what_is_not_a_dangling_cname(db_session) -> None:
    names = [("nodata.example.com", False), ("proxied.example.com", True), ("_acme-challenge.example.com", False),
             ("s1._domainkey.example.com", False)]
    await _cf(db_session, [(n, "CNAME", "x.vendor.example", p) for n, p in names])
    db_session.add_all([ExternalDnsResult(fqdn=n, resolver="r1", rcode="NODATA" if n.startswith("nodata") else "NXDOMAIN",
                                          a=[], aaaa=[], authoritative=False) for n, _ in names])
    await db_session.flush()
    assert "dangling_cname" not in await _kinds(db_session)


@pytest.mark.parametrize(("zones", "want"), [
    (["sub.example.com"], []), (["sub.example.com", "example.com"], ["sub.example.com"]), (["example.com.tw"], ["example.com.tw"]),
    (["mail.example.com.tw"], []), (["example.tw"], ["example.tw"])])
async def test_a_subdomain_without_its_parent_is_not_said_to_lack_dmarc(db_session, zones, want) -> None:
    """DMARC 沿用上層網域的：上層在別的地方管、這裡沒有同步，就不知道有沒有。"""
    for i, z in enumerate(zones):
        await _cf(db_session, [(z, "MX", f"10 mail.{z}", False), (z, "TXT", "v=spf1 mx -all", False)] if i == 0 else
                  [(z, "TXT", "v=spf1 -all", False)], zone=z, name=f"cf{i}")
    assert [r["name"] for r in (await _kinds(db_session)).get("mail_no_dmarc", [])] == want


async def test_encryption_switched_off_is_its_own_problem(db_session, srv) -> None:  # noqa: F811
    """模式是「關閉」：訪客到 Cloudflare 就沒有加密，經 Tunnel 的名稱也一樣；不是「後半段明文」。"""
    setup(srv, records=[rec("www.example.com", "A", WAN1, proxied=True),
                        rec("wiki.example.com", "CNAME", f"{T1}.cfargotunnel.com", proxied=True)])
    security(srv, ssl="off")
    s = await server(db_session, srv)
    await dns_sync.pull_server(db_session, s)
    k = await _kinds(db_session)
    assert [r["names"] for r in k["tls_off"]] == [["wiki.example.com", "www.example.com"]]
    assert not {"origin_plaintext", "edge_cert_missing"} & set(k)


@pytest.mark.parametrize(("status", "days", "missing"), [
    ("pending_expiration", 5, False), ("pending_deletion", 60, False), ("pending_expiration", -1, True),
    ("pending_validation", 80, True)])
async def test_a_certificate_being_replaced_still_works(db_session, srv, status, days, missing) -> None:  # noqa: F811
    setup(srv, records=[rec("www.example.com", "A", WAN1, proxied=True)])
    security(srv, certs=[pack("example.com", "*.example.com", days=days, status=status)])
    s = await server(db_session, srv)
    await dns_sync.pull_server(db_session, s)
    k = await _kinds(db_session)
    assert ("edge_cert_missing" in k) is missing
    assert "edge_cert_expiring" not in k


async def test_two_applications_with_the_same_name_are_kept_apart(db_session) -> None:
    s = await _cf(db_session, [("a.example.com", "A", WAN1, True), ("b.example.com", "A", WAN1, True)])
    s.feature_status = {"access": {"ok": True}}
    for i, h in enumerate(("a.example.com", "b.example.com")):
        a = _app(s, h, "Site", "bypass")
        a.app_id = f"id{i}"
        db_session.add(a)
    await db_session.flush()
    got = {r["id"]: r["names"] for r in await audit.findings(db_session) if r["kind"] == "access_bypass"}
    assert got == {"access_bypass:id0": ["a.example.com"], "access_bypass:id1": ["b.example.com"]}


# ── 筆數上限 ─────────────────────────────────────────────────────────

async def test_the_limit_on_nat_and_rules_does_not_push_out_tunnel_services(db_session) -> None:
    ipa = await _host(db_session)
    fw = await _fw(db_session, {WAN1: ["wan"]})
    db_session.add_all([_nat(fw, ipa, 1000 + i) for i in range(5)])
    s = await _cf(db_session, [cname("wiki.example.com")])
    await _tunnel(db_session, s, [("wiki.example.com", "http://10.20.0.5:8080")])
    rows = await attack_surface(db_session, limit=3)
    assert [r["via"] for r in rows] == ["nat"] * 3 + ["tunnel"]


async def test_names_beyond_the_limit_take_turns_and_keep_their_answers(db_session, admin_user, world, monkeypatch) -> None:  # noqa: F811
    """上限 2、共 5 個名稱：每輪換沒查過的，沒輪到的留著上一次的答案，三輪之後每個都有。"""
    monkeypatch.setattr(ed, "MAX_NAMES", 2)
    names = [f"n{i}.example.com" for i in range(4)]
    await _cf(db_session, [(n, "A", WAN1, False) for n in names])
    world["answers"].update({n: ["203.0.113.10"] for n in names})
    await ed.save_settings(db_session, SETTINGS, user_id=admin_user.id)
    await db_session.commit()
    for want in (["www.example.com", names[0]], ["www.example.com", names[1]], ["www.example.com", names[2]],
                 ["www.example.com", names[3]], ["www.example.com", names[0]]):
        world["asked"].clear()
        out = await ed.run_round(db_session)
        await db_session.commit()
        assert sorted(world["asked"]) == sorted(want), "防火牆上看得到的名稱每一輪都查"
        assert (out["names"], out["total"], out["truncated"], out["changed"]) == (2, 5, True, 0)
    got = set((await db_session.execute(select(ExternalDnsResult.fqdn))).scalars())
    assert got == {"www.example.com", *names}
    # 名稱拿掉了：舊答案也拿掉，就算這輪沒有輪到它
    from app.models.dns import DNSRecord
    r = (await db_session.execute(select(DNSRecord).where(DNSRecord.name == names[2]))).scalar_one()
    await db_session.delete(r)
    await db_session.commit()
    await ed.run_round(db_session)
    assert set((await db_session.execute(select(ExternalDnsResult.fqdn))).scalars()) == {"www.example.com", *names} - {names[2]}


# ── 整合換了類型 ─────────────────────────────────────────────────────

async def test_what_was_read_goes_away_when_the_integration_changes_sides(client, auth_headers, db_session) -> None:
    """公開 DNS 換成內部 DNS：公開的名稱不可以變成內部紀錄，Tunnel 不可以還在圖上。只換內部的種類不清。"""
    s = await _cf(db_session, [cname("wiki.example.com")])
    s.last_sync_at, s.last_error = datetime.now(UTC), "x"
    await _tunnel(db_session, s, [("wiki.example.com", "http://10.20.0.5")])
    db_session.add(_app(s, "wiki.example.com", "Wiki"))
    db_session.add(DNSPublicChange(server_id=s.id, zone="example.com", name="a.example.com", type="A", change="added",
                                   after={"values": ["203.0.113.1"], "proxied": False}))
    await db_session.commit()
    sid = s.id

    async def left() -> list[int]:
        db_session.expire_all()
        return [await db_session.scalar(select(func.count()).select_from(m).where(m.server_id == sid))
                for m in (CfTunnel, CfAccessApp, DNSZone, DNSPublicChange)]
    assert await left() == [1, 1, 1, 1]
    r = await client.patch(f"/api/v1/dns/servers/{sid}", headers=auth_headers, json={
        "type": "powerdns", "api_url": "https://pdns.example.com:8081", "api_key": "k"})
    assert r.status_code == 200, r.text
    assert await left() == [0, 0, 0, 1], "異動歷史是發生過的事，留著"
    await db_session.refresh(s)
    assert (s.feature_status, s.last_sync_at, s.last_error) == (None, None, None)
    log = (await db_session.execute(select(AuditLog).where(
        AuditLog.object_id == str(sid)).order_by(AuditLog.id.desc()).limit(1))).scalar_one()
    assert json.loads(json.dumps(log.diff))["type"] == {"from": "cloudflare", "to": "powerdns"}

    db_session.add(DNSZone(server_id=sid, name="corp.local", type="forward"))
    await db_session.commit()
    r = await client.patch(f"/api/v1/dns/servers/{sid}", headers=auth_headers, json={"type": "technitium"})
    assert r.status_code == 200, r.text
    assert (await left())[2] == 1


async def test_tunnels_left_on_a_server_that_is_no_longer_cloudflare_are_ignored(db_session) -> None:
    from app.services.topology_cloudflare import any_tunnel
    s = DNSServer(name="was-cf", type="powerdns", enabled=True, api_url="https://192.0.2.8", id=uuid.uuid4())
    db_session.add(s)
    await db_session.flush()
    await _tunnel(db_session, s, [("a.example.com", "http://10.20.0.5")])
    assert await ct.load(db_session) == []
    assert await any_tunnel(db_session) is False
