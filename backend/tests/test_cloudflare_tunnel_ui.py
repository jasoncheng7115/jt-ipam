"""Cloudflare Tunnel 的端點與拓樸圖圖層。拉取在 test_cloudflare_tunnel.py，應用在 test_cloudflare_tunnel_use.py。"""
from __future__ import annotations

import uuid
from typing import Any

import pytest
from app.models.address import IPAddress
from app.models.audit import AuditLog
from app.models.cloudflare import CfTunnel
from app.models.device import Device
from app.services.auth import issue_access_token
from app.services.topology import build_topology
from sqlalchemy import select

from tests.test_cloudflare_tunnel_use import OK, T1, T2, _tunnel, cname
from tests.test_public_dns import WAN1, _cf, _fw, _host
from tests.test_topology_scope import _world

pytestmark = pytest.mark.anyio

URL = "/api/v1/cloudflare/tunnels"
BARE = {"include_l3": False, "include_vpn": False, "include_wireless": False, "include_fdb": False}


def _hdr(u) -> dict[str, str]:
    return {"Authorization": f"Bearer {issue_access_token(u)}"}


# ── 端點 ──────────────────────────────────────────────────────────────

async def test_tunnels_are_listed_with_what_they_publish(client, auth_headers, db_session) -> None:
    await _fw(db_session, {WAN1: ["WAN"]})
    ipa = await _host(db_session, hostname="wiki01")
    s = await _cf(db_session, [cname("wiki.example.com"), cname("old.example.com")])
    s.feature_status = {"tunnel": {"ok": True, "tunnels": 1}}
    await _tunnel(db_session, s, [("wiki.example.com", "http://10.20.0.5:8080"), (None, "http_status:404")],
                  routes=("10.99.0.0/24",), connectors=[
                      {"id": "c1", "version": "2026.10.0", "arch": "linux_amd64", "origin_ip": WAN1,
                       "colos": ["tpe01", "hkg02"], "since": "2026-12-01T00:00:00Z"}])
    await db_session.commit()
    body = (await client.get(URL, headers=auth_headers)).json()
    assert body["servers"] == [{"id": str(s.id), "name": "cf", "last_sync_at": None,
                                "tunnel": {"ok": True, "tunnels": 1}, "access": None}]
    t = body["tunnels"][0]
    assert (t["name"], t["status"], t["up"], t["server"], t["host"]) == ("hq", "healthy", True, "cf", None)
    assert t["connectors"][0]["firewall"] == "fw-a" and t["connectors"][0]["foreign"] is False
    w, last = t["services"]
    assert w["target"]["ip_id"] == str(ipa.id) and w["names"] == ["wiki.example.com"] and w["serves"] is True
    assert last["serves"] is False
    assert t["routes"][0]["network"] == "10.99.0.0/24"
    assert {n["name"]: n["served"] for n in t["names"]} == {"wiki.example.com": True, "old.example.com": False}, \
        "名稱指到這條 tunnel，但沒有服務接它"


async def test_the_token_never_needs_tunnel_access(client, auth_headers, db_session) -> None:
    """沒有權限時明講讀不到，不是「沒有 tunnel」。"""
    s = await _cf(db_session, [cname("wiki.example.com")])
    s.feature_status = {"tunnel": {"ok": False, "error": "Authentication error"}}
    await db_session.commit()
    body = (await client.get(URL, headers=auth_headers)).json()
    assert body["tunnels"] == [] and body["servers"][0]["tunnel"]["ok"] is False
    servers = (await client.get("/api/v1/dns/servers", headers=auth_headers)).json()
    rows = servers["items"] if isinstance(servers, dict) else servers
    assert rows[0]["feature_status"]["tunnel"]["ok"] is False


async def test_assigning_the_host_is_audited_and_admin_only(client, auth_headers, db_session) -> None:
    ipa = await _host(db_session, hostname="gw01")
    s = await _cf(db_session, [cname("app.example.com")])
    t = await _tunnel(db_session, s, [("app.example.com", "http://localhost:3000")])
    tid, iid = t.id, ipa.id
    await db_session.commit()
    u, *_ = await _world(db_session)
    bad = await client.patch(f"{URL}/{tid}", json={"host_ip_id": str(iid)}, headers=_hdr(u))
    assert bad.status_code == 403
    assert (await client.get(URL, headers=_hdr(u))).status_code == 403

    r = await client.patch(f"{URL}/{tid}", json={"host_ip_id": str(iid)}, headers=auth_headers)
    assert r.status_code == 200, r.text
    assert (r.json()["host"]["ip"], r.json()["host_by"]) == ("10.20.0.5", "manual")
    assert r.json()["services"][0]["resolved_by"] == "tunnel_host"
    log = (await db_session.execute(select(AuditLog).where(AuditLog.object_type == "cf_tunnel"))).scalars().all()
    assert len(log) == 1 and str(iid) in str(log[0].diff)

    assert (await client.patch(f"{URL}/{tid}", json={"host_ip_id": str(uuid.uuid4())},
                               headers=auth_headers)).status_code == 404
    assert (await client.patch(f"{URL}/{uuid.uuid4()}", json={"host_ip_id": None},
                               headers=auth_headers)).status_code == 404
    assert (await client.patch(f"{URL}/{tid}", json={"name": "x"}, headers=auth_headers)).status_code == 422
    r = await client.patch(f"{URL}/{tid}", json={"host_ip_id": None}, headers=auth_headers)
    assert r.json()["host"] is None
    assert (await db_session.get(CfTunnel, tid, populate_existing=True)).host_ip_id is None


