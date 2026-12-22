"""Cloudflare Tunnel：拉取（token 可以沒有這項權限）、服務位址的解讀、對到 IPAM 的主機。

API 的欄位照 Cloudflare 公開的 OpenAPI 文件；`cfd_tunnel` 與 `teamnet/routes` 的分頁資訊沒有 total_pages。
"""
from __future__ import annotations

from typing import Any

import pytest
from app.core.config import get_settings
from app.models.address import IPAddress
from app.models.cloudflare import CfTunnel, CfTunnelIngress, CfTunnelRoute
from app.models.dns import DNSRecord, DNSServer, DNSZone
from app.models.external_dns import IntegrationOwnAddress
from app.models.section import Section
from app.models.subnet import Subnet
from app.services import cloudflare as cf
from app.services import cloudflare_tunnel as ct
from app.services import dns_sync
from sqlalchemy import select

from tests.isoinsight_mock import MockServer, json_resp
from tests.test_cloudflare_dns import TOKEN, bad, ok, rec, zone

BASE = "/client/v4"
T1, T2 = "11111111-2222-4333-8444-555555555555", "66666666-7777-4888-8999-aaaaaaaaaaaa"
A = f"{BASE}/accounts/acc1"


@pytest.fixture
def srv(monkeypatch):
    monkeypatch.setenv("OUTBOUND_ALLOW_CIDRS", "127.0.0.1/32")
    get_settings.cache_clear()
    s = MockServer()
    yield s
    s.close()
    get_settings.cache_clear()


def page(rows: list[dict[str, Any]], *, page_no: int = 1, per: int = 100, total: int | None = None):
    """這兩個端點的 result_info 沒有 total_pages。"""
    return json_resp({"success": True, "errors": [], "messages": [], "result": rows, "result_info": {
        "count": len(rows), "page": page_no, "per_page": per, "total_count": len(rows) if total is None else total}})


def one(result):
    return json_resp({"success": True, "errors": [], "messages": [], "result": result})


def tunnel(tid=T1, name="hq", status="healthy", **kw):
    return {"id": tid, "name": name, "status": status, "tun_type": "cfd_tunnel", "config_src": "cloudflare",
            "remote_config": True, "created_at": "2026-05-01T00:00:00Z", "deleted_at": None,
            "conns_active_at": "2026-12-01T02:03:04Z", "conns_inactive_at": None, "connections": [
                {"client_id": "c1", "client_version": "2026.11.0", "colo_name": "tpe01", "origin_ip": "203.0.113.10",
                 "opened_at": "2026-12-01T02:03:04Z"},
                {"client_id": "c1", "client_version": "2026.11.0", "colo_name": "nrt08", "origin_ip": "203.0.113.10",
                 "opened_at": "2026-12-01T02:03:05Z"}] if status in ("healthy", "degraded") else [], **kw}


def config(*rules, **extra):
    return one({"tunnel_id": T1, "source": "cloudflare", "version": 3, "config": {"ingress": list(rules), **extra}})


def setup(srv, *, tunnels=None, rules=None, routes=None, records=None):
    srv.route("GET", f"{BASE}/zones", ok([zone("example.com", "z1")]))
    srv.route("GET", f"{BASE}/accounts", ok([{"id": "acc1", "name": "Example Co"}]))
    srv.route("GET", f"{BASE}/zones/z1/dns_records", ok(records if records is not None else [
        rec("wiki.example.com", "CNAME", f"{T1}.cfargotunnel.com", proxied=True)]))
    srv.route("GET", f"{A}/cfd_tunnel", page([tunnel()] if tunnels is None else tunnels))
    srv.route("GET", f"{A}/cfd_tunnel/{T1}/configurations", config(*(rules if rules is not None else [
        {"hostname": "wiki.example.com", "service": "http://10.99.77.20:8080"}, {"service": "http_status:404"}])))
    srv.route("GET", f"{A}/teamnet/routes", page(routes or []))


async def server(session, srv, **kw) -> DNSServer:
    s = DNSServer(name=kw.pop("name", "cf"), type="cloudflare", api_url=srv.url + BASE, enabled=True, **kw)
    session.add(s)
    await session.flush()
    from app.core.security import encrypt_secret
    from app.models.encrypted_secret import EncryptedSecret
    enc, nonce = encrypt_secret(TOKEN, aad=f"dns_server:{s.id}:api_key".encode())
    session.add(EncryptedSecret(object_type="dns_server", object_id=s.id, field="api_key", ciphertext=enc,
                                nonce=nonce))
    await session.commit()
    return s


