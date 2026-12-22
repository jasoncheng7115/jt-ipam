"""Cloudflare（公開 DNS）：API 用戶端、轉接器、拉取。

回應的信封與錯誤是對 api.cloudflare.com 真的打出來的（錯的 token、格式不對的標頭）；zone 與紀錄的形狀照官方文件。
"""
from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from app.core.config import get_settings
from app.models.address import IPAddress
from app.models.dns import DNSRecord, DNSServer, DNSZone
from app.models.section import Section
from app.models.subnet import Subnet
from app.services import cloudflare as cf
from app.services import dns_sync
from app.services.dns.base import DNSAdapterError
from app.services.dns.cloudflare import CloudflareDNSAdapter
from sqlalchemy import select

from tests.isoinsight_mock import MockServer, json_resp

TOKEN = "cf-secret-0123456789abcdefghijklmnopqrstuv"


def ok(result, page=1, pages=1):
    return json_resp({"success": True, "errors": [], "messages": [], "result": result,
                      "result_info": {"page": page, "total_pages": pages, "count": len(result)}})


def bad(status, code, message, chain=None):
    e = {"code": code, "message": message}
    if chain:
        e["error_chain"] = chain
    return json_resp({"success": False, "errors": [e], "messages": [], "result": None}, status=status)


def zone(name, zid, **kw):
    return {"id": zid, "name": name, "status": "active", "type": "full", "paused": False,
            "account": {"id": "acc1", "name": "Example Co"}, **kw}


def rec(name, typ, content, **kw):
    return {"id": f"{name}-{typ}", "name": name, "type": typ, "content": content, "ttl": 1, "proxied": False,
            "comment": None, **kw}


@pytest.fixture
def srv(monkeypatch):
    monkeypatch.setenv("OUTBOUND_ALLOW_CIDRS", "127.0.0.1/32")
    get_settings.cache_clear()
    s = MockServer()
    yield s
    s.close()
    get_settings.cache_clear()


def _adapter(srv) -> CloudflareDNSAdapter:
    return CloudflareDNSAdapter(token=TOKEN, api_url=srv.url + "/client/v4/")


Z = "/client/v4/zones"


# ── 用戶端 ────────────────────────────────────────────────────────────

async def test_token_goes_in_the_header_and_pages_are_followed(srv) -> None:
    srv.route("GET", Z, lambda r: ok([zone(f"z{r['params']['page'][0]}.example", r["params"]["page"][0])],
                                     int(r["params"]["page"][0]), 3))
    rows = await cf.CloudflareClient(token=f" {TOKEN}\n", api_url=srv.url + "/client/v4").get_all("/zones", per_page=50)
    assert [r["name"] for r in rows] == ["z1.example", "z2.example", "z3.example"]
    assert all(r["headers"]["authorization"] == f"Bearer {TOKEN}" for r in srv.requests)
    assert all(TOKEN not in r["path"] + r["query"] for r in srv.requests)


@pytest.mark.parametrize(("reply", "code"), [
    (bad(403, 9109, "Invalid access token"), "cloudflare_invalid_token"),
    (bad(400, 6003, "Invalid request headers", [{"code": 6111, "message": "Invalid format for Authorization header"}]),
     "cloudflare_invalid_token"),
    (bad(401, 1000, "Invalid API Token"), "cloudflare_invalid_token"),
    (bad(403, 10000, "Authentication error"), "cloudflare_denied"),
    (bad(403, 9109, "Unauthorized to access requested resource"), "cloudflare_denied"),
    (bad(400, 7003, "No route for the URI"), "cloudflare_http"),
    ((502, [("Content-Type", "text/html")], b"<html>bad gateway</html>"), "cloudflare_http"),
    ((200, [("Content-Type", "text/html")], b"<html>login</html>"), "cloudflare_not_json"),
    ((302, [("Location", "https://elsewhere.example/")], b""), "cloudflare_http"),
])
async def test_errors_are_classified_and_never_contain_the_token(srv, reply, code) -> None:
    srv.route("GET", Z, reply)
    with pytest.raises(cf.CloudflareError) as ei:
        await cf.CloudflareClient(token=TOKEN, api_url=srv.url + "/client/v4").get("/zones")
    assert ei.value.code == code
    assert TOKEN not in str(ei.value) + json.dumps(ei.value.params)


async def test_the_error_chain_is_part_of_the_reason(srv) -> None:
    srv.route("GET", Z, bad(400, 6003, "Invalid request headers",
                            [{"code": 6111, "message": "Invalid format for Authorization header"}]))
    with pytest.raises(cf.CloudflareError) as ei:
        await cf.CloudflareClient(token=TOKEN, api_url=srv.url + "/client/v4").get("/zones")
    assert "Invalid format for Authorization header" in ei.value.params["reason"]