# ── 拓樸圖 ────────────────────────────────────────────────────────────

async def _dev(db, name: str, ipa=None, type_="server") -> Device:
    d = Device(name=name, type=type_)
    db.add(d)
    await db.flush()
    if ipa is not None:
        ipa.device_id = d.id
        await db.flush()
    return d


def _g(graph: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[tuple[str, str], dict[str, Any]]]:
    nodes = {n["data"]["id"]: n["data"] for n in graph["nodes"]}
    return nodes, {(e["data"]["source"], e["data"]["target"]): e["data"] for e in graph["edges"]}


async def _site(db):
    wiki = await _host(db, hostname="wiki01")
    gw = IPAddress(subnet_id=wiki.subnet_id, ip="10.20.0.9", hostname="hq")
    loose = IPAddress(subnet_id=wiki.subnet_id, ip="10.20.0.7", hostname="nodev")
    db.add_all([gw, loose])
    await db.flush()
    d_wiki, d_gw = await _dev(db, "wiki01", wiki), await _dev(db, "hq-gw", gw)
    s = await _cf(db, [cname("wiki.example.com"), cname("docs.example.com"), cname("app.example.com"),
                       cname("ghost.example.com"), cname("local.example.com")])
    s.feature_status = OK
    t = await _tunnel(db, s, [
        ("wiki.example.com", "http://10.20.0.5:8080"), ("docs.example.com", "http://10.20.0.5:8081"),
        ("app.example.com", "http://10.20.0.7:80"), ("ghost.example.com", "https://10.20.0.200:443"),
        ("local.example.com", "http://localhost:3000"), (None, "http_status:404")],
        routes=("10.20.0.0/24", "10.99.0.0/16"))
    return t, d_wiki, d_gw, wiki, loose


async def test_tunnels_are_not_drawn_unless_asked(db_session) -> None:
    await _site(db_session)
    nodes, _ = _g(await build_topology(db_session, **BARE))
    assert not [n for n in nodes.values() if n["type"].startswith("cf") or n["type"] == "cloudflare"]


async def test_the_tunnel_layer(db_session) -> None:
    t, d_wiki, d_gw, wiki, loose = await _site(db_session)
    nodes, edges = _g(await build_topology(db_session, include_tunnels=True, **BARE))
    tn = f"cftunnel:{t.id}"
    assert nodes["cloudflare"]["type"] == "cloudflare"
    assert (nodes[tn]["type"], nodes[tn]["label"], nodes[tn]["status"], nodes[tn]["services"]) == \
        ("cf_tunnel", "hq", "healthy", 5)
    up = edges[(tn, "cloudflare")]
    assert (up["kind"], up["status"], up["evidence"]) == ("cf_uplink", "healthy", "monitored")
    # 同一台的兩個服務合成一條線
    svc = edges[(tn, str(d_wiki.id))]
    assert (svc["kind"], svc["label"], svc["evidence"]) == ("cf_service", "docs.example.com +1", "monitored")
    assert sorted(svc["services"]) == ["docs.example.com → http://10.20.0.5:8081", "wiki.example.com → http://10.20.0.5:8080"]
    # cloudflared 那台：從名稱推的，不是確定的
    host = edges[(tn, str(d_gw.id))]
    assert host["kind"] == "cf_host" and host["evidence"] == "inferred" and host["label"].count("local.example.com") == 1
    # 有登記、沒有裝置的位址自己一個節點；沒有登記的標出來
    assert nodes[f"cfhost:{loose.id}"]["label"] == "nodev" and nodes[f"cfhost:{loose.id}"]["ip"] == "10.20.0.7"
    ghost = nodes["cfhost:10.20.0.200"]
    assert ghost["registered"] is False and (tn, "cfhost:10.20.0.200") in edges
    # 私有路由：剛好是一個子網路就接到那個子網路，不是的自己一個節點
    sub = f"subnet:{wiki.subnet_id}"
    assert nodes[sub]["label"] == "10.20.0.0/24" and edges[(tn, sub)]["kind"] == "cf_route"
    assert nodes["cfnet:10.99.0.0/16"]["type"] == "subnet"
    assert len({e["data"]["id"] for e in (await build_topology(db_session, include_tunnels=True, **BARE))["edges"]}) \
        == len(edges), "每條線的編號不可以重複"


