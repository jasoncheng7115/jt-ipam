"""Cloudflare Access（要不要先登入）、網域在邊緣的 TLS、公開 DNS 的異動歷史，以及用到它們的異常與 API。

API 的欄位照 Cloudflare 公開的 OpenAPI 文件；比對規則照 Access 的 application paths 與 policies 說明。
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from app.models.cloudflare import CfAccessApp, CfTunnel, CfZoneSecurity, DNSPublicChange
from app.models.dns import DNSServer, DNSZone
from app.models.notification import Notification
from app.services import cloudflare_access as ca
from app.services import dns_sync
from app.services import public_dns as pd
from app.services import public_dns_audit as audit
from app.services.cloudflare_access import AccessIndex, App, classify, host_match
from app.services.cloudflare_tunnel import load
from app.services.exposure_path import build_paths
from app.services.fw_lookup import attack_surface
from sqlalchemy import func, select

from tests.isoinsight_mock import json_resp
from tests.test_cloudflare_dns import bad, ok, rec, zone
from tests.test_cloudflare_tunnel import BASE, A, server, setup, srv  # noqa: F401 — srv 是 fixture
from tests.test_cloudflare_tunnel_use import T1, _tunnel, cname
from tests.test_public_dns import WAN1, _cf, _fw, _host, _nat

pytestmark = pytest.mark.anyio

LOGIN = [{"name": "Staff", "decision": "allow", "precedence": 1, "include": [{"email_domain": {"domain": "example.com"}}]}]
BYPASS = [{"name": "Open", "decision": "bypass", "precedence": 1, "include": [{"everyone": {}}]}]
Z = f"{BASE}/zones/z1"


def one(result: Any):
    return json_resp({"success": True, "errors": [], "messages": [], "result": result})


def app_row(aid: str, name: str, *hosts: str, policies=LOGIN, typ="self_hosted", **kw) -> dict[str, Any]:
    return {"id": aid, "name": name, "type": typ, "domain": hosts[0] if hosts else None,
            "self_hosted_domains": list(hosts), "policies": policies, "session_duration": "24h", **kw}


def security(srv, *, apps=(), ssl="strict", tls="1.2", https="on", certs=()):  # noqa: F811
    srv.route("GET", f"{A}/access/apps", ok(list(apps)))
    for key, value in (("ssl", ssl), ("min_tls_version", tls), ("always_use_https", https)):
        srv.route("GET", f"{Z}/settings/{key}", one({"id": key, "value": value, "editable": False}))
    srv.route("GET", f"{Z}/ssl/certificate_packs", ok(list(certs)))


def pack(*hosts: str, days: int = 80, status="active", typ="universal") -> dict[str, Any]:
    end = (datetime.now(UTC) + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"id": f"p-{hosts[0]}-{days}", "type": typ, "status": status, "hosts": list(hosts),
            "certificate_authority": "google", "certificates": [
                {"id": "c1", "hosts": list(hosts), "issuer": "GoogleTrustServices", "status": "active", "expires_on": end}]}


async def _pull(session, s) -> dict[str, int]:
    out = await dns_sync.pull_server(session, s)
    await session.refresh(s)
    return out


# ── 讀取 Access ──────────────────────────────────────────────────────

async def test_access_apps_are_read_and_removed_with_the_same_token(db_session, srv) -> None:  # noqa: F811
    setup(srv)
    security(srv, apps=[
        app_row("a1", "Wiki", "Wiki.example.com"), app_row("a2", "Link", "https://x.example.com", typ="bookmark"),
        app_row("a3", "Admin", "app.example.com/Admin", policies=BYPASS, destinations=[
            {"type": "public", "uri": "ops.example.com"}, {"type": "private", "cidr": "10.0.0.0/8"}])])
    s = await server(db_session, srv)
    await _pull(db_session, s)
    st = s.feature_status["access"]
    assert (st["ok"], st["apps"], st["problems"]) == (True, 2, [])
    got = {a.app_id: a for a in (await db_session.execute(select(CfAccessApp))).scalars()}
    assert set(got) == {"a1", "a3"}, "書籤不擋任何連線"
    assert got["a1"].hosts == ["wiki.example.com"] and got["a1"].protection == "login"
    assert got["a3"].hosts == ["app.example.com/Admin", "ops.example.com"] and got["a3"].protection == "bypass"
    assert got["a1"].session_duration == "24h"

    srv.route("GET", f"{A}/access/apps", ok([app_row("a1", "Wiki 2", "wiki.example.com")]))
    await _pull(db_session, s)
    rows = (await db_session.execute(select(CfAccessApp))).scalars().all()
    assert [(a.app_id, a.name) for a in rows] == [("a1", "Wiki 2")]


@pytest.mark.parametrize("reply,code", [(bad(403, 10000, "Authentication error"), "cloudflare_denied"),
                                        (bad(500, 1234, "boom"), "cloudflare_http")])
async def test_without_the_access_permission_dns_still_works_and_old_apps_stay(db_session, srv, reply, code) -> None:  # noqa: F811
    setup(srv)
    security(srv, apps=[app_row("a1", "Wiki", "wiki.example.com")])
    s = await server(db_session, srv)
    await _pull(db_session, s)
    srv.route("GET", f"{A}/access/apps", reply)
    out = await _pull(db_session, s)
    assert out["pulled_records"] == 1 and s.last_error is None
    assert (s.feature_status["access"]["ok"], s.feature_status["access"]["code"]) == (False, code)
    assert s.feature_status["tunnel"]["ok"] is True
    assert await db_session.scalar(select(func.count()).select_from(CfAccessApp)) == 1
    # 有資料的照樣判斷，沒資料的說不知道，不可以說「不用登入」
    index = await AccessIndex.load(db_session)
    assert index.of("wiki.example.com", s.id).kind == "login"
    assert index.of("other.example.com", s.id) is None


async def test_an_account_without_zero_trust_has_no_apps(db_session, srv) -> None:  # noqa: F811
    setup(srv)
    security(srv)
    srv.route("GET", f"{A}/access/apps", bad(403, 9999, "access.api.error.not_enabled: access is not enabled"))
    s = await server(db_session, srv)
    await _pull(db_session, s)
    assert s.feature_status["access"]["ok"] is True and not s.feature_status["access"].get("partial")
    assert (await AccessIndex.load(db_session)).of("wiki.example.com", s.id).kind == "none"


# ── 解讀 Access ──────────────────────────────────────────────────────

def _pol(*rows: tuple[str, bool]) -> list[dict[str, Any]]:
    return [{"name": "p", "decision": d, "everyone": e} for d, e in rows]


@pytest.mark.parametrize("policies,want", [
    ([], "login"),                                                     # 沒有政策＝誰都進不去
    (_pol(("allow", False)), "login"),
    (_pol(("allow", False), ("bypass", True)), "bypass"),               # bypass 先看，跟順序無關
    (_pol(("bypass", False), ("allow", False)), "login"),               # 只對某些來源略過
    (_pol(("allow", True)), "everyone"),
    (_pol(("deny", True), ("allow", True)), "login"),                   # 前面已經全部擋掉
    (_pol(("non_identity", True)), "service"),
    (_pol(("non_identity", True), ("allow", False)), "login"),
])
def test_what_the_policies_add_up_to(policies, want) -> None:
    assert classify(policies) == want


def test_everyone_with_a_requirement_is_not_everyone() -> None:
    rows = [{"decision": "allow", "include": [{"everyone": {}}], "require": [{"geo": {"country_code": "TW"}}]}]
    assert ca._policies(rows)[0]["everyone"] is False
    assert ca._policies([{"decision": "allow", "include": [{"everyone": {}}], "require": []}])[0]["everyone"] is True


@pytest.mark.parametrize("pattern,name,want", [
    ("*.example.com", "a.example.com", True), ("*.example.com", "example.com", False),
    ("*.example.com", "b.a.example.com", False), ("*.*.example.com", "b.a.example.com", True),
    ("dev-*.example.com", "dev-1.example.com", True), ("dev-*.example.com", "prod.example.com", False),
    ("a.example.com", "a.example.com", True), ("a[b].example.com", "ab.example.com", False)])
def test_a_wildcard_covers_one_level(pattern, name, want) -> None:
    assert host_match(pattern, name) is want


def _index(*apps: tuple[str, str, tuple[str, ...]], known=True) -> tuple[AccessIndex, uuid.UUID]:
    sid = uuid.uuid4()
    return AccessIndex([App(n, n, p, h, (), "cf") for n, p, h in apps], frozenset({sid} if known else ())), sid


def test_the_more_specific_application_wins() -> None:
    idx, s = _index(("Wild", "login", ("*.example.com",)), ("Pub", "bypass", ("www.example.com",)))
    assert (idx.of("www.example.com", s).kind, idx.of("www.example.com", s).app) == ("bypass", "Pub")
    assert idx.of("WIKI.example.com.", s).app == "Wild"
    assert idx.of("example.com", s).kind == "none"


def test_paths_with_their_own_application() -> None:
    idx, s = _index(("Site", "login", ("app.example.com",)), ("Hook", "bypass", ("app.example.com/hooks/*",)),
                    ("Only", "login", ("blog.example.com/admin",)))
    got = idx.of("app.example.com", s)
    assert got.kind == "login" and got.paths == (("/hooks/*", "bypass", "Hook"),)
    assert idx.of("app.example.com", s, "^/hooks/in$").kind == "bypass"
    assert idx.of("app.example.com", s, "^/api/.*$").kind == "login", "看不出固定路徑就用整個名稱的"
    blog = idx.of("blog.example.com", s)
    assert blog.kind == "partial" and blog.paths[0][0] == "/admin"
    assert idx.of("blog.example.com", s, "/admin").kind == "login"
    unknown, s2 = _index(("Hook", "bypass", ("app.example.com/hooks",)), known=False)
    assert unknown.of("app.example.com", s2) is None


async def test_an_application_does_not_help_a_name_that_skips_cloudflare(db_session) -> None:
    s = await _cf(db_session, [("wiki.example.com", "A", WAN1, False), ("vpn.example.com", "A", WAN1, False),
                               ("app.example.com", "A", WAN1, True)])
    s.feature_status = {"access": {"ok": True}}
    db_session.add(_app(s, "wiki.example.com", "Wiki"))
    db_session.add(_app(s, "*.example.com", "All"))
    await db_session.flush()
    names, idx = await pd.public_names(db_session), await AccessIndex.load(db_session)
    assert idx.for_name(names["wiki.example.com"]).kind == "dns_only"
    assert idx.for_name(names["app.example.com"]).kind == "login"
    rows = [f for f in await audit.findings(db_session) if f["kind"] == "access_not_proxied"]
    assert [(r["name"], r["value"]) for r in rows] == [("wiki.example.com", "Wiki")], "萬用字元遇到刻意不代理的名稱不報"


def _app(s: DNSServer, host: str, name: str, protection="login") -> CfAccessApp:
    return CfAccessApp(server_id=s.id, account_id="acc1", app_id=f"id-{name}", name=name, type="self_hosted",
                       hosts=[host], policies=[], protection=protection)


# ── 用在 Tunnel、對外開放服務、對外路徑 ───────────────────────────────

async def test_tunnel_services_say_whether_a_login_is_needed(db_session) -> None:
    ipa = await _host(db_session)
    s = await _cf(db_session, [cname("wiki.example.com"), cname("hr.example.com"), cname("ssh.example.com")])
    s.feature_status = {"tunnel": {"ok": True}, "access": {"ok": True}}
    await _tunnel(db_session, s, [("wiki.example.com", "http://10.20.0.5:80"), ("hr.example.com", "http://10.20.0.5:81"),
                                  ("ssh.example.com", "ssh://10.20.0.5:22")])
    db_session.add(_app(s, "wiki.example.com", "Wiki"))
    await db_session.flush()
    t = (await load(db_session))[0]
    assert [(x.hostname, x.open_to_all) for x in t.services] == [
        ("wiki.example.com", False), ("hr.example.com", True), ("ssh.example.com", True)]
    rows = {i["port"]: i for i in await attack_surface(db_session) if i["via"] == "tunnel"}
    assert rows[80]["public_names"][0]["login"] == {"kind": "login", "app": "Wiki", "paths": []}
    assert rows[81]["public_names"][0]["login"]["kind"] == "none"
    paths = {p["id"].rpartition(":")[2]: p["hops"][1]["access"] for p in await build_paths(db_session, SimpleNamespace(is_admin=True), ipa)}
    assert paths == {"80": True, "81": False, "22": False}
    found = [f for f in await audit.findings(db_session) if f["kind"] == "tunnel_admin_open"]
    assert [(f["name"], f["value"]) for f in found] == [("ssh.example.com", "ssh://10.20.0.5:22")]

    # 讀不到 Access：沒有應用程式的那些是「不知道」，不可以報成沒有保護
    s.feature_status = {"tunnel": {"ok": True}, "access": {"ok": False}}
    await db_session.flush()
    t = (await load(db_session))[0]
    assert [x.open_to_all for x in t.services] == [False, None, None]
    assert not [f for f in await audit.findings(db_session) if f["kind"] == "tunnel_admin_open"]
    paths = {p["id"].rpartition(":")[2]: p["hops"][1]["access"] for p in await build_paths(db_session, SimpleNamespace(is_admin=True), ipa)}
    assert paths == {"80": True, "81": None, "22": None}


async def test_cloudflared_checking_the_login_itself_counts(db_session) -> None:
    s = await _cf(db_session, [cname("ssh.example.com")])
    s.feature_status = {"tunnel": {"ok": True}, "access": {"ok": True}}
    await _tunnel(db_session, s, [("ssh.example.com", "ssh://10.20.0.5:22")], access=("ssh.example.com",))
    assert (await load(db_session))[0].services[0].open_to_all is False


async def test_nat_openings_carry_the_login_too(db_session) -> None:
    ipa = await _host(db_session)
    fw = await _fw(db_session, {WAN1: ["wan"]})
    db_session.add(_nat(fw, ipa, 443))
    s = await _cf(db_session, [("a.example.com", "A", WAN1, True), ("b.example.com", "A", WAN1, True),
                               ("c.example.com", "A", WAN1, False)])
    s.feature_status = {"access": {"ok": True}}
    db_session.add(_app(s, "a.example.com", "A app"))
    await db_session.flush()
    row = next(i for i in await attack_surface(db_session) if i["via"] == "nat")
    assert {p["name"]: (p["login"] or {}).get("kind") for p in row["public_names"]} == {
        "a.example.com": "login", "b.example.com": "none", "c.example.com": None}


async def test_applications_that_protect_nothing(db_session) -> None:
    s = await _cf(db_session, [("a.example.com", "A", WAN1, True), ("b.example.com", "A", WAN1, True)])
    s.feature_status = {"access": {"ok": True}}
    db_session.add_all([_app(s, "a.example.com", "Open", "bypass"), _app(s, "b.example.com", "Any", "everyone"),
                        _app(s, "gone.example.com", "Old", "bypass"), _app(s, "a.example.com/hooks", "Hook", "bypass")])
    await db_session.flush()
    got = {(f["kind"], f["name"]): f["names"] for f in await audit.findings(db_session) if f["kind"].startswith("access_")}
    assert got == {("access_bypass", "Open"): ["a.example.com"], ("access_everyone", "Any"): ["b.example.com"]}


# ── 網域的 TLS ───────────────────────────────────────────────────────

async def test_edge_tls_is_read_per_zone(db_session, srv) -> None:  # noqa: F811
    setup(srv, records=[rec("www.example.com", "A", WAN1, proxied=True), rec("a.b.example.com", "A", WAN1, proxied=True),
                        rec("mail.example.com", "A", WAN1)])
    security(srv, ssl="flexible", tls="1.0", https="off", certs=[
        pack("example.com", "*.example.com", days=5), pack("old.example.com", days=-90, status="expired")])
    s = await server(db_session, srv)
    await _pull(db_session, s)
    st = s.feature_status["zone_tls"]
    assert (st["ok"], st["settings"], st["certs"], st["zones"], st["read"]) == (True, True, True, 1, 1)
    z = (await db_session.execute(select(CfZoneSecurity))).scalar_one()
    assert (z.ssl_mode, z.min_tls_version, z.always_use_https) == ("flexible", "1.0", False)
    assert "status=all" in next(r for r in map(str, srv.requests) if "certificate_packs" in r)
    got = {f["kind"]: f for f in await audit.findings(db_session)}
    assert got["origin_plaintext"]["value"] == "flexible"
    assert got["origin_plaintext"]["names"] == ["a.b.example.com", "www.example.com"], "沒有經過代理的不算"
    assert got["edge_cert_expiring"]["names"] == ["www.example.com"]
    assert got["edge_cert_missing"]["names"] == ["a.b.example.com"], "通用憑證只涵蓋一層"


async def test_a_renewed_certificate_and_a_good_zone_are_quiet(db_session, srv) -> None:  # noqa: F811
    setup(srv, records=[rec("www.example.com", "A", WAN1, proxied=True)])
    security(srv, certs=[pack("example.com", "*.example.com", days=3), pack("example.com", "*.example.com", days=88)])
    s = await server(db_session, srv)
    await _pull(db_session, s)
    kinds = {f["kind"] for f in await audit.findings(db_session)}
    assert not kinds & {"origin_plaintext", "edge_cert_expiring", "edge_cert_missing"}


async def test_flexible_does_not_matter_for_a_tunnel(db_session, srv) -> None:  # noqa: F811
    setup(srv)
    security(srv, ssl="flexible", certs=[pack("example.com", "*.example.com")])
    s = await server(db_session, srv)
    await _pull(db_session, s)
    assert "origin_plaintext" not in {f["kind"] for f in await audit.findings(db_session)}


async def test_one_missing_permission_does_not_hide_the_other(db_session, srv) -> None:  # noqa: F811
    setup(srv, records=[rec("www.example.com", "A", WAN1, proxied=True)])
    security(srv, ssl="flexible")
    srv.route("GET", f"{Z}/ssl/certificate_packs", bad(403, 10000, "Authentication error"))
    s = await server(db_session, srv)
    await _pull(db_session, s)
    st = s.feature_status["zone_tls"]
    assert (st["ok"], st["settings"], st["certs"], st["denied_zones"]) == (True, True, False, 1)
    kinds = {f["kind"] for f in await audit.findings(db_session)}
    assert "origin_plaintext" in kinds and "edge_cert_missing" not in kinds, "讀不到憑證不等於沒有憑證"


async def test_stale_certificate_data_is_not_judged(db_session) -> None:
    s = await _cf(db_session, [("www.example.com", "A", WAN1, True)])
    z = (await db_session.execute(select(DNSZone))).scalar_one()
    old = datetime.now(UTC) - timedelta(days=20)
    db_session.add(CfZoneSecurity(zone_id=z.id, certs=[], ssl_mode="off", settings_at=old, certs_at=old, tried_at=old))
    await db_session.flush()
    assert s.enabled and not {f["kind"] for f in await audit.findings(db_session)} & {"edge_cert_missing", "origin_plaintext"}


async def test_many_zones_are_read_in_turns_and_a_missing_permission_stops_early(db_session, srv, monkeypatch) -> None:  # noqa: F811
    from app.services import cloudflare_zone as cz
    monkeypatch.setattr(cz, "ZONES_PER_RUN", 4)
    names = [f"z{i}.example" for i in range(6)]
    setup(srv)
    security(srv)
    srv.route("GET", f"{BASE}/zones", ok([zone(n, f"id{i}") for i, n in enumerate(names)]))
    for i in range(6):
        srv.route("GET", f"{BASE}/zones/id{i}/dns_records", ok([]))
        for key in cz.SETTINGS:
            srv.route("GET", f"{BASE}/zones/id{i}/settings/{key}", bad(403, 10000, "Authentication error"))
        srv.route("GET", f"{BASE}/zones/id{i}/ssl/certificate_packs", ok([pack(names[i])]))
    s = await server(db_session, srv)
    await _pull(db_session, s)
    assert sum("/settings/" in str(r) for r in srv.requests) == cz.GIVE_UP
    st = s.feature_status["zone_tls"]
    assert (st["zones"], st["read"], st["settings"], st["certs"]) == (6, 4, False, True)
    await _pull(db_session, s)
    got = (await db_session.execute(select(CfZoneSecurity.certs_at))).scalars().all()
    assert len(got) == 6 and all(got), "第二輪輪到上次沒讀的"


async def test_a_paused_zone_is_skipped(db_session, srv) -> None:  # noqa: F811
    setup(srv, records=[rec("www.example.com", "A", WAN1, proxied=True)])
    security(srv)
    srv.route("GET", f"{BASE}/zones", ok([zone("example.com", "z1", paused=True)]))
    s = await server(db_session, srv)
    await _pull(db_session, s)
    assert not any("/settings/" in str(r) for r in srv.requests)
    assert s.feature_status["zone_tls"]["ok"] is True


# ── 防火牆對所有來源開放 ─────────────────────────────────────────────

async def test_a_firewall_open_to_everyone_behind_proxied_names(db_session) -> None:
    from app.models.firewall_rule import OPNsenseRule
    ipa = await _host(db_session)
    fw = await _fw(db_session, {WAN1: ["wan"]})
    db_session.add_all([_nat(fw, ipa, 443), _nat(fw, ipa, 8443)])

    def rule(seq: int, port: str, src: str) -> OPNsenseRule:
        return OPNsenseRule(firewall_id=fw.id, legacy_uuid=str(uuid.uuid4()), sequence=seq, enabled=True, action="pass", interface="wan",
                            protocol="TCP", source_net=src, destination_net="10.20.0.5", destination_port=port, raw={})
    db_session.add_all([rule(1, "443", "any"), rule(2, "8443", "Cloudflare_IPs")])
    s = await _cf(db_session, [("www.example.com", "A", WAN1, True)])
    got = [f for f in await audit.findings(db_session) if f["kind"] == "origin_open"]
    assert [(f["name"], f["value"], f["server"]) for f in got] == [("www.example.com", "10.20.0.5:443", "fw-a")]
    # 同一個來源站有沒有經過代理的名稱：本來就是公開的，由 origin_exposed 講
    from app.models.dns import DNSRecord
    z = (await db_session.execute(select(DNSZone).where(DNSZone.server_id == s.id))).scalar_one()
    db_session.add(DNSRecord(zone_id=z.id, name="direct.example.com", type="A", value=WAN1, proxied=False,
                             source="from_dns_pulled"))
    await db_session.flush()
    kinds = {f["kind"] for f in await audit.findings(db_session)}
    assert "origin_open" not in kinds and "origin_exposed" in kinds


# ── 公開 DNS 的異動 ──────────────────────────────────────────────────

async def _changes(session) -> list[tuple[Any, ...]]:
    return [(c.change, c.name, c.type, (c.before or {}).get("values"), (c.after or {}).get("values"))
            for c in (await session.execute(select(DNSPublicChange).order_by(
                DNSPublicChange.at, DNSPublicChange.name, DNSPublicChange.type))).scalars()]


async def test_changes_are_recorded_after_the_first_sync(db_session, srv, admin_user) -> None:  # noqa: F811
    setup(srv, records=[rec("www.example.com", "A", "203.0.113.10", proxied=True), rec("old.example.com", "A", "203.0.113.10"),
                        rec("example.com", "TXT", "v=spf1 -all"), rec("api.example.com", "A", "203.0.113.10", proxied=True)])
    security(srv)
    s = await server(db_session, srv)
    await _pull(db_session, s)
    assert await _changes(db_session) == [], "第一次同步只是建立基準"

    srv.route("GET", f"{Z}/dns_records", ok([
        rec("www.example.com", "A", "198.51.100.7", proxied=True), rec("new.example.com", "CNAME", "x.pages.dev"),
        rec("example.com", "TXT", "v=spf1 -all"), rec("api.example.com", "A", "203.0.113.10"),
        rec("_acme-challenge.example.com", "TXT", "abc")]))
    out = await _pull(db_session, s)
    assert await _changes(db_session) == [
        ("added", "_acme-challenge.example.com", "TXT", None, ["abc"]),
        ("changed", "api.example.com", "A", ["203.0.113.10"], ["203.0.113.10"]),
        ("added", "new.example.com", "CNAME", None, ["x.pages.dev"]),
        ("removed", "old.example.com", "A", ["203.0.113.10"], None),
        ("changed", "www.example.com", "A", ["203.0.113.10"], ["198.51.100.7"])]
    assert out["public_changes"] == 5
    api = (await db_session.execute(select(DNSPublicChange).where(DNSPublicChange.name == "api.example.com"))).scalar_one()
    assert (api.before["proxied"], api.after["proxied"]) == (True, False), "關掉代理也是異動"
    note = (await db_session.execute(select(Notification).where(Notification.title_key == "notif.public_dns_changed"))).scalars().all()
    assert len(note) == 1 and note[0].params["n"] == 4 and "_acme" not in note[0].params["names"]

    await _pull(db_session, s)
    assert len(await _changes(db_session)) == 5, "沒有變就不再記"


async def test_a_name_that_changes_all_the_time_is_not_announced(db_session, srv, admin_user) -> None:  # noqa: F811
    setup(srv, records=[rec("home.example.com", "A", "203.0.113.1")])
    security(srv)
    s = await server(db_session, srv)
    await _pull(db_session, s)
    for i in range(2, 8):
        srv.route("GET", f"{Z}/dns_records", ok([rec("home.example.com", "A", f"203.0.113.{i}")]))
        await _pull(db_session, s)
    assert len(await _changes(db_session)) == 6
    n = await db_session.scalar(select(func.count()).select_from(Notification).where(
        Notification.title_key == "notif.public_dns_changed"))
    assert n == 3


async def test_whole_zones_are_one_change(db_session, srv) -> None:  # noqa: F811
    setup(srv)
    security(srv)
    s = await server(db_session, srv)
    await _pull(db_session, s)
    srv.route("GET", f"{BASE}/zones", ok([zone("example.com", "z1"), zone("example.org", "z2")]))
    srv.route("GET", f"{BASE}/zones/z2/dns_records", ok([rec("a.example.org", "A", WAN1), rec("b.example.org", "A", WAN1)]))
    await _pull(db_session, s)
    srv.route("GET", f"{BASE}/zones", ok([zone("example.com", "z1")]))
    await _pull(db_session, s)
    rows = (await db_session.execute(select(DNSPublicChange).order_by(DNSPublicChange.at))).scalars().all()
    assert [(c.change, c.name, c.type, c.before, c.after) for c in rows] == [
        ("added", "example.org", "ZONE", None, {"records": 2}), ("removed", "example.org", "ZONE", {"records": 2}, None)]


async def test_an_unreadable_or_empty_zone_is_not_a_change(db_session, srv) -> None:  # noqa: F811
    setup(srv, records=[rec(f"h{i}.example.com", "A", WAN1) for i in range(8)])
    security(srv)
    s = await server(db_session, srv)
    await _pull(db_session, s)
    for reply in (ok([]), bad(500, 1, "boom")):
        srv.route("GET", f"{Z}/dns_records", reply)
        await _pull(db_session, s)
    assert await _changes(db_session) == [] and s.last_error


async def test_old_changes_are_dropped(db_session, srv) -> None:  # noqa: F811
    setup(srv)
    security(srv)
    s = await server(db_session, srv)
    await _pull(db_session, s)
    db_session.add_all([DNSPublicChange(server_id=s.id, zone="example.com", name=n, type="A", change="added",
                                        after={"values": ["203.0.113.1"], "proxied": False},
                                        at=datetime.now(UTC) - timedelta(days=d)) for n, d in (("a", 100), ("b", 10))])
    await db_session.flush()
    await _pull(db_session, s)
    assert [c[1] for c in await _changes(db_session)] == ["b"]


async def test_other_dns_servers_record_nothing(db_session) -> None:
    from app.services.public_dns_changes import ChangeRun
    now = datetime.now(UTC)
    assert ChangeRun.of(DNSServer(id=uuid.uuid4(), name="t", type="technitium", last_sync_at=now), now).active is False
    assert ChangeRun.of(DNSServer(id=uuid.uuid4(), name="c", type="cloudflare", last_sync_at=now), now).active is True


# ── API ──────────────────────────────────────────────────────────────

async def test_the_pages_read_zones_and_changes(client, auth_headers, db_session) -> None:
    s = await _cf(db_session, [("www.example.com", "A", WAN1, True)])
    s.feature_status = {"zone_tls": {"ok": True, "settings": True, "certs": True}, "access": {"ok": True}}
    z = (await db_session.execute(select(DNSZone))).scalar_one()
    now = datetime.now(UTC)
    db_session.add(CfZoneSecurity(zone_id=z.id, ssl_mode="strict", min_tls_version="1.2", always_use_https=True,
                                  certs=[], settings_at=now, certs_at=now, tried_at=now))
    db_session.add_all([DNSPublicChange(server_id=s.id, zone="example.com", name=f"n{i}.example.com", type="A", change="changed",
                                        before={"values": [f"203.0.113.{i}"], "proxied": True},
                                        after={"values": ["198.51.100.1"], "proxied": True}, at=now - timedelta(minutes=i))
                        for i in range(5)])
    await db_session.commit()
    body = (await client.get("/api/v1/cloudflare/zones", headers=auth_headers)).json()
    assert body["zones"][0]["zone"] == "example.com" and body["zones"][0]["uncovered"] == ["www.example.com"]
    assert body["servers"][0]["zone_tls"]["ok"] is True
    body = (await client.get("/api/v1/cloudflare/dns-changes", params={"limit": 2, "offset": 1}, headers=auth_headers)).json()
    assert (body["total"], [i["name"] for i in body["items"]]) == (5, ["n1.example.com", "n2.example.com"])
    for q, n in (("n3.", 1), ("203.0.113.4", 1), ("198.51", 5), ("%", 0), ("example.com", 5)):
        body = (await client.get("/api/v1/cloudflare/dns-changes", params={"q": q}, headers=auth_headers)).json()
        assert body["total"] == n, q
    # 點欄位標題排序：整份資料排，不是只排這一頁
    async def first(**p):
        r = await client.get("/api/v1/cloudflare/dns-changes", params={"limit": 2, **p}, headers=auth_headers)
        return [i["name"].split(".")[0] for i in r.json()["items"]] if r.status_code == 200 else r.status_code
    assert await first(sort="name", order="desc") == ["n4", "n3"]
    assert await first(sort="at", order="asc") == ["n4", "n3"]
    assert await first(sort="change") == ["n0", "n1"], "一樣的值：新的在前"
    assert await first(sort="server", order="desc", offset=2) == ["n2", "n3"]
    assert await first(sort="before") == 422
    body = (await client.get("/api/v1/cloudflare/tunnels", headers=auth_headers)).json()
    assert body["servers"][0]["access"] == {"ok": True}


async def test_the_ai_tool_knows_the_certificates_and_the_changes(db_session, admin_user) -> None:
    from app.mcp import tools
    s = await _cf(db_session, [("www.example.com", "A", WAN1, True)])
    z = (await db_session.execute(select(DNSZone))).scalar_one()
    now = datetime.now(UTC)
    db_session.add(CfZoneSecurity(zone_id=z.id, ssl_mode="flexible", min_tls_version="1.0", certs=[], settings_at=now, tried_at=now))
    db_session.add_all([DNSPublicChange(server_id=s.id, zone="example.com", name=f"n{i}.example.com", type="A", change="added",
                                        after={"values": [WAN1], "proxied": True}, at=now - timedelta(minutes=i)) for i in range(30)])
    await db_session.flush()
    out = await tools.list_attack_surface(db_session, user=admin_user)
    assert out["zones"] == [{"zone": "example.com", "encryption_to_origin": "flexible", "min_tls": "1.0", "settings_known": True,
                             "certificates_known": False, "certificate_expires": None, "names_expiring": [], "names_without_certificate": []}]
    assert (out["dns_changes"]["total"], len(out["dns_changes"]["items"])) == (30, 20)
    out = await tools.list_attack_surface(db_session, user=admin_user, fqdn="N3.example.com")
    assert [c["name"] for c in out["dns_changes"]["items"]] == ["n3.example.com"] and out["zones"][0]["zone"] == "example.com"
    out = await tools.list_attack_surface(db_session, user=admin_user, fqdn="www.notexample.com")
    assert out["zones"] == [] and out["dns_changes"]["total"] == 0
    out = await tools.list_attack_surface(db_session, user=admin_user, ip="10.0.0.1")
    assert "zones" not in out and "dns_changes" not in out


async def test_people_without_read_everywhere_cannot_open_them(client, db_session) -> None:
    from app.services.auth import issue_access_token
    from app.models.user import User
    u = User(username="limited", email="limited@example.com", password_hash="x", is_active=True, is_admin=False)
    db_session.add(u)
    await db_session.commit()
    h = {"Authorization": f"Bearer {issue_access_token(u)}"}
    for path in ("zones", "dns-changes", "tunnels"):
        assert (await client.get(f"/api/v1/cloudflare/{path}", headers=h)).status_code == 403, path


async def test_the_connection_test_names_the_missing_permissions(db_session, srv) -> None:  # noqa: F811
    from app.services.dns import get_adapter
    setup(srv)
    security(srv, apps=[app_row("a1", "Wiki", "wiki.example.com")])
    srv.route("GET", f"{Z}/ssl/certificate_packs", bad(403, 10000, "Authentication error"))
    s = await server(db_session, srv)
    f = (await (await get_adapter(db_session, s)).healthcheck())["features"]
    assert (f["access"]["ok"], f["access"]["count"]) == (True, 1)
    assert (f["zone_settings"]["ok"], f["zone_certs"]["ok"]) == (True, False)


async def test_disabled_integrations_disappear(db_session) -> None:
    s = await _cf(db_session, [cname("wiki.example.com")])
    s.feature_status = {"access": {"ok": True}}
    db_session.add(_app(s, "wiki.example.com", "Wiki"))
    s.enabled = False
    await db_session.flush()
    assert (await AccessIndex.load(db_session)).apps == []
    assert T1 and await db_session.scalar(select(func.count()).select_from(CfTunnel)) == 0