async def test_rate_limit_waits_once_then_gives_up_for_the_rest_of_the_run(srv, monkeypatch) -> None:
    slept: list[float] = []

    async def _sleep(s):
        slept.append(s)
    monkeypatch.setattr(cf.asyncio, "sleep", _sleep)
    limited = (429, [("Retry-After", "7")], b"{}")
    srv.route("GET", Z, [limited, ok([])])
    c = cf.CloudflareClient(token=TOKEN, api_url=srv.url + "/client/v4")
    assert (await c.get("/zones"))["result"] == []
    assert slept == [7.0]
    srv.route("GET", Z, limited)
    with pytest.raises(cf.CloudflareError) as ei:
        await c.get("/zones")
    assert ei.value.code == "cloudflare_rate_limited" and slept == [7.0], "第二次不再等"


async def test_a_failure_halfway_does_not_return_half_a_list(srv) -> None:
    srv.route("GET", Z, [ok([zone("a.example", "1")], 1, 2), bad(403, 10000, "Authentication error")])
    with pytest.raises(cf.CloudflareError):
        await cf.CloudflareClient(token=TOKEN, api_url=srv.url + "/client/v4").get_all("/zones", per_page=50)


# ── 轉接器 ────────────────────────────────────────────────────────────

async def test_only_public_active_zones_are_listed(srv) -> None:
    srv.route("GET", Z, ok([zone("Example.COM", "z1"), zone("pending.example", "z2", status="pending"),
                            zone("moved.example", "z3", status="moved"),
                            zone("corp.internal", "z4", type="internal")]))
    a = _adapter(srv)
    assert [(z.name, z.kind) for z in await a.list_zones()] == [("example.com", "forward")]
    assert sorted(a.skipped) == ["corp.internal", "moved.example", "pending.example"]


async def test_a_token_that_sees_no_zone_is_an_error(srv) -> None:
    srv.route("GET", Z, ok([]))
    with pytest.raises(DNSAdapterError) as ei:
        await _adapter(srv).list_zones()
    assert ei.value.code == "cloudflare_no_zones"


async def test_record_values_follow_the_common_format(srv) -> None:
    srv.route("GET", Z, ok([zone("example.com", "z1")]))
    srv.route("GET", f"{Z}/z1/dns_records", ok([
        rec("www.example.com", "A", "203.0.113.10", proxied=True, comment=" main site "),
        rec("vpn.example.com", "A", "203.0.113.11", ttl=120),
        rec("*.example.com", "CNAME", "WWW.example.com."),
        rec("example.com", "MX", "mail.example.com", priority=10),
        rec("nomail.example.com", "MX", ".", priority=0),
        rec("_sip._tcp.example.com", "SRV", "5 5060 sip.example.com", priority=10,
            data={"priority": 10, "weight": 5, "port": 5060, "target": "sip.example.com"}),
        rec("_im._tcp.example.com", "SRV", "0 5222 im.example.com", priority=3),
        rec("example.com", "CAA", '0 issue "letsencrypt.org"',
            data={"flags": 0, "tag": "issue", "value": "letsencrypt.org"}),
        rec("example.com", "TXT", '"v=spf1 -all"'),
        rec("dkim.example.com", "TXT", '"' + "k" * 5000 + '"'),
        rec("example.com", "HTTPS", "1 . alpn=h3"),
    ]))
    a = _adapter(srv)
    await a.list_zones()
    got = {(o.name, o.type, o.value[:60]): o for o in await a.list_records("example.com")}
    www = got[("www.example.com", "A", "203.0.113.10")]
    assert (www.proxied, www.comment, www.ttl) == (True, "main site", 300)
    vpn = got[("vpn.example.com", "A", "203.0.113.11")]
    assert (vpn.proxied, vpn.comment, vpn.ttl) == (False, None, 120)
    assert ("*.example.com", "CNAME", "www.example.com") in got
    assert ("example.com", "MX", "10 mail.example.com") in got
    assert ("nomail.example.com", "MX", "0 .") in got
    assert ("_sip._tcp.example.com", "SRV", "10 5 5060 sip.example.com") in got
    assert ("_im._tcp.example.com", "SRV", "3 0 5222 im.example.com") in got
    assert ("example.com", "CAA", '0 issue "letsencrypt.org"') in got
    assert not [k for k in got if k[1] == "HTTPS"]
    assert max(len(o.value) for o in got.values()) <= 2000


async def test_a_paused_zone_is_never_proxied(srv) -> None:
    srv.route("GET", Z, ok([zone("example.com", "z1", paused=True)]))
    srv.route("GET", f"{Z}/z1/dns_records", ok([rec("www.example.com", "A", "203.0.113.10", proxied=True)]))
    assert [o.proxied for o in await _adapter(srv).list_records("example.com")] == [False]