async def subnet(session, cidr="10.99.77.0/24") -> Subnet:
    sec = Section(name=f"s{cidr}")
    session.add(sec)
    await session.flush()
    sn = Subnet(section_id=sec.id, cidr=cidr)
    session.add(sn)
    await session.flush()
    return sn


# ── 分頁 ─────────────────────────────────────────────────────────────

async def test_pages_are_followed_without_total_pages(srv) -> None:
    rows = [{"id": str(i)} for i in range(250)]

    def reply(r):
        p, per = int(r["params"]["page"][0]), int(r["params"]["per_page"][0])
        return page(rows[(p - 1) * per:p * per], page_no=p, per=per, total=len(rows))
    srv.route("GET", f"{A}/teamnet/routes", reply)
    c = cf.CloudflareClient(token=TOKEN, api_url=srv.url + BASE)
    got = await c.get_all("/accounts/acc1/teamnet/routes", per_page=100)
    assert [g["id"] for g in got] == [r["id"] for r in rows]
    assert len(srv.requests) == 3


async def test_a_full_last_page_does_not_loop(srv) -> None:
    """total_count 比實際多（剛好有人刪掉）時，讀到空的一頁就停。"""
    srv.route("GET", f"{A}/teamnet/routes",
              lambda r: page([{"id": "x"}] * 2 if r["params"]["page"][0] == "1" else [], per=2, total=9))
    c = cf.CloudflareClient(token=TOKEN, api_url=srv.url + BASE)
    assert len(await c.get_all("/accounts/acc1/teamnet/routes", per_page=2)) == 2
    assert len(srv.requests) == 2


# ── 服務位址 ──────────────────────────────────────────────────────────

@pytest.mark.parametrize(("service", "want"), [
    ("http://10.0.0.5:8080", ("http", "10.0.0.5", 8080)),
    ("https://Wiki.Corp.local", ("https", "wiki.corp.local", 443)),
    ("http://localhost", ("http", "localhost", 80)),
    ("ssh://10.0.0.5", ("ssh", "10.0.0.5", 22)),
    ("rdp://pc1:3390", ("rdp", "pc1", 3390)),
    ("smb://nas", ("smb", "nas", 445)),
    ("tcp://10.0.0.5:5432", ("tcp", "10.0.0.5", 5432)),
    ("https://[2001:db8::5]:8443", ("https", "2001:db8::5", 8443)),
    ("unix:/run/app.sock", ("unix", None, None)),
    ("unix+tls:/run/app.sock", ("unix+tls", None, None)),
    ("http_status:404", ("http_status", None, 404)),
    ("hello_world", ("hello_world", None, None)),
    ("bastion", ("bastion", None, None)),
    ("http://bad:port:99999", ("http", None, None)),
    ("", ("", None, None)),
])
def test_parse_service(service, want) -> None:
    assert ct.parse_service(service) == want


# ── 拉取 ─────────────────────────────────────────────────────────────

async def test_sync_stores_tunnels_services_and_routes(db_session, srv) -> None:
    session = db_session
    setup(srv, rules=[
        {"hostname": "Wiki.example.com", "service": "http://10.99.77.20:8080"},
        {"hostname": "git.example.com", "path": "/x", "service": "https://10.99.77.21:8443",
         "originRequest": {"noTLSVerify": True, "access": {"required": True, "audTag": ["a"], "teamName": "t"}}},
        {"service": "http_status:404"}],
        routes=[{"id": "r1", "network": "10.99.77.0/24", "tunnel_id": T1, "comment": "office LAN",
                 "virtual_network_name": "default"},
                {"id": "r2", "network": "10.1.0.0/16", "tunnel_id": "gone-tunnel"}])
    s = await server(session, srv)
    await dns_sync.pull_server(session, s)
    t = (await session.execute(select(CfTunnel))).scalar_one()
    assert (t.tunnel_id, t.name, t.status, t.account_name, t.config_source) == (T1, "hq", "healthy", "Example Co", "cloudflare")
    assert t.config_ok is True and t.last_seen_at is not None
    assert len(t.connectors) == 1, "同一個 cloudflared 的兩條連線是一個連線端"
    assert t.connectors[0]["origin_ip"] == "203.0.113.10" and t.connectors[0]["colos"] == ["nrt08", "tpe01"]
    ing = (await session.execute(select(CfTunnelIngress).order_by(CfTunnelIngress.position))).scalars().all()
    assert [(i.hostname, i.path, i.scheme, i.host, i.port) for i in ing] == [
        ("wiki.example.com", None, "http", "10.99.77.20", 8080), ("git.example.com", "/x", "https", "10.99.77.21", 8443),
        (None, None, "http_status", None, 404)]
    assert (ing[1].no_tls_verify, ing[1].access_required) == (True, True)
    r = (await session.execute(select(CfTunnelRoute))).scalar_one()
    assert (str(r.network), r.comment, r.virtual_network) == ("10.99.77.0/24", "office LAN", "default")
    assert s.feature_status["tunnel"]["ok"] is True and s.last_error is None
    assert not any("/token" in q["path"] for q in srv.requests), "絕不讀 tunnel 的 token"


