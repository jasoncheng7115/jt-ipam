"""VyOS 整合（REST API，唯讀）。

回應用的是**真機擷取**的內容（tests/fixtures/vyos_rolling_2026_11.json：2026.11.26 rolling，位址改成 RFC 5737），
用一個假的 safe_request 依表單裡的 op／path 回對應的那一份。DHCP 租約那台測試機沒有用戶端，另外照真機的表頭
造一列。真機回歸另見 test_vyos_real.py（JTIPAM_TEST_VYOS）。
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

import httpx
import pytest
from app.models.address import IPAddress
from app.models.dhcp import DHCPPoolRange, DHCPReservation
from app.models.nat import NATTranslation
from app.models.physical import VPNTunnel
from app.models.section import Section
from app.models.subnet import Subnet
from app.models.vyos import VyOSGroup, VyOSRouter, VyOSRule
from app.services import vyos as svc
from sqlalchemy import select

pytestmark = pytest.mark.anyio

FIX = json.loads((Path(__file__).parent / "fixtures" / "vyos_rolling_2026_11.json").read_text())
KEY = "vyos-test-key-1"
LEASES = (
    "IP Address    MAC address        State    Lease start          Lease expiration     Remaining    Pool    "
    "Hostname    Origin\n"
    "------------  -----------------  -------  -------------------  -------------------  -----------  ------  "
    "----------  --------\n"
    "192.0.2.120   00:1b:44:11:3a:d1  active   2026/11/29 03:00:00  2026/11/30 03:00:00  23:00:00     LAN     "
    "laptop-07   local\n"
    "192.0.2.121   00:1b:44:11:3a:d2  expired  2026/11/27 03:00:00  2026/11/28 03:00:00  0:00:00      LAN     "
    "old-pc      local\n"
)


class FakeVyOS:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any] | None]] = []
        self.leases = LEASES
        self.empty: set[str] = set()

    async def __call__(self, method: str, url: str, **kw: Any) -> httpx.Response:
        ep = "/" + url.rsplit("/", 1)[1]
        if ep == "/info":
            self.calls.append((ep, None))
            return httpx.Response(200, json=FIX["info"])
        form = {k: v[0] for k, v in parse_qs(kw["content"].decode()).items()}
        payload = json.loads(form["data"])
        self.calls.append((ep, payload))
        if form.get("key") != KEY:
            return httpx.Response(401, json={"success": False, "error": "Valid API key is required", "data": None})
        path = " ".join(payload["path"])
        if path in self.empty:
            return httpx.Response(400, json={"success": False, "data": None,
                                             "error": "Configuration under specified path is empty\n"})
        if ep == "/show" and path == "dhcp server leases":
            return httpx.Response(200, json={"success": True, "data": self.leases, "error": None})
        table = FIX["retrieve" if ep == "/retrieve" else "show"]
        return httpx.Response(200, json=table[path])


@pytest.fixture
def fake(monkeypatch) -> FakeVyOS:
    f = FakeVyOS()
    monkeypatch.setattr(svc, "safe_request", f)
    return f


async def _router(db, **kw: Any) -> VyOSRouter:
    r = VyOSRouter(name=f"vyos-{uuid.uuid4().hex[:6]}", api_url="https://198.51.100.2", api_key_enc=b"x",
                   api_key_nonce=b"x", **kw)
    db.add(r)
    await db.flush()
    r.api_key_enc, r.api_key_nonce = svc.encrypt_api_key(r.id, KEY)
    await db.flush()
    return r


async def _ips(db) -> dict[str, IPAddress]:
    sec = Section(name=f"sec-{uuid.uuid4().hex[:6]}")
    db.add(sec)
    await db.flush()
    out: dict[str, IPAddress] = {}
    for cidr, ips in (("192.0.2.0/24", ("192.0.2.10", "192.0.2.50", "192.0.2.120", "192.0.2.121")),
                      ("198.51.100.0/24", ("198.51.100.20", "198.51.100.254"))):
        sub = Subnet(section_id=sec.id, cidr=cidr)
        db.add(sub)
        await db.flush()
        for ip in ips:
            out[ip] = IPAddress(subnet_id=sub.id, ip=ip, state="active")
            db.add(out[ip])
    await db.flush()
    return out


def test_parse_table_cuts_columns_by_the_dash_line() -> None:
    rows = svc.parse_table(FIX["show"]["vpn ipsec connections"]["data"])
    assert [r["Connection"] for r in rows] == ["branch", "branch-tunnel-1"]
    assert rows[1]["Local TS"] == "192.0.2.0/24"
    assert rows[0]["Local id"] == ""                     # 空欄位不會吃到下一欄
    arp = svc.parse_table(FIX["show"]["arp"]["data"])
    assert arp == [{"Address": "198.51.100.254", "Interface": "eth0",
                    "Link layer address": "42:e4:e9:19:86:0a", "State": "REACHABLE"}]
    assert svc.parse_table("") == []
    # 表頭前有說明行（show interfaces 的 Codes: …）也能找到表頭
    assert svc.parse_table("Codes: S - State\nA    B\n---  ---\nx    y\n") == [{"A": "x", "B": "y"}]


def test_rulesets_from_1_4_and_1_3_trees() -> None:
    new = svc.iter_rulesets(FIX["retrieve"]["firewall"]["data"])
    assert [n for n, _ in new] == ["ipv4 forward filter", "ipv4 name LAN-IN"]
    old = svc.iter_rulesets({"name": {"WAN-IN": {"rule": {"10": {"action": "accept"}}}},
                             "ipv6-name": {"WAN6-IN": {"rule": {"5": {"action": "drop"}}}}})
    assert [n for n, _ in old] == ["name WAN-IN", "ipv6-name WAN6-IN"]


def test_dhcp_layout_1_3_and_1_4() -> None:
    pools, res = svc.dhcp_layout(FIX["retrieve"]["service dhcp-server"]["data"])
    assert pools == [{"subnet_cidr": "192.0.2.0/24", "start_ip": "192.0.2.100", "end_ip": "192.0.2.150",
                      "family": 4, "gateway": "192.0.2.1", "dns_servers": None}]
    assert [(x.ip, x.mac, x.hostname) for x in res] == [("192.0.2.50", "00:1b:44:11:3a:c1", "printer")]
    old = {"shared-network-name": {"LAN": {"subnet": {"10.0.0.0/24": {
        "default-router": "10.0.0.1", "dns-server": ["10.0.0.2", "10.0.0.3"],
        "range": {"0": {"start": "10.0.0.50", "stop": "10.0.0.60"}}}}}}}
    pools, _ = svc.dhcp_layout(old)
    assert (pools[0]["gateway"], pools[0]["dns_servers"]) == ("10.0.0.1", "10.0.0.2, 10.0.0.3")


async def test_full_sync_against_real_responses(db_session, fake) -> None:
    ips = await _ips(db_session)
    r = await _router(db_session)
    counts = await svc.sync_instance(db_session, r)
    await db_session.flush()
    assert "errors" not in counts, counts
    assert r.version == "2026.11.26-0016-rolling"

    rules = {(x.ruleset, x.number): x for x in (await db_session.execute(
        select(VyOSRule).where(VyOSRule.router_id == r.id))).scalars()}
    assert set(rules) == {("ipv4 forward filter", 10), ("ipv4 forward filter", 20), ("ipv4 forward filter", 30),
                          ("ipv4 name LAN-IN", 5)}
    web = rules[("ipv4 forward filter", 10)]
    assert (web.action, web.destination, web.dst_port, web.protocol) == ("accept", "group:servers", "443", "tcp")
    assert rules[("ipv4 forward filter", 20)].source == "group:mgmt"
    assert rules[("ipv4 forward filter", 30)].disabled is True
    groups = {(g.kind, g.name): g.members for g in (await db_session.execute(
        select(VyOSGroup).where(VyOSGroup.router_id == r.id))).scalars()}
    assert groups[("address-group", "servers")] == ["192.0.2.10", "192.0.2.11"]
    assert groups[("network-group", "mgmt")] == ["198.51.100.0/24"]

    nat = (await db_session.execute(select(NATTranslation).where(
        NATTranslation.source_origin == f"vyos:{r.id}"))).scalars().all()
    assert len(nat) == 1
    n = nat[0]
    assert (n.name, n.src_port, n.dst_port, n.protocol, n.src_interface) == ("Publish web", 8443, 443, "tcp", "eth0")
    assert n.src_ip_id == ips["198.51.100.20"].id
    assert n.dst_ip_id == ips["192.0.2.10"].id

    # DHCP：範圍、固定配置寫進共用表；只有 active 的租約算，過期的不算
    pools = (await db_session.execute(select(DHCPPoolRange).where(DHCPPoolRange.source_id == r.id))).scalars().all()
    assert [(p.start_ip, p.end_ip) for p in pools] == [("192.0.2.100", "192.0.2.150")]
    res = (await db_session.execute(select(DHCPReservation).where(DHCPReservation.source_id == r.id))).scalars().all()
    assert [x.ip for x in res] == ["192.0.2.50"]
    for ip in ("192.0.2.120", "192.0.2.121"):
        await db_session.refresh(ips[ip])
    assert "lease:vyos" in (ips["192.0.2.120"].arp_seen or {})
    assert str(ips["192.0.2.120"].mac).lower() == "00:1b:44:11:3a:d1"
    assert "lease:vyos" not in (ips["192.0.2.121"].arp_seen or {})

    # ARP：REACHABLE 才記上線證據
    await db_session.refresh(ips["198.51.100.254"])
    assert "arp:vyos" in (ips["198.51.100.254"].arp_seen or {})

    t = (await db_session.execute(select(VPNTunnel).where(VPNTunnel.source_origin == f"vyos:{r.id}"))).scalars().all()
    assert [(x.name, x.status, x.b_endpoint) for x in t] == [(f"{r.name}/ipsec/branch", "offline", "203.0.113.9")]


async def test_only_read_endpoints_are_ever_called(db_session, fake) -> None:
    """VyOS 的金鑰沒有權限等級（拿到就能 /configure）：jt-ipam 只准打 /retrieve、/show、/info。"""
    await _ips(db_session)
    r = await _router(db_session)
    await svc.sync_instance(db_session, r)
    await svc.diagnose(r)
    assert {ep for ep, _ in fake.calls} <= set(svc.READ_ENDPOINTS)
    assert all(p is None or p["op"] in ("showConfig", "show") for _ep, p in fake.calls)


async def test_empty_config_path_is_not_an_error(db_session, fake) -> None:
    await _ips(db_session)
    r = await _router(db_session)
    fake.empty |= {"nat destination", "vpn ipsec site-to-site", "service dhcp-server"}
    counts = await svc.sync_instance(db_session, r)
    assert "errors" not in counts, counts
    assert counts["nat"] == 0
    assert counts["vpn"] == {"tunnels": 0}


async def test_bad_key_is_reported(db_session, fake) -> None:
    r = await _router(db_session)
    r.api_key_enc, r.api_key_nonce = svc.encrypt_api_key(r.id, "wrong")
    with pytest.raises(svc.VyOSError) as ei:
        await svc.diagnose(r)
    assert ei.value.code == "vyos_bad_key"


async def test_api_crud_and_cleanup(client, auth_headers, db_session, fake) -> None:
    await _ips(db_session)
    await db_session.commit()
    r = await client.post("/api/v1/vyos", headers=auth_headers, json={
        "name": "vyos-api", "api_url": "https://198.51.100.2/", "api_key": KEY})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["verify_tls"] is False                 # VyOS 出廠是自簽憑證
    assert "api_key" not in body
    assert KEY not in r.text
    rid = body["id"]
    d = (await client.post(f"/api/v1/vyos/{rid}/test", headers=auth_headers)).json()
    assert d["ok_count"] == len(d["checks"]) == 6
    obj = await db_session.get(VyOSRouter, uuid.UUID(rid))
    await svc.sync_instance(db_session, obj)
    await db_session.commit()
    assert len((await client.get(f"/api/v1/vyos/{rid}/rules", headers=auth_headers)).json()["items"]) == 4
    assert len((await client.get(f"/api/v1/vyos/{rid}/groups", headers=auth_headers)).json()["items"]) == 2
    assert (await client.patch(f"/api/v1/vyos/{rid}", headers=auth_headers, json={"name": "vyos-2"})).status_code == 200
    await db_session.refresh(obj)
    assert svc._decrypt_key(obj) == KEY
    assert (await client.delete(f"/api/v1/vyos/{rid}", headers=auth_headers)).status_code == 204
    for model, col in ((NATTranslation, NATTranslation.source_origin), (VPNTunnel, VPNTunnel.source_origin)):
        assert not (await db_session.execute(select(model).where(col == f"vyos:{rid}"))).scalars().all()
    assert not (await db_session.execute(select(DHCPPoolRange).where(
        DHCPPoolRange.source_id == uuid.UUID(rid)))).scalars().all()


async def test_ip_firewall_lookup_resolves_groups(db_session, fake) -> None:
    from app.services.fw_lookup import rules_touching_ip
    await _ips(db_session)
    r = await _router(db_session)
    await svc.sync_instance(db_session, r)
    await db_session.flush()
    out = await rules_touching_ip(db_session, "192.0.2.10")
    assert [x["descr"] for x in out["rules"] if x["source_type"] == "vyos"] == ["Allow web", "ipv4 name LAN-IN 5"]
    assert [a["name"] for a in out["aliases"] if a["source_type"] == "vyos"] == ["servers"]