async def test_a_manual_host_is_asserted_and_a_down_tunnel_says_so(db_session) -> None:
    ipa = await _host(db_session, hostname="x1")
    d = await _dev(db_session, "x1", ipa)
    s = await _cf(db_session, [])
    t = await _tunnel(db_session, s, [], tid=T2, name="branch", status="down", host_ip_id=ipa.id)
    nodes, edges = _g(await build_topology(db_session, include_tunnels=True, **BARE))
    assert nodes[f"cftunnel:{t.id}"]["status"] == "down"
    assert edges[(f"cftunnel:{t.id}", "cloudflare")]["status"] == "down"
    assert edges[(f"cftunnel:{t.id}", str(d.id))]["evidence"] == "asserted"


async def test_filters_only_keep_tunnels_that_touch_what_is_shown(db_session) -> None:
    t, d_wiki, d_gw, wiki, _ = await _site(db_session)
    other = await _host(db_session, ip="172.20.0.5", cidr="172.20.0.0/24", hostname="far")
    d_far = await _dev(db_session, "far", other)
    s = await _cf(db_session, [], name="cf2", zone="example.net")
    far = await _tunnel(db_session, s, [("far.example.net", "http://172.20.0.5")], tid=T2, name="branch")
    nodes, edges = _g(await build_topology(db_session, include_tunnels=True, subnet_ids=[other.subnet_id], **BARE))
    assert f"cftunnel:{far.id}" in nodes and f"cftunnel:{t.id}" not in nodes
    assert (f"cftunnel:{far.id}", str(d_far.id)) in edges
    ids = set(nodes)
    assert all(a in ids and b in ids for a, b in edges)
    # 篩到跟 tunnel 無關的範圍：連 Cloudflare 那個節點都不要
    far_only = await _host(db_session, ip="172.21.0.5", cidr="172.21.0.0/24", hostname="n")
    await _dev(db_session, "n", far_only)
    nodes, _ = _g(await build_topology(db_session, include_tunnels=True, subnet_ids=[far_only.subnet_id], **BARE))
    assert "cloudflare" not in nodes


async def test_limited_accounts_are_told_the_layer_is_missing(client, db_session) -> None:
    await _site(db_session)
    u, *_ = await _world(db_session)
    body = (await client.get("/api/v1/topology", params={"include_tunnels": "true"}, headers=_hdr(u))).json()
    assert "tunnels" in body["hidden_layers"]
    assert "cftunnel:" not in str(body) and "cloudflare" not in str(body["nodes"])


async def test_no_public_dns_no_cloudflare(client, auth_headers, db_session) -> None:
    body = (await client.get("/api/v1/topology", params={"include_tunnels": "true"}, headers=auth_headers)).json()
    assert [n for n in body["nodes"] if n["data"]["id"] == "cloudflare"] == []
    assert T1 not in str(body)
    assert body["has_tunnels"] is False


async def test_the_page_knows_there_are_tunnels_even_when_the_layer_is_off(client, auth_headers, db_session) -> None:
    await _site(db_session)
    await db_session.commit()
    body = (await client.get("/api/v1/topology", headers=auth_headers)).json()
    assert body["has_tunnels"] is True and "cftunnel:" not in str(body)


# ── AI 對話的工具 ──────────────────────────────────────────────────────

async def test_ai_tools_know_the_tunnels(db_session, admin_user) -> None:
    from app.mcp import tools
    await _site(db_session)
    out = await tools.list_attack_surface(db_session, user=admin_user)
    t = out["tunnels"][0]
    assert (t["name"], t["status"], t["services"], t["services_known"]) == ("hq", "healthy", 5, True)
    assert t["runs_on"]["known_from"] == "name" and t["private_routes"] == ["10.20.0.0/24", "10.99.0.0/16"]
    assert "tunnels" not in await tools.list_attack_surface(db_session, user=admin_user, ip="10.20.0.5")
    g = await tools.get_topology(db_session, user=admin_user)
    assert {"cloudflare", "cf_tunnel", "cf_target"} <= {n["type"] for n in g["nodes"]}
    svc = next(e for e in g["edges"] if e["kind"] == "cf_service" and e["to"] == "wiki01")
    assert "wiki.example.com → http://10.20.0.5:8080" in svc["services"]
    g = await tools.get_topology(db_session, user=admin_user, include_vpn=False)
    assert "cf_tunnel" not in {n.get("type") for n in g["nodes"]}


async def test_the_tunnel_layer_leaves_out_subnets_the_account_cannot_see(client, db_session) -> None:
    from app.models.permission import Permission
    _t, _dw, _dg, wiki, loose = await _site(db_session)
    u, *_ = await _world(db_session)
    db_session.add(Permission(principal_type="user", principal_id=u.id, object_type="infra", object_id=None, level="read"))
    await db_session.commit()
    body = (await client.get("/api/v1/topology", params={"include_tunnels": "true"}, headers=_hdr(u))).json()
    assert "cftunnel:" in str(body) and str(wiki.subnet_id) not in str(body) and str(loose.id) not in str(body) and "nodev" not in str(body)