async def test_a_token_without_the_permission_still_syncs_dns(db_session, srv) -> None:
    session = db_session
    setup(srv)
    srv.route("GET", f"{A}/cfd_tunnel", bad(403, 10000, "Authentication error"))
    s = await server(session, srv)
    out = await dns_sync.pull_server(session, s)
    assert out["pulled_records"] == 1 and s.last_error is None, "Tunnel 是選用的，沒給權限不算同步失敗"
    st = s.feature_status["tunnel"]
    assert st["ok"] is False and st["code"] == "cloudflare_denied"
    assert TOKEN not in str(st)


async def test_losing_the_permission_keeps_what_was_read(db_session, srv) -> None:
    session = db_session
    setup(srv)
    s = await server(session, srv)
    await dns_sync.pull_server(session, s)
    srv.route("GET", f"{A}/cfd_tunnel", bad(403, 10000, "Authentication error"))
    await dns_sync.pull_server(session, s)
    assert (await session.execute(select(CfTunnel))).scalar_one().name == "hq"
    assert s.feature_status["tunnel"]["ok"] is False


async def test_deleted_tunnels_go_away_and_the_chosen_host_survives_a_sync(db_session, srv) -> None:
    session = db_session
    setup(srv, tunnels=[tunnel(), tunnel(T2, "branch", "down", config_src="local")])
    srv.route("GET", f"{A}/cfd_tunnel/{T2}/configurations", one({"tunnel_id": T2, "source": "local", "config": None}))
    s = await server(session, srv)
    await dns_sync.pull_server(session, s)
    sn = await subnet(session)
    ip = IPAddress(subnet_id=sn.id, ip="10.99.77.9", hostname="edge1")
    session.add(ip)
    await session.flush()
    t = (await session.execute(select(CfTunnel).where(CfTunnel.tunnel_id == T1))).scalar_one()
    t.host_ip_id = ip.id
    b = (await session.execute(select(CfTunnel).where(CfTunnel.tunnel_id == T2))).scalar_one()
    assert b.config_ok is False, "本機設定、還沒回報：讀不到服務清單，不等於沒有服務"
    await session.commit()
    srv.route("GET", f"{A}/cfd_tunnel", page([tunnel(name="hq-renamed")]))
    await dns_sync.pull_server(session, s)
    rows = (await session.execute(select(CfTunnel))).scalars().all()
    assert [(r.name, r.host_ip_id) for r in rows] == [("hq-renamed", ip.id)]


async def test_a_tunnel_whose_services_cannot_be_read_keeps_the_old_list(db_session, srv) -> None:
    session = db_session
    setup(srv)
    s = await server(session, srv)
    await dns_sync.pull_server(session, s)
    srv.route("GET", f"{A}/cfd_tunnel/{T1}/configurations", (502, [("Content-Type", "text/html")], b"<html></html>"))
    await dns_sync.pull_server(session, s)
    assert len((await session.execute(select(CfTunnelIngress))).scalars().all()) == 2
    assert s.feature_status["tunnel"]["problems"], "讀不到的要寫出來"
    assert s.last_error is None


async def test_connectors_come_from_the_connections_endpoint_when_the_list_leaves_them_out(db_session, srv) -> None:
    session = db_session
    t = tunnel()
    del t["connections"]
    setup(srv, tunnels=[t])
    srv.route("GET", f"{A}/cfd_tunnel/{T1}/connections", one([
        {"id": "c9", "arch": "linux_amd64", "version": "2026.11.0", "run_at": "2026-12-01T02:03:00Z",
         "conns": [{"colo_name": "tpe01", "origin_ip": "198.51.100.4", "opened_at": "2026-12-01T02:03:04Z"}]}]))
    s = await server(session, srv)
    await dns_sync.pull_server(session, s)
    c = (await session.execute(select(CfTunnel))).scalar_one().connectors
    assert (c[0]["id"], c[0]["origin_ip"], c[0]["arch"]) == ("c9", "198.51.100.4", "linux_amd64")


# ── 對到主機 ──────────────────────────────────────────────────────────