async def test_health_reports_skipped_and_unreadable_zones(srv) -> None:
    srv.route("GET", Z, ok([zone("a.example", "z1"), zone("b.example", "z2"), zone("c.example", "z3", status="pending")]))
    srv.route("GET", f"{Z}/z1/dns_records", ok([]))
    srv.route("GET", f"{Z}/z2/dns_records", bad(403, 10000, "Authentication error"))
    info = await _adapter(srv).healthcheck()
    assert info["zones"] == 2 and info["skipped_zones"] == ["c.example"] and info["unreadable_zones"] == ["b.example"]
    assert info["accounts"] == ["Example Co"]
    assert info["features"]["tunnel"]["ok"] is False, "沒有 Tunnel 權限：測試仍然通過，但講得出來"
    srv.route("GET", f"{Z}/z1/dns_records", bad(403, 10000, "Authentication error"))
    with pytest.raises(DNSAdapterError) as ei:
        await _adapter(srv).healthcheck()
    assert ei.value.code == "cloudflare_no_dns_read"


async def test_health_tells_whether_tunnels_are_readable(srv) -> None:
    srv.route("GET", Z, ok([zone("a.example", "z1")]))
    srv.route("GET", f"{Z}/z1/dns_records", ok([]))
    acc = zone("a.example", "z1")["account"]["id"]
    # Tunnel 的清單只有 total_count，沒有 total_pages
    srv.route("GET", f"/client/v4/accounts/{acc}/cfd_tunnel", (200, [("Content-Type", "application/json")], json.dumps(
        {"success": True, "errors": [], "result": [{"id": "t1"}],
         "result_info": {"count": 1, "page": 1, "per_page": 1, "total_count": 7}}).encode()))
    assert (await _adapter(srv).healthcheck())["features"]["tunnel"] == {"ok": True, "count": 7, "partial": False}


# ── 拉取 ──────────────────────────────────────────────────────────────

async def _server(db, srv) -> DNSServer:
    from app.api.v1.endpoints.dns import _store_secret
    s = DNSServer(name="cf", type="cloudflare", api_url=srv.url + "/client/v4")
    db.add(s)
    await db.flush()
    await _store_secret(db, s, "api_key", TOKEN)
    await db.flush()
    return s


async def test_pull_keeps_public_types_and_does_not_name_hosts(db_session, srv) -> None:
    sec = Section(name="cf")
    db_session.add(sec)
    await db_session.flush()
    sub = Subnet(section_id=sec.id, cidr="203.0.113.0/24")
    db_session.add(sub)
    await db_session.flush()
    ip = IPAddress(subnet_id=sub.id, ip="203.0.113.10")
    db_session.add(ip)
    s = await _server(db_session, srv)
    srv.route("GET", Z, ok([zone("example.com", "z1"), zone("example.net", "z2")]))
    srv.route("GET", f"{Z}/z1/dns_records", ok([
        rec("www.example.com", "A", "203.0.113.10", proxied=True, comment="site"),
        rec("app.example.com", "CNAME", "11111111-2222-3333-4444-555555555555.cfargotunnel.com", proxied=True),
        rec("example.com", "CAA", "x", data={"flags": 0, "tag": "issue", "value": "letsencrypt.org"})]))
    srv.route("GET", f"{Z}/z2/dns_records", ok([rec("example.net", "A", "203.0.113.10")]))
    out = await dns_sync.pull_server(db_session, s)
    assert out["pulled_records"] == 4 and out["dns_only"] == 0
    rows = {(r.name, r.type): r for r in (await db_session.execute(select(DNSRecord))).scalars()}
    assert rows[("www.example.com", "A")].proxied is True and rows[("www.example.com", "A")].comment == "site"
    assert ("app.example.com", "CNAME") in rows and ("example.com", "CAA") in rows
    await db_session.refresh(ip)
    assert ip.hostname is None, "公開 DNS 的名稱是服務名稱，不是主機名稱"

    # 關掉代理、改備註 → 原地更新；整個 zone 從 Cloudflare 移走 → 本地也跟著刪
    srv.route("GET", Z, ok([zone("example.com", "z1")]))
    srv.route("GET", f"{Z}/z1/dns_records", ok([rec("www.example.com", "A", "203.0.113.10")]))
    out = await dns_sync.pull_server(db_session, s)
    assert out["removed_zones"] == 1 and s.last_error is None
    rows = list((await db_session.execute(select(DNSRecord))).scalars())
    assert [(r.name, r.proxied, r.comment) for r in rows] == [("www.example.com", False, None)]
    assert (await db_session.execute(select(DNSZone.name))).scalars().all() == ["example.com"]


async def test_an_expired_token_keeps_everything_and_says_why(db_session, srv) -> None:
    s = await _server(db_session, srv)
    z = DNSZone(server_id=s.id, name="example.com", type="forward")
    db_session.add(z)
    await db_session.flush()
    db_session.add(DNSRecord(zone_id=z.id, name="www.example.com", type="A", value="203.0.113.10",
                             source="from_dns_pulled", last_seen_at=datetime.now(UTC)))
    await db_session.flush()
    srv.route("GET", Z, bad(403, 9109, "Invalid access token"))
    with pytest.raises(DNSAdapterError) as ei:
        await dns_sync.pull_server(db_session, s)
    assert ei.value.code == "cloudflare_invalid_token"
    assert "Invalid access token" in (s.last_error or "") and TOKEN not in (s.last_error or "")
    assert (await db_session.execute(select(DNSRecord.name))).scalars().all() == ["www.example.com"]