async def _host(session, sn, ip, name=None) -> IPAddress:
    x = IPAddress(subnet_id=sn.id, ip=ip, hostname=name)
    session.add(x)
    await session.flush()
    return x


async def test_services_resolve_to_ipam_hosts(db_session, srv) -> None:
    session = db_session
    setup(srv, rules=[
        {"hostname": "a.example.com", "service": "http://10.99.77.20:8080"},
        {"hostname": "b.example.com", "service": "http://wiki.corp.local"},
        {"hostname": "c.example.com", "service": "http://nas1:5000"},
        {"hostname": "d.example.com", "service": "http://localhost:3000"},
        {"hostname": "e.example.com", "service": "http://nowhere.invalid"},
        {"service": "http_status:404"}])
    s = await server(session, srv)
    await dns_sync.pull_server(session, s)
    sn = await subnet(session)
    h20, h21, h22, edge = [await _host(session, sn, f"10.99.77.{n}", name)
                           for n, name in ((20, "web20"), (21, None), (22, "nas1"), (9, "edge1"))]
    inner = DNSServer(name="int", type="powerdns", enabled=True)
    session.add(inner)
    await session.flush()
    z = DNSZone(server_id=inner.id, name="corp.local", type="forward")
    session.add(z)
    await session.flush()
    session.add(DNSRecord(zone_id=z.id, name="wiki.corp.local", type="A", value="10.99.77.21", source="from_dns_pulled"))
    t = (await session.execute(select(CfTunnel))).scalar_one()
    t.host_ip_id = edge.id
    await session.commit()
    [v] = await ct.load(session)
    got = {x.hostname: (x.target.ip_id if x.target else None, x.resolved_by) for x in v.services}
    assert got["a.example.com"] == (h20.id, "address")
    assert got["b.example.com"] == (h21.id, "dns")
    assert got["c.example.com"] == (h22.id, "hostname")
    assert got["d.example.com"] == (edge.id, "tunnel_host")
    assert got["e.example.com"] == (None, None), "對不到就說對不到"
    assert v.host.ip_id == edge.id and v.host_by == "manual"


async def test_an_address_used_in_two_subnets_is_not_guessed(db_session, srv) -> None:
    session = db_session
    setup(srv)
    s = await server(session, srv)
    await dns_sync.pull_server(session, s)
    for cidr in ("10.99.77.0/24", "10.99.77.0/25"):
        await _host(session, await subnet(session, cidr), "10.99.77.20")
    await session.commit()
    [v] = await ct.load(session)
    assert v.services[0].target is None and v.services[0].resolved_by == "ambiguous"


async def test_the_exit_firewall_comes_from_the_connector_address(db_session, srv) -> None:
    session = db_session
    setup(srv)
    s = await server(session, srv)
    await dns_sync.pull_server(session, s)
    import uuid
    session.add(IntegrationOwnAddress(source_type="opnsense", source_id=uuid.uuid4(), instance_name="fw1",
                                      address="203.0.113.10", interfaces=["wan"]))
    await session.commit()
    [v] = await ct.load(session)
    assert v.connectors[0].firewall == "fw1" and v.connectors[0].foreign is False


async def test_disabled_servers_are_left_out(db_session, srv) -> None:
    session = db_session
    setup(srv)
    s = await server(session, srv)
    await dns_sync.pull_server(session, s)
    s.enabled = False
    await session.commit()
    assert await ct.load(session) == []


async def test_public_names_are_matched_to_the_tunnel_rules(db_session, srv) -> None:
    """公開名稱經 tunnel 到哪個服務：照順序比對主機名稱（含萬用字元），沒有符合的就是 404。"""
    session = db_session
    setup(srv, rules=[{"hostname": "wiki.example.com", "service": "http://10.99.77.20:8080"},
                      {"hostname": "*.apps.example.com", "service": "http://10.99.77.21"}, {"service": "http_status:404"}],
          records=[rec("wiki.example.com", "CNAME", f"{T1}.cfargotunnel.com", proxied=True),
                   rec("x.apps.example.com", "CNAME", f"{T1}.cfargotunnel.com", proxied=True),
                   rec("old.example.com", "CNAME", f"{T1}.cfargotunnel.com", proxied=True)])
    s = await server(session, srv)
    await dns_sync.pull_server(session, s)
    [v] = await ct.load(session)
    assert [x.port for x in v.serving("wiki.example.com")] == [8080]
    assert [x.port for x in v.serving("x.apps.example.com")] == [80]
    assert v.serving("old.example.com") == []
    assert {x.hostname: x.published for x in v.services if x.hostname} == {"wiki.example.com": True,
                                                                        "*.apps.example.com": True}
